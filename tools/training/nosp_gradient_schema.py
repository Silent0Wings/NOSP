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

Version 2 (`nosp_partitioner_gradient --pairs`, partitioner-gradient-algorithm-depth,
mirrored from include/nosp/spatial/GradientRecordsV2.hpp): slots are
(entrant, rung) PAIRS, up to 32. The header is 2368 bytes and adds the entrant
table (ids, depth knob, default rung, ladder length) and per slot: entrant id,
ladder rung index, requested knob value, measured effective depth, flags (bit 0
default rung, bit 1 measured) and exported-tree memory. Each pose adds, after the
W_cull labels, `bestRungPerEntrant` for W_ray then W_cull: cellCount x
entrantCount u8, the ladder rung index with the lowest cost for that entrant in
that cell (also when the entrant did not win). `winner` / `tieMask` are over pair
slots; the algorithm winner is `slot_entrant_ids[winner]`. Version 1 stays
readable: its `slot_rungs` are all 0 and `best_rung_*` are None.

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
VERSION_PAIRS = 2
SUPPORTED_VERSIONS = (CURRENT_VERSION, VERSION_PAIRS)
MAX_SLOTS = 16
MAX_PAIR_SLOTS = 32
MAX_ENTRANTS = 16
SLOT_FLAG_DEFAULT_RUNG = 1
SLOT_FLAG_MEASURED = 2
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

