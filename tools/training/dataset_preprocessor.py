"""
Dataset Preprocessor (tools/training/dataset_preprocessor.py)

Ingests raw .nospds dataset files (schema-verified via nosp_schema: version +
CRC32 checked on load), applies pose normalization, constructs train/val/test
splits from camera_viewpoint_sampling.md section 5, builds cost-aware soft
labels, and produces deterministic PyTorch (or NumPy fallback) DataLoaders.

Split strategies (tracker `split-strategies`):
  - interleaved      : every 5th viewpoint (i % 5 == 0) is held out per the
                       spec; the held-out stream alternates val (i % 10 == 0)
                       and test (i % 10 == 5) -> exact 80/10/10 (plan section 1),
                       perfectly interleaved for interpolation testing.
  - cap_holdout      : test = top-down cap (unit direction y > 0.7) for
                       extrapolation testing; val = interleaved i % 5 == 0
                       among the remaining viewpoints; train = the rest.

Normalization (tracker `tensor-normalization`):
  - p_hat = (p - c) / radius, c = mean camera position, radius chosen so
    max ||p_hat|| == distance_multiplier (orbit data -> ||p_hat|| ~ const).
  - Quaternions canonicalized to unit length with qw >= 0.
  - Statistics are written to norm_stats.json for later ONNX baking.

Shapes (plan section 3): pose (B, 7) = [p_hat(3), quat(4)],
axis label (B, 3) one-hot, offset (B, 1).

Torch is OPTIONAL: everything runs NumPy-first; torch-gated paths are
exercised only when torch is importable.
"""

from __future__ import annotations

import json
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple, Union

import numpy as np

from nosp_schema import (DATASET_RECORD_DTYPE, ProvenanceError, load_nosp_dataset,
                         load_provenance, pose_quat_convention, provenance_path)

# torch is imported lazily, only by the torch-backend paths below: importing it
# costs about 3 s, and many importers (the playground flows' --describe-gate, the
# integrity checks) only need the NumPy helpers (measured 2026-10-16: 2.7 s of a
# 3.0 s flow import was torch).
import importlib.util

TORCH_AVAILABLE = importlib.util.find_spec("torch") is not None

POSE_DIM = 7          # [px, py, pz, qw, qx, qy, qz]
AXIS_CLASSES = 3      # {X, Y, Z}
OFFSET_DIM = 1        # scalar split offset t
CANDIDATE_COUNT = 153

STRATEGIES = ("interleaved", "cap_holdout")
CAP_DEFAULT = 0.7     # y > 0.7 top-down cone (spec section 5.2)


# ---------------------------------------------------------------------------
# Parsing (tracker `data-loader-parser`)
# ---------------------------------------------------------------------------

def read_dataset(path: Union[str, Path]):
    """
    Read a .nospds file through the schema mirror.

    load_nosp_dataset validates magic, version, record size, file length and
    the payload CRC32, raising on any mismatch — the CRC/version check the
    tracker requires happens here by construction.

    Returns (DatasetHeader, numpy structured array).
    """
    return load_nosp_dataset(path)


# ---------------------------------------------------------------------------
# Normalization (tracker `tensor-normalization`)
# ---------------------------------------------------------------------------

@dataclass
class NormalizationStats:
    """Pose normalization statistics; serialized to norm_stats.json."""
    center: np.ndarray                 # (3,) mean camera position
    radius: float                      # scale so max ||p_hat|| == distance_multiplier
    distance_multiplier: float = 1.0
    feature_mean: np.ndarray = field(default_factory=lambda: np.zeros(POSE_DIM, np.float32))
    feature_std: np.ndarray = field(default_factory=lambda: np.ones(POSE_DIM, np.float32))

    def to_dict(self) -> dict:
        return {
            "center": [float(x) for x in self.center],
            "radius": float(self.radius),
            "distance_multiplier": float(self.distance_multiplier),
            "feature_mean": [float(x) for x in self.feature_mean],
            "feature_std": [float(x) for x in self.feature_std],
            "pose_dim": POSE_DIM,
            "convention": "p_hat=(p-c)/radius; quaternion unit, qw>=0",
        }

    @classmethod
    def from_dict(cls, d: dict) -> "NormalizationStats":
        return cls(
            center=np.asarray(d["center"], dtype=np.float64),
            radius=float(d["radius"]),
            distance_multiplier=float(d.get("distance_multiplier", 1.0)),
            feature_mean=np.asarray(d.get("feature_mean", np.zeros(POSE_DIM)), np.float32),
            feature_std=np.asarray(d.get("feature_std", np.ones(POSE_DIM)), np.float32),
        )

    def save(self, path: Union[str, Path]) -> None:
        Path(path).write_text(json.dumps(self.to_dict(), indent=2))

    @classmethod
    def load(cls, path: Union[str, Path]) -> "NormalizationStats":
        return cls.from_dict(json.loads(Path(path).read_text()))


