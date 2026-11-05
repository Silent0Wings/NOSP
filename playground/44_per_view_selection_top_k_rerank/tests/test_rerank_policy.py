"""
Idea 44: the folds, the charge, the arms, the tuning and the gate, on hand-written fixtures. Costs
here only check the logic; nothing reaches a report.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import rerank_policy as P  # noqa: E402
import run_flow as RF  # noqa: E402
import selector_core as C  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402
from nosp_struct_schema import ENTRANT_COUNT, ENTRANT_NAMES, GRID_VARIANT_COUNT, VIEW_DTYPE, write_nospstruct  # noqa: E402

FLAT_BVH, GRID, TINY, BVH = range(4)
ANY = math.inf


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


def make_table(costs, *, global_best=GRID):
    costs = np.asarray(costs, np.float64)
    return C.CostTable(C.ENTRANTS, costs, np.argmin(costs, axis=1).astype(np.int64), C.ENTRANTS[global_best], costs[:, global_best], 0.5, 4.0, 0, 1.0, 1.2)


def fixture():
    """Three views. Top-1 is flat-bvh, then grid, then tiny. Logit margins are 2, 1, 3."""
    logits = np.array([[5.0, 3.0, 1.0, 0.0], [4.0, 3.0, 2.0, 0.0], [6.0, 3.0, 2.5, 0.0]])
    full = np.array([[100.0, 90.0, 80.0, 500.0], [200.0, 150.0, 120.0, 500.0], [50.0, 40.0, 60.0, 500.0]])
    low = np.array([[3.0, 2.0, 1.0, 9.0], [5.0, 4.0, 6.0, 9.0], [1.0, 2.0, 0.5, 9.0]])
    order, margins = P.rank_entrants(logits)
    return order, margins, full, low


# -- the ranking ------------------------------------------------------------------------

def test_the_ranking_starts_at_idea_46s_choice_and_keeps_tied_logits_in_order():
    order, margins = P.rank_entrants(np.array([[1.0, 3.0, 3.0, 0.0], [2.0, 1.0, 0.0, -1.0]]))
    assert order.tolist() == [[1, 2, 0, 3], [0, 1, 2, 3]]
    assert margins.tolist() == [0.0, 1.0]
    assert order[:, 0].tolist() == np.argmax(np.array([[1.0, 3.0, 3.0, 0.0], [2.0, 1.0, 0.0, -1.0]]), axis=1).tolist()


@pytest.mark.parametrize("bad", [np.full((2, 4), np.nan), np.zeros(4), np.zeros((2, 1))])
def test_a_bad_selector_output_raises(bad):
    with pytest.raises(ValueError, match="logits"):
        P.rank_entrants(bad)


# -- the charge and the arms (plan Stage 3 Item 1) -----------------------------------------

def test_the_charge_is_applied_for_every_reranked_view():
    order, margins, full, low = fixture()
    done = P.rerank(P.RerankConfig(2, ANY, 1), order, margins, full, low)
    assert done["fired"].tolist() == [True, True, True]
    assert done["charges"].tolist() == [3.0 + 2.0, 5.0 + 4.0, 1.0 + 2.0]
    assert done["choices"].tolist() == [GRID, GRID, FLAT_BVH]  # the lowest low-ray composite among the top two
    assert done["net"].tolist() == [90.0 + 5.0, 150.0 + 9.0, 50.0 + 3.0]


def test_k_charges_every_candidate_and_only_the_candidates():
    order, margins, full, low = fixture()
    done = P.rerank(P.RerankConfig(3, ANY, 1), order, margins, full, low)
    assert done["charges"].tolist() == [6.0, 15.0, 3.5]
    assert done["choices"].tolist() == [TINY, GRID, TINY]


def test_a_view_that_does_not_fire_costs_what_top_1_costs():
    order, margins, full, low = fixture()
    done = P.rerank(P.RerankConfig(2, 1.5, 1), order, margins, full, low)
    assert done["fired"].tolist() == [False, True, False]
    assert done["charges"].tolist() == [0.0, 9.0, 0.0]
    assert done["net"].tolist() == [100.0, 159.0, 50.0]


def test_k_1_equals_the_top_1_selector():
    order, margins, full, low = fixture()
    done = P.rerank(P.RerankConfig(1, ANY, 1), order, margins, full, low)
    assert not done["fired"].any() and not done["charges"].any()
    assert done["choices"].tolist() == order[:, 0].tolist()
    assert done["net"].tolist() == full[np.arange(3), order[:, 0]].tolist()


def test_k_1_matches_idea_46s_evaluate_through_the_score():
    poses = make_poses([[1, 0, 0], [0, 1, 0], [0, 0, 1]], [1.0, 1.0, 2.0])
    order, margins, full, low = fixture()
    logits = np.array([[5.0, 3.0, 1.0, 0.0], [4.0, 3.0, 2.0, 0.0], [6.0, 3.0, 2.5, 0.0]], np.float32)
    table = make_table(full)
    only = C.evaluate(lambda batch: logits[:len(batch)], poses, table)
    scored = P.score(P.RerankConfig(1, ANY, 1), order, margins, poses, table, np.arange(3), low)
    assert scored["pooled_net"] == only["pooled_cost"] == scored["pooled_top1"]
    assert scored["net_ratio_vs_top1"] == 1.0 and scored["reranked_views"] == 0
    assert scored["net_ratio_vs_global_best"] == only["ratio_vs_global_best"]


def test_every_n_counts_positions_in_the_row_list():
    margins = np.ones(8)
    assert np.flatnonzero(P.fires(P.RerankConfig(2, ANY, 4), margins)).tolist() == [0, 4]
    assert P.fires(P.RerankConfig(2, ANY, 1), margins).all()
    assert np.flatnonzero(P.fires(P.RerankConfig(2, 0.5, 4), margins)).tolist() == []


def test_a_margin_exactly_at_the_threshold_does_not_fire():
    assert P.fires(P.RerankConfig(2, 1.0, 1), np.array([0.5, 1.0, 1.5])).tolist() == [True, False, False]


def test_the_estimate_alone_makes_the_choice():
    order, margins, full, low = fixture()
    worse = full.copy()
    worse[0, GRID] = 10_000.0  # the estimate says grid; full-ray costs must not overrule it
    assert P.rerank(P.RerankConfig(2, ANY, 1), order, margins, worse, low)["choices"][0] == GRID


def test_a_tied_estimate_keeps_the_selectors_rank():
    order, margins, full, low = fixture()
    tied = low.copy()
    tied[0, :2] = 7.0
    assert P.rerank(P.RerankConfig(2, ANY, 1), order, margins, full, tied)["choices"][0] == order[0, 0]


def test_a_candidate_with_no_measured_estimate_makes_the_pool_nan():
    poses = make_poses([[1, 0, 0], [0, 1, 0], [0, 0, 1]], [1.0, 1.0, 2.0])
    order, margins, full, low = fixture()
    low = low.copy()
    low[1, GRID] = np.inf
    scored = P.score(P.RerankConfig(2, ANY, 1), order, margins, poses, make_table(full), np.arange(3), low)
    assert math.isnan(scored["pooled_net"]) and scored["unmeasured_charges"] == 1
    assert RF.GATE_SPEC.evaluate(RF.gate_rows({"interleaved": {"1": scored}}, ["interleaved"], [1])).verdict == "FAIL"


def test_a_choice_with_no_measured_cost_makes_the_pool_nan():
    poses = make_poses([[1, 0, 0], [0, 1, 0], [0, 0, 1]], [1.0, 1.0, 2.0])
    order, margins, full, low = fixture()
    full = full.copy()
    full[0, FLAT_BVH] = np.inf
    scored = P.score(P.RerankConfig(2, 1.5, 1), order, margins, poses, make_table(full), np.arange(3), low)
    assert math.isnan(scored["pooled_net"]) and scored["unmeasured_choices"] == 1


# -- the pre-check ----------------------------------------------------------------------

def test_the_charged_oracle_takes_the_cheapest_candidate_and_still_pays():
    order, margins, full, low = fixture()
    net = P.charged_oracle(P.RerankConfig(2, ANY, 1), order, margins, full, low)
    assert net.tolist() == [90.0 + 5.0, 150.0 + 9.0, 40.0 + 3.0]
    assert P.charged_oracle(P.RerankConfig(2, 1.5, 1), order, margins, full, low).tolist() == [100.0, 159.0, 50.0]


def test_the_charged_oracle_bounds_the_arm_on_every_view():
    gen = np.random.default_rng(5)
    logits = gen.normal(size=(200, 4))
    full, low = gen.uniform(10, 100, (200, 4)), gen.uniform(0, 3, (200, 4))
    order, margins = P.rank_entrants(logits)
    for config in (P.RerankConfig(2, ANY, 1), P.RerankConfig(3, 0.5, 1), P.RerankConfig(2, ANY, 4)):
        assert np.all(P.charged_oracle(config, order, margins, full, low) <= P.rerank(config, order, margins, full, low)["net"])


def test_precheck_names_a_unit_that_cannot_reach_the_limit():
    bound = {"interleaved": {"1": {"best_ratio": 0.96}, "2": {"best_ratio": 0.99}}, "cap_holdout": {"1": {"best_ratio": math.nan}, "2": {"best_ratio": 0.985}}}
    assert RF.precheck_rows(bound, ["interleaved", "cap_holdout"], [1, 2], 0.985) == ["interleaved/2", "cap_holdout/1"]


# -- tuning (plan Stage 2 Item 2) ---------------------------------------------------------

def test_a_fraction_becomes_a_threshold_on_the_margins():
    margins = np.arange(100, dtype=float)
    assert P.margin_threshold(margins, 0.05) == 5.0
    assert (margins < P.margin_threshold(margins, 0.05)).sum() == 5
    assert P.margin_threshold(margins, 1.0) == math.inf
    assert (margins < P.margin_threshold(margins, 0.001)).sum() == 1


def test_tied_margins_give_no_threshold_that_never_fires():
    assert P.margin_threshold(np.ones(50), 0.1) is None
    assert P.margin_threshold(np.ones(50), 1.0) == math.inf
    assert P.margin_threshold(np.array([3.0]), 0.5) is None
    assert P.margin_threshold(np.arange(4.0), 0.99) == 3.0


def test_every_candidate_arm_fires_and_none_is_the_no_rerank_arm():
    margins = np.concatenate([np.zeros(10), np.arange(1.0, 91.0)])
    arms = P.candidate_arms(RF.CFG["arms"], margins)
    assert {a["config"].k for a in arms} == {2, 3}
    assert all(P.fires(a["config"], margins).any() for a in arms)
    # 2 % and 5 % both land on the tied zeros' next value, so one threshold is one arm
    assert len({(a["config"].k, a["config"].margin_threshold, a["config"].every_n) for a in arms}) == len(arms)


def test_tuning_takes_the_lowest_calibration_net_cost():
    order, margins, full, low = fixture()
    arms = [{"label": "all", "config": P.RerankConfig(2, ANY, 1)}, {"label": "low margin", "config": P.RerankConfig(2, 1.5, 1)},
            {"label": "k3", "config": P.RerankConfig(3, ANY, 1)}]
    best, costs = P.tune(arms, order, margins, full, low)
    assert costs[0] == pytest.approx((95.0 + 159.0 + 53.0) / 3)
    assert costs[1] == pytest.approx((100.0 + 159.0 + 50.0) / 3)
    assert costs[2] == pytest.approx((86.0 + 165.0 + 63.5) / 3)
    assert best == 0


def test_tuning_refuses_when_no_arm_is_measured():
    order, margins, full, low = fixture()
    with pytest.raises(ValueError, match="no rerank arm"):
        P.tune([{"label": "a", "config": P.RerankConfig(2, ANY, 1)}], order, margins, full, np.full(low.shape, np.inf))


def test_a_saved_arm_round_trips_through_json():
    for config in (P.RerankConfig(2, ANY, 4), P.RerankConfig(3, 1.25, 1)):
        assert P.config_from_json(json.loads(json.dumps(P.config_to_json(config)))) == config


# -- folds ------------------------------------------------------------------------------

@pytest.mark.parametrize("split", ["interleaved", "cap_holdout"])
def test_folds_are_disjoint_and_partition_the_views(split):
    poses = orbit()
    folds = P.three_folds(poses, split, RF.CFG)
    joined = np.concatenate([folds.train, folds.calibration, folds.test])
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


# -- the low-ray sidecar ------------------------------------------------------------------

def write_sidecar(path, *, views=3, rays=64, fingerprint=11, ct=1.0, ci=1.2, composite=10.0, tweak=None):
    records = np.zeros(views, VIEW_DTYPE)
    records["viewIndex"] = np.arange(views)
    records["costs"]["composite"] = composite
    records["costs"]["status"] = 0
    records["gridVariants"]["status"] = 1
    records["winner"] = ENTRANT_NAMES.index("uniform-grid")
    if tweak:
        tweak(records)
    entrants = [{"id": i, "status": 0, "name": ENTRANT_NAMES[i]} for i in range(ENTRANT_COUNT)]
    write_nospstruct(path, {"rays_per_view": rays, "traversal_cost": ct, "intersection_cost": ci, "mesh_fingerprint": fingerprint},
                     entrants, [1.0] * GRID_VARIANT_COUNT, records)
    return path


def test_estimates_read_by_entrant_with_inf_where_not_ok_and_zero_as_measured(tmp_path):
    def tweak(records):
        records["costs"]["composite"][0, ENTRANT_NAMES.index("flatbvh-sah")] = 0.0
        records["costs"]["composite"][1, ENTRANT_NAMES.index("uniform-grid")] = 42.0
        records["costs"]["status"][2, ENTRANT_NAMES.index("tinybvh")] = 1
    out = P.read_estimates(write_sidecar(tmp_path / "low.nospstruct", tweak=tweak))
    assert out.costs.shape == (3, 4) and out.rays_per_view == 64
    assert out.costs[0, FLAT_BVH] == 0.0 and out.costs[1, GRID] == 42.0 and math.isinf(out.costs[2, TINY])


def inputs(tmp_path, **low):
    poses = tmp_path / "poses.csv"
    rows = ["index,px,py,pz,tx,ty,tz"] + [f"{i},{i + 1},0,0,0,0,0" for i in range(3)]
    poses.write_text("\n".join(rows) + "\n", encoding="utf-8")
    full = write_sidecar(tmp_path / "full.nospstruct", rays=4096)
    args = {"rays": 64, **low}
    return str(poses), str(full), str(write_sidecar(tmp_path / "low.nospstruct", **args))


def test_matching_sidecars_load(tmp_path):
    poses, full, low = inputs(tmp_path)
    assert RF.load_inputs(poses, full, low, 8)[2].costs.shape == (3, 4)


@pytest.mark.parametrize("low,message", [({"views": 2}, "low-ray views"), ({"fingerprint": 12}, "different meshes"), ({"rays": 256}, "rays per view"),
                                         ({"ci": 2.0}, "Ci")])
def test_sidecars_that_do_not_match_are_refused(tmp_path, low, message):
    poses, full, path = inputs(tmp_path, **low)
    with pytest.raises(ValueError, match=message):
        RF.load_inputs(poses, full, path, 8)


# -- the gate ---------------------------------------------------------------------------

def test_gate_declaration_matches_the_plan():
    assert RF.GATE == ("for every seed x split: pooled net rerank cost (estimate rays charged) / pooled global-best cost on the held-out views <= 0.985, "
                       "and pooled net rerank cost / pooled top-1 selector cost <= 1.0")
    assert spec_consistency_errors(RF.GATE_SPEC.to_dict(), RF.GATE) == []
    assert RF.GATE_SPEC.min_units == 6 and RF.GATE_SPEC.quantifier == "every"
    assert {(c.metric, c.op, c.threshold) for c in RF.GATE_SPEC.criteria} == {("net_ratio_vs_global_best", "<=", 0.985), ("net_ratio_vs_top1", "<=", 1.0)}


def gate_results(global_best=0.97, top1=0.999, reranked=10):
    unit = {"net_ratio_vs_global_best": global_best, "net_ratio_vs_top1": top1, "reranked_views": reranked}
    return {split: {str(seed): dict(unit) for seed in (1337, 7, 42)} for split in ("interleaved", "cap_holdout")}


@pytest.mark.parametrize("global_best,top1,verdict", [(0.97, 0.999, "PASS"), (0.985, 1.0, "PASS"), (0.99, 0.999, "FAIL"), (0.97, 1.001, "FAIL"), (math.nan, 0.999, "FAIL")])
def test_gate_on_rows(global_best, top1, verdict):
    rows = RF.gate_rows(gate_results(global_best, top1), RF.SPLITS, [1337, 7, 42])
    assert RF.GATE_SPEC.evaluate(rows, expected=6).verdict == verdict


def test_a_unit_that_reranked_nothing_fails_instead_of_passing_at_exactly_one():
    results = gate_results(top1=1.0, reranked=0)
    assert RF.GATE_SPEC.evaluate(RF.gate_rows(results, RF.SPLITS, [1337, 7, 42]), expected=6).verdict == "FAIL"


def test_gate_fails_when_one_unit_fails():
    results = gate_results()
    results["cap_holdout"]["42"]["net_ratio_vs_top1"] = 1.01
    result = RF.GATE_SPEC.evaluate(RF.gate_rows(results, RF.SPLITS, [1337, 7, 42]), expected=6)
    assert result.verdict == "FAIL" and result.passed == 5


def test_gate_with_too_few_units_cannot_pass():
    assert RF.GATE_SPEC.evaluate(RF.gate_rows(gate_results(), ["interleaved"], [1337]), expected=6).verdict != "PASS"


# -- the flow's declarations ------------------------------------------------------------

def test_config_is_what_the_flow_declares():
    cfg = json.loads(RF.CONFIG.read_text(encoding="utf-8"))
    assert set(cfg["splits"]) == set(cfg["calibration"]) == {"interleaved", "cap_holdout"}
    assert cfg["selector_arm"] == "ce" and cfg["arms"]["k"] == [2, 3]
    params = RF.PIPE.params
    assert params.common["estimate_rays"] == 16  # GenerateRayGrid's floor: --rays 8 traces this many anyway
    assert params.quick["rays"] > params.common["estimate_rays"] and params.full["rays"] > params.common["estimate_rays"]
    assert params.full["views"] == 1000 and params.full["rays"] == 64 and params.common["shells"].count(",") == 5
    assert params.common["seeds"] == [1337, 7, 42]
    assert params.quick["views"] % cfg["splits"]["interleaved"]["modulus"] == 0


def test_every_pinned_file_is_hashed_into_the_params():
    pins = RF.PIPE.params.common["pinned_sha256"]
    assert set(pins) == set(P.PINNED)
    assert "playground/46_per_view_selection_regret_loss/scripts/selector_core.py" in pins
    assert all(len(sha) == 64 for sha in pins.values())


def test_this_idea_finds_its_own_run_flow():
    assert Path(RF.__file__).resolve() == IDEA / "scripts" / "run_flow.py"
