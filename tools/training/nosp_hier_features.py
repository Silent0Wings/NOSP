"""
Node-feature schema for the recursive node-wise predictor
(tools/training/nosp_hier_features.py).

Python half of ``CONTRACT.md`` §3.2/§3.3 (playground
``09_recursive_node_wise_predictor``). It turns a loaded ``.hier`` file
(``nosp_hier_schema.load_hier_dataset``) plus the source OBJ into the training
tensors of the recursive node model.

TRIANGLE-SUBSET RECONSTRUCTION (contract §3.2)
----------------------------------------------
The ``.hier`` format stores, per node, the node's own tight AABB and its
``triCount`` -- but not the triangle indices. The subsets are therefore
RE-DERIVED exactly the way the labeler produced them:

* the root owns every triangle of the mesh;
* for an internal node with ``axis >= 0``, the split plane is axis-aligned at
  ``t`` WITHIN THAT NODE'S OWN BOUNDS (``SplitPlane::AxisAligned``), i.e.
  ``d = b_min[axis] + t * (b_max[axis] - b_min[axis])``;
* a triangle goes to the ``child[0]`` / ``h >= 0`` (left) side when its
  **centroid** satisfies ``h >= 0`` and to ``child[1]`` otherwise
  (``MeshSplitter::ClassifyTriangles``; NaN fails ``>= 0`` and so lands right);
* ``child[0]`` is the FIRST child encountered under a parent in preorder
  (``HierarchicalDatasetFile::Read``'s own wiring rule).

After every classification the reconstructed side sizes are ASSERTED against the
child records' ``triCount``; a mismatch raises ``HierFeatureError`` naming the
view index, the node index and BOTH numbers. That assertion is the only thing
tying this Python reconstruction to the C++ labeler, so it is checked on every
node of every view -- never sampled.

FLOAT PARITY
------------
The classification must agree with C++ bit-for-bit or counts can differ at a
plane boundary, so every intermediate is computed with the C++ expression's
precision and operator order (``src/spatial/MeshSplitter.cpp``):

* centroid: ``float32((float64(v0) + float64(v1) + float64(v2)) / 3.0)``
  (summed in double, cast once -- the repo's double-precision-then-cast style);
* plane offset: ``float32(float64(b_min) + float64(t) * (float64(b_max) -
  float64(b_min)))`` (double, cast once);
* signed distance: for an axis-aligned plane ``Dot(n, x) - d`` reduces exactly to
  ``x[axis] - d`` in float32.

NORMALIZATION CONSTANTS (contract §3.3 -- all frozen, documented here because
§3.3 names them "the scene radius R" and "documented dimensionless quantities"
without pinning their derivation):

===========================  ===================================================
constant                     definition used here
===========================  ===================================================
scene centre                 centre of the mesh AABB:
                             ``0.5 * (bounds_min + bounds_max)`` -- exactly
                             ``MeshData::Center()``
R (scene radius)             half the diagonal of the mesh AABB:
                             ``0.5 * |bounds_max - bounds_min|`` -- exactly
                             ``MeshData::BoundingRadius()`` (the same R
                             ``MakeScaleAwareEpsilons`` consumes). Zero for an
                             empty mesh; divisions by it fall back to 0.
scene volume                 ``dx * dy * dz`` of the mesh AABB
primitive-count scale        ``1000.0`` (contract §3.3 feature 6)
covariance scale             ``R**2``
max depth                    ``HIER_MAX_DEPTH = 4``, mirroring
                             ``nosp::neural::PartitionTree::kMaxDepth`` -- the
                             model's own unroll depth, so the feature is stable
                             across views and needs no per-view plumbing
projected screen size        ``|AABB diagonal| / (2 * distance * tan(fovy/2))``
                             clipped to [0, 1]: the fraction of the vertical
                             viewport height the node's AABB diagonal subtends
                             at the node centre's distance
ray-grid scale               the view ROOT's ``rayCount``, which IS ``rays *
                             rays`` (every generated ray penetrates the scene
                             box for an orbit rig framed on the scene). A root
                             with ``rayCount == 0`` yields feature 22 = 0
PCA sign rule                flip the dominant eigenvector so its FIRST
                             component with ``|c| > 1e-12`` is positive; with all
                             components below that, the vector is left as
                             returned. Exact eigenvalue ties keep the LOWEST
                             axis index (``argmax`` semantics)
===========================  ===================================================

FEATURE ORDER IS FROZEN by ``CONTRACT.md`` §3.3; ``NODE_FEATURE_ORDER`` below is
the machine-readable copy of that list and is asserted length 24 at import.
Both languages must agree in order, so nothing here may be permuted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Tuple, Union

import numpy as np

from nosp_hier_schema import (HIER_INVALID_NODE, load_hier_dataset)

# --- Frozen feature dimensions ----------------------------------------------

#: ``kNodeFeatureCount`` (contract §3.3).
NODE_FEATURE_COUNT = 24
#: ``kCameraFeatureCount`` (contract §3.3).
CAMERA_FEATURE_COUNT = 12
#: ``PartitionTree::kMaxDepth`` -- the denominator of feature 20.
HIER_MAX_DEPTH = 4
#: Primitive-count normalization (contract §3.3 feature 6).
PRIMITIVE_COUNT_SCALE = 1000.0
#: PCA sign-canonicalization threshold ("first non-zero component positive").
PCA_SIGN_EPSILON = 1e-12

#: The frozen 24-float local feature order (machine-readable copy of §3.3).
NODE_FEATURE_ORDER: Tuple[str, ...] = (
    "aabb_center_x", "aabb_center_y", "aabb_center_z",
    "aabb_extent_x", "aabb_extent_y", "aabb_extent_z",
    "primitive_count",
    "centroid_x", "centroid_y", "centroid_z",
    "cov_xx", "cov_yy", "cov_zz", "cov_xy", "cov_xz", "cov_yz",
    "pca_axis_x", "pca_axis_y", "pca_axis_z",
    "pca_extent",
    "depth",
    "projected_screen_size",
    "ray_fraction",
    "volume_fraction",
)
assert len(NODE_FEATURE_ORDER) == NODE_FEATURE_COUNT, (
    f"node feature order has {len(NODE_FEATURE_ORDER)} entries, expected "
    f"{NODE_FEATURE_COUNT}")

#: The frozen 12-float camera order (machine-readable copy of §3.3).
CAMERA_FEATURE_ORDER: Tuple[str, ...] = (
    "position_x", "position_y", "position_z",
    "forward_x", "forward_y", "forward_z",
    "up_x", "up_y", "up_z",
    "distance",
    "fovy",
    "footprint",
)
assert len(CAMERA_FEATURE_ORDER) == CAMERA_FEATURE_COUNT, (
    f"camera feature order has {len(CAMERA_FEATURE_ORDER)} entries, expected "
    f"{CAMERA_FEATURE_COUNT}")

#: ``kMaxFaceCorners`` from src/render/MeshAsset.cpp.
_MAX_FACE_CORNERS = 64
_WHITESPACE = " \t\r\n\f\v"


class HierFeatureError(ValueError):
    """A node's triangle subset could not be reproduced from the record."""


