"""
Model 5 (swap-event network): `.nospsws` reader, two-head MLP, expected-regret loss.

Python half of the swap scheduler's training data path
(.ignore/implementation/plan_path_segment_swap_scheduler.md Stage 2 Items 5-6).
The byte layout is the one documented in include/nosp/spatial/SwapDataset.hpp
(authoritative; the C++ writer follows it field by field, little-endian,
packed, CRC32 = zlib.crc32 over every byte before the trailing u32).

.nospsws byte offsets (K trees, N segments, H horizon, F_in = 18 + K):

    0            char[8]  magic "NOSPSWS\\0"
    8            u32      version = 1
    12           u32      featureLayout = 1
    16           u32 x6   K, N, H, F_in, runCount, reserved = 0   (16..40)
    40           f64      lambda
    48           f64      frameMs
    56           f64[K]   loadMs                                   (56..56+8K)
    56+8K        u8[144]  SwapProvenance block (see below)
    then runCount run blocks, each:
        +0       u32 regime, u32 seed, u32 frames F, u32 reserved = 0      (16 B)
        +16      f64 oracleJ, bestSingleJ, wholePathJ, greedyJ, lookupJ    (40 B)
        +56      u32 bestSingleTree, oracleStallFrames, greedyStallFrames,
                     lookupStallFrames                                     (16 B)
        +72      u32 framesPerSegment[N]                                   (4N B)
        +72+4N   f64 segmentCost[(K+1) * N]     row K = whole-path tree
        ...      f64 frameCost[(K+1) * F]       row K = whole-path tree
        ...      N*K rows, row index s*K + k, each of:
                     f32 features[F_in], u8 labelDelta, u8 labelTo, u8 active,
                     u8 valid, f32 regret[(H+1) * K]   (d-major: index d*K + k_to)
    end - 4      u32 CRC32 over every byte before it

Provenance block (144 bytes): meshSha256 [0:32], poseSha256 [32:64],
segmentationFp [64:96], rayFp [96:128], u32 segments [128:132],
u32 gridResolution [132:136], f32 alpha [136:140], u16 kMin [140:142],
u8 builderKind [142], u8 reserved [143] = 0.

The reader is strict: magic, version, feature layout, F_in = 18 + K, every
size (through the numpy row itemsize), the reserved fields, the run regime
(0..4), sum(framesPerSegment) == frames, the exact end of the file and the CRC
are all checked; any failure raises SwapFormatError.
"""

from __future__ import annotations

import hashlib
import struct
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Sequence, Tuple, Union

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

PathLike = Union[str, Path]

MAGIC = b"NOSPSWS\x00"
DATASET_VERSION = 1
FEATURE_LAYOUT = 1
PROVENANCE_BYTES = 144
HEADER_FIXED_BYTES = 40  # magic, version, layout, 6 x u32
RUN_HEADER_BYTES = 16
RUN_SCALARS_BYTES = 40
RUN_COUNTS_BYTES = 16
CRC_BYTES = 4

REGIME_R1_NOMINAL_TRAIN = 0
REGIME_R1_HALF_FRAME_TEST = 1
REGIME_R2_TRAIN = 2
REGIME_R2_VAL = 3
REGIME_R2_TEST = 4

ABLATIONS = ("none", "no_arc", "no_active", "no_velocity")

# Feature layout v1 indices (SwapDataset.hpp).
ARC_FEATURES = range(9, 16)       # u, sin/cos(2 pi u {1,2,4})
VELOCITY_FEATURES = range(6, 9)   # (position - previous segment start) / R_mesh


class SwapFormatError(ValueError):
    """A `.nospsws` file that does not match the v1 layout or fails its CRC."""


def feature_count(k: int) -> int:
    """F_in for layout v1."""
    return 18 + k


def active_one_hot_features(k: int) -> range:
    """Indices of the active-tree one-hot (the [16, 16+K) block)."""
    return range(16, 16 + k)


