"""
Idea 157 -- pure pieces of the grid classifier with OFFSET BINS (plan: .ignore/implementation/
plan_grid_classifier_offset_bins.md; owner_decisions item 84; todo `grid-classifier-offset-bins`).

Idea 130 picks one of the 21 family-3 normals with a softmax and reads the offset t from a per-class
sigmoid head trained with SmoothL1. That offset is never one of the 25 measured offsets, and it cost
1.24 % of the SAH cost in 130's full run. Here the offset is a class too:

  arm offset_bins   21-way softmax over the normals + 21 x K offset-bin logits (one softmax of K bins
                    per normal). Decode: class = argmax normal, bin = argmax of that normal's K bins,
                    t = the bin's grid offset (a measured candidate). The gated arm.
  arm grid_21x25    one softmax over the joint 21 x K grid, trained as in idea 130 (reported)
  arm constant_most_common  the always-most-common-class ablation (reported)

Everything here is numpy, except build_net / export_onnx / train_offset_bins_net, which import torch
inside the function. Labels are the collector's measured costs; nothing here prices a split.

Tests: playground/157_grid_classifier_offset_bins/tests.
"""
from __future__ import annotations

import csv
from pathlib import Path
from statistics import NormalDist
from typing import Any, Dict, Iterable, List, Optional, Sequence

import numpy as np

from gate_spec import RUN_UNIT, Criterion, GateSpec  # type: ignore  (playground/_shared on sys.path)

NORMALS = 21                     # family 3 (free oriented): the icosphere normals, level 1
FAMILY_ID = 3
T_LO, T_HI = 0.02, 0.98          # kFamilyTMin / kFamilyTMax (SplitFamily.cpp)
INPUT_NAME = "input_features"

ARM_BINS = "offset_bins"
ARM_JOINT = "grid_21x25"
ARM_CONST = "constant_most_common"
BINS_OUTPUTS = ("class_logits", "bin_logits")
JOINT_OUTPUTS = ("joint_logits",)

LATENCY_P99_LIMIT_US = 20.0      # the tighter limit, declared before any run (config latency.declared_p99_limit_us)

# Idea 16's gate sentence, verbatim, then the tighter latency limit the owner asked for (2026-11-17).
GATE = (
    "NOSP-oriented beats AA-SAH and PCA (pooled cost ratio <= 1.00) on the bunny, with the "
    "predicted normal snapped to the 21 family-3 icosphere normals; inference latency < 0.1 ms; "
    "and view-smoothness regularized. Declared tighter before any run: feature building + network + "
    "decode, p99 per decision < 20 us on the native path."
)
DECLARED = ("ACCEPTED as proposed and DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138); "
            "confirmation on 3 seeds")

FULL_SEEDS = 3                   # full mode: the worst of these seeds decides (config full.seeds)
CONFIDENCE_LEVEL = 0.95          # config confidence.level

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("nosp_vs_aa_ratio", "<=", 1.0),
              Criterion("nosp_vs_pca_ratio", "<=", 1.0),
              Criterion("nosp_vs_aa_ci_upper", "<", 1.0),
              Criterion("nosp_vs_pca_ci_upper", "<", 1.0),
              Criterion("inference_latency_us", "<", 100.0),
              Criterion("inference_latency_p99_us", "<", LATENCY_P99_LIMIT_US)),
    quantifier_phrase="NOSP-oriented beats AA-SAH and PCA",
    min_units=1, model_scored=True, min_seeds_full=FULL_SEEDS,
    baseline="AA-SAH (the tool's SAH cost) and the PCA family (3 principal axes x 25 offsets, "
             "best offset per view) on the same held-out views",
    notes="One row per seed (every seed trains both arms from scratch), reduced by worst_seed_row: each metric is "
          "the largest of the seeds, so the gate holds only if EVERY seed holds; the verdict is the worst seed. "
          "nosp_vs_aa_ratio = sum(model cost) / sum(SAH cost), nosp_vs_pca_ratio = sum(model cost) / sum(PCA cost), "
          "over the held-out views where the model plane and the PCA oracle are non-degenerate (the same views for "
          "every seed); every cost is nosp_pred_eval's rebuild + ray trace. nosp_vs_*_ci_upper is the upper end of "
          "the 95 % range of each ratio (delta method over those views), which must be below 1. The model is the "
          "offset_bins arm. inference_latency_us is the mean and inference_latency_p99_us the p99 of one native "
          "decision: feature building + network + decode, all inside the timed region.")


