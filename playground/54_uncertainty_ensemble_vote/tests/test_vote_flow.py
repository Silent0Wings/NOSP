"""
Unit tests for idea 54's flow logic (plan Stage 3 Item 1): the vote's majority, its deterministic
ties and its disagreement, one member reading as the single model, the shared voted parent, when the
sweep is called, the folds, the threshold choice, the config and the gate declaration. Costs, logits
and trees here are stand-ins: the tests check wiring, and numbers never leave them. No C++ binary;
test_vote_tools.py runs the same logic against the real tools.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as flow  # noqa: E402
import vote_tree as V  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

H = V.H


def _logits(*axes, high=5.0):
    out = np.zeros((len(axes), 3))
    for row, axis in enumerate(axes):
        out[row, axis] = high
    return out


def _vote(axes, ts, leaves=None):
    return V.vote_node(_logits(*axes), np.array(ts), np.array(leaves if leaves is not None else [0.0] * len(axes)))


# -- the vote ---------------------------------------------------------------------------

def test_unanimous_members_do_not_disagree():
    vote = _vote([1, 1, 1], [0.5, 0.5, 0.5])
    assert vote == V.Vote(1, 0.5, 0.0)


def test_t_is_the_mean_of_the_agreeing_members_only():
    vote = _vote([2, 2, 0], [0.2, 0.4, 0.9])
    assert vote.axis == 2 and vote.t == pytest.approx(0.3)


def test_dissent_is_scaled_to_one_at_all_different():
    assert _vote([2, 2, 0], [0.5, 0.5, 0.5]).disagreement == pytest.approx(0.5)
    assert _vote([0, 1, 2], [0.5, 0.5, 0.5]).disagreement == pytest.approx(1.0)


def test_disagreement_is_the_larger_of_dissent_and_the_range_of_t():
    assert _vote([1, 1, 1], [0.1, 0.5, 0.3]).disagreement == pytest.approx(0.4)
    assert _vote([1, 1, 0], [0.4, 0.5, 0.0]).disagreement == pytest.approx(0.5)  # dissent wins
    assert _vote([1, 1, 0], [0.0, 0.9, 0.0]).disagreement == pytest.approx(0.9)  # the range wins


def test_stop_needs_a_strict_majority_and_counts_as_an_option():
    assert _vote([0, 0, 0], [0.5] * 3, [0.9, 0.9, 0.1]) == V.Vote(None, 0.0, 0.5)
    vote = _vote([0, 0, 0], [0.5] * 3, [0.9, 0.1, 0.1])
    assert vote.axis == 0 and vote.disagreement == pytest.approx(0.5)
    assert V.vote_node(_logits(1, 1), np.array([0.5, 0.5]), np.array([0.9, 0.1])).axis == 1  # 1 of 2 is no majority


def test_a_three_way_tie_goes_to_the_highest_mean_probability():
    logits = np.array([[3.0, 2.9, 0.0], [0.0, 3.0, 2.9], [0.0, 2.9, 3.0]])  # one vote each, y the most probable overall
    vote = V.vote_node(logits, np.array([0.1, 0.2, 0.3]), np.zeros(3))
    assert vote.axis == 1 and vote.t == pytest.approx(0.2) and vote.disagreement == pytest.approx(1.0)


def test_tie_breaking_is_deterministic_down_to_the_lowest_axis():
    # All three axes are tied on votes and on mean probability.
    logits = np.array([[3.0, 0.0, 0.0], [0.0, 3.0, 0.0], [0.0, 0.0, 3.0]])
    votes = {V.vote_node(logits, np.array([0.1, 0.2, 0.3]), np.zeros(3)) for _ in range(5)}
    assert votes == {V.Vote(0, 0.1, 1.0)}
    # The members' order does not change it.
    assert V.vote_node(logits[::-1], np.array([0.3, 0.2, 0.1]), np.zeros(3)) == V.Vote(0, 0.1, 1.0)


@pytest.mark.parametrize("logits, t, leaf", [
    ([1.0, 2.0, 0.5], 0.3, 0.1), ([2.0, 2.0, 0.5], 0.3, 0.1), ([0.0, 0.0, 1.0], 1.7, 0.2), ([0.0, 0.0, 1.0], -0.2, 0.2),
    ([0.0, 1.0, 0.0], 0.6, 0.5), ([0.0, 1.0, 0.0], 0.6, 0.9),
])
def test_one_member_reads_as_the_single_model(logits, t, leaf):
    vote = V.vote_node(np.array([logits]), np.array([t]), np.array([leaf]))
    single = H.decode_split(np.array(logits), t, leaf, 3)
    assert vote.disagreement == 0.0
    if single is None:
        assert vote.axis is None
    else:
        assert H.Split(3, vote.axis, vote.t) == single


def test_a_non_finite_value_is_refused():
    with pytest.raises(ValueError):
        _vote([0, 0, 0], [0.5, float("nan"), 0.5])


# -- trees ------------------------------------------------------------------------------

RECORD = np.dtype([("slot", "<u4"), ("depth", "<u4"), ("refused", "<u4"), ("parentRow", "<i4"), ("triCount", "<u4"), ("rayCount", "<u4")])


def _records(*rows):
    return np.array(list(rows), RECORD)


def _fake_walk(calls=None, refused=()):
    """Stand-in walk: a row at a slot gives that slot's two children, unless the slot is `refused`."""
    def walk(rows, views, tag):
        if calls is not None:
            calls.append((tag, [list(r) for r in rows]))
        out = {}
        for view in views:
            present = {int(r[1]) for r in rows if int(r[0]) == view and float(r[3]) >= 0.0}
            row_list = [(0, 0, int(0 in refused), -1, 100, 50)]
            for slot in sorted(present - set(refused)):
                depth = 1 if slot == 0 else 2
                row_list += [(2 * slot + 1, depth, int(2 * slot + 1 in refused), 0, 50, 25),
                             (2 * slot + 2, depth, int(2 * slot + 2 in refused), 0, 50, 25)]
            out[view] = _records(*row_list)
        return out
    return walk


