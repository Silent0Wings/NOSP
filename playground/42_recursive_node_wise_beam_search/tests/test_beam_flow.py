"""
Unit tests for idea 42's flow logic (plan Stage 3 Item 1): k = 1 reproduces the greedy tree exactly
and the candidate count matches the declared formula, plus the two ways to choose a tree, the
config and the gate declaration. The walker and the step are stand-ins for the tool and the graph:
the tests check wiring, and numbers never leave them. No C++ binary.
"""
from __future__ import annotations

import ast
import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import beam_expand as B  # noqa: E402
import run_flow as flow  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

VIEWS = [3, 8]


def _record(view, slot, parent_row, depth, value, refused=0):
    rec = np.zeros(1, B.NODE_RECORD)[0]
    rec["view"], rec["slot"], rec["parentRow"], rec["depth"], rec["refused"] = view, slot, parent_row, depth, refused
    rec["features"][0] = value
    return rec


class FakeWalk:
    """Every row splits unless its axis is in `refuse`. A node's first feature is a function of the
    planes above it, so a child that ignored its parent's plane would be caught."""

    def __init__(self, refuse=()):
        self.refuse = tuple(refuse)
        self.calls = []

    def __call__(self, rows, view_ids, tag):
        self.calls.append(tag)
        out = {}
        for view in view_ids:
            planes = {int(r[1]): r for r in rows if int(r[0]) == view}
            recs, queue = [], [(0, -1, 0, float(view))]
            while queue:
                slot, parent, depth, value = queue.pop(0)
                refused = slot in planes and int(planes[slot][3]) in self.refuse
                row = len(recs)
                recs.append(_record(view, slot, parent, depth, value, int(refused)))
                if slot in planes and not refused:
                    below = value + 10.0 * (int(planes[slot][3]) + 1)
                    queue += [(2 * slot + 1, row, depth + 1, below + 1.0), (2 * slot + 2, row, depth + 1, below + 2.0)]
            out[int(view)] = np.array(recs, B.NODE_RECORD)
        return out


class FakeStep:
    """Logits from each row's first feature, so the ranking differs from node to node."""

    def __init__(self, stop_when=None):
        self.stop_when = stop_when

    def run(self, records):
        values = records["features"][:, 0].astype(np.float64)
        logits = np.stack([np.sin(values), np.cos(values), np.sin(2.0 * values)], axis=1).astype(np.float32)
        leaf = np.zeros(len(records), np.float32)
        if self.stop_when is not None:
            leaf[[self.stop_when(rec) for rec in records]] = 0.9
        return logits, np.full(len(records), 0.4, np.float32), leaf


def _greedy(view, step, walk, levels):
    """The greedy rollout written out by hand, independently of the beam's product."""
    splits = []
    for level in range(levels):
        rows = B.rows_of([B.Tree(view, tuple(splits))]) if splits else []
        records = walk(rows, [view], f"greedy{level}")[view]
        logits, t, leaf = step.run(records)
        for i, rec in enumerate(records):
            if int(rec["depth"]) == level and leaf[i] < B.LEAF_THRESHOLD:
                splits.append(B.Split(int(rec["slot"]), int(np.argmax(logits[i])), float(t[i]), 0, 0.0))
    return [(s.node, s.axis, round(s.t, 6)) for s in splits]


def _key(tree):
    return [(s.node, s.axis, round(s.t, 6)) for s in tree.splits]


def _tree(view, *ranks_and_logps, refused=0):
    return B.Tree(view, tuple(B.Split(i, 0, 0.5, rank, logp) for i, (rank, logp) in enumerate(ranks_and_logps)), refused)


# -- plan Stage 3 Item 1 ----------------------------------------------------------------

@pytest.mark.parametrize("levels", [1, 2, 3])
def test_k1_reproduces_the_greedy_tree_exactly(levels):
    step, walk = FakeStep(), FakeWalk()
    trees = B.beam_trees(VIEWS, step, 1, levels, walk, "t")
    for view in VIEWS:
        assert len(trees[view]) == 1
        assert _key(trees[view][0]) == _greedy(view, step, walk, levels)


