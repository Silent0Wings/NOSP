"""
Idea 40: the folds, the signals, the tier order and the scoring, on hand-written fixtures. Costs
here only check the logic; nothing reaches a report.
"""
from __future__ import annotations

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

import entrant_confidence as EC  # noqa: E402
import fallback_policy as P  # noqa: E402
import fit_gate as FG  # noqa: E402
import run_flow as RF  # noqa: E402
import selector_core as C  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

FIT = {"precision": 0.97, "confidence": 0.95, "epsilon_flat": 0.005, "retention": 0.97}
FLAT_BVH, GRID, TINY, BVH = range(4)
ALWAYS = {"agree": -math.inf, "margin": 0.0, "dist": math.inf}


def make_poses(directions, radii):
    directions = np.asarray(directions, np.float64)
    directions = directions / np.linalg.norm(directions, axis=1, keepdims=True)
    radii = np.asarray(radii, np.float64)
    return C.Poses(np.arange(len(radii), dtype=np.int64), directions, radii, np.searchsorted(np.unique(radii), radii))


def orbit(directions_per_shell=20, shells=(1.0, 2.0)):
    """Directions on a spiral from the lower cap to the upper one, each traced at every shell."""
    t = np.linspace(-0.95, 0.95, directions_per_shell)
    dirs = np.stack([np.sqrt(1 - t * t) * np.cos(7 * t), t, np.sqrt(1 - t * t) * np.sin(7 * t)], axis=1)
    return make_poses(np.concatenate([dirs] * len(shells)), np.repeat(np.asarray(shells, float), directions_per_shell))


def make_table(costs, *, global_best=None):
    costs = np.asarray(costs, np.float64)
    gb = GRID if global_best is None else global_best
    return C.CostTable(C.ENTRANTS, costs, np.argmin(costs, axis=1).astype(np.int64), C.ENTRANTS[gb], costs[:, gb], 0.5, 4.0, 0, 1.0, 1.2)


def make_index(rows, *, mesh="bunny"):
    """Keys at the origin along x, in order. Winner of a row is its cheapest entrant."""
    costs = np.asarray(rows, np.float64)
    keys = np.zeros((len(costs), C.POSE_DIM))
    keys[:, 0] = np.arange(len(costs))
    return EC.KnnIndex(mesh, keys, costs, costs[:, GRID], np.argmin(costs, axis=1), epsilon_flat=0.005, retention=0.97)


def query(x=0.0, mesh="bunny"):
    pose = np.zeros(C.POSE_DIM, np.float32)
    pose[0] = x
    return EC.PoseQuery(mesh, pose)


def selector_of(choice):
    def selector(batch):
        out = np.zeros((len(batch), len(C.ENTRANTS)), np.float32)
        out[:, choice] = 5.0
        return out
    return selector


# -- folds (plan Stage 3 Item 1) --------------------------------------------------------

@pytest.mark.parametrize("split", ["interleaved", "cap_holdout"])
def test_folds_are_disjoint_and_partition_the_views(split):
    poses = orbit()
    folds = P.three_folds(poses, split, RF.CFG)
    joined = np.concatenate([folds.train, folds.calibration, folds.test])
    assert len(joined) == len(poses.view_ids)
    assert sorted(joined.tolist()) == poses.view_ids.tolist()
    assert all(len(f) for f in (folds.train, folds.calibration, folds.test))


@pytest.mark.parametrize("split", ["interleaved", "cap_holdout"])
def test_no_direction_spans_two_folds(split):
    poses = orbit()
    folds = P.three_folds(poses, split, RF.CFG)
    for a, b in ((folds.train, folds.calibration), (folds.train, folds.test), (folds.calibration, folds.test)):
        assert np.max(poses.directions[a] @ poses.directions[b].T) < C.SAME_DIRECTION_COS


def test_the_test_fold_is_idea_46s_heldout_fold():
    poses = orbit()
    for split in ("interleaved", "cap_holdout"):
        _, heldout = C.split_views(poses, split, **RF.CFG["splits"][split])
        assert np.array_equal(P.three_folds(poses, split, RF.CFG).test, heldout)