class _Member:
    """Stand-in graph: votes `axis` at `t` for every row, with an optional per-slot axis."""

    def __init__(self, axis=0, t=0.5, leaf=0.0, by_slot=None):
        self.axis, self.t, self.leaf, self.by_slot = axis, t, leaf, by_slot or {}
        self.seen = []

    def run(self, records):
        self.seen.append(records.copy())
        logits = np.zeros((len(records), 3))
        for i, rec in enumerate(records):
            logits[i, self.by_slot.get(int(rec["slot"]), self.axis)] = 5.0
        return logits, np.full(len(records), self.t), np.full(len(records), self.leaf)


def _no_sweep(rows, requests, tag):
    raise AssertionError("nothing may be swept")


def test_one_member_builds_the_single_models_tree():
    member = _Member(by_slot={0: 2, 1: 1, 2: 0}, t=0.25)
    trees = V.build_trees([4, 5], [member], None, None, 2, _fake_walk(), "x")
    single = H.rollout([4, 5], H.model_chooser(member), 2, _fake_walk(), "x")
    assert V.splits_of(trees) == single
    assert H.rows_of(V.splits_of(trees)) == H.rows_of(single)


def test_members_share_the_voted_parent():
    """The third member says otherwise at the root, and still reads the voted root's children."""
    members = [_Member(axis=1, t=0.4), _Member(axis=1, t=0.4), _Member(axis=2, t=0.4)]
    calls = []
    trees = V.build_trees([0], members, None, None, 2, _fake_walk(calls), "x")
    assert calls[1][1] == [[0, 0, 0, 1.0, 0.4, 0.0, 0.0]]  # level 1 walks the voted root, once, for all members
    assert len(calls) == 2
    for member in members:
        assert [len(seen) for seen in member.seen] == [1, 3]
    assert [s.axis for s in trees[0].splits] == [1, 1, 1]