# ---------------------------------------------------------------------------
# OBJ loading (mirror of nosp::render::ParseObjMesh / LoadObjMesh)
#
# There is NO Python OBJ loader in this repository, so this is a deliberate
# line-for-line mirror of src/render/MeshAsset.cpp::ParseObjMesh rather than a
# new invention: same tolerated syntax, same strict-token rules, same
# fan triangulation, same rejection counting. Extension-agnostic by
# construction, so `external/3d/bunny.obj.txt` parses exactly like `bunny.obj`.
# ---------------------------------------------------------------------------


class MeshTriangles(NamedTuple):
    """A parsed mesh: the source vertex list plus a triangle soup (float32)."""

    positions: np.ndarray       # (V, 3) float32, `v` records in file order
    triangles: np.ndarray       # (T, 3, 3) float32, one row per emitted triangle
    bounds_min: np.ndarray      # (3,) float32, union of triangle vertices
    bounds_max: np.ndarray      # (3,) float32
    vertex_records: int
    face_records: int
    rejected_faces: int
    fan_triangulated_faces: int
    malformed_vertices: int

    @property
    def triangle_count(self) -> int:
        return int(self.triangles.shape[0])

    @property
    def center(self) -> np.ndarray:
        """``MeshData::Center()``: centre of the mesh AABB."""
        return ((self.bounds_min + self.bounds_max) * np.float32(0.5)).astype(np.float32)

    @property
    def bounding_radius(self) -> np.float32:
        """``MeshData::BoundingRadius()``: half the diagonal of the mesh AABB."""
        if self.triangle_count == 0:
            return np.float32(0.0)
        d = (self.bounds_max - self.bounds_min).astype(np.float32)
        return np.float32(0.5) * np.sqrt((d * d).sum(dtype=np.float32))

    @property
    def volume(self) -> np.float32:
        """AABB volume ``dx * dy * dz`` (0 for a degenerate/empty box)."""
        if self.triangle_count == 0:
            return np.float32(0.0)
        d = (self.bounds_max - self.bounds_min).astype(np.float32)
        return np.float32(d[0] * d[1] * d[2])

    def triangle_centroids(self) -> np.ndarray:
        """
        Per-triangle centroid as C++ computes it: summed in float64, cast once
        (``Centroid`` in src/spatial/MeshSplitter.cpp).
        """
        summed = self.triangles.astype(np.float64).sum(axis=1)
        return (summed / 3.0).astype(np.float32)


