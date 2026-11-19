"""
Model 1: continuous split generalizer (tracker `model1-generalizer`).

Maps a normalized 7D camera pose to a spatial split decision: a 3-way axis
distribution plus a continuous offset in (0, 1). This is the "Model 1"
baseline of the NOSP architecture — the generalizer that must extrapolate to
camera trajectories it never saw, as opposed to Model 2's memorized LUT.

Architecture (tracker `model1-architecture`, plan_model1_generalizer.md §2.1):

    pose (7) -> Fourier lift -> stem -> 4 residual blocks (GELU, LayerNorm)
             -> axis_logits (3) + split_offset (sigmoid in (0, 1))
             -> view-depth slider depth_t (1) + split-mode mode_logits (4)

The network itself is no longer defined here: `single-model1-architecture`
consolidated the two former copies onto `nosp_train.model1_architecture.
Model1ResMLP`, and `SplitResMLP` below is a thin compatibility façade over it
(see that module's docstring for the decision record).

The mode head is plan stage 3, item 1, head A: a learned 4-way split-mode
classifier (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE) replacing the post-hoc derived
choice. Its target is exactly `view_depth_mode_label(records)`.

The Fourier lift is an in-graph `nn.Module`, not a preprocessing step, so
`onnx-exporter-validator` can export it inside the graph and the C++ runtime
feeds the raw frozen feature vector. Bands are governed by the `encoding`
config section; `model.fourier_L` is the mirror the C++ encoder is pinned to
and only warns when it disagrees.

Losses (`loss.kind`, all CONFIGURATIONS of the single shared composite
`nosp_train.losses.composite_model1_loss`, so the NumPy and torch twins cannot
drift and a change to any term lands in every training stack at once):

    hard_ce       CE(axis, bestAxis) + lambda * SmoothL1(t, bestT)
    soft_ce       CE(axis, axis_marginal(costs, tau))
                  + lambda * SmoothL1(t, E[t | best axis, tau])
    expected_cost mean( sum_a p(a) * interp_cost(a, t_hat) / C_best )
    multi_task    hard_ce + expected_cost

The head is deliberately 3 + 1 rather than a 153-way classifier: the tracker
fixes that signature, and a full-grid distribution cannot be read off a single
continuous offset without inventing a bin bandwidth. `soft_ce` therefore
softens both targets (axis marginal, and the expected offset under the
per-axis cost distribution) instead of pretending to a 153-way target.

Training is driven by `nosp_train.train.run`, which owns seeding, the run
directory, per-epoch metric rows, checkpointing and early stopping; this module
supplies the epoch/payload callables through `TrainingSession` and the
acceptance gates through `check_acceptance`.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

from dataset_preprocessor import (
    CANDIDATE_COUNT,
    PreparedData,
    normalize_poses,
    prepare,
)
from nosp_train import losses as losses_mod
from nosp_train.experiment import ExperimentConfig, seed_everything

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, Dataset

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - exercised only in torch-free envs
    TORCH_AVAILABLE = False

POSE_DIM = 7
AXIS_COUNT = losses_mod.AXIS_COUNT
STEPS_PER_AXIS = losses_mod.STEPS_PER_AXIS

# tools/training/nosp_train/model1.py -> repo root (three levels up from the module).
_REPO_ROOT = Path(__file__).resolve().parents[3]

# Plan acceptance thresholds (plan_model1_generalizer.md §3).
GATE_AXIS_ACCURACY = 0.90
GATE_OFFSET_MAE = 0.05

# View-aligned depth slider band. Mirrors kMinViewDepthT/kMaxViewDepthT from
# include/nosp/spatial/ViewAlignedSplitter.hpp; the depth head is squashed into
# this band so it can only emit physically admissible split positions (a split
# at either extreme degenerates to "everything on one side").
VIEW_DEPTH_T_MIN = 0.05
VIEW_DEPTH_T_MAX = 0.95

# Mode label for the view-aligned family. `bestAxis` keeps 0/1/2 for the
# axis-aligned family because its ONNX output is a 3-wide head and that contract
# must not move, so the fourth class is derived here instead: the view-aligned
# family wins a viewpoint when its headroom beats the axis family's.
VIEW_DEPTH_MODE = 3

# Width of the split-mode classification head (plan stage 3, item 1, head A).
# Class semantics are exactly the `view_depth_mode_label` target domain:
# 0 = axis-aligned X, 1 = axis-aligned Y, 2 = axis-aligned Z,
# 3 = VIEW_DEPTH_MODE (view-aligned depth split).
MODE_CLASS_COUNT = VIEW_DEPTH_MODE + 1

# REPORTING threshold for the depth-mae metric only. Deliberately generous: the
# label is new and its cost landscape is not characterised across real datasets
# yet, so it must never fail a run. It exists to put the metric beside the axis
# and offset gates that do gate.
GATE_DEPTH_MAE_REPORT = 0.35

LOSS_KINDS = ("hard_ce", "soft_ce", "expected_cost", "multi_task", "near_tie_ce")
# near_tie_ce: an axis counts as tied when its best finite candidate is within this
# fraction of the row's optimum (the labeler's own 1 % near-tie rule).
NEAR_TIE_MARGIN = 0.01


def near_tie_axis_target(costs: "torch.Tensor", margin: float = NEAR_TIE_MARGIN) -> "torch.Tensor":
    """Soft axis target spread uniformly over every near-tied axis.

    `bestAxis` is an arbitrary pick among axes whose costs differ by < 1 % on
    ~98 % of bunny views, so this target puts equal mass on each such axis
    instead of forcing one. Axes with no finite candidate get zero mass.
    """
    _torch_guard()
    per_axis = costs.reshape(costs.shape[0], 3, -1)
    finite = torch.isfinite(per_axis)
    axis_best = torch.where(finite, per_axis, torch.full_like(per_axis, float("inf"))).min(dim=2).values
    row_best = axis_best.min(dim=1, keepdim=True).values
    tied = (axis_best <= row_best * (1.0 + margin)) & torch.isfinite(axis_best)
    tied = tied.to(costs.dtype)
    return tied / tied.sum(dim=1, keepdim=True).clamp_min(1.0)


def _require_torch() -> None:
    if not TORCH_AVAILABLE:
        raise ImportError(
            "model1 requires torch (pip install torch); the experiment "
            "infrastructure runs without it via --dry-run")


# ---------------------------------------------------------------------------
# Data (thin wrapper over dataset_preprocessor: adds the raw cost vector)
# ---------------------------------------------------------------------------

if TORCH_AVAILABLE:

    class NospSplitDataset(Dataset):
        """
        One split of a prepared dataset, as tensors including the RAW cost vector.

        `dataset_preprocessor.NOSPDataset` deliberately returns only
        (pose, axis, offset[, soft]) — enough for hard/soft CE, but not for the
        cost-aware objectives, which need `interpolated_offset_cost` over the
        153-candidate grid. Reusing the preprocessor's normalization and split
        definitions while carrying the costs here keeps one source of truth for
        the splits and one for the tensors.

        Defined only when torch is importable (like `losses.py`'s torch twins):
        this module must stay importable in a torch-free environment so callers
        can report "install torch" instead of dying on a NameError. Class-body
        annotations are strings (`from __future__ import annotations`), so the
        `DataBundle` annotation below is not evaluated at import time.
        """

        def __init__(self,
                     records: np.ndarray,
                     poses: np.ndarray,
                     costs: np.ndarray,
                     t_grid: np.ndarray,
                     indices: Sequence[int],
                     soft_labels: Optional[np.ndarray] = None):
            self.indices = np.asarray(indices, dtype=np.int64)
            self.poses = np.asarray(poses[self.indices], dtype=np.float32)
            self.costs = np.asarray(costs[self.indices], dtype=np.float32)
            self.t_grid = np.asarray(t_grid, dtype=np.float32)
            sub = records[self.indices]
            self.axes = np.asarray(sub["bestAxis"], dtype=np.int64)
            self.offsets = np.asarray(sub["bestT"], dtype=np.float32).reshape(-1, 1)
            self.best_cost = np.asarray(sub["bestCost"], dtype=np.float32).reshape(-1)
            # SAH reference cost of the same view: the denominator of the
            # cost-regret report (evaluate's cost_ratio_sah). Optional field.
            self.sah_cost = (np.asarray(sub["sahCost"], dtype=np.float32).reshape(-1)
                             if "sahCost" in (sub.dtype.names or ()) else None)
            # View-aligned depth target, carried RAW. A non-finite value is a
            # legitimately unlabelled viewpoint and must reach the loss intact so
            # masked_smooth_l1 can drop that row instead of regressing against 0.
            self.depths = np.asarray(sub["viewDepthBestT"], dtype=np.float32).reshape(-1)
            # Split-mode label (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE), derived with
            # view_depth_mode_label below. It is kept OFF the item dict on
            # purpose: that dict's key set is a frozen consumer contract, so
            # DataBundle.loader injects the label as the "mode" batch key via
            # ModeLabelledDataset instead.
            self.modes = view_depth_mode_label(sub)
            self.soft = (None if soft_labels is None
                         else np.asarray(soft_labels[self.indices], dtype=np.float32))
            if self.costs.shape[1] != CANDIDATE_COUNT:
                raise ValueError(
                    f"cost vectors must be (N, {CANDIDATE_COUNT}), got {self.costs.shape}")

        def __len__(self) -> int:
            return len(self.indices)

        def __getitem__(self, i: int) -> Dict[str, Any]:
            item = {
                "pose": torch.from_numpy(self.poses[i]),
                "axis": torch.tensor(int(self.axes[i]), dtype=torch.long),
                "offset": torch.from_numpy(self.offsets[i]),
                "costs": torch.from_numpy(self.costs[i]),
                # C_best is the denominator of the expected-cost objective; it comes
                # from the labeler's own optimum, not from a re-scan of the grid, so
                # a degenerate/invalid candidate vector cannot silently rescale it.
                "best_cost": torch.tensor(float(self.best_cost[i]), dtype=torch.float32),
                # View-aligned depth target, unmasked here: the masking decision
                # belongs to the loss (losses.masked_smooth_l1), not the loader.
                "depth": torch.tensor(float(self.depths[i]), dtype=torch.float32),
            }
            if self.soft is not None:
                item["soft"] = torch.from_numpy(self.soft[i])
            if self.sah_cost is not None:
                item["sah_cost"] = torch.tensor(float(self.sah_cost[i]), dtype=torch.float32)
            return item

    class ModeLabelledDataset(Dataset):
        """
        Loader-side view over a `NospSplitDataset` that adds the "mode" key.

        The base dataset's item key set is frozen by its consumers, so the
        split-mode label is injected one level up instead: `DataBundle.loader`
        wraps every split in this view, and `compute_loss` reads `batch["mode"]`
        exactly like it reads `batch["depth"]`. The label values are the
        `view_depth_mode_label` targets (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE).
        """

        def __init__(self, base: "NospSplitDataset"):
            self.base = base

        def __len__(self) -> int:
            return len(self.base)

        def __getitem__(self, i: int) -> Dict[str, Any]:
            item = dict(self.base[i])
            item["mode"] = torch.tensor(int(self.base.modes[i]), dtype=torch.long)
            return item


@dataclass
class DataBundle:
    """Prepared dataset + per-split datasets + the t grid they index."""
    prepared: PreparedData
    t_grid: np.ndarray
    splits: Dict[str, Sequence[int]]
    datasets: Dict[str, NospSplitDataset] = field(default_factory=dict)
    strategy: str = "interleaved"

    def loader(self, name: str, batch_size: int, shuffle: bool,
               seed: int = 0) -> "DataLoader":
        """Batch loader; batches carry the extra "mode" split-mode label key."""
        gen = torch.Generator()
        gen.manual_seed(int(seed))
        return DataLoader(ModeLabelledDataset(self.datasets[name]),
                          batch_size=batch_size,
                          shuffle=shuffle, generator=gen, drop_last=False)


def build_t_grid(header: Any, candidate_count: int = CANDIDATE_COUNT) -> np.ndarray:
    """
    The candidate offset grid the C++ labeler swept, reconstructed from the
    file header (t_min, t_step) — 51 samples per axis, axis-major. Deriving it
    from the file rather than hard-coding keeps Python and the C++ writer from
    silently disagreeing about what candidate k means.
    """
    per_axis = candidate_count // AXIS_COUNT
    return (float(header.t_min)
            + np.arange(per_axis, dtype=np.float64) * float(header.t_step)).astype(np.float32)


def build_data(config: ExperimentConfig) -> DataBundle:
    """Load, verify, normalize and split the dataset named by the config."""
    _require_torch()  # NospSplitDataset only exists when torch is importable
    data_cfg = config.section("data")
    raw_path = str(data_cfg["dataset"]).strip()
    # One resolver shared with experiment.dataset_manifest (dataset-
    # fingerprint-chain): the file trained on and the file hashed into the run
    # manifest can no longer differ by the working directory.
    from nosp_train.experiment import resolve_repo_path
    path = resolve_repo_path(raw_path) if raw_path else Path(raw_path)
    if not raw_path or not path.is_file():
        raise FileNotFoundError(
            f"data.dataset must point at an existing .nospds file (got {path})")

    prepared = prepare(path,
                       distance_multiplier=float(data_cfg["distance_multiplier"]),
                       tau=float(data_cfg["soft_label_tau"]),
                       cap_threshold=float(config.section("split")["cap_threshold"]))
    strategy = str(config.section("split")["strategy"])
    split = prepared.splits[strategy]

    poses = normalize_poses(prepared.records, prepared.stats)

    costs = np.asarray(prepared.records["costVector"], dtype=np.float32)
    t_grid = build_t_grid(prepared.header)

    bundle = DataBundle(prepared=prepared, t_grid=t_grid,
                        splits={"train": split.train, "val": split.val, "test": split.test},
                        strategy=strategy)
    for name, idx in bundle.splits.items():
        bundle.datasets[name] = NospSplitDataset(
            prepared.records, poses, costs, t_grid, idx, prepared.soft_labels)
    if len(bundle.datasets["train"]) == 0:
        raise ValueError("the training split is empty; check the split strategy")
    return bundle


def soft_offset_target(costs: "torch.Tensor",
                       axis: "torch.Tensor",
                       t_grid: "torch.Tensor",
                       tau: float) -> "torch.Tensor":
    """
    E[t | best axis] under the per-axis cost distribution softmax(-C/ tau).

    The offset analogue of the axis marginal target: rather than regressing to
    the single argmin t (which is meaningless for near-ties, and the dataset
    flags them), regress to the cost-weighted mean offset on the target axis.
    """
    _require_torch()
    c = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    rows = torch.arange(c.shape[0], device=c.device)
    per_axis = c[rows, axis.reshape(-1).long()]                      # (N, 51)
    probs = losses_mod.soft_targets(per_axis, tau=tau)               # (N, 51)
    return (probs * t_grid.reshape(1, -1)).sum(dim=1, keepdim=True)  # (N, 1)


# ---------------------------------------------------------------------------
# Architecture
#
# CONSOLIDATION (backlog `consolidate-loss-and-architecture-duplication`, sub-
# task `single-model1-architecture`): there is exactly ONE Model 1 network
# implementation — `nosp_train.model1_architecture.Model1ResMLP` (that module
# holds the decision record). Everything below is compatibility naming for the
# historical `model1` surface: the same classes re-exported under their old
# names, plus `SplitResMLP`, a thin façade that keeps its frozen contract
# (3-tuple `forward`, 5-key `predict`) on top of the canonical body. No
# architecture math lives in this module.
# ---------------------------------------------------------------------------

def _torch_guard():
    _require_torch()


if TORCH_AVAILABLE:
    from nosp_train.model1_architecture import (
        Model1ResMLP,
        PoseFourierEncoder,
        ResMLPBlock as ResidualBlock,
    )

    class SplitResMLP(Model1ResMLP):
        """
        Compatibility façade over the canonical `Model1ResMLP`
        (nosp_train.model1_architecture — see its docstring for the decision
        record). Every layer, every forward computation and every output lives
        in `Model1ResMLP`; this subclass only pins the historical
        `SplitResMLP` surface that existing tests and callers depend on:

        * constructor keywords `in_dim` / `bands` (not `input_dim` /
          `fourier_bands`), `bands` defaulting to 6, and the offset head
          squashed into the FULL open interval (0, 1) (`offset_min=0`,
          `offset_max=1`) rather than the (0.1, 0.9) training band;
        * `forward` keeps its historical 3-tuple (axis_logits, split_offset,
          depth) because existing callers unpack exactly three values — the
          4-way mode head stays behind `forward_with_mode`;
        * `predict` keeps its exact five keys (inherited unchanged).

        State-dict compatible with `Model1ResMLP`: identical module tree and
        parameter names, so checkpoints move freely between the two names.

        `offset` is a sigmoid in (0, 1); the runtime additionally clamps to
        [0.05, 0.95], and a prediction outside that band means a broken head
        rather than something to silently fix here. `depth_t` is the
        camera-relative view-aligned split position, squashed into
        [VIEW_DEPTH_T_MIN, VIEW_DEPTH_T_MAX]. `depth_t` is a THIRD return value
        rather than a wider axis head because the exported ONNX graph keeps
        `axis_logits` at 3 wide (an existing contract other code reads) and
        adds `view_depth_distance` beside it.
        """

        def __init__(self,
                     in_dim: int = POSE_DIM,
                     hidden_width: int = 128,
                     depth: int = 4,
                     bands: int = 6,
                     include_raw: bool = True):
            super().__init__(input_dim=in_dim, hidden_width=hidden_width,
                             depth=depth, fourier_bands=bands,
                             include_raw=include_raw, num_axes=AXIS_COUNT,
                             offset_min=0.0, offset_max=1.0)

        def forward(self, pose: "torch.Tensor"
                    ) -> Tuple["torch.Tensor", "torch.Tensor", "torch.Tensor"]:
            """Frozen contract: (axis_logits, split_offset, depth)."""
            axis_logits, offset, depth_t, _mode_logits = self.forward_with_mode(pose)
            return axis_logits, offset, depth_t


def model_from_config(config: ExperimentConfig, in_dim: int = POSE_DIM) -> "nn.Module":
    """Construct the model described by the config (architecture only)."""
    _torch_guard()
    m = config.section("model")
    enc = config.section("encoding")
    bands = int(enc["L"]) if bool(enc["enabled"]) and not bool(enc["ablation"]) else 0
    mirror = int(m.get("fourier_L", bands))
    if bands > 0 and mirror != bands:
        print(f"[model1] encoding.L={bands} but model.fourier_L={mirror}; "
              f"using encoding.L (the C++ encoder mirror must match the graph)")
    return SplitResMLP(in_dim=in_dim,
                       hidden_width=int(m["hidden_width"]),
                       depth=int(m["depth"]),
                       bands=bands,
                       include_raw=True)


# ---------------------------------------------------------------------------
# Losses
# ---------------------------------------------------------------------------

def compute_loss(kind: str,
                 axis_logits: "torch.Tensor",
                 offset: "torch.Tensor",
                 batch: Mapping[str, "torch.Tensor"],
                 t_grid: "torch.Tensor",
                 tau: float = 1.0,
                 lambda_offset: float = 1.0,
                 depth: Optional["torch.Tensor"] = None,
                 lambda_depth: float = 1.0,
                 mode_logits: Optional["torch.Tensor"] = None,
                 lambda_mode: float = 1.0) -> Tuple["torch.Tensor", Dict[str, float]]:
    """
    Multi-task objective

        L = L_axis_ce + lambda_mode * L_mode
            + lambda_offset * L_axis_offset
            + lambda_depth * SmoothL1(t_depth_pred, t_depth_gt) + L_cost

    where L_mode is the cross-entropy of the 4-way split-mode head against the
    `view_depth_mode_label` target carried in `batch["mode"]` (plan stage 3,
    item 2; the plan writes L_mode with weight 1, which is `lambda_mode`'s
    default).

    CONSOLIDATION (backlog `consolidate-loss-and-architecture-duplication`,
    sub-task `single-composite-loss`): the terms are NOT implemented here.
    This function only maps `loss.kind` onto the single shared definition
    `nosp_train.losses.composite_model1_loss` (which every other Model 1
    objective also calls) and renames its terms into the historical metric
    keys. Variants differ only in configuration:

        hard_ce       hard axis CE + lambda_offset * SmoothL1(t, bestT)
        soft_ce       soft axis CE vs axis_marginal(costs, tau)
                      + lambda_offset * SmoothL1(t, E[t | best axis, tau])
        expected_cost SmoothL1(t, bestT) + mean E[C]/C_best
        multi_task    hard_ce's supervised pair + expected_cost's cost term
        near_tie_ce   soft axis CE vs a uniform target over the near-tied axes
                      (best cost within NEAR_TIE_MARGIN) + lambda_offset * SmoothL1(t, bestT)

    Returns (total, parts) where `parts` holds the detached scalars for the
    epoch log, so a run's metrics.csv records which term moved rather than only
    the sum.

    `depth` is OPTIONAL: callers that drive only the axis/offset pair keep
    working untouched, and the depth term then contributes exactly zero.
    `mode_logits` follows the same convention: without it the mode term is
    exactly zero, and with it the batch must carry the "mode" target.
    """
    _torch_guard()
    if kind not in LOSS_KINDS:
        raise ValueError(f"unknown loss kind {kind!r}; expected one of {LOSS_KINDS}")

    costs = batch["costs"]
    axis = batch["axis"].reshape(-1).long()
    target_offset = batch["offset"].reshape(-1, 1)

    # -- per-kind configuration of the shared axis/offset terms -------------
    axis_hard: Optional["torch.Tensor"] = None
    axis_soft: Optional["torch.Tensor"] = None
    offset_target = target_offset
    if kind in ("hard_ce", "multi_task"):
        axis_hard = axis
    elif kind == "soft_ce":
        axis_soft = losses_mod.axis_marginal(costs, tau=tau)
        offset_target = soft_offset_target(costs, axis, t_grid, tau)
    elif kind == "near_tie_ce":
        axis_soft = near_tie_axis_target(costs)

    use_cost = kind in ("expected_cost", "multi_task")

    # View-aligned depth term. MASKED, never defaulted (the shared composite
    # drops unlabelled rows and returns a graph-connected zero for an
    # all-masked batch, so backward() stays safe).
    depth_target = batch["depth"].reshape(-1) if depth is not None else None

    # Split-mode term (plan stage 3, item 1, head A). The target is the
    # `view_depth_mode_label` class in batch["mode"]; unlike the depth label it
    # is always defined, so it needs no masking - only the same opt-in
    # convention as the depth term (absent head output = zero contribution).
    mode_target = batch["mode"].reshape(-1).long() if mode_logits is not None else None

    total, terms = losses_mod.composite_model1_loss(
        axis_logits, offset,
        axis_hard_target=axis_hard,
        axis_soft_target=axis_soft,
        offset_target=offset_target,
        depth_pred=depth,
        depth_target=depth_target,
        mode_logits=mode_logits,
        mode_target=mode_target,
        costs=costs if use_cost else None,
        # C_best comes from the labeler's own optimum (the batch's bestCost),
        # not from a re-scan of the grid: the normalization of the deployment
        # objective must not be rescaled by a degenerate candidate vector.
        c_best=batch["best_cost"].reshape(-1) if use_cost else None,
        lambda_offset=float(lambda_offset),
        lambda_depth=float(lambda_depth),
        lambda_mode=float(lambda_mode),
    )

    parts: Dict[str, float] = {
        "ce": float(terms["axis_ce"].detach()),
        "offset": float(terms["offset"].detach()),
        "depth": float(terms["depth"].detach()),
        "mode": float(terms["mode"].detach()),
    }
    if use_cost:
        parts["expected_cost"] = float(terms["expected_cost"].detach())
    return total, parts


# ---------------------------------------------------------------------------
# Derived mode label (axis-aligned family vs view-aligned family)
# ---------------------------------------------------------------------------

def view_depth_mode_label(records: np.ndarray) -> np.ndarray:
    """
    Which family won each viewpoint: VIEW_DEPTH_MODE (3) when the view-aligned
    family's headroom beats the axis-aligned family's, else `bestAxis`.

    Derived rather than stored: the on-disk record already carries both
    headrooms, and widening `bestAxis` past 0/1/2 would break its existing
    consumers and the 3-wide axis head's ONNX contract. This is the target for
    a future mode-classification head (plan stage 3, item 1, head A).

    Definition (view-depth-mode-label-skew). Both headrooms are percent of
    unconstrained SAH from ONE labeler pass, positive = the family beats SAH:
        headroomPct          = (sahCost - bestSplit.cost)    / sahCost * 100
        viewDepthHeadroomPct = (sahCost - viewDepthBestCost) / sahCost * 100
    VIEW iff both are finite and vh > ah (strict: a tie goes to the axis
    family); a non-finite headroom never promotes VIEW. Candidate costs within
    1 % of each other are labeler near-ties, so differences below ~1 pp are
    noise. On the canonical bunny datasets the rule yields VIEW = 5 / 5000 and
    26 / 6000; a 0.5 pp margin leaves 0 and 1; the absolute rule vh > 0 gives
    2.84 % / 16.42 % (`tools/training/mode_label_balance.py`,
    `.ignore/benchmark_results/mode_label_class_balance.md`). The skew is the
    measured physics (design_intent §1.3), not a labelling bug; the rule is
    kept as the faithful "family winner" label and VIEW is reported as a
    rare class (decision 2026-10-14; revisit only if the wide-band re-audit
    makes the view family win above the noise floor on a non-trivial share).
    """
    axis = np.asarray(records["bestAxis"], dtype=np.int64)
    view_headroom = np.asarray(records["viewDepthHeadroomPct"], dtype=np.float64)
    axis_headroom = np.asarray(records["headroomPct"], dtype=np.float64)
    out = axis.copy()
    # Non-finite headrooms never win: an unusable label must not silently
    # promote the view-aligned family.
    wins = (np.isfinite(view_headroom) & np.isfinite(axis_headroom)
            & (view_headroom > axis_headroom))
    out[wins] = VIEW_DEPTH_MODE
    return out


# ---------------------------------------------------------------------------
# Evaluation + acceptance gates
# ---------------------------------------------------------------------------

def evaluate(model: "nn.Module",
             loader: "DataLoader",
             t_grid: np.ndarray,
             tau: float = 1.0,
             lambda_offset: float = 1.0,
             loss_kind: str = "hard_ce",
             device: Optional["torch.device"] = None,
             lambda_depth: float = 1.0,
             lambda_mode: float = 1.0) -> Dict[str, float]:
    """
    Split-level metrics. `expected_cost_ratio` is the deployment objective
    (mean E[C]/C_best at the predicted (axis distribution, t_hat)); the plan's
    gates read `axis_accuracy` and `offset_mae`.

    `depth_mae` is the view-aligned split-position error, averaged over the
    rows that actually carry a label — unlabelled rows are excluded from BOTH
    the numerator and the denominator, so a sparse label cannot look better
    (or worse) than it is.

    `mode_accuracy` is the 4-way split-mode accuracy (argmax over the mode head
    against the `view_depth_mode_label` target); the label is always defined,
    so every row counts.
    """
    _torch_guard()
    device = device or torch.device("cpu")
    t_tensor = torch.as_tensor(t_grid, dtype=torch.float32, device=device)

    model.eval()
    n = 0
    correct = 0
    tie_correct = 0
    mode_correct = 0
    abs_err = 0.0
    ec_sum = 0.0
    loss_sum = 0.0
    oracle_sum = 0.0
    depth_abs_err = 0.0
    depth_n = 0
    # Cost-regret report (backlog model1-generalizer, cost-regret-metric): the
    # deployed (argmax axis, t_hat) cost and every constant cell, each over C_SAH.
    sah_sum = 0.0
    sah_n = 0
    cell_sum: Optional["torch.Tensor"] = None

    with torch.no_grad():
        for batch in loader:
            batch = {k: v.to(device) for k, v in batch.items()}
            logits, offset, depth_t, mode_logits = model.forward_with_mode(batch["pose"])
            total, _ = compute_loss(loss_kind, logits, offset, batch, t_tensor,
                                    tau=tau, lambda_offset=lambda_offset,
                                    depth=depth_t, lambda_depth=lambda_depth,
                                    mode_logits=mode_logits,
                                    lambda_mode=lambda_mode)
            b = batch["pose"].shape[0]
            loss_sum += float(total) * b

            pred_axis = logits.argmax(dim=1)
            correct += int((pred_axis == batch["axis"].reshape(-1)).sum())
            # Tie-aware criterion (reported, never gated): the predicted axis is
            # any axis within NEAR_TIE_MARGIN of the optimum, not only bestAxis.
            tie_target = near_tie_axis_target(batch["costs"])
            tie_correct += int((tie_target.gather(1, pred_axis.reshape(-1, 1)) > 0).sum())
            mode_correct += int((mode_logits.argmax(dim=1)
                                 == batch["mode"].reshape(-1)).sum())
            abs_err += float((offset - batch["offset"].reshape(-1, 1)).abs().sum())

            target_depth = batch["depth"].reshape(-1)
            valid_depth = torch.isfinite(target_depth)
            if bool(valid_depth.any()):
                depth_abs_err += float(
                    (depth_t.reshape(-1)[valid_depth]
                     - target_depth[valid_depth]).abs().sum())
                depth_n += int(valid_depth.sum())

            probs = torch.softmax(logits, dim=1)
            per_axis_cost = losses_mod.interpolated_offset_cost(
                batch["costs"], offset, axis=None)
            best = batch["best_cost"].reshape(-1).clamp_min(1e-6)
            ec_sum += float(((probs * per_axis_cost).sum(dim=1) / best).sum())
            oracle_sum += float((per_axis_cost.min(dim=1).values / best).sum())
            if "sah_cost" in batch:
                sah = batch["sah_cost"].reshape(-1).clamp_min(1e-6)
                deployed = per_axis_cost.gather(1, pred_axis.reshape(-1, 1)).reshape(-1)
                sah_sum += float((deployed / sah).sum())
                # Constant cells: a degenerate candidate takes the metrics
                # primitives' penalty (10x the row's max finite cost).
                costs = batch["costs"]
                finite = torch.isfinite(costs)
                cap = torch.where(finite, costs, torch.zeros_like(costs)).max(dim=1).values * 10.0
                filled = torch.where(finite, costs, cap.reshape(-1, 1).expand_as(costs))
                cells = (filled / sah.reshape(-1, 1)).sum(dim=0)
                cell_sum = cells if cell_sum is None else cell_sum + cells
                sah_n += b
            n += b

    if n == 0:
        raise ValueError("evaluation loader is empty")
    out = {
        "loss": loss_sum / n,
        "axis_accuracy": correct / n,
        "tie_aware_axis_accuracy": tie_correct / n,
        "mode_accuracy": mode_correct / n,
        "offset_mae": abs_err / n,
        # NaN when no row carried a depth label, which is the honest signal
        # here rather than a 0.0 that would read as "perfect".
        "depth_mae": (depth_abs_err / depth_n) if depth_n > 0 else float("nan"),
        "depth_labeled": depth_n,
        "expected_cost_ratio": ec_sum / n,
        "oracle_cost_ratio": oracle_sum / n,
        "samples": n,
    }
    if sah_n > 0 and cell_sum is not None:
        # Reported, never gated (rule 4): C/C_SAH of the model's deployed split and
        # of the best single (axis, t) cell over this split; regret > 0 means the
        # model costs more than always answering that one constant cell.
        out["cost_ratio_sah"] = sah_sum / sah_n
        out["best_constant_cost_ratio_sah"] = float(cell_sum.min()) / sah_n
        out["regret_vs_best_constant"] = out["cost_ratio_sah"] - out["best_constant_cost_ratio_sah"]
    return out


@dataclass
class GateResult:
    """
    Plan §3 acceptance: axis accuracy > 0.90 and offset MAE < 0.05.

    `depth_mae` is REPORTED alongside the gates but never gates: the
    view-aligned label is too new for a hard threshold to mean anything (see
    GATE_DEPTH_MAE_REPORT). It is NaN when the evaluation set carried no depth
    labels at all, which is the honest signal rather than a flattering 0.0.
    """
    axis_accuracy: float
    offset_mae: float
    depth_mae: float = float("nan")
    failures: List[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures

    def as_dict(self) -> Dict[str, Any]:
        return {"axis_accuracy": self.axis_accuracy,
                "offset_mae": self.offset_mae,
                "depth_mae": self.depth_mae,
                "axis_accuracy_gate": GATE_AXIS_ACCURACY,
                "offset_mae_gate": GATE_OFFSET_MAE,
                "depth_mae_report_gate": GATE_DEPTH_MAE_REPORT,
                "passed": self.passed,
                "failures": list(self.failures)}


def check_acceptance(metrics: Mapping[str, float],
                     axis_gate: float = GATE_AXIS_ACCURACY,
                     mae_gate: float = GATE_OFFSET_MAE) -> GateResult:
    failures: List[str] = []
    acc = float(metrics["axis_accuracy"])
    mae = float(metrics["offset_mae"])
    if not acc > axis_gate:
        failures.append(f"axis accuracy {acc:.4f} is not > {axis_gate:.2f}")
    if not mae < mae_gate:
        failures.append(f"offset MAE {mae:.4f} is not < {mae_gate:.2f}")
    # Reported only, deliberately NOT a gate: a dataset with no depth labels at
    # all yields NaN here and must not fail the run.
    depth_mae = float(metrics.get("depth_mae", float("nan")))
    return GateResult(axis_accuracy=acc, offset_mae=mae, depth_mae=depth_mae,
                      failures=failures)


def offset_ambiguity_report(bundle: DataBundle, tau: float = 1.0) -> Dict[str, Any]:
    """
    Context for the offset-MAE gate, per split, without torch.

    `bestT` is the argmin of a DISCRETE candidate sweep, so the target is only
    as meaningful as the cost landscape is peaked. Two references are reported
    next to the gate:

      soft_expectation_mae : MAE of the cost-weighted expected offset against
                             bestT. This is a REFERENCE ESTIMATOR (it trades
                             label fidelity for cost), not a lower bound — a
                             model that reproduces bestT can beat it, so do not
                             read it as the floor on achievable MAE.
      constant_mean_mae    : MAE of the trivial constant predictor (the split's
                             mean bestT). A gate above this value would be
                             passed by a model that learned nothing; the gate
                             is only informative when it sits well below it.
      near_tie_fraction    : share of views the labeler flagged `nearTie`.
                             Near-total values mean the flag is not separating
                             anything on this dataset, not that the labels are
                             unusable.
    """
    records = bundle.prepared.records
    costs = np.asarray(records["costVector"], dtype=np.float64)
    best_t = np.asarray(records["bestT"], dtype=np.float64)
    best_axis = np.asarray(records["bestAxis"], dtype=np.int64)
    near_tie = np.asarray(records["nearTie"]).astype(bool)

    c = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    rows = np.arange(c.shape[0])
    per_axis = c[rows, best_axis]                     # (N, 51) on the target axis
    # Softmax over ONE axis' 51 candidates. `losses.soft_targets_numpy` validates
    # the full 153-wide candidate grid, so it cannot take this slice; the
    # degenerate-row policy (all-invalid -> uniform) mirrors it exactly.
    logits = -per_axis / float(tau)
    all_bad = ~np.isfinite(logits).any(axis=1)
    logits = np.where(all_bad[:, None], 0.0, logits)
    logits = np.where(np.isnan(logits), -np.inf, logits)
    logits = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(logits)
    probs = exp / np.maximum(exp.sum(axis=1, keepdims=True), 1e-300)
    probs[all_bad] = 1.0 / per_axis.shape[1]
    expected_t = (probs * bundle.t_grid.reshape(1, -1)).sum(axis=1)

    report: Dict[str, Any] = {"tau": float(tau)}
    for name, idx in bundle.splits.items():
        idx = np.asarray(idx, dtype=np.int64)
        if idx.size == 0:
            continue
        target = best_t[idx]
        const_mae = float(np.abs(target.mean() - target).mean())
        report[name] = {
            "samples": int(idx.size),
            "best_t_mean": float(target.mean()),
            "best_t_std": float(target.std()),
            "near_tie_fraction": float(near_tie[idx].mean()),
            "soft_expectation_mae": float(np.abs(expected_t[idx] - target).mean()),
            "constant_mean_mae": const_mae,
            "gate_beats_trivial": bool(GATE_OFFSET_MAE < const_mae),
        }
    return report


# ---------------------------------------------------------------------------
# Training session (the epoch/payload callables train.py asks for)
# ---------------------------------------------------------------------------

class TrainingSession:
    """
    Owns model, optimizer, scheduler, data and the test split across epochs.

    `nosp_train.train.run` drives the loop (seeding, metrics.csv, checkpoint
    hashes, early stopping) and calls back into `epoch_fn`; the session keeps
    the live model so the caller can run the acceptance gates on the *trained*
    weights after the run finishes, without reloading a checkpoint.
    """

    def __init__(self, config: ExperimentConfig, bundle: Optional[DataBundle] = None,
                 device: Optional["torch.device"] = None):
        _torch_guard()
        self.config = config
        self.bundle = bundle if bundle is not None else build_data(config)
        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")

        # The session owns its initialization: seed BEFORE the weights are drawn.
        # `train.run` seeds again, but only after the session exists, so without
        # this the first run of a process initialized from torch's random
        # per-process seed and every later run from the previous run's leftover
        # RNG state (model1-first-seed-nondeterminism).
        seed_everything(int(config.seed))
        self.model = model_from_config(config).to(self.device)
        optim_cfg = config.section("optim")
        self.optimizer = torch.optim.AdamW(self.model.parameters(),
                                           lr=float(optim_cfg["lr"]),
                                           weight_decay=float(optim_cfg["weight_decay"]))
        self.scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(
            self.optimizer, T_max=max(1, int(optim_cfg["epochs"])))

        data_cfg = config.section("data")
        self.batch_size = int(data_cfg["batch_size"])
        seed = int(config.seed)
        self.train_loader = self.bundle.loader("train", self.batch_size, True, seed)
        self.val_loader = self.bundle.loader("val", self.batch_size, False, seed)
        self.test_loader = self.bundle.loader("test", self.batch_size, False, seed)

        loss_cfg = config.section("loss")
        self.loss_kind = str(loss_cfg["kind"])
        self.tau = float(loss_cfg["tau"])
        self.lambda_offset = float(loss_cfg["lambda_offset"])
        # Absent from older configs, so it must default rather than KeyError.
        self.lambda_depth = float(loss_cfg.get("lambda_depth", 1.0))
        self.lambda_mode = float(loss_cfg.get("lambda_mode", 1.0))
        self.t_grid = torch.as_tensor(self.bundle.t_grid, dtype=torch.float32,
                                      device=self.device)

    # -- epoch callbacks for train.run --------------------------------------
    def epoch_fn(self, epoch: int, ctx: Mapping[str, Any]) -> Dict[str, float]:
        train = self.train_epoch()
        val = self.evaluate_split("val")
        self.scheduler.step()
        self._log_details(ctx, epoch, train, val)
        # MetricsLogger fixes its column set, so metrics.csv carries only the
        # canonical four; every extra diagnostic that a reviewer would want
        # (the loss breakdown, val MAE, the oracle ratio, the LR) goes to the
        # sidecar below, inside the same run directory.
        return {
            "train_loss": train["loss"],
            "val_loss": val["loss"],
            "val_axis_accuracy": val["axis_accuracy"],
            "val_expected_cost_ratio": val["expected_cost_ratio"],
        }

    DETAIL_FIELDS = ("epoch", "lr", "train_loss", "train_ce", "train_offset",
                     "train_depth", "train_mode", "train_expected_cost",
                     "val_loss", "val_axis_accuracy", "val_offset_mae",
                     "val_depth_mae", "val_mode_accuracy",
                     "val_expected_cost_ratio", "val_oracle_cost_ratio")

    def _log_details(self, ctx: Mapping[str, Any], epoch: int,
                     train: Mapping[str, float], val: Mapping[str, float]) -> None:
        run_dir = ctx.get("run_dir")
        if run_dir is None:
            return
        path = Path(run_dir.path) / "model1_details.csv"
        write_header = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if write_header:
                writer.writerow(self.DETAIL_FIELDS)
            writer.writerow([
                epoch,
                f"{float(self.optimizer.param_groups[0]['lr']):.8g}",
                f"{train['loss']:.8g}",
                f"{train.get('ce', float('nan')):.8g}",
                f"{train.get('offset', float('nan')):.8g}",
                f"{train.get('depth', float('nan')):.8g}",
                f"{train.get('mode', float('nan')):.8g}",
                f"{train.get('expected_cost', float('nan')):.8g}",
                f"{val['loss']:.8g}",
                f"{val['axis_accuracy']:.8g}",
                f"{val['offset_mae']:.8g}",
                f"{val['depth_mae']:.8g}",
                f"{val['mode_accuracy']:.8g}",
                f"{val['expected_cost_ratio']:.8g}",
                f"{val['oracle_cost_ratio']:.8g}",
            ])

    def payload_fn(self) -> Mapping[str, Any]:
        return {k: v.detach().cpu() for k, v in self.model.state_dict().items()}

    # -- internals ---------------------------------------------------------
    def train_epoch(self) -> Dict[str, float]:
        self.model.train()
        n = 0
        agg: Dict[str, float] = {}
        for batch in self.train_loader:
            batch = {k: v.to(self.device) for k, v in batch.items()}
            self.optimizer.zero_grad(set_to_none=True)
            logits, offset, depth_t, mode_logits = self.model.forward_with_mode(
                batch["pose"])
            total, parts = compute_loss(self.loss_kind, logits, offset, batch,
                                        self.t_grid, tau=self.tau,
                                        lambda_offset=self.lambda_offset,
                                        depth=depth_t,
                                        lambda_depth=self.lambda_depth,
                                        mode_logits=mode_logits,
                                        lambda_mode=self.lambda_mode)
            total.backward()
            self.optimizer.step()

            b = batch["pose"].shape[0]
            n += b
            agg["loss"] = agg.get("loss", 0.0) + float(total.detach()) * b
            for key, value in parts.items():
                agg[key] = agg.get(key, 0.0) + value * b
        return {k: v / max(1, n) for k, v in agg.items()}

    def evaluate_split(self, name: str) -> Dict[str, float]:
        loader = {"train": self.train_loader, "val": self.val_loader,
                  "test": self.test_loader}[name]
        return evaluate(self.model, loader, self.bundle.t_grid, tau=self.tau,
                        lambda_offset=self.lambda_offset,
                        loss_kind=self.loss_kind, device=self.device,
                        lambda_depth=self.lambda_depth,
                        lambda_mode=self.lambda_mode)

    def evaluate_test(self) -> Dict[str, float]:
        return self.evaluate_split("test")

    def acceptance(self) -> GateResult:
        return check_acceptance(self.evaluate_test())


def make_epoch_functions(config: ExperimentConfig,
                         session: Optional[TrainingSession] = None
                         ) -> Tuple[Any, Any, TrainingSession]:
    """
    (epoch_fn, payload_fn, session) for `nosp_train.train.run`.

    Returned as a triple so a caller that wants the trained weights (the CLI's
    acceptance gates) gets the session back instead of having to rebuild it.
    """
    _torch_guard()
    session = session or TrainingSession(config)
    return session.epoch_fn, session.payload_fn, session
