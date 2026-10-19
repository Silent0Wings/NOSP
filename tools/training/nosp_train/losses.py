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

Composite objective (backlog `consolidate-loss-and-architecture-duplication`):
  - expected_cost_at_offset  : the ONE expected-cost term at a continuous
                               t_hat = sum_a p(a) * interp_cost(a, t_hat),
                               optionally normalized by C_best. Non-finite
                               (unscoreable) candidates are MASKED out of the
                               interpolation and its weight normalization —
                               zero value, zero gradient — exactly like
                               unlabelled depth rows in masked_smooth_l1.
  - composite_model1_loss    : THE single composite Model 1 objective. Every
                               shared term (axis CE, offset SmoothL1, masked
                               depth SmoothL1, mode CE, expected cost) is
                               implemented exactly ONCE, here; the three
                               historical formulations
                               (`loss.HybridMultiTaskLoss`, `model1.compute_loss`,
                               `nosp_train.train_model1.compute_loss`) are thin
                               configuration/curriculum adapters over this
                               function and must not re-implement any term.

Non-finite candidate policy (cost-vector-degenerate-candidates-policy). The
labeler marks a rejected (degenerate) candidate with cost +inf in `costVector`
(OptimalSliceEvaluator.hpp); every row carries 19 of them at the t-grid extremes.
Two policies coexist ON PURPOSE:
  - TRAINING (`expected_cost_at_offset`, hence `composite_model1_loss`): MASKED --
    zero value and zero gradient, so the model is never pushed by a number that
    is not a cost.
  - FROZEN METRICS (`expected_cost_loss`, `interpolated_offset_cost`): CAPPED at
    10 x the row's max finite cost (`_cap_infinite`), so probability mass on a
    rejected candidate is always penalized more than any valid choice and the
    historical metric values stay comparable.
Unifying them would change reported metric values (owner decision); until then
the split is documented here and in `_cap_infinite`.

Two backends per loss:
  *_numpy : pure NumPy reference (always available, unit-tested in CI).
  plain names: differentiable torch implementations, defined only when torch
  is importable; they raise ImportError otherwise (importorskip in tests).

Cost vectors follow the dataset layout: K = 153 = 3 axes x 51 offsets
t_i = i / 50, axis-major (index k = axis * 51 + i).
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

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


def expected_cost_at_offset_numpy(pred_axis_probs: np.ndarray,
                                  costs: np.ndarray,
                                  t_hat: np.ndarray,
                                  c_best: Optional[np.ndarray] = None,
                                  reduction: str = "mean") -> np.ndarray:
    """
    NumPy twin of `expected_cost_at_offset` (see its docstring): E[C] at a
    CONTINUOUS split offset under the MASKED non-finite-candidate rule,
    optionally normalized per sample by `c_best`.
    """
    _check_reduction(reduction)
    p = np.asarray(pred_axis_probs, dtype=np.float64)
    costs_v = _validate_costs(costs)
    if p.shape != (costs_v.shape[0], AXIS_COUNT):
        raise ValueError(
            f"pred_axis_probs shape {p.shape} != ({costs_v.shape[0]}, {AXIS_COUNT})")

    c = costs_v.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    t = np.clip(np.asarray(t_hat, dtype=np.float64).reshape(-1), 0.0, 1.0)
    if t.shape[0] != c.shape[0]:
        raise ValueError("t_hat must have one entry per sample")

    finite = np.isfinite(c)
    safe = np.where(finite, c, 0.0)

    pos = t * STEPS_PER_AXIS
    lo = np.floor(pos).astype(np.int64).clip(0, STEPS_PER_AXIS)
    hi = np.minimum(lo + 1, STEPS_PER_AXIS)
    frac = pos - lo

    rows = np.arange(c.shape[0])[:, None]
    ax = np.arange(AXIS_COUNT)[None, :]
    c_lo = safe[rows, ax, lo[:, None]]
    c_hi = safe[rows, ax, hi[:, None]]
    m_lo = finite[rows, ax, lo[:, None]]
    m_hi = finite[rows, ax, hi[:, None]]

    f = frac[:, None]
    plain = np.where(f <= 0.0, c_lo, c_lo + f * (c_hi - c_lo))
    one = np.where(m_lo, c_lo, c_hi)
    per_axis = np.where(m_lo & m_hi, plain, np.where(m_lo | m_hi, one, 0.0))

    # RENORMALIZED masking, identical to the torch term (see its comment).
    valid = (m_lo | m_hi).astype(np.float64)
    num = (p * per_axis).sum(axis=1)
    den = (p * valid).sum(axis=1)
    all_valid = valid.min(axis=1) > 0
    n_valid = valid.sum(axis=1)
    uniform = (per_axis * valid).sum(axis=1) / np.where(n_valid > 0, n_valid, 1.0)
    e_c = np.where(all_valid, num,
                   np.where(den > 0, num / np.where(den > 0, den, 1.0),
                            np.where(n_valid > 0, uniform, 0.0)))

    if c_best is not None:
        best = np.asarray(c_best, dtype=np.float64).reshape(-1)
        if best.shape[0] != p.shape[0]:
            raise ValueError("c_best must have one entry per sample")
        best = np.where((best > 0.0) & np.isfinite(best), best, 1.0)
        e_c = e_c / best

    return _reduce(e_c, reduction)


