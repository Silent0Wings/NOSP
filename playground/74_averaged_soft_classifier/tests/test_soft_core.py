"""Idea 74: soft_core and the flow's rules, on synthetic arrays. No binary, no dataset, no tool run."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import soft_core as SC  # noqa: E402


def _costs(views: int = 12, cells: int = 9, seed: int = 3) -> np.ndarray:
    c = np.random.default_rng(seed).uniform(100.0, 200.0, (views, cells))  # a test fixture, not a prediction
    c[0, 2] = np.inf
    c[3, :4] = np.inf
    return c


def test_soft_target_is_a_valid_distribution_on_finite_cells():
    cost = _costs()
    for tau in (0.003, 0.01, 0.03):
        p, mask = SC.soft_target(cost, tau)
        assert np.allclose(p.sum(axis=1), 1.0)
        assert (p >= 0.0).all()
        assert (p[~mask] == 0.0).all()
        assert (p[mask] > 0.0).any()
        # the cheapest finite cell has the largest mass
        assert (np.argmax(p, axis=1) == np.argmin(np.where(mask, cost, np.inf), axis=1)).all()


def test_soft_target_sharpens_as_tau_falls():
    cost = _costs()
    assert SC.soft_target(cost, 0.003)[0].max(axis=1).mean() > SC.soft_target(cost, 0.03)[0].max(axis=1).mean()


def test_soft_target_refuses_a_view_without_a_finite_cell():
    cost = _costs()
    cost[5, :] = np.inf
    with pytest.raises(ValueError):
        SC.soft_target(cost, 0.01)
    with pytest.raises(ValueError):
        SC.soft_target(_costs(), 0.0)


def test_averaged_cost_masks_dataset_and_tool_rejections():
    base = np.full((4, 5), 100.0)
    ds = base.copy()
    ds[1, 2] = np.inf
    g1, g2 = base.copy(), base * 3.0
    g2[2, 4] = np.nan
    avg = SC.averaged_costs([g1, g2], ds)
    assert avg[0, 0] == 200.0
    assert np.isnan(avg[1, 2]) and np.isnan(avg[2, 4])
    assert np.isfinite(avg).sum() == 18


def test_view_weights_have_training_mean_one():
    sah = np.array([10.0, 20.0, 30.0, 40.0])
    w = SC.view_weights(sah, sah)
    assert w.mean() == pytest.approx(1.0)
    assert w[3] > w[0]


def test_masked_cell_is_never_picked():
    logits = np.array([[0.0, 9.0, 1.0], [5.0, 1.0, 9.0]])
    usable = np.array([True, False, True])
    assert SC.pick(logits, usable).tolist() == [2, 2]
    per_view = np.array([[True, False, True], [False, True, True]])
    assert SC.pick(logits, per_view).tolist() == [2, 2]
    assert SC.pick(np.array([[1.0, 5.0, 3.0]]), np.array([[True, False, True]])).tolist() == [2]
    with pytest.raises(ValueError):
        SC.pick(logits, np.zeros(3, bool))


def test_masked_loss_ignores_masked_cells():
    cost = _costs()
    p, mask = SC.soft_target(cost, 0.01)
    w = np.ones(len(cost))
    base = np.random.default_rng(1).normal(size=cost.shape)
    changed = np.where(mask, base, base + 50.0)
    assert SC.masked_soft_ce_np(base, p, mask, w) == pytest.approx(SC.masked_soft_ce_np(changed, p, mask, w))


def test_residual_head_returns_the_constant_when_f_is_zero():
    p, mask = SC.soft_target(_costs(), 0.01)
    w = np.ones(len(p))
    log_prior = SC.constant_prior(p, w)
    probs = SC.softmax(SC.head_logits(log_prior, np.zeros((5, p.shape[1]))))
    expect = np.maximum((p * w[:, None]).sum(axis=0) / w.sum(), SC.PRIOR_FLOOR)
    expect = expect / expect.sum()
    assert np.allclose(probs, expect[None, :].repeat(5, axis=0))


def test_torch_head_starts_as_the_constant_prior():
    torch = pytest.importorskip("torch")
    p, _ = SC.soft_target(_costs(), 0.01)
    log_prior = SC.constant_prior(p, np.ones(len(p)))
    model = SC.make_head(10, 40, p.shape[1], log_prior)
    out = model(torch.zeros(3, 10)).detach().numpy()
    assert np.allclose(out, np.tile(log_prior.astype(np.float32), (3, 1)), atol=1e-6)


def test_no_cap_view_in_fit_or_tuning():
    cap = np.array([5, 6, 7])
    SC.assert_no_cap(cap, fit=np.array([0, 1]), inner=np.array([2, 3]))
    with pytest.raises(ValueError):
        SC.assert_no_cap(cap, fit=np.array([0, 6]))
    with pytest.raises(ValueError):
        SC.assert_no_cap(cap, fit=np.array([0]), inner=np.array([7, 8]))


def test_choose_tau_ties_go_to_the_smallest():
    best, scores = SC.choose_tau([0.03, 0.003, 0.01], lambda t: 1.0 if t != 0.03 else 0.5)
    assert best == 0.03
    best, _ = SC.choose_tau([0.03, 0.003, 0.01], lambda t: 7.0)
    assert best == 0.003
    assert list(scores) == [0.003, 0.01, 0.03]


def test_rejected_pick_scores_as_sah():
    cost = np.array([[10.0, np.inf], [20.0, 30.0]])
    sah = np.array([15.0, 25.0])
    got = SC.scored_cost(cost, sah, np.array([0, 1]), np.array([1, 1]))
    assert got.tolist() == [15.0, 30.0]


# -- flow rules ---------------------------------------------------------------------------

def _flow():
    sys.path.insert(0, str(SCRIPTS))
    import run_flow as RF  # noqa: E402
    return RF


def test_gate_spec_is_model_scored_and_names_the_plan_criteria():
    RF = _flow()
    spec = RF.GATE_SPEC
    assert spec.model_scored is True
    metrics = {c.metric for c in spec.criteria}
    assert {"ratio_vs_sah", "ci_upper", "panel_beaten_fraction"} <= metrics
    assert RF.GATE == RF.B.GATE
    assert "for every mesh measured, at least 8 meshes" in RF.GATE


def test_worst_seed_is_one_real_seeds_complete_row():
    RF = _flow()
    a = {"ratio_vs_sah": 0.9, "ci_upper": 0.99, "panel_beaten_fraction": 0.75, "best_member": "x"}
    b = {"ratio_vs_sah": 0.97, "ci_upper": 0.98, "panel_beaten_fraction": 0.5, "best_member": "y"}
    assert RF.worst_seed_row([a, b]) is b
    assert RF.worst_seed_row([b, a]) is b


def test_an_empty_pin_is_incomplete(tmp_path):
    RF = _flow()
    f = tmp_path / "x.py"
    f.write_text("x = 1")
    with pytest.raises(RF.Incomplete):
        RF.pin_problems({"x": (f, "")})
    assert RF.pin_problems({"x": (f, "0" * 64)}) == ["x"]


def test_measure_with_every_mesh_skipped_is_incomplete(tmp_path, monkeypatch):
    RF = _flow()
    monkeypatch.setattr(RF, "pin_problems", lambda *a, **k: [])
    monkeypatch.setattr(RF.S, "require_binary", lambda *a, **k: "nosp_datagen.exe")

    def absent(mesh):
        raise RF.Incomplete("dataset not on disk")

    monkeypatch.setattr(RF.B, "load_mesh", absent)
    ctx = SimpleNamespace(stage_dir=tmp_path, out={"tool": "x"}, metrics={},
                          p={"parity_views": 1, "mesh_names": [RF.MESHES[0]]})
    with pytest.raises(RF.Incomplete):
        RF.measure_stage().fn(ctx)


def test_gate_spec_asks_for_three_seeds():
    RF = _flow()
    assert RF.GATE_SPEC.min_seeds_full == 3


def test_fit_refuses_a_cap_view():
    RF = _flow()
    data = SimpleNamespace(cap_rows=np.array([3, 4]), sah=np.ones(10), dataset_path="x")
    with pytest.raises(ValueError):
        RF._fit(None, data, np.zeros((10, 10)), np.zeros((10, 4)), np.ones((10, 4), bool), np.array([1, 3]), seed=1,
                prior=True, weighted=True, weight_decay=0.0, out_dir=Path("."), export=None)


def test_score_returns_prediction_provenance(tmp_path, monkeypatch):
    RF = _flow()
    cap = np.array([4, 5, 6])
    data = SimpleNamespace(cap_rows=cap)
    monkeypatch.setattr(RF.B, "load_mesh", lambda mesh: data)

    def fake_score(ctx, mesh, name, picks, rows, onnx):
        views = {int(v): {"cost": 1.0, "sah": 2.0, "degenerate": 0} for v in rows}
        return views, {"onnx": str(onnx), "model_sha256": "abc"}

    monkeypatch.setattr(RF, "score_picks", fake_score)
    train = tmp_path / "train.json"
    train.write_text(json.dumps({"m/1": {"mesh": "m", "seed": 1, "onnx": "a.onnx", "picks": {"gated": [0, 1, 2]}}}))
    ctx = SimpleNamespace(out={"train": str(train)}, stage_dir=tmp_path)
    out = RF.run_score(ctx)
    assert out["prediction_provenance"] == [{"onnx": "a.onnx", "model_sha256": "abc"}]
    assert json.loads(Path(out["arms"]).read_text())["m/1"]["gated_cost"] == [1.0, 1.0, 1.0]


def test_parity_check_reads_float32_rounding():
    RF = _flow()
    ds = np.array([[np.float32(1234.5678), np.inf]], np.float64)
    ok = RF.parity_error([(0, 0, float(np.float32(1234.5678))), (0, 1, 5.0)], ds)
    assert ok["checked"] == 1 and ok["bit_mismatches"] == 0
    bad = RF.parity_error([(0, 0, 1240.0)], ds)
    assert bad["max_rel_error"] > 1e-3
