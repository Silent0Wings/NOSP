"""
Cost-aware losses for non-unique ground truth (tools/training/nosp_train/losses.py).

Spec: .ignore/Model architecture/model_architecture.md section 4.1 — training
with a cost-based surrogate over the full (axis x t) candidate grid instead of
strict supervised matching to one arbitrary "correct" split.

Sub-tasks (tracker `cost-aware-loss`):
  - soft-label-ce            : cross-entropy against softmax(-cost/tau) targets.
  - expected-cost-loss       : E[C] = sum_k p(k) * cost(k), normalized by C_best
                               (the deployment objective).
  - continuous-offset-interp : linear interpolation of the cost vector at a
                               continuous t_hat so the regression head receives
                               a cost gradient.
  - loss-unit-tests          : minimized at the argmin; invariant to permuting
                               tied candidates.

Two backends per loss:
  *_numpy : pure NumPy reference (always available, unit-tested in CI).
  plain names: differentiable torch implementations, defined only when torch
  is importable; they raise ImportError otherwise (importorskip in tests).

Cost vectors follow the dataset layout: K = 153 = 3 axes x 51 offsets
t_i = i / 50, axis-major (index k = axis * 51 + i).
"""

from __future__ import annotations

from typing import Optional

import numpy as np

from dataset_preprocessor import build_soft_labels  # single source of truth: softmax(-cost/tau)

try:
    import torch
    import torch.nn.functional as F
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

CANDIDATE_COUNT = 153
AXIS_COUNT = 3
STEPS_PER_AXIS = 50          # 51 samples per axis, t = i / 50
REDUCTIONS = ("none", "mean")


def _validate_costs(costs: np.ndarray) -> np.ndarray:
    c = np.asarray(costs, dtype=np.float64)
    if c.ndim != 2 or c.shape[1] != CANDIDATE_COUNT:
        raise ValueError(f"costs must be (N, {CANDIDATE_COUNT}), got {c.shape}")
    return c


def _check_reduction(reduction: str) -> None:
    if reduction not in REDUCTIONS:
        raise ValueError(f"reduction must be one of {REDUCTIONS}, got {reduction!r}")


def _reduce(x: np.ndarray, reduction: str) -> np.ndarray:
    return x.mean() if reduction == "mean" else x


def _cap_infinite(costs: np.ndarray, invalid_multiplier: float = 10.0) -> np.ndarray:
    """
    Replace +inf (degenerate candidate) costs with
    invalid_multiplier * (per-sample max finite cost), so expectations and
    interpolations stay finite and finite-valued mass on degenerate candidates
    is always penalized more than any valid choice. Samples with no finite
    cost fall back to a unit scale.
    """
    finite = np.isfinite(costs)
    max_finite = np.where(finite, costs, -np.inf).max(axis=1, keepdims=True)
    max_finite = np.where(np.isfinite(max_finite), max_finite, 1.0)
    return np.where(finite, costs, invalid_multiplier * max_finite)


# ---------------------------------------------------------------------------
# NumPy reference implementations
# ---------------------------------------------------------------------------

def soft_targets_numpy(costs: np.ndarray, tau: float = 1.0) -> np.ndarray:
    """Fixed training target softmax(-cost / tau) over the candidate grid."""
    return build_soft_labels(_validate_costs(costs), tau=tau)


def soft_label_ce_numpy(logits: np.ndarray,
                        costs: np.ndarray,
                        tau: float = 1.0,
                        reduction: str = "mean") -> np.ndarray:
    """
    Cross-entropy of the model's grid logits against the soft target:
        L = - sum_k softmax(-cost/tau)_k * log_softmax(logits)_k
    Differentiable in `logs` (autograd) in the torch twin; numerically stable.
    """
    _check_reduction(reduction)
    logits = np.asarray(logits, dtype=np.float64)
    costs_v = _validate_costs(costs)
    if logits.shape != costs_v.shape:
        raise ValueError(f"logits shape {logits.shape} != costs shape {costs_v.shape}")

    target = build_soft_labels(costs_v, tau=tau).astype(np.float64)
    shifted = logits - logits.max(axis=1, keepdims=True)
    logp = shifted - np.log(np.exp(shifted).sum(axis=1, keepdims=True))
    per_sample = -(target * logp).sum(axis=1)
    return _reduce(per_sample, reduction)


