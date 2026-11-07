"""
Unit tests for idea 60 (copied from idea 43 and adapted)'s flow logic (plan Stage 3 Item 1): collapse, an empty rollback changing
nothing bit for bit, the oracle's order and rule, the masks, the config and the gate declaration.
Trees and costs here are stand-ins: the tests check wiring, and numbers never leave them. No C++
binary; test_rollback_tools.py runs the same logic against the real tools.
"""
from __future__ import annotations

import ast
import json
import sys
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import rollback_oracle as O  # noqa: E402
import run_flow as flow  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402


def _tree(*nodes, view=3, refused=()):
    return O.Tree(view, tuple(O.Split(n, n % 3, 0.25 + n / 100.0) for n in nodes), tuple(refused))


FULL = _tree(0, 1, 2, 3, 4, 5, 6)


# -- collapse ---------------------------------------------------------------------------

def test_collapse_removes_the_node_and_everything_below_it():
    assert O.collapse(FULL, 1).nodes == (0, 2, 5, 6)
    assert O.collapse(FULL, 2).nodes == (0, 1, 3, 4)
    assert O.collapse(FULL, 5).nodes == (0, 1, 2, 3, 4, 6)
    assert O.collapse(FULL, 0).nodes == ()


def test_collapse_keeps_the_other_planes_exactly():
    kept = {s.node: s for s in FULL.splits}
    assert all(s == kept[s.node] for s in O.collapse(FULL, 1).splits)
    assert O.collapse(FULL, 1).view == FULL.view


def test_collapse_refuses_a_node_the_tree_does_not_have():
    with pytest.raises(ValueError):
        O.collapse(_tree(0, 1), 2)