def test_the_cap_calibration_fold_is_the_band_below_the_cap():
    poses = orbit()
    folds = P.three_folds(poses, "cap_holdout", RF.CFG)
    y = poses.directions[:, 1]
    assert np.all((y[folds.calibration] > 0.4) & (y[folds.calibration] <= 0.7))
    assert np.all(y[folds.train] <= 0.4) and np.all(y[folds.test] > 0.7)


def test_a_calibration_residue_on_the_heldout_one_raises():
    cfg = {**RF.CFG, "calibration": {**RF.CFG["calibration"], "interleaved": {"residue": 5}}}
    with pytest.raises(ValueError, match="held-out"):
        P.three_folds(orbit(), "interleaved", cfg)


def test_a_direction_in_two_folds_raises():
    # 22 directions per shell: the interleaved residues differ between the shells of one direction,
    # so idea 46's guard refuses the test fold before this idea's own runs.
    with pytest.raises(ValueError, match="held-out direction"):
        P.three_folds(orbit(directions_per_shell=22), "interleaved", RF.CFG)
    poses = orbit(directions_per_shell=4)
    with pytest.raises(ValueError, match="one direction"):
        P._refuse_shared_direction(poses, np.array([0]), np.array([4]), "fixture")


# -- retention and the signals ----------------------------------------------------------

def test_retention_matches_compute_retention_verdict():
    costs = np.array([100.0, 90.0, 70.0, np.inf])
    flat, passes, rho = EC.retention_verdict(costs, 90.0, 2, epsilon_flat=0.005, retention=0.97)
    assert (flat, passes, rho) == (False, True, 1.0)
    flat, passes, rho = EC.retention_verdict(costs, 90.0, 0, epsilon_flat=0.005, retention=0.97)
    assert (flat, passes) == (False, False) and rho == pytest.approx(-0.5)
    assert EC.retention_verdict(costs, 90.0, 3, epsilon_flat=0.005, retention=0.97)[:2] == (False, False)


def test_a_flat_view_passes_within_epsilon_only():
    costs = np.array([100.3, 100.0, 100.8, 100.2])
    assert EC.retention_verdict(costs, 100.2, 0, epsilon_flat=0.005, retention=0.97)[:2] == (True, True)
    assert EC.retention_verdict(costs, 100.2, 2, epsilon_flat=0.005, retention=0.97)[:2] == (True, False)


def test_signals_on_a_hand_computed_index():
    rows = [[50, 100, 300, 400], [50, 100, 300, 400], [100, 80, 300, 400], [100, 100, 40, 400], [100, 100, 40, 400], [100, 100, 40, 400]]
    index = make_index(rows)
    dist, margin, agree = EC.signals(query(0.0), index, 3)
    # neighbours are rows 0, 1, 2: votes flat-bvh 2, grid 1
    assert margin == pytest.approx(1 / 3)
    assert dist == pytest.approx(2.0 / index.median_kth(3))
    # flat-bvh on row 2 costs 100 over a best of 80 and a baseline of 80: flat, and fails
    assert agree == 0.0


def test_the_median_kth_distance_is_leave_one_out():
    index = make_index([[50, 100, 300, 400]] * 5)
    # keys 0..4: the 2nd-neighbour distances are 2, 1, 1, 1, 2, so the median excludes the key itself
    assert index.median_kth(2) == 1.0


def test_a_vote_tie_goes_to_the_nearer_first_voter():
    index = make_index([[100, 50, 300, 400], [50, 100, 300, 400]])
    assert index.vote(index.nearest(query(0.0), 2)[0])[0] == GRID
    assert index.vote(index.nearest(query(1.0), 2)[0])[0] == FLAT_BVH


def test_signals_judge_the_proposed_entrant():
    index = make_index([[50, 100, 300, 400]] * 3)
    assert EC.signals(query(), index, 3)[2] == 1.0
    assert EC.signals(query(), index, 3, proposed=TINY)[2] == pytest.approx((100 - 300) / 50)


