"""
Idea 130 -- pure pieces of the view-parameter GRID classifier (plan: .ignore/implementation/
plan_view_param_grid_classifier.md, claim B of .ignore/audit/audit_2026-11-15_060923.md).

Idea 16 regresses one unit normal and snaps it to one of the 21 family-3 icosphere normals. Here
the normal is a class:

  arm grid_classifier  21-way softmax over the normals, with a per-class offset head (gated arm)
  arm grid_21x25       one softmax over the joint 21 x K grid of (normal, offset bin) (reported)
  arm constant_most_common  the always-most-common-class ablation (reported)

Everything in this file is numpy, except build_grid_net / export_grid_onnx / train_grid_net, which
import torch inside the function. The labels are the collector's measured costs (.nospfam
candidate costs, SAH costs from the dataset); nothing here prices a split.

Gate: idea 16's gate, unchanged (PROPOSED). GATE_SPEC is the same GateSpec idea 16 declares.

Tests: playground/130_view_param_grid_classifier/tests (pure, no torch, no tool).
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

import numpy as np

from gate_spec import RUN_UNIT, Criterion, GateSpec  # type: ignore  (playground/_shared on sys.path)

NORMALS = 21                     # family 3 (free oriented): the icosphere normals, level 1
FAMILY_ID = 3                    # kFamilyIdFreeOriented; the CSV v1 root rows carry it
T_LO, T_HI = 0.02, 0.98          # kFamilyTMin / kFamilyTMax (SplitFamily.cpp), as idea 16's oriented_bunny
INPUT_NAME = "input_features"

ARM_GRID = "grid_classifier"
ARM_JOINT = "grid_21x25"
ARM_CONST = "constant_most_common"
ARM_REGRESS = "regress_snap"     # idea 16's finished run, read as a reference only
GRID_OUTPUTS = ("class_logits", "offset")
JOINT_OUTPUTS = ("joint_logits",)

# Idea 16's gate sentence, verbatim (its GATE_DESCRIPTION). Status: PROPOSED for this idea.
GATE = (
    "NOSP-oriented beats AA-SAH and PCA (pooled cost ratio <= 1.00) on the bunny, with the "
    "predicted normal snapped to the 21 family-3 icosphere normals; inference latency < 0.1 ms; "
    "and view-smoothness regularized."
)
DECLARED = "PROPOSED 2026-11-15: idea 16's gate, unchanged (plan section 2); the owner confirms before any run"

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("nosp_vs_aa_ratio", "<=", 1.0),
              Criterion("nosp_vs_pca_ratio", "<=", 1.0),
              Criterion("inference_latency_us", "<", 100.0)),
    quantifier_phrase="NOSP-oriented beats AA-SAH and PCA",
    min_units=1, model_scored=True, min_seeds_full=1,
    baseline="AA-SAH (the tool's SAH cost) and the PCA family (3 principal axes x 25 offsets, "
             "best offset per view) on the same held-out views",
    notes="nosp_vs_aa_ratio = sum(model cost) / sum(SAH cost), nosp_vs_pca_ratio = sum(model "
          "cost) / sum(PCA cost), both over the held-out views where the model plane and the PCA "
          "oracle are non-degenerate; every cost is nosp_pred_eval's rebuild + ray trace. The model "
          "is the grid_classifier arm (argmax class = the normal).")


# -- costs and weights from the measured labels -------------------------------------------------

def per_normal_costs(costs: np.ndarray, offset_count: int) -> np.ndarray:
    """(N, normals * K) measured candidate costs -> (N, normals): each normal's cheapest finite offset.
    Non-finite candidates (degenerate planes in the labels) are skipped; a normal with no finite cost
    at any offset has no measured cost and is an error."""
    c = np.asarray(costs, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != NORMALS * offset_count:
        raise ValueError(f"costs must be (N, {NORMALS} x {offset_count}), got {c.shape}")
    masked = np.where(np.isfinite(c), c, np.inf)
    per = masked.reshape(c.shape[0], NORMALS, offset_count).min(axis=2)
    if not np.all(np.isfinite(per)):
        raise ValueError("a normal has no finite measured cost at any offset")
    return per


def regret_matrix(costs: np.ndarray, sah: np.ndarray) -> np.ndarray:
    """(N, C) measured costs and (N,) SAH costs -> (N, C) regret in SAH units: how much more a
    class costs than the view's cheapest finite class. Zero for the cheapest class. A non-finite
    (degenerate) entry takes that view's largest finite regret, so it is never free and never inf."""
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
    """Per-view loss weight: the view's SAH cost over the mean SAH cost of the training views.
    Views that cost more in the baseline count more in the cross-entropy."""
    s = np.asarray(sah, dtype=np.float64)
    idx = np.asarray(train_idx, dtype=np.int64)
    if idx.size == 0:
        raise ValueError("no training views")
    return s / float(s[idx].mean())