def ablation_feature_indices(ablation: str, k: int) -> Tuple[int, ...]:
    """Feature indices zeroed by an ablation.

    no_arc:      features 9..15 (arc position u and its sin/cos terms).
    no_active:   the active-tree one-hot [16, 16+K). The since-swap and
                 in-flight features (16+K, 17+K) stay visible.
    no_velocity: features 6..8.
    """
    if ablation == "none":
        return ()
    if ablation == "no_arc":
        return tuple(ARC_FEATURES)
    if ablation == "no_active":
        return tuple(active_one_hot_features(k))
    if ablation == "no_velocity":
        return tuple(VELOCITY_FEATURES)
    raise ValueError(f"unknown ablation {ablation!r}; expected one of {ABLATIONS}")


@dataclass(frozen=True)
class SwapProvenanceInfo:
    """Decoded 144-byte SwapProvenance block. Digests are lowercase hex."""

    mesh_sha256: str
    pose_sha256: str
    segmentation_fp: str
    ray_fp: str
    segments: int
    grid_resolution: int
    alpha: float
    k_min: int
    builder_kind: int


@dataclass
class SwapRunData:
    """One run block. Per-row arrays are flat over the N * K rows (index s*K + k)."""

    regime: int
    seed: int
    frames: int
    oracle_j: float
    best_single_j: float
    whole_path_j: float
    greedy_j: float
    lookup_j: float
    best_single_tree: int
    oracle_stall_frames: int
    greedy_stall_frames: int
    lookup_stall_frames: int
    frames_per_segment: np.ndarray  # (N,) uint32
    segment_cost: np.ndarray        # (K + 1, N) float64
    frame_cost: np.ndarray          # (K + 1, F) float64
    features: np.ndarray            # (N*K, F_in) float32
    label_delta: np.ndarray         # (N*K,) uint8
    label_to: np.ndarray            # (N*K,) uint8
    active: np.ndarray              # (N*K,) uint8
    valid: np.ndarray               # (N*K,) uint8
    regret: np.ndarray              # (N*K, H + 1, K) float32, +inf = infeasible


@dataclass
class SwapScheduleDataset:
    """A parsed `.nospsws` file."""

    path: Path
    sha256: str
    k: int
    n: int
    horizon: int
    feature_count: int
    lambda_: float
    frame_ms: float
    load_ms: np.ndarray  # (K,) float64
    provenance: SwapProvenanceInfo
    runs: List[SwapRunData] = field(default_factory=list)


def row_dtype(f_in: int, horizon: int, k: int) -> np.dtype:
    """Packed numpy dtype of one dataset row; its itemsize is asserted by the reader."""
    cells = (horizon + 1) * k
    dt = np.dtype([
        ("features", "<f4", (f_in,)),
        ("label_delta", "u1"),
        ("label_to", "u1"),
        ("active", "u1"),
        ("valid", "u1"),
        ("regret", "<f4", (cells,)),
    ])
    expected = 4 * f_in + 4 + 4 * cells
    if dt.itemsize != expected:
        raise SwapFormatError(f"row itemsize {dt.itemsize} != {expected}")
    return dt


def decode_provenance(block: bytes) -> SwapProvenanceInfo:
    """Decodes the 144-byte provenance block (see module docstring for offsets)."""
    if len(block) != PROVENANCE_BYTES:
        raise SwapFormatError(f"provenance block is {len(block)} bytes, expected {PROVENANCE_BYTES}")
    mesh, pose, seg_fp, ray_fp, segments, grid, alpha, k_min, kind, reserved = struct.unpack(
        "<32s32s32s32sIIfHBB", block)
    if reserved != 0:
        raise SwapFormatError("provenance reserved byte is not zero")
    return SwapProvenanceInfo(
        mesh_sha256=mesh.hex(),
        pose_sha256=pose.hex(),
        segmentation_fp=seg_fp.hex(),
        ray_fp=ray_fp.hex(),
        segments=int(segments),
        grid_resolution=int(grid),
        alpha=float(alpha),
        k_min=int(k_min),
        builder_kind=int(kind),
    )


