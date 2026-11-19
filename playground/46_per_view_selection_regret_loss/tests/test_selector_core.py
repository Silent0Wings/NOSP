"""
Idea 46: the losses, the sidecar reader, the folds and the scoring, on hand-written fixture
sidecars. Costs here only check the logic; nothing reaches a report.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as RF  # noqa: E402
import selector_core as C  # noqa: E402
import train_selector as TR  # noqa: E402
from dataset_preprocessor import CAP_DEFAULT  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402
from nosp_struct_schema import (ENTRANT_COUNT, ENTRANT_NAMES, GRID_VARIANT_COUNT, STATUS_NOT_APPLICABLE,  # noqa: E402
                                STATUS_OK, VIEW_DTYPE, write_nospstruct)
from pipeline import GateFailed  # noqa: E402

torch = pytest.importorskip("torch")
FLAT, GRID, TINY, BVH = range(4)
ENTRANT_IDS = [ENTRANT_NAMES.index(n) for n in C.ENTRANTS]


def write_sidecar(path: Path, costs, *, status=None, winners=None, ci=1.2) -> Path:
    """Per-view composite of C.ENTRANTS; every other entrant is NotApplicable."""
    costs = np.asarray(costs, np.float64)
    views = np.zeros(len(costs), VIEW_DTYPE)
    views["viewIndex"] = np.arange(len(costs))
    views["costs"]["status"] = STATUS_NOT_APPLICABLE
    views["gridVariants"]["status"] = STATUS_NOT_APPLICABLE
    for i, eid in enumerate(ENTRANT_IDS):
        views["costs"]["composite"][:, eid] = costs[:, i]
        views["costs"]["status"][:, eid] = STATUS_OK if status is None else np.asarray(status)[:, i]
    views["winner"] = [ENTRANT_IDS[int(w)] for w in np.argmin(costs, axis=1)] if winners is None else winners
    entrants = [{"id": e, "status": STATUS_OK, "name": ENTRANT_NAMES[e], "config": "", "reason": ""} for e in range(ENTRANT_COUNT)]
    write_nospstruct(path, {"rays_per_view": 16, "triangle_count": 4, "intersection_cost": ci}, entrants,
                     [1.0] * GRID_VARIANT_COUNT, views)
    return path


def write_poses(path: Path, directions, radii) -> Path:
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write("# poses fixture\n")
        w = csv.writer(f)
        w.writerow("index px py pz tx ty tz ux uy uz fovy azimuth_deg elevation_deg radius".split())
        for i, (d, r) in enumerate(zip(directions, radii)):
            d = np.asarray(d, float) / np.linalg.norm(d)
            w.writerow([i, *(d * r + [1.0, 2.0, 3.0]), 1.0, 2.0, 3.0, 0, 1, 0, 45, 0, 0, r])
    return path


def orbit(directions_per_shell=10, shells=(1.0, 2.0)):
    """Directions on a spiral, the upper ones past the cap, each traced at every shell."""
    t = np.linspace(-0.95, 0.95, directions_per_shell)
    dirs = np.stack([np.sqrt(1 - t * t) * np.cos(7 * t), t, np.sqrt(1 - t * t) * np.sin(7 * t)], axis=1)
    return np.concatenate([dirs] * len(shells)), np.repeat(np.asarray(shells, float), directions_per_shell)


@pytest.fixture
def poses(tmp_path):
    return C.read_poses(write_poses(tmp_path / "poses.csv", *orbit()))


def logits_for(choice, n=4):
    """A selector all but certain of `choice`."""
    out = torch.zeros(1, n)
    out[0, choice] = 50.0
    return out


# -- the plan's three loss checks (Stage 3 Item 1) --------------------------------------

def test_regret_is_zero_at_the_best_entrant():
    costs = torch.tensor([[100.0, 90.0, 200.0, 300.0]], dtype=torch.float64)
    assert C.regret_loss(logits_for(GRID), costs).item() == pytest.approx(0.0, abs=1e-12)


def test_regret_is_the_relative_extra_cost():
    costs = torch.tensor([[100.0, 80.0, 200.0, 300.0]], dtype=torch.float64)
    assert C.regret_loss(logits_for(FLAT), costs).item() == pytest.approx(0.25, abs=1e-6)
    # Uniform p over four entrants: (0.25 + 0 + 1.5 + 2.75) / 4
    assert C.regret_loss(torch.zeros(1, 4), costs).item() == pytest.approx(1.125, abs=1e-6)


def test_a_near_tie_costs_less_than_a_large_miss():
    costs = torch.tensor([[100.0, 100.5, 400.0, 500.0]], dtype=torch.float64)
    near, miss = C.regret_loss(logits_for(GRID), costs), C.regret_loss(logits_for(TINY), costs)
    assert 0.0 < near.item() < miss.item()
    winner = torch.tensor([FLAT])
    # Cross-entropy cannot tell these two apart, which is why the regret arm exists.
    assert C.ce_loss(logits_for(GRID), winner).item() == pytest.approx(C.ce_loss(logits_for(TINY), winner).item())


def test_non_ok_entrants_are_masked():
    costs = torch.tensor([[math.inf, 100.0, 300.0, math.inf]], dtype=torch.float64)
    logits = logits_for(FLAT).requires_grad_()  # all its belief on the entrant with no cost
    loss = C.regret_loss(logits, costs)
    assert loss.item() == pytest.approx(1.0, abs=1e-6)  # the two measured ones split evenly: (0 + 2) / 2
    loss.backward()
    assert torch.isfinite(logits.grad).all()
    assert logits.grad[0, FLAT] == 0.0 and logits.grad[0, BVH] == 0.0
    # A non-positive cost cannot anchor a ratio, so it masks too.
    zero = torch.tensor([[0.0, 100.0, 300.0, math.inf]], dtype=torch.float64)
    assert C.regret_loss(logits_for(GRID), zero).item() == pytest.approx(0.0, abs=1e-12)


def test_a_view_with_no_measured_entrant_leaves_the_mean():
    inf = math.inf
    costs = torch.tensor([[inf, inf, inf, inf], [100.0, 200.0, inf, inf]], dtype=torch.float64)
    logits = torch.zeros(2, 4, requires_grad=True)
    loss = C.regret_loss(logits, costs)
    assert loss.item() == pytest.approx(0.5, abs=1e-6)  # view 1 alone, p = (0.5, 0.5)
    loss.backward()
    assert torch.isfinite(logits.grad).all()
    with pytest.raises(ValueError):
        C.regret_loss(torch.zeros(1, 4), torch.full((1, 4), inf))
    assert C.ce_loss(torch.zeros(2, 4), torch.tensor([C.NO_WINNER, FLAT])).item() == pytest.approx(math.log(4), abs=1e-6)


# -- readers ----------------------------------------------------------------------------

def test_read_poses_direction_radius_and_shells(tmp_path):
    p = C.read_poses(write_poses(tmp_path / "p.csv", [[0, 2, 0], [1, 0, 0], [0, 0, 1]], [1.0, 4.0, 1.0]))
    assert np.allclose(p.directions[0], [0, 1, 0]) and np.allclose(p.radii, [1, 4, 1])
    assert p.shells.tolist() == [0, 1, 0]
    enc = C.encode_poses(p)
    assert enc.shape == (3, C.POSE_DIM) and enc.dtype == np.float32
    assert enc[1, 3] == pytest.approx(math.log(4.0))


def test_read_cost_table(tmp_path):
    side = write_sidecar(tmp_path / "s.nospstruct", [[10, 20, 30, 40], [20, 10, 30, 40], [30, 20, 10, 40]])
    t = C.read_cost_table(side)
    assert t.entrants == C.ENTRANTS and t.winner.tolist() == [FLAT, GRID, TINY]
    assert t.costs.shape == (3, 4) and t.wins_outside_entrants == 0
    assert t.traversal_cost == pytest.approx(1.0) and t.intersection_cost == pytest.approx(1.2)
    # Means: flat 20, grid 16.67, tiny 23.33, bvh 40.
    assert t.global_best == "uniform-grid" and t.global_best_costs.tolist() == [20, 10, 20]
    assert t.view_dependence_index == pytest.approx(2 / 3)


def test_read_cost_table_marks_non_ok_as_inf_and_falls_back_to_the_cheapest(tmp_path):
    status = [[STATUS_OK, STATUS_OK, STATUS_NOT_APPLICABLE, STATUS_OK]] * 2
    side = write_sidecar(tmp_path / "s.nospstruct", [[10, 10, 5, 40], [9, 10, 5, 40]], status=status,
                         winners=[ENTRANT_NAMES.index("uniform-grid"), ENTRANT_NAMES.index("tinybvh")])
    t = C.read_cost_table(side)
    assert np.isinf(t.costs[:, TINY]).all()
    assert t.winner[0] == GRID  # a tie: the tool's choice stands
    assert t.winner[1] == FLAT  # the sidecar's winner is not Ok here, so the cheapest Ok one


def test_read_cost_table_counts_wins_outside_entrants(tmp_path):
    side = write_sidecar(tmp_path / "s.nospstruct", [[10, 20, 30, 40], [20, 10, 30, 40]],
                         winners=[ENTRANT_NAMES.index("rtree"), ENTRANT_NAMES.index("uniform-grid")])
    t = C.read_cost_table(side)
    assert t.wins_outside_entrants == 1 and t.winner.tolist() == [FLAT, GRID]


def test_read_cost_table_refuses_an_ok_row_with_no_positive_cost(tmp_path):
    side = write_sidecar(tmp_path / "s.nospstruct", [[0, 20, 30, 40], [20, 10, 30, 40]])
    with pytest.raises(ValueError, match="non-positive"):
        C.read_cost_table(side)


def test_read_cost_table_refuses_a_sidecar_with_no_global_best(tmp_path):
    status = [[STATUS_OK, STATUS_NOT_APPLICABLE, STATUS_NOT_APPLICABLE, STATUS_NOT_APPLICABLE],
              [STATUS_NOT_APPLICABLE, STATUS_OK, STATUS_NOT_APPLICABLE, STATUS_NOT_APPLICABLE]]
    side = write_sidecar(tmp_path / "s.nospstruct", [[10, 20, 30, 40], [20, 10, 30, 40]], status=status)
    with pytest.raises(ValueError, match="global best"):
        C.read_cost_table(side)


# -- folds ------------------------------------------------------------------------------

def test_interleaved_partitions_and_keeps_directions_apart(poses):
    train, heldout = C.split_views(poses, "interleaved")
    assert heldout.tolist() == [0, 5, 10, 15]
    assert sorted(train.tolist() + heldout.tolist()) == list(range(20))


def test_cap_holdout_is_the_repositorys_rule(poses):
    train, heldout = C.split_views(poses, "cap_holdout")
    assert np.all(poses.directions[heldout, 1] > CAP_DEFAULT)
    assert np.all(poses.directions[train, 1] <= CAP_DEFAULT)
    assert RF.CFG["splits"]["cap_holdout"]["min_direction_y"] == CAP_DEFAULT


def test_a_direction_spanning_both_folds_raises(tmp_path):
    p = C.read_poses(write_poses(tmp_path / "p.csv", *orbit(directions_per_shell=7)))  # 7 % 5 != 0
    with pytest.raises(ValueError, match="also in the training fold"):
        C.split_views(p, "interleaved")


def test_held_out_views_cover_every_shell(tmp_path):
    p = C.read_poses(write_poses(tmp_path / "p.csv", *orbit(directions_per_shell=30, shells=(1, 2, 3, 4, 5, 6))))
    _, heldout = C.split_views(p, "interleaved", modulus=RF.CFG["splits"]["interleaved"]["modulus"])
    assert np.bincount(p.shells[heldout]).tolist() == [6] * 6


def test_an_unknown_or_empty_split_raises(poses):
    with pytest.raises(ValueError):
        C.split_views(poses, "nope")
    with pytest.raises(ValueError, match="held out"):
        C.split_views(poses, "cap_holdout", min_direction_y=2.0)


# -- scoring ----------------------------------------------------------------------------

@pytest.fixture
def scored_world(tmp_path):
    p = C.read_poses(write_poses(tmp_path / "p.csv", [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]], [1.0, 1.0, 2.0, 2.0]))
    side = write_sidecar(tmp_path / "s.nospstruct", [[10, 20, 30, 40], [40, 20, 10, 30], [20, 10, 30, 40], [40, 8, 20, 30]])
    return p, C.read_cost_table(side)


def test_evaluate_looks_up_the_choice(scored_world):
    p, t = scored_world
    picks = np.array([GRID, TINY, GRID, FLAT])  # costs 20, 10, 10, 40
    out = C.evaluate(lambda x: np.eye(4)[picks[: len(x)]], p, t)
    assert out["chosen_costs"].tolist() == [20, 10, 10, 40]
    assert out["pooled_cost"] == pytest.approx(20.0)
    assert out["pooled_oracle"] == pytest.approx((10 + 10 + 10 + 8) / 4)
    assert t.global_best == "uniform-grid"
    assert out["pooled_global_best"] == pytest.approx((20 + 20 + 10 + 8) / 4)
    assert out["ratio_vs_global_best"] == pytest.approx(20.0 / 14.5)
    assert out["winner_accuracy"] == pytest.approx(0.5)
    assert out["mean_relative_regret"] == pytest.approx((2 + 1 + 1 + 5) / 4 - 1)
    assert out["choice_share"]["uniform-grid"] == pytest.approx(0.5)
    assert out["unmeasured_choices"] == 0


def test_evaluate_on_rows_and_per_shell(scored_world):
    p, t = scored_world
    out = C.evaluate(lambda x: np.tile([0, 1, 0, 0], (len(x), 1)), p, t, np.array([0, 2]))
    assert out["views"] == 2 and out["pooled_cost"] == pytest.approx(15.0)
    assert out["ratio_vs_global_best"] == pytest.approx(1.0)  # always the global best
    assert sorted(out["per_shell"]) == ["0", "1"]
    assert out["per_shell"]["0"]["views"] == 1 and out["per_shell"]["0"]["pooled_cost"] == pytest.approx(20.0)
    assert out["per_shell"]["1"]["pooled_oracle"] == pytest.approx(10.0)


def test_evaluate_a_choice_with_no_measured_cost_is_nan_and_fails_the_gate(tmp_path):
    p = C.read_poses(write_poses(tmp_path / "p.csv", [[1, 0, 0], [0, 1, 0]], [1.0, 1.0]))
    status = [[STATUS_NOT_APPLICABLE, STATUS_OK, STATUS_OK, STATUS_OK], [STATUS_OK, STATUS_OK, STATUS_OK, STATUS_OK]]
    t = C.read_cost_table(write_sidecar(tmp_path / "s.nospstruct", [[10, 20, 30, 40], [40, 20, 10, 30]], status=status))
    out = C.evaluate(lambda x: np.tile([1, 0, 0, 0], (len(x), 1)), p, t)  # flat, not Ok on view 0
    assert out["unmeasured_choices"] == 1
    assert math.isnan(out["pooled_cost"]) and math.isnan(out["ratio_vs_global_best"])
    assert math.isnan(out["mean_relative_regret"])
    rows = RF.gate_rows({"s": {"1": {"regret": out, "ce": out}}}, ["s"], [1])
    assert RF.GATE_SPEC.evaluate(rows, expected=1).verdict == "FAIL"


def test_evaluate_refuses_bad_logits_and_mismatched_tables(scored_world, tmp_path):
    p, t = scored_world
    with pytest.raises(ValueError):
        C.evaluate(lambda x: np.zeros((len(x), 3)), p, t)
    with pytest.raises(ValueError):
        C.evaluate(lambda x: np.full((len(x), 4), np.nan), p, t)
    other = C.read_poses(write_poses(tmp_path / "o.csv", [[1, 0, 0]], [1.0]))
    with pytest.raises(ValueError, match="poses"):
        C.evaluate(lambda x: np.zeros((len(x), 4)), other, t)


def test_fold_baselines_are_measured_means(scored_world):
    _, t = scored_world
    fold = RF.fold_baselines(t, np.array([0, 1]), np.array([2, 3]))
    assert fold["train_views"] == 2 and fold["heldout_views"] == 2
    assert fold["train_best"] == "uniform-grid"  # train means: flat 25, grid 20, tiny 20, bvh 35; a tie keeps the first
    assert fold["heldout_constants"]["uniform-grid"] == pytest.approx(9.0)
    assert fold["heldout_oracle"] == pytest.approx(9.0)
    assert fold["heldout_global_best"] == pytest.approx(9.0)


# -- gate -------------------------------------------------------------------------------

def test_gate_declaration_matches_the_plan():
    spec = RF.GATE_SPEC
    assert spec_consistency_errors(spec.to_dict(), RF.GATE) == []
    assert spec.quantifier == "every" and spec.unit == "seed x split" and spec.min_units == 6
    assert {(c.metric, c.op, c.threshold) for c in spec.criteria} == {("ratio_vs_global_best", "<=", 0.985), ("ratio_vs_ce", "<=", 1.0)}
    assert "<= 0.985" in RF.GATE and "<= 1.0" in RF.GATE
    assert RF.CFG["precheck_min_view_dependence"] == 0.05
    assert spec.model_scored and spec.baseline_nested


def _arm(cost, global_best):
    return {"pooled_cost": cost, "ratio_vs_global_best": cost / global_best}


def _results(regret, ce, global_best=100.0):
    return {s: {str(seed): {"regret": _arm(regret, global_best), "ce": _arm(ce, global_best)} for seed in (1337, 7, 42)}
            for s in RF.SPLITS}


@pytest.mark.parametrize("regret,ce,verdict", [
    (98.0, 99.0, "PASS"),    # beats both
    (98.5, 98.5, "PASS"),    # exactly at both thresholds
    (98.6, 99.0, "FAIL"),    # short of the global-best threshold
    (98.0, 97.0, "FAIL"),    # worse than the CE arm
])
def test_gate_on_rows(regret, ce, verdict):
    rows = RF.gate_rows(_results(regret, ce), RF.SPLITS, [1337, 7, 42])
    assert len(rows) == 6
    assert RF.GATE_SPEC.evaluate(rows).verdict == verdict


def test_gate_fails_when_one_unit_fails():
    results = _results(98.0, 99.0)
    results["cap_holdout"]["7"]["regret"] = _arm(99.5, 100.0)
    result = RF.GATE_SPEC.evaluate(RF.gate_rows(results, RF.SPLITS, [1337, 7, 42]))
    assert result.verdict == "FAIL" and result.failing_units == ("cap_holdout/7",)


def test_gate_with_too_few_units_cannot_pass():
    rows = RF.gate_rows(_results(98.0, 99.0), RF.SPLITS, [1337, 7])
    assert RF.GATE_SPEC.evaluate(rows).verdict == "FAIL"


# -- pre-check --------------------------------------------------------------------------

def _precheck(tmp_path, costs, *, stops=True, ci=1.2):
    directions = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]][: len(costs)]
    ctx = SimpleNamespace(idea=IDEA, mode="full" if stops else "quick", p={"precheck_stops": stops}, metrics={}, stage_dir=tmp_path,
                          out={"poses": str(write_poses(tmp_path / "p.csv", directions, [1.0] * len(costs))),
                               "sidecar": str(write_sidecar(tmp_path / "s.nospstruct", costs, ci=ci))})
    return ctx, RF.precheck_stage().fn


ONE_WINNER = [[20, 10, 30, 40]] * 4                                         # index 0
TWO_WINNERS = [[20, 10, 30, 40], [10, 20, 30, 40], [20, 10, 30, 40], [20, 10, 30, 40]]  # index 0.25


def test_precheck_stops_a_full_run_with_nothing_to_learn(tmp_path):
    ctx, fn = _precheck(tmp_path, ONE_WINNER)
    with pytest.raises(GateFailed) as caught:
        fn(ctx)
    assert "nothing to learn" in caught.value.detail and RF.PROVISIONAL in caught.value.detail
    assert caught.value.key_metrics["view_dependence_index"] == 0.0


def test_precheck_lets_a_quick_run_through_and_reports_the_index(tmp_path):
    ctx, fn = _precheck(tmp_path, ONE_WINNER, stops=False)
    assert fn(ctx)["global_best"] == "uniform-grid"
    assert ctx.metrics["view_dependence_index"] == 0.0
    assert (tmp_path / "precheck.md").is_file()


def test_precheck_opens_the_selector_above_the_threshold(tmp_path):
    ctx, fn = _precheck(tmp_path, TWO_WINNERS)
    assert fn(ctx)["global_best"] == "uniform-grid"
    assert ctx.metrics["view_dependence_index"] == 0.25


def test_precheck_refuses_other_cost_weights(tmp_path):
    ctx, fn = _precheck(tmp_path, TWO_WINNERS, ci=2.0)
    with pytest.raises(RF.fc.StepFailed, match="Ci"):
        fn(ctx)


# -- training and export ----------------------------------------------------------------

@pytest.fixture
def learnable(tmp_path):
    """Upper directions: flat is far cheaper. Lower: the grid is. A selector can learn this."""
    dirs, radii = orbit(directions_per_shell=40, shells=(1.0, 2.0))
    costs = np.where(dirs[:, 1:2] > 0, [[100.0, 300.0, 400.0, 500.0]], [[300.0, 100.0, 400.0, 500.0]])
    poses = C.read_poses(write_poses(tmp_path / "p.csv", dirs, radii))
    side = write_sidecar(tmp_path / "s.nospstruct", costs)
    return poses, C.read_cost_table(side), side


@pytest.mark.parametrize("arm", TR.ARMS)
def test_a_trained_arm_learns_and_its_onnx_matches_the_model(learnable, tmp_path, arm):
    pytest.importorskip("onnxruntime")
    poses, table, side = learnable
    encoded = C.encode_poses(poses)
    train = np.arange(len(encoded))
    info = TR.train_arm(arm, encoded, table, train, seed=1337, epochs=60, cfg=RF.CFG, out_dir=tmp_path / arm, sidecar=side)
    assert info["final_train_loss"] < info["first_train_loss"]

    selector = C.OnnxSelector(Path(info["onnx"]))
    assert RF.po.train_dataset_sha(Path(info["onnx"])) == RF.po.sha256_file(side)
    out = C.evaluate(selector, poses, table)
    assert out["ratio_vs_global_best"] < 0.9  # the constant baseline pays 300 on half the views
    assert out["winner_accuracy"] > 0.9

    model = C.StructureSelector(float(encoded[:, 3].mean()), float(encoded[:, 3].std()), hidden=RF.CFG["model"]["hidden"])
    model.load_state_dict(torch.load(Path(info["onnx"]).with_name("selector.pt")))
    model.eval()
    with torch.no_grad():
        np.testing.assert_allclose(selector(encoded), model(torch.from_numpy(encoded)).numpy(), atol=1e-5)
    assert C.single_pose_latency_us(selector, encoded, repeats=3) > 0.0


def test_arms_share_their_start_and_a_seed_repeats(learnable, tmp_path):
    poses, table, side = learnable
    encoded = C.encode_poses(poses)
    train = np.arange(len(encoded))

    def weights(arm, name, epochs=0):
        info = TR.train_arm(arm, encoded, table, train, seed=7, epochs=epochs, cfg=RF.CFG, out_dir=tmp_path / name, sidecar=side)
        return torch.load(Path(info["onnx"]).with_name("selector.pt"))

    ce, regret = weights("ce", "a"), weights("regret", "b")
    assert all(torch.equal(ce[k], regret[k]) for k in ce)
    once, twice = weights("regret", "c", 2), weights("regret", "d", 2)
    assert all(torch.equal(once[k], twice[k]) for k in once)
    assert not all(torch.equal(once[k], ce[k]) for k in once)


def test_an_unknown_arm_raises(learnable, tmp_path):
    poses, table, side = learnable
    with pytest.raises(ValueError, match="unknown arm"):
        TR.train_arm("mse", C.encode_poses(poses), table, np.arange(4), seed=1, epochs=1, cfg=RF.CFG, out_dir=tmp_path, sidecar=side)


def test_config_is_what_the_flow_declares():
    cfg = json.loads(RF.CONFIG.read_text(encoding="utf-8"))
    assert tuple(cfg["arms"]) == TR.ARMS
    assert set(cfg["splits"]) == {"interleaved", "cap_holdout"}
    assert RF.PIPE.params.full["views"] == 1000 and RF.PIPE.params.common["shells"].count(",") == 5
    assert RF.PIPE.params.common["seeds"] == [1337, 7, 42]
    assert RF.PIPE.params.quick["views"] % cfg["splits"]["interleaved"]["modulus"] == 0