# -- decode: ONNX outputs -> CSV v1 rows (mode root: viewId, family, normal, t, 0, 0) -------------

def decode_grid_rows(outputs: Dict[str, np.ndarray], view_ids: Sequence[int]) -> List[List[float]]:
    """grid_classifier: the class is the argmax of class_logits; t is that class's offset head,
    clipped to the family grid range."""
    logits = np.asarray(outputs["class_logits"], dtype=np.float64)
    offsets = np.asarray(outputs["offset"], dtype=np.float64)
    if logits.ndim != 2 or logits.shape[1] != NORMALS or offsets.shape != logits.shape:
        raise ValueError(f"grid outputs must be (N, {NORMALS}), got {logits.shape} and {offsets.shape}")
    cls = np.argmax(logits, axis=1)
    t = np.clip(offsets[np.arange(len(cls)), cls], T_LO, T_HI)
    return [[int(v), FAMILY_ID, int(i), float(tt), 0.0, 0.0] for v, i, tt in zip(view_ids, cls, t)]


def candidate_offset(k: int, offset_count: int) -> float:
    """Grid offset of offset bin k (the collector's grid; float64 here, family_root.candidate_t is
    the float32 twin used for the labels)."""
    return float(T_LO + (T_HI - T_LO) * k / (offset_count - 1))


def decode_joint_rows(outputs: Dict[str, np.ndarray], view_ids: Sequence[int],
                      offset_count: int) -> List[List[float]]:
    """grid_21x25: the joint class j = normal * K + k is the argmax of joint_logits."""
    logits = np.asarray(outputs["joint_logits"], dtype=np.float64)
    if logits.ndim != 2 or logits.shape[1] != NORMALS * offset_count:
        raise ValueError(f"joint outputs must be (N, {NORMALS} x {offset_count}), got {logits.shape}")
    j = np.argmax(logits, axis=1)
    normal, k = j // offset_count, j % offset_count
    return [[int(v), FAMILY_ID, int(i), candidate_offset(int(kk), offset_count), 0.0, 0.0]
            for v, i, kk in zip(view_ids, normal, k)]


# -- ablation: always the most common class -------------------------------------------------------

def most_common_class(classes_train: Sequence[int], classes: int = NORMALS) -> int:
    """The most frequent training class (lowest index on a tie)."""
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


# -- network-must-decide guard ----------------------------------------------------------------------

def network_problems(pred: Sequence[int], truth: Sequence[int], most_common: int, *,
                     classes: int, share_max: float) -> List[str]:
    """Reasons a classifier decides nothing, judged on validation views (never on the test views):
    it picks one class for every view; one class takes more than share_max of the views; or its
    top-1 accuracy is not above always predicting the most common training class."""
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


# -- splits and cost summaries --------------------------------------------------------------------

def split_check(split: Dict[str, Sequence[int]]) -> Dict[str, int]:
    """train, val and test must each be non-empty and disjoint."""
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
    """sum(cost of each arm) / sum(cost of the reference arm), over the same views."""
    ref = float(np.sum(costs[reference]))
    if ref <= 0.0:
        raise ValueError(f"reference {reference!r} has no positive cost")
    return {name: float(np.sum(vals) / ref) for name, vals in costs.items()}


def regret_summary(costs: Dict[str, np.ndarray]) -> Dict[str, Optional[float]]:
    """Mean cost per arm, for the report."""
    return {name: (float(np.mean(v)) if len(v) else None) for name, v in costs.items()}


# -- networks (torch imported inside the functions; not used by the tests) ---------------------------