def test_the_vote_alone_never_calls_the_sweep():
    members = [_Member(axis=0), _Member(axis=1), _Member(axis=2)]
    trees = V.build_trees([0], members, None, _no_sweep, 2, _fake_walk(), "x")
    assert trees[0].swept == 0 and V.sweep_rate(trees) == 0.0 and trees[0].disagreements == [1.0, 1.0, 1.0]


def test_a_threshold_needs_a_sweep():
    with pytest.raises(ValueError):
        V.build_trees([0], [_Member()], 0.5, None, 2, _fake_walk(), "x")


def _sweep_answers(axis=2, t=0.75, tri=None, ray=None):
    seen = []

    def sweep(rows, requests, tag):
        seen.append((tag, [list(r) for r in rows], list(requests)))
        return {(v, s): V.SweepAnswer(axis, t, tri if tri is not None else (100 if s == 0 else 50),
                                      ray if ray is not None else (50 if s == 0 else 25), 7.0) for v, s in requests}
    return sweep, seen


def test_a_node_at_the_threshold_is_swept_and_the_sweep_replaces_the_vote():
    members = [_Member(axis=0), _Member(axis=0), _Member(axis=1)]  # dissent 0.5 everywhere
    sweep, seen = _sweep_answers()
    trees = V.build_trees([3], members, 0.5, sweep, 2, _fake_walk(), "x")
    assert [(s.node, s.axis, s.t) for s in trees[3].splits] == [(0, 2, 0.75), (1, 2, 0.75), (2, 2, 0.75)]
    assert trees[3].swept == 3 and trees[3].decided == 3 and V.sweep_rate(trees) == 1.0
    assert seen[0][2] == [(3, 0)] and seen[1][2] == [(3, 1), (3, 2)]
    assert seen[1][1] == [[3, 0, 0, 2.0, 0.75, 0.0, 0.0]]  # the sweep below reads the swept parent
    assert trees[3].sweep_us == [7.0, 7.0, 7.0]


def test_a_node_below_the_threshold_keeps_the_vote():
    members = [_Member(axis=0), _Member(axis=0), _Member(axis=1)]
    trees = V.build_trees([3], members, 0.6, _no_sweep, 2, _fake_walk(), "x")
    assert trees[3].swept == 0 and [s.axis for s in trees[3].splits] == [0, 0, 0]


def test_a_sweep_may_leave_the_node_a_leaf():
    members = [_Member(axis=0), _Member(axis=0), _Member(axis=1)]
    sweep, seen = _sweep_answers(axis=None)
    trees = V.build_trees([3], members, 0.5, sweep, 2, _fake_walk(), "x")
    assert trees[3].splits == [] and trees[3].swept == 1 and trees[3].decided == 1 and len(seen) == 1
    assert H.rows_of(V.splits_of(trees)) == [[3, 0, H.AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]]


def test_a_sweep_on_other_triangles_than_the_walks_is_refused():
    members = [_Member(axis=0), _Member(axis=0), _Member(axis=1)]
    sweep, _ = _sweep_answers(tri=99)
    with pytest.raises(H.TreeMismatch):
        V.build_trees([3], members, 0.5, sweep, 2, _fake_walk(), "x")


def test_a_refused_node_is_not_decided():
    members = [_Member(axis=0)] * 3
    trees = V.build_trees([3], members, None, None, 2, _fake_walk(refused={1}), "x")
    assert trees[3].decided == 2  # the root and node 2


def test_vote_level_adds_each_members_time():
    members = [_Member(), _Member()]
    us = [0.0, 0.0]
    V.vote_level(members, _records((0, 0, 0, -1, 10, 5)), [0], us)
    assert us[0] > 0.0 and us[1] > 0.0