def run_tag(arm: str, seed: int) -> str:
    """Name of one arm trained with one seed: every file, output key and CSV of a seed carries it."""
    return f"{arm}_s{int(seed)}"


def ratio_ci(num: np.ndarray, den: np.ndarray, *, level: float) -> Dict[str, float]:
    """Two-sided range of the ratio of sums R = sum(num) / sum(den) over the views, by the delta method:
    the view-wise linearisation (num_i - R den_i) / sum(den) has standard error sqrt(sum resid^2) / sum(den).
    Deterministic (no resampling). The range is R +/- z(level) * se."""
    num = np.asarray(num, dtype=np.float64)
    den = np.asarray(den, dtype=np.float64)
    if num.shape != den.shape or num.size < 2:
        raise ValueError("ratio_ci needs two equal columns of at least two views")
    if np.any(den <= 0.0):
        raise ValueError("ratio_ci needs positive denominators (SAH or PCA costs)")
    if not 0.0 < float(level) < 1.0:
        raise ValueError("ratio_ci level must be between 0 and 1")
    total = float(den.sum())
    ratio = float(num.sum()) / total
    resid = num - ratio * den
    se = float(np.sqrt(np.sum(resid * resid))) / total
    z = NormalDist().inv_cdf(0.5 + float(level) / 2.0)
    return {"ratio": ratio, "low": ratio - z * se, "high": ratio + z * se, "se": se, "level": float(level),
            "views": int(num.size), "method": "delta method, ratio of sums, linearised over the gated views"}


def worst_seed_row(rows: Sequence[Dict[str, Any]], *, need: int) -> Dict[str, Any]:
    """The one row the gate decides, from one row per seed. Every criterion is a bound that smaller values satisfy,
    so "every seed passes" is the same as "the largest value of each metric passes": the worst seed is that largest
    value. Fewer rows than `need` leave a metric out, and a missing metric never satisfies a criterion."""
    keys = [c.metric for c in GATE_SPEC.criteria]
    if len(rows) < int(need):
        return {"unit": RUN_UNIT, "seeds_measured": len(rows)}
    return {"unit": RUN_UNIT, "seeds_measured": len(rows),
            **{k: max(float(r[k]) for r in rows) for k in keys}}


# -- costs and weights from the measured labels -------------------------------------------------