class _Cursor:
    """Bounds-checked little-endian reads over the file bytes."""

    def __init__(self, data: bytes, end: int) -> None:
        self.data = data
        self.pos = 0
        self.end = end

    def take(self, nbytes: int, what: str) -> int:
        """Advances over nbytes and returns the start offset."""
        if nbytes < 0 or self.pos + nbytes > self.end:
            raise SwapFormatError(f"truncated while reading {what} at byte {self.pos}")
        start = self.pos
        self.pos += nbytes
        return start

    def unpack(self, fmt: str, what: str) -> tuple:
        start = self.take(struct.calcsize(fmt), what)
        return struct.unpack_from(fmt, self.data, start)

    def array(self, dtype: str, count: int, what: str) -> np.ndarray:
        itemsize = np.dtype(dtype).itemsize
        start = self.take(itemsize * count, what)
        return np.frombuffer(self.data, dtype=dtype, count=count, offset=start).copy()


def read_nospsws(path: PathLike, verify_crc: bool = True) -> SwapScheduleDataset:
    """Reads and validates a `.nospsws` file.

    Raises SwapFormatError on a bad magic, version, layout, size, reserved field,
    trailing or missing bytes, or a CRC mismatch.
    """
    p = Path(path)
    data = p.read_bytes()
    if len(data) < HEADER_FIXED_BYTES + PROVENANCE_BYTES + CRC_BYTES:
        raise SwapFormatError(f"{p}: {len(data)} bytes is shorter than the fixed header")
    if data[:8] != MAGIC:
        raise SwapFormatError(f"{p}: bad magic {data[:8]!r}")
    version, layout = struct.unpack_from("<II", data, 8)
    if version != DATASET_VERSION:
        raise SwapFormatError(f"{p}: version {version} != {DATASET_VERSION}")
    if layout != FEATURE_LAYOUT:
        raise SwapFormatError(f"{p}: feature layout {layout} != {FEATURE_LAYOUT}")
    k, n, horizon, f_in, run_count, reserved = struct.unpack_from("<6I", data, 16)
    if reserved != 0:
        raise SwapFormatError(f"{p}: header reserved field is not zero")
    if k < 1 or n < 1 or horizon < 1:
        raise SwapFormatError(f"{p}: K={k}, N={n}, H={horizon} must all be >= 1")
    if f_in != feature_count(k):
        raise SwapFormatError(f"{p}: F_in={f_in} != 18 + K = {feature_count(k)}")

    stored_crc = struct.unpack_from("<I", data, len(data) - CRC_BYTES)[0]
    if verify_crc:
        crc = zlib.crc32(data[:-CRC_BYTES]) & 0xFFFFFFFF
        if crc != stored_crc:
            raise SwapFormatError(f"{p}: CRC mismatch (stored {stored_crc:#010x}, computed {crc:#010x})")

    cur = _Cursor(data, len(data) - CRC_BYTES)
    cur.pos = HEADER_FIXED_BYTES
    lambda_, frame_ms = cur.unpack("<dd", "lambda/frameMs")
    load_ms = cur.array("<f8", k, "loadMs")
    prov_start = cur.take(PROVENANCE_BYTES, "provenance")
    provenance = decode_provenance(data[prov_start:prov_start + PROVENANCE_BYTES])

    rdtype = row_dtype(f_in, horizon, k)
    runs: List[SwapRunData] = []
    for r in range(run_count):
        regime, seed, frames, run_reserved = cur.unpack("<4I", f"run {r} header")
        if run_reserved != 0:
            raise SwapFormatError(f"run {r}: reserved field is not zero")
        if not REGIME_R1_NOMINAL_TRAIN <= regime <= REGIME_R2_TEST:
            raise SwapFormatError(f"{p}: run {r}: regime {regime} outside "
                                  f"{REGIME_R1_NOMINAL_TRAIN}..{REGIME_R2_TEST}")
        oj, bsj, wpj, gj, lj = cur.unpack("<5d", f"run {r} costs")
        bst, osf, gsf, lsf = cur.unpack("<4I", f"run {r} tree and stall counts")
        fps = cur.array("<u4", n, f"run {r} framesPerSegment")
        fps_total = int(fps.sum(dtype=np.uint64))
        if fps_total != frames:
            raise SwapFormatError(f"{p}: run {r}: sum of framesPerSegment {fps_total} != frames {frames}")
        seg_cost = cur.array("<f8", (k + 1) * n, f"run {r} segmentCost").reshape(k + 1, n)
        frame_cost = cur.array("<f8", (k + 1) * frames, f"run {r} frameCost").reshape(k + 1, frames)
        row_count = n * k
        start = cur.take(rdtype.itemsize * row_count, f"run {r} rows")
        rows = np.frombuffer(data, dtype=rdtype, count=row_count, offset=start)
        regret = np.ascontiguousarray(rows["regret"]).reshape(row_count, horizon + 1, k)
        runs.append(SwapRunData(
            regime=int(regime),
            seed=int(seed),
            frames=int(frames),
            oracle_j=float(oj),
            best_single_j=float(bsj),
            whole_path_j=float(wpj),
            greedy_j=float(gj),
            lookup_j=float(lj),
            best_single_tree=int(bst),
            oracle_stall_frames=int(osf),
            greedy_stall_frames=int(gsf),
            lookup_stall_frames=int(lsf),
            frames_per_segment=fps,
            segment_cost=seg_cost,
            frame_cost=frame_cost,
            features=np.ascontiguousarray(rows["features"]),
            label_delta=np.ascontiguousarray(rows["label_delta"]),
            label_to=np.ascontiguousarray(rows["label_to"]),
            active=np.ascontiguousarray(rows["active"]),
            valid=np.ascontiguousarray(rows["valid"]),
            regret=regret,
        ))
    if cur.pos != len(data) - CRC_BYTES:
        raise SwapFormatError(f"{p}: {len(data) - CRC_BYTES - cur.pos} unread bytes before the CRC")

    return SwapScheduleDataset(
        path=p,
        sha256=hashlib.sha256(data).hexdigest(),
        k=int(k),
        n=int(n),
        horizon=int(horizon),
        feature_count=int(f_in),
        lambda_=float(lambda_),
        frame_ms=float(frame_ms),
        load_ms=load_ms,
        provenance=provenance,
        runs=runs,
    )