def _parse_float_token(token: str) -> Optional[float]:
    """Strict float token: the WHOLE token must be one number (mirrors ParseFloatToken)."""
    if not token:
        return None
    try:
        value = float(token)
    except ValueError:
        return None
    return value


def _parse_vertex_index_token(token: str) -> Optional[int]:
    """
    Strict face-corner token: cut at the first '/', then the whole remainder must
    be one integer (mirrors ParseVertexIndexToken).
    """
    head = token.split("/", 1)[0]
    if not head:
        return None
    try:
        return int(head, 10)
    except ValueError:
        return None


def parse_obj_mesh(text: str) -> MeshTriangles:
    """
    Parse OBJ text into a triangle soup (mirror of ``ParseObjMesh``).

    Tolerated: CRLF/LF, ``#`` comments, blank lines, leading whitespace, ``v x y
    z`` with extra components ignored, and corners written ``v``, ``v/vt``,
    ``v//vn`` or ``v/vt/vn`` (position index only). Negative
    (relative-to-end) indices are resolved against the vertex list AS IT STANDS
    at that point in the file. Faces with >3 corners are fan-triangulated; faces
    with <3 corners, malformed indices or an out-of-range index are counted in
    ``rejected_faces`` and skipped -- never silently dropped.
    """
    positions: List[Tuple[float, float, float]] = []
    triangles: List[Tuple[Tuple[float, float, float],
                          Tuple[float, float, float],
                          Tuple[float, float, float]]] = []
    vertex_records = 0
    face_records = 0
    rejected_faces = 0
    fan_triangulated_faces = 0
    malformed_vertices = 0

    for raw_line in text.split("\n"):
        line = raw_line.strip(_WHITESPACE)
        if not line or line[0] == "#":
            continue
        tokens = line.split()
        keyword = tokens[0]

        if keyword == "v":
            if len(tokens) < 4:
                malformed_vertices += 1
                continue
            x = _parse_float_token(tokens[1])
            y = _parse_float_token(tokens[2])
            z = _parse_float_token(tokens[3])
            if (x is None or y is None or z is None
                    or not np.isfinite(x) or not np.isfinite(y) or not np.isfinite(z)):
                malformed_vertices += 1
                continue
            positions.append((x, y, z))
            vertex_records += 1
            continue

        if keyword == "f":
            face_records += 1
            corners: List[int] = []
            bad = False
            for token in tokens[1:]:
                raw = _parse_vertex_index_token(token)
                if raw is None or raw == 0:
                    bad = True
                    break
                resolved = (raw - 1) if raw > 0 else (len(positions) + raw)
                if resolved < 0 or resolved >= len(positions):
                    bad = True
                    break
                if len(corners) >= _MAX_FACE_CORNERS:
                    bad = True
                    break
                corners.append(resolved)

            if bad or len(corners) < 3:
                rejected_faces += 1
                continue
            if len(corners) > 3:
                fan_triangulated_faces += 1

            # Fan triangulation: (c0, ci, ci+1) for i in 1..cornerCount-2.
            for i in range(1, len(corners) - 1):
                triangles.append((positions[corners[0]],
                                  positions[corners[i]],
                                  positions[corners[i + 1]]))
            continue

        # Every other record type (vn, vt, g, o, s, mtllib, usemtl, ...) is
        # irrelevant to a position-only triangle soup and is ignored.

    tri_array = np.asarray(triangles, dtype=np.float32).reshape(-1, 3, 3)
    pos_array = np.asarray(positions, dtype=np.float32).reshape(-1, 3)
    if tri_array.shape[0] > 0:
        bounds_min = tri_array.reshape(-1, 3).min(axis=0).astype(np.float32)
        bounds_max = tri_array.reshape(-1, 3).max(axis=0).astype(np.float32)
    else:
        bounds_min = np.zeros(3, dtype=np.float32)
        bounds_max = np.zeros(3, dtype=np.float32)

    return MeshTriangles(
        positions=pos_array,
        triangles=tri_array,
        bounds_min=bounds_min,
        bounds_max=bounds_max,
        vertex_records=vertex_records,
        face_records=face_records,
        rejected_faces=rejected_faces,
        fan_triangulated_faces=fan_triangulated_faces,
        malformed_vertices=malformed_vertices,
    )