def test_collapse_stays_rooted():
    for node in FULL.nodes:
        nodes = set(O.collapse(FULL, node).nodes)
        assert all(n == 0 or (n - 1) // 2 in nodes for n in nodes)


def test_collapse_drops_a_refused_mark_it_removes():
    tree = _tree(0, 1, 3, refused=[3])
    assert O.collapse(tree, 1).refused == ()
    assert O.collapse(tree, 3).nodes == (0, 1)


# -- plan Stage 3 Item 1: an empty rollback changes nothing -------------------------------

def test_rollback_of_an_empty_set_returns_the_same_tree_bit_for_bit(tmp_path):
    same = O.rollback(FULL, [])
    assert same is FULL
    O.write_rows(tmp_path / "a.csv", O.rows_of([FULL]))
    O.write_rows(tmp_path / "b.csv", O.rows_of([same]))
    assert (tmp_path / "a.csv").read_bytes() == (tmp_path / "b.csv").read_bytes()


def test_rollback_skips_what_an_ancestor_already_removed():
    assert O.rollback(FULL, [3, 1, 4]).nodes == (0, 2, 5, 6)
    assert O.rollback(FULL, [1, 3]) == O.collapse(FULL, 1)


def test_effective_drops_refused_rows_only():
    assert O.effective(_tree(0, 1, 2, 5, refused=[5])).nodes == (0, 1, 2)
    assert O.effective(FULL) is FULL


def test_is_at_or_below_reads_the_heap():
    assert O.is_at_or_below(3, 1) and O.is_at_or_below(1, 1) and O.is_at_or_below(6, 0)
    assert not O.is_at_or_below(5, 1) and not O.is_at_or_below(0, 1)


def test_depth_of_reads_the_heap():
    assert [O.depth_of(n) for n in range(7)] == [0, 1, 1, 2, 2, 2, 2]


# -- the oracle -------------------------------------------------------------------------

def _costs(values, default=10.0):
    """cost_of by node set, `default` for any other tree."""
    table = {frozenset(k): v for k, v in values.items()}
    return lambda tree: table.get(frozenset(tree.nodes), default)


def test_oracle_visits_deepest_first_and_tests_every_node_once():
    seen = []

    def cost_of(tree):
        seen.append(tree.nodes)
        return 10.0

    kept, fired = O.rollback_oracle(FULL, cost_of)
    assert kept is FULL and fired == []
    assert len(seen) == 1 + 7  # the tree itself, then one test per node
    removed = [set(FULL.nodes) - set(nodes) for nodes in seen[1:]]
    assert [min(r) for r in removed] == [6, 5, 4, 3, 2, 1, 0]


def test_oracle_keeps_a_collapse_only_if_the_cost_falls():
    tree = _tree(0, 1, 2)
    kept, fired = O.rollback_oracle(tree, _costs({(0, 1): 9.0}))  # dropping node 2 helps
    assert kept.nodes == (0, 1) and fired == [2]
    kept, fired = O.rollback_oracle(tree, _costs({(0, 1, 2): 9.0, (0, 1): 11.0}))  # it hurts here
    assert kept is tree and fired == []


def test_oracle_keeps_the_split_on_a_tie():
    kept, fired = O.rollback_oracle(_tree(0, 1), _costs({(0, 1): 5.0, (0,): 5.0, (): 5.0}))
    assert kept.nodes == (0, 1) and fired == []


def test_oracle_tests_a_parent_against_what_is_left_below_it():
    """Node 1's collapse only pays once node 3 has gone: order matters, and it is the plan's."""
    tree = _tree(0, 1, 3)
    costs = {(0, 1, 3): 10.0, (0, 1): 9.0, (0,): 8.0, (): 12.0}
    kept, fired = O.rollback_oracle(tree, _costs(costs, 99.0))
    assert kept.nodes == (0,) and fired == [3, 1]


def test_oracle_can_collapse_the_root():
    kept, fired = O.rollback_oracle(_tree(0), _costs({(0,): 5.0, (): 4.0}))
    assert kept.nodes == () and fired == [0]
    assert O.tree_rows(kept)[0][3] == -1.0  # the no-split row the scorer needs


def test_oracle_never_ends_above_where_it_started():
    rng = np.random.default_rng(3)
    for _ in range(50):
        costs = {tuple(n for n in FULL.nodes if rng.random() < 0.5): float(rng.random()) for _ in range(40)}
        table = {frozenset(k): v for k, v in costs.items()}
        cost_of = lambda t: table.setdefault(frozenset(t.nodes), float(rng.random()))  # noqa: E731,B023
        start = cost_of(FULL)
        kept, _ = O.rollback_oracle(FULL, cost_of)
        assert cost_of(kept) <= start


def test_oracle_on_a_view_with_no_split_reads_no_cost():
    def cost_of(tree):
        raise AssertionError("nothing to trace")

    tree = _tree()
    assert O.rollback_oracle(tree, cost_of) == (tree, [])


def test_run_oracle_counts_every_split_and_reads_the_table():
    full = _tree(0, 1)
    table = {3: {full.mask: 5.0, O.collapse(full, 1).mask: 4.0, 0: 6.0}}
    empty = _tree(view=8)
    results = O.run_oracle({3: full, 8: empty}, table)
    assert results[3].fired == (1,) and results[3].tested == 2 and results[3].cost == 4.0
    assert results[8].tested == 0 and results[8].cost is None
    assert O.firing_rate(results.values()) == (1, 2)


# -- masks ------------------------------------------------------------------------------

@pytest.mark.parametrize("levels,want", [(1, 2), (2, 5), (3, 26)])
def test_rooted_masks_follow_the_formula(levels, want):
    masks = O.rooted_masks(levels)
    assert len(masks) == want == len(set(masks)) and masks[0] == 0
    for mask in masks:
        for node in range(1, 2 ** levels - 1):
            if mask >> node & 1:
                assert mask >> ((node - 1) // 2) & 1


def test_every_tree_the_oracle_or_the_head_can_reach_has_a_mask():
    masks = set(O.rooted_masks())
    for a in range(7):
        for b in range(7):
            assert O.rollback(FULL, {a, b}).mask in masks
    assert FULL.mask in masks and _tree(0, 1, 4).mask in masks


def test_a_trees_mask_names_its_nodes():
    assert _tree(0, 2, 5).mask == 1 + 4 + 32
    assert _tree().mask == 0


# -- rows -------------------------------------------------------------------------------

def test_rows_are_ordered_and_read_axis_and_t():
    rows = O.rows_of([_tree(0, view=8), _tree(2, 0, view=3)])
    assert [(int(r[0]), int(r[1])) for r in rows] == [(3, 0), (3, 2), (8, 0)]
    assert rows[1][2:5] == [O.AXIS_FAMILY, 2.0, 0.27]


def test_a_tree_with_no_split_gets_the_no_split_row():
    assert O.tree_rows(_tree()) == [[3, 0, O.AXIS_FAMILY, -1.0, 0.0, 0.0, 0.0]]


def _records(*triple):
    records = np.zeros(len(triple), O.NODE_RECORD)
    for i, (slot, parent, tris) in enumerate(triple):
        records[i]["slot"], records[i]["parentRow"], records[i]["triCount"] = slot, parent, tris
    return records


def test_leaves_cover_root_reads_the_walk():
    assert O.leaves_cover_root(_records((0, -1, 10)))
    assert O.leaves_cover_root(_records((0, -1, 10), (1, 0, 4), (2, 0, 6)))
    assert O.leaves_cover_root(_records((0, -1, 10), (1, 0, 4), (2, 0, 6), (5, 2, 1), (6, 2, 5)))
    assert not O.leaves_cover_root(_records((0, -1, 10), (1, 0, 4), (2, 0, 5)))


def test_pooled_ratio_needs_the_same_views():
    assert O.pooled_ratio({1: 2.0, 2: 4.0}, {1: 3.0, 2: 3.0}) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        O.pooled_ratio({1: 2.0}, {2: 3.0})
    with pytest.raises(ValueError):
        O.pooled_ratio({}, {})


def test_two_tools_must_agree_on_one_tree():
    flow._check_agrees("t", 1, 100.0, 100.0 * (1 + flow.MATCH_TOLERANCE / 2))
    with pytest.raises(flow.fc.StepFailed):
        flow._check_agrees("t", 1, 100.0, 100.1)


# -- the pre-check ----------------------------------------------------------------------

def _run_precheck(tmp_path, monkeypatch, *, stops, seeds=("1", "2"), collapse_gain=0.5, fires_on=("1", "2")):
    """The stage on stand-in trees and costs: each view has a root and node 1, and node 1's collapse
    changes the cost by `collapse_gain` on the seeds in `fires_on`."""
    trees = {s: {"train": {v: (_tree(0, 1, view=v), None) for v in (0, 1)}} for s in seeds}
    monkeypatch.setattr(flow, "_load_trees", lambda ctx: trees)

    def score(ctx, name, rows, graph):
        return {0: 10.0, 1: 10.0}, 0, type("P", (), {"__dict__": {"model_sha256": "m"}})()

    current = iter(seeds)

    def table(exe, dataset, clean, work_dir, tag):
        seed = next(current)
        low = 10.0 - collapse_gain if seed in fires_on else 11.0
        return {t.view: {_tree(0, 1).mask: 10.0, _tree(0).mask: low, 0: 12.0} for t in clean}

    monkeypatch.setattr(flow, "_score", score)
    monkeypatch.setattr(flow.O, "collapse_table", table)
    monkeypatch.setattr(flow, "_collapse_exe", lambda: "x39")
    ctx = SimpleNamespace(p={"seeds": list(seeds), "precheck_stops": stops}, out={"dataset": "d", "models": {s: "g" for s in seeds}, "train_views": [0, 1]},
                          metrics={}, stage_dir=tmp_path, mode="test", idea=SimpleNamespace(name="t"))
    return ctx, flow.precheck().fn(ctx)


def test_precheck_ends_the_flow_when_any_seed_has_nothing_to_learn(tmp_path, monkeypatch):
    with pytest.raises(flow.GateFailed) as failed:
        _run_precheck(tmp_path, monkeypatch, stops=True, fires_on=("1",))
    assert "nothing to learn" in failed.value.detail and "seed 2" in failed.value.detail and "seed 1 " not in failed.value.detail
    assert "owner round 7" in failed.value.detail


def test_precheck_reads_firing_rate_and_gain_separately(tmp_path, monkeypatch):
    with pytest.raises(flow.GateFailed):  # fires on half the nodes, but gains only 0.5 %
        _run_precheck(tmp_path, monkeypatch, stops=True, collapse_gain=0.05)
    ctx, out = _run_precheck(tmp_path, monkeypatch, stops=True, collapse_gain=0.5)  # 5 %
    assert ctx.metrics["firing_rate_seed1"] == 0.5 and ctx.metrics["oracle_gain_seed1"] == pytest.approx(0.05)
    assert Path(out["decisions"]).is_file() and out["prediction_provenance"]


def test_a_quick_precheck_reports_and_continues(tmp_path, monkeypatch):
    ctx, out = _run_precheck(tmp_path, monkeypatch, stops=False, fires_on=())
    assert ctx.metrics["firing_rate_seed2"] == 0.0 and ctx.metrics["oracle_gain_seed2"] == 0.0
    assert Path(out["decisions"]).is_file()


# -- config and gate --------------------------------------------------------------------

@pytest.mark.parametrize("patch", [{"levels": 2}, {"levels": 4}, {"arms": ["oracle"]}, {"gate_arm": "oracle"},
                                   {"head_threshold": 0.0}, {"head_threshold": 1.0}])
def test_bad_configs_are_refused(tmp_path, patch):
    raw = json.loads(O.CONFIG.read_text(encoding="utf-8"))
    raw.update(patch)
    path = tmp_path / "rollback.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        O.load_config(path)


def test_config_holds_the_plans_thresholds():
    cfg = O.load_config()
    assert cfg.levels == 3 and cfg.gate_max_ratio == 0.99
    assert cfg.min_firing_rate == 0.05 and cfg.min_oracle_gain == 0.01
    assert cfg.split_seed == 1337


def test_gate_declaration_matches_the_plan():
    assert flow.GATE == "for every seed: pooled learned-rollback cost / pooled SAH cost at depth 3 on the held-out views <= 0.99"
    assert not spec_consistency_errors(asdict(flow.GATE_SPEC), flow.GATE)
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert spec.criteria[0].metric == "ratio_vs_sah" and spec.criteria[0].op == "<="
    assert spec.baseline == "the SAH tree nosp_pred_eval rebuilds on the same views and rays"


def test_gate_is_a_margin_and_needs_every_seed():
    rows = [{"unit": f"seed {s}", "ratio_vs_sah": 0.99} for s in (1337, 7, 42)]
    assert flow.GATE_SPEC.evaluate(rows).verdict == "PASS"
    rows[1]["ratio_vs_sah"] = 0.991
    assert flow.GATE_SPEC.evaluate(rows).verdict == "FAIL"
    assert flow.GATE_SPEC.evaluate([{"unit": "seed 7", "ratio_vs_sah": 1.0}] * 3).verdict == "FAIL"  # a head that never fires
    assert flow.GATE_SPEC.evaluate(rows[:2]).verdict == "FAIL"


def test_only_the_gate_spec_decides():
    """integrity.py reads a function called `decide` as a direct gate decision."""
    trees = [ast.parse((IDEA / "scripts" / name).read_text(encoding="utf-8"))
             for name in ("run_flow.py", "rollback_oracle.py", "train_rollback.py")]
    names = {n.name for t in trees for n in ast.walk(t) if isinstance(n, ast.FunctionDef)}
    assert "decide" not in names
    calls = [n.func.attr for t in trees for n in ast.walk(t) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert calls.count("decide_gate") == 1 and "decide" not in calls


def test_flow_declares_the_plans_runs():
    params = flow.PIPE.params
    assert params.common["seeds"] == [1337, 7, 42]
    assert params.full["views"] == 1024 and params.full["rays"] == 64 and params.full["epochs"] == 120
    assert params.full["views_holdout"] == 256 and params.full["precheck_stops"] is True
    assert params.quick["precheck_stops"] is False


def _control_full():
    """Idea 09's full params, read from its source (never imported or edited)."""
    src = (IDEA.parent / "09_recursive_node_wise_predictor" / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.keyword) and node.arg == "full" and isinstance(node.value, ast.Dict):
            return ast.literal_eval(node.value)
    raise AssertionError("idea 09 declares no full params")


def test_the_base_model_trains_with_the_controls_settings():
    # passing-ideas-review 2026-11-07: the full run trained 60 epochs while idea 09 had moved to
    # 120 (2026-11-05), against this flow's own "the control's" comment.
    control = _control_full()
    for key in ("rays", "epochs"):  # views and held-out views are the confirmation's own (1024 / 256)
        assert flow.PIPE.params.full[key] == control[key], key
    assert flow.PIPE.params.full["views_holdout"] >= 256


def test_the_sah_baseline_is_the_rebuilt_sah_column(tmp_path):
    # Idea 60 (confirmation of 43): the gate divides by the SAH tree nosp_pred_eval rebuilt on the
    # same views and rays, read from the arm's own _views.csv.
    (tmp_path / "seed7_learned_views.csv").write_text(
        "view_id,family_id,sah_cost_dataset,sah_cost_rebuilt,opt_cost,pred_cost,eta,degenerate,order_mismatch_frac\n"
        "3,0,10.0,11.0,9.0,10.5,0.1,0,0\n5,0,20.0,21.0,19.0,20.5,0.1,0,0\n", encoding="utf-8")
    ctx = SimpleNamespace(stage_dir=tmp_path)
    assert flow._sah_costs(ctx, "seed7_learned") == {3: 11.0, 5: 21.0}
