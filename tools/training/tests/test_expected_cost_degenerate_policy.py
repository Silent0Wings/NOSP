"""
Degenerate (non-finite) candidates in the expected-cost TRAINING term.

Backlog `cost-vector-degenerate-candidates-policy` (plan §7, M1). Under the old
MASK rule an axis whose two grid neighbours around t_hat were both non-finite
scored 0 cost, so E[C] was minimized by putting axis mass on a degenerate span
(on the bunny: Z for t <= 0.22, Y for t >= 0.88). The term now removes such an
axis and renormalizes the mass over the scoreable axes.

  (i)   all mass on a masked axis -> E[C] = cost of the scoreable axes, not 0
  (ii)  E[C] / C_best >= 1 - 1e-6 for random (p, t_hat) on 64 real bunny records
  (iii) no gradient direction lowers the loss by moving mass onto a masked axis
  (iv)  rows without masked axes are bit-identical to the plain expectation
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.losses import (  # noqa: E402
    AXIS_COUNT, CANDIDATE_COUNT, STEPS_PER_AXIS,
    expected_cost_at_offset_numpy, fully_masked_rows,
)

BUNNY = REPO_ROOT / ".ignore" / "benchmark_results" / "bunny_dataset_5000.nospds"


def _row(axis_costs):
    """One cost row from three per-axis arrays of STEPS_PER_AXIS + 1 values."""
    return np.concatenate([np.asarray(a, dtype=np.float64) for a in axis_costs])[None, :]


def test_mass_on_masked_axis_is_not_free():
    finite = np.linspace(10.0, 20.0, STEPS_PER_AXIS + 1)
    z = finite.copy()
    z[:12] = np.inf  # Z degenerate for t <= 0.22, as on the bunny
    costs = _row([finite, finite, z])
    t_hat = np.array([0.1])  # inside Z's degenerate span
    x_cost = np.interp(0.1, np.linspace(0, 1, STEPS_PER_AXIS + 1), finite)
    # Exactly all mass on the masked axis (what fp32 softmax underflow produces):
    # the old rule gave 0 here; now the uniform mean over the scoreable X/Y.
    p_all_on_z = np.array([[0.0, 0.0, 1.0]])
    e = expected_cost_at_offset_numpy(p_all_on_z, costs, t_hat, reduction="none")[0]
    assert e == pytest.approx(x_cost, rel=1e-12)
    assert fully_masked_rows(costs, t_hat) == 0  # X and Y are scoreable
    p_mostly_z = np.array([[0.1, 0.1, 0.8]])
    e_mostly = expected_cost_at_offset_numpy(p_mostly_z, costs, t_hat, reduction="none")[0]
    assert e_mostly == pytest.approx(x_cost, rel=1e-12)  # renormalized onto X/Y, not 0.2*x


def test_every_axis_masked_row_contributes_zero_and_is_counted():
    dead = np.full(STEPS_PER_AXIS + 1, np.inf)
    costs = _row([dead, dead, dead])
    e = expected_cost_at_offset_numpy(np.array([[0.3, 0.3, 0.4]]), costs, np.array([0.5]), reduction="none")[0]
    assert e == 0.0
    assert fully_masked_rows(costs, np.array([0.5])) == 1


def test_bit_identity_without_masked_axes():
    rng = np.random.default_rng(7)
    costs = rng.uniform(1.0, 50.0, size=(256, CANDIDATE_COUNT))
    p = rng.dirichlet(np.ones(AXIS_COUNT), size=256)
    t = rng.uniform(0.0, 1.0, size=256)
    got = expected_cost_at_offset_numpy(p, costs, t, reduction="none")
    c = costs.reshape(-1, AXIS_COUNT, STEPS_PER_AXIS + 1)
    pos = t * STEPS_PER_AXIS
    lo = np.floor(pos).astype(int).clip(0, STEPS_PER_AXIS)
    hi = np.minimum(lo + 1, STEPS_PER_AXIS)
    f = (pos - lo)[:, None]
    rows = np.arange(256)[:, None]
    ax = np.arange(AXIS_COUNT)[None, :]
    c_lo, c_hi = c[rows, ax, lo[:, None]], c[rows, ax, hi[:, None]]
    plain = np.where(f <= 0.0, c_lo, c_lo + f * (c_hi - c_lo))
    expected = (p * plain).sum(axis=1)
    assert np.array_equal(got, expected)  # bit-for-bit


@pytest.mark.skipif(not BUNNY.is_file(), reason="canonical bunny dataset not present")
def test_ratio_to_best_never_below_one_on_real_bunny():
    from nosp_schema import load_nosp_dataset

    _, records = load_nosp_dataset(BUNNY)
    recs = records[:64]
    costs = np.asarray(recs["costVector"], dtype=np.float64)
    best = np.asarray(recs["bestCost"], dtype=np.float64)
    assert np.isinf(costs).any(), "control: the real rows must contain degenerate candidates"
    rng = np.random.default_rng(1337)
    worst = np.inf
    for _ in range(200):
        p = rng.dirichlet(np.ones(AXIS_COUNT) * 0.3, size=len(recs))  # spiky: often one axis
        t = rng.uniform(0.0, 1.0, size=len(recs))
        ratio = expected_cost_at_offset_numpy(p, costs, t, c_best=best, reduction="none")
        # Rows with no scoreable axis at t score 0 by design and are excluded;
        # every other row must stay at or above its own optimum.
        assert fully_masked_rows(costs, t) == int((ratio == 0.0).sum())
        worst = min(worst, float(ratio[ratio > 0].min()))
    # also the underflow case: all mass on one axis, every axis in turn
    for a in range(AXIS_COUNT):
        p = np.zeros((len(recs), AXIS_COUNT))
        p[:, a] = 1.0
        for t0 in np.linspace(0.0, 1.0, 21):
            t = np.full(len(recs), t0)
            ratio = expected_cost_at_offset_numpy(p, costs, t, c_best=best, reduction="none")
            assert fully_masked_rows(costs, t) == int((ratio == 0.0).sum())
            if (ratio > 0).any():  # at t = 0 / 1 every axis can be degenerate on the bunny
                worst = min(worst, float(ratio[ratio > 0].min()))
    assert worst >= 1.0 - 1e-6, f"E[C]/C_best fell to {worst}: a degenerate span is being rewarded"


def test_no_gradient_rewards_mass_on_masked_axis():
    torch = pytest.importorskip("torch")
    from nosp_train.losses import expected_cost_at_offset

    finite = torch.linspace(10.0, 20.0, STEPS_PER_AXIS + 1, dtype=torch.float64)
    z = finite.clone()
    z[:12] = float("inf")
    costs = torch.cat([finite, finite * 1.5, z])[None, :]
    t = torch.tensor([0.1], dtype=torch.float64)
    logits = torch.tensor([[0.0, 0.0, 0.0]], dtype=torch.float64, requires_grad=True)
    loss = expected_cost_at_offset(torch.softmax(logits, dim=1), costs, t)
    loss.backward()
    # Raising the Z logit (moving mass onto the masked axis) must not lower the
    # loss: its gradient must be >= 0 up to rounding (renormalization makes the
    # loss independent of the masked axis's share).
    assert logits.grad[0, 2].item() >= -1e-9, logits.grad
    # Sanity: moving mass from the costlier Y onto X lowers the loss.
    assert logits.grad[0, 0].item() < logits.grad[0, 1].item()
