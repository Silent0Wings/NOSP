"""
Idea 141: small tests, on small fixtures. No full run, no tool, no GPU, no training, no torch. Costs here are test
fixtures and never reach a flow.

  python -m pytest -q playground/141_selection_calibrated_fallback/tests
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(PLAYGROUND / "_shared"))

import calibrated_policy as CP  # noqa: E402
import decision_timing as D  # noqa: E402
import run_flow as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "calibrated_fallback.json").read_text(encoding="utf-8"))
HOST_CFG = json.loads((PLAYGROUND / "40_per_view_selection_with_knn_fallback" / "configs" / "fallback.json").read_text(encoding="utf-8"))
SHELLS = np.log([0.4, 0.6, 1.0, 2.0, 4.0, 8.0])


def _unit(v):
    v = np.asarray(v, np.float64)
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def _knn(vote, margin=None, dist=None):
    n = len(vote)
    return CP.KnnResult(np.asarray(vote, np.int64), np.ones(n) if margin is None else np.asarray(margin, np.float64),
                        np.zeros(n) if dist is None else np.asarray(dist, np.float64))


def _signals(net_pick, expected, knn, table_answer, table_views):
    return CP.Signals(np.asarray(net_pick, np.int64), np.asarray(expected, np.float64), knn,
                      np.asarray(table_answer, np.int64), np.asarray(table_views, np.int64))


# -- calibration ---------------------------------------------------------------------------

def test_softmax_rows_sum_to_one_and_temperature_flattens():
    logits = np.array([[0.0, 2.0, -1.0], [5.0, 5.0, 5.0]])
    p = CP.softmax(logits)
    assert np.allclose(p.sum(axis=1), 1.0)
    assert np.allclose(p[1], 1.0 / 3.0)
    assert CP.softmax(logits, 4.0)[0].max() < p[0].max() < CP.softmax(logits, 0.25)[0].max()
    with pytest.raises(ValueError):
        CP.softmax(logits, 0.0)
    with pytest.raises(ValueError):
        CP.softmax(np.array([[np.nan, 1.0]]))


def test_temperature_grid_holds_one():
    grid = CP.temperature_grid(0.05, 20.0, 121)
    assert 1.0 in grid and grid.min() == pytest.approx(0.05) and grid.max() == pytest.approx(20.0)
    assert np.all(np.diff(grid) > 0)


def test_fit_temperature_cools_an_overconfident_network():
    # The network says "entrant 0" with a large margin on every view, and is right on 6 of 10.
    logits = np.tile([8.0, 0.0], (10, 1))
    winners = np.array([0] * 6 + [1] * 4)
    fit = CP.fit_temperature(logits, winners)
    assert fit["temperature"] > 1.0
    assert fit["nll_after"] < fit["nll_before"]
    top = CP.softmax(logits, fit["temperature"]).max(axis=1)
    assert abs(top[0] - 0.6) < 0.02  # the calibrated confidence is the hit rate


def test_fit_temperature_is_never_worse_than_one_and_ignores_views_without_a_winner():
    logits = np.array([[1.0, 0.0], [0.0, 1.0], [2.0, 0.0], [0.0, 3.0]])
    winners = np.array([0, 1, CP.NO_WINNER, 1])
    fit = CP.fit_temperature(logits, winners)
    assert fit["nll_after"] <= fit["nll_before"] + 1e-12
    none = CP.fit_temperature(logits, np.full(4, CP.NO_WINNER))
    assert none["temperature"] == 1.0 and math.isnan(none["nll_before"])


def test_expected_calibration_error():
    probs = np.array([[0.9, 0.1]] * 10)
    assert CP.expected_calibration_error(probs, np.array([0] * 9 + [1]), 10) == pytest.approx(0.0, abs=1e-12)
    assert CP.expected_calibration_error(probs, np.array([0] * 5 + [1] * 5), 10) == pytest.approx(0.4)
    assert math.isnan(CP.expected_calibration_error(probs, np.full(10, CP.NO_WINNER)))


def test_isotonic_fit_is_monotone_and_pools_violators():
    x = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    y = np.array([0.0, 1.0, 0.0, 1.0, 1.0])
    edges, values = CP.isotonic_fit(x, y)
    assert np.all(np.diff(values) >= 0)
    assert np.allclose(values, [0.0, 0.5, 1.0, 1.0])   # the violating pair (1, 0) is pooled to 0.5
    assert np.allclose(edges, [0.1, 0.3, 0.4, 0.5])
    assert np.allclose(CP.isotonic_apply(edges, values, [0.05, 0.25, 0.3, 0.45, 0.9]), [0.0, 0.5, 0.5, 1.0, 1.0])
    with pytest.raises(ValueError):
        CP.isotonic_fit(np.array([]), np.array([]))


def test_brier():
    assert CP.brier([1.0, 0.0], [1.0, 0.0]) == 0.0
    assert CP.brier([0.5, 0.5], [1.0, 0.0]) == pytest.approx(0.25)
    assert math.isnan(CP.brier([], []))


# -- the cost-aware rule -------------------------------------------------------------------

def test_regret_matrix_is_relative_to_the_winner():
    costs = np.array([[1.0, 2.0], [2.0, 6.0], [4.0, 1.0]])
    m = CP.regret_matrix(costs, np.array([0, 0, 1]), 2)
    assert np.allclose(m, [[1.0, 2.5], [4.0, 1.0]])


def test_regret_matrix_unseen_winner_and_unmeasured_pair():
    costs = np.array([[1.0, 2.0, np.inf], [1.0, 4.0, np.inf]])
    m = CP.regret_matrix(costs, np.array([0, 0]), 3)
    assert np.allclose(m[0, :2], [1.0, 3.0]) and m[0, 2] == np.inf
    assert m[1, 1] == 1.0 and m[2, 2] == 1.0        # a winner with no view: 1 on its own diagonal
    assert m[1, 0] == 1.0 and m[2, 1] == 3.0        # ... and the mean of the seen rows elsewhere
    with pytest.raises(ValueError):
        CP.regret_matrix(costs, np.array([CP.NO_WINNER, CP.NO_WINNER]), 3)


def test_expected_relative_cost():
    m = np.array([[1.0, 2.0], [4.0, 1.0]])
    r = CP.expected_relative_cost(np.array([[1.0, 0.0], [0.5, 0.5]]), m)
    assert np.allclose(r, [[1.0, 2.0], [2.5, 1.5]])
    blocked = CP.expected_relative_cost(np.array([[1.0, 0.0], [0.5, 0.5]]), np.array([[1.0, np.inf], [2.0, 1.0]]))
    assert blocked[0, 1] == np.inf and blocked[1, 1] == np.inf and blocked[0, 0] == 1.0
    zero = CP.expected_relative_cost(np.array([[0.0, 1.0]]), np.array([[1.0, np.inf], [2.0, 1.0]]))
    assert np.allclose(zero, [[2.0, 1.0]])  # no weight on the unmeasured pair: it does not count


# -- the kNN tier --------------------------------------------------------------------------

def test_knn_batch_vote_margin_and_distance():
    keys = np.array([[0.0, 0, 0, 0], [0.1, 0, 0, 0], [0.2, 0, 0, 0], [5.0, 0, 0, 0], [5.1, 0, 0, 0], [5.2, 0, 0, 0]])
    winners = np.array([0, 0, 1, 2, 2, 2])
    res = CP.knn_batch(keys, winners, np.array([[0.05, 0, 0, 0], [5.1, 0, 0, 0]]), 3, 3, median_kth=1.0)
    assert res.vote.tolist() == [0, 2]
    assert np.allclose(res.margin, [1.0 / 3.0, 1.0])
    assert np.allclose(res.dist, [0.15, 0.1])


def test_knn_batch_tie_goes_to_the_nearest_voter_and_matches_the_tool_vote():
    keys = np.array([[0.0, 0, 0, 0], [1.0, 0, 0, 0], [2.0, 0, 0, 0], [3.0, 0, 0, 0]], np.float32)
    winners = np.array([2, 1, 1, 2])
    queries = np.array([[0.4, 0, 0, 0], [2.6, 0, 0, 0], [1.4, 0, 0, 0]], np.float32)
    res = CP.knn_batch(keys, winners, queries, 2, 3, median_kth=1.0)
    assert res.vote.tolist() == [2, 2, 1]
    assert res.margin.tolist() == [0.0, 0.0, 1.0]
    assert D.knn_vote(keys, winners, queries, 2).tolist() == res.vote.tolist()
    rng_free = np.array([[np.sin(i), np.cos(2 * i), np.sin(3 * i), 0.1 * i] for i in range(40)], np.float32)
    labels = np.arange(40) % 4
    probe = rng_free[::3] + np.float32(0.01)
    assert D.knn_vote(rng_free, labels, probe, 5).tolist() == CP.knn_batch(rng_free, labels, probe, 5, 4, 1.0).vote.tolist()


def test_knn_batch_refuses_bad_inputs():
    keys = np.zeros((3, 4))
    with pytest.raises(ValueError):
        CP.knn_batch(keys, np.array([0, 0, 0]), keys, 4, 2)
    with pytest.raises(ValueError):
        CP.knn_batch(keys, np.array([0, CP.NO_WINNER, 0]), keys, 1, 2)


def test_median_kth_distance():
    keys = np.array([[0.0, 0, 0, 0], [1.0, 0, 0, 0], [3.0, 0, 0, 0]])
    assert CP.median_kth_distance(keys, 1) == pytest.approx(1.0)   # nearest other: 1, 1, 2
    assert CP.median_kth_distance(keys, 2) == pytest.approx(3.0)   # second other: 3, 2, 3
    assert CP.median_kth_distance(keys, 3) == 1.0                  # undefined: 1
    assert CP.median_kth_distance(np.zeros((4, 4)), 1) == 1.0      # all equal: 1, never 0


# -- the table tier ------------------------------------------------------------------------

def test_fit_key_answers_lowest_pooled_cost_ties_and_unmeasured():
    costs = np.array([[1.0, 3.0], [1.0, 3.0], [5.0, 2.0], [2.0, 2.0], [np.inf, 9.0]])
    answers, counts = CP.fit_key_answers(costs, np.array([0, 0, 1, 2, 3]), 5)
    assert answers.tolist() == [0, 1, 0, 1, -1]   # key 2: a tie keeps the lower index; key 3: entrant 0 unmeasured
    assert counts.tolist() == [2, 1, 1, 1, 0]
    with pytest.raises(ValueError):
        CP.fit_key_answers(costs, np.array([0, 0, 1, 2, 5]), 5)


def test_table_entries_drop_thin_keys():
    assert CP.table_entries([2, 1, -1, 0], [10, 2, 0, 3], 3).tolist() == [2, -1, -1, 0]
    assert CP.table_entries([2, 1], [10, 2], CP.NEVER).tolist() == [-1, -1]


# -- the chain -----------------------------------------------------------------------------

def test_chain_order_and_sources():
    # 4 views, 3 entrants, best single = 2. Expected relative cost: entrant 0 is cheap, entrant 2 dear.
    expected = np.tile([1.0, 1.5, 2.0], (4, 1))
    sig = _signals(net_pick=[0, 0, 0, 0], expected=expected,
                   knn=_knn([1, 1, 1, 1], margin=[1.0, 0.2, 1.0, 0.2], dist=[0.5, 0.5, 9.0, 0.5]),
                   table_answer=[1, 1, -1, 1], table_views=[9, 9, 0, 1])
    never = CP.Thresholds(CP.NEVER, CP.NEVER, 0.0, CP.NEVER)
    picks, source = CP.chain(sig, never, 2)
    assert picks.tolist() == [2, 2, 2, 2] and set(source.tolist()) == {CP.SOURCES.index("best_single")}

    table_only = CP.Thresholds(5.0, CP.NEVER, 0.0, CP.NEVER)
    picks, source = CP.chain(sig, table_only, 2)
    assert picks.tolist() == [1, 1, 2, 2]
    assert [CP.SOURCES[i] for i in source] == ["table", "table", "best_single", "best_single"]

    with_knn = CP.Thresholds(5.0, 0.6, 1.0, CP.NEVER)
    picks, source = CP.chain(sig, with_knn, 2)
    assert [CP.SOURCES[i] for i in source] == ["knn", "table", "best_single", "best_single"]

    with_net = CP.Thresholds(5.0, 0.6, 1.0, 0.75)   # gain over entrant 1 is 0.5, over entrant 2 is 1.0
    picks, source = CP.chain(sig, with_net, 2)
    assert picks.tolist() == [1, 1, 0, 0]
    assert [CP.SOURCES[i] for i in source] == ["knn", "table", "network", "network"]


def test_chain_never_trusts_an_unmeasurable_gain():
    expected = np.array([[np.inf, np.inf], [1.0, np.inf]])
    sig = _signals([0, 1], expected, _knn([0, 0]), [-1, -1], [0, 0])
    picks, source = CP.chain(sig, CP.Thresholds(CP.NEVER, CP.NEVER, 0.0, -1.0), 0)
    assert picks.tolist() == [0, 0]
    assert [CP.SOURCES[i] for i in source] == ["best_single", "best_single"]


def test_pooled_cost_is_infinite_on_an_unmeasured_pick():
    costs = np.array([[1.0, np.inf], [2.0, 3.0]])
    assert CP.pooled_cost(costs, [0, 1]) == 4.0
    assert CP.pooled_cost(costs, [1, 1]) == math.inf


def _calibration_fixture():
    """8 calibration views, 2 entrants, best single = 1 (cost 10 everywhere). The network picks entrant 0. On the first
    4 views it is right (cost 5) and confident; on the last 4 it is wrong (cost 20) and unsure."""
    costs = np.array([[5.0, 10.0]] * 4 + [[20.0, 10.0]] * 4)
    expected = np.array([[1.0, 2.0]] * 4 + [[1.0, 1.001]] * 4)   # gain of the pick over the best single: 1.0, then 0.001
    sig = _signals([0] * 8, expected, _knn([0] * 8, margin=[0.2] * 8, dist=[5.0] * 8), [-1] * 8, [0] * 8)
    return sig, costs


def test_fit_thresholds_trusts_the_network_only_where_it_pays():
    sig, costs = _calibration_fixture()
    grids = {"table_min_views": [1.0, 5.0], "knn_min_margin": [0.6, 1.0], "knn_max_dist": [1.0, 2.0],
             "net_min_gain": [-1.0, 0.0, 0.01, 0.5]}
    report = CP.fit_thresholds(sig, costs, 1, grids)
    t = CP.thresholds_from_json(report["thresholds"])
    assert report["cost_best_single"] == 80.0
    assert report["cost_chain"] == 60.0              # 4 x 5 + 4 x 10
    assert t.net_min_gain == 0.5                     # the most cautious of the settings that reach 60
    assert report["network"]["fires"] and not report["knn"]["fires"] and not report["table"]["fires"]
    picks, source = CP.chain(sig, t, 1)
    assert picks.tolist() == [0, 0, 0, 0, 1, 1, 1, 1]


def test_fit_thresholds_is_always_feasible_and_never_worse_than_the_best_single():
    # A network that is wrong everywhere: every tier stays off, the chain is the best single. Idea 40's fit had no
    # setting here ("infeasible"); this one always returns thresholds.
    costs = np.array([[20.0, 10.0]] * 6)
    sig = _signals([0] * 6, np.tile([1.0, 2.0], (6, 1)), _knn([0] * 6), [0] * 6, [9] * 6)
    grids = {"table_min_views": [1.0], "knn_min_margin": [0.2], "knn_max_dist": [math.inf], "net_min_gain": [-1.0, 0.0]}
    report = CP.fit_thresholds(sig, costs, 1, grids)
    assert report["thresholds"] == {"table_min_views": None, "knn_min_margin": None, "knn_max_dist": 0.0, "net_min_gain": None}
    assert report["cost_chain"] == report["cost_best_single"] == 60.0
    assert not (report["table"]["fires"] or report["knn"]["fires"] or report["network"]["fires"])
    for tier in ("table", "knn", "network"):
        assert report[tier]["cost_with"] <= report[tier]["cost_without"]


def test_fit_thresholds_uses_the_lower_tiers_when_they_pay():
    # The table is right on views 0-3 (its keys are well filled), the vote on 4-5, nothing on 6-7.
    costs = np.array([[5.0, 10.0]] * 6 + [[20.0, 10.0]] * 2)
    sig = _signals([1] * 8, np.ones((8, 2)), _knn([0] * 8, margin=[0.2] * 4 + [1.0] * 2 + [0.2] * 2),
                   [0, 0, 0, 0, -1, -1, 0, 0], [9, 9, 9, 9, 0, 0, 1, 1])
    grids = {"table_min_views": [1.0, 5.0], "knn_min_margin": [0.2, 0.8], "knn_max_dist": [math.inf], "net_min_gain": [0.5]}
    report = CP.fit_thresholds(sig, costs, 1, grids)
    t = CP.thresholds_from_json(report["thresholds"])
    assert (t.table_min_views, t.knn_min_margin, t.knn_max_dist, t.net_min_gain) == (5.0, 0.8, math.inf, CP.NEVER)
    assert report["cost_chain"] == 6 * 5.0 + 2 * 10.0
    picks, source = CP.chain(sig, t, 1)
    assert [CP.SOURCES[i] for i in source] == ["table"] * 4 + ["knn"] * 2 + ["best_single"] * 2


def test_thresholds_json_round_trip():
    for t in (CP.Thresholds(CP.NEVER, CP.NEVER, 0.0, CP.NEVER), CP.Thresholds(3.0, 0.6, math.inf, -0.01)):
        entry = CP.thresholds_to_json(t)
        assert CP.thresholds_from_json(json.loads(json.dumps(entry))) == t
    assert "Infinity" not in json.dumps(CP.thresholds_to_json(CP.Thresholds(3.0, 0.6, math.inf, 0.0)))


def test_build_signals():
    logits = np.array([[2.0, 0.0], [0.0, 1.0]])
    sig = CP.build_signals(logits, 1.0, np.array([[1.0, 2.0], [3.0, 1.0]]), _knn([0, 1]), [1, -1, 0], [4, 0, 7],
                           np.array([2, 1]))
    assert sig.net_pick.tolist() == [0, 1]
    assert sig.table_answer.tolist() == [0, -1] and sig.table_views.tolist() == [7, 0]
    assert sig.expected.shape == (2, 2) and sig.expected[0, 0] < sig.expected[0, 1]
    with pytest.raises(ValueError):
        CP.build_signals(logits, 1.0, np.eye(2), _knn([0]), [1], [1], np.array([0, 0]))


# -- scoring -------------------------------------------------------------------------------

def test_score_ratios_and_path_shares():
    costs = np.array([[1.0, 2.0], [1.0, 2.0], [4.0, 2.0], [4.0, 2.0]])
    picks = np.array([0, 0, 1, 0])
    source = np.array([0, 1, 3, 2])   # network, knn, best_single, table
    s = CP.score(picks, source, costs, global_best_costs=costs[:, 1], selector_picks=np.array([0, 0, 0, 0]),
                 best_single=1, shells=np.array([0, 0, 1, 1]))
    assert s["ratio_vs_global_best"] == pytest.approx(8.0 / 8.0)
    assert s["ratio_vs_selector"] == pytest.approx(8.0 / 10.0)
    assert s["ratio_vs_best_single"] == pytest.approx(1.0)
    assert s["oracle_vs_global_best"] == pytest.approx(6.0 / 8.0)
    assert s["selector_ratio_vs_global_best"] == pytest.approx(10.0 / 8.0)
    assert [s["paths"][n]["share"] for n in CP.SOURCES] == [0.25, 0.25, 0.25, 0.25]
    assert sum(s["paths"][n]["views"] for n in CP.SOURCES) == 4
    assert s["sources"].tolist() == ["network", "knn", "best_single", "table"]
    assert s["per_shell"]["1"]["ratio_vs_global_best"] == pytest.approx(6.0 / 4.0)
    assert D.path_shares(s["sources"].tolist(), CP.SOURCES) == {n: 0.25 for n in CP.SOURCES}


def test_score_unmeasured_choice_is_nan_and_fails_the_gate():
    costs = np.array([[1.0, np.inf], [1.0, 2.0]])
    s = CP.score(np.array([1, 0]), np.array([0, 0]), costs, costs[:, 0], np.array([0, 0]), 0, np.array([0, 0]))
    assert s["unmeasured_choices"] == 1 and math.isnan(s["ratio_vs_global_best"])
    rows = CP.gate_rows({"interleaved": {"7": s}}, ["interleaved"], [7], CFG["gate_rule"])
    assert math.isnan(rows[0]["excess_vs_global_best_limit"])     # NaN stays NaN ...
    assert not F.GATE_SPEC.unit_passes(rows[0])                   # ... and fails


def _gate_fixture():
    return {"interleaved": {"1": {"ratio_vs_global_best": 0.95, "ratio_vs_selector": 1.001, "oracle_vs_global_best": 0.943},
                            "2": {"ratio_vs_global_best": 0.95, "ratio_vs_selector": 1.003, "oracle_vs_global_best": 0.943},
                            "3": {"ratio_vs_global_best": 0.99, "ratio_vs_selector": 1.0, "oracle_vs_global_best": 0.943}},
            "cap_holdout": {"1": {"ratio_vs_global_best": 1.003, "ratio_vs_selector": 0.999, "oracle_vs_global_best": 0.99997},
                            "2": {"ratio_vs_global_best": 1.01, "ratio_vs_selector": 0.999, "oracle_vs_global_best": 0.99997},
                            "3": {"ratio_vs_global_best": 1.0, "ratio_vs_selector": 1.0005, "oracle_vs_global_best": 0.99997}}}


def test_gate_rows_use_each_units_own_limits():
    rows = CP.gate_rows(_gate_fixture(), ["interleaved", "cap_holdout"], [1, 2, 3], CFG["gate_rule"])
    assert [r["unit"] for r in rows] == ["interleaved/1", "interleaved/2", "interleaved/3",
                                         "cap_holdout/1", "cap_holdout/2", "cap_holdout/3"]
    assert [r["headroom"] for r in rows] == [True, True, True, False, False, False]
    assert [(r["max_ratio_vs_global_best"], r["max_ratio_vs_selector"]) for r in rows] == [(0.985, 1.002)] * 3 + [(1.005, 1.0)] * 3
    assert rows[0]["excess_vs_global_best_limit"] == pytest.approx(0.95 - 0.985)
    assert rows[0]["excess_vs_selector_limit"] == pytest.approx(1.001 - 1.002)
    assert rows[4]["excess_vs_global_best_limit"] == pytest.approx(1.01 - 1.005)
    # headroom: 1.001 passes the 1.002 limit, 1.003 does not, 0.99 misses 0.985.
    # no headroom: 1.003 passes 1.005, 1.01 does not, and 1.0005 against the selector misses 1.0.
    assert [F.GATE_SPEC.unit_passes(r) for r in rows] == [True, False, False, True, False, False]
    result = F.GATE_SPEC.evaluate(rows, expected=6)
    assert result.verdict == "FAIL" and result.passed == 2 and result.total == 6


def test_gate_passes_when_every_unit_meets_its_own_limit():
    results = {"interleaved": {str(s): {"ratio_vs_global_best": 0.95, "ratio_vs_selector": 1.002, "oracle_vs_global_best": 0.943}
                               for s in (1, 2, 3)},
               "cap_holdout": {str(s): {"ratio_vs_global_best": 1.005, "ratio_vs_selector": 1.0, "oracle_vs_global_best": 0.99997}
                               for s in (1, 2, 3)}}
    rows = CP.gate_rows(results, ["interleaved", "cap_holdout"], [1, 2, 3], CFG["gate_rule"])
    assert F.GATE_SPEC.evaluate(rows, expected=6).verdict == "PASS"   # a ratio equal to its limit passes (<=)
    assert F.GATE_SPEC.evaluate(rows[:4]).verdict == "FAIL"   # fewer rows than the full run's 6 units cannot pass
    original = CP.original_reading(results, ["interleaved", "cap_holdout"], [1, 2, 3], CFG["original_gate"])
    assert original["passed"] == 0 and original["total"] == 6          # idea 40's gate would fail every unit here


def test_unit_limits_headroom_mark():
    rule = CFG["gate_rule"]
    assert CP.unit_limits({"oracle_vs_global_best": 0.985}, rule) == (True, 0.985, 1.002)     # on the mark: headroom
    assert CP.unit_limits({"oracle_vs_global_best": 0.9851}, rule) == (False, 1.005, 1.0)
    assert CP.unit_limits({"oracle_vs_global_best": math.nan}, rule) == (False, 1.005, 1.0)   # unknown: do no harm


def test_a_nan_ratio_fails_the_gate():
    nan = {"cap_holdout": {"1": {"ratio_vs_global_best": math.nan, "ratio_vs_selector": 1.0, "oracle_vs_global_best": math.nan}}}
    rows = CP.gate_rows(nan, ["cap_holdout"], [1], CFG["gate_rule"])
    assert math.isnan(rows[0]["excess_vs_global_best_limit"]) and not F.GATE_SPEC.unit_passes(rows[0])
    assert CP.original_reading(nan, ["cap_holdout"], [1], CFG["original_gate"])["passed"] == 0


def test_original_reading_is_idea_40s_gate():
    reading = CP.original_reading(_gate_fixture(), ["interleaved", "cap_holdout"], [1, 2, 3], CFG["original_gate"])
    assert reading["total"] == 6 and reading["passed"] == 0     # 1.001 > 1.0, and no cap unit reaches 0.985
    assert reading["max_ratio_vs_global_best"] == 0.985 and reading["max_ratio_vs_selector"] == 1.0
    ok = {"interleaved": {"1": {"ratio_vs_global_best": 0.95, "ratio_vs_selector": 1.0, "oracle_vs_global_best": 0.943}}}
    one = CP.original_reading(ok, ["interleaved"], [1], CFG["original_gate"])
    assert one["passed"] == 1 and one["rows"][0]["passes"]
    # The same unit under idea 40's own GateSpec: the reading and the host's criteria agree.
    assert F.H.GATE_SPEC.unit_passes({"ratio_vs_global_best": 0.95, "ratio_vs_selector": 1.0})
    assert not F.H.GATE_SPEC.unit_passes({"ratio_vs_global_best": 0.95, "ratio_vs_selector": 1.001})


# -- the grid table and the tool's files (decision_timing) ---------------------------------

def test_band_edges_and_band_index():
    assert len(D.band_edges(SHELLS, 1)) == 0
    edges = D.band_edges(SHELLS, 3)
    assert np.allclose(edges, [0.5 * (SHELLS[1] + SHELLS[2]), 0.5 * (SHELLS[3] + SHELLS[4])])
    assert D.band_index(SHELLS, edges).tolist() == [0, 0, 1, 1, 2, 2]
    assert D.band_index(SHELLS, D.band_edges(SHELLS, 6)).tolist() == [0, 1, 2, 3, 4, 5]
    assert D.band_index([float(edges[0])], edges).tolist() == [1]   # on an edge: the upper band
    with pytest.raises(ValueError):
        D.band_edges(SHELLS, 7)


def test_grid_keys_use_idea_65_cells():
    edges = D.band_edges(SHELLS, 3)
    d = np.array([[1.0, 0, 0], [-1.0, 0, 0], [0, 1.0, 0], [0.5, 0.5, -0.9]])
    assert D.cell_index(d, 4).tolist() == [10, 26, 42, 95]            # the values of the tool's --self-check
    assert D.grid_keys(d, [SHELLS[2]] * 4, 4, edges).tolist() == [31, 79, 127, 286]


def test_key_centres_map_back_to_their_keys():
    for per_side, bands in ((1, 1), (2, 3), (4, 6)):
        edges = D.band_edges(SHELLS, bands)
        directions, log_r = D.key_centres(per_side, edges, SHELLS)
        assert len(directions) == 6 * per_side * per_side * bands
        assert np.allclose(np.linalg.norm(directions, axis=1), 1.0)
        assert D.grid_keys(directions, log_r, per_side, edges).tolist() == list(range(len(directions)))


def test_lookup_and_fallback():
    edges = D.band_edges(SHELLS, 2)
    entries = np.full(6 * 2, D.NO_ANSWER, np.int32)
    entries[0 * 2 + 1] = 3
    table = D.GridTable(1, edges, entries)
    d = np.array([[1.0, 0, 0], [1.0, 0, 0], [0, 0, 1.0]])
    answers, hit = D.lookup(table, d, [SHELLS[5], SHELLS[0], SHELLS[5]], 7)
    assert answers.tolist() == [3, 7, 7] and hit.tolist() == [True, False, False]


def test_table_file_round_trip_and_refusals(tmp_path):
    table = D.GridTable(2, D.band_edges(SHELLS, 3), (np.arange(72) % 5 - 1).astype(np.int32))
    path = tmp_path / "t.table"
    D.write_grid_table(path, table)
    assert path.stat().st_size == 12 + 4 * 2 + 4 * 72
    back = D.read_grid_table(path)
    assert back.per_side == 2 and back.bands == 3 and np.array_equal(back.entries, table.entries)
    assert np.array_equal(back.edges, table.edges)
    with pytest.raises(ValueError):
        D.write_grid_table(path, D.GridTable(2, table.edges, table.entries[:-1]))
    with pytest.raises(ValueError):
        D.write_grid_table(path, D.GridTable(2, table.edges[::-1], table.entries))
    with pytest.raises(ValueError):
        D.write_grid_table(path, D.GridTable(2, table.edges, table.entries - 5))
    bad = tmp_path / "bad.table"
    bad.write_bytes(path.read_bytes()[:-4])
    with pytest.raises(ValueError):
        D.read_grid_table(bad)


def test_float32_pose_file_gives_the_tools_doubles(tmp_path):
    d = _unit([[0.3, -0.2, 0.9], [1.0, 1.0, 1.0], [-0.7, 0.1, 0.05]])
    log_r = np.array([0.123456789, -0.9, 2.0])
    path = tmp_path / "poses.f32"
    assert D.write_poses_f32(path, d, log_r) == 3
    back_d, back_r = D.poses_from_f32(path)
    assert np.array_equal(back_d, d.astype(np.float32).astype(np.float64))
    assert np.array_equal(back_r, log_r.astype(np.float32).astype(np.float64))
    again = tmp_path / "again.f32"
    D.write_poses_f32(again, back_d, back_r)
    assert again.read_bytes() == path.read_bytes()    # the widened values write back the same file


def test_knn_files(tmp_path):
    keys = np.arange(8, dtype=np.float32).reshape(2, 4)
    kp, lp, rows = D.write_knn_files(tmp_path / "u", keys, [1, 0])
    assert rows == 2 and kp.stat().st_size == 32 and lp.stat().st_size == 8
    with pytest.raises(ValueError):
        D.write_knn_files(tmp_path / "v", keys, [1, -1])
    with pytest.raises(ValueError):
        D.write_knn_files(tmp_path / "w", keys[:, :3], [1, 0])


# -- the tool's command and its outputs ----------------------------------------------------

def test_arm_spec():
    assert D.arm_spec("net", 4) == "net:4" and D.arm_spec("netbatch", 1) == "netbatch:1"
    assert D.arm_spec("knn", 5) == "knn:5" and D.arm_spec("table") == "table" and D.arm_spec("single") == "single"
    for bad in (("net", None), ("knn", 0), ("table", 2), ("other", 1)):
        with pytest.raises(ValueError):
            D.arm_spec(*bad)


def test_timing_arms_cover_the_threads_of_the_brief():
    arms = dict(F.timing_arms())
    assert F.THREADS == (1, 4, 8)
    assert [arms[f"net_t{t}"] for t in F.THREADS] == ["net:1", "net:4", "net:8"]
    assert [arms[f"netbatch_t{t}"] for t in F.THREADS] == ["netbatch:1", "netbatch:4", "netbatch:8"]
    assert arms["knn"] == f"knn:{F.K}" and arms["table"] == "table" and arms["single"] == "single"


def test_timing_command():
    cmd = D.timing_command(Path("tool.exe"), poses=Path("p.f32"), rows=9, arms=F.timing_arms(), out_prefix=Path("out/u"),
                           onnx=Path("m.onnx"), out_dim=4, temperature=1.5, knn=(Path("k.f32"), Path("l.i32"), 30),
                           table=Path("t.table"), fallback=2, warmup=5, repeats=20, inner=64, order_seed=7)
    assert cmd[:5] == ["tool.exe", "--poses", "p.f32", "--rows", "9"]
    assert cmd.count("--arm") == 9 and "net_t8=net:8" in cmd and "knn=knn:5" in cmd
    for flag, value in (("--onnx", "m.onnx"), ("--out-dim", "4"), ("--temperature", "1.5"), ("--knn-rows", "30"),
                        ("--table", "t.table"), ("--fallback", "2"), ("--repeats", "20"), ("--order-seed", "7")):
        assert cmd[cmd.index(flag) + 1] == value
    assert cmd[-1] == "--dump-answers" and cmd[cmd.index("--out") + 1] == str(Path("out/u"))


def test_timing_command_refuses_missing_inputs():
    base = dict(poses=Path("p"), rows=1, out_prefix=Path("o"))
    with pytest.raises(ValueError):
        D.timing_command(Path("t"), arms=[("a", "net:1")], **base)
    with pytest.raises(ValueError):
        D.timing_command(Path("t"), arms=[("a", "knn:1")], **base)
    with pytest.raises(ValueError):
        D.timing_command(Path("t"), arms=[("a", "table")], fallback=0, **base)
    with pytest.raises(ValueError):
        D.timing_command(Path("t"), arms=[("a", "single")], **base)
    with pytest.raises(ValueError):
        D.timing_command(Path("t"), arms=[("a", "single"), ("a", "single")], fallback=0, **base)
    with pytest.raises(ValueError):
        D.timing_command(Path("t"), arms=[], **base)


def _write_summary(path, rows):
    lines = [",".join(D.SUMMARY_COLUMNS)] + [",".join(str(v) for v in row) for row in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_read_summary_fastest_arm_and_composed_time(tmp_path):
    path = tmp_path / "u_summary.csv"
    _write_summary(path, [("net_t1", "net", 1, 100, 20, 900.5, 880, 950), ("net_t4", "net", 4, 100, 20, 2100, 2000, 2300),
                          ("knn", "knn", 1, 100, 20, 3000, 2900, 3100), ("table", "table", 1, 100, 20, 4.5, 4, 5)])
    summary = D.read_summary(path)
    assert summary["net_t1"]["median_ns_per_view"] == 900.5 and summary["net_t4"]["threads"] == 4.0
    assert D.fastest_arm(summary, ["net_t1", "net_t4"]) == "net_t1"
    assert CP.composed_decision_ns(summary, ["net_t1", "knn", "table"]) == pytest.approx(3905.0)
    with pytest.raises(ValueError):
        D.fastest_arm(summary, ["net_t8"])
    with pytest.raises(ValueError):
        CP.composed_decision_ns(summary, ["net_t1", "missing"])


def test_read_summary_refuses_bad_files(tmp_path):
    path = tmp_path / "s.csv"
    path.write_text("arm,median\nx,1\n", encoding="utf-8")
    with pytest.raises(ValueError):
        D.read_summary(path)
    _write_summary(path, [("a", "net", 1, 10, 3, "nan", 1, 1)])
    with pytest.raises(ValueError):
        D.read_summary(path)
    _write_summary(path, [("a", "net", 1, 10, 3, 5, 1, 1), ("a", "net", 1, 10, 3, 5, 1, 1)])
    with pytest.raises(ValueError):
        D.read_summary(path)
    _write_summary(path, [])
    with pytest.raises(ValueError):
        D.read_summary(path)


def test_read_phases_and_shares(tmp_path):
    path = tmp_path / "u_phases.csv"
    path.write_text(",".join(D.PHASE_COLUMNS) + "\nnet_t1,net,1,100,100,0,800,100\ntable,table,1,100,0,0,0,0\n", encoding="utf-8")
    phases = D.read_phases(path)
    assert D.phase_shares(phases["net_t1"]) == {"features": 0.1, "lookup": 0.0, "infer": 0.8, "decide": 0.1}
    assert D.phase_shares(phases["table"]) == {"features": 0.0, "lookup": 0.0, "infer": 0.0, "decide": 0.0}


def test_read_answers(tmp_path):
    prefix = tmp_path / "u"
    Path(f"{prefix}_answers_table.i32").write_bytes(np.array([2, 0, 3], "<i4").tobytes())
    assert D.read_answers(prefix, "table", 3).tolist() == [2, 0, 3]
    with pytest.raises(ValueError):
        D.read_answers(prefix, "table", 4)


# -- the counted ratio ---------------------------------------------------------------------

def test_counted_ratio_adds_the_decision_time():
    # 2 views. Policy: structure 0 at 100 units, structure 1 at 50 units. Baseline: structure 1 at 100 units each.
    price = np.array([1e-5, 2e-5])   # ms per unit -> 10 ns and 20 ns per unit
    r = D.counted_ratio([100.0, 50.0], [0, 1], [100.0, 100.0], 1, price, decision_ns_per_view=200.0,
                        baseline_decision_ns_per_view=0.0)
    assert r["walk_ratio"] == pytest.approx(2000.0 / 4000.0)
    assert r["counted_ratio"] == pytest.approx(2400.0 / 4000.0)
    assert r["decision_share"] == pytest.approx(400.0 / 2400.0)
    assert r["decision_us_per_view"] == pytest.approx(0.2) and r["walk_us_per_view"] == pytest.approx(1.0)
    same = D.counted_ratio([100.0, 100.0], [1, 1], [100.0, 100.0], 1, price, 5.0, 5.0)
    assert same["counted_ratio"] == pytest.approx(1.0)   # the same decision cost on both sides cancels


def test_counted_ratio_refuses_unmeasured_or_unpriced():
    price = np.array([1e-5, 2e-5])
    with pytest.raises(ValueError):
        D.counted_ratio([np.inf], [0], [1.0], 0, price, 1.0)
    with pytest.raises(ValueError):
        D.counted_ratio([1.0], [0], [1.0], 0, np.array([1e-5, 0.0]), 1.0)
    with pytest.raises(ValueError):
        D.counted_ratio([1.0], [0], [1.0], 0, price, -1.0)
    with pytest.raises(ValueError):
        D.counted_ratio([], [], [], 0, price, 1.0)


def test_counted_lines_report_missing_prices_and_unmeasured_choices():
    views = {"picks": np.array([0, 1]), "chosen": np.array([100.0, 50.0]), "baked_picks": np.array([1, 1]),
             "baked_cost": np.array([np.inf, 100.0]), "single_cost": np.array([100.0, 100.0])}
    assert F.counted_lines(views, 1, ["a", "b"], {"chain": 200.0, "baked": 5.0}, 0.0, None)["available"] is False
    out = F.counted_lines(views, 1, ["a", "b"], {"chain": 200.0, "baked": 5.0}, 0.0, np.array([1e-5, 2e-5]))
    assert out["chain"]["counted_ratio"] == pytest.approx(0.6)
    assert out["baked"]["available"] is False


def test_unit_prices(tmp_path):
    path = tmp_path / "verdict.json"
    path.write_text(json.dumps({"key_metrics": {"ms_per_composite_unit_a": 1e-5, "ms_per_composite_unit_b": 2e-5}}), encoding="utf-8")
    assert D.unit_prices(path, ["a", "b"]).tolist() == [1e-5, 2e-5]
    assert D.unit_prices(path, ["a", "c"]) is None
    assert D.unit_prices(path, ["a", "c"], alias={"c": "b"}).tolist() == [1e-5, 2e-5]
    assert D.unit_prices(tmp_path / "missing.json", ["a"]) is None


def test_path_shares():
    assert D.path_shares(["network", "network", "table", "best_single"], CP.SOURCES) == {
        "network": 0.5, "knn": 0.0, "table": 0.25, "best_single": 0.25}
    assert D.path_shares([], CP.SOURCES) == {n: 0.0 for n in CP.SOURCES}
    with pytest.raises(ValueError):
        D.path_shares(["other"], CP.SOURCES)


# -- the flow, the gate and the config -----------------------------------------------------

def test_gate_is_the_accepted_proposal_and_the_original_is_idea_40s():
    assert F.GATE == CFG["gate"]
    assert "item 64" in CFG["gate_status"] and "owner proposal accepted" in CFG["gate_status"]
    assert "owner proposal accepted, item 64" in F.DECLARED and "owner proposal accepted, item 64" in F.GATE_SPEC.notes
    assert F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.unit == "seed x split" and F.GATE_SPEC.min_units == 6
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert [(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria] == [
        ("excess_vs_global_best_limit", "<=", 0.0), ("excess_vs_selector_limit", "<=", 0.0)]
    rule = CFG["gate_rule"]
    for number in (rule["headroom_max_oracle"], rule["headroom"]["max_ratio_vs_global_best"],
                   rule["headroom"]["max_ratio_vs_selector"], rule["no_headroom"]["max_ratio_vs_global_best"],
                   rule["no_headroom"]["max_ratio_vs_selector"]):
        assert f"<= {number:g}" in F.GATE or f"<= {number}" in F.GATE, number   # the sentence names every limit
    # The original gate, kept as a reading: idea 40's sentence and thresholds.
    original = CFG["original_gate"]
    assert original["sentence"] == F.H.GATE
    assert original["max_ratio_vs_global_best"] == HOST_CFG["gate_max_ratio_vs_global_best"] == 0.985
    assert original["max_ratio_vs_selector"] == HOST_CFG["gate_max_ratio_vs_selector"] == 1.0
    assert [(c.metric, c.threshold) for c in F.H.GATE_SPEC.criteria] == [("ratio_vs_global_best", 0.985), ("ratio_vs_selector", 1.0)]
    assert "gate_proposal" not in CFG and "gate_max_ratio_vs_global_best" not in CFG


def test_readme_and_plan_say_the_proposal_is_the_gate():
    readme = (IDEA / "README.md").read_text(encoding="utf-8")
    plan = (PLAYGROUND.parent / ".ignore" / "implementation" / "plan_selection_calibrated_fallback.md").read_text(encoding="utf-8")
    for text in (readme, plan):
        assert "owner proposal accepted, item 64" in text
        assert "2026-11-16" in text
        assert "owner to confirm" not in text.lower()


def test_stages_seeds_and_folds_are_idea_40s():
    assert [s.name for s in F.PIPE.stages] == ["pins", "poses", "select", "train", "calibrate", "score", "timing", "summary"]
    assert F.SPLITS == tuple(HOST_CFG["splits"]) and F.K == HOST_CFG["knn"]["k"]
    assert F.PIPE.params.common["seeds"] == [1337, 7, 42]
    assert F.PIPE.params.full["views"] == 1000 and F.PIPE.params.full["rays"] == 64 and F.PIPE.params.full["epochs"] == 60


def test_config_pins_are_empty_or_sha256_and_name_real_inputs():
    assert CFG["pins"], "the config has no pins"
    for name, value in CFG["pins"].items():
        assert re.fullmatch(r"(|[0-9a-f]{64})", value), name
        assert value == "" or re.fullmatch("[0-9a-f]{64}", value), f"{name}: pins are filled by the main session, not here"  # filled by the main session 2026-11-16
        if not name.startswith("build-variants/"):
            assert (PLAYGROUND.parent / name).is_file(), name
    F.check_pins()
    pinned = F.PIPE.params.common["pinned_sha256"]
    assert set(CFG["pins"]) <= set(pinned)
    assert pinned[D.TOOL_REL] in ("absent",) or re.fullmatch(r"[0-9a-f]{64}", pinned[D.TOOL_REL])
    assert D.TOOL_REL in CFG["pins"]


def test_config_grids_and_tables():
    g = F.grids()
    assert math.inf in g["knn_max_dist"] and -1.0 in g["net_min_gain"] and 0.0 in g["net_min_gain"]
    assert all(v >= 1 for v in g["table_min_views"]) and all(0.0 < v <= 1.0 for v in g["knn_min_margin"])
    assert CFG["table"]["bands"] <= 6 and CFG["baked_table"]["bands"] <= 6
    p = CFG["gate_rule"]
    assert p["headroom"]["max_ratio_vs_global_best"] == CFG["original_gate"]["max_ratio_vs_global_best"]
    assert p["no_headroom"]["max_ratio_vs_selector"] <= 1.0


def test_threshold_text():
    assert F._threshold_text({"table_min_views": None, "knn_min_margin": None, "knn_max_dist": 0.0, "net_min_gain": None}) == \
        "table never; kNN never; network never"
    text = F._threshold_text({"table_min_views": 5.0, "knn_min_margin": 0.6, "knn_max_dist": None, "net_min_gain": 0.01})
    assert text == "table >= 5 views; kNN margin >= 0.6, dist <= any; network gain >= 0.01"


class _Poses:
    def __init__(self, directions, radii, shells):
        self.directions, self.radii, self.shells = directions, radii, shells
        self.view_ids = np.arange(len(radii))


class _Table:
    def __init__(self, costs):
        self.entrants = ("a", "b")
        self.costs = costs
        self.winner = costs.argmin(axis=1)
        self.global_best_costs = costs[:, 1]


class _Folds:
    def __init__(self, train, calibration, test):
        self.train, self.calibration, self.test = train, calibration, test


def _toy():
    """36 directions x 6 shells. Entrant 0 is cheap for x > 0, entrant 1 for x <= 0. Every third direction is
    held out, every third (offset 1) calibrates."""
    angles = np.arange(36) * 2.0 * np.pi / 36 + 0.05
    ring = np.stack([np.cos(angles), 0.2 * np.sin(3 * angles), np.sin(angles)], axis=1)
    ring = ring / np.linalg.norm(ring, axis=1, keepdims=True)
    radii_of_shell = np.array([0.4, 0.6, 1.0, 2.0, 4.0, 8.0])
    directions = np.tile(ring, (6, 1))
    shells = np.repeat(np.arange(6), 36)
    radii = radii_of_shell[shells]
    costs = np.where(directions[:, [0]] > 0, [[5.0, 10.0]], [[10.0, 5.0]]) * radii[:, None]
    which = np.tile(np.arange(36) % 3, 6)
    rows = np.arange(len(radii))
    return _Poses(directions, radii, shells), _Table(costs), _Folds(rows[which == 2], rows[which == 1], rows[which == 0])


def test_prepare_signals_and_baked_table_end_to_end():
    poses, table, folds = _toy()
    # A stand-in for the network's output (a test fixture, never a flow result): right about the side of x.
    logits_of = lambda enc: np.stack([4.0 * enc[:, 0], -4.0 * enc[:, 0]], axis=1)  # noqa: E731
    unit = F.prepare(poses, table, folds, logits_of(F.C.encode_poses(poses)))
    assert unit["keys"].max() < len(unit["answers"]) == 6 * 16 * 3
    assert unit["counts"].sum() == len(folds.train) and unit["train_views_without_winner"] == 0
    temp = CP.fit_temperature(unit["logits"][folds.calibration], table.winner[folds.calibration])
    sig = F.signals_for(unit, table, folds.calibration, temp["temperature"])
    report = CP.fit_thresholds(sig, table.costs[folds.calibration], unit["best_single"], F.grids())
    assert report["cost_chain"] <= report["cost_best_single"]
    thresholds = CP.thresholds_from_json(report["thresholds"])
    picks, source = CP.chain(F.signals_for(unit, table, folds.test, temp["temperature"]), thresholds, unit["best_single"])
    scored = CP.score(picks, source, table.costs[folds.test], table.global_best_costs[folds.test],
                      unit["logits"][folds.test].argmax(axis=1), unit["best_single"], poses.shells[folds.test])
    assert scored["ratio_vs_best_single"] < 0.8 and scored["unmeasured_choices"] == 0
    assert sum(scored["paths"][n]["share"] for n in CP.SOURCES) == pytest.approx(1.0)

    baked = F.bake_table(unit, table, poses, logits_of, temp["temperature"], thresholds)
    assert len(baked.entries) == 6 * 64 * 6 and baked.entries.min() >= 0   # the chain always ends at an answer
    baked_picks, hit = D.lookup(baked, unit["dirs"][folds.test], unit["log_r"][folds.test], unit["best_single"])
    assert hit.all() and (baked_picks == picks).mean() > 0.8


def test_summary_lines_render_without_timing_and_with_it():
    poses, table, folds = _toy()
    unit_scores = CP.score(np.zeros(4, np.int64), np.array([0, 1, 2, 3]), np.array([[1.0, 2.0]] * 4), np.full(4, 2.0),
                           np.zeros(4, np.int64), 1, np.array([0, 0, 1, 1]))
    keep = {k: v for k, v in unit_scores.items() if k not in ("entrants", "sources", "chosen_costs")}
    keep["baked"] = {"keys": 2304, "ratio_vs_global_best": 0.5, "ratio_vs_chain": 1.0, "ratio_vs_best_single": 0.5,
                     "agreement_with_chain": 1.0, "unmeasured_choices": 0}
    keep["reliability_heldout"] = {"ece_raw": 0.2, "ece_temperature": 0.1, "brier_raw": 0.2, "brier_temperature": 0.15,
                                   "brier_isotonic": 0.14}
    fit = {"best_single_name": "b", "temperature": {"temperature": 1.5, "nll_before": 0.9, "nll_after": 0.7},
           "reliability_calibration": {"ece_raw": 0.2, "ece_temperature": 0.05},
           "fit": {"thresholds": {"table_min_views": 5.0, "knn_min_margin": None, "knn_max_dist": 0.0, "net_min_gain": 0.0},
                   "cost_chain": 50.0, "cost_best_single": 100.0}}
    results = {s: {"7": keep} for s in F.SPLITS}
    fitted = {s: {"7": fit} for s in F.SPLITS}
    rows = CP.gate_rows(results, F.SPLITS, [7], CFG["gate_rule"])
    original = CP.original_reading(results, F.SPLITS, [7], CFG["original_gate"])
    lines = F.summary_lines("quick", "141_x", results, fitted, {}, [7], "**Verdict: FAIL**", rows, original, {"f": "abc"})
    text = "\n".join(lines)
    assert "not measured: the timing stage has no result" in text and "Original gate reading (idea 40's, not the verdict)" in text
    assert "The deciding limits per unit" in text and "owner proposal accepted, item 64" in text
    ns = {f"net_t{t}": 900.0 * t for t in F.THREADS}
    ns.update({f"netbatch_t{t}": 50.0 * t for t in F.THREADS})
    ns.update({"knn": 3000.0, "table": 5.0, "single": 1.0})
    counted = {"available": True,
               "chain": D.counted_ratio([100.0], [0], [200.0], 1, np.array([1e-5, 1e-5]), 3905.0, 1.0),
               "baked": {"available": False, "reason": "a choice has no measured cost"}}
    timing = {f"{s}_seed7": {"ns_per_view": ns, "baked_ns_per_view": 4.0, "threads_picked_per_view": 1,
                             "threads_picked_batched": 1, "chain_decision_ns": 3905.0,
                             "net_answers_differing_from_python": {"net_t1": 0}, "counted": counted} for s in F.SPLITS}
    text = "\n".join(F.summary_lines("full", "141_x", results, fitted, timing, [7], "**Verdict: FAIL**", rows, original, {}))
    assert "| chain |" in text and "not available: a choice has no measured cost" in text
    for line in text.splitlines():   # every table row has as many cells as its header
        if line.startswith("| interleaved | 7 | chain"):
            assert line.count("|") == 9


def test_no_random_draws_in_this_ideas_scripts():
    for name in ("calibrated_policy.py", "decision_timing.py", "run_flow.py"):
        source = (IDEA / "scripts" / name).read_text(encoding="utf-8")
        assert "np.random" not in source and "import random" not in source, name


def test_tool_source_matches_the_python_contract():
    source = (IDEA / "cpp" / "src" / "nosp_x141_decision_timing.cpp").read_text(encoding="utf-8")
    assert ",".join(D.SUMMARY_COLUMNS) in source and ",".join(D.PHASE_COLUMNS) in source
    for flag in ("--poses", "--rows", "--arm", "--onnx", "--in-name", "--out-name", "--out-dim", "--temperature",
                 "--knn-keys", "--knn-labels", "--knn-rows", "--table", "--fallback", "--warmup", "--repeats", "--inner",
                 "--order-seed", "--out", "--dump-answers", "--self-check"):
        assert f'"{flag}"' in source, flag
    for kind in D.ARM_KINDS:
        assert f'"{kind}"' in source, kind
    assert '"_answers_"' in source and "ORT_ENABLE_ALL" in source and "SetIntraOpNumThreads" in source
    assert Path(D.TOOL_REL).name == "nosp_x141_decision_timing.exe"
    cmake = (IDEA / "cpp" / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "nosp_x141_decision_timing" in cmake and "add_subdirectory" not in cmake.replace("never add_subdirectory'd", "")
