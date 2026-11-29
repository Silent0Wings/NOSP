"""
Idea 166 (real scene harness): the scene layout. Pure functions, no GPU. Copied into idea 229 from idea 169's
scripts/scene_layout.py (no import from idea 169 at run time). Idea 229's flow reads the layouts of idea 166 with
read_layout (checks the sha256 and the layout's own rules) and reads idea 169's scene texts by path.

The pool is the nine merged meshes of idea 95 (T100k_1..3, T250k_1..3, T500k_1..3), read by path and checked by
sha256 from idea 95's manifest. Each mesh's rig centre and unit radius come from idea 101's recorded source
(read only, pinned). The layout is seeded and written once per scene size: S10 (10 objects), S40 (40), S160 (160).

Placement rule (plan section 1.2, with the owner's answers of 2026-11-19):
- grid: S10 = 2 rows x 5 columns, S40 = 4 x 10, S160 = 8 x 20; cell side = 2.6 x R_ref, where R_ref is the largest
  bounding-sphere radius of the pool (one cell size for every object, so the grid stays regular);
- object i sits in cell i, moved by a seeded jitter of at most 0.25 cell in x and z;
- yaw: a seeded angle in [0, 2 pi) about the up axis; no scaling;
- geometry: a seeded assignment of the nine meshes, balanced to within one copy;
- lowest point of each object on the ground plane y = 0;
- no overlap: two objects' bounding spheres keep a gap of at least 0.1 x R_ref. An object whose draw overlaps an object
  already placed is re-drawn with the next value of the same seeded stream; the re-draw counts are recorded.

Transform of an object (row-major 4 x 4): M = T(p) . RotY(yaw) . T(-rig), with p = (px, rig_y - ymin, pz). The rig
centre maps to p, which is also the centre of the object's bounding sphere; the sphere radius is the mesh's radius
about its rig centre.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from seeded import SeededStream

sys.path.insert(0, str(Path(__file__).resolve().parent))

HERE = Path(__file__).resolve().parents[1]
REPO = Path(__file__).resolve().parents[3]

LAYOUT_SEED = 20261119
POOL = ["T100k_1", "T100k_2", "T100k_3", "T250k_1", "T250k_2", "T250k_3", "T500k_1", "T500k_2", "T500k_3"]
SIZES: Dict[str, Tuple[int, int, int]] = {"S10": (10, 2, 5), "S40": (40, 4, 10), "S160": (160, 8, 20)}
CELL_FRAC = 2.6
JITTER_FRAC = 0.25
GAP_FRAC = 0.1
MAX_ATTEMPTS = 1000

MANIFEST = "playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/manifest.json"
IDEA101_STATE = "playground/_output/101_occlusion_query_skip/full/state.json"


def sha256_file(path: Path) -> str:
    """SHA-256 of a file, read in 1 MB chunks."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sha256(obj: Any) -> str:
    """SHA-256 of the canonical JSON text of an object."""
    text = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_obj_vertices(path: Path) -> np.ndarray:
    """(n, 3) float64 positions of the 'v' lines of an OBJ file."""
    rows = []
    with open(path, "rb") as f:
        for line in f:
            if line.startswith(b"v "):
                parts = line.split()
                rows.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if not rows:
        raise ValueError(f"{path} has no vertices")
    return np.asarray(rows, dtype=np.float64)


def load_pool(repo: Path = REPO, check_sha: bool = True) -> Dict[str, Dict[str, Any]]:
    """Per mesh: path, sha256, triangles, rig centre, unit radius, local box, bounding-sphere radius about the rig.

    Raises ValueError when a file is missing or its sha256 is not the manifest's (a pool that changed is not used)."""
    manifest = json.loads((repo / MANIFEST).read_text(encoding="utf-8"))
    state = json.loads((repo / IDEA101_STATE).read_text(encoding="utf-8"))
    src = state["stages"]["source"]["outputs"]["meshes"]
    pool: Dict[str, Dict[str, Any]] = {}
    for name in POOL:
        if name not in manifest["merged"] or name not in src:
            raise ValueError(f"{name} is not in idea 95's manifest and idea 101's source")
        entry = manifest["merged"][name]
        path = repo / entry["path"]
        if not path.is_file():
            raise ValueError(f"{name}: {entry['path']} is missing")
        if check_sha and sha256_file(path) != entry["sha256"]:
            raise ValueError(f"{name}: sha256 differs from the manifest")
        verts = read_obj_vertices(path)
        rig = np.asarray(src[name]["rig_centre"], dtype=np.float64)
        radius = float(np.max(np.linalg.norm(verts - rig, axis=1)))
        pool[name] = {
            "path": entry["path"],
            "sha256": entry["sha256"],
            "triangles": int(entry["triangles"]),
            "rig_centre": rig.tolist(),
            "unit_radius": float(src[name]["unit_radius"]),
            "box_min": verts.min(axis=0).tolist(),
            "box_max": verts.max(axis=0).tolist(),
            "radius": radius,
        }
    return pool


