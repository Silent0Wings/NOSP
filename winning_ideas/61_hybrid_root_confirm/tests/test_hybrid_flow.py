"""
Unit tests for idea 47's flow logic (plan Stage 3 Item 2): the root comes from the training views only,
the grid, the rollout with a given root, the heuristic's rule, the config and the gate declaration.
Costs and trees here are stand-ins: the tests check wiring, and numbers never leave them. No C++
binary; test_hybrid_tools.py runs the same logic against the real tools.
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as flow  # noqa: E402
import train_hybrid as H  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

STEPS = 50
TRAIN, HELDOUT = [0, 1, 2], [3, 4]


def _costs(best_of_view=None, base=10.0):
    """One flat cost vector per view, with a cheap candidate where `best_of_view` says."""
    out = {v: np.full(153, base, np.float64) for v in TRAIN + HELDOUT}
    for view, (candidate, cost) in (best_of_view or {}).items():
        out[view][candidate] = cost
    return out


# -- the root ---------------------------------------------------------------------------

def test_root_is_selected_from_training_views_only():
    # Candidate 7 is far the cheapest on the held-out views, candidate 20 on the training views.
    costs = _costs({0: (20, 1.0), 1: (20, 1.0), 2: (20, 1.0), 3: (7, -1000.0), 4: (7, -1000.0)})
    root, pooled = H.select_fixed_root(costs, TRAIN, STEPS)
    assert root.candidate == 20
    assert pooled == 3.0


def test_changing_held_out_costs_cannot_change_the_root():
    costs = _costs({0: (20, 1.0), 1: (30, 2.0), 2: (20, 3.0)})
    root, pooled = H.select_fixed_root(costs, TRAIN, STEPS)
    for view in HELDOUT:
        costs[view] = np.zeros(153)
    assert H.select_fixed_root(costs, TRAIN, STEPS) == (root, pooled)
    for view in HELDOUT:
        costs[view] = np.full(153, np.inf)
    assert H.select_fixed_root(costs, TRAIN, STEPS) == (root, pooled)


def test_root_cost_vectors_reads_only_the_views_asked_for(monkeypatch):
    views = np.zeros(3, [("firstNodeIndex", "<u4")])
    views["firstNodeIndex"] = (0, 1, 2)
    nodes = np.zeros(3, [("isLeaf", "u1"), ("costVector", "<f4", (153,))])
    nodes["isLeaf"][2] = 1  # read, this would be refused
    monkeypatch.setattr(H, "load_hier_dataset", lambda _: (SimpleNamespace(), views, nodes))
    assert set(H.root_cost_vectors(Path("x.hier"), [0, 1])) == {0, 1}
    with pytest.raises(H.TreeMismatch):
        H.root_cost_vectors(Path("x.hier"), [2])


def test_a_held_out_view_is_not_even_read():
    costs = {v: c for v, c in _costs({0: (20, 1.0)}).items() if v in TRAIN}
    assert H.select_fixed_root(costs, TRAIN, STEPS)[0].candidate == 20


def test_the_lowest_pool_wins_not_the_most_wins():
    # Candidate 5 wins two views narrowly, candidate 6 wins one by far.
    costs = _costs({0: (5, 9.0), 1: (5, 9.0), 2: (6, 1.0)})
    assert H.select_fixed_root(costs, TRAIN, STEPS)[0].candidate == 6


def test_a_candidate_rejected_on_one_training_view_cannot_win():
    costs = _costs({0: (9, 1.0), 1: (9, 1.0), 2: (9, np.inf)})
    assert H.select_fixed_root(costs, TRAIN, STEPS)[0].candidate != 9


def test_a_tie_takes_the_lowest_candidate():
    assert H.select_fixed_root(_costs(), TRAIN, STEPS)[0].candidate == 0


def test_no_training_views_and_no_valid_candidate_are_refused():
    with pytest.raises(ValueError):
        H.select_fixed_root(_costs(), [], STEPS)
    with pytest.raises(H.TreeMismatch):
        H.select_fixed_root({v: np.full(153, np.inf) for v in TRAIN}, TRAIN, STEPS)


@pytest.mark.parametrize("candidate, axis, step", [(0, 0, 0), (25, 0, 25), (50, 0, 50), (51, 1, 0), (102, 2, 0), (152, 2, 50)])
def test_the_grid_is_the_evaluators(candidate, axis, step):
    root = H.fixed_root_of(candidate, STEPS)
    assert (root.candidate, root.axis) == (candidate, axis)
    assert root.t == float(np.float32(step) / np.float32(50))  # static_cast<float>(i) / static_cast<float>(50)


def test_a_candidate_off_the_grid_is_refused():
    for candidate in (-1, 153):
        with pytest.raises(ValueError):
            H.fixed_root_of(candidate, STEPS)


def test_t_reaches_the_tools_unchanged():
    for candidate in range(153):
        t = H.fixed_root_of(candidate, STEPS).t
        assert float(np.float32(repr(t))) == t  # --t, parsed by strtof
        assert float(np.float32(f"{t:.9g}")) == t  # a predictions CSV row


def test_root_regret_reads_each_views_own_best():
    costs = _costs({0: (5, 2.0), 1: (6, 5.0), 3: (5, 1.0)})
    root = H.fixed_root_of(5, STEPS)
    assert H.root_regret(costs, root, [0, 1]) == pytest.approx((2.0 + 10.0) / (2.0 + 5.0))
    assert H.root_regret(costs, root, [3]) == pytest.approx(1.0)


# -- rows ---------------------------------------------------------------------------------

def test_rows_are_sorted_and_a_tree_with_no_split_gets_a_refused_row():
    rows = H.rows_of({4: [H.Split(2, 1, 0.25), H.Split(0, 0, 0.5)], 1: []})
    assert rows == [[1, 0, 0, -1.0, 0.0, 0.0, 0.0], [4, 0, 0, 0.0, 0.5, 0.0, 0.0], [4, 2, 0, 1.0, 0.25, 0.0, 0.0]]


def test_pooled_ratio_refuses_different_views():
    assert H.pooled_ratio({1: 2.0, 2: 4.0}, {1: 3.0, 2: 3.0}) == 1.0
    with pytest.raises(ValueError):
        H.pooled_ratio({1: 2.0}, {2: 2.0})
    with pytest.raises(ValueError):
        H.pooled_ratio({}, {})


# -- what picks a split -------------------------------------------------------------------

def _records(*nodes):
    """(slot, parentRow, depth, refused, extents) rows of one view."""
    out = np.zeros(len(nodes), H.NODE_RECORD)
    for i, (slot, parent, depth, refused, extents) in enumerate(nodes):
        out[i]["slot"], out[i]["parentRow"], out[i]["depth"], out[i]["refused"] = slot, parent, depth, refused
        out[i]["features"][3:6] = extents
    return out


def test_heuristic_takes_the_longest_axis_at_the_middle():
    records = _records((0, -1, 0, 0, (1.0, 3.0, 2.0)), (1, 0, 1, 0, (5.0, 3.0, 2.0)), (2, 0, 1, 0, (1.0, 1.0, 2.0)))
    got = H.heuristic_chooser(records, [0, 1, 2])
    assert got == {0: H.Split(0, 1, 0.5), 1: H.Split(1, 0, 0.5), 2: H.Split(2, 2, 0.5)}


def test_heuristic_tie_takes_the_lowest_axis_as_the_evaluator_does():
    assert H.heuristic_chooser(_records((0, -1, 0, 0, (2.0, 2.0, 2.0))), [0])[0].axis == 0


def test_decode_split_reads_the_heads_as_the_engine_does():
    logits = np.array([0.0, 2.0, 1.0])
    assert H.decode_split(logits, 0.25, 0.1, 3) == H.Split(3, 1, 0.25)
    assert H.decode_split(logits, 0.25, H.LEAF_THRESHOLD, 3) is None
    assert H.decode_split(logits, 1.5, 0.1, 3).t == 1.0
    assert H.decode_split(logits, -0.5, 0.1, 3).t == 0.0
    with pytest.raises(ValueError):
        H.decode_split(np.array([np.nan, 0.0, 0.0]), 0.5, 0.1, 3)


class _FakeWalk:
    """Holds what a walk would return: each split row creates its two children."""

    def __init__(self):
        self.calls = []

    def __call__(self, rows, views, tag):
        self.calls.append((tag, [list(r) for r in rows]))
        out = {}
        for view in views:
            nodes = sorted(int(r[1]) for r in rows if int(r[0]) == view and float(r[3]) >= 0.0)
            order = [(0, -1, 0)]
            for node in nodes:
                row = next(i for i, o in enumerate(order) if o[0] == node)
                depth = order[row][2] + 1
                order += [(2 * node + 1, row, depth), (2 * node + 2, row, depth)]
            out[view] = _records(*[(slot, parent, depth, 0, (1.0, 2.0, 3.0)) for slot, parent, depth in order])
        return out


def test_rollout_without_a_given_root_chooses_it():
    walk = _FakeWalk()
    trees = H.rollout([3, 4], H.heuristic_chooser, 2, walk, "x")
    assert [s.node for s in trees[3]] == [0, 1, 2]
    assert [tag for tag, _ in walk.calls] == ["x_level0", "x_level1"]


def test_rollout_with_a_given_root_never_asks_the_chooser_for_it():
    asked = []

    def choose(records, frontier):
        asked.extend(int(records[i]["slot"]) for i in frontier)
        return H.heuristic_chooser(records, frontier)

    walk = _FakeWalk()
    root = H.Split(0, 1, 0.42)
    trees = H.rollout([3, 4], choose, 2, walk, "x", roots={3: root, 4: root})
    assert 0 not in asked and set(asked) == {1, 2}
    assert all(trees[v][0] == root for v in (3, 4))
    assert [tag for tag, _ in walk.calls] == ["x_level1"]


def test_rollout_stops_a_view_with_no_given_root():
    trees = H.rollout([3, 4], H.heuristic_chooser, 2, _FakeWalk(), "x", roots={3: None, 4: H.Split(0, 0, 0.5)})
    assert trees[3] == [] and len(trees[4]) == 3


def test_rollout_honours_the_leaf_head_and_a_refused_node():
    def stop_the_left_child(records, frontier):
        return {i: None if int(records[i]["slot"]) == 1 else H.Split(int(records[i]["slot"]), 0, 0.5) for i in frontier}

    trees = H.rollout([3], stop_the_left_child, 2, _FakeWalk(), "x", roots={3: H.Split(0, 0, 0.5)})
    assert [s.node for s in trees[3]] == [0, 2]

    def refusing(rows, views, tag):
        out = _FakeWalk()(rows, views, tag)
        out[3]["refused"][1] = 1
        return out

    trees = H.rollout([3], H.heuristic_chooser, 2, refusing, "x", roots={3: H.Split(0, 0, 0.5)})
    assert [s.node for s in trees[3]] == [0, 2]


def test_leaves_cover_root():
    records = _records((0, -1, 0, 0, (1, 1, 1)), (1, 0, 1, 0, (1, 1, 1)), (2, 0, 1, 0, (1, 1, 1)))
    records["triCount"] = (10, 4, 6)
    assert H.leaves_cover_root(records)
    records["triCount"] = (10, 4, 5)
    assert not H.leaves_cover_root(records)


# -- config and gate ----------------------------------------------------------------------

def test_config_records_the_plan(tmp_path):
    cfg = H.load_config()
    assert cfg.levels == 2 and cfg.label_depth == 3 and cfg.sweep_steps == 50 and cfg.split_seed == 1337
    assert cfg.max_ratio_vs_node_wise == 1.0 and cfg.below_ratio_vs_heuristic == 1.0
    raw = json.loads(H.CONFIG.read_text(encoding="utf-8"))

    def write(**change):
        path = tmp_path / "cfg.json"
        path.write_text(json.dumps({**raw, **change}), encoding="utf-8")
        return path

    assert H.load_config(write()) == cfg
    for bad in ({"levels": 1}, {"levels": 4}, {"label_depth": 4}, {"arms": ["H0", "H1"]}, {"gate_arm": "H2"}, {"sweep_steps": 40}):
        with pytest.raises(ValueError):
            H.load_config(write(**bad))


def test_gate_is_the_plans_sentence_and_spec():
    plan = (IDEA.parents[1] / ".ignore" / "implementation" / "plan_hybrid_global_local_split.md")
    if plan.is_file():
        assert flow.GATE in plan.read_text(encoding="utf-8")
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [("ratio_vs_node_wise", "<=", 1.0), ("ratio_vs_heuristic", "<", 1.0)]
    assert spec_consistency_errors(
        {"quantifier": spec.quantifier, "unit": spec.unit, "quantifier_phrase": spec.quantifier_phrase,
         "criteria": [{"metric": c.metric, "op": c.op, "threshold": c.threshold} for c in spec.criteria]}, flow.GATE) == []


def _row(seed, node_wise, heuristic):
    return {"unit": f"seed {seed}", "ratio_vs_node_wise": node_wise, "ratio_vs_heuristic": heuristic}


@pytest.mark.parametrize("rows, verdict", [
    ([_row(1, 1.0, 0.99), _row(2, 0.9, 0.9), _row(3, 1.0, 0.5)], "PASS"),
    ([_row(1, 1.0, 1.0), _row(2, 0.9, 0.9), _row(3, 1.0, 0.5)], "FAIL"),   # the heuristic is strict
    ([_row(1, 1.001, 0.9), _row(2, 0.9, 0.9), _row(3, 1.0, 0.5)], "FAIL"),
    ([_row(1, 0.9, 0.9), _row(2, 0.9, 0.9)], "FAIL"),                     # fewer than the plan's three units
    ([_row(1, float("nan"), 0.9), _row(2, 0.9, 0.9), _row(3, 1.0, 0.5)], "FAIL"),
])
def test_gate_needs_both_criteria_on_every_seed(rows, verdict):
    assert flow.GATE_SPEC.evaluate(rows).verdict == verdict


def test_only_decide_gate_decides_and_no_helper_is_named_decide():
    for name in ("run_flow.py", "train_hybrid.py"):
        tree = ast.parse((IDEA / "scripts" / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                assert node.name != "decide", f"{name}:{node.lineno}"
            if isinstance(node, ast.Call):
                called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
                assert called != "decide", f"{name}:{node.lineno}"


def test_flow_declares_the_plans_arms_and_params():
    params = flow.PIPE.params
    assert params.common["seeds"] == [1337, 7, 42]
    assert params.full["views"] == 1024 and params.full["rays"] == 64 and params.full["epochs"] == 120 and params.full["views_holdout"] == 256
    assert [s.name for s in flow.PIPE.stages] == ["dataset", "labels", "train_control", "choose_root", "label_below_root",
                                                  "train_below_root", "rollouts", "score_arms", "parity", "summary"]


def test_same_views_refuses_a_missing_view():
    flow._same_views({1: 0.0, 2: 0.0}, [1, 2], "x")
    with pytest.raises(flow.fc.StepFailed):
        flow._same_views({1: 0.0}, [1, 2], "x")


def test_check_label_roots_reads_the_file(monkeypatch):
    root = H.fixed_root_of(25, STEPS)
    views = np.zeros(2, [("firstNodeIndex", "<u4")])
    views["firstNodeIndex"] = (0, 3)
    nodes = np.zeros(6, [("axis", "<i4"), ("t", "<f4"), ("isLeaf", "u1"), ("triCount", "<u4")])
    nodes["axis"][[0, 3]] = root.axis
    nodes["t"][[0, 3]] = root.t
    nodes["triCount"][[0, 3]] = 9
    nodes["isLeaf"][[1, 2, 4, 5]] = 1
    monkeypatch.setattr(H, "load_hier_dataset", lambda _: (SimpleNamespace(), views, nodes))
    assert H.check_label_roots(Path("x.hier"), root) == 2

    moved = nodes.copy()
    moved["t"][3] = 0.52
    monkeypatch.setattr(H, "load_hier_dataset", lambda _: (SimpleNamespace(), views, moved))
    with pytest.raises(H.TreeMismatch):
        H.check_label_roots(Path("x.hier"), root)


def _control_full():
    """Idea 09's full params, read from its source (never imported or edited)."""
    src = (IDEA.parent / "09_recursive_node_wise_predictor" / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.keyword) and node.arg == "full" and isinstance(node.value, ast.Dict):
            return ast.literal_eval(node.value)
    raise AssertionError("idea 09 declares no full params")


def test_h0_trains_with_the_controls_settings():
    # passing-ideas-review 2026-11-07: H0 is "idea 09's recipe, unchanged", but the full run trained
    # 60 epochs while idea 09 had moved to 120 (2026-11-05).
    control = _control_full()
    for key in ("rays", "epochs"):  # views and held-out views are the confirmation's own (1024 / 256)
        assert flow.PIPE.params.full[key] == control[key], key
    assert flow.PIPE.params.full["views_holdout"] >= 256
