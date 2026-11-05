"""
Idea 45: the schedules, the tuning, the gate rows and the flow's declaration, on hand-written
fixtures. Costs here only check the logic; nothing reaches a report.
"""
from __future__ import annotations

import ast
import itertools
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import coherence_policy as P  # noqa: E402
import run_flow as RF  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

PLAN = IDEA.parents[1] / ".ignore" / "implementation" / "plan_per_view_selection_temporal_coherence.md"


def seeded_costs(seed, frames=6, entrants=3):
    """A deterministic small table."""
    state = seed
    rows = []
    for _ in range(frames):
        row = []
        for _ in range(entrants):
            state = (state * 1103515245 + 12345) % 2147483648
            row.append(1.0 + state % 100)
        rows.append(row)
    return np.array(rows, np.float64)


def brute_force(costs, penalty):
    """The lowest objective over every schedule."""
    frames, entrants = costs.shape
    best = math.inf
    for schedule in itertools.product(range(entrants), repeat=frames):
        s = np.array(schedule)
        best = min(best, costs[np.arange(frames), s].sum() + penalty * P.switches(s))
    return best


# -- switches --------------------------------------------------------------------------

def test_switches_counts_changes_and_not_the_first_frame():
    assert P.switches(np.array([0, 0, 0])) == 0
    assert P.switches(np.array([1])) == 0
    assert P.switches(np.array([0, 1, 1, 2, 0])) == 3


def test_run_switches_ignores_the_step_between_runs():
    schedule = np.array([0, 0, 1, 1, 2, 2])
    assert P.switches(schedule) == 2
    assert P.run_switches(schedule, [0, 2, 4, 6]) == 0
    assert P.run_switches(schedule, [0, 2, 6]) == 1


@pytest.mark.parametrize("offsets", [[0], [1, 6], [0, 5], [0, 3, 3, 6], [0, 7]])
def test_offsets_that_do_not_partition_are_refused(offsets):
    with pytest.raises(ValueError):
        P.run_switches(np.zeros(6, np.int64), offsets)


# -- hysteresis --------------------------------------------------------------------------

def test_hysteresis_margin_zero_is_the_argmax_without_ties():
    scores = np.array([[3.0, 1.0], [1.0, 2.0], [5.0, 1.0], [1.0, 1.5]])
    assert np.array_equal(P.hysteresis(scores, 0.0), np.argmax(scores, axis=1))


def test_hysteresis_keeps_the_current_structure_inside_the_margin():
    scores = np.array([[2.0, 0.0], [1.0, 1.5], [0.0, 2.0], [1.0, 2.0]])
    # frame 1: 1.5 - 1.0 = 0.5 stays; frame 2: 2.0 - 0.0 = 2 > 1 leaves; frame 3: on 1, which is best
    assert P.hysteresis(scores, 1.0).tolist() == [0, 0, 1, 1]


def test_hysteresis_leaves_only_above_the_margin_not_at_it():
    scores = np.array([[1.0, 0.0], [0.0, 1.0]])
    assert P.hysteresis(scores, 1.0).tolist() == [0, 0]
    assert P.hysteresis(scores, 0.999).tolist() == [0, 1]


def test_hysteresis_takes_the_frames_best_when_it_leaves():
    scores = np.array([[2.0, 0.0, 0.0], [0.0, 3.0, 5.0]])
    assert P.hysteresis(scores, 1.0).tolist() == [0, 2]


def test_hysteresis_is_online_a_later_frame_changes_no_earlier_choice():
    scores = seeded_costs(11, frames=30, entrants=4)
    whole = P.hysteresis(scores, 20.0)
    for t in (1, 5, 17, 29):
        assert np.array_equal(P.hysteresis(scores[:t], 20.0), whole[:t])


def test_a_large_margin_never_leaves_frame_zeros_best():
    scores = seeded_costs(5, frames=30, entrants=4)
    assert P.switches(P.hysteresis(scores, 1e9)) == 0


