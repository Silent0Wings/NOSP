"""
Unit tests for cost-aware losses (tools/training/tests/test_losses.py).

Covers the tracker's `loss-unit-tests` contract: minimized at the argmin,
invariant to permuting tied candidates — plus soft-label construction parity
with the preprocessor, continuous-offset interpolation, and the near-tie
tolerance demonstration from spec section 4.1. Torch autograd sections are
gated by importorskip.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from dataset_preprocessor import build_soft_labels
from nosp_train import losses
from nosp_train.losses import (
    AXIS_COUNT,
    CANDIDATE_COUNT,
    STEPS_PER_AXIS,
    axis_marginal_numpy,
    expected_cost_loss_numpy,
    interpolated_offset_cost_numpy,
    soft_label_ce_numpy,
    soft_targets_numpy,
)

K = CANDIDATE_COUNT


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_costs(n: int, winners: np.ndarray, base: float = 100.0,
               slope: float = 0.5) -> np.ndarray:
    """Axis-major (N, 153) cost vectors with a unique minimum at `winners`."""
    k = np.arange(K, dtype=np.float64)
    winners = np.asarray(winners, dtype=np.int64)
    return base + np.abs(k[None, :] - winners[:, None]) * slope


def one_hot(n: int, idx: np.ndarray) -> np.ndarray:
    p = np.zeros((n, K), dtype=np.float64)
    p[np.arange(n), np.asarray(idx, dtype=np.int64)] = 1.0
    return p


# ---------------------------------------------------------------------------
# Soft-label construction parity (single source of truth)
# ---------------------------------------------------------------------------

def test_soft_targets_parity_with_preprocessor():
    rng = np.random.default_rng(0)
    costs = rng.uniform(50, 200, size=(7, K))
    costs[3, 5] = np.inf
    for tau in (0.1, 1.0, 5.0):
        a = soft_targets_numpy(costs, tau=tau)
        b = build_soft_labels(costs, tau=tau)
        assert np.array_equal(a, b)
        assert np.allclose(a.sum(axis=1), 1.0, atol=1e-5)


# ---------------------------------------------------------------------------
# soft-label-ce
# ---------------------------------------------------------------------------

def test_soft_label_ce_minimized_at_argmin():
    costs = make_costs(4, winners=[10, 61, 112, 5])
    logits_good = np.full_like(costs, -50.0)
    logits_good[np.arange(4), [10, 61, 112, 5]] = 50.0

    rng = np.random.default_rng(1)
    logits_bad = rng.normal(0.0, 1.0, size=costs.shape)
    logits_bad[np.arange(4), [11, 62, 113, 6]] = 50.0  # off-by-one candidate

    good = soft_label_ce_numpy(logits_good, costs, tau=0.05, reduction="none")
    bad = soft_label_ce_numpy(logits_bad, costs, tau=0.05, reduction="none")
    assert np.all(good < bad)
    assert np.all(good < 0.01)   # near-zero when logits hit the target mode


def test_soft_label_ce_reduction_and_shapes():
    costs = make_costs(6, winners=np.arange(6) * 20)
    logits = np.random.default_rng(2).normal(size=costs.shape)
    none = soft_label_ce_numpy(logits, costs, reduction="none")
    mean = soft_label_ce_numpy(logits, costs, reduction="mean")
    assert none.shape == (6,)
    assert mean == pytest.approx(none.mean())
    assert np.all(none >= 0.0)


def test_soft_label_ce_improves_when_argmin_logit_rises():
    """Finite-difference sanity: raising the argmin logit lowers the loss."""
    costs = make_costs(1, winners=[61])
    logits = np.zeros((1, K))
    base = soft_label_ce_numpy(logits, costs, tau=1.0)
    logits[0, 61] += 0.5
    up = soft_label_ce_numpy(logits, costs, tau=1.0)
    assert up < base


# ---------------------------------------------------------------------------
# expected-cost-loss
# ---------------------------------------------------------------------------

def test_expected_cost_normalized_at_argmin():
    costs = make_costs(3, winners=[10, 61, 112])
    pred_argmin = one_hot(3, [10, 61, 112])
    loss = expected_cost_loss_numpy(pred_argmin, costs, reduction="none")
    assert np.allclose(loss, 1.0, atol=1e-9)  # E[C] == C_best exactly

    pred_worst = one_hot(3, [0, 50, 101])
    worse = expected_cost_loss_numpy(pred_worst, costs, reduction="none")
    assert np.all(worse > loss)


def test_expected_cost_handles_degenerate_inf():
    costs = make_costs(1, winners=[61])
    costs[0, 0] = np.inf
    good = expected_cost_loss_numpy(one_hot(1, [61]), costs, reduction="none")
    bad = expected_cost_loss_numpy(one_hot(1, [0]), costs, reduction="none")
    assert np.isfinite(good).all() and np.isfinite(bad).all()
    assert bad[0] > good[0]  # mass on a degenerate candidate is penalized


def test_expected_cost_c_best_override():
    costs = make_costs(2, winners=[10, 61])
    pred = one_hot(2, [10, 61])
    record_best = np.array([120.0, 90.0])  # C_best as stored in the record
    loss = expected_cost_loss_numpy(pred, costs, c_best=record_best,
                                    reduction="none")
    # vector minima are 100.0 each -> 100/120 and 100/90
    assert np.allclose(loss, [100.0 / 120.0, 100.0 / 90.0])


# ---------------------------------------------------------------------------
# loss-unit-tests: tie permutation invariance (non-unique ground truth)
# ---------------------------------------------------------------------------

def test_tie_permutation_invariance():
    """Permuting tied candidates (costs together with preds/logits) changes nothing."""
    rng = np.random.default_rng(3)
    costs = make_costs(2, winners=[10, 61])
    # Exact ties: copy each winner's cost onto a partner column.
    costs[0, 10] = 100.0
    costs[0, 11] = 100.0  # tie between columns 10 and 11
    costs[1, 61] = 100.0
    costs[1, 62] = 100.0

    pred = rng.uniform(0.1, 1.0, size=(2, K))
    pred /= pred.sum(axis=1, keepdims=True)
    logits = np.log(pred)

    # Permutation swapping each winner with its tied partner.
    perm = np.arange(K)
    perm[10], perm[11] = 11, 10
    perm[61], perm[62] = 62, 61

    ce0 = soft_label_ce_numpy(logits, costs, reduction="none")
    ce1 = soft_label_ce_numpy(logits[:, perm], costs[:, perm], reduction="none")
    assert np.allclose(ce0, ce1, atol=1e-9)

    ec0 = expected_cost_loss_numpy(pred, costs, reduction="none")
    ec1 = expected_cost_loss_numpy(pred[:, perm], costs[:, perm], reduction="none")
    assert np.allclose(ec0, ec1, atol=1e-9)


def test_expected_cost_equal_for_tied_choices():
    """Both members of a cost tie receive the SAME cost-aware loss (spec 4.1)."""
    costs = np.full((1, K), 500.0)
    costs[0, 10] = 100.0
    costs[0, 61] = 100.0  # exact tie across different grid positions
    pick_a = expected_cost_loss_numpy(one_hot(1, [10]), costs, reduction="none")
    pick_b = expected_cost_loss_numpy(one_hot(1, [61]), costs, reduction="none")
    assert pick_a == pytest.approx(pick_b)


def test_near_tie_tolerance_demonstration():
    """
    Spec 4.1 mechanism (tracker done-when, analytic half): on a near-tie the
    cost-aware objective scores either choice ~equally, while hard-label CE
    punishes the non-label choice arbitrarily hard — the brittleness the
    cost-aware loss exists to remove. (The training-outcome half of the
    done-when is verified once model1 trains.)
    """
    costs = np.full((1, K), 400.0)
    costs[0, 10] = 100.0    # arbitrary hard-label target
    costs[0, 61] = 100.4    # 0.4% worse — a near-tie

    hard_target = one_hot(1, [10])
    logits_at_10 = np.full((1, K), -50.0)
    logits_at_10[0, 10] = 50.0
    logits_at_61 = np.full((1, K), -50.0)
    logits_at_61[0, 61] = 50.0

    # Cost-aware: choosing the tied alternative costs ~nothing extra.
    ec_a = expected_cost_loss_numpy(one_hot(1, [10]), costs)
    ec_b = expected_cost_loss_numpy(one_hot(1, [61]), costs)
    assert ec_b / ec_a < 1.01  # within 1%

    # Hard-label CE (tau -> 0 makes the target one-hot at the argmin):
    # choosing the near-tied alternative is a catastrophe.
    ce_a = soft_label_ce_numpy(logits_at_10, costs, tau=1e-6)
    ce_b = soft_label_ce_numpy(logits_at_61, costs, tau=1e-6)
    assert ce_b > ce_a + 50.0  # unbounded penalty vs. the tiny cost delta


# ---------------------------------------------------------------------------
# continuous-offset-interp
# ---------------------------------------------------------------------------

def test_interpolated_matches_grid_points():
    costs = make_costs(4, winners=[10, 61, 112, 5]).reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    flat = costs.reshape(4, K)

    # Exact grid positions t = i/50 reproduce the discrete costs.
    for i in (0, 7, 25, 50):
        t = np.full(4, i / 50.0)
        out = interpolated_offset_cost_numpy(flat, t, axis=np.zeros(4, dtype=int))
        expected = costs[np.arange(4), 0, i]
        assert np.allclose(out, expected, atol=1e-9)

    # Midpoint: average of the two neighbors.
    t_mid = np.full(4, 7.5 / 50.0)
    out = interpolated_offset_cost_numpy(flat, t_mid, axis=np.zeros(4, dtype=int))
    expected = 0.5 * (costs[np.arange(4), 0, 7] + costs[np.arange(4), 0, 8])
    assert np.allclose(out, expected, atol=1e-9)


def test_interpolated_axis_selection_and_matrix_form():
    costs = make_costs(2, winners=[10, 112])  # winners on axis 0 and axis 2
    t = np.full(2, 10 / 50.0)

    per_axis = interpolated_offset_cost_numpy(costs, t)          # (2, 3)
    assert per_axis.shape == (2, AXIS_COUNT)

    a0 = interpolated_offset_cost_numpy(costs, t, axis=np.zeros(2, dtype=int))
    a2 = interpolated_offset_cost_numpy(costs, t, axis=np.full(2, 2, dtype=int))
    assert np.allclose(a0, per_axis[np.arange(2), 0])
    assert np.allclose(a2, per_axis[np.arange(2), 2])

    # The winner's axis is cheaper at the winner's t.
    assert per_axis[0, 0] < per_axis[0, 2]


def test_interpolated_clamps_and_caps():
    costs = make_costs(2, winners=[61, 61])
    costs[0, 30] = np.inf  # degenerate candidate ON axis 0 (reachable via t)

    # t out of [0, 1] clamps to the endpoints.
    out = interpolated_offset_cost_numpy(costs, np.array([-5.0, 5.0]),
                                         axis=np.zeros(2, dtype=int))
    grid = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    exact0 = grid[np.arange(2), 0, 0]
    exact50 = grid[np.arange(2), 0, 50]
    assert np.allclose(out[0], exact0[0])
    assert np.allclose(out[1], exact50[1])

    # Interpolating ACROSS the degenerate candidate stays finite (capped).
    t = np.full(1, 30.5 / 50.0)
    out = interpolated_offset_cost_numpy(costs[:1], t, axis=np.zeros(1, dtype=int))
    assert np.isfinite(out).all()

    # Exact grid point ON the degenerate entry: capped, still finite, and the
    # capped penalty is far above any legitimate cost in this vector.
    t_exact = np.full(1, 30 / 50.0)
    out = interpolated_offset_cost_numpy(costs[:1], t_exact, axis=np.zeros(1, dtype=int))
    assert np.isfinite(out).all()
    assert out[0] > 200.0


# ---------------------------------------------------------------------------
# axis marginal (dual-head support for model1)
# ---------------------------------------------------------------------------

def test_axis_marginal_properties():
    costs = make_costs(5, winners=[10, 61, 112, 5, 55])
    marg = axis_marginal_numpy(costs, tau=1.0)
    assert marg.shape == (5, AXIS_COUNT)
    assert np.allclose(marg.sum(axis=1), 1.0, atol=1e-5)

    # Marginal mass concentrates on the axis holding each row's grid argmin.
    grid = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    axis_of_argmin = np.argmin(grid.min(axis=2), axis=1)
    assert np.array_equal(np.argmax(marg, axis=1), axis_of_argmin)

    # tau -> 0: marginal collapses onto the argmin's axis (one-hot).
    hard = axis_marginal_numpy(costs, tau=1e-6)
    assert np.allclose(hard.max(axis=1), 1.0, atol=1e-6)


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------

def test_validation_errors():
    with pytest.raises(ValueError):
        soft_label_ce_numpy(np.zeros((2, 10)), np.zeros((2, K)))
    with pytest.raises(ValueError):
        soft_targets_numpy(np.zeros((2, K)), tau=0.0)
    with pytest.raises(ValueError):
        expected_cost_loss_numpy(np.zeros((2, K)), np.zeros((2, K)),
                                 reduction="sum")
    with pytest.raises(ValueError):
        interpolated_offset_cost_numpy(np.zeros((2, K)), np.zeros(5))
    with pytest.raises(ValueError):
        interpolated_offset_cost_numpy(np.zeros((2, K)), np.zeros(2),
                                       axis=np.array([0, 9]))


# ---------------------------------------------------------------------------
# Torch twins: numerical parity + gradient flow (gated)
# ---------------------------------------------------------------------------

def test_torch_numpy_parity():
    torch = pytest.importorskip("torch")
    rng = np.random.default_rng(4)
    costs_np = rng.uniform(50, 300, size=(6, K))
    costs_np[2, 13] = np.inf
    logits_np = rng.normal(size=(6, K))
    pred_np = np.exp(rng.normal(size=(6, K)))
    pred_np /= pred_np.sum(axis=1, keepdims=True)
    t_np = rng.uniform(0, 1, size=6)
    axis_np = rng.integers(0, 3, size=6)

    costs = torch.from_numpy(costs_np)
    logits = torch.from_numpy(logits_np)
    pred = torch.from_numpy(pred_np)
    t = torch.from_numpy(t_np)
    axis = torch.from_numpy(axis_np)

    ce_n = soft_label_ce_numpy(logits_np, costs_np, tau=1.0)
    ce_t = losses.soft_label_ce(logits, costs, tau=1.0)
    assert float(ce_t) == pytest.approx(float(ce_n), rel=1e-5)

    ec_n = expected_cost_loss_numpy(pred_np, costs_np, reduction="none")
    ec_t = losses.expected_cost_loss(pred, costs, reduction="none")
    assert np.allclose(ec_t.numpy(), ec_n, rtol=1e-5)

    ip_n = interpolated_offset_cost_numpy(costs_np, t_np, axis=axis_np)
    ip_t = losses.interpolated_offset_cost(costs, t, axis=axis)
    assert np.allclose(ip_t.numpy(), ip_n, rtol=1e-5, atol=1e-6)

    mg_n = axis_marginal_numpy(costs_np, tau=2.0)
    mg_t = losses.axis_marginal(costs, tau=2.0)
    assert np.allclose(mg_t.numpy(), mg_n, rtol=1e-5)


def test_torch_gradient_flow():
    torch = pytest.importorskip("torch")
    # Sloped cost vectors (nonzero derivative almost everywhere) with one
    # degenerate +inf candidate.
    k = torch.arange(K, dtype=torch.float32)
    costs = (100.0 + torch.abs(k - 61.0) * 0.5).repeat(2, 1)
    costs[:, 0] = float("inf")

    # Grid head: CE gradients flow into logits.
    logits = torch.zeros(2, K, requires_grad=True)
    losses.soft_label_ce(logits, costs, tau=1.0).backward()
    assert logits.grad is not None
    assert torch.isfinite(logits.grad).all()
    assert logits.grad.abs().sum() > 0

    # Distribution head: expected-cost gradients flow into the probabilities.
    pred = torch.softmax(torch.randn(2, K), dim=1).requires_grad_(True)
    losses.expected_cost_loss(pred, costs).backward()
    assert pred.grad is not None
    assert torch.isfinite(pred.grad).all()

    # Regression head: cost gradient flows into the continuous t_hat
    # (slope of the local segment is -0.5, so the gradient is nonzero).
    t_hat = torch.tensor([0.55, 0.45], requires_grad=True)
    axis = torch.zeros(2, dtype=torch.long)
    out = losses.interpolated_offset_cost(costs, t_hat, axis=axis)
    out.sum().backward()
    assert t_hat.grad is not None
    assert torch.isfinite(t_hat.grad).all()
    assert t_hat.grad.abs().sum() > 0  # nonzero cost gradient at t_hat


def test_torch_missing_raises():
    import nosp_train.losses as L
    if L.TORCH_AVAILABLE:
        pytest.skip("torch installed; ImportError path not reachable")
    with pytest.raises(ImportError):
        L.soft_label_ce(None, None)
