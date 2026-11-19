"""
Single-composite-loss regression guard (tools/training/tests/test_composite_loss.py).

Backlog `consolidate-loss-and-architecture-duplication`, sub-task
`single-composite-loss`: the three historical Model 1 objectives
(`loss.HybridMultiTaskLoss`, `model1.compute_loss`,
`nosp_train.train_model1.compute_loss`) must be CONFIGURATION over ONE shared
definition — `nosp_train.losses.composite_model1_loss` (and its expected-cost
term `expected_cost_at_offset`) — never parallel implementations of the same
math. These tests pin both halves of that claim:

  1. every formulation routes through the shared definition (spy test: a change
     to `composite_model1_loss` reaches all three stacks);
  2. each formulation's numbers still equal the reference primitives computed
     directly (behavior preservation after the consolidation).
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
for _p in (str(TRAINING_DIR), str(TESTS_DIR.parent.parent)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

torch = pytest.importorskip("torch")
import torch.nn.functional as F  # noqa: E402

from nosp_train import losses  # noqa: E402
from nosp_train import model1  # noqa: E402
from nosp_train.loss import HybridMultiTaskLoss  # noqa: E402
from nosp_train import train_model1 as tm1  # noqa: E402

_T_GRID = torch.linspace(0.0, 1.0, 51)


def _batch(n: int = 6, seed: int = 5):
    g = torch.Generator().manual_seed(seed)
    return {
        "pose": torch.randn(n, model1.POSE_DIM, generator=g),
        "axis": torch.randint(0, 3, (n,), generator=g),
        "offset": torch.rand(n, 1, generator=g),
        "costs": torch.rand(n, 153, generator=g) * 100.0 + 1.0,
        "best_cost": torch.full((n,), 50.0),
        "depth": torch.rand(n, generator=g),
        "mode": torch.randint(0, 4, (n,), generator=g),
    }


# ---------------------------------------------------------------------------
# 1. One code path: every formulation calls the shared definition
# ---------------------------------------------------------------------------

def test_all_three_formulations_route_through_the_single_composite(monkeypatch):
    calls = {"composite": 0, "cost": 0}
    real_composite = losses.composite_model1_loss
    real_cost = losses.expected_cost_at_offset

    def spy_composite(*args, **kwargs):
        calls["composite"] += 1
        return real_composite(*args, **kwargs)

    def spy_cost(*args, **kwargs):
        calls["cost"] += 1
        return real_cost(*args, **kwargs)

    monkeypatch.setattr(losses, "composite_model1_loss", spy_composite)
    monkeypatch.setattr(losses, "expected_cost_at_offset", spy_cost)

    b = _batch()
    logits = torch.randn(6, 3, requires_grad=True)
    offset = torch.rand(6, 1, requires_grad=True)
    depth_pred = torch.rand(6, 1, requires_grad=True)
    mode_logits = torch.randn(6, 4, requires_grad=True)

    # (1) HybridMultiTaskLoss (top-level train_model1.py's objective).
    crit = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=1, total_epochs=10)
    crit(logits, offset, b["axis"], b["offset"][:, 0], b["costs"],
         current_epoch=6, depth_pred=depth_pred, target_depth=b["depth"],
         mode_logits=mode_logits, target_mode=b["mode"])
    assert calls["composite"] == 1
    assert calls["cost"] >= 1

    # (2) model1.compute_loss (TrainingSession / nosp_train.train path).
    for kind in model1.LOSS_KINDS:
        model1.compute_loss(kind, logits, offset, b, _T_GRID,
                            depth=depth_pred, mode_logits=mode_logits)
    assert calls["composite"] == 1 + len(model1.LOSS_KINDS)

    # (3) nosp_train.train_model1.compute_loss.
    tm1.compute_loss(logits, offset, b["axis"], b["offset"],
                     depth=depth_pred, target_depth=b["depth"],
                     mode_logits=mode_logits, target_mode=b["mode"])
    assert calls["composite"] == 2 + len(model1.LOSS_KINDS)


# ---------------------------------------------------------------------------
# 2. Behavior preservation: the numbers still equal the reference primitives
# ---------------------------------------------------------------------------

def test_train_model1_compute_loss_matches_direct_term_math():
    b = _batch()
    torch.manual_seed(1)
    logits = torch.randn(6, 3)
    offset = torch.rand(6, 1)
    depth_pred = torch.rand(6, 1)
    mode_logits = torch.randn(6, 4)

    total, parts = tm1.compute_loss(logits, offset, b["axis"], b["offset"],
                                    lambda_offset=0.5, lambda_depth=2.0,
                                    lambda_mode=0.25,
                                    depth=depth_pred, target_depth=b["depth"],
                                    mode_logits=mode_logits, target_mode=b["mode"])

    ce = F.cross_entropy(logits, b["axis"].reshape(-1).long())
    reg = F.smooth_l1_loss(offset, torch.clamp(b["offset"], 0.1, 0.9))
    dreg = losses.masked_smooth_l1(depth_pred.reshape(-1), b["depth"].reshape(-1))
    mce = F.cross_entropy(mode_logits, b["mode"].reshape(-1).long())
    expected = ce + 0.5 * reg + 2.0 * dreg + 0.25 * mce

    assert float(total) == pytest.approx(float(expected), rel=1e-5)
    assert parts["ce"] == pytest.approx(float(ce), rel=1e-5)
    assert parts["offset"] == pytest.approx(float(reg), rel=1e-5)
    assert parts["depth"] == pytest.approx(float(dreg), rel=1e-5)
    assert parts["mode"] == pytest.approx(float(mce), rel=1e-5)


def test_model1_multi_task_matches_direct_term_math():
    b = _batch()
    torch.manual_seed(2)
    logits = torch.randn(6, 3)
    offset = torch.rand(6, 1)

    total, parts = model1.compute_loss("multi_task", logits, offset, b, _T_GRID,
                                       lambda_offset=0.5)

    ce = F.cross_entropy(logits, b["axis"].reshape(-1).long())
    reg = F.smooth_l1_loss(offset, b["offset"].reshape(-1, 1))
    per_axis = losses.interpolated_offset_cost(b["costs"], offset, axis=None)
    best = b["best_cost"].reshape(-1)
    ec = ((torch.softmax(logits, dim=1) * per_axis).sum(dim=1) / best).mean()
    expected = ce + 0.5 * reg + ec

    assert float(total) == pytest.approx(float(expected), rel=1e-5)
    assert parts["expected_cost"] == pytest.approx(float(ec), rel=1e-5)


def test_hybrid_curriculum_blend_matches_direct_term_math():
    b = _batch()
    torch.manual_seed(3)
    logits = torch.randn(6, 3)
    offset = torch.rand(6, 1)

    crit = HybridMultiTaskLoss(lambda_offset=0.5, warmup_epochs=1, total_epochs=10,
                               cost_scale="raw")
    total, metrics = crit(logits, offset, b["axis"], b["offset"][:, 0],
                          b["costs"], current_epoch=6)
    alpha = crit.get_alpha(6)

    ce = F.cross_entropy(logits, b["axis"])
    l1 = F.smooth_l1_loss(offset.reshape(-1), b["offset"][:, 0])
    cost = losses.expected_cost_at_offset(torch.softmax(logits, dim=-1),
                                          b["costs"], offset, c_best=None)
    expected = (1.0 - alpha) * (ce + 0.5 * l1) + alpha * cost

    assert float(total) == pytest.approx(float(expected), rel=1e-5)
    assert metrics["loss_ce"] == pytest.approx(float(ce), rel=1e-5)
    assert metrics["loss_cost"] == pytest.approx(float(cost), rel=1e-5)


# ---------------------------------------------------------------------------
# 3. expected_cost_at_offset: NumPy twin parity + c_best handling
# ---------------------------------------------------------------------------

def test_expected_cost_at_offset_matches_numpy_twin():
    rng = np.random.default_rng(9)
    n = 5
    costs = rng.uniform(0.1, 2.0, size=(n, 153))
    costs[:, 0] = np.inf  # degenerate candidates are capped, never NaN
    probs = rng.uniform(0.0, 1.0, size=(n, 3))
    probs /= probs.sum(axis=1, keepdims=True)
    t_hat = rng.uniform(-0.2, 1.2, size=n)  # clamped into [0, 1] by the term

    got = losses.expected_cost_at_offset(torch.tensor(probs, dtype=torch.float32),
                                         torch.tensor(costs, dtype=torch.float32),
                                         torch.tensor(t_hat, dtype=torch.float32))
    want = losses.expected_cost_at_offset_numpy(probs, costs, t_hat)
    assert float(got) == pytest.approx(float(want), rel=1e-4)
    assert np.isfinite(float(got))

    c_best = np.full(n, 3.0)
    got_n = losses.expected_cost_at_offset(
        torch.tensor(probs, dtype=torch.float32),
        torch.tensor(costs, dtype=torch.float32),
        torch.tensor(t_hat, dtype=torch.float32),
        c_best=torch.tensor(c_best, dtype=torch.float32))
    want_n = losses.expected_cost_at_offset_numpy(probs, costs, t_hat, c_best=c_best)
    assert float(got_n) == pytest.approx(float(want_n), rel=1e-4)
    assert float(got_n) == pytest.approx(float(got) / 3.0, rel=1e-4)


# ---------------------------------------------------------------------------
# 4. Non-finite candidate rule (guarded fix): masked, never poisoning
# ---------------------------------------------------------------------------

# The exact degenerate pattern of the regenerated .nospds costVectors: 19 of
# 153 candidates per row are non-finite (splits that collapse the partition at
# the per-axis t-grid extremes). Verified against
# .ignore/benchmark_results/m1_dataset_5000.nospds.
DEGENERATE_K = (0, 1, 49, 50, 51, 52, 53, 54,
                97, 98, 99, 100, 101, 102, 103, 104, 150, 151, 152)


def _realistic_costs(n: int = 8, fill: float = float("inf")) -> torch.Tensor:
    costs = torch.rand(n, 153) * 100.0 + 1.0
    for k in DEGENERATE_K:
        costs[:, k] = fill
    return costs


def test_non_finite_candidates_never_poison_the_curriculum_loss():
    """The coordinator's failure scenario: real costVectors (19 non-finite of
    153) through HybridMultiTaskLoss with warmup < epoch must produce a finite
    loss, finite gradients and finite weights — never `Val Loss: nan`."""
    g = torch.Generator().manual_seed(4)
    n = 8
    poses = torch.randn(n, 7, generator=g)
    costs = _realistic_costs(n)
    axis = torch.randint(0, 3, (n,), generator=g)
    target_offset = torch.rand(n, generator=g)
    target_depth = torch.rand(n, generator=g)
    target_mode = torch.randint(0, 4, (n,), generator=g)

    trunk = torch.nn.Sequential(torch.nn.Linear(7, 16), torch.nn.ReLU(),
                                torch.nn.Linear(16, 9))  # 3 axis + 1 offset + 1 depth + 4 mode
    opt = torch.optim.SGD(trunk.parameters(), lr=1e-2)
    crit = HybridMultiTaskLoss(lambda_offset=1.0, warmup_epochs=1, total_epochs=10)

    for epoch in (2, 3, 4):  # alpha > 0: the cost-aware stage is ACTIVE
        out = trunk(poses)
        total, metrics = crit(out[:, :3], out[:, 3:4], axis, target_offset,
                              costs, current_epoch=epoch,
                              depth_pred=out[:, 4:5], target_depth=target_depth,
                              mode_logits=out[:, 5:9], target_mode=target_mode)
        assert torch.isfinite(total), f"loss poisoned at epoch {epoch}"
        assert all(np.isfinite(v) for v in metrics.values())
        opt.zero_grad(set_to_none=True)
        total.backward()
        for p in trunk.parameters():
            assert p.grad is not None and bool(torch.isfinite(p.grad).all())
        opt.step()
        for p in trunk.parameters():
            assert bool(torch.isfinite(p).all()), f"weights poisoned at epoch {epoch}"

    # model1.compute_loss's cost-bearing kinds survive the same vectors too.
    b = _batch(n=n)
    b["costs"] = costs
    logits = torch.randn(n, 3, requires_grad=True)
    offset = torch.rand(n, 1, requires_grad=True)
    for kind in ("expected_cost", "multi_task"):
        total, parts = model1.compute_loss(kind, logits, offset, b, _T_GRID)
        assert torch.isfinite(total) and np.isfinite(parts["expected_cost"])
        total.backward()


def test_degenerate_candidates_contribute_zero_value_and_zero_gradient():
    """The pin: non-finite cost entries contribute no VALUE of their own and
    no gradient. Since 2026-10-14 (`cost-vector-degenerate-candidates-policy`
    M1) mass on an axis that is unscoreable at t_hat is RENORMALIZED onto the
    scoreable axes instead of scoring 0, which rewarded degenerate spans. A
    row with no scoreable axis at all is still worth exactly 0."""
    # One sample: axis 0 fully degenerate, axis 1 scoreable ONLY at i = 25
    # (cost 7), axis 2 all NaN.
    costs = torch.full((1, 153), float("inf"), dtype=torch.float64)
    costs[0, 25 + 51] = 7.0
    costs[0, 2 * 51:3 * 51] = float("nan")

    # All mass on a masked axis while axis 1 is scoreable at t_hat = 0.5:
    # renormalized onto axis 1 (cost 7), never the free 0 the old rule gave.
    probs = torch.tensor([[1.0, 0.0, 0.0]])     # mass on the fully masked axis
    t_hat = torch.tensor([0.5])
    assert float(losses.expected_cost_at_offset(probs, costs, t_hat,
                                                reduction="none")[0]) == 7.0

    probs = torch.tensor([[0.0, 0.0, 1.0]])     # mass on the all-NaN axis
    assert float(losses.expected_cost_at_offset(probs, costs, t_hat,
                                                reduction="none")[0]) == 7.0

    # The one scoreable candidate is read at its exact grid value; the span
    # around it is FLAT (renormalized onto the scoreable neighbour).
    probs1 = torch.tensor([[0.0, 1.0, 0.0]])
    assert float(losses.expected_cost_at_offset(probs1, costs, torch.tensor([0.5]),
                                                reduction="none")[0]) == 7.0
    assert float(losses.expected_cost_at_offset(probs1, costs, torch.tensor([0.51]),
                                                reduction="none")[0]) == 7.0
    # ... and a fully masked span is worth exactly 0, not a synthetic penalty.
    assert float(losses.expected_cost_at_offset(probs1, costs, torch.tensor([0.3]),
                                                reduction="none")[0]) == 0.0

    # Zero GRADIENT from the masked entries: t_hat gets no signal in a fully
    # masked span nor in a one-scoreable-neighbour span.
    for t_value in (0.31, 0.51):
        t = torch.tensor([t_value], dtype=torch.float64, requires_grad=True)
        loss = losses.expected_cost_at_offset(probs1, costs, t, reduction="none")[0]
        loss.backward()
        assert float(t.grad) == 0.0, t_value

    # ... while a genuinely interpolated span (both neighbours scoreable)
    # does carry the cost gradient. Probed strictly BETWEEN grid points:
    # at frac == 0 the exactness guard returns c_lo untouched (zero slope).
    costs_full = costs.clone()
    costs_full[0, 26 + 51] = 11.0
    t_live = torch.tensor([0.505], dtype=torch.float64, requires_grad=True)
    losses.expected_cost_at_offset(probs1, costs_full, t_live, reduction="none")[0].backward()
    assert float(t_live.grad) != 0.0

    # The masked entries' VALUES can never matter: +inf / -inf / NaN at the
    # degenerate positions are interchangeable (all excluded from the term).
    base = losses.expected_cost_at_offset(probs1, costs, t_hat, reduction="none")
    for fill in (float("-inf"), float("nan")):
        alt = costs.clone()
        alt[alt == float("inf")] = fill
        got = losses.expected_cost_at_offset(probs1, alt, t_hat, reduction="none")
        assert torch.allclose(got, base, atol=0.0, rtol=0.0)

    # Axis probabilities on a masked axis receive zero gradient.
    p = torch.tensor([[0.2, 0.5, 0.3]], requires_grad=True)
    losses.expected_cost_at_offset(p, costs, torch.tensor([0.3]), reduction="none")[0].backward()
    assert float(p.grad[0, 0]) == 0.0   # axis 0 fully masked at t=0.3
    assert float(p.grad[0, 2]) == 0.0   # axis 2 all-NaN
    assert float(p.grad[0, 1]) == 0.0   # axis 1 span fully masked at t=0.3

    # NumPy twin enforces the same rule.
    assert losses.expected_cost_at_offset_numpy(
        probs1.numpy(), costs.numpy(), np.array([0.3])) == 0.0


# ---------------------------------------------------------------------------
# hybrid-curriculum-raw-cost-objective: the cost scale and its normalized metric
# ---------------------------------------------------------------------------

_BUNNY = (Path(__file__).resolve().parents[3] / ".ignore" / "benchmark_results"
          / "bunny_dataset_5000.nospds")


def test_cost_scale_c_best_trains_on_the_normalized_term():
    b = _batch()
    torch.manual_seed(7)
    logits = torch.randn(6, 3)
    offset = torch.rand(6, 1)
    crit = HybridMultiTaskLoss(lambda_offset=0.5, warmup_epochs=1, total_epochs=10,
                               cost_scale="c_best")
    total, metrics = crit(logits, offset, b["axis"], b["offset"][:, 0], b["costs"], current_epoch=6)
    alpha = crit.get_alpha(6)
    probs = torch.softmax(logits, dim=-1)
    c_best = b["costs"].min(dim=-1).values  # every candidate is finite in _batch
    ce = F.cross_entropy(logits, b["axis"])
    l1 = F.smooth_l1_loss(offset.reshape(-1), b["offset"][:, 0])
    norm = losses.expected_cost_at_offset(probs, b["costs"], offset, c_best=c_best)
    raw = losses.expected_cost_at_offset(probs, b["costs"], offset, c_best=None)
    assert float(total) == pytest.approx(float((1.0 - alpha) * (ce + 0.5 * l1) + alpha * norm), rel=1e-5)
    # Both scales are reported whichever one trains.
    assert metrics["loss_cost"] == pytest.approx(float(raw), rel=1e-5)
    assert metrics["loss_cost_norm"] == pytest.approx(float(norm), rel=1e-5)


def test_default_cost_scale_is_c_best():
    # backlog `hybrid-loss-default-scale-ambiguity`: a direct construction gets
    # the scale train_model1.py trains with, not the rejected raw expectation.
    assert HybridMultiTaskLoss().cost_scale == "c_best"


def test_normalized_metric_only_when_cost_active_and_scale_validated():
    b = _batch()
    crit = HybridMultiTaskLoss(warmup_epochs=5, total_epochs=10)
    _, warm = crit(torch.randn(6, 3), torch.rand(6, 1), b["axis"], b["offset"][:, 0],
                   b["costs"], current_epoch=3)
    assert "loss_cost_norm" not in warm  # alpha == 0: the cost stage is off
    with pytest.raises(ValueError):
        HybridMultiTaskLoss(cost_scale="mean")


def test_normalized_metric_equals_raw_over_c_best_for_a_constant_optimum():
    # Every row shares the same optimum, so mean(E[C]/C_best) == mean(E[C]) / C_best.
    b = _batch()
    costs = b["costs"].clone()
    costs[:, 0] = 0.5  # one common minimum below every other candidate (>= 1.0)
    crit = HybridMultiTaskLoss(warmup_epochs=1, total_epochs=10)
    _, m = crit(torch.randn(6, 3), torch.rand(6, 1), b["axis"], b["offset"][:, 0], costs,
                current_epoch=6)
    assert m["loss_cost_norm"] == pytest.approx(m["loss_cost"] / 0.5, rel=1e-5)


@pytest.mark.skipif(not _BUNNY.is_file(), reason="canonical bunny dataset not present")
def test_loss_cost_norm_oracle_bound_on_real_cost_vectors():
    from nosp_schema import load_nosp_dataset

    _, records = load_nosp_dataset(_BUNNY)
    recs = records[:64]
    costs = torch.tensor(np.asarray(recs["costVector"], dtype=np.float32))
    best_axis = torch.tensor(np.asarray(recs["bestAxis"], dtype=np.int64))
    best_t = torch.tensor(np.asarray(recs["bestT"], dtype=np.float32))
    assert torch.isinf(costs).any(), "control: real rows carry degenerate candidates"
    crit = HybridMultiTaskLoss(warmup_epochs=0, total_epochs=1, cost_scale="c_best")

    # (i) any prediction inside the offset head's (0.1, 0.9) band scores >= the optimum.
    g = torch.Generator().manual_seed(1337)
    for _ in range(50):
        logits = torch.randn(len(recs), 3, generator=g) * 3.0
        t_hat = 0.1 + 0.8 * torch.rand(len(recs), 1, generator=g)
        _, m = crit(logits, t_hat, best_axis, best_t, costs, current_epoch=1)
        assert m["loss_cost_norm"] >= 1.0 - 1e-6

    # (ii) the labels fed back as predictions reach the optimum exactly.
    one_hot = F.one_hot(best_axis, 3).float() * 1e4
    _, m = crit(one_hot, best_t.reshape(-1, 1), best_axis, best_t, costs, current_epoch=1)
    assert m["loss_cost_norm"] == pytest.approx(1.0, abs=1e-6)


# ---------------------------------------------------------------------------
# near_tie_ce: soft axis target over the near-tied axes
# ---------------------------------------------------------------------------

def test_near_tie_axis_target_spreads_over_tied_axes_only():
    costs = torch.full((3, 153), 100.0)
    costs[0, 10] = 50.0                 # row 0: only X reaches the optimum
    costs[1, 10] = 50.0
    costs[1, 51 + 7] = 50.4             # row 1: Y within 1 % of X -> tied
    costs[2, :51] = float("inf")        # row 2: X unscoreable, Y and Z tied at 100
    t = model1.near_tie_axis_target(costs)
    assert torch.allclose(t[0], torch.tensor([1.0, 0.0, 0.0]))
    assert torch.allclose(t[1], torch.tensor([0.5, 0.5, 0.0]))
    assert torch.allclose(t[2], torch.tensor([0.0, 0.5, 0.5]))


def test_near_tie_ce_routes_through_the_composite_with_a_soft_target():
    b = _batch()
    logits = torch.randn(6, 3, requires_grad=True)
    offset = torch.rand(6, 1, requires_grad=True)
    total, _ = model1.compute_loss("near_tie_ce", logits, offset, b, _T_GRID)
    soft = model1.near_tie_axis_target(b["costs"])
    expected_ce = -(soft * torch.log_softmax(logits, dim=-1)).sum(dim=-1).mean()
    l1 = F.smooth_l1_loss(offset, b["offset"])
    assert float(total) == pytest.approx(float(expected_ce + l1), rel=1e-5)
    total.backward()
    assert logits.grad is not None