def test_a_larger_margin_never_adds_switches_here():
    scores = seeded_costs(9, frames=200, entrants=4)
    counts = [P.switches(P.hysteresis(scores, m)) for m in (0.0, 10.0, 40.0, 80.0, 200.0)]
    assert counts == sorted(counts, reverse=True) and counts[0] > counts[-1] == 0


@pytest.mark.parametrize("scores,margin", [(np.zeros((0, 2)), 0.0), (np.zeros(3), 0.0), (np.array([[1.0, math.nan]]), 0.0),
                                           (np.zeros((2, 2)), -1.0), (np.zeros((2, 2)), math.nan), (np.zeros((2, 2)), math.inf)])
def test_hysteresis_refuses_bad_input(scores, margin):
    with pytest.raises(ValueError):
        P.hysteresis(scores, margin)


# -- viterbi -----------------------------------------------------------------------------

def test_viterbi_zero_penalty_equals_the_per_frame_argmin():
    costs = seeded_costs(3, frames=200, entrants=4)
    assert np.array_equal(P.viterbi(costs, 0.0), np.argmin(costs, axis=1))


def test_viterbi_zero_penalty_matches_argmin_on_ties():
    costs = np.array([[1.0, 1.0], [2.0, 1.0], [1.0, 1.0], [1.0, 2.0], [3.0, 3.0]])
    assert np.array_equal(P.viterbi(costs, 0.0), np.argmin(costs, axis=1))


def test_viterbi_very_large_penalty_yields_one_constant_structure():
    costs = seeded_costs(4, frames=100, entrants=4)
    schedule = P.viterbi(costs, 1e12)
    assert P.switches(schedule) == 0
    assert schedule[0] == int(np.argmin(costs.sum(axis=0)))


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("penalty", [0.0, 5.0, 37.0, 500.0])
def test_viterbi_reaches_the_brute_force_optimum(seed, penalty):
    costs = seeded_costs(seed)
    s = P.viterbi(costs, penalty)
    assert P.chosen_costs(costs, s).sum() + penalty * P.switches(s) == pytest.approx(brute_force(costs, penalty))


def test_viterbi_switches_fall_as_the_penalty_rises():
    costs = seeded_costs(8, frames=300, entrants=4)
    counts = [P.switches(P.viterbi(costs, x)) for x in (0.0, 5.0, 50.0, 500.0, 1e9)]
    assert counts == sorted(counts, reverse=True) and counts[0] > counts[-1] == 0


def test_viterbi_never_takes_an_entrant_with_no_measured_cost():
    costs = np.array([[1.0, math.inf], [math.inf, 1.0], [1.0, math.inf]])
    assert P.viterbi(costs, 1e6).tolist() == [0, 1, 0]


def test_viterbi_holds_a_column_with_a_gap_only_when_it_can():
    costs = np.array([[1.0, 2.0], [math.inf, 2.0], [1.0, 2.0]])
    assert P.viterbi(costs, 100.0).tolist() == [1, 1, 1]


@pytest.mark.parametrize("costs,penalty", [(np.zeros((0, 2)), 0.0), (np.zeros(3), 0.0), (np.array([[1.0, math.nan]]), 0.0),
                                           (np.array([[1.0, 2.0], [math.inf, math.inf]]), 0.0), (np.ones((2, 2)), -1.0),
                                           (np.ones((2, 2)), math.nan), (np.ones((2, 2)), math.inf)])
def test_viterbi_refuses_bad_input(costs, penalty):
    with pytest.raises(ValueError):
        P.viterbi(costs, penalty)


def test_runs_restart_their_schedule():
    costs = np.array([[1.0, 9.0], [1.0, 9.0], [9.0, 1.0], [9.0, 1.0]])
    assert P.viterbi_runs(costs, 1e9, [0, 2, 4]).tolist() == [0, 0, 1, 1]
    assert P.hysteresis_runs(-costs, 1e9, [0, 2, 4]).tolist() == [0, 0, 1, 1]


def test_bound_violations_finds_a_schedule_below_a_false_bound():
    costs = np.array([[1.0, 9.0], [9.0, 1.0]])
    true_bound = P.viterbi(costs, 1.0)
    assert P.bound_violations(costs, [0, 2], true_bound, np.array([0, 0]), 1.0) == []
    assert P.bound_violations(costs, [0, 2], np.array([0, 0]), true_bound, 1.0) == [0]