def _positions_from(records: np.ndarray) -> np.ndarray:
    return np.stack([records["pose"]["posX"],
                     records["pose"]["posY"],
                     records["pose"]["posZ"]], axis=1).astype(np.float64)


def _as_positions(x: np.ndarray) -> np.ndarray:
    """Accept either dataset records (structured) or a raw (N, 3) array."""
    arr = np.asarray(x)
    if arr.dtype.names is not None:  # structured dataset records
        return _positions_from(arr)
    arr = arr.astype(np.float64, copy=False)
    if arr.ndim != 2 or arr.shape[1] != 3:
        raise ValueError(f"positions must be (N, 3) or dataset records, got {arr.shape}")
    return arr


def compute_norm_stats(positions: np.ndarray,
                       distance_multiplier: float = 1.0) -> NormalizationStats:
    """
    c = mean of camera positions; radius = max ||p - c|| / distance_multiplier
    so that max ||p_hat|| == distance_multiplier (orbit data lies on a sphere
    of nearly-constant ||p_hat|| ~ distance_multiplier).

    `positions` may be a raw (N, 3) array or the structured record array
    returned by read_dataset/load_nosp_dataset.
    """
    positions = _as_positions(positions)
    if len(positions) == 0:
        raise ValueError("cannot compute normalization stats over 0 positions")
    if not np.isfinite(distance_multiplier) or distance_multiplier <= 0.0:
        raise ValueError("distance_multiplier must be finite and > 0")

    center = positions.mean(axis=0)
    max_norm = float(np.linalg.norm(positions - center, axis=1).max())
    if max_norm <= 1e-12:  # all positions identical (degenerate)
        max_norm = 1.0
    radius = max_norm / float(distance_multiplier)
    return NormalizationStats(center=center, radius=radius,
                              distance_multiplier=float(distance_multiplier))


def canonicalize_quaternions(quats: np.ndarray) -> np.ndarray:
    """Unit length + qw >= 0 (flip sign); zero quaternions -> identity."""
    q = np.asarray(quats, dtype=np.float64).copy()
    if q.ndim != 2 or q.shape[1] != 4:
        raise ValueError(f"quaternions must be (N, 4), got {q.shape}")
    norms = np.linalg.norm(q, axis=1, keepdims=True)
    bad = norms[:, 0] <= 1e-12
    q[bad] = np.array([1.0, 0.0, 0.0, 0.0])
    norms[bad] = 1.0
    q /= norms
    flip = q[:, 0] < 0.0
    q[flip] *= -1.0
    return q


def normalize_poses(records: np.ndarray,
                     stats: NormalizationStats) -> np.ndarray:
    """
    (N,) dataset records -> (N, 7) float32 [p_hat, canonical quaternion].

    Return contract: a SINGLE feature array (never a tuple). Axis class labels
    (records["bestAxis"]), split offsets (records["bestT"]) and per-candidate
    costs (records["costVector"]) are supervision columns that live on the
    dataset record array; they are NOT produced here. Callers that need those
    targets must read them straight from the records (see NOSPDataset /
    prepare for the pattern).
    """
    positions = np.stack([records["pose"]["posX"],
                          records["pose"]["posY"],
                          records["pose"]["posZ"]], axis=1).astype(np.float64)
    quats = np.stack([records["pose"]["rotW"],
                      records["pose"]["rotX"],
                      records["pose"]["rotY"],
                      records["pose"]["rotZ"]], axis=1)

    p_hat = (positions - stats.center) / stats.radius
    q = canonicalize_quaternions(quats)
    feats = np.concatenate([p_hat, q], axis=1).astype(np.float32)
    return feats