def fully_masked_rows(costs: np.ndarray, t_hat: np.ndarray) -> int:
    """Rows where no axis is scoreable at t_hat: `expected_cost_at_offset`
    gives them 0 and no gradient, so callers report this count."""
    c = _validate_costs(costs).reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    t = np.clip(np.asarray(t_hat, dtype=np.float64).reshape(-1), 0.0, 1.0)
    lo = np.floor(t * STEPS_PER_AXIS).astype(np.int64).clip(0, STEPS_PER_AXIS)
    hi = np.minimum(lo + 1, STEPS_PER_AXIS)
    rows = np.arange(c.shape[0])[:, None]
    ax = np.arange(AXIS_COUNT)[None, :]
    finite = np.isfinite(c)
    scoreable = finite[rows, ax, lo[:, None]] | finite[rows, ax, hi[:, None]]
    return int((~scoreable.any(axis=1)).sum())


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


def expected_cost_at_offset(pred_axis_probs: "torch.Tensor",
                            costs: "torch.Tensor",
                            t_hat: "torch.Tensor",
                            c_best: Optional["torch.Tensor"] = None,
                            reduction: str = "mean") -> "torch.Tensor":
    """
    The ONE expected-cost term at a CONTINUOUS split offset:

        E[C] = sum_a p(a) * interp_cost(a, t_hat), optionally divided per
        sample by `c_best` (E[C] / C_best >= 1 when `c_best` is the record's
        own optimum — the deployment objective).

    NON-FINITE CANDIDATE RULE (backlog
    `consolidate-loss-and-architecture-duplication`, guarded fix): cost vectors
    carry candidates the labeler could not score (the regenerated .nospds has
    19 non-finite of 153 per row — degenerate split positions at the t grid
    extremes). Those entries are treated EXACTLY like unlabelled depth rows in
    `masked_smooth_l1`: they are EXCLUDED from the interpolation and its weight
    normalization, contribute ZERO loss value and ZERO gradient, and can never
    poison the objective with NaN. Concretely, per axis at the two grid
    neighbours (lo, hi) around t_hat:

      * both scoreable  -> the ordinary linear interpolation
        c_lo + frac * (c_hi - c_lo);
      * exactly one scoreable -> the weights renormalize over it, so the span
        is FLAT at that neighbour's cost (the degenerate entry contributes no
        value and no derivative);
      * neither scoreable -> the axis is unscoreable at t_hat. Its mass is
        REMOVED and the expectation is renormalized over the scoreable axes
        (2026-10-14, `cost-vector-degenerate-candidates-policy` M1); scoring it
        as 0 cost rewarded mass on degenerate spans. A row with no scoreable
        axis at all contributes 0 (see `fully_masked_rows`).

    The two policies in this module, and why they differ: this TRAINING term
    treats a degenerate candidate as UNATTAINABLE (excluded, mass
    renormalized), while the frozen METRICS primitives
    (`interpolated_offset_cost`, `expected_cost_loss`) treat it as PENALIZED
    (capped at 10x max-finite), so a prediction on a degenerate split always
    scores worse than any real one in reports.

    This replaces the older synthetic-penalty policy (cap +inf at
    10x max-finite) in this term: a degenerate candidate is "not scored", not
    "scored as very bad", so the head receives no gradient from it at all. The
    soft-label side excludes non-finite candidates the same way (softmax(-inf)
    target probability 0; see `soft_targets`). `interpolated_offset_cost` /
    `expected_cost_loss` keep their documented capping policy — they are the
    reference grid primitives — while this term is the single owner of the
    composite objectives' cost math.

    `c_best=None` keeps the RAW expectation — deliberately different from
    `expected_cost_loss(..., c_best=None)`, which falls back to a per-sample
    min-cost normalization over the full grid. `HybridMultiTaskLoss`'s
    curriculum stage 2 uses the raw form; `model1.compute_loss` passes the
    labeler's `bestCost` for the normalized form. Grad flows into
    `pred_axis_probs` and `t_hat`; `costs` is a constant.
    """
    _require_torch()
    _check_reduction(reduction)
    if costs.ndim != 2 or costs.shape[1] != CANDIDATE_COUNT:
        raise ValueError(f"costs must be (N, {CANDIDATE_COUNT}), got {tuple(costs.shape)}")
    p = pred_axis_probs
    if p.shape != (costs.shape[0], AXIS_COUNT):
        raise ValueError(
            f"pred_axis_probs shape {tuple(p.shape)} != ({costs.shape[0]}, {AXIS_COUNT})")

    c = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    t = t_hat.reshape(-1).clamp(0.0, 1.0).to(dtype=c.dtype, device=c.device)
    if t.shape[0] != c.shape[0]:
        raise ValueError("t_hat must have one entry per sample")

    finite = torch.isfinite(c)
    safe = torch.where(finite, c, torch.zeros_like(c))

    pos = t * STEPS_PER_AXIS
    lo = pos.floor().long().clamp(0, STEPS_PER_AXIS)
    hi = (lo + 1).clamp(0, STEPS_PER_AXIS)
    frac = pos - lo.to(pos.dtype)

    rows = torch.arange(c.shape[0], device=c.device)[:, None].expand(-1, AXIS_COUNT)
    ax = torch.arange(AXIS_COUNT, device=c.device)[None, :].expand(c.shape[0], -1)
    lo_idx = lo[:, None].expand(-1, AXIS_COUNT)
    hi_idx = hi[:, None].expand(-1, AXIS_COUNT)
    c_lo, m_lo = safe[rows, ax, lo_idx], finite[rows, ax, lo_idx]
    c_hi, m_hi = safe[rows, ax, hi_idx], finite[rows, ax, hi_idx]

    f = frac[:, None]
    both = m_lo & m_hi
    # Ordinary linear interpolation where both neighbours are scoreable — the
    # same formula (incl. the exact-zero-frac guard) as
    # `interpolated_offset_cost`, so scoreable-only inputs are bit-identical.
    plain = torch.where(f <= 0.0, c_lo, c_lo + f * (c_hi - c_lo))
    # One scoreable neighbour: renormalized weights collapse onto it -> flat.
    one = torch.where(m_lo, c_lo, c_hi)
    per_axis = torch.where(both, plain,
                           torch.where(m_lo | m_hi, one, torch.zeros_like(plain)))

    # RENORMALIZED masking (cost-vector-degenerate-candidates-policy, M1): an
    # axis unscoreable at t_hat is removed from the expectation and the axis
    # mass is renormalized over the scoreable axes, E[C] = sum p*m*c / sum p*m.
    # The earlier rule scored such an axis as 0 cost, so on the bunny (Z
    # degenerate for t <= 0.22, Y for t >= 0.88, inside the head's band) E[C]
    # was minimized by moving mass onto a degenerate span (E[C]/C_best = 0).
    # Rows with no masked axis keep the old arithmetic bit-for-bit (no division).
    valid = (m_lo | m_hi).to(p.dtype)
    num = (p * per_axis).sum(dim=1)
    den = (p * valid).sum(dim=1)
    all_valid = valid.min(dim=1).values > 0
    safe_den = torch.where(den > 0, den, torch.ones_like(den))
    # All mass on masked axes (den == 0, e.g. fp32 softmax underflow) must not
    # score 0 either: fall back to the uniform mean over the scoreable axes (the
    # limit of equal tiny masses). Only a row with NO scoreable axis
    # contributes 0 (and 0 gradient); count those with `fully_masked_rows`.
    n_valid = valid.sum(dim=1)
    uniform = (per_axis * valid).sum(dim=1) / torch.where(n_valid > 0, n_valid, torch.ones_like(n_valid))
    e_c = torch.where(all_valid, num,
                      torch.where(den > 0, num / safe_den,
                                  torch.where(n_valid > 0, uniform, torch.zeros_like(num))))

    if c_best is not None:
        best = c_best.reshape(-1).to(dtype=e_c.dtype, device=e_c.device)
        if best.shape[0] != e_c.shape[0]:
            raise ValueError("c_best must have one entry per sample")
        best = torch.where(torch.isfinite(best) & (best > 0), best, torch.ones_like(best))
        e_c = e_c / best

    return e_c.mean() if reduction == "mean" else e_c