# -- folds ------------------------------------------------------------------------------

def test_folds_partition_the_held_out_views():
    calibration, scored = V.split_heldout([9, 3, 15, 21, 27, 33], 3)
    assert calibration == [3, 21] and scored == [9, 15, 27, 33]
    assert V.split_heldout(range(60), 3)[0] == list(range(0, 60, 3))
    assert len(V.split_heldout(range(60), 3)[1]) == 40


def test_folds_refuse_what_they_cannot_cut():
    with pytest.raises(ValueError):
        V.split_heldout([4], 3)


# -- calibration ------------------------------------------------------------------------

def _trial(threshold, cost, rate):
    return V.Trial(threshold, cost, rate)


def test_threshold_is_the_cheapest_within_the_rate():
    trial, within = V.select_threshold([_trial(0.1, 90.0, 0.5), _trial(0.3, 95.0, 0.2), _trial(0.5, 99.0, 0.1)], 0.2)
    assert trial.threshold == 0.3 and within


def test_threshold_tie_takes_the_one_that_sweeps_less():
    trial, _ = V.select_threshold([_trial(0.3, 95.0, 0.2), _trial(0.5, 95.0, 0.1)], 0.2)
    assert trial.threshold == 0.5


def test_no_threshold_within_the_rate_stands_at_the_highest_and_says_so():
    trial, within = V.select_threshold([_trial(0.1, 90.0, 0.8), _trial(1.0, 99.0, 0.4)], 0.2)
    assert trial.threshold == 1.0 and not within


def test_mean_member_costs_refuses_different_views():
    assert V.mean_member_costs([{1: 2.0, 2: 4.0}, {1: 4.0, 2: 8.0}]) == {1: 3.0, 2: 6.0}
    with pytest.raises(ValueError):
        V.mean_member_costs([{1: 2.0}, {2: 2.0}])


def test_percentiles_of_nothing_measured_are_zero():
    assert V.percentiles_us([]) == (0.0, 0.0)
    assert V.percentiles_us([1.0, 3.0]) == (2.0, pytest.approx(2.98))


def test_share_at_or_above_counts_the_threshold_itself():
    assert V.share_at_or_above([0.0, 0.5, 1.0, 0.5], [0.5, 1.0]) == {0.5: 0.75, 1.0: 0.25}


# -- config and gate --------------------------------------------------------------------

def test_config_records_the_plan():
    cfg = V.load_config()
    assert len(cfg.ensembles) == 3 and all(len(seeds) == 3 for seeds in cfg.ensembles.values())
    assert len(set(cfg.seeds_of(list(cfg.ensembles)))) == 9  # 9 seeds, 3 disjoint ensembles
    assert cfg.ensembles["E1"] == (1337, 7, 42)  # idea 09's seeds
    assert cfg.levels == 2 and cfg.label_depth == 3 and cfg.split_seed == 1337
    assert (cfg.max_ratio_vs_members, cfg.below_ratio_vs_heuristic, cfg.max_sweep_rate) == (0.99, 1.0, 0.2)


@pytest.mark.parametrize("change", [
    {"arms": ["vote"]}, {"gate_arm": "vote"}, {"levels": 4},
    {"ensembles": {"E1": [1, 2, 3], "E2": [3, 4, 5]}}, {"ensembles": {"E1": [1, 2]}},
    {"thresholds": [0.0, 0.5]}, {"thresholds": [0.5, 0.1]}, {"thresholds": [0.5, 1.5]}, {"thresholds": []}, {"calibration_every": 1},
])
def test_config_refuses(tmp_path, change):
    raw = json.loads(V.CONFIG.read_text(encoding="utf-8"))
    raw.update(change)
    path = tmp_path / "c.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        V.load_config(path)