def compute_unit_directions(records: np.ndarray,
                            stats: NormalizationStats) -> np.ndarray:
    """(N,) records -> (N, 3) unit directions from the scene center (cap tests)."""
    positions = np.stack([records["pose"]["posX"],
                          records["pose"]["posY"],
                          records["pose"]["posZ"]], axis=1).astype(np.float64)
    d = positions - stats.center
    norms = np.linalg.norm(d, axis=1, keepdims=True)
    norms[norms <= 1e-12] = 1.0
    return d / norms


DIRECTION_ROT6D_DIM = 10  # dir(3) + log_dist(1) + rotation-6D(6)


def quat_to_rot6d(quats: np.ndarray) -> np.ndarray:
    """
    (N, 4) unit quaternions (w, x, y, z) -> (N, 6) rotation representation:
    the first two COLUMNS of the rotation matrix, flattened (Zhou et al. 2019,
    "On the Continuity of Rotation Representations in Neural Networks").
    Unlike quaternions (double-cover: q and -q are the same rotation, forcing
    a discontinuous qw>=0 sign-flip to pick a representative) or Euler angles
    (gimbal lock), this representation is continuous everywhere on SO(3) and
    is not itself re-orthonormalized here -- that step belongs to a decoder
    reading this representation back out, not to the encoder feeding a model.
    """
    q = np.asarray(quats, dtype=np.float64)
    if q.ndim != 2 or q.shape[1] != 4:
        raise ValueError(f"quaternions must be (N, 4), got {q.shape}")
    w, x, y, z = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    r00 = 1 - 2 * (y * y + z * z)
    r10 = 2 * (x * y + w * z)
    r20 = 2 * (x * z - w * y)
    r01 = 2 * (x * y - w * z)
    r11 = 1 - 2 * (x * x + z * z)
    r21 = 2 * (y * z + w * x)
    return np.stack([r00, r10, r20, r01, r11, r21], axis=1).astype(np.float32)


def encode_pose_direction_logdist_rot6d(records: np.ndarray,
                                        stats: NormalizationStats) -> np.ndarray:
    """
    Alternative 10D pose feature, separating direction from distance instead
    of mixing both into one `p_hat` vector (plan
    `model1-multidistance-accuracy-collapse`, stage `direction-log-distance-
    encoding`): `[dir(3), log(dist/stats.radius)(1), rotation-6D(6)]`.

    `dir` is the unit view direction from `stats.center` (scale-invariant: the
    same value at every camera distance along a ray). `log(dist/radius)` is
    the ONLY place distance enters, as a single scalar in log-space so a 20x
    distance range (as in the multi-distance dataset) spans a small, bounded
    numeric range instead of being folded into 3 of a linearly-scaled vector's
    components as `normalize_poses`'s `p_hat` does.
    """
    positions = _positions_from(records)
    d = positions - stats.center
    dist = np.linalg.norm(d, axis=1)
    dist_safe = np.where(dist > 1e-12, dist, 1e-12)
    direction = (d / dist_safe[:, None]).astype(np.float32)
    log_dist = np.log(dist_safe / stats.radius).astype(np.float32).reshape(-1, 1)

    quats = np.stack([records["pose"]["rotW"], records["pose"]["rotX"],
                      records["pose"]["rotY"], records["pose"]["rotZ"]], axis=1)
    rot6d = quat_to_rot6d(canonicalize_quaternions(quats))

    return np.concatenate([direction, log_dist, rot6d], axis=1).astype(np.float32)


# ---------------------------------------------------------------------------
# Splits (tracker `split-strategies`)
# ---------------------------------------------------------------------------

@dataclass
class SplitIndices:
    strategy: str
    train: np.ndarray   # int64 indices
    val: np.ndarray
    test: np.ndarray

    def as_dict(self) -> Dict[str, np.ndarray]:
        return {"train": self.train, "val": self.val, "test": self.test}