def test_knn_indexes_only_the_same_mesh():
    index = make_index([[50, 100, 300, 400]] * 3, mesh="bunny")
    with pytest.raises(ValueError, match="same-mesh"):
        EC.signals(query(mesh="curved_torus"), index, 2)
    with pytest.raises(ValueError, match="same-mesh"):
        P.choose(query(mesh="curved_torus"), selector_of(GRID), index, P.Thresholds(2, ALWAYS, ALWAYS, GRID))


def test_the_index_holds_only_the_training_rows():
    poses = orbit()
    costs = np.full((len(poses.view_ids), 4), 100.0)
    costs[:, GRID] = 90.0
    folds = P.three_folds(poses, "interleaved", RF.CFG)
    index = P.build_index("bunny", poses, make_table(costs), folds.train, GRID, FIT)
    encoded = C.encode_poses(poses)
    assert np.array_equal(index.keys, encoded[folds.train].astype(np.float64))
    distances = np.linalg.norm(index.keys[:, None, :] - encoded[folds.test][None, :, :], axis=2)
    assert distances.min() > 1e-3


def test_a_training_view_with_no_winner_cannot_vote():
    with pytest.raises(ValueError, match="no measured winner"):
        EC.KnnIndex("bunny", np.zeros((1, 4)), np.full((1, 4), np.inf), np.ones(1), np.array([C.NO_WINNER]), epsilon_flat=0.005, retention=0.97)


# -- the policy (plan Stage 3 Item 1) ---------------------------------------------------

NEVER = {"agree": math.inf, "margin": math.inf, "dist": -math.inf}
AGREEING = [[50, 100, 300, 400]] * 3  # the neighbours say flat-bvh, and all three vote for it


def test_tier_order_selector_first():
    choice = P.choose(query(), selector_of(FLAT_BVH), make_index(AGREEING), P.Thresholds(3, ALWAYS, ALWAYS, GRID))
    assert choice == P.Choice(FLAT_BVH, "selector")


def test_tier_order_knn_when_the_selector_tier_rejects():
    choice = P.choose(query(), selector_of(TINY), make_index(AGREEING), P.Thresholds(3, NEVER, ALWAYS, GRID))
    assert choice == P.Choice(FLAT_BVH, "knn")


def test_tier_order_global_best_last():
    choice = P.choose(query(), selector_of(TINY), make_index(AGREEING), P.Thresholds(3, NEVER, NEVER, BVH))
    assert choice == P.Choice(BVH, "global_best")


def test_an_infeasible_tier_never_fires():
    index = make_index(AGREEING)
    assert P.choose(query(), selector_of(FLAT_BVH), index, P.Thresholds(3, None, ALWAYS, GRID)).source == "knn"
    assert P.choose(query(), selector_of(FLAT_BVH), index, P.Thresholds(3, None, None, GRID)) == P.Choice(GRID, "global_best")


def test_the_selector_tier_judges_the_selectors_own_choice():
    index = make_index(AGREEING)
    strict = {"agree": 0.97, "margin": 0.0, "dist": math.inf}
    assert P.choose(query(), selector_of(FLAT_BVH), index, P.Thresholds(3, strict, None, GRID)).source == "selector"
    assert P.choose(query(), selector_of(TINY), index, P.Thresholds(3, strict, None, GRID)).source == "global_best"


def test_a_bad_selector_output_raises():
    with pytest.raises(ValueError, match="logits"):
        P.choose(query(), lambda batch: np.full((1, 4), np.nan), make_index(AGREEING), P.Thresholds(3, ALWAYS, ALWAYS, GRID))