def build_grid_net(arm: str, in_dim: int, hidden: int, offset_count: int):
    """Two hidden SiLU layers over the 30-d view features, then the arm's heads:
    grid_classifier -> class_logits (21) and offset (21, mapped into [T_LO, T_HI]);
    grid_21x25 -> joint_logits (21 x K)."""
    import torch
    from torch import nn

    if arm not in (ARM_GRID, ARM_JOINT):
        raise ValueError(f"no network for arm {arm!r}")
    classes = NORMALS if arm == ARM_GRID else NORMALS * offset_count

    class GridNet(nn.Module):
        def __init__(self):
            super().__init__()
            self.body = nn.Sequential(nn.Linear(in_dim, hidden), nn.SiLU(),
                                      nn.Linear(hidden, hidden), nn.SiLU())
            self.logits = nn.Linear(hidden, classes)
            self.offset = nn.Linear(hidden, NORMALS) if arm == ARM_GRID else None

        def forward(self, x):
            h = self.body(x)
            if self.offset is None:
                return (self.logits(h),)
            return (self.logits(h), T_LO + (T_HI - T_LO) * torch.sigmoid(self.offset(h)))

    return GridNet()


def export_grid_onnx(model, arm: str, in_dim: int, path: Path) -> List[str]:
    """ONNX with a dynamic batch axis; returns the output names in graph order."""
    import torch

    names = list(GRID_OUTPUTS if arm == ARM_GRID else JOINT_OUTPUTS)
    model.eval()
    dummy = torch.zeros((1, in_dim), dtype=torch.float32)
    dyn = {INPUT_NAME: {0: "batch_size"}}
    dyn.update({n: {0: "batch_size"} for n in names})
    torch.onnx.export(model, dummy, str(path), opset_version=17, do_constant_folding=True, dynamo=False,
                      input_names=[INPUT_NAME], output_names=names, dynamic_axes=dyn)
    return names