# -- tuning ----------------------------------------------------------------------------

def tuning_path():
    """Selector noise of 1 logit makes 4 switches between structures that cost almost the same; a
    costly stretch needs a change of 3 logits, which margin 4 refuses to follow."""
    logits = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 3.0], [0.0, 3.0], [0.0, 3.0]])
    costs = np.array([[100.0, 100.5], [100.5, 100.0], [100.0, 100.5], [100.5, 100.0], [100.0, 100.5], [200.0, 100.0], [200.0, 100.0], [200.0, 100.0]])
    return logits, costs, [0, len(costs)]


def test_tune_takes_the_fewest_switches_within_the_cost_limit():
    best, report = P.tune_margin([0.0, 2.0, 4.0], [tuning_path()], 1.005)
    assert [r["switches"] for r in report] == [5, 1, 0]
    assert [r["eligible"] for r in report] == [True, True, False]
    assert best == 1


def test_tune_can_fall_back_to_the_raw_selector():
    best, report = P.tune_margin([0.0, 2.0, 4.0], [tuning_path()], 1.0)
    assert report[0]["worst_cost_ratio"] == 1.0
    assert best == 0


def test_tune_takes_the_smaller_margin_of_a_tie():
    logits = np.array([[3.0, 0.0], [0.0, 3.0]])
    costs = np.array([[1.0, 1.0], [1.0, 1.0]])
    best, report = P.tune_margin([0.0, 4.0, 8.0], [(logits, costs, [0, 2])], 1.005)
    assert [r["switches"] for r in report] == [1, 0, 0]
    assert best == 1


def test_tune_reads_every_path_and_the_worst_cost_ratio_decides():
    logits, _, _ = free = (np.array([[1.0, 0.0], [0.0, 1.0]]), np.array([[1.0, 1.0], [1.0, 1.0]]), [0, 2])
    costly = (logits, np.array([[1.0, 1.0], [2.0, 1.0]]), [0, 2])
    best, report = P.tune_margin([0.0, 2.0], [free], 1.005)
    assert best == 1
    best, report = P.tune_margin([0.0, 2.0], [free, costly], 1.005)
    assert report[1]["worst_cost_ratio"] == pytest.approx(1.5) and report[1]["eligible"] is False and best == 0


def test_tune_refuses_a_margin_whose_cost_is_not_measured():
    logits = np.array([[1.0, 0.0], [0.0, 1.0]])
    costs = np.array([[1.0, 1.0], [math.inf, 1.0]])
    best, report = P.tune_margin([0.0, 2.0], [(logits, costs, [0, 2])], 1.005)
    assert math.isnan(report[1]["worst_cost_ratio"]) and report[1]["eligible"] is False and best == 0


@pytest.mark.parametrize("margins", [[], [1.0, 2.0], [0.0, 2.0, 1.0], [0.0, 0.0]])
def test_tune_refuses_a_grid_that_does_not_ascend_from_zero(margins):
    with pytest.raises(ValueError):
        P.tune_margin(margins, [tuning_path()], 1.005)


# -- pooling and the gate ----------------------------------------------------------------

def scored(raw_switches, kept_switches, raw_cost, kept_cost):
    return {"raw_switches": raw_switches, "hysteresis_switches": kept_switches, "raw_cost": raw_cost, "hysteresis_cost": kept_cost}


def test_pooled_is_nan_when_a_frame_has_no_measured_cost():
    assert P.pooled(np.array([1.0, 3.0])) == 2.0
    assert math.isnan(P.pooled(np.array([1.0, math.inf])))
    assert math.isnan(P.pooled(np.array([])))
    assert math.isnan(P.ratio(1.0, 0.0)) and math.isnan(P.ratio(math.nan, 1.0))


def test_per_frame_objective_charges_the_penalty_per_frame():
    assert P.per_frame_objective(10.0, 5, 100, 4.0) == pytest.approx(10.2)