def cost_cube(costs: np.ndarray, offset_count: int) -> np.ndarray:
    """(N, normals * K) measured candidate costs -> (N, normals, K), non-finite kept as inf.
    Candidate j = normal * K + k (the collector's order)."""
    c = np.asarray(costs, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != NORMALS * offset_count:
        raise ValueError(f"costs must be (N, {NORMALS} x {offset_count}), got {c.shape}")
    return np.where(np.isfinite(c), c, np.inf).reshape(c.shape[0], NORMALS, offset_count)


def per_normal_costs(costs: np.ndarray, offset_count: int) -> np.ndarray:
    """(N, normals * K) -> (N, normals): each normal's cheapest finite offset. A normal with no finite
    cost at any offset has no measured cost and is an error."""
    per = cost_cube(costs, offset_count).min(axis=2)
    if not np.all(np.isfinite(per)):
        raise ValueError("a normal has no finite measured cost at any offset")
    return per


def best_bins(costs: np.ndarray, offset_count: int) -> np.ndarray:
    """(N, normals * K) -> (N, normals) int64: the cheapest measured offset bin of EVERY normal
    (lowest bin on a tie). The bin head's targets: one per normal, not only the best normal's."""
    cube = cost_cube(costs, offset_count)
    if not np.all(np.isfinite(cube.min(axis=2))):
        raise ValueError("a normal has no finite measured cost at any offset")
    return np.argmin(cube, axis=2).astype(np.int64)


def regret_matrix(costs: np.ndarray, sah: np.ndarray) -> np.ndarray:
    """(N, C) measured costs and (N,) SAH costs -> (N, C) regret in SAH units: how much more a class
    costs than the view's cheapest finite class. A non-finite (degenerate) entry takes that view's
    largest finite regret, so it is never free and never inf."""
    c = np.asarray(costs, dtype=np.float64)
    s = np.asarray(sah, dtype=np.float64).reshape(-1, 1)
    if c.shape[0] != s.shape[0]:
        raise ValueError("costs and SAH costs have different view counts")
    if np.any(s <= 0.0) or not np.all(np.isfinite(s)):
        raise ValueError("SAH costs must be finite and positive")
    finite = np.isfinite(c)
    if not np.all(finite.any(axis=1)):
        raise ValueError("a view has no finite measured cost in any class")
    cheapest = np.where(finite, c, np.inf).min(axis=1, keepdims=True)
    safe = np.where(finite, c, cheapest)
    reg = (safe - cheapest) / s
    row_max = np.where(finite, reg, -np.inf).max(axis=1, keepdims=True)
    return np.where(finite, reg, row_max)


def view_weights(sah: np.ndarray, train_idx: Sequence[int]) -> np.ndarray:
    """Per-view loss weight: the view's SAH cost over the mean SAH cost of the training views."""
    s = np.asarray(sah, dtype=np.float64)
    idx = np.asarray(train_idx, dtype=np.int64)
    if idx.size == 0:
        raise ValueError("no training views")
    return s / float(s[idx].mean())


# -- decode --------------------------------------------------------------------------------------

def offset_grid(offset_count: int) -> np.ndarray:
    """The K grid offsets in float64 (the flow passes family_root.candidate_t, the collector's float32 twin)."""
    return T_LO + (T_HI - T_LO) * np.arange(offset_count, dtype=np.float64) / (offset_count - 1)


def decode_bins(class_logits: np.ndarray, bin_logits: np.ndarray, offset_count: int):
    """(N, 21) and (N, 21 * K) -> (class (N,), bin (N,)): the argmax normal, then the argmax bin of THAT
    normal's K logits (lowest index on a tie, as numpy.argmax and the native tool)."""
    logits = np.asarray(class_logits, dtype=np.float64)
    bins = np.asarray(bin_logits, dtype=np.float64)
    if logits.ndim != 2 or logits.shape[1] != NORMALS or bins.shape != (logits.shape[0], NORMALS * offset_count):
        raise ValueError(f"outputs must be (N, {NORMALS}) and (N, {NORMALS} x {offset_count}), "
                         f"got {logits.shape} and {bins.shape}")
    cls = np.argmax(logits, axis=1)
    rows = bins.reshape(-1, NORMALS, offset_count)[np.arange(len(cls)), cls]
    return cls.astype(np.int64), np.argmax(rows, axis=1).astype(np.int64)


def decode_bins_rows(outputs: Dict[str, np.ndarray], view_ids: Sequence[int], *,
                     offsets: Sequence[float]) -> List[List[float]]:
    """offset_bins -> CSV v1 rows (mode root: viewId, family, normal, t, 0, 0). t is the grid offset of the
    argmax bin: always one of the K measured candidates, never a value in between."""
    cls, k = decode_bins(outputs["class_logits"], outputs["bin_logits"], len(offsets))
    return [[int(v), FAMILY_ID, int(c), float(offsets[int(kk)]), 0.0, 0.0] for v, c, kk in zip(view_ids, cls, k)]


def decode_joint_rows(outputs: Dict[str, np.ndarray], view_ids: Sequence[int], *,
                      offsets: Sequence[float]) -> List[List[float]]:
    """grid_21x25: the joint class j = normal * K + k is the argmax of joint_logits."""
    K = len(offsets)
    logits = np.asarray(outputs["joint_logits"], dtype=np.float64)
    if logits.ndim != 2 or logits.shape[1] != NORMALS * K:
        raise ValueError(f"joint outputs must be (N, {NORMALS} x {K}), got {logits.shape}")
    j = np.argmax(logits, axis=1)
    return [[int(v), FAMILY_ID, int(jj // K), float(offsets[int(jj % K)]), 0.0, 0.0] for v, jj in zip(view_ids, j)]


def decoded_regret(regret_joint: np.ndarray, cls: np.ndarray, k: np.ndarray, offset_count: int) -> np.ndarray:
    """(N, 21 * K) measured regret and a decoded (class, bin) per view -> (N,) regret of the chosen cell."""
    r = np.asarray(regret_joint, dtype=np.float64)
    j = np.asarray(cls, dtype=np.int64) * offset_count + np.asarray(k, dtype=np.int64)
    return r[np.arange(r.shape[0]), j]


# -- ablation: always the most common class -------------------------------------------------------

def most_common_class(classes_train: Sequence[int], classes: int = NORMALS) -> int:
    counts = np.bincount(np.asarray(classes_train, dtype=np.int64), minlength=classes)
    return int(np.argmax(counts))


def constant_offset(normals_train: Sequence[int], t_train: Sequence[float], cls: int) -> float:
    """Median measured offset of the training views whose best normal is cls."""
    n = np.asarray(normals_train, dtype=np.int64)
    t = np.asarray(t_train, dtype=np.float64)[n == cls]
    if t.size == 0:
        raise ValueError(f"no training view has class {cls}")
    return float(np.median(t))


def constant_rows(view_ids: Sequence[int], cls: int, t: float) -> List[List[float]]:
    return [[int(v), FAMILY_ID, int(cls), float(t), 0.0, 0.0] for v in view_ids]


# -- network-must-decide guard (reported only) -----------------------------------------------------

def network_problems(pred: Sequence[int], truth: Sequence[int], most_common: int, *,
                     classes: int, share_max: float) -> List[str]:
    """Reasons a classifier decides nothing, judged on validation views: one class for every view; one
    class above share_max of the views; top-1 not above always predicting the most common class."""
    p = np.asarray(pred, dtype=np.int64)
    y = np.asarray(truth, dtype=np.int64)
    if p.size == 0 or p.shape != y.shape:
        raise ValueError("guard needs one prediction and one truth per validation view")
    problems: List[str] = []
    if np.unique(p).size < 2:
        problems.append(f"it picks class {int(p[0])} for every view")
    counts = np.bincount(p, minlength=classes)
    top = int(np.argmax(counts))
    top_share = float(counts[top]) / float(p.size)
    if top_share > share_max:
        problems.append(f"class {top} takes {100.0 * top_share:.1f} % of the views "
                        f"(limit {100.0 * share_max:.1f} %)")
    acc = float(np.mean(p == y))
    base = float(np.mean(y == most_common))
    if acc <= base:
        problems.append(f"top-1 accuracy {acc:.4f} is not above always predicting class "
                        f"{most_common} ({base:.4f})")
    return problems


# -- splits, cost summaries, the per-run breakdown ---------------------------------------------------

def split_check(split: Dict[str, Sequence[int]]) -> Dict[str, int]:
    keys = ("train", "val", "test")
    for k in keys:
        if not split.get(k):
            raise ValueError(f"split {k!r} is empty")
    flat = [int(i) for k in keys for i in split[k]]
    if len(set(flat)) != len(flat):
        raise ValueError("train, val and test views overlap")
    return {k: len(split[k]) for k in keys}


def read_views_csv(path: Path) -> Dict[int, Dict[str, float]]:
    """nosp_pred_eval's per-view table (<prefix>_views.csv), as floats keyed by view_id."""
    with open(path, newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): {k: float(v) for k, v in r.items()} for r in csv.DictReader(f)}


def common_views(test: Iterable[int], tables: Iterable[Dict[int, Dict[str, float]]]) -> List[int]:
    """Held-out views that every table scores and that no table marks degenerate."""
    tabs = list(tables)
    return [int(v) for v in test
            if all(v in t and float(t[v].get("degenerate", 1.0)) == 0.0 for t in tabs)]


def ratio_table(costs: Dict[str, np.ndarray], reference: str) -> Dict[str, float]:
    ref = float(np.sum(costs[reference]))
    if ref <= 0.0:
        raise ValueError(f"reference {reference!r} has no positive cost")
    return {name: float(np.sum(vals) / ref) for name, vals in costs.items()}


def loss_breakdown(pred_cost: np.ndarray, class_best_cost: np.ndarray, oracle_cost: np.ndarray,
                   sah_cost: np.ndarray) -> Dict[str, float]:
    """Where the cost above the oracle goes, as shares of the pooled SAH cost (all measured, same views):
    direction = (cheapest measured bin of the predicted normal) - (oracle cell);
    offset    = (the predicted cell) - (cheapest measured bin of the predicted normal).
    direction + offset = gap to the oracle. A hit is a cost within 1e-6 (relative) of the reference: the label
    costs and nosp_pred_eval's costs agree to about 1e-8."""
    p, c, o, s = (np.asarray(a, dtype=np.float64) for a in (pred_cost, class_best_cost, oracle_cost, sah_cost))
    if not (p.shape == c.shape == o.shape == s.shape) or p.size == 0:
        raise ValueError("breakdown needs four equal, non-empty cost columns")
    total = float(s.sum())
    if total <= 0.0:
        raise ValueError("SAH costs sum to nothing")
    return {"views": int(p.size),
            "model_vs_aa": float(p.sum() / total), "oracle_vs_aa": float(o.sum() / total),
            "gap_to_oracle": float((p - o).sum() / total),
            "lost_to_direction": float((c - o).sum() / total),
            "lost_to_offset": float((p - c).sum() / total),
            "direction_hit_rate": float(np.mean(c <= o * (1.0 + 1e-6))),
            "offset_hit_rate": float(np.mean(p <= c * (1.0 + 1e-6))),
            "cell_hit_rate": float(np.mean(p <= o * (1.0 + 1e-6)))}


# -- the estimate (rule 14: network rows and seconds per stage, before a run is queued) -------------

def estimate_rows(train_views: int, val_views: int, test_views: int, epochs: int, arms: int,
                  smooth: bool, seeds: int = 1) -> Dict[str, int]:
    """Network rows per stage. Training: each epoch passes every training view once (twice with the
    smoothness term, which also runs each view's neighbour) and the validation views twice (loss and
    decode), per arm and per seed. Export checks the bins arm of every seed on the validation views."""
    per_epoch = train_views * (2 if smooth else 1) + 2 * val_views
    s = int(seeds)
    return {"train_bins": int(s * arms * epochs * per_epoch),
            "export_onnx": int(s * val_views),
            "guard": int(s * arms * val_views),
            "predict": int(s * arms * test_views)}


def estimate_seconds(rows: Dict[str, int], seconds_per_row: Optional[float],
                     fixed_s: float) -> Dict[str, Optional[float]]:
    """rows x measured seconds per network row (+ a fixed start-up cost for the training stage). None when
    there is no measured rate to scale from: an estimate is never invented."""
    if seconds_per_row is None:
        return {k: None for k in rows}
    out: Dict[str, Optional[float]] = {k: float(v) * float(seconds_per_row) for k, v in rows.items()}
    out["train_bins"] = float(out["train_bins"] or 0.0) + float(fixed_s)
    return out


def measured_row_rate(summaries: Sequence[Dict[str, Any]]) -> Optional[float]:
    """Seconds per network row, measured by finished training runs: the sum of their train seconds over the sum of
    their network rows (the arm summaries of one run). None when the summaries hold no measurement."""
    secs = sum(float(s.get("train_seconds") or 0.0) for s in summaries)
    rows = sum(int(s.get("network_rows") or 0) for s in summaries)
    return secs / rows if rows > 0 and secs > 0.0 else None


def train_cap_problems(per_seed_train_s: Optional[float], total_train_s: Optional[float], *, nseeds: int,
                       per_seed_limit_s: float, total_limit_s: float) -> List[str]:
    """The training limits of a run. The per-stage limit applies to ONE seed's training (both arms: one training
    run); the total limit applies to the whole train_bins stage, all seeds together. A 3-seed run is checked against
    both, so neither limit is hit by mistake through the other."""
    problems: List[str] = []
    if per_seed_train_s is not None and per_seed_train_s > per_seed_limit_s:
        problems.append(f"train_bins for one seed ({per_seed_train_s:.0f} s) is over the per-seed limit "
                        f"{per_seed_limit_s:.0f} s")
    if total_train_s is not None and total_train_s > total_limit_s:
        problems.append(f"train_bins for {nseeds} seed(s) ({total_train_s:.0f} s) is over the total limit "
                        f"{total_limit_s:.0f} s")
    return problems


# -- networks (torch imported inside the functions) --------------------------------------------------

def build_net(arm: str, in_dim: int, hidden: int, offset_count: int):
    """Two hidden SiLU layers over the 30-d view features, then the arm's heads:
    offset_bins -> class_logits (21) and bin_logits (21 x K, normal-major);
    grid_21x25  -> joint_logits (21 x K)."""
    from torch import nn

    if arm not in (ARM_BINS, ARM_JOINT):
        raise ValueError(f"no network for arm {arm!r}")

    class GridNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.body = nn.Sequential(nn.Linear(in_dim, hidden), nn.SiLU(),
                                      nn.Linear(hidden, hidden), nn.SiLU())
            self.logits = nn.Linear(hidden, NORMALS if arm == ARM_BINS else NORMALS * offset_count)
            self.bins = nn.Linear(hidden, NORMALS * offset_count) if arm == ARM_BINS else None

        def forward(self, x):
            h = self.body(x)
            if self.bins is None:
                return (self.logits(h),)
            return (self.logits(h), self.bins(h))

    return GridNet()


def export_onnx(model, arm: str, in_dim: int, path: Path) -> List[str]:
    """ONNX with a dynamic batch axis; returns the output names in graph order."""
    import torch

    names = list(BINS_OUTPUTS if arm == ARM_BINS else JOINT_OUTPUTS)
    model.eval()
    dummy = torch.zeros((1, in_dim), dtype=torch.float32)
    dyn = {INPUT_NAME: {0: "batch_size"}}
    dyn.update({n: {0: "batch_size"} for n in names})
    torch.onnx.export(model, dummy, str(path), opset_version=17, do_constant_folding=True, dynamo=False,
                      input_names=[INPUT_NAME], output_names=names, dynamic_axes=dyn)
    return names


def train_offset_bins_net(arm: str, features: np.ndarray, cls_target: np.ndarray, bin_target: Optional[np.ndarray],
                          regret_cls: np.ndarray, regret_joint: np.ndarray, weight: np.ndarray,
                          train_idx: Sequence[int], val_idx: Sequence[int], pair_of: np.ndarray, *,
                          offset_count: int, seed: int, epochs: int, hidden: int = 128, batch: int = 64,
                          lr: float = 1e-3, lambda_cost: float = 1.0, lambda_smooth: float = 0.2,
                          lambda_bin_ce: float = 1.0, lambda_bin_regret: float = 1.0,
                          bin_label_smoothing: float = 0.05, device: Optional[Dict[str, Any]] = None) -> Any:
    """Cost-aware training on the measured labels of train_idx, on the GPU (playground/_shared/gpu_train.py:
    CUDA or a loud error; the CPU only with NOSP_ALLOW_CPU_TRAIN=1, recorded). The data is small: every tensor
    goes to the device once and minibatches are index slices there.

    Class terms (both arms; for grid_21x25 the class is the joint cell and regret_cls is the joint regret):
      mean_v[ weight_v * CE(logits_v, best class_v) ]                     (weight = SAH share)
      + lambda_cost * mean_v[ sum_c p_vc * regret_cls_vc ]                  (expected regret, SAH units)
      + lambda_smooth * mean_v[ sum_c (p_vc - p_nb(v),c)^2 ]                (view smoothness, training only)
    Bin terms (offset_bins only; q_vc. = softmax over the K bins of normal c):
      + lambda_bin_ce * mean_v[ weight_v * mean_c CE_ls(bin logits_vc., best bin_vc) ]
            every normal's row is taught its own cheapest measured bin (bin_target (N, 21)), with label
            smoothing, so the row of whichever normal the class head picks has been trained
      + lambda_bin_regret * mean_v[ sum_c p_vc * sum_k q_vck * regret_joint_v,cK+k ]
            expected regret over the 21 x K measured costs under p(normal) x q(bin | normal)

    The kept weights are those of the epoch with the lowest validation regret of the DECODED cell (measured
    cost of argmax normal + argmax bin above the view's cheapest cell, SAH units); ties go to the lower
    validation loss. Returns (model on the CPU, summary dict)."""
    import torch
    import torch.nn.functional as F

    import gpu_train as GT  # type: ignore  (playground/_shared on sys.path)

    if arm not in (ARM_BINS, ARM_JOINT):
        raise ValueError(f"no network for arm {arm!r}")
    K = int(offset_count)
    dev_info = device or GT.resolve_device()
    dev = torch.device(dev_info["device"])
    gen = np.random.default_rng(seed)  # minibatch order only

    def on_dev(a, dtype):
        return torch.from_numpy(np.ascontiguousarray(a, dtype=dtype)).to(dev)

    with GT.numeric_mode(dev.type):
        GT.train_seed_everything(seed)
        x = on_dev(features, np.float32)
        y = on_dev(cls_target, np.int64)
        rc = on_dev(regret_cls, np.float32)
        rj = on_dev(regret_joint, np.float32)
        wt = on_dev(weight, np.float32)
        pair = on_dev(pair_of, np.int64)
        yb = on_dev(bin_target, np.int64) if arm == ARM_BINS else None
        tr = np.asarray(train_idx, dtype=np.int64)
        va = np.asarray(val_idx, dtype=np.int64)
        va_dev = on_dev(va, np.int64)

        model = build_net(arm, in_dim=int(x.shape[1]), hidden=hidden, offset_count=K).to(dev)
        opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
        sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs))

        def loss_of(ids, with_smooth):
            out = model(x[ids])
            logits = out[0]
            p = torch.softmax(logits, dim=1)
            total = torch.mean(wt[ids] * F.cross_entropy(logits, y[ids], reduction="none"))
            total = total + lambda_cost * torch.mean(torch.sum(p * rc[ids], dim=1))
            if arm == ARM_BINS:
                n = logits.shape[0]
                bl = out[1].reshape(n, NORMALS, K)
                ce = F.cross_entropy(bl.reshape(n * NORMALS, K), yb[ids].reshape(n * NORMALS), reduction="none",
                                     label_smoothing=bin_label_smoothing).reshape(n, NORMALS).mean(dim=1)
                total = total + lambda_bin_ce * torch.mean(wt[ids] * ce)
                q = torch.softmax(bl, dim=2)
                per_normal = torch.sum(q * rj[ids].reshape(n, NORMALS, K), dim=2)
                total = total + lambda_bin_regret * torch.mean(torch.sum(p * per_normal, dim=1))
            if with_smooth:
                pn = torch.softmax(model(x[pair[ids]])[0], dim=1)
                total = total + lambda_smooth * torch.mean(torch.sum((p - pn) ** 2, dim=1))
            return total

        def decode_dev(ids):
            out = model(x[ids])
            if arm == ARM_JOINT:
                return torch.argmax(out[0], dim=1)
            cls = torch.argmax(out[0], dim=1)
            rows = out[1].reshape(len(ids), NORMALS, K)
            onehot = F.one_hot(cls, NORMALS).to(rows.dtype).unsqueeze(2)
            return cls * K + torch.argmax(torch.sum(rows * onehot, dim=1), dim=1)

        best_key, best_state, history = None, None, []
        t0 = GT.synced_clock(dev.type)
        for epoch in range(epochs):
            model.train()
            order = on_dev(tr[gen.permutation(len(tr))], np.int64)
            run = torch.zeros((), device=dev)
            for b in range(0, len(tr), batch):
                ids = order[b:b + batch]
                loss = loss_of(ids, lambda_smooth > 0.0)
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                run += loss.detach() * len(ids)
            sched.step()
            model.eval()
            row: Dict[str, Any] = {"epoch": epoch + 1, "train_loss": float(run) / max(1, len(tr))}
            if len(va):
                with torch.no_grad():
                    vl = float(loss_of(va_dev, False))
                    cell = decode_dev(va_dev)
                    reg = float(torch.mean(torch.sum(rj[va_dev] * F.one_hot(cell, NORMALS * K).to(rj.dtype), dim=1)))
                row["val_loss"], row["val_decoded_regret"] = vl, reg
                key = (reg, vl)
                if best_key is None or key < best_key:
                    best_key = key
                    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
                    row["kept"] = True
            history.append(row)
        train_seconds = GT.synced_clock(dev.type) - t0
        if best_state is not None:
            model.load_state_dict(best_state)
        model.eval()
        val_top1 = None
        if len(va):
            with torch.no_grad():
                pred = torch.argmax(model(x[va_dev])[0], dim=1).cpu().numpy()
            val_top1 = float(np.mean(pred == np.asarray(cls_target, dtype=np.int64)[va]))
    model = model.to("cpu")   # the checkpoint, the ONNX and the native weights file are FP32 CPU weights
    rows = epochs * (len(tr) * (2 if lambda_smooth > 0.0 else 1) + 2 * len(va))
    summary = {"arm": arm, "epochs": epochs, "seed": seed, "train_views": int(len(tr)), "val_views": int(len(va)),
               "final_train_loss": history[-1]["train_loss"] if history else None,
               "best_val_decoded_regret": None if best_key is None else best_key[0],
               "best_val_loss": None if best_key is None else best_key[1], "val_top1": val_top1,
               "selection": "lowest validation regret of the decoded cell, then lowest validation loss",
               "device": dev_info["device"], "device_name": dev_info["device_name"],
               "torch_build": dev_info["torch_build"], "cpu_fallback": bool(dev_info["cpu_fallback"]),
               "precision": "fp32 (TF32 off)", "network_rows": int(rows),
               "train_seconds": round(float(train_seconds), 3),
               "seconds_per_network_row": (float(train_seconds) / rows) if rows else None,
               "history": history}
    return model, summary