def train_grid_net(arm: str, features: np.ndarray, cls_target: np.ndarray, t_target: np.ndarray,
                   regret: np.ndarray, weight: np.ndarray, train_idx: Sequence[int],
                   val_idx: Sequence[int], pair_of: np.ndarray, *, offset_count: int, seed: int, epochs: int,
                   hidden: int = 128, batch: int = 64, lr: float = 1e-3,
                   lambda_cost: float = 1.0, lambda_offset: float = 1.0, lambda_smooth: float = 0.2,
                   device: str = "cuda", precision: str = "fp32") -> Any:
    """Cost-aware training on the measured labels of train_idx, on the GPU (rework 2026-11-16, owner request).

    Device: `device` must be CUDA and visible (native_latency.check_cuda); there is no CPU fallback. The data is
    small, so every tensor is put on the GPU once and the minibatches are index slices there (no DataLoader).
    Precision: "fp32" (TF32 off, so the matmuls are true FP32) or "bf16" (autocast; the flow keeps it only when
    native_latency.keep_bf16 says the validation quality is kept). The weights stay FP32 either way.
    Determinism: torch / CUDA seeds, CUBLAS_WORKSPACE_CONFIG=:4096:8, deterministic algorithms (warn_only), and
    the offset head's pick is a one-hot product (gather's CUDA backward uses atomics). The minibatch order is a
    seeded numpy permutation. Residual non-determinism: none known for these ops; any op torch flags is warned.

    loss = mean_v[ weight_v * CE(logits_v, best class_v) ]          (weight = SAH share)
         + lambda_cost * mean_v[ sum_c softmax(logits_v)_c * regret_vc ]   (expected regret, SAH units)
         + lambda_offset * SmoothL1(offset_v[best class_v], t_v)     (grid_classifier only)
         + lambda_smooth * mean_v[ sum_c (p_v,c - p_nb(v),c)^2 ]     (view smoothness, training views only;
                                                                       nb(v) = idea 16's nearest train view)

    regret is the measured per-class cost above the view's cheapest class (regret_matrix).
    pair_of[v] is the neighbour of view v (only the entries of train views are read).
    Keeps the weights with the best validation loss. Returns (model, summary dict)."""
    import contextlib
    import os
    import time

    import torch
    import torch.nn.functional as F

    from native_latency import check_cuda, torch_build_label  # this idea's scripts folder (on sys.path)

    if precision not in ("fp32", "bf16"):
        raise ValueError(f"precision must be fp32 or bf16, got {precision!r}")
    check_cuda(torch.cuda.is_available(), torch.__version__, device)
    # Determinism, set before the first cuBLAS call of the process (CUDA allows nothing stricter for these ops).
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    torch.use_deterministic_algorithms(True, warn_only=True)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    dev = torch.device(device)

    # The whole (small) dataset goes to the GPU once; minibatches are index slices on the device.
    def on_gpu(a, dtype):
        return torch.from_numpy(np.ascontiguousarray(a, dtype=dtype)).to(dev)

    x = on_gpu(features, np.float32)
    y = on_gpu(cls_target, np.int64)
    tt = on_gpu(np.asarray(t_target).reshape(-1, 1), np.float32)
    rg = on_gpu(regret, np.float32)
    wt = on_gpu(weight, np.float32)
    pair = on_gpu(pair_of, np.int64)
    # Views outside the split may carry no class (e.g. -1); they are never indexed, the clamp only keeps one_hot valid.
    onehot = F.one_hot(y.clamp(0, NORMALS - 1), NORMALS).to(torch.float32) if arm == ARM_GRID else None
    tr = np.asarray(train_idx, dtype=np.int64)
    va = np.asarray(val_idx, dtype=np.int64)
    va_dev = on_gpu(va, np.int64)

    model = build_grid_net(arm, in_dim=int(x.shape[1]), hidden=hidden, offset_count=offset_count).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=max(1, epochs))

    def autocast():
        if precision == "bf16":
            return torch.autocast(device_type="cuda", dtype=torch.bfloat16)
        return contextlib.nullcontext()

    zero = torch.zeros((), device=dev)

    def loss_of(ids, with_smooth):
        with autocast():
            out = model(x[ids])
            logits = out[0].float()
            ce = F.cross_entropy(logits, y[ids], reduction="none")
            p = torch.softmax(logits, dim=1)
            total = torch.mean(wt[ids] * ce) + lambda_cost * torch.mean(torch.sum(p * rg[ids], dim=1))
            off = zero
            if arm == ARM_GRID:
                # One-hot product, not gather: same value, deterministic backward on CUDA.
                picked = torch.sum(out[1].float() * onehot[ids], dim=1, keepdim=True)
                off = F.smooth_l1_loss(picked, tt[ids])
                total = total + lambda_offset * off
            smooth = zero
            if with_smooth:
                q = torch.softmax(model(x[pair[ids]])[0].float(), dim=1)
                smooth = torch.mean(torch.sum((p - q) ** 2, dim=1))
                total = total + lambda_smooth * smooth
        return total, off, smooth

    best, best_state, history = float("inf"), None, []
    t0 = time.perf_counter()
    for epoch in range(epochs):
        model.train()
        order = on_gpu(tr[gen.permutation(len(tr))], np.int64)   # one host-to-device copy per epoch
        run = torch.zeros((), device=dev)                          # summed on the GPU: no sync per batch
        for b in range(0, len(tr), batch):
            ids = order[b:b + batch]
            loss, _, _ = loss_of(ids, lambda_smooth > 0.0)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            run += loss.detach() * len(ids)
        sched.step()
        model.eval()
        row: Dict[str, Any] = {"epoch": epoch + 1, "train_loss": float(run) / max(1, len(tr))}
        if len(va):
            with torch.no_grad():
                vl, _, _ = loss_of(va_dev, False)
            row["val_loss"] = float(vl)
            if row["val_loss"] < best:
                best = row["val_loss"]
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        history.append(row)
    torch.cuda.synchronize(dev)
    train_seconds = time.perf_counter() - t0
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    val_top1 = None
    if len(va):
        with torch.no_grad(), autocast():
            pred = torch.argmax(model(x[va_dev])[0].float(), dim=1).cpu().numpy()
        val_top1 = float(np.mean(pred == np.asarray(cls_target, dtype=np.int64)[va]))
    model = model.to("cpu")   # the checkpoint and the ONNX export are made from FP32 CPU weights
    summary = {"arm": arm, "epochs": epochs, "seed": seed, "lambda_smooth": lambda_smooth,
               "train_views": int(len(tr)),
               "val_views": int(len(va)), "final_train_loss": history[-1]["train_loss"] if history else None,
               "best_val_loss": None if best == float("inf") else best, "val_top1": val_top1,
               "device": str(dev), "device_name": torch.cuda.get_device_name(dev),
               "torch_build": torch_build_label(torch.__version__, torch.version.cuda),
               "cudnn": torch.backends.cudnn.version(),
               "precision": "fp32 (TF32 off)" if precision == "fp32" else "bf16 autocast (FP32 weights)",
               "deterministic": "seeded; CUBLAS_WORKSPACE_CONFIG :4096:8; deterministic algorithms (warn_only)",
               "train_seconds": round(train_seconds, 3), "history": history}
    return model, summary