#: Strategies accepted by make_splits(). STRATEGIES (prepare()'s default set)
#: deliberately excludes "distance_holdout": it needs >= 2 camera-distance
#: shells to mean anything, so it is opt-in, not run automatically over every
#: (including single-radius) dataset.
ALL_STRATEGIES = STRATEGIES + ("distance_holdout",)


def compute_radii(records: np.ndarray, stats: NormalizationStats) -> np.ndarray:
    """(N,) camera distance from the scene center for each record."""
    positions = _positions_from(records)
    return np.linalg.norm(positions - stats.center, axis=1)


def detect_shells(radii: np.ndarray, rel_tol: float = 1e-3) -> np.ndarray:
    """
    Cluster radii into discrete camera-distance shells (multi-distance-orbit-
    sampling.md §1.2's Shells mode: every shell shares one exact radius).

    Sorts radii ascending and starts a new shell wherever the next radius
    exceeds the previous one scaled by (1 + rel_tol) -- mirrors
    nosp::spatial::GroupByRadius (HeadroomAudit.cpp) so C++ and Python agree
    on what a "shell" is. Returns a 0-based shell id per record, ascending by
    radius (shell 0 = innermost).
    """
    radii = np.asarray(radii, dtype=np.float64)
    n = len(radii)
    shell_of = np.zeros(n, dtype=np.int64)
    if n == 0:
        return shell_of
    order = np.argsort(radii)
    sid = 0
    shell_of[order[0]] = 0
    for k in range(1, n):
        prev_r = radii[order[k - 1]]
        cur_r = radii[order[k]]
        if cur_r > prev_r * (1.0 + rel_tol):
            sid += 1
        shell_of[order[k]] = sid
    return shell_of


def _warn_if_shell_split_shifts(records: np.ndarray,
                                stats: Optional[NormalizationStats],
                                strategy: str,
                                rel_tol: float) -> None:
    """Warn when i % 5 holds out different directions per shell (N % 5 != 0).

    Only warns; never changes a split. Skipped unless the records form >= 2 shells of
    equal size N >= 5, so a single-radius dataset or continuous radii stay silent.
    """
    if len(records) == 0 or "pose" not in (records.dtype.names or ()):
        return
    positions = _positions_from(records)
    center = stats.center if stats is not None else positions.mean(axis=0)
    radii = np.linalg.norm(positions - center, axis=1)
    counts = np.bincount(detect_shells(radii, rel_tol=rel_tol))
    n_dirs = int(counts[0]) if len(counts) else 0
    if len(counts) < 2 or n_dirs < 5 or not np.all(counts == n_dirs) or n_dirs % 5 == 0:
        return
    warnings.warn(
        f"make_splits({strategy!r}): {len(counts)} shells of N = {n_dirs} directions with N % 5 != 0. "
        f"The held-out rule is on pose index (i % 5 == 0), so the held-out directions shift by "
        f"(shell * N) % 5 between shells and the split is not one direction subset across "
        f"distances. Use N % 5 == 0 for a direction-generalisation split at every distance.",
        UserWarning, stacklevel=3)