def test_accepts_matches_fit_gates_mask():
    gen = np.random.default_rng(3)
    n = 200
    table = {"plane": np.zeros(n, np.int64), "s_agree": gen.normal(0.5, 0.5, n).astype(np.float32),
             "s_margin": gen.integers(0, 6, n).astype(np.float32) / 5, "s_dist": gen.uniform(0, 3, n).astype(np.float32),
             "flat": np.zeros(n, bool), "passed": np.ones(n, bool)}
    table["s_agree"][:5] = np.nan
    table["s_dist"][5:10] = np.nan
    thr = {"agree": 0.5, "margin": 0.4, "dist": 1.5}
    mask = FG.accept_mask(table, thr)
    mine = [P.accepts((table["s_dist"][i], table["s_margin"][i], table["s_agree"][i]), thr) for i in range(n)]
    assert mine == mask.tolist()
    assert mask.any() and not mask.all()


# -- calibration ------------------------------------------------------------------------

def separable(n_calib_rows=400):
    """Two regions: near the first training views the selector is right, near the others it is wrong."""
    train_dirs = np.array([[1.0, 0, 0]] * 5 + [[-1.0, 0, 0]] * 5) + np.random.default_rng(0).normal(0, 0.01, (10, 3))
    near = np.array([1.0, 0, 0]) + np.random.default_rng(1).normal(0, 0.01, (n_calib_rows, 3))
    far = np.array([-1.0, 0, 0]) + np.random.default_rng(2).normal(0, 0.01, (n_calib_rows, 3))
    poses = make_poses(np.concatenate([train_dirs, near, far]), np.ones(10 + 2 * n_calib_rows))
    costs = np.zeros((len(poses.view_ids), 4))
    costs[:, 2:] = 500.0
    costs[:, GRID] = 100.0
    costs[:, FLAT_BVH] = 50.0  # flat-bvh is right in the first region
    costs[5:10, FLAT_BVH] = 150.0
    costs[10 + n_calib_rows:, FLAT_BVH] = 150.0
    costs[5:10, GRID] = 100.0
    return poses, make_table(costs), np.arange(10), np.arange(10, 10 + 2 * n_calib_rows)


def test_calibration_finds_thresholds_and_they_route_by_region():
    poses, table, train, calib = separable()
    index = P.build_index("bunny", poses, table, train, GRID, FIT)
    signal_table = P.calibration_table("bunny", poses, table, calib, index, 3, GRID, FIT, selector_of(FLAT_BVH))
    assert not signal_table["flat"][:400].any() and signal_table["passed"][:400].all()
    assert not signal_table["passed"][400:].any()
    result = P.fit_tier(signal_table, 3, FIT)
    assert result["feasible"] and result["calib_cp_lower"] >= 0.97
    thresholds = P.Thresholds(3, P.thresholds_of(result), None, GRID)
    choices = P.choose_rows("bunny", poses, calib, selector_of(FLAT_BVH), index, thresholds)
    assert all(c.source == "selector" for c in choices[:400])
    assert all(c.source == "global_best" for c in choices[400:])


def test_an_unreachable_precision_is_infeasible_and_gives_no_thresholds():
    poses, table, train, calib = separable(40)  # too few views for the bound: 99 passes are the minimum
    index = P.build_index("bunny", poses, table, train, GRID, FIT)
    result = P.fit_tier(P.calibration_table("bunny", poses, table, calib, index, 3, GRID, FIT, selector_of(FLAT_BVH)), 3, FIT)
    assert not result["feasible"] and P.thresholds_of(result) is None


def test_calibration_labels_read_only_the_views_own_costs():
    poses, table, train, calib = separable()
    index = P.build_index("bunny", poses, table, train, GRID, FIT)
    first = P.calibration_table("bunny", poses, table, calib, index, 3, GRID, FIT, None)
    costs = table.costs.copy()
    costs[calib[-1], GRID] = 100.0
    costs[calib[0], TINY] = 5.0  # only this view's own label may change
    changed = make_table(costs)
    index2 = P.build_index("bunny", poses, changed, train, GRID, FIT)
    second = P.calibration_table("bunny", poses, changed, calib, index2, 3, GRID, FIT, None)
    assert np.array_equal(first["s_agree"], second["s_agree"]) and np.array_equal(first["s_dist"], second["s_dist"])
    assert first["passed"][0] != second["passed"][0]
    assert np.array_equal(first["passed"][1:], second["passed"][1:])