@pytest.mark.parametrize("k,levels,want", [(1, 2, 1), (2, 1, 2), (3, 1, 3), (2, 2, 8), (3, 2, 27), (2, 3, 128)])
def test_candidate_count_matches_the_declared_formula(k, levels, want):
    assert B.candidate_count(k, levels) == want
    trees = B.beam_trees(VIEWS, FakeStep(), k, levels, FakeWalk(), "t")
    for view in VIEWS:
        assert len(trees[view]) == want
        assert len({tuple(_key(tree)) for tree in trees[view]}) == want


def test_the_plans_27_traces_at_k3_depth2():
    assert B.candidate_count(3, 2) == 27


# -- the beam ---------------------------------------------------------------------------

@pytest.mark.parametrize("k", [2, 3])
def test_a_views_first_tree_is_greedy_at_any_width(k):
    step, walk = FakeStep(), FakeWalk()
    trees = B.beam_trees(VIEWS, step, k, 2, walk, "t")
    for view in VIEWS:
        assert _key(trees[view][0]) == _greedy(view, step, walk, 2)
        assert trees[view][0].max_rank == 0


def test_a_narrower_beam_is_the_subset_of_a_wider_one():
    wide = B.beam_trees(VIEWS, FakeStep(), 3, 2, FakeWalk(), "t")
    for k in (1, 2):
        narrow = B.beam_trees(VIEWS, FakeStep(), k, 2, FakeWalk(), "n")
        for view in VIEWS:
            assert [_key(tree) for tree in B.within_width(wide[view], k)] == [_key(tree) for tree in narrow[view]]


def test_a_childs_candidates_follow_the_plane_its_parent_applied():
    trees = B.beam_trees(VIEWS, FakeStep(), 3, 2, FakeWalk(), "t")
    for view in VIEWS:
        children = {}
        for tree in trees[view]:
            root = next(s for s in tree.splits if s.node == 0)
            child = next(s for s in tree.splits if s.node == 1)
            if child.rank == 0:
                children.setdefault(root.axis, set()).add(child.axis)
        assert all(len(axes) == 1 for axes in children.values())  # one best child per root
        assert len(set().union(*children.values())) > 1           # and not the same one for all roots


def test_a_stopped_child_removes_its_choices_but_keeps_its_sibling():
    step = FakeStep(lambda rec: int(rec["slot"]) == 2)
    trees = B.beam_trees([3], step, 3, 2, FakeWalk(), "t")[3]
    assert len(trees) == 9  # 3 roots x 3 left children x 1 stopped right child
    assert all({s.node for s in tree.splits} == {0, 1} for tree in trees)
    assert not any(tree.refused for tree in trees)


def test_a_stopped_root_is_one_tree_with_the_no_split_row():
    trees = B.beam_trees([3], FakeStep(lambda rec: True), 3, 2, FakeWalk(), "t")[3]
    assert len(trees) == 1 and not trees[0].splits
    assert B.tree_rows(trees[0]) == [[3, 0, B.AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]]


def test_a_refused_root_has_no_children_and_is_flagged():
    step = FakeStep()
    root_axes = np.argsort(-step.run(FakeWalk()([], [3], "root")[3])[0][0], kind="stable")
    trees = B.beam_trees([3], step, 3, 2, FakeWalk(refuse=[int(root_axes[1])]), "t")[3]
    # Rank 1's root is refused, so it is one tree; ranks 0 and 2 keep their 9 each, with whichever
    # of their children picked the refused axis flagged too.
    assert len(trees) == 19
    alone = [tree for tree in trees if len(tree.splits) == 1]
    assert len(alone) == 1 and alone[0].splits[0].axis == int(root_axes[1]) and alone[0].refused == 1