def make_splits(records: np.ndarray,
                strategy: str = "interleaved",
                stats: Optional[NormalizationStats] = None,
                cap_threshold: float = CAP_DEFAULT,
                holdout_shell: int = -1,
                shell_rel_tol: float = 1e-3) -> SplitIndices:
    """
    Deterministic train/val/test index sets. Disjoint by construction and the
    union is the full dataset (tested).

    What "interleaved" tests: the rule is on POSE INDEX, i % 5 == 0 held out. In a
    Shells dataset i = shell * N + direction, so with N % 5 == 0 the same 1 in 5
    directions are held out at every distance: generalisation to unseen directions,
    never to an unseen distance. With N % 5 != 0 the held-out directions shift by
    (shell * N) % 5 per shell, so the same name means a different test per shell; a
    UserWarning says so and the indices stay as they are (owner decision 2026-11-05,
    pinned by tests/test_make_splits_direction.py). Unseen distances are what
    "distance_holdout" tests.

    strategy="distance_holdout": test = every record in camera-distance shell
    `holdout_shell` (0-based, ascending by radius; -1 = the outermost shell --
    the natural extrapolation test); val/train are an interleaved 80/20 split
    of everything else. Requires >= 2 shells (ValueError otherwise: a single-
    shell dataset has no "other distance" to extrapolate to).
    """
    if strategy not in ALL_STRATEGIES:
        raise ValueError(f"unknown strategy {strategy!r}; expected one of {ALL_STRATEGIES}")
    n = len(records)
    idx = np.arange(n, dtype=np.int64)
    _warn_if_shell_split_shifts(records, stats, strategy, shell_rel_tol)

    if strategy == "interleaved":
        # Every 5th point is held out (spec section 5.1); alternating val/test
        # over that stream gives the plan's exact 80/10/10.
        val = idx[idx % 10 == 0]
        test = idx[idx % 10 == 5]
        train_mask = (idx % 5) != 0
        train = idx[train_mask]
    elif strategy == "cap_holdout":
        if stats is None:
            stats = compute_norm_stats(_positions_from(records))
        dirs = compute_unit_directions(records, stats)
        test = idx[dirs[:, 1] > cap_threshold]
        in_test = np.zeros(n, dtype=bool)
        in_test[test] = True
        val = idx[(idx % 5 == 0) & ~in_test]
        train = idx[~in_test & (idx % 5 != 0)]
    else:  # distance_holdout
        if stats is None:
            stats = compute_norm_stats(_positions_from(records))
        radii = compute_radii(records, stats)
        shells = detect_shells(radii, rel_tol=shell_rel_tol)
        n_shells = int(shells.max()) + 1 if n else 0
        if n_shells < 2:
            raise ValueError(
                f"distance_holdout requires >= 2 camera-distance shells, found {n_shells} "
                f"(this dataset was collected in RadiusMode::Fixed, or with too tight "
                f"shell_rel_tol={shell_rel_tol})")
        s = n_shells - 1 if holdout_shell < 0 else holdout_shell
        if not (0 <= s < n_shells):
            raise ValueError(f"holdout_shell {holdout_shell} out of range [0, {n_shells})")
        in_test = shells == s
        test = idx[in_test]
        remaining = idx[~in_test]
        val = remaining[remaining % 5 == 0]
        train = remaining[remaining % 5 != 0]

    return SplitIndices(strategy=strategy, train=train, val=val, test=test)


def axis_balance(records: np.ndarray,
                 splits: SplitIndices) -> Dict[str, dict]:
    """
    Stratification report: per split, counts and fractions of best_axis in
    {0, 1, 2} (tracker: "Stratify by best_axis and report the class balance").
    """
    labels = np.asarray(records["bestAxis"], dtype=np.int64)
    report: Dict[str, dict] = {}
    for name, indices in splits.as_dict().items():
        counts = {a: int(np.sum(labels[indices] == a)) for a in range(AXIS_CLASSES)}
        total = int(len(indices))
        fracs = {a: (counts[a] / total if total else 0.0) for a in range(AXIS_CLASSES)}
        report[name] = {"counts": counts, "fractions": fracs, "total": total}
    return report


# ---------------------------------------------------------------------------
# Soft labels (tracker `soft-label-construction`)
# ---------------------------------------------------------------------------

def build_soft_labels(cost_vectors: np.ndarray, tau: float = 1.0) -> np.ndarray:
    """
    softmax(-cost / tau) over the 153-candidate grid, numerically stable.
    +inf costs (degenerate candidates) map to probability 0; an all-invalid
    row falls back to uniform so downstream losses never see NaNs.
    """
    costs = np.asarray(cost_vectors, dtype=np.float64)
    if costs.ndim != 2 or costs.shape[1] != CANDIDATE_COUNT:
        raise ValueError(f"cost_vectors must be (N, {CANDIDATE_COUNT}), got {costs.shape}")
    if not np.isfinite(tau) or tau <= 0.0:
        raise ValueError("tau must be finite and > 0")

    logits = -costs / float(tau)
    rows_all_bad = ~np.isfinite(logits).any(axis=1)
    logits[rows_all_bad] = 0.0  # temporary; overwritten with uniform below
    logits = np.where(np.isnan(logits), -np.inf, logits)

    logits -= logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    sums = exp.sum(axis=1, keepdims=True)
    probs = exp / sums
    if np.any(rows_all_bad):
        probs[rows_all_bad] = 1.0 / CANDIDATE_COUNT
    return probs.astype(np.float32)