def test_gate_rows_pool_seeds_per_path():
    results = {"a": {"seeds": {"1": scored(10, 4, 100.0, 100.0), "2": scored(30, 16, 100.0, 102.0)}}}
    rows = RF.gate_rows(results, ["a"])
    assert rows == [{"unit": "a", "switch_ratio": 0.5, "cost_ratio": pytest.approx(1.01)}]


def test_gate_needs_both_criteria_on_every_path():
    good, slow, costly = scored(10, 5, 100.0, 100.5), scored(10, 6, 100.0, 100.0), scored(10, 2, 100.0, 101.0)
    def verdict(*units):
        names = [f"p{i}" for i in range(len(units))]
        return RF.GATE_SPEC.evaluate(RF.gate_rows({n: {"seeds": {"1": u}} for n, u in zip(names, units)}, names), expected=len(names))
    assert verdict(good, good, good).verdict == "PASS"
    assert verdict(good, good, slow).verdict == "FAIL"
    assert verdict(costly, good, good).verdict == "FAIL"


def test_a_path_with_no_raw_switch_or_no_measured_cost_fails():
    bad = scored(0, 0, 100.0, 100.0)
    unmeasured = scored(10, 2, math.nan, 100.0)
    good = scored(10, 5, 100.0, 100.0)
    rows = RF.gate_rows({"a": {"seeds": {"1": good}}, "b": {"seeds": {"1": bad}}, "c": {"seeds": {"1": unmeasured}}}, ["a", "b", "c"])
    assert math.isnan(rows[1]["switch_ratio"]) and math.isnan(rows[2]["cost_ratio"])
    assert RF.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"


def test_too_few_paths_never_pass():
    good = scored(10, 5, 100.0, 100.0)
    rows = RF.gate_rows({"a": {"seeds": {"1": good}}}, ["a"])
    assert RF.GATE_SPEC.evaluate(rows).verdict != "PASS"


def test_precheck_rate_pools_paths_and_seeds():
    rates = {"a": {"frames": 100, "switches": {"1": 10, "2": 0}}, "b": {"frames": 300, "switches": {"1": 10, "2": 20}}}
    assert RF.precheck_rate(rates, ["a", "b"]) == pytest.approx(40 / 800)
    assert RF.precheck_rate({"a": {"frames": 100, "switches": {"1": 4}}}, ["a"]) < 0.05


# -- the flow's declaration ----------------------------------------------------------------

def test_gate_sentence_and_spec_match_the_plan():
    plan = PLAN.read_text(encoding="utf-8")
    assert RF.GATE in plan
    assert not spec_consistency_errors(RF.GATE_SPEC.to_dict(), RF.GATE)
    assert RF.GATE_SPEC.min_units == 3 and RF.GATE_SPEC.unit == "path" and RF.GATE_SPEC.quantifier == "every"
    assert {c.metric: (c.op, c.threshold) for c in RF.GATE_SPEC.criteria} == {"switch_ratio": ("<=", 0.5), "cost_ratio": ("<=", 1.005)}


def test_config_holds_the_plans_paths_and_precheck():
    assert RF.PATHS == ("great_circle", "front_arc", "revisit")
    assert RF.CFG["precheck_min_switch_rate"] == 0.05
    assert RF.MARGINS[0] == 0.0 and list(RF.MARGINS) == sorted(RF.MARGINS)


def test_no_helper_is_named_decide_and_only_summary_decides():
    tree = ast.parse((IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8"))
    names = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert "decide" not in names and "decide" not in calls and calls.count("decide_gate") == 1


def test_stage_names_are_declared_in_order():
    assert [s.name for s in RF.PIPE.stages] == ["paths", "orbit_poses", "orbit_select", "train", "path_select", "tune", "precheck", "score", "summary"]


def test_every_pin_is_hashed_and_rays_stay_at_or_above_the_real_floor():
    pins = P.pinned_sha256()
    assert set(pins) == set(P.PINNED) and all(len(v) == 64 for v in pins.values())
    assert any("selector_core.py" in k for k in pins) and any("PathPerturber.cpp" in k for k in pins)
    assert RF.PIPE.params.full["rays"] >= 16 and RF.PIPE.params.quick["rays"] >= 16