def test_rows_are_ordered_by_view_then_node():
    trees = [_tree(8, (0, -0.1), (0, -0.1)), _tree(3, (0, -0.1))]
    assert [(int(r[0]), int(r[1])) for r in B.rows_of(trees)] == [(3, 0), (8, 0), (8, 1)]
    assert B.tree_rows(trees[1])[0][3:5] == [0.0, 0.5]


def test_rows_of_candidates_are_accepted_by_the_csv_writer(tmp_path):
    trees = B.beam_trees(VIEWS, FakeStep(), 3, 2, FakeWalk(), "t")
    B.write_rows(tmp_path / "rows.csv", B.rows_of([trees[v][-1] for v in VIEWS]))
    assert (tmp_path / "rows.csv").read_text(encoding="utf-8").startswith("# nosp_predictions v1")


# -- top_splits -------------------------------------------------------------------------

def test_top_splits_k1_is_argmax_with_ties_to_the_lowest_axis():
    assert [s.axis for s in B.top_splits(np.array([1.0, 3.0, 2.0]), 0.5, 0.1, 0, 1)] == [1]
    assert [s.axis for s in B.top_splits(np.array([2.0, 2.0, 1.0]), 0.5, 0.1, 0, 3)] == [0, 1, 2]


def test_top_splits_ranks_shares_the_one_t_and_reads_log_probabilities():
    splits = B.top_splits(np.array([0.0, 2.0, 1.0], np.float32), 1.5, 0.1, 4, 3)
    assert [(s.axis, s.rank, s.node) for s in splits] == [(1, 0, 4), (2, 1, 4), (0, 2, 4)]
    assert {s.t for s in splits} == {1.0}  # clamped, and the same for all: the graph has one t head
    assert sum(np.exp(s.log_prob) for s in splits) == pytest.approx(1.0)
    assert splits[0].log_prob > splits[1].log_prob > splits[2].log_prob


def test_top_splits_respects_the_leaf_head_at_every_width():
    for k in (1, 2, 3):
        assert B.top_splits(np.array([0.0, 1.0, 2.0]), 0.5, B.LEAF_THRESHOLD, 0, k) == []


def test_top_splits_refuses_non_finite_output():
    with pytest.raises(ValueError):
        B.top_splits(np.array([0.0, np.nan, 2.0]), 0.5, 0.1, 0, 2)
    with pytest.raises(ValueError):
        B.top_splits(np.array([0.0, 1.0, 2.0]), float("inf"), 0.1, 0, 2)


# -- the two choices --------------------------------------------------------------------

def test_b1_is_the_cheapest_and_counts_what_it_traced():
    trees = [_tree(0, (0, -0.1)), _tree(0, (1, -0.5)), _tree(0, (2, -0.9))]
    costs = dict(zip(trees, [5.0, 3.0, 4.0]))
    assert B.best_by_measured_cost(trees, costs.__getitem__) == (trees[1], 3.0, 3)


def test_b1_keeps_the_greedy_tree_on_a_tie_and_cannot_lose_to_it():
    trees = [_tree(0, (0, -0.1)), _tree(0, (1, -0.5))]
    best, cost, _ = B.best_by_measured_cost(trees, {trees[0]: 2.0, trees[1]: 2.0}.__getitem__)
    assert best is trees[0] and cost == 2.0
    rng = np.random.default_rng(1)
    for _ in range(20):
        values = rng.random(len(trees))
        assert B.best_by_measured_cost(trees, dict(zip(trees, values)).__getitem__)[1] <= values[0]


def test_b2_takes_the_best_mean_and_is_not_biased_to_small_trees():
    small = _tree(0, (0, -0.5))
    large = _tree(0, (0, -0.2), (0, -0.2), (0, -0.2))
    assert B.best_by_model_score([small, large]) is large  # a sum would have chosen `small`


def test_b2_prefers_a_tree_that_really_splits_over_a_refused_one():
    refused = _tree(0, (1, -0.01), refused=1)
    full = _tree(0, (0, -1.5), (0, -1.5), (0, -1.5))
    assert B.best_by_model_score([refused, full]) is full
    assert B.best_by_model_score([refused]) is refused


