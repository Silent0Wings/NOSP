"""
`.nospvis` v1 reader / writer: per-view, per-unit visibility labels for the SVM
curved occlusion split (plan_svm_curved_occlusion_split.md Stage 1 Item 2).

Byte-for-byte mirror of include/nosp/spatial/VisibilityLabelFile.hpp (the C++
header documents the layout). The reader checks magic, version, exact size and
the zlib CRC32 of the payload.

    from svm_surface_dataset import read_labels, write_labels, view_splits
    d = read_labels("labels_tri.nospvis")
    d.pixels      # (V, U) uint32
    d.flags       # (V, U) uint8   bit0 frustum, bit1 front-facing
    d.points      # (U, 3) float32 world centroids
    d.eyes        # (V, 3) float32 camera positions
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Tuple

import numpy as np

MAGIC = b"NOSPVIS1"
VERSION = 1
HEADER_BYTES = 192
FLAG_FRUSTUM = 0x1
FLAG_FRONT_FACING = 0x2

# magic, version, unitKind, unitCount, viewCount, resolution, trianglesPerCluster,
# meshTriangleCount, centre xyz, radius, fovy, near, far, seed, sha[64], crc
_HEADER_FMT = "<8s7I3f4fQ64sI"
assert struct.calcsize(_HEADER_FMT) <= HEADER_BYTES


def record_dtype(units: int) -> np.dtype:
    """Packed per-view record (56 + 5U bytes)."""
    return np.dtype([("pose", "<f4", (7,)), ("forward", "<f4", (3,)), ("view_index", "<u4"),
                     ("reserved", "<u4"), ("covered", "<u8"), ("pixels", "<u4", (units,)),
                     ("flags", "u1", (units,))])


@dataclass
class VisLabels:
    unit_kind: int                 # 0 = triangle, 1 = cluster
    resolution: int
    triangles_per_cluster: int
    mesh_triangle_count: int
    frame_center: np.ndarray       # (3,)
    frame_radius: float
    fovy_deg: float
    near: float
    far: float
    seed: int
    mesh_sha256: str
    points: np.ndarray             # (U, 3) float32
    areas: np.ndarray              # (U,) float32
    pose: np.ndarray               # (V, 7) float32
    forward: np.ndarray            # (V, 3) float32
    view_index: np.ndarray         # (V,) uint32
    covered: np.ndarray            # (V,) uint64
    pixels: np.ndarray             # (V, U) uint32
    flags: np.ndarray              # (V, U) uint8
    payload_crc32: int = 0
    extra: Dict = field(default_factory=dict)

    @property
    def units(self) -> int:
        return int(self.points.shape[0])

    @property
    def views(self) -> int:
        return int(self.pose.shape[0])

    @property
    def eyes(self) -> np.ndarray:
        return self.pose[:, :3]

    def normalized_points(self) -> np.ndarray:
        """x~ = (x - c) / R_b, float64."""
        return (self.points.astype(np.float64) - self.frame_center) / self.frame_radius

    def view_terms(self) -> Tuple[np.ndarray, np.ndarray]:
        """omega (V, 3) and rho (V,) of every camera position, float64."""
        d = self.eyes.astype(np.float64) - self.frame_center
        ln = np.linalg.norm(d, axis=1)
        ln = np.maximum(ln, 1e-12)
        return d / ln[:, None], np.log(ln / self.frame_radius)

    def front_facing(self) -> np.ndarray:
        return (self.flags & FLAG_FRONT_FACING) != 0

    def visible(self) -> np.ndarray:
        return self.pixels > 0


def read_labels(path) -> VisLabels:
    raw = Path(path).read_bytes()
    if len(raw) < HEADER_BYTES:
        raise ValueError(f"{path}: shorter than the header")
    h = struct.unpack_from(_HEADER_FMT, raw, 0)
    magic, version, kind, units, views, res, tpc, mtc = h[:8]
    cx, cy, cz, radius, fovy, near, far = h[8:15]
    seed, sha, crc = h[15], h[16], h[17]
    if magic != MAGIC or version != VERSION or kind not in (0, 1):
        raise ValueError(f"{path}: bad magic / version / unit kind")
    dt = record_dtype(units)
    expected = HEADER_BYTES + 16 * units + views * dt.itemsize
    if len(raw) != expected:
        raise ValueError(f"{path}: size {len(raw)} != expected {expected}")
    if zlib.crc32(raw[HEADER_BYTES:]) & 0xFFFFFFFF != crc:
        raise ValueError(f"{path}: CRC mismatch")
    off = HEADER_BYTES
    points = np.frombuffer(raw, "<f4", 3 * units, off).reshape(units, 3).copy()
    off += 12 * units
    areas = np.frombuffer(raw, "<f4", units, off).copy()
    off += 4 * units
    rec = np.frombuffer(raw, dt, views, off)
    return VisLabels(
        unit_kind=kind, resolution=res, triangles_per_cluster=tpc, mesh_triangle_count=mtc,
        frame_center=np.array([cx, cy, cz], np.float64), frame_radius=float(radius),
        fovy_deg=float(fovy), near=float(near), far=float(far), seed=int(seed),
        mesh_sha256=sha.rstrip(b"\0").decode("ascii", "replace"), points=points, areas=areas,
        pose=rec["pose"].copy(), forward=rec["forward"].copy(), view_index=rec["view_index"].copy(),
        covered=rec["covered"].copy(), pixels=rec["pixels"].copy(), flags=rec["flags"].copy(),
        payload_crc32=crc)


def write_labels(path, d: VisLabels) -> int:
    """Writes `d`; returns the payload CRC32. Mirrors VisibilityLabelFile::Write."""
    units, views = d.units, d.views
    dt = record_dtype(units)
    rec = np.zeros(views, dt)
    rec["pose"], rec["forward"], rec["view_index"] = d.pose, d.forward, d.view_index
    rec["covered"], rec["pixels"], rec["flags"] = d.covered, d.pixels, d.flags
    payload = (np.ascontiguousarray(d.points, "<f4").tobytes() + np.ascontiguousarray(d.areas, "<f4").tobytes()
               + rec.tobytes())
    crc = zlib.crc32(payload) & 0xFFFFFFFF
    sha = d.mesh_sha256.encode("ascii")[:64].ljust(64, b"\0")
    c = d.frame_center
    head = struct.pack(_HEADER_FMT, MAGIC, VERSION, d.unit_kind, units, views, d.resolution,
                       d.triangles_per_cluster, d.mesh_triangle_count, float(c[0]), float(c[1]),
                       float(c[2]), d.frame_radius, d.fovy_deg, d.near, d.far, d.seed, sha, crc)
    Path(path).write_bytes(head.ljust(HEADER_BYTES, b"\0") + payload)
    return crc


# -- splits ---------------------------------------------------------------------

def view_splits(d: VisLabels, split: str, val_frac: float = 0.1, seed: int = 0) -> Dict[str, np.ndarray]:
    """Region holdouts (plan §5 Stage 2 Item 4; owner: hold out by region, not at random).

    cap    : unit view direction y > 0.7 held out (`cap_holdout` convention)
    wedge  : azimuth atan2(z, x) in [0, 60) degrees held out
    Val = `val_frac` of the remaining (training-region) views, at random (seeded).
    Returns index arrays {"train", "val", "test"}.
    """
    omega, _ = d.view_terms()
    if split == "cap":
        held = omega[:, 1] > 0.7
    elif split == "wedge":
        az = np.degrees(np.arctan2(omega[:, 2], omega[:, 0])) % 360.0
        held = az < 60.0
    else:
        raise ValueError(f"unknown split {split!r} (cap | wedge)")
    test = np.flatnonzero(held)
    rest = np.flatnonzero(~held)
    rng = np.random.default_rng(seed)
    perm = rng.permutation(rest)
    n_val = max(1, int(round(val_frac * len(rest)))) if len(rest) > 1 else 0
    return {"train": np.sort(perm[n_val:]), "val": np.sort(perm[:n_val]), "test": test}


# -- exact scores (numpy mirror of NearFarSplitScore / OcclusionSplitOracle) -----

def pixel_loss_and_skip(f: np.ndarray, pixels: np.ndarray, ff: np.ndarray, tau: float) -> Tuple[float, float]:
    """P and S_ff of one view for the cut `near <=> f >= tau`."""
    far = f < tau
    covered = pixels.sum(dtype=np.float64)
    p = float(pixels[far].sum(dtype=np.float64) / covered) if covered > 0 else 0.0
    nff = int(ff.sum())
    s = float((far & ff).sum() / nff) if nff else 0.0
    return p, s
