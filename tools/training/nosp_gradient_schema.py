"""
Partitioner-gradient record reader (tools/training/nosp_gradient_schema.py).

Reader for what `src/tools/PartitionerGradientMain.cpp` actually writes: the
`records.bin` of one collected directory (variant x workload-pair). There is NO
`.nospgrad` container yet (the parent plan's framing is not implemented); this
module reads the real `NSPGRD01` record stream and names itself accordingly.
When the container is added the payload is meant to be the same, so only the
framing code here should change.

Layout (little-endian, `#pragma pack(1)`), mirrored from PartitionerGradientMain.cpp:

    RecordHeader  922 bytes: magic "NSPGRD01", u32 version, variant, cellCount,
                  slotCount, poseCount, levelCount, directions, rays,
                  lookOffsetCount, lookAzimuths; f64 ct, ci, cn, co; u64 meshHash;
                  f32 radiusScales[8]; char slotLabels[16][48];
                  u16 slotEntrantIds[16]; u16 pad
    poseCount x { PoseRecordDisk (36 B), CellCountsDisk[cell*slot] (32 B each),
                  CellCountsDisk overhead[cell], CellLabelDisk ray[cell] (18 B),
                  CellLabelDisk cull[cell] }
    u32 CRC32 (zlib.crc32) over every byte before it

Per-slot costs ARE recoverable: the raw counters of every (pose, cell, slot)
are stored, so  cost_ray = ct*nodes + ci*tris,  cost_cull = cn*nodes + co*objs
(each + the slot-independent per-cell overhead) is recomputed here with any
weights, exactly as `BlockCost` in PartitionerGradientLabeler.cpp does.

Not stored: slot status (Ok / uncounted / not-applicable). A slot that the
bucket could not count has zero counters, which the C++ argmin would then pick
as free; `valid_slot_mask` therefore reports slots whose counters are all zero
on every pose as INVALID (heuristic; see the Model 4 notes).
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import numpy as np

PathLike = Union[str, Path]

MAGIC = b"NSPGRD01"
CURRENT_VERSION = 1
MAX_SLOTS = 16
MAX_LEVELS = 8
LABEL_BYTES = 48

VARIANT_NAMES = {0: "whole-view", 1: "mesh-chunks", 2: "frustum-cells"}
WORKLOADS = ("W_ray", "W_cull")

# struct format of RecordHeader (packed, little-endian).
HEADER_FORMAT = (
    "<8s10I4dQ" + f"{MAX_LEVELS}f" + f"{MAX_SLOTS * LABEL_BYTES}s" + f"{MAX_SLOTS}H" + "H"
)
HEADER_SIZE = 922
assert struct.calcsize(HEADER_FORMAT) == HEADER_SIZE, (
    f"RecordHeader size {struct.calcsize(HEADER_FORMAT)} != {HEADER_SIZE}"
)

POSE_DTYPE = np.dtype(
    [
        ("pos", "<f4", (3,)),
        ("target", "<f4", (3,)),
        ("distance", "<f4"),
        ("depthLevel", "u1"),
        ("lookOffsetIdx", "u1"),
        ("lookAzimuthIdx", "<u2"),
        ("poseId", "<u4"),
    ]
)
COUNTS_DTYPE = np.dtype(
    [("rayNode", "<u8"), ("rayTri", "<u8"), ("cullNode", "<u8"), ("cullObj", "<u8")]
)
LABEL_DTYPE = np.dtype(
    [("winner", "<u2"), ("tieMask", "<u4"), ("marginPct", "<f4"), ("oracleCost", "<f8")]
)
# Asserts match sizeof() of the C++ structs under pack(1).
assert POSE_DTYPE.itemsize == 36, POSE_DTYPE.itemsize
assert COUNTS_DTYPE.itemsize == 32, COUNTS_DTYPE.itemsize
assert LABEL_DTYPE.itemsize == 18, LABEL_DTYPE.itemsize


class GradientFormatError(ValueError):
    """A records.bin that does not match the NSPGRD01 layout or fails its CRC."""


@dataclass(frozen=True)
class GradientDataset:
    """One decoded records.bin. Arrays are indexed [pose, cell, slot, ...]."""

    path: Path
    sha256: str
    version: int
    variant: int
    cell_count: int
    slot_count: int
    pose_count: int
    level_count: int
    directions: int
    rays: int
    look_offset_count: int
    look_azimuths: int
    weights: Dict[str, float]  # ct, ci, cn, co
    mesh_hash: int
    radius_scales: np.ndarray  # [levelCount] f32
    slot_labels: Tuple[str, ...]
    slot_entrant_ids: Tuple[int, ...]
    poses: np.ndarray          # [P] POSE_DTYPE
    counts: np.ndarray         # [P, C, n] COUNTS_DTYPE
    overhead: np.ndarray       # [P, C] COUNTS_DTYPE
    ray_labels: np.ndarray     # [P, C] LABEL_DTYPE
    cull_labels: np.ndarray    # [P, C] LABEL_DTYPE

    @property
    def variant_name(self) -> str:
        return VARIANT_NAMES.get(self.variant, f"unknown-{self.variant}")

    def costs(self, workload: str, weights: Optional[Dict[str, float]] = None) -> np.ndarray:
        """Per-slot cost [P, C, n] float64, overhead included (BlockCost)."""
        w = dict(self.weights)
        if weights:
            w.update(weights)
        if workload == "W_ray":
            nodes = self.counts["rayNode"].astype(np.float64) + self.overhead["rayNode"][..., None]
            leaf = self.counts["rayTri"].astype(np.float64) + self.overhead["rayTri"][..., None]
            return w["ct"] * nodes + w["ci"] * leaf
        if workload == "W_cull":
            nodes = self.counts["cullNode"].astype(np.float64) + self.overhead["cullNode"][..., None]
            leaf = self.counts["cullObj"].astype(np.float64) + self.overhead["cullObj"][..., None]
            return w["cn"] * nodes + w["co"] * leaf
        raise ValueError(f"unknown workload {workload!r}; expected one of {WORKLOADS}")

    def winners(self, workload: str) -> np.ndarray:
        """Stored C++ argmin labels [P, C] (uint16)."""
        lab = self.ray_labels if workload == "W_ray" else self.cull_labels
        return lab["winner"]

    def valid_slot_mask(self) -> np.ndarray:
        """[n] bool. False for slots whose counters are zero on every pose and cell."""
        total = np.zeros(self.slot_count, dtype=np.uint64)
        for name in COUNTS_DTYPE.names:
            total = total + self.counts[name].sum(axis=(0, 1), dtype=np.uint64)
        return total > 0


def _per_pose_dtype(cells: int, slots: int) -> np.dtype:
    return np.dtype(
        [
            ("pose", POSE_DTYPE),
            ("counts", COUNTS_DTYPE, (cells * slots,)),
            ("overhead", COUNTS_DTYPE, (cells,)),
            ("ray", LABEL_DTYPE, (cells,)),
            ("cull", LABEL_DTYPE, (cells,)),
        ]
    )


def read_gradient_records(path: PathLike) -> GradientDataset:
    """Read and strictly validate a records.bin (or a directory containing one)."""
    p = Path(path)
    if p.is_dir():
        p = p / "records.bin"
    try:
        data = p.read_bytes()
    except OSError as exc:
        raise GradientFormatError(f"{p}: cannot read: {exc}") from exc
    if len(data) < HEADER_SIZE + 4:
        raise GradientFormatError(f"{p}: too small to be a record stream ({len(data)} bytes)")

    stored = struct.unpack_from("<I", data, len(data) - 4)[0]
    actual = zlib.crc32(data[:-4]) & 0xFFFFFFFF
    if stored != actual:
        raise GradientFormatError(
            f"{p}: CRC32 mismatch (stored {stored:08x}, computed {actual:08x}): truncated or edited"
        )

    f = struct.unpack_from(HEADER_FORMAT, data, 0)
    if f[0] != MAGIC:
        raise GradientFormatError(f"{p}: bad magic {f[0]!r}")
    (version, variant, cells, slots, poses, levels, directions, rays, look_n, look_az) = f[1:11]
    ct, ci, cn, co = f[11:15]
    mesh_hash = f[15]
    radius = np.asarray(f[16:16 + MAX_LEVELS], dtype=np.float32)
    labels_raw = f[16 + MAX_LEVELS]
    ids = f[17 + MAX_LEVELS:17 + MAX_LEVELS + MAX_SLOTS]
    if version != CURRENT_VERSION:
        raise GradientFormatError(f"{p}: unsupported version {version}")
    if slots > MAX_SLOTS or levels > MAX_LEVELS:
        raise GradientFormatError(f"{p}: header claims {slots} slots / {levels} levels beyond the layout")
    if cells == 0 or slots == 0:
        raise GradientFormatError(f"{p}: zero cells or slots")

    dt = _per_pose_dtype(cells, slots)
    payload = len(data) - 4 - HEADER_SIZE
    if payload != dt.itemsize * poses:
        raise GradientFormatError(
            f"{p}: payload {payload} B != poseCount {poses} x per-pose {dt.itemsize} B"
        )
    rec = np.frombuffer(data, dtype=dt, count=poses, offset=HEADER_SIZE)
    slot_labels = tuple(
        labels_raw[i * LABEL_BYTES:(i + 1) * LABEL_BYTES].split(b"\0", 1)[0].decode("utf-8", "replace")
        for i in range(slots)
    )
    if np.any(~np.isfinite(rec["pose"]["pos"])) or np.any(~np.isfinite(rec["pose"]["target"])):
        raise GradientFormatError(f"{p}: non-finite pose")
    winners_max = max(int(rec["ray"]["winner"].max(initial=0)), int(rec["cull"]["winner"].max(initial=0)))
    if winners_max >= slots:
        raise GradientFormatError(f"{p}: winner slot {winners_max} >= slotCount {slots}")

    return GradientDataset(
        path=p,
        sha256=hashlib.sha256(data).hexdigest(),
        version=version,
        variant=variant,
        cell_count=cells,
        slot_count=slots,
        pose_count=poses,
        level_count=levels,
        directions=directions,
        rays=rays,
        look_offset_count=look_n,
        look_azimuths=look_az,
        weights={"ct": ct, "ci": ci, "cn": cn, "co": co},
        mesh_hash=mesh_hash,
        radius_scales=radius[:levels].copy(),
        slot_labels=slot_labels,
        slot_entrant_ids=tuple(int(v) for v in ids[:slots]),
        poses=rec["pose"].copy(),
        counts=rec["counts"].reshape(poses, cells, slots).copy(),
        overhead=rec["overhead"].copy(),
        ray_labels=rec["ray"].copy(),
        cull_labels=rec["cull"].copy(),
    )