# RecordHeaderV2 (pack(1)): the v1 prefix through radiusScales, then the entrant
# table and the per-pair-slot tables. Size pinned against the C++ static_assert.
HEADER_FORMAT_V2 = (
    "<8s10I4dQ" + f"{MAX_LEVELS}f" + "II"
    + f"{MAX_ENTRANTS}H" * 4
    + f"{MAX_PAIR_SLOTS * LABEL_BYTES}s"
    + f"{MAX_PAIR_SLOTS}H" * 5
    + f"{MAX_PAIR_SLOTS}Q"
)
HEADER_SIZE_V2 = 2368
assert struct.calcsize(HEADER_FORMAT_V2) == HEADER_SIZE_V2, (
    f"RecordHeaderV2 size {struct.calcsize(HEADER_FORMAT_V2)} != {HEADER_SIZE_V2}"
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
    # ---- version 2 (pair slots). For a v1 file: rungs 0, no entrant table, None. ----
    slot_rungs: Tuple[int, ...] = ()            # [n] rung index in the entrant's ladder
    slot_requested: Tuple[int, ...] = ()        # [n] requested knob value
    slot_effective_depth: Tuple[int, ...] = ()  # [n] measured max leaf depth
    slot_is_default_rung: Tuple[bool, ...] = () # [n] the Phase 1 setting
    slot_memory_bytes: Tuple[int, ...] = ()     # [n]
    entrant_ids: Tuple[int, ...] = ()           # [E] distinct, ascending (v2 only)
    entrant_knobs: Tuple[int, ...] = ()         # [E] DepthKnob value
    entrant_default_rung: Tuple[int, ...] = ()  # [E]
    entrant_rung_count: Tuple[int, ...] = ()    # [E] ladder length, collapsed rungs included
    best_rung_ray: Optional[np.ndarray] = None   # [P, C, E] uint8, W_ray
    best_rung_cull: Optional[np.ndarray] = None  # [P, C, E] uint8, W_cull

    @property
    def is_pairs(self) -> bool:
        return self.version == VERSION_PAIRS

    def best_rungs(self, workload: str) -> Optional[np.ndarray]:
        """bestRungPerEntrant [P, C, E] uint8 for the workload; None for a v1 file."""
        if workload not in WORKLOADS:
            raise ValueError(f"unknown workload {workload!r}; expected one of {WORKLOADS}")
        return self.best_rung_ray if workload == "W_ray" else self.best_rung_cull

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


def _per_pose_dtype(cells: int, slots: int, entrants: int = 0) -> np.dtype:
    fields = [
        ("pose", POSE_DTYPE),
        ("counts", COUNTS_DTYPE, (cells * slots,)),
        ("overhead", COUNTS_DTYPE, (cells,)),
        ("ray", LABEL_DTYPE, (cells,)),
        ("cull", LABEL_DTYPE, (cells,)),
    ]
    if entrants:  # version 2: bestRungPerEntrant, W_ray then W_cull
        fields += [("bestRay", "u1", (cells * entrants,)), ("bestCull", "u1", (cells * entrants,))]
    return np.dtype(fields)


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

    if data[:8] != MAGIC:
        raise GradientFormatError(f"{p}: bad magic {data[:8]!r}")
    version = struct.unpack_from("<I", data, 8)[0]
    if version not in SUPPORTED_VERSIONS:
        raise GradientFormatError(f"{p}: unsupported version {version}")
    pairs = version == VERSION_PAIRS
    header_size = HEADER_SIZE_V2 if pairs else HEADER_SIZE
    if len(data) < header_size + 4:
        raise GradientFormatError(f"{p}: too small for a version {version} header ({len(data)} bytes)")
    f = struct.unpack_from(HEADER_FORMAT_V2 if pairs else HEADER_FORMAT, data, 0)
    (version, variant, cells, slots, poses, levels, directions, rays, look_n, look_az) = f[1:11]
    ct, ci, cn, co = f[11:15]
    mesh_hash = f[15]
    radius = np.asarray(f[16:16 + MAX_LEVELS], dtype=np.float32)
    max_slots = MAX_PAIR_SLOTS if pairs else MAX_SLOTS
    entrants = 0
    extra: Dict[str, object] = {}
    if pairs:
        o = 16 + MAX_LEVELS
        entrants = f[o]
        if entrants == 0 or entrants > MAX_ENTRANTS:
            raise GradientFormatError(f"{p}: entrant count {entrants} outside 1..{MAX_ENTRANTS}")
        o += 2
        e_ids = f[o:o + MAX_ENTRANTS]
        e_knob = f[o + MAX_ENTRANTS:o + 2 * MAX_ENTRANTS]
        e_def = f[o + 2 * MAX_ENTRANTS:o + 3 * MAX_ENTRANTS]
        e_cnt = f[o + 3 * MAX_ENTRANTS:o + 4 * MAX_ENTRANTS]
        o += 4 * MAX_ENTRANTS
        labels_raw = f[o]
        o += 1
        tabs = [f[o + i * MAX_PAIR_SLOTS:o + (i + 1) * MAX_PAIR_SLOTS] for i in range(6)]
        ids, s_rung, s_req, s_eff, s_flag, s_mem = tabs
        extra = dict(
            slot_rungs=tuple(int(v) for v in s_rung[:slots]),
            slot_requested=tuple(int(v) for v in s_req[:slots]),
            slot_effective_depth=tuple(int(v) for v in s_eff[:slots]),
            slot_is_default_rung=tuple(bool(v & SLOT_FLAG_DEFAULT_RUNG) for v in s_flag[:slots]),
            slot_memory_bytes=tuple(int(v) for v in s_mem[:slots]),
            entrant_ids=tuple(int(v) for v in e_ids[:entrants]),
            entrant_knobs=tuple(int(v) for v in e_knob[:entrants]),
            entrant_default_rung=tuple(int(v) for v in e_def[:entrants]),
            entrant_rung_count=tuple(int(v) for v in e_cnt[:entrants]),
        )
    else:
        labels_raw = f[16 + MAX_LEVELS]
        ids = f[17 + MAX_LEVELS:17 + MAX_LEVELS + MAX_SLOTS]
        extra = dict(
            slot_rungs=(0,) * slots,
            slot_requested=(0,) * slots,
            slot_effective_depth=(0,) * slots,
            slot_is_default_rung=(True,) * slots,
            slot_memory_bytes=(0,) * slots,
        )
    if slots > max_slots or levels > MAX_LEVELS:
        raise GradientFormatError(f"{p}: header claims {slots} slots / {levels} levels beyond the layout")
    if cells == 0 or slots == 0:
        raise GradientFormatError(f"{p}: zero cells or slots")

    dt = _per_pose_dtype(cells, slots, entrants)
    payload = len(data) - 4 - header_size
    if payload != dt.itemsize * poses:
        raise GradientFormatError(
            f"{p}: payload {payload} B != poseCount {poses} x per-pose {dt.itemsize} B"
        )
    rec = np.frombuffer(data, dtype=dt, count=poses, offset=header_size)
    slot_labels = tuple(
        labels_raw[i * LABEL_BYTES:(i + 1) * LABEL_BYTES].split(b"\0", 1)[0].decode("utf-8", "replace")
        for i in range(slots)
    )
    if pairs:
        ladder_len = dict(zip(extra["entrant_ids"], extra["entrant_rung_count"]))
        for slot_entrant, slot_rung in zip(ids[:slots], extra["slot_rungs"]):
            if slot_entrant not in ladder_len:
                raise GradientFormatError(f"{p}: a slot names an entrant missing from the entrant table")
            if slot_rung >= ladder_len[slot_entrant]:
                raise GradientFormatError(f"{p}: a slot rung index is outside its entrant's ladder")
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
        best_rung_ray=rec["bestRay"].reshape(poses, cells, entrants).copy() if pairs else None,
        best_rung_cull=rec["bestCull"].reshape(poses, cells, entrants).copy() if pairs else None,
        **extra,
    )