def test_b2_keeps_the_earlier_tree_on_a_tie():
    first, second = _tree(0, (0, -0.5)), _tree(0, (1, -0.5))
    assert B.best_by_model_score([first, second]) is first


def test_choose_reads_each_tree_its_own_cost_within_the_width():
    trees = {3: [_tree(3, (0, -0.1)), _tree(3, (1, -0.2)), _tree(3, (2, -0.3))]}
    costs = {"3": [9.0, 8.0, 7.0]}
    b1, b1_costs, b2, traced = flow._choose(trees, costs, 2)
    assert b1[3] is trees[3][1] and b1_costs[3] == 8.0 and traced == 2 and b2[3] is trees[3][0]
    b1, b1_costs, _, traced = flow._choose(trees, costs, 3)
    assert b1[3] is trees[3][2] and b1_costs[3] == 7.0 and traced == 3


def test_empty_candidates_are_refused():
    with pytest.raises(ValueError):
        B.best_by_measured_cost([], float)
    with pytest.raises(ValueError):
        B.best_by_model_score([])


def test_pooled_ratio_needs_the_same_views():
    assert B.pooled_ratio({1: 2.0, 2: 4.0}, {1: 3.0, 2: 3.0}) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        B.pooled_ratio({1: 2.0}, {2: 3.0})
    with pytest.raises(ValueError):
        B.pooled_ratio({}, {})


# -- config and gate --------------------------------------------------------------------

@pytest.mark.parametrize("patch", [{"levels": 4}, {"levels": 0}, {"beam_widths": [1, 3]}, {"beam_widths": [2, 4]},
                                   {"beam_widths": [3, 2]}, {"gate_width": 2}])
def test_bad_configs_are_refused(tmp_path, patch):
    raw = json.loads(B.CONFIG.read_text(encoding="utf-8"))
    raw.update(patch)
    path = tmp_path / "beam.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        B.load_config(path)


def test_config_holds_the_plans_arms_and_threshold():
    cfg = B.load_config()
    assert cfg.levels == 2 and cfg.beam_widths == (2, 3) and cfg.gate_width == 3 and cfg.gate_max_ratio == 0.98


def test_gate_declaration_matches_the_plan():
    assert flow.GATE == ("for every seed: pooled B1 (beam, k = 3, chosen by measured cost) cost / pooled greedy model cost "
                         "on the held-out views <= 0.98")
    assert not spec_consistency_errors(asdict(flow.GATE_SPEC), flow.GATE)
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert spec.baseline_nested  # the plan: B1 contains the greedy tree


def test_gate_is_a_margin_and_needs_every_seed():
    rows = [{"unit": f"seed {s}", "ratio_vs_greedy": 0.98} for s in (1337, 7, 42)]
    assert flow.GATE_SPEC.evaluate(rows).verdict == "PASS"
    rows[1]["ratio_vs_greedy"] = 0.981
    assert flow.GATE_SPEC.evaluate(rows).verdict == "FAIL"
    assert flow.GATE_SPEC.evaluate([{"unit": "seed 7", "ratio_vs_greedy": 1.0}] * 3).verdict == "FAIL"  # no gain
    assert flow.GATE_SPEC.evaluate(rows[:2]).verdict == "FAIL"


def test_only_the_gate_spec_decides():
    """integrity.py reads a function called `decide` as a direct gate decision."""
    tree = ast.parse((IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8"))
    tree2 = ast.parse((IDEA / "scripts" / "beam_expand.py").read_text(encoding="utf-8"))
    names = {n.name for t in (tree, tree2) for n in ast.walk(t) if isinstance(n, ast.FunctionDef)}
    assert "decide" not in names
    calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert calls.count("decide_gate") == 1 and "decide" not in calls


def test_flow_declares_the_plans_runs():
    params = flow.PIPE.params
    assert params.common["seeds"] == [1337, 7, 42]
    assert params.full["views"] == 240 and params.full["rays"] == 64 and params.full["epochs"] == 60
    assert params.full["views_holdout"] == 60