@dataclass
class RowTable:
    """Flat training rows (valid rows only) drawn from some regimes."""

    features: np.ndarray       # (R, F_in) float32
    label_delta: np.ndarray    # (R,) int64
    label_to: np.ndarray       # (R,) int64
    regret: np.ndarray         # (R, H + 1, K) float32
    segment: np.ndarray        # (R,) int64, segment index s of the row

    def __len__(self) -> int:
        return int(self.features.shape[0])


def gather_rows(dataset: SwapScheduleDataset, regimes: Sequence[int]) -> RowTable:
    """All valid rows of the runs whose regime is in `regimes`."""
    feats, ld, lt, reg, seg = [], [], [], [], []
    seg_index = np.repeat(np.arange(dataset.n, dtype=np.int64), dataset.k)  # row s*K + k -> s
    for run in dataset.runs:
        if run.regime not in regimes:
            continue
        keep = run.valid.astype(bool)
        feats.append(run.features[keep])
        ld.append(run.label_delta[keep].astype(np.int64))
        lt.append(run.label_to[keep].astype(np.int64))
        reg.append(run.regret[keep])
        seg.append(seg_index[keep])
    if not feats:
        return RowTable(
            features=np.zeros((0, dataset.feature_count), dtype=np.float32),
            label_delta=np.zeros((0,), dtype=np.int64),
            label_to=np.zeros((0,), dtype=np.int64),
            regret=np.zeros((0, dataset.horizon + 1, dataset.k), dtype=np.float32),
            segment=np.zeros((0,), dtype=np.int64),
        )
    return RowTable(
        features=np.concatenate(feats).astype(np.float32),
        label_delta=np.concatenate(ld),
        label_to=np.concatenate(lt),
        regret=np.concatenate(reg).astype(np.float32),
        segment=np.concatenate(seg),
    )