def test_the_default_entrant_ignores_rows_it_is_not_given():
    costs = np.array([[100.0, 90.0, 300.0, 400.0], [100.0, 90.0, 300.0, 400.0], [10.0, 90.0, 300.0, 400.0]])
    table = make_table(costs)
    assert P.default_entrant(table, np.array([0, 1])) == GRID
    assert P.default_entrant(table, np.arange(3)) == FLAT_BVH


def test_the_default_entrant_must_be_measured_on_every_row():
    costs = np.array([[np.inf, 90.0, 300.0, 400.0], [10.0, np.inf, 300.0, 400.0]])
    assert P.default_entrant(make_table(costs), np.arange(2)) == TINY
    with pytest.raises(ValueError, match="no entrant"):
        P.default_entrant(make_table(np.full((2, 4), np.inf)), np.arange(2))


# -- scoring ----------------------------------------------------------------------------

def scored_fixture():
    poses = make_poses([[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]], [1.0, 1.0, 2.0, 2.0])
    table = make_table([[50, 100, 300, 400], [120, 100, 300, 400], [100, 100, 20, 400], [200, 100, 300, 400]])
    return poses, table, np.arange(4), np.array([50.0, 120.0, 300.0, 200.0])


def test_scoring_is_a_lookup_and_logs_each_source():
    poses, table, rows, selector_costs = scored_fixture()
    choices = [P.Choice(FLAT_BVH, "selector"), P.Choice(GRID, "knn"), P.Choice(TINY, "selector"), P.Choice(GRID, "global_best")]
    out = P.score(choices, poses, table, rows, selector_costs, GRID, FIT)
    assert out["chosen_costs"].tolist() == [50.0, 100.0, 20.0, 100.0]
    assert out["pooled_cost"] == pytest.approx(67.5)
    assert out["ratio_vs_global_best"] == pytest.approx(67.5 / 100.0)
    assert out["ratio_vs_selector"] == pytest.approx(67.5 / 167.5)
    assert {s: out["tiers"][s]["views"] for s in P.SOURCES} == {"selector": 2, "knn": 1, "global_best": 1}
    assert sum(out["tiers"][s]["rate"] for s in P.SOURCES) == pytest.approx(1.0)
    assert out["tiers"]["global_best"]["pooled_selector_only"] == pytest.approx(200.0)


def test_a_choice_with_no_measured_cost_makes_the_pool_nan():
    poses, table, rows, selector_costs = scored_fixture()
    costs = table.costs.copy()
    costs[0, FLAT_BVH] = np.inf
    choices = [P.Choice(FLAT_BVH, "selector")] + [P.Choice(GRID, "global_best")] * 3
    out = P.score(choices, poses, make_table(costs), rows, selector_costs, GRID, FIT)
    assert math.isnan(out["pooled_cost"]) and out["unmeasured_choices"] == 1
    assert RF.GATE_SPEC.evaluate(RF.gate_rows({"interleaved": {"1": out}}, ["interleaved"], [1])).verdict == "FAIL"


# -- the gate ---------------------------------------------------------------------------

def test_gate_declaration_matches_the_plan():
    assert RF.GATE == ("for every seed x split: pooled policy cost / pooled global-best cost on the held-out views <= 0.985, "
                       "and pooled policy cost / pooled selector-only cost <= 1.0")
    assert spec_consistency_errors(RF.GATE_SPEC.to_dict(), RF.GATE) == []
    assert RF.GATE_SPEC.min_units == 6 and RF.GATE_SPEC.quantifier == "every"
    assert {(c.metric, c.op, c.threshold) for c in RF.GATE_SPEC.criteria} == {("ratio_vs_global_best", "<=", 0.985), ("ratio_vs_selector", "<=", 1.0)}