def expected_cost_loss_numpy(pred_probs: np.ndarray,
                             costs: np.ndarray,
                             c_best: Optional[np.ndarray] = None,
                             invalid_multiplier: float = 10.0,
                             reduction: str = "mean") -> np.ndarray:
    """
    E[C] = sum_k p(k) * cost(k), normalized by C_best:
        L = E[C] / C_best   (>= 1 for any distribution over the record's own
        candidates when C_best is the record's optimum; minimized at argmin).

    `c_best` defaults to the per-sample minimum finite cost. Degenerate +inf
    candidates use the capped penalty (never NaN).
    """
    _check_reduction(reduction)
    p = np.asarray(pred_probs, dtype=np.float64)
    costs_v = _validate_costs(costs)
    if p.shape != costs_v.shape:
        raise ValueError(f"pred_probs shape {p.shape} != costs shape {costs_v.shape}")

    capped = _cap_infinite(costs_v, invalid_multiplier)
    e_c = (p * capped).sum(axis=1)

    if c_best is None:
        finite = np.isfinite(costs_v)
        best = np.where(finite, costs_v, np.inf).min(axis=1)
        best = np.where(np.isfinite(best), best, 1.0)
    else:
        best = np.asarray(c_best, dtype=np.float64).reshape(-1)
        if best.shape[0] != p.shape[0]:
            raise ValueError("c_best must have one entry per sample")
        best = np.where((best > 0.0) & np.isfinite(best), best, 1.0)

    per_sample = e_c / best
    return _reduce(per_sample, reduction)


def interpolated_offset_cost_numpy(costs: np.ndarray,
                                   t_hat: np.ndarray,
                                   axis: Optional[np.ndarray] = None,
                                   invalid_multiplier: float = 10.0):
    """
    Linear interpolation of the per-axis cost vector at a continuous
    t_hat in [0, 1] — the cost gradient the regression head receives.

    costs  : (N, 153) or (N, 3, 51)
    t_hat  : (N,) normalized offset
    axis   : (N,) int axis ids, or None -> returns (N, 3) per-axis costs.

    Degenerate candidates are capped (see _cap_infinite) so interpolation is
    always finite. t_hat is clamped to [0, 1].
    """
    c = np.asarray(costs, dtype=np.float64)
    if c.ndim == 2:
        c = _validate_costs(c).reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    elif c.ndim != 3 or c.shape[1:] != (AXIS_COUNT, STEPS_PER_AXIS + 1):
        raise ValueError(f"costs must be (N, {CANDIDATE_COUNT}) or (N, 3, 51), got {c.shape}")
    t = np.clip(np.asarray(t_hat, dtype=np.float64).reshape(-1), 0.0, 1.0)
    if t.shape[0] != c.shape[0]:
        raise ValueError("t_hat must have one entry per sample")

    capped = _cap_infinite(c.reshape(c.shape[0], -1), invalid_multiplier)
    capped = capped.reshape(c.shape)

    pos = t * STEPS_PER_AXIS
    lo = np.floor(pos).astype(np.int64).clip(0, STEPS_PER_AXIS)
    hi = np.minimum(lo + 1, STEPS_PER_AXIS)
    frac = pos - lo  # exact 0 at grid points -> returns c_lo untouched

    rows = np.arange(c.shape[0])
    if axis is None:
        c_lo = capped[rows[:, None], np.arange(AXIS_COUNT)[None, :], lo[:, None]]
        c_hi = capped[rows[:, None], np.arange(AXIS_COUNT)[None, :], hi[:, None]]
        out = np.where(frac[:, None] <= 0.0, c_lo,
                       c_lo + frac[:, None] * (c_hi - c_lo))
        return out  # (N, 3)

    a = np.asarray(axis, dtype=np.int64).reshape(-1)
    if a.shape[0] != c.shape[0]:
        raise ValueError("axis must have one entry per sample")
    if np.any(a < 0) or np.any(a >= AXIS_COUNT):
        raise ValueError("axis ids must be in [0, 3)")
    c_lo = capped[rows, a, lo]
    c_hi = capped[rows, a, hi]
    return np.where(frac <= 0.0, c_lo, c_lo + frac * (c_hi - c_lo))  # (N,)