def load_obj_mesh(path: Union[str, Path]) -> MeshTriangles:
    """
    Read and parse an OBJ file (mirror of ``LoadObjMesh``).

    Bytes are decoded as latin-1 so no byte is lost and only ``\\n`` separates
    records -- the same thing C++ does by treating the file as bytes.
    """
    p = Path(path)
    if not p.is_file():
        raise HierFeatureError(
            f"Mesh file does not exist: {p} -- pass --mesh with a real OBJ "
            f"(the canonical asset is external/3d/bunny.obj.txt)")
    mesh = parse_obj_mesh(p.read_bytes().decode("latin-1"))
    if mesh.triangle_count == 0:
        raise HierFeatureError(
            f"Mesh file {p} parsed to zero triangles ({mesh.face_records} `f` "
            f"records, {mesh.rejected_faces} rejected) -- nothing to partition")
    return mesh


# ---------------------------------------------------------------------------
# Camera reconstruction from the stored pose record
# ---------------------------------------------------------------------------


class CameraFrame(NamedTuple):
    """A ``Camera3D`` rebuilt from a ``CameraPoseRecord``."""

    position: np.ndarray    # (3,) float32
    forward: np.ndarray     # (3,) float32, unit
    up: np.ndarray          # (3,) float32, unit
    fovy: float             # degrees (the record's `fov` field)

    def target(self) -> np.ndarray:
        return (self.position + self.forward).astype(np.float32)


def camera_from_pose_record(pose) -> CameraFrame:
    """
    Rebuild the ``Camera3D`` the labeler framed, from one view's pose record.

    The ``.hier`` pose is written by ``BatchDataCollector::MakePoseRecord``'s
    convention (mirrored in tools/bench/hier_datagen.cpp): ``yaw = atan2(dz, dx)``,
    ``pitch = asin(dy)``, ``q = Ry(yaw) * Rx(pitch)`` canonicalized to
    ``qw >= 0``. Its exact inverse -- the one ``nosp_recursive_eval``'s
    ``CameraFromPoseRecord`` uses -- is ``yaw = 2 atan2(rotY, rotW)``,
    ``pitch = 2 atan2(rotX, rotW)``, forward ``(cos p cos y, sin p, cos p sin y)``.
    The record stores no up vector, so ``up`` is the world up ``+Y`` with
    OrbitRig's near-pole fallback ``-Z`` when ``|forward.y| > 0.9995``.

    (This is NOT the TrajectorySmoother ``rotate(-Z, q)`` basis: applied to this
    record that reading is a median 64 degrees off the true view direction.)
    """
    rot_w = float(pose["rotW"])
    yaw = 2.0 * np.arctan2(float(pose["rotY"]), rot_w)
    pitch = 2.0 * np.arctan2(float(pose["rotX"]), rot_w)
    cos_p = np.cos(pitch)
    forward = np.asarray([cos_p * np.cos(yaw), np.sin(pitch), cos_p * np.sin(yaw)],
                         dtype=np.float32)
    up = (np.asarray([0.0, 0.0, -1.0], dtype=np.float32) if abs(float(forward[1])) > 0.9995
          else np.asarray([0.0, 1.0, 0.0], dtype=np.float32))
    position = np.asarray([pose["posX"], pose["posY"], pose["posZ"]], dtype=np.float32)
    return CameraFrame(
        position=position,
        forward=_normalize(forward),
        up=up,
        fovy=float(pose["fov"]),
    )


def _normalize(v: np.ndarray) -> np.ndarray:
    """Unit vector, or ``(0, 0, 1)`` for a degenerate input (mirrors repo defaults)."""
    v = np.asarray(v, dtype=np.float64)
    n = float(np.sqrt(float(v @ v)))
    if n <= 1e-12:
        return np.asarray([0.0, 0.0, 1.0], dtype=np.float32)
    return (v / n).astype(np.float32)


# ---------------------------------------------------------------------------
# Feature vectors (contract §3.3)
# ---------------------------------------------------------------------------


def dominant_pca_axis(covariance: np.ndarray) -> Tuple[np.ndarray, float]:
    """
    Dominant PCA eigenvector and ``sqrt(largest eigenvalue)`` of a 3x3 covariance.

    The eigenvector is sign-canonicalized: the whole vector is flipped so its
    first component with ``|c| > PCA_SIGN_EPSILON`` is positive. Exact
    eigenvalue ties resolve to the lowest axis index (``np.argmax`` semantics),
    which is deterministic for a given covariance.
    """
    c = np.asarray(covariance, dtype=np.float64).reshape(3, 3)
    values, vectors = np.linalg.eigh(c)
    # eigh returns ASCENDING eigenvalues; the largest is the last, and its
    # position among exact ties is the lowest index once reversed by argmax.
    order = int(np.argmax(values))
    axis = np.asarray(vectors[:, order], dtype=np.float64)

    for component in axis:
        if abs(float(component)) > PCA_SIGN_EPSILON:
            if component < 0.0:
                axis = -axis
            break

    extent = float(np.sqrt(max(float(values[order]), 0.0)))
    return axis.astype(np.float32), extent