# ---------------------------------------------------------------------------
# Dataset + DataLoaders (plan stage 2)
# ---------------------------------------------------------------------------

class NOSPDataset:
    """
    Indexable dataset over selected viewpoint records.

    __getitem__ returns (pose (7,) float32, axis one-hot (3,) float32,
    offset (1,) float32 [, soft label (153,) float32]).

    backend="numpy" -> NumPy arrays (always available)
    backend="torch" -> torch tensors (requires torch)
    backend="auto"  -> torch when importable, else numpy.
    """

    def __init__(self,
                 records: np.ndarray,
                 stats: NormalizationStats,
                 indices: Optional[Sequence[int]] = None,
                 soft_labels: Optional[np.ndarray] = None,
                 backend: str = "auto"):
        if backend not in ("auto", "numpy", "torch"):
            raise ValueError(f"unknown backend {backend!r}")
        if backend == "torch" and not TORCH_AVAILABLE:
            raise ImportError("torch backend requested but torch is not installed")
        self.backend = ("torch" if TORCH_AVAILABLE else "numpy") if backend == "auto" else backend

        idx = np.arange(len(records)) if indices is None else np.asarray(indices, dtype=np.int64)
        self.indices = idx
        self.records = records[idx]
        self.poses = normalize_poses(self.records, stats)            # (N, 7)

        axes = np.asarray(self.records["bestAxis"], dtype=np.int64)
        self.axis_onehot = np.zeros((len(idx), AXIS_CLASSES), dtype=np.float32)
        self.axis_onehot[np.arange(len(idx)), axes] = 1.0             # (N, 3)

        self.offsets = np.asarray(self.records["bestT"], dtype=np.float32).reshape(-1, 1)  # (N, 1)
        self.soft_labels = None if soft_labels is None else np.asarray(soft_labels, dtype=np.float32)[idx]
        self.view_ids = np.asarray(self.records["pose"]["viewpointId"], dtype=np.int64)

    def __len__(self) -> int:
        return len(self.records)

    def _maybe_torch(self, arr: np.ndarray):
        if self.backend == "torch":
            import torch  # lazy: see TORCH_AVAILABLE
            return torch.from_numpy(np.ascontiguousarray(arr))
        return arr

    def __getitem__(self, i: int):
        item = (self._maybe_torch(self.poses[i]),
                self._maybe_torch(self.axis_onehot[i]),
                self._maybe_torch(self.offsets[i]))
        if self.soft_labels is not None:
            item = item + (self._maybe_torch(self.soft_labels[i]),)
        return item

    @property
    def has_soft_labels(self) -> bool:
        return self.soft_labels is not None


class NumpyDataLoader:
    """Deterministic NumPy minibatch iterator (torch-free DataLoader stand-in)."""

    def __init__(self, dataset: NOSPDataset, batch_size: int,
                 shuffle: bool = False, seed: int = 0):
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")
        self.dataset = dataset
        self.batch_size = int(batch_size)
        self.shuffle = shuffle
        self.seed = int(seed)

    def __len__(self) -> int:
        return (len(self.dataset) + self.batch_size - 1) // self.batch_size

    def _order(self) -> np.ndarray:
        n = len(self.dataset)
        if not self.shuffle:
            return np.arange(n, dtype=np.int64)
        # Seeded permutation: identical across runs/processes (PCG64).
        return np.random.default_rng(self.seed).permutation(n)

    def __iter__(self) -> Iterator[tuple]:
        order = self._order()
        for start in range(0, len(order), self.batch_size):
            batch_idx = order[start:start + self.batch_size]
            cols = list(zip(*(self.dataset[int(i)] for i in batch_idx)))
            yield tuple(np.stack(col, axis=0) for col in cols)