# ---------------------------------------------------------------------------
# Composite Model 1 objective — the single owner of the shared terms
# ---------------------------------------------------------------------------

def composite_model1_loss(axis_logits: "torch.Tensor",
                          offset: "torch.Tensor",
                          *,
                          axis_hard_target: Optional["torch.Tensor"] = None,
                          axis_soft_target: Optional["torch.Tensor"] = None,
                          offset_target: Optional["torch.Tensor"] = None,
                          depth_pred: Optional["torch.Tensor"] = None,
                          depth_target: Optional["torch.Tensor"] = None,
                          mode_logits: Optional["torch.Tensor"] = None,
                          mode_target: Optional["torch.Tensor"] = None,
                          costs: Optional["torch.Tensor"] = None,
                          c_best: Optional["torch.Tensor"] = None,
                          lambda_axis: float = 1.0,
                          lambda_offset: float = 1.0,
                          lambda_depth: float = 1.0,
                          lambda_mode: float = 1.0,
                          lambda_cost: float = 1.0
                          ) -> Tuple["torch.Tensor", Dict[str, "torch.Tensor"]]:
    """
    THE single composite Model 1 objective (backlog
    `consolidate-loss-and-architecture-duplication`, sub-task
    `single-composite-loss`).

    One code path owns every shared term; a change made here lands in every
    training stack at once. Variants exist only as configuration — which terms
    are present, their weights, and curriculum state folded into the weights:

        L = lambda_axis  * L_axis_ce
          + lambda_offset * L_offset_smooth_l1
          + lambda_cost  * L_expected_cost
          + lambda_depth * L_depth_masked_smooth_l1
          + lambda_mode  * L_mode_ce

    Terms (each zero — and skipped — when its inputs are absent):
      L_axis_ce    cross-entropy of `axis_logits` against a HARD class target
                   (`axis_hard_target`) or a SOFT distribution target
                   (`axis_soft_target`, e.g. `axis_marginal`); hard wins when
                   both are given.
      L_offset     SmoothL1 of the continuous offset against `offset_target`
                   (targets are prepared by the caller: raw, band-clamped or
                   soft-expected — that is per-stack configuration).
      L_expected   `expected_cost_at_offset`: E[C] at the predicted
                   (axis distribution, t_hat); `c_best` selects the normalized
                   deployment objective, None the raw expectation. Non-finite
                   candidates are masked out of it (zero value, zero gradient)
                   — see that helper's non-finite-candidate rule.
      L_depth      `masked_smooth_l1` — rows without a finite depth label drop
                   out and contribute EXACTLY zero gradient to the depth head.
      L_mode       cross-entropy of the 4-way `mode_logits` against the
                   `view_depth_mode_label` target.

    Returns (total, terms): `total` is the weighted sum above and `terms` maps
    "axis_ce" / "offset" / "expected_cost" / "depth" / "mode" to the RAW
    (unweighted) 0-dim tensors, so callers can log or rename them into their
    historical metric keys without recomputing anything.

    The three historical formulations are configuration only:
      * `loss.HybridMultiTaskLoss` — curriculum weights
        lambda_axis=lambda_offset'=(1-alpha), lambda_cost=alpha.
      * `model1.compute_loss` — hard/soft axis CE per `loss.kind`, cost term
        on for expected_cost/multi_task (normalized by bestCost).
      * `nosp_train.train_model1.compute_loss` — hard CE + offset pair only
        (plus optional depth/mode), cost term off.
    """
    _require_torch()
    zero = torch.zeros((), dtype=axis_logits.dtype, device=axis_logits.device)

    # Axis CE. The label is always defined, so no masking is needed here.
    if axis_hard_target is not None:
        axis_ce = F.cross_entropy(axis_logits, axis_hard_target.reshape(-1).long())
    elif axis_soft_target is not None:
        target = axis_soft_target.to(dtype=axis_logits.dtype, device=axis_logits.device)
        axis_ce = -(target * F.log_softmax(axis_logits, dim=1)).sum(dim=1).mean()
    else:
        axis_ce = zero

    # Offset regression (SmoothL1 over the caller-prepared target).
    if offset_target is not None:
        o = offset.reshape(-1)
        t = offset_target.reshape(-1).to(dtype=o.dtype, device=o.device)
        reg = F.smooth_l1_loss(o, t)
    else:
        reg = zero

    # View-aligned depth term. MASKED, never defaulted: an unlabelled row must
    # contribute no gradient at all (see masked_smooth_l1).
    if depth_pred is not None and depth_target is not None:
        depth = masked_smooth_l1(depth_pred.reshape(-1), depth_target.reshape(-1))
    else:
        depth = zero

    # 4-way split-mode CE (0=X, 1=Y, 2=Z, 3=VIEW_DEPTH_MODE).
    if mode_logits is not None and mode_target is not None:
        mode = F.cross_entropy(mode_logits, mode_target.reshape(-1).long())
    else:
        mode = zero

    # Expected cost at the predicted (axis distribution, t_hat).
    if costs is not None:
        cost = expected_cost_at_offset(torch.softmax(axis_logits, dim=1), costs,
                                       offset, c_best=c_best)
    else:
        cost = zero

    total = (float(lambda_axis) * axis_ce + float(lambda_offset) * reg
             + float(lambda_cost) * cost + float(lambda_depth) * depth
             + float(lambda_mode) * mode)
    terms = {"axis_ce": axis_ce, "offset": reg, "expected_cost": cost,
             "depth": depth, "mode": mode}
    return total, terms