def gate_results(global_best=0.97, selector=0.999):
    unit = {"ratio_vs_global_best": global_best, "ratio_vs_selector": selector}
    return {split: {str(seed): dict(unit) for seed in (1337, 7, 42)} for split in ("interleaved", "cap_holdout")}


@pytest.mark.parametrize("global_best,selector,verdict", [(0.97, 0.999, "PASS"), (0.985, 1.0, "PASS"), (0.99, 0.999, "FAIL"), (0.97, 1.001, "FAIL"), (math.nan, 0.999, "FAIL")])
def test_gate_on_rows(global_best, selector, verdict):
    rows = RF.gate_rows(gate_results(global_best, selector), RF.SPLITS, [1337, 7, 42])
    assert RF.GATE_SPEC.evaluate(rows, expected=6).verdict == verdict


def test_gate_fails_when_one_unit_fails():
    results = gate_results()
    results["cap_holdout"]["42"]["ratio_vs_selector"] = 1.01
    result = RF.GATE_SPEC.evaluate(RF.gate_rows(results, RF.SPLITS, [1337, 7, 42]), expected=6)
    assert result.verdict == "FAIL" and result.passed == 5


def test_gate_with_too_few_units_cannot_pass():
    assert RF.GATE_SPEC.evaluate(RF.gate_rows(gate_results(), ["interleaved"], [1337]), expected=6).verdict != "PASS"


# -- the flow's declarations ------------------------------------------------------------

def test_config_is_what_the_flow_declares():
    cfg = json.loads(RF.CONFIG.read_text(encoding="utf-8"))
    assert set(cfg["splits"]) == set(cfg["calibration"]) == {"interleaved", "cap_holdout"}
    assert cfg["selector_arm"] == "ce"
    assert cfg["knn"]["k"] == 5
    assert (FIT["precision"], FIT["confidence"], FIT["epsilon_flat"], FIT["retention"]) == (
        FG.DEFAULT_PRECISION, FG.DEFAULT_CONFIDENCE, FG.DEFAULT_EPS_FLAT, FG.DEFAULT_RETENTION) == tuple(
        cfg["calibration_fit"][k] for k in ("precision", "confidence", "epsilon_flat", "retention"))
    params = RF.PIPE.params
    assert params.full["views"] == 1000 and params.common["shells"].count(",") == 5
    assert params.common["seeds"] == [1337, 7, 42]
    assert params.quick["views"] % cfg["splits"]["interleaved"]["modulus"] == 0


def test_every_pinned_file_is_hashed_into_the_params():
    pins = RF.PIPE.params.common["pinned_sha256"]
    assert set(pins) == set(P.PINNED)
    assert "playground/46_per_view_selection_regret_loss/scripts/selector_core.py" in pins
    assert all(len(sha) == 64 for sha in pins.values())


def test_this_idea_finds_its_own_run_flow():
    assert Path(RF.__file__).resolve() == IDEA / "scripts" / "run_flow.py"


def test_a_mesh_that_cannot_be_measured_is_reported_not_raised(tmp_path):
    ctx = SimpleNamespace(p={"other_meshes": ["elongated_diagonal"], "seeds": [1]}, stage_dir=tmp_path,
                          out={"thresholds": str(tmp_path / "thresholds.json")}, metrics={})
    (tmp_path / "thresholds.json").write_text("{}", encoding="utf-8")
    original = RF.CFG["other_meshes"]["elongated_diagonal"]
    RF.CFG["other_meshes"]["elongated_diagonal"] = "does/not/exist.obj"
    try:
        pytest.importorskip("onnxruntime")
        RF.other_meshes_stage().fn(ctx)
    finally:
        RF.CFG["other_meshes"]["elongated_diagonal"] = original
    report = json.loads((tmp_path / "other_meshes.json").read_text(encoding="utf-8"))
    assert report["measured"] == [] and "not found" in report["unmeasured"]["elongated_diagonal"]
    assert ctx.metrics["other_meshes_measured"] == 0.0