def make_dataloader(dataset: NOSPDataset,
                    batch_size: int,
                    shuffle: bool = False,
                    seed: int = 0,
                    num_workers: int = 0,
                    pin_memory: bool = False,
                    prefetch_factor: Optional[int] = None):
    """
    Torch DataLoader when the dataset is on the torch backend (shuffle driven
    by a seeded torch.Generator -> deterministic batches from a seed;
    pin_memory for CUDA training; num_workers > 0 enables multi-worker
    prefetching), else the NumPy stand-in with a seeded permutation.
    """
    if dataset.backend == "torch":
        if not TORCH_AVAILABLE:
            raise ImportError("torch backend dataset but torch is not installed")
        import torch  # lazy: see TORCH_AVAILABLE
        from torch.utils.data import DataLoader as TorchDataLoader
        gen = torch.Generator()
        gen.manual_seed(int(seed))
        kwargs = dict(dataset=dataset, batch_size=batch_size, shuffle=shuffle,
                      num_workers=num_workers, generator=gen, drop_last=False,
                      pin_memory=pin_memory)
        if num_workers > 0 and prefetch_factor is not None:
            kwargs["prefetch_factor"] = prefetch_factor
        return TorchDataLoader(**kwargs)
    return NumpyDataLoader(dataset, batch_size=batch_size, shuffle=shuffle, seed=seed)


# ---------------------------------------------------------------------------
# One-call bundle
# ---------------------------------------------------------------------------

@dataclass
class PreparedData:
    header: object
    records: np.ndarray
    stats: NormalizationStats
    splits: Dict[str, SplitIndices]      # per strategy
    balance: Dict[str, dict]             # per strategy -> per split balance
    soft_labels: np.ndarray              # (N, 153)


def prepare(path: Union[str, Path],
            distance_multiplier: float = 1.0,
            tau: float = 1.0,
            cap_threshold: float = CAP_DEFAULT,
            norm_stats_out: Optional[Union[str, Path]] = None,
            expected_pose_quat_convention: str = "direction_yaw_pitch") -> PreparedData:
    """
    Full pipeline: schema-verified read -> norm stats (optionally persisted
    to norm_stats.json) -> both split strategies + balance reports -> soft
    labels over the full cost grid.

    The pose features below are built from the record quaternions, so their
    meaning depends on the dataset's provenance `pose_quat_convention`. When a
    sidecar exists and declares a convention other than
    `expected_pose_quat_convention` (default: the legacy direction_yaw_pitch
    every current model was trained on), this refuses instead of silently
    producing different features (provenance-v3-key-set, 2026-10-15).
    Datasets without a sidecar (test fixtures) are not checked.
    """
    if provenance_path(path).is_file():
        conv = pose_quat_convention(load_provenance(path))
        if conv != expected_pose_quat_convention:
            raise ProvenanceError(
                f"{path}: pose_quat_convention is {conv!r}, expected "
                f"{expected_pose_quat_convention!r}; pass expected_pose_quat_convention "
                f"explicitly for a model trained on that convention")
    header, records = read_dataset(path)
    stats = compute_norm_stats(_positions_from(records), distance_multiplier)

    # Feature statistics over the normalized 7D pose (baked into ONNX later).
    feats = normalize_poses(records, stats)
    stats.feature_mean = feats.mean(axis=0).astype(np.float32)
    stats.feature_std = feats.std(axis=0).astype(np.float32)
    stats.feature_std[stats.feature_std < 1e-6] = 1.0

    if norm_stats_out is not None:
        stats.save(norm_stats_out)

    splits = {s: make_splits(records, strategy=s, stats=stats,
                             cap_threshold=cap_threshold) for s in STRATEGIES}
    balance = {s: axis_balance(records, splits[s]) for s in STRATEGIES}
    soft = build_soft_labels(np.asarray(records["costVector"]), tau=tau)

    return PreparedData(header=header, records=records, stats=stats,
                        splits=splits, balance=balance, soft_labels=soft)