def axis_marginal_numpy(costs: np.ndarray, tau: float = 1.0) -> np.ndarray:
    """Marginalize the soft grid target over t -> (N, 3) axis probabilities."""
    target = soft_targets_numpy(costs, tau=tau)
    return target.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1).sum(axis=2)


def masked_smooth_l1_numpy(pred: np.ndarray,
                           target: np.ndarray,
                           beta: float = 1.0) -> float:
    """
    Mean SmoothL1 (Huber, same beta convention as F.smooth_l1_loss) over the
    rows whose TARGET is finite; rows with a non-finite target are dropped, not
    regressed against a default. Returns 0.0 when every row is masked, so an
    unlabelled batch contributes no gradient signal anywhere downstream.
    """
    p = np.asarray(pred, dtype=np.float64).reshape(-1)
    t = np.asarray(target, dtype=np.float64).reshape(-1)
    if p.shape != t.shape:
        raise ValueError(f"pred shape {p.shape} != target shape {t.shape}")
    if beta <= 0.0:
        raise ValueError("beta must be > 0")
    valid = np.isfinite(t)
    if not bool(valid.any()):
        return 0.0
    d = np.abs(p[valid] - t[valid])
    loss = np.where(d < beta, 0.5 * d * d / beta, d - 0.5 * beta)
    return float(loss.mean())


# ---------------------------------------------------------------------------
# Torch implementations (differentiable; require torch)
# ---------------------------------------------------------------------------

def _require_torch():
    if not TORCH_AVAILABLE:
        raise ImportError("this loss requires torch, which is not installed")


def soft_targets(costs: "torch.Tensor", tau: float = 1.0) -> "torch.Tensor":
    """softmax(-cost / tau); all-invalid rows -> uniform (mirrors NumPy twin)."""
    _require_torch()
    logits = -costs / float(tau)
    bad = ~torch.isfinite(logits).any(dim=1, keepdim=True)
    logits = torch.where(bad, torch.zeros_like(logits), logits)
    logits = torch.where(torch.isnan(logits), torch.full_like(logits, -float("inf")), logits)
    logits = logits - logits.max(dim=1, keepdim=True).values
    probs = torch.softmax(logits, dim=1)
    probs = torch.where(bad, torch.full_like(probs, 1.0 / probs.shape[1]), probs)
    return probs


def soft_label_ce(logits: "torch.Tensor",
                  costs: "torch.Tensor",
                  tau: float = 1.0,
                  reduction: str = "mean") -> "torch.Tensor":
    """Differentiable soft-label cross-entropy (grad flows into `logits`)."""
    _require_torch()
    _check_reduction(reduction)
    target = soft_targets(costs.detach(), tau=tau)
    per_sample = -(target * F.log_softmax(logits, dim=1)).sum(dim=1)
    return per_sample.mean() if reduction == "mean" else per_sample


def expected_cost_loss(pred_probs: "torch.Tensor",
                       costs: "torch.Tensor",
                       c_best: Optional["torch.Tensor"] = None,
                       invalid_multiplier: float = 10.0,
                       reduction: str = "mean") -> "torch.Tensor":
    """E[C] / C_best with capped degenerate costs (grad flows into `pred_probs`)."""
    _require_torch()
    _check_reduction(reduction)
    finite = torch.isfinite(costs)
    max_finite = torch.where(finite, costs, torch.full_like(costs, -float("inf")))
    max_finite, _ = max_finite.max(dim=1, keepdim=True)
    max_finite = torch.where(torch.isfinite(max_finite), max_finite, torch.ones_like(max_finite))
    capped = torch.where(finite, costs, invalid_multiplier * max_finite)
    e_c = (pred_probs * capped).sum(dim=1)

    if c_best is None:
        best = torch.where(finite, costs, torch.full_like(costs, float("inf")))
        best, _ = best.min(dim=1)
        best = torch.where(torch.isfinite(best) & (best > 0), best, torch.ones_like(best))
    else:
        best = c_best.reshape(-1).to(dtype=pred_probs.dtype)
        best = torch.where(torch.isfinite(best) & (best > 0), best, torch.ones_like(best))

    per_sample = e_c / best
    return per_sample.mean() if reduction == "mean" else per_sample