def _expected_regret_parts(
    delta_logits: torch.Tensor,
    target_logits: torch.Tensor,
    regret: torch.Tensor,
) -> Tuple[torch.Tensor, torch.Tensor]:
    """Returns (per-row expected regret [B], penalised regret [B, H+1, K]).

    Infeasible cells (+inf) are excluded from the expectation by replacing each
    one with a large finite penalty: the row's largest finite regret + 1. A row
    with no finite cell gets penalty 1.0 everywhere (such rows are not valid
    training rows; the trainer drops them). The penalty is a constant (no
    gradient), so probability mass on an infeasible cell is pushed down.
    """
    finite = torch.isfinite(regret)
    neg_inf = torch.full_like(regret, float("-inf"))
    row_max = torch.where(finite, regret, neg_inf).amax(dim=(1, 2))
    row_max = torch.where(torch.isfinite(row_max), row_max, torch.zeros_like(row_max))
    penalty = (row_max + 1.0).view(-1, 1, 1).expand_as(regret)
    reg = torch.where(finite, regret, penalty)
    p_delta = F.softmax(delta_logits, dim=-1)
    p_target = F.softmax(target_logits, dim=-1)
    joint = p_delta.unsqueeze(2) * p_target.unsqueeze(1)  # [B, H+1, K]
    per_row = (joint * reg).sum(dim=(1, 2))
    return per_row, reg


def expected_regret_terms(
    delta_logits: torch.Tensor,
    target_logits: torch.Tensor,
    regret: torch.Tensor,
    label_delta: torch.Tensor,
    label_to: torch.Tensor,
) -> Dict[str, torch.Tensor]:
    """Batch-mean expected regret and the two cross-entropy terms (unweighted)."""
    per_row, _ = _expected_regret_parts(delta_logits, target_logits, regret)
    return {
        "expected_regret": per_row.mean(),
        "ce_delta": F.cross_entropy(delta_logits, label_delta.long()),
        "ce_target": F.cross_entropy(target_logits, label_to.long()),
    }


def expected_regret_loss(
    delta_logits: torch.Tensor,
    target_logits: torch.Tensor,
    regret: torch.Tensor,
    label_delta: torch.Tensor,
    label_to: torch.Tensor,
    ce_weight: float = 0.1,
) -> torch.Tensor:
    """Expected regret plus ce_weight * (CE(delta, label_delta) + CE(target, label_to)).

    Expected regret per row: sum_{d,k} softmax(delta)[d] * softmax(target)[k] *
    regret[d, k], with +inf entries handled as described in _expected_regret_parts.
    The batch mean is taken over the rows passed in. Returns a scalar tensor.
    """
    terms = expected_regret_terms(delta_logits, target_logits, regret, label_delta, label_to)
    return terms["expected_regret"] + ce_weight * (terms["ce_delta"] + terms["ce_target"])


class Model5(nn.Module):
    """Two-head MLP: a shared ReLU trunk, `delta_logits` [B, H+1] and `target_logits` [B, K].

    `ablation` bakes a feature mask into the graph (a buffer multiplies the input),
    so an ablated model still takes the full F_in-wide `swap_features` input at
    runtime; the masked features simply have no effect.
    """

    def __init__(self, f_in: int, k: int, horizon: int, hidden: int = 128, depth: int = 2,
                 ablation: str = "none") -> None:
        super().__init__()
        if depth < 1:
            raise ValueError("depth must be >= 1")
        layers: List[nn.Module] = []
        prev = f_in
        for _ in range(depth):
            layers.append(nn.Linear(prev, hidden))
            layers.append(nn.ReLU())
            prev = hidden
        self.trunk = nn.Sequential(*layers)
        self.delta_head = nn.Linear(hidden, horizon + 1)
        self.target_head = nn.Linear(hidden, k)
        mask = torch.ones(f_in, dtype=torch.float32)
        for idx in ablation_feature_indices(ablation, k):
            mask[idx] = 0.0
        self.register_buffer("feature_mask", mask)
        self.f_in = f_in
        self.k = k
        self.horizon = horizon
        self.hidden = hidden
        self.depth = depth
        self.ablation = ablation

    def forward(self, features: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        h = self.trunk(features * self.feature_mask)
        return self.delta_head(h), self.target_head(h)