def node_feature_vector(node_triangles: np.ndarray,
                        node_bounds_min: np.ndarray,
                        node_bounds_max: np.ndarray,
                        camera: CameraFrame,
                        scene_center: np.ndarray,
                        scene_radius: float,
                        scene_volume: float,
                        depth: int,
                        ray_count: int,
                        total_ray_count: int,
                        max_depth: int = HIER_MAX_DEPTH) -> np.ndarray:
    """
    The frozen 24-float local feature vector (contract §3.3, order in
    ``NODE_FEATURE_ORDER``).

    ``node_triangles`` is the node's reconstructed triangle subset, shape
    ``(T, 3, 3)`` float32; ``ray_count`` is the record's ``rayCount`` and
    ``total_ray_count`` the view root's ``rayCount`` (``rays * rays``).
    """
    features = np.zeros(NODE_FEATURE_COUNT, dtype=np.float32)
    if scene_radius <= 0.0:
        inv_radius = 0.0
    else:
        inv_radius = 1.0 / float(scene_radius)

    bmin = np.asarray(node_bounds_min, dtype=np.float32)
    bmax = np.asarray(node_bounds_max, dtype=np.float32)
    box_center = (bmin + bmax).astype(np.float32) * np.float32(0.5)
    box_extent = (bmax - bmin).astype(np.float32)

    # 0-2 local AABB centre, relative to the scene centre, / R
    features[0:3] = ((box_center - scene_center).astype(np.float32)
                     * np.float32(inv_radius))
    # 3-5 local AABB extents (max - min) / R
    features[3:6] = box_extent * np.float32(inv_radius)
    # 6 primitive count / 1000
    count = int(node_triangles.shape[0])
    features[6] = np.float32(count / PRIMITIVE_COUNT_SCALE)

    # Vertex statistics over the node's own triangle vertices (all three corners
    # of every triangle in the subset), accumulated in float64 then cast once.
    if count > 0:
        vertices = node_triangles.reshape(-1, 3).astype(np.float64)
        centroid = vertices.mean(axis=0)
        centered = vertices - centroid
        covariance = (centered.T @ centered) / float(vertices.shape[0])

        # 7-9 centroid of the node's triangle vertices, relative to scene centre, / R
        features[7:10] = ((centroid.astype(np.float32) - scene_center).astype(np.float32)
                          * np.float32(inv_radius))
        # 10-15 upper triangle of the 3x3 covariance (xx, yy, zz, xy, xz, yz) / R^2
        inv_radius_sq = np.float32(inv_radius * inv_radius)
        features[10] = np.float32(covariance[0, 0]) * inv_radius_sq
        features[11] = np.float32(covariance[1, 1]) * inv_radius_sq
        features[12] = np.float32(covariance[2, 2]) * inv_radius_sq
        features[13] = np.float32(covariance[0, 1]) * inv_radius_sq
        features[14] = np.float32(covariance[0, 2]) * inv_radius_sq
        features[15] = np.float32(covariance[1, 2]) * inv_radius_sq
        # 16-18 dominant PCA eigenvector (unit, sign-canonicalized)
        axis, extent = dominant_pca_axis(covariance)
        features[16:19] = axis
        # 19 sqrt(largest eigenvalue) / R
        features[19] = np.float32(extent * inv_radius)

    # 20 node depth / maxDepth
    features[20] = np.float32(depth / float(max_depth)) if max_depth > 0 else np.float32(0.0)

    # 21 projected screen size, clipped to [0, 1]
    features[21] = np.float32(_projected_screen_size(box_center, box_extent, camera))

    # 22 rayCount / (rays * rays)
    if total_ray_count > 0:
        features[22] = np.float32(ray_count / float(total_ray_count))
    else:
        features[22] = np.float32(0.0)

    # 23 node volume / scene volume (0 when either volume <= 0)
    node_volume = float(box_extent[0] * box_extent[1] * box_extent[2])
    if node_volume > 0.0 and scene_volume > 0.0:
        features[23] = np.float32(node_volume / float(scene_volume))
    else:
        features[23] = np.float32(0.0)

    return features


