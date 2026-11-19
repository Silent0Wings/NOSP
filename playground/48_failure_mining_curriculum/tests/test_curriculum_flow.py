"""
Unit tests for idea 48's flow logic (plan Stage 3 Item 1): a held-out view can never enter the hardness
folds, weights are capped and normalized, the decile is fixed by the control, and the config and the gate
declaration are the plan's. Costs here are stand-ins: the tests check wiring, and numbers never leave
them. No C++ binary and no training; test_curriculum_tools.py runs the same logic against the real ones.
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

import mine_hardness as M  # noqa: E402
import run_flow as flow  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

TRAIN, HELDOUT = list(range(0, 20)), [20, 21, 22, 23]


def _unit_costs(fit, fold, index):
    """Stand-in tool: cost and label by view id."""
    return {v: (2.0 + v, 1.0 + v) for v in fold}


# -- folds ------------------------------------------------------------------------------

def test_folds_partition_the_training_views():
    folds = M.split_folds(TRAIN, 5, 7)
    assert len(folds) == 5 and sorted(v for f in folds for v in f) == TRAIN
    assert max(map(len, folds)) - min(map(len, folds)) <= 1


def test_folds_follow_the_seed_and_repeat():
    assert M.split_folds(TRAIN, 5, 7) == M.split_folds(TRAIN, 5, 7)
    assert M.split_folds(TRAIN, 5, 7) != M.split_folds(TRAIN, 5, 42)


@pytest.mark.parametrize("views, folds", [([0, 1], 3), ([0, 1, 2], 1), ([0, 0, 1], 2)])
def test_folds_refuse_what_they_cannot_cut(views, folds):
    with pytest.raises(ValueError):
        M.split_folds(views, folds, 1)


# -- hardness ---------------------------------------------------------------------------

def test_a_held_out_view_can_never_enter_the_hardness_folds():
    seen = []

    def spy(fit, fold, index):
        seen.append((set(fit), set(fold)))
        return _unit_costs(fit, fold, index)

    M.out_of_fold_hardness(TRAIN, 5, 7, heldout=HELDOUT, fold_cost=spy)
    assert len(seen) == 5
    for fit, fold in seen:
        assert not (fit | fold) & set(HELDOUT)


def test_a_held_out_view_among_the_training_views_is_refused():
    def never(fit, fold, index):
        raise AssertionError("nothing may be trained")

    with pytest.raises(ValueError, match="held-out"):
        M.out_of_fold_hardness(TRAIN + [20], 5, 7, heldout=HELDOUT, fold_cost=never)


def test_a_view_is_never_scored_by_a_model_that_trained_on_it():
    scored = []

    def spy(fit, fold, index):
        assert not set(fit) & set(fold)
        assert set(fit) | set(fold) == set(TRAIN)
        scored.extend(fold)
        return _unit_costs(fit, fold, index)

    M.out_of_fold_hardness(TRAIN, 5, 7, heldout=HELDOUT, fold_cost=spy)
    assert sorted(scored) == TRAIN  # each view exactly once


def test_changing_the_held_out_list_cannot_change_hardness():
    one = M.out_of_fold_hardness(TRAIN, 5, 7, heldout=HELDOUT, fold_cost=_unit_costs)
    two = M.out_of_fold_hardness(TRAIN, 5, 7, heldout=[99, 100], fold_cost=_unit_costs)
    assert np.array_equal(one, two)


def test_hardness_is_model_over_label_in_sorted_view_order():
    got = M.out_of_fold_hardness([9, 3, 5, 1], 2, 7, heldout=[], fold_cost=_unit_costs)
    assert got.tolist() == [(2.0 + v) / (1.0 + v) for v in (1, 3, 5, 9)]


def test_a_fold_returning_other_views_is_refused():
    def short(fit, fold, index):
        return {v: (2.0, 1.0) for v in list(fold)[1:]}

    with pytest.raises(ValueError, match="fold 0"):
        M.out_of_fold_hardness(TRAIN, 5, 7, heldout=[], fold_cost=short)


@pytest.mark.parametrize("cost, label", [(float("nan"), 1.0), (1.0, float("inf")), (0.0, 1.0), (1.0, 0.0), (-1.0, 1.0)])
def test_an_unmeasured_cost_is_refused(cost, label):
    def bad(fit, fold, index):
        return {v: (cost, label) for v in fold}

    with pytest.raises(ValueError, match="measured"):
        M.out_of_fold_hardness(TRAIN, 5, 7, heldout=[], fold_cost=bad)


# -- weights ----------------------------------------------------------------------------

def test_weights_are_normalized_and_follow_the_excess():
    out = M.weights(np.array([1.1, 1.2, 1.3, 1.4]), 3.0)
    assert out.mean() == pytest.approx(1.0)
    assert out == pytest.approx([0.4, 0.8, 1.2, 1.6])


def test_weights_are_capped_and_stay_normalized():
    rng = np.random.default_rng(3)
    hardness = np.concatenate([1.0 + rng.random(30) * 0.1, [5.0, 9.0, 40.0]])
    out = M.weights(hardness, 2.5)
    assert out.max() == pytest.approx(2.5) and (out <= 2.5 + 1e-12).all()
    assert out.mean() == pytest.approx(1.0)
    assert (out[-3:] == 2.5).all()


def test_redistribution_past_the_cap_caps_again():
    # The huge view's surplus lifts the next view past the cap, whose own surplus goes to the rest.
    out = M.weights(np.array([1.1, 1.1, 1.1, 1.1, 1.5, 1000.0]), 1.5)
    assert out == pytest.approx([0.75, 0.75, 0.75, 0.75, 1.5, 1.5])


def test_weights_keep_the_order_of_hardness_below_the_cap():
    hardness = np.array([1.05, 1.5, 1.2, 1.3, 1.1])
    out = M.weights(hardness, 3.0)
    assert np.argsort(out).tolist() == np.argsort(hardness).tolist()


def test_a_view_at_or_below_its_label_tree_gets_no_weight():
    out = M.weights(np.array([0.9, 1.0, 1.2, 1.2, 1.2]), 3.0)
    assert out[:2].tolist() == [0.0, 0.0]
    assert out.mean() == pytest.approx(1.0)


def test_weights_leave_hardness_unchanged():
    hardness = np.array([1.1, 1.2, 1.3])
    M.weights(hardness, 3.0)
    assert hardness.tolist() == [1.1, 1.2, 1.3]


@pytest.mark.parametrize("hardness, cap", [
    ([0.9, 1.0, 0.8, 0.95], 3.0),         # nothing is hard
    ([1.5, 1.0, 1.0, 1.0, 1.0], 3.0),     # one view of five cannot hold a mean of 1 under 3
    ([1.2, 1.3], 1.0),                    # a cap of 1 only makes the uniform weights
    ([], 3.0),
    ([1.2, float("nan")], 3.0),
])
def test_weights_refuse_what_cannot_be_capped_and_normalized(hardness, cap):
    with pytest.raises(ValueError):
        M.weights(np.array(hardness, np.float64), cap)


# -- the decile -------------------------------------------------------------------------

def test_decile_is_the_controls_costliest_views():
    control = {v: float(v) for v in range(60)}
    assert M.worst_decile(control) == list(range(54, 60))


def test_decile_is_fixed_by_the_control_alone():
    control = {v: float(v) for v in range(20)}
    decile = M.worst_decile(control)
    curriculum = {v: 1000.0 - v for v in range(20)}  # ranks the views the other way round
    assert M.worst_decile(control) == decile == [18, 19]
    assert M.worst_decile(curriculum) != decile


@pytest.mark.parametrize("views, size", [(6, 1), (10, 1), (11, 2), (60, 6), (61, 7), (3, 1)])
def test_decile_size_rounds_up_and_is_never_empty(views, size):
    assert len(M.worst_decile({v: 1.0 for v in range(views)})) == size


def test_decile_ties_go_to_the_lowest_view():
    assert M.worst_decile({v: 1.0 for v in range(20)}) == [0, 1]


def test_pooled_ratio_reads_only_the_views_given_and_needs_both_arms():
    a, b = {0: 1.0, 1: 3.0, 2: 100.0}, {0: 2.0, 1: 2.0, 2: 1.0}
    assert M.pooled_ratio_on(a, b, [0, 1]) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        M.pooled_ratio_on(a, {0: 1.0}, [0, 1])
    with pytest.raises(ValueError):
        M.pooled_ratio_on(a, b, [])


# -- the config and the gate ------------------------------------------------------------

def test_config_records_the_plan(tmp_path):
    cfg = M.load_config()
    assert cfg.split_seed == 1337 and cfg.worst_decile_fraction == 0.1
    assert cfg.max_ratio_vs_control == 0.99 and cfg.max_worst_decile_ratio == 0.97
    raw = json.loads(M.CONFIG.read_text(encoding="utf-8"))

    def write(**change):
        path = tmp_path / "cfg.json"
        path.write_text(json.dumps({**raw, **change}), encoding="utf-8")
        return path

    assert M.load_config(write()) == cfg
    for bad in ({"levels": 4}, {"label_depth": 4}, {"arms": ["control"]}, {"gate_arm": "control"}, {"folds": 1},
                {"weight_cap": 1.0}, {"weighting": "uniform"}, {"worst_decile_fraction": 0.2}):
        with pytest.raises(ValueError):
            M.load_config(write(**bad))


def test_gate_is_the_plans_sentence_and_spec():
    plan = IDEA.parents[1] / ".ignore" / "implementation" / "plan_failure_mining_curriculum.md"
    if plan.is_file():
        assert flow.GATE in plan.read_text(encoding="utf-8")
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert not spec.baseline_nested
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [("ratio_vs_control", "<=", 0.99), ("worst_decile_ratio", "<=", 0.97)]
    assert spec_consistency_errors(
        {"quantifier": spec.quantifier, "unit": spec.unit, "quantifier_phrase": spec.quantifier_phrase,
         "criteria": [{"metric": c.metric, "op": c.op, "threshold": c.threshold} for c in spec.criteria]}, flow.GATE) == []


def _row(seed, pooled, tail):
    return {"unit": f"seed {seed}", "ratio_vs_control": pooled, "worst_decile_ratio": tail}


@pytest.mark.parametrize("rows, verdict", [
    ([_row(1, 0.99, 0.97), _row(2, 0.98, 0.96), _row(3, 0.9, 0.9)], "PASS"),
    ([_row(1, 0.991, 0.9), _row(2, 0.9, 0.9), _row(3, 0.9, 0.9)], "FAIL"),   # pooled fails on one seed
    ([_row(1, 0.9, 0.971), _row(2, 0.9, 0.9), _row(3, 0.9, 0.9)], "FAIL"),   # the tail fails on one seed
])
def test_gate_needs_both_criteria_on_every_seed(rows, verdict):
    assert flow.GATE_SPEC.evaluate(rows, expected=3).verdict == verdict


def test_only_decide_gate_decides_and_no_helper_is_named_decide():
    for name in ("run_flow.py", "mine_hardness.py", "train_weighted.py"):
        tree = ast.parse((IDEA / "scripts" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                assert node.name != "decide", f"{name}:{node.lineno}"
            if isinstance(node, ast.Call):
                called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                assert called != "decide", f"{name}:{node.lineno}"


def test_flow_declares_the_plans_shape_and_params():
    params = flow.PIPE.params
    assert params.common["seeds"] == [1337, 7, 42]
    assert params.common["shells"] is None
    assert (params.full["views"], params.full["rays"], params.full["epochs"], params.full["views_holdout"]) == (240, 64, 60, 60)
    assert [s.name for s in flow.PIPE.stages] == ["dataset", "labels", "train_control", "mine", "train_curriculum", "rollouts",
                                                  "score_arms", "parity", "summary"]
    assert set(params.common["pinned_sha256"]) == set(flow.PINNED)


def test_same_views_refuses_a_missing_view():
    with pytest.raises(flow.fc.StepFailed):
        flow._same_views({1: 0.0}, [1, 2], "x")