def rot_y(theta: float) -> np.ndarray:
    """4 x 4 rotation about the up axis by theta radians."""
    c, s = math.cos(theta), math.sin(theta)
    return np.array([[c, 0.0, s, 0.0], [0.0, 1.0, 0.0, 0.0], [-s, 0.0, c, 0.0], [0.0, 0.0, 0.0, 1.0]])


def translate(v: Sequence[float]) -> np.ndarray:
    """4 x 4 translation by v."""
    m = np.eye(4)
    m[:3, 3] = v
    return m


def object_transform(rig: Sequence[float], ymin_rel: float, px: float, pz: float, yaw: float) -> np.ndarray:
    """M = T(p) . RotY(yaw) . T(-rig) with p = (px, rig_y - ymin, pz); ymin is the mesh's lowest local y."""
    rig = np.asarray(rig, dtype=np.float64)
    p = np.array([px, rig[1] - ymin_rel, pz])
    return translate(p) @ rot_y(yaw) @ translate(-rig)


def rig_point(M: np.ndarray, rig: Sequence[float]) -> List[float]:
    """World position of the mesh's rig centre (the centre of its bounding sphere)."""
    return (M @ np.array([*rig, 1.0]))[:3].tolist()


def world_box(m: np.ndarray, box_min: Sequence[float], box_max: Sequence[float]) -> Tuple[List[float], List[float]]:
    """Axis-aligned box of a local box after the transform m."""
    lo, hi = np.array(box_min, dtype=np.float64), np.array(box_max, dtype=np.float64)
    corners = np.array([[x, y, z, 1.0] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    w = (m @ corners.T).T[:, :3]
    return w.min(axis=0).tolist(), w.max(axis=0).tolist()


def grid_geometry(n: int, rows: int, cols: int, r_ref: float) -> Tuple[float, List[Tuple[float, float]]]:
    """Cell side and the centre of each cell (object i in cell i), grid centred on the origin."""
    if rows * cols != n:
        raise ValueError(f"{rows} x {cols} cells do not hold {n} objects")
    cell = CELL_FRAC * r_ref
    centres = [((c - (cols - 1) / 2.0) * cell, (r - (rows - 1) / 2.0) * cell) for r in range(rows) for c in range(cols)]
    return cell, centres


def assign_geometries(seed: int, n: int, k_geom: int) -> List[int]:
    """A seeded assignment of the geometries, balanced to within one copy."""
    rng = SeededStream(seed)
    slots = [i % k_geom for i in range(n)]
    order = rng.permutation(n)
    geom_of = [0] * n
    for slot, obj in enumerate(order):
        geom_of[int(obj)] = slots[slot]
    return geom_of


def overlaps(objs: Sequence[Dict[str, Any]], gap: float) -> List[Tuple[int, int]]:
    """Pairs of objects whose bounding spheres come closer than radius_i + radius_j + gap."""
    bad = []
    for i in range(len(objs)):
        for j in range(i + 1, len(objs)):
            a, b = objs[i], objs[j]
            d = math.dist(a["sphere"]["centre"], b["sphere"]["centre"])
            if d < a["sphere"]["radius"] + b["sphere"]["radius"] + gap:
                bad.append((i, j))
    return bad


def build_layout(size: str, pool: Dict[str, Dict[str, Any]], seed: int = LAYOUT_SEED) -> Dict[str, Any]:
    """The scene file's content for one size (no hash yet): objects with transform, sphere and boxes.

    Objects are placed in cell order. Each object draws its jitter and yaw from one seeded stream; a draw that
    overlaps an object already placed is re-drawn with the next value of the stream (the count is recorded)."""
    if size not in SIZES:
        raise ValueError(f"unknown size {size}")
    n, rows, cols = SIZES[size]
    names = POOL
    r_ref = max(pool[m]["radius"] for m in names)
    gap = GAP_FRAC * r_ref
    cell, centres = grid_geometry(n, rows, cols, r_ref)
    geom_of = assign_geometries(seed, n, len(names))
    rng = SeededStream(seed)
    objs: List[Dict[str, Any]] = []
    redraws: List[int] = []
    for i in range(n):
        pm = pool[names[geom_of[i]]]
        cx, cz = centres[i]
        for tries in range(MAX_ATTEMPTS):
            jx = rng.uniform(-JITTER_FRAC, JITTER_FRAC) * cell
            jz = rng.uniform(-JITTER_FRAC, JITTER_FRAC) * cell
            yaw = rng.uniform(0.0, 2.0 * math.pi)
            M = object_transform(pm["rig_centre"], pm["box_min"][1], cx + jx, cz + jz, yaw)
            cand = {"sphere": {"centre": rig_point(M, pm["rig_centre"]), "radius": pm["radius"]}}
            if not any(math.dist(cand["sphere"]["centre"], o["sphere"]["centre"])
                       < cand["sphere"]["radius"] + o["sphere"]["radius"] + gap for o in objs):
                break
        else:
            raise ValueError(f"{size}: object {i} has no free place in {MAX_ATTEMPTS} draws")
        redraws.append(tries)
        wmin, wmax = world_box(M, pm["box_min"], pm["box_max"])
        objs.append({
            "id": i, "mesh": names[geom_of[i]], "cell": [i // cols, i % cols], "yaw": yaw,
            "transform": M.tolist(), "sphere": cand["sphere"],
            "box_world": {"min": wmin, "max": wmax}, "triangles": pm["triangles"],
        })
    counts = {m: sum(1 for o in objs if o["mesh"] == m) for m in names}
    if max(counts.values()) - min(counts.values()) > 1:
        raise ValueError(f"{size}: geometry counts are not balanced: {counts}")
    lo = [min(o["box_world"]["min"][a] for o in objs) for a in range(3)]
    hi = [max(o["box_world"]["max"][a] for o in objs) for a in range(3)]
    return {
        "size": size, "objects_n": n, "grid": {"rows": rows, "cols": cols, "cell_side": cell},
        "layout_seed": int(seed), "redraws_per_object": redraws, "redraws_total": int(sum(redraws)),
        "r_ref": r_ref, "gap": gap, "jitter_frac": JITTER_FRAC,
        "pool": {m: {"sha256": pool[m]["sha256"], "path": pool[m]["path"], "triangles": pool[m]["triangles"],
                     "radius": pool[m]["radius"], "rig_centre": pool[m]["rig_centre"], "unit_radius": pool[m]["unit_radius"],
                     "box_min": pool[m]["box_min"], "box_max": pool[m]["box_max"]} for m in names},
        "geometry_counts": counts,
        "triangles_total": int(sum(o["triangles"] for o in objs)),
        "scene_box": {"min": lo, "max": hi},
        "objects": objs,
    }


def finish_layout(layout: Dict[str, Any]) -> Dict[str, Any]:
    """Adds sha256 over the canonical JSON (the field itself excluded)."""
    body = {k: v for k, v in layout.items() if k != "sha256"}
    body["sha256"] = canonical_sha256(body)
    return body


def check_layout(layout: Dict[str, Any]) -> List[str]:
    """Problems found in a finished layout (empty when it is sound)."""
    problems = []
    body = {k: v for k, v in layout.items() if k != "sha256"}
    if canonical_sha256(body) != layout.get("sha256"):
        problems.append("sha256 does not match the content")
    objs = layout["objects"]
    if len(objs) != layout["objects_n"]:
        problems.append("object count differs from the size")
    if overlaps(objs, layout["gap"]):
        problems.append("two bounding spheres overlap")
    for o in objs:
        M = np.asarray(o["transform"])
        if M.shape != (4, 4) or not np.allclose(M[3], [0.0, 0.0, 0.0, 1.0]):
            problems.append(f"object {o['id']}: transform is not a 4 x 4 affine matrix")
        ys = o["box_world"]["min"][1]
        if abs(ys) > 1e-6:
            problems.append(f"object {o['id']}: lowest point is at y={ys:.6g}, not 0")
    tri = sum(o["triangles"] for o in objs)
    if tri != layout["triangles_total"]:
        problems.append("triangle total differs from the objects")
    return problems


def write_layout(layout: Dict[str, Any], path: Path) -> str:
    """Writes the layout with its sha256 and returns the sha256."""
    finished = finish_layout(layout)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(finished, indent=1), encoding="utf-8")
    return finished["sha256"]


def read_layout(path: Path, expect_sha: Optional[str] = None) -> Dict[str, Any]:
    """Reads a layout file and raises ValueError when its sha256 or its own rules fail."""
    layout = json.loads(path.read_text(encoding="utf-8"))
    if expect_sha is not None and layout.get("sha256") != expect_sha:
        raise ValueError(f"{path.name}: sha256 differs from the pin")
    problems = check_layout(layout)
    if problems:
        raise ValueError(f"{path.name}: " + "; ".join(problems))
    return layout