def _projected_screen_size(box_center: np.ndarray,
                           box_extent: np.ndarray,
                           camera: CameraFrame) -> float:
    """
    Fraction of the vertical viewport height the node's AABB diagonal subtends
    at the node centre's distance, clipped to [0, 1].
    """
    diagonal = float(np.sqrt(float((box_extent.astype(np.float64) ** 2).sum())))
    delta = box_center.astype(np.float64) - camera.position.astype(np.float64)
    distance = float(np.sqrt(float(delta @ delta)))
    half_fov = 0.5 * np.deg2rad(camera.fovy)
    tan_half = float(np.tan(half_fov))
    if distance <= 1e-12 or tan_half <= 1e-12:
        # A node containing (or at) the camera eye subtends the whole viewport.
        return 1.0
    projected = diagonal / (2.0 * distance * tan_half)
    return float(min(max(projected, 0.0), 1.0))


def camera_feature_vector(camera: CameraFrame,
                          scene_center: np.ndarray,
                          scene_radius: float,
                          footprint: float) -> np.ndarray:
    """
    The frozen 12-float camera vector (contract §3.3, order in
    ``CAMERA_FEATURE_ORDER``): position relative to the scene centre / R (3),
    normalized look direction (3), normalized up (3), distance to the scene
    centre / R (1), ``fovy`` in radians (1), the view record's ``footprint`` (1).
    """
    vector = np.zeros(CAMERA_FEATURE_COUNT, dtype=np.float32)
    inv_radius = 0.0 if scene_radius <= 0.0 else 1.0 / float(scene_radius)

    position = camera.position.astype(np.float32)
    delta = (position - scene_center).astype(np.float32)
    distance = float(np.sqrt(float((delta.astype(np.float64) ** 2).sum())))

    vector[0:3] = delta * np.float32(inv_radius)
    vector[3:6] = camera.forward
    vector[6:9] = camera.up
    vector[9] = np.float32(distance * inv_radius)
    vector[10] = np.float32(np.deg2rad(camera.fovy))
    vector[11] = np.float32(footprint)
    return vector


# ---------------------------------------------------------------------------
# Triangle-subset reconstruction (contract §3.2)
# ---------------------------------------------------------------------------


def classify_triangle_sides(centroids: np.ndarray,
                            axis: int,
                            bounds_min: np.ndarray,
                            bounds_max: np.ndarray,
                            t: float) -> np.ndarray:
    """
    ``MeshSplitter::ClassifyTriangles`` for an axis-aligned plane, as a boolean
    mask: ``True`` where the centroid is on the ``h >= 0`` (left / ``child[0]``)
    side.

    ``SplitPlane::AxisAligned`` computes ``d`` in double and casts once;
    ``SignedDistance`` on an axis-aligned unit normal is exactly
    ``x[axis] - d``; NaN fails ``h >= 0`` and therefore lands right.
    """
    b_min = float(np.asarray(bounds_min, dtype=np.float32)[axis])
    b_max = float(np.asarray(bounds_max, dtype=np.float32)[axis])
    plane_d = np.float32(np.float64(b_min) + np.float64(t) * (np.float64(b_max) - np.float64(b_min)))
    h = centroids[:, axis].astype(np.float32) - plane_d
    return h >= np.float32(0.0)


def reconstruct_triangle_subsets(nodes: np.ndarray,
                                 triangle_count: int,
                                 centroids: np.ndarray,
                                 view_index: int) -> List[np.ndarray]:
    """
    Re-derive every node's triangle-index subset for ONE view, in preorder.

    Returns a list of ``int64`` index arrays, one per node record. Raises
    ``HierFeatureError`` naming the view and node whenever a reconstructed side
    size disagrees with the record's ``triCount``.
    """
    count = int(nodes.shape[0])
    if count == 0:
        return []

    all_indices = np.arange(triangle_count, dtype=np.int64)
    subsets: List[Optional[np.ndarray]] = [None] * count

    # Child wiring: exactly HierarchicalDatasetFile::Read's rule -- iterate the
    # preorder, first free slot wins (child[0] is the left / h >= 0 side).
    children = np.full((count, 2), -1, dtype=np.int64)
    for j in range(1, count):
        parent = int(nodes["parent"][j])
        if children[parent, 0] == -1:
            children[parent, 0] = j
        else:
            children[parent, 1] = j

    subsets[0] = all_indices
    for j in range(count):
        subset = subsets[j]
        if subset is None:
            raise HierFeatureError(
                f"view {view_index} node {j}: unreachable in preorder (its parent "
                f"link does not connect it to the root)")

        expected = int(nodes["triCount"][j])
        if int(subset.shape[0]) != expected:
            shown = f"{int(subset.shape[0])}"
            raise HierFeatureError(
                f"view {view_index} node {j}: reconstructed triangle count "
                f"{shown} != record triCount {expected}")

        axis = int(nodes["axis"][j])
        left_child = int(children[j, 0])
        right_child = int(children[j, 1])
        if axis < 0:
            if left_child != -1 or right_child != -1:
                raise HierFeatureError(
                    f"view {view_index} node {j}: record is a leaf (axis < 0) but "
                    f"has children {left_child}, {right_child}")
            continue
        if left_child == -1 or right_child == -1:
            raise HierFeatureError(
                f"view {view_index} node {j}: record is internal (axis {axis}) but "
                f"has children {left_child}, {right_child}")

        mask = classify_triangle_sides(centroids[subset], axis,
                                       nodes["boxMin"][j], nodes["boxMax"][j],
                                       float(nodes["t"][j]))
        subsets[left_child] = subset[mask]
        subsets[right_child] = subset[~mask]

    resolved: List[np.ndarray] = []
    for j in range(count):
        subset = subsets[j]
        if subset is None:  # pragma: no cover - guarded by the loop above
            raise HierFeatureError(f"view {view_index} node {j}: no triangle subset")
        resolved.append(subset)
    return resolved