def test_gate_is_the_plans_sentence_and_spec():
    plan = IDEA.parents[1] / ".ignore" / "implementation" / "plan_uncertainty_ensemble_vote.md"
    if plan.is_file():
        assert flow.GATE in plan.read_text(encoding="utf-8")
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "ensemble" and spec.min_units == 3 and spec.model_scored
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [
        ("ratio_vs_members", "<=", 0.99), ("ratio_vs_heuristic", "<", 1.0), ("sweep_rate", "<=", 0.2)]
    assert spec_consistency_errors(
        {"quantifier": spec.quantifier, "unit": spec.unit, "quantifier_phrase": spec.quantifier_phrase,
         "criteria": [{"metric": c.metric, "op": c.op, "threshold": c.threshold} for c in spec.criteria]}, flow.GATE) == []


def _row(name, members, heuristic, rate):
    return {"unit": f"ensemble {name}", "ratio_vs_members": members, "ratio_vs_heuristic": heuristic, "sweep_rate": rate}


@pytest.mark.parametrize("rows, verdict", [
    ([_row(1, 0.99, 0.99, 0.2), _row(2, 0.9, 0.9, 0.1), _row(3, 0.9, 0.5, 0.0)], "PASS"),
    ([_row(1, 0.991, 0.9, 0.1), _row(2, 0.9, 0.9, 0.1), _row(3, 0.9, 0.5, 0.0)], "FAIL"),
    ([_row(1, 0.9, 1.0, 0.1), _row(2, 0.9, 0.9, 0.1), _row(3, 0.9, 0.5, 0.0)], "FAIL"),   # the heuristic is strict
    ([_row(1, 0.9, 0.9, 0.21), _row(2, 0.9, 0.9, 0.1), _row(3, 0.9, 0.5, 0.0)], "FAIL"),
    ([_row(1, 0.9, 0.9, 0.1), _row(2, 0.9, 0.9, 0.1)], "FAIL"),                           # fewer than the plan's three units
    ([_row(1, float("nan"), 0.9, 0.1), _row(2, 0.9, 0.9, 0.1), _row(3, 0.9, 0.5, 0.0)], "FAIL"),
])
def test_gate_needs_every_criterion_on_every_ensemble(rows, verdict):
    assert flow.GATE_SPEC.evaluate(rows).verdict == verdict


def test_only_decide_gate_decides_and_no_helper_is_named_decide():
    for name in ("run_flow.py", "vote_tree.py"):
        tree = ast.parse((IDEA / "scripts" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                assert node.name != "decide", f"{name}:{node.lineno}"
            if isinstance(node, ast.Call):
                called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                assert called != "decide", f"{name}:{node.lineno}"


def test_flow_declares_the_plans_stages_and_params():
    params = flow.PIPE.params
    assert params.common["ensembles"] == ["E1", "E2", "E3"]
    assert len(params.common["seeds"]) == 9
    assert (params.full["views"], params.full["rays"], params.full["epochs"], params.full["views_holdout"]) == (240, 64, 60, 60)
    assert list(flow.PINNED) == list(params.common["pinned_sha256"])
    assert [stage.name for stage in flow.PIPE.stages][1:] == ["labels", "train", "calibrate", "rollouts", "score_arms", "parity", "summary"]


def test_quick_seeds_are_its_ensembles():
    quick = flow.PIPE.params.quick
    assert quick["seeds"] == flow.CFG.seeds_of(quick["ensembles"])


def test_same_views_refuses_a_missing_view():
    with pytest.raises(flow.fc.StepFailed):
        flow._same_views({1: None}, [1, 2], "x")


def test_arm_rows_names_every_model_arm():
    trees = {"members": {"7": [[0]]}, "ensembles": {"E1": {"vote": [[1]], "vote_sweep": [[2]]}}}
    assert flow._arm_rows(trees, ["E1"]) == {"seed7": ("member", "7", [[0]]), "E1_vote": ("vote", "E1", [[1]]),
                                             "E1_vote_sweep": ("vote_sweep", "E1", [[2]])}