def interpolated_offset_cost(costs: "torch.Tensor",
                             t_hat: "torch.Tensor",
                             axis: Optional["torch.Tensor"] = None,
                             invalid_multiplier: float = 10.0) -> "torch.Tensor":
    """
    Differentiable cost at a continuous (axis, t_hat): linear interpolation of
    the capped per-axis cost vector. Gradients flow into `t_hat` (the
    regression head's cost signal); `costs` is treated as a constant.
    """
    _require_torch()
    if costs.ndim == 2:
        c = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    else:
        c = costs
    t = t_hat.reshape(-1).clamp(0.0, 1.0).to(dtype=c.dtype)

    finite = torch.isfinite(c)
    max_finite = torch.where(finite, c, torch.full_like(c, -float("inf")))
    max_finite = torch.amax(max_finite, dim=(1, 2), keepdim=True)
    max_finite = torch.where(torch.isfinite(max_finite), max_finite, torch.ones_like(max_finite))
    capped = torch.where(finite, c, invalid_multiplier * max_finite)

    pos = t * STEPS_PER_AXIS
    lo = pos.floor().long().clamp(0, STEPS_PER_AXIS)
    hi = (lo + 1).clamp(0, STEPS_PER_AXIS)
    frac = (pos - lo.to(pos.dtype))

    rows = torch.arange(c.shape[0], device=c.device)
    if axis is None:
        ax = torch.arange(AXIS_COUNT, device=c.device)
        # (N,1) x (1,3) x (N,1) -> (N,3). `rows[None, :]` only lines up for a
        # batch of one; this must stay identical to the NumPy twin above.
        c_lo = capped[rows[:, None], ax[None, :], lo[:, None]]
        c_hi = capped[rows[:, None], ax[None, :], hi[:, None]]
        f = frac[:, None]
        return torch.where(f <= 0.0, c_lo, c_lo + f * (c_hi - c_lo))  # (N, 3)

    a = axis.reshape(-1).long().to(c.device)
    c_lo = capped[rows, a, lo]
    c_hi = capped[rows, a, hi]
    return torch.where(frac <= 0.0, c_lo, c_lo + frac * (c_hi - c_lo))  # (N,)


def axis_marginal(costs: "torch.Tensor", tau: float = 1.0) -> "torch.Tensor":
    """(N, 153) soft target marginalized over t -> (N, 3) axis probabilities."""
    _require_torch()
    return soft_targets(costs.detach(), tau=tau).reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1).sum(dim=2)


def masked_smooth_l1(pred: "torch.Tensor",
                     target: "torch.Tensor",
                     beta: float = 1.0) -> "torch.Tensor":
    """
    Differentiable twin of masked_smooth_l1_numpy: mean SmoothL1 over the rows
    with a finite target (grad flows into `pred` on those rows only). An
    all-masked batch returns a graph-connected zero so backward() stays safe
    and no default label is ever regressed against.
    """
    _require_torch()
    p = pred.reshape(-1)
    t = target.reshape(-1).to(dtype=p.dtype, device=p.device)
    if p.shape != t.shape:
        raise ValueError(f"pred shape {tuple(p.shape)} != target shape {tuple(t.shape)}")
    valid = torch.isfinite(t)
    if not bool(valid.any()):
        return p.sum() * 0.0
    return F.smooth_l1_loss(p[valid], t[valid], beta=beta)