# ---------------------------------------------------------------------------
# Per-view training tensors
# ---------------------------------------------------------------------------


@dataclass
class ViewSamples:
    """Every training tensor for ONE view, in preorder (root first)."""

    view_index: int
    features: np.ndarray            # (N, 24) float32
    camera: np.ndarray              # (N, 12) float32
    parent_index: np.ndarray        # (N,) int64, -1 for the root
    depth: np.ndarray               # (N,) int64
    position_in_level: np.ndarray   # (N,) int64
    axis: np.ndarray                # (N,) int64, -1 for leaf records
    t: np.ndarray                   # (N,) float32
    is_leaf: np.ndarray             # (N,) float32
    cost: np.ndarray                # (N,) float32, +inf for unmeasured leaves
    sah_cost: np.ndarray            # (N,) float32
    headroom_pct: np.ndarray        # (N,) float32
    tri_count: np.ndarray           # (N,) int64
    ray_count: np.ndarray           # (N,) int64
    tri_index_sets: List[np.ndarray] = field(default_factory=list)
    #: Depth-1 baseline label: the view's ROOT ``(axis, t)`` -- the single-split
    #: root model's prediction target (contract §3.2).
    baseline_axis: int = -1
    baseline_t: float = 0.5
    applied_depth: int = 0
    footprint: float = 0.0
    root_ray_count: int = 0

    @property
    def node_count(self) -> int:
        return int(self.features.shape[0])


def build_view_samples(mesh: MeshTriangles,
                       views: np.ndarray,
                       nodes: np.ndarray,
                       view_index: int,
                       max_depth: int = HIER_MAX_DEPTH) -> ViewSamples:
    """
    Build every training tensor for one view: walk its preorder tree, re-derive
    the triangle subsets, assert each against the record's ``triCount``, and
    emit the frozen 24-float / 12-float vectors plus the labels and measured
    costs.
    """
    view = views[view_index]
    first = int(view["firstNodeIndex"])
    count = int(view["nodeCount"])
    view_nodes = nodes[first:first + count]

    centroids = mesh.triangle_centroids()
    subsets = reconstruct_triangle_subsets(view_nodes, mesh.triangle_count, centroids,
                                          view_index)

    scene_center = mesh.center
    scene_radius = float(mesh.bounding_radius)
    scene_volume = float(mesh.volume)
    camera = camera_from_pose_record(view["pose"])
    camera_vector = camera_feature_vector(camera, scene_center, scene_radius,
                                         float(view["footprint"]))

    root_ray_count = int(view_nodes["rayCount"][0]) if count else 0

    depth = view_nodes["depth"].astype(np.int64)
    position_in_level = np.zeros(count, dtype=np.int64)
    seen_per_level = np.zeros(int(depth.max()) + 1 if count else 1, dtype=np.int64)
    for j in range(count):
        level = int(depth[j])
        position_in_level[j] = seen_per_level[level]
        seen_per_level[level] += 1

    features = np.zeros((count, NODE_FEATURE_COUNT), dtype=np.float32)
    for j in range(count):
        features[j] = node_feature_vector(
            mesh.triangles[subsets[j]],
            view_nodes["boxMin"][j],
            view_nodes["boxMax"][j],
            camera,
            scene_center,
            scene_radius,
            scene_volume,
            int(depth[j]),
            int(view_nodes["rayCount"][j]),
            root_ray_count,
            max_depth=max_depth,
        )

    # `parent` is an unsigned sentinel-encoded index; widen to int64 BEFORE the
    # `where`, because NumPy 2 refuses to place -1 into a uint32 array.
    parent_as_int = view_nodes["parent"].astype(np.int64)
    parent_index = np.where(parent_as_int == HIER_INVALID_NODE, np.int64(-1),
                            parent_as_int).astype(np.int64)
    axis = view_nodes["axis"].astype(np.int64)
    t = view_nodes["t"].astype(np.float32)

    return ViewSamples(
        view_index=view_index,
        features=features,
        camera=np.repeat(camera_vector.reshape(1, -1), count, axis=0),
        parent_index=parent_index,
        depth=depth,
        position_in_level=position_in_level,
        axis=axis,
        t=t,
        is_leaf=view_nodes["isLeaf"].astype(np.float32),
        cost=view_nodes["cost"].astype(np.float32),
        sah_cost=view_nodes["sahCost"].astype(np.float32),
        headroom_pct=view_nodes["headroomPct"].astype(np.float32),
        tri_count=view_nodes["triCount"].astype(np.int64),
        ray_count=view_nodes["rayCount"].astype(np.int64),
        tri_index_sets=subsets,
        baseline_axis=int(axis[0]) if count else -1,
        baseline_t=float(t[0]) if count else 0.5,
        applied_depth=int(view["appliedDepth"]),
        footprint=float(view["footprint"]),
        root_ray_count=root_ray_count,
    )


def build_dataset_samples(hier_path: Union[str, Path],
                          mesh_path: Union[str, Path],
                          view_indices: Optional[Sequence[int]] = None,
                          max_depth: int = HIER_MAX_DEPTH) -> List[ViewSamples]:
    """
    Load a ``.hier`` file plus its source OBJ and build per-view samples.

    ``view_indices`` selects a subset of views (default: all), which is how the
    trainer's held-out split is applied without re-reading the mesh.
    """
    header, views, nodes = load_hier_dataset(hier_path)
    mesh = load_obj_mesh(mesh_path)
    indices = (range(header.view_count) if view_indices is None
               else [int(i) for i in view_indices])
    samples: List[ViewSamples] = []
    for i in indices:
        if i < 0 or i >= header.view_count:
            raise HierFeatureError(
                f"view index {i} is out of range [0, {header.view_count})")
        samples.append(build_view_samples(mesh, views, nodes, i, max_depth=max_depth))
    return samples


def stack_view_samples(samples: Sequence[ViewSamples]) -> dict:
    """Concatenate per-view samples into flat training tensors (nodes of all views)."""
    if not samples:
        raise HierFeatureError("no views to stack")
    return {
        "features": np.concatenate([s.features for s in samples], axis=0),
        "camera": np.concatenate([s.camera for s in samples], axis=0),
        "parent_index": np.concatenate([s.parent_index for s in samples], axis=0),
        "depth": np.concatenate([s.depth for s in samples], axis=0),
        "position_in_level": np.concatenate([s.position_in_level for s in samples], axis=0),
        "axis": np.concatenate([s.axis for s in samples], axis=0),
        "t": np.concatenate([s.t for s in samples], axis=0),
        "is_leaf": np.concatenate([s.is_leaf for s in samples], axis=0),
        "cost": np.concatenate([s.cost for s in samples], axis=0),
        "view_of_node": np.concatenate([
            np.full(s.node_count, s.view_index, dtype=np.int64) for s in samples]),
    }


def main(argv=None) -> int:
    """
    Read-only smoke entry point:
    ``python tools/training/nosp_hier_features.py <path.hier> <mesh.obj>``.

    Prints, per view, the node count, the reconstruction assertion outcome and a
    checksum of the emitted feature block. Exit 0 on success, 2 on usage error,
    3 when an input cannot be read.
    """
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: python tools/training/nosp_hier_features.py <path.hier> <mesh.obj>",
              file=sys.stderr)
        return 2
    try:
        samples = build_dataset_samples(args[0], args[1])
    except (ValueError, OSError) as exc:
        print(f"[hier-features] FAILED: {exc}", file=sys.stderr)
        return 3

    node_total = 0
    for sample in samples:
        node_total += sample.node_count
        checksum = float(sample.features.astype(np.float64).sum())
        internal = int(np.count_nonzero(sample.axis >= 0))
        print(f"[hier-features] view {sample.view_index}: nodes={sample.node_count} "
              f"internal={internal} leaves={sample.node_count - internal} "
              f"appliedDepth={sample.applied_depth} "
              f"rootRays={sample.root_ray_count} "
              f"baseline=(axis={sample.baseline_axis}, t={sample.baseline_t:.6f}) "
              f"triCountsReconstructed={len(sample.tri_index_sets)} "
              f"featureSum={checksum:.6f}")
    print(f"[hier-features] views={len(samples)} nodes={node_total} "
          f"featureDim={NODE_FEATURE_COUNT} cameraDim={CAMERA_FEATURE_COUNT} "
          f"maxDepth={HIER_MAX_DEPTH}")
    return 0


if __name__ == "__main__":  # pragma: no cover - CLI smoke path
    raise SystemExit(main())
