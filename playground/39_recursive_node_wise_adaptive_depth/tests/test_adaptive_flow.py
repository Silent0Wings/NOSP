"""
Unit tests for idea 39's flow logic (plan Stage 3 Item 1): expansion never exceeds the cap,
determinism for a fixed seed, the ONNX export against PyTorch, plus shape enumeration, the oracle,
the replay and the gate declaration. Graphs here are real exports of untrained models and the
walker is a stand-in for the tool: the tests check wiring, and numbers never leave them.
No C++ binary.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import run_flow as flow  # noqa: E402
import stop_labels as SL  # noqa: E402
import train_adaptive_depth as TR  # noqa: E402
import tree_tool as T  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
from nosp_train.models_recursive import batched_recursive_forward  # noqa: E402

CFG = T.load_config()


# -- config and gate ------------------------------------------------------------------

def test_config_is_the_plans():
    assert CFG.node_caps == (7, 15) and CFG.gate_node_cap == 15
    assert CFG.max_levels == 4
    assert CFG.gate_max_ratio == 0.98 and CFG.precheck_min_gain_pct == 2.0
    assert flow.PIPE is not None


@pytest.mark.parametrize("field,value,match", [("gate_node_cap", 3, "not one of"), ("max_levels", 3, "no deeper level"),
                                               ("max_levels", 5, "1 to 4"), ("node_caps", [9, 15], "no full tree")])
def test_config_refuses_what_would_break_the_comparison(tmp_path, field, value, match):
    raw = {"node_caps": [7, 15], "gate_node_cap": 15, "max_levels": 4, "split": {"seed": 1}, "gate_max_ratio": 0.98,
           "precheck_min_gain_pct": 2.0}
    raw[field] = value
    path = tmp_path / "b.json"
    path.write_text(__import__("json").dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        T.load_config(path)


def test_gate_declaration_is_consistent():
    assert spec_consistency_errors(flow.GATE_SPEC.to_dict(), flow.GATE) == []
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert not spec.baseline_nested  # the control is another model's tree, not one of the adaptive model's choices
    passing = spec.evaluate([{"unit": f"seed {s}", "ratio_vs_fixed_depth": 0.97} for s in (1, 2, 3)], expected=3)
    assert passing.verdict == "PASS"
    one_off = spec.evaluate([{"unit": "seed 1", "ratio_vs_fixed_depth": 0.97}, {"unit": "seed 2", "ratio_vs_fixed_depth": 0.97},
                             {"unit": "seed 3", "ratio_vs_fixed_depth": 0.981}], expected=3)
    assert one_off.verdict == "FAIL" and one_off.passed == 2


def test_stages_are_the_declared_flow_with_one_deciding():
    names = [s.name for s in flow.PIPE.stages]
    assert names == ["dataset", "labels", "precheck", "train", "predict", "score", "parity", "summary"]


def test_node_cap_arithmetic():
    assert [T.splits_for_cap(c) for c in (1, 3, 7, 15)] == [0, 1, 3, 7]
    assert [T.fixed_levels_for_cap(c) for c in (3, 7, 15)] == [1, 2, 3]
    for bad in (1, 9):
        with pytest.raises(ValueError):
            T.fixed_levels_for_cap(bad)


def test_assert_within_cap_counts_nodes_not_rows():
    tree = {0: [T.TreeNode(n, 0, 0.5) for n in (0, 1, 2)]}
    T.assert_within_cap(T.trees_to_rows(tree), 7)
    with pytest.raises(T.TreeMismatch, match="over the cap"):
        T.assert_within_cap(T.trees_to_rows(tree), 5)
    T.assert_within_cap(T.trees_to_rows({3: []}), 1)  # a no-split row is the root alone


def test_split_is_the_controls():
    from train_recursive_predictor import SPLIT_SEED, split_views

    assert CFG.split_seed == SPLIT_SEED
    for n, holdout in ((240, 60), (24, 6)):
        assert tuple(T.split_views(n, holdout, CFG.split_seed)) == tuple(split_views(n, holdout))


# -- shapes and oracle ----------------------------------------------------------------

def test_shape_enumeration_counts_rooted_subtrees():
    # Binary trees of at most four levels: 1, 1, 2, 5, 14, 26, 44, 69 trees of 0..7 nodes.
    masks = SL.enumerate_masks(4, 7)
    counts = [sum(1 for m in masks if SL.popcount(m) == k) for k in range(8)]
    assert counts == [1, 1, 2, 5, 14, 26, 44, 69]
    assert len(set(masks)) == len(masks) and sum(counts) == 162


def test_every_shape_is_rooted_and_inside_the_levels():
    for mask in SL.enumerate_masks(4, 7):
        for slot in SL.slots_of(mask):
            assert slot < 15
            assert slot == 0 or (mask >> ((slot - 1) // 2)) & 1


def test_fixed_masks_are_enumerated_shapes():
    assert SL.full_mask(2) == 0b111 and SL.full_mask(3) == 0b1111111
    masks = set(SL.enumerate_masks(4, 7))
    assert {SL.full_mask(1), SL.full_mask(2), SL.full_mask(3)} <= masks


def test_oracle_is_the_cheapest_within_budget_and_prefers_the_real_tree():
    costs = {0: 100.0, 0b1: 90.0, 0b11: 80.0, 0b111: 70.0, 0b1011: 60.0}
    assert SL.oracle_mask(costs, 3) == 0b1011
    assert SL.oracle_mask(costs, 2) == 0b11
    # A mask naming a node the view's tree lacks costs the same as the tree it really is.
    assert SL.oracle_mask({0b1: 5.0, 0b11: 5.0, 0b101: 5.0}, 2) == 0b1


def test_oracle_gain_is_measured_against_the_fixed_shape():
    table = {0: {0b111: 100.0, 0b1011: 90.0}, 1: {0b111: 100.0, 0b1011: 110.0}}
    assert SL.oracle_gain_pct(table, [0, 1], 3, 0b111) == pytest.approx(5.0)  # 190 / 200


def test_replay_builds_the_shape_within_budget():
    mask = 0b10001011  # 0, 1, 3, 7: a spine to level four
    steps = SL.replay(mask, 7, 4)
    assert [s.remaining for s in steps] == [7, 6, 5, 4, 3]
    assert steps[0].frontier == (0,) and steps[0].split == (0,)
    assert steps[1].decided == (0,) and steps[1].decided_budgets == (7,) and steps[1].frontier == (1, 2)
    assert steps[1].split == (1,)
    assert steps[3].decided == (0, 1, 3) and steps[3].split == (7,)
    assert steps[4].split == ()  # budget left, and the oracle stops everywhere
    for step in steps:
        assert set(step.split) <= set(step.frontier)
        assert all(f < 15 for f in step.frontier)


def test_replay_of_a_shape_using_the_whole_budget_has_no_stop_step():
    assert [s.remaining for s in SL.replay(0b111, 3, 4)] == [3, 2, 1]
    assert SL.replay(0, 3, 4)[0].frontier == (0,) and SL.replay(0, 3, 4)[0].split == ()
    with pytest.raises(ValueError):
        SL.replay(0b111, 2, 4)


def test_deep_labels_must_extend_the_engine_labels():
    deep = [[0, 0, 0, 1.0, 0.5, 0.0, 0.0], [0, 1, 0, 2.0, 0.25, 0.0, 0.0], [0, 7, 0, 0.0, 0.75, 0.0, 0.0]]
    hier = [[0, 0, 0, 1.0, 0.5, 0.0, 0.0], [0, 1, 0, 2.0, 0.25, 0.0, 0.0]]
    assert T.assert_deep_extends_hier(deep, hier) == 2
    with pytest.raises(T.TreeMismatch, match=".hier"):
        T.assert_deep_extends_hier(deep, [hier[0], [0, 1, 0, 0.0, 0.25, 0.0, 0.0]])
    with pytest.raises(T.TreeMismatch, match="other nodes"):
        T.assert_deep_extends_hier(deep, hier[:1])


# -- model and export -----------------------------------------------------------------

def _inputs(n=15, width=13, seed=3):
    rng = np.random.default_rng(seed)
    features = rng.standard_normal((n, 24)).astype(np.float32)
    camera = rng.standard_normal((n, width)).astype(np.float32)
    parent = np.array([-1] + [(i - 1) // 2 for i in range(1, n)], np.int64)
    return features, camera, parent


def _records(slots, seed=5):
    rng = np.random.default_rng(seed)
    row_of = {s: i for i, s in enumerate(slots)}
    recs = np.zeros(len(slots), T.NODE_RECORD)
    for i, slot in enumerate(slots):
        recs[i]["slot"] = slot
        recs[i]["parentRow"] = -1 if slot == 0 else row_of[(slot - 1) // 2]
        depth = 0
        while slot > 0:
            slot = (slot - 1) // 2
            depth += 1
        recs[i]["depth"] = depth
        recs[i]["features"] = rng.standard_normal(24)
        recs[i]["camera"] = rng.standard_normal(12)
    return recs


def _export(tmp_path, budget, seed=1, name="m.onnx"):
    torch.manual_seed(seed)
    core = TR.build_core(budget)
    return core, TR.export_step_graph(core.eval(), tmp_path / name, budget)


@pytest.mark.parametrize("budget,width", [(True, 13), (False, 12)])
def test_onnx_export_matches_pytorch(tmp_path, budget, width):
    core, path = _export(tmp_path, budget)
    features, camera, parent = _inputs(width=width)
    with torch.no_grad():
        logits, offset, leaf, _ = batched_recursive_forward(core, torch.from_numpy(features), torch.from_numpy(camera),
                                                            torch.from_numpy(parent), levels=4)
    import onnxruntime as ort
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    out = session.run(None, {"node_features": features, "camera_features": camera, "parent_index": parent})
    assert np.allclose(out[0], logits.numpy(), atol=1e-5)
    assert np.allclose(out[1], offset.numpy(), atol=1e-5)
    assert np.allclose(out[2], leaf.numpy(), atol=1e-5)


def test_adaptive_step_is_the_core_step_with_the_budget_lane():
    step = TR.AdaptiveStep().eval()
    h = torch.zeros(4, 64)
    g = torch.ones(4, 24) * 0.5
    v = torch.ones(4, 12) * 0.25
    budget = torch.tensor([[0.0], [0.2], [0.6], [14.0 / 15.0]])
    with torch.no_grad():
        h_child, axis_logits, t, stop_logit = step(h, g, v, budget)
        assert h_child.shape == (4, 64) and axis_logits.shape == (4, 3) and t.shape == (4, 1) and stop_logit.shape == (4, 1)
        assert torch.equal(h_child, step.core.step(h, g, torch.cat([v, budget], dim=1)))
        assert torch.equal(torch.sigmoid(stop_logit), torch.sigmoid(step.core.leaf_head(h_child)))
        assert not torch.equal(stop_logit[0], stop_logit[3])  # the budget reaches the stop head


def test_budget_lane_scale():
    assert TR.budget_lane(7) == pytest.approx(14.0 / 15.0)
    assert TR.budget_lane(0) == 0.0


def test_session_refuses_a_tree_over_the_static_batch_and_a_wrong_budget_lane(tmp_path):
    _, path = _export(tmp_path, True)
    session = TR.StepSession(path)
    with pytest.raises(ValueError, match="static batch"):
        session.run(_records(list(range(16))), np.zeros(16))
    with pytest.raises(ValueError, match="camera lanes"):
        session.run(_records([0]))


def test_padding_rows_do_not_touch_a_trees_outputs(tmp_path):
    core, path = _export(tmp_path, True)
    recs = _records([0, 1, 2])
    budgets = np.array([0.5, 0.4, 0.4], np.float32)
    logits, t, stop = TR.StepSession(path).run(recs, budgets)
    assert logits.shape == (15, 3) and t.shape == (15,) and stop.shape == (15,)
    # The tree alone, no padding: the 15-row graph's first three rows are this tree's answers.
    camera = np.concatenate([recs["camera"].astype(np.float32), budgets.reshape(-1, 1)], axis=1)
    with torch.no_grad():
        alone = batched_recursive_forward(core, torch.from_numpy(recs["features"].astype(np.float32)), torch.from_numpy(camera),
                                          torch.from_numpy(recs["parentRow"].astype(np.int64)), levels=4)
    assert np.allclose(logits[:3], alone[0].numpy(), atol=1e-5)
    assert np.allclose(t[:3], alone[1].numpy().reshape(-1), atol=1e-5)
    assert np.allclose(stop[:3], alone[2].numpy().reshape(-1), atol=1e-5)


# -- rollout --------------------------------------------------------------------------

def fake_walk(refuse=frozenset()):
    """What the tool reports: every node of the tree, breadth first. `refuse` holds heap nodes
    whose row gets no children, as a refused split does."""
    calls = []

    def walk(rows, view_ids, tag):
        calls.append((len(rows), tag))
        out = {}
        for view in view_ids:
            present = {int(r[1]) for r in rows if int(r[0]) == view}
            slots = [0]
            i = 0
            while i < len(slots):
                s = slots[i]
                if s in present and s not in refuse:
                    slots += list(SL.children(s))
                i += 1
            out[int(view)] = _records(slots, seed=int(view) + 11)
            for j, s in enumerate(slots):
                out[int(view)][j]["refused"] = int(s in present and s in refuse)
        return out
    walk.calls = calls
    return walk


class Scripted:
    """A session whose stop score comes from the caller, so a rollout's rules can be tested."""
    batch = 15
    camera_width = 13

    def __init__(self, stop_of):
        self.stop_of = stop_of
        self.budgets = []

    def run(self, records, budgets=None):
        self.budgets.append({int(r["slot"]): float(b) for r, b in zip(records, budgets)})
        n = self.batch
        stop = np.ones(n, np.float32)
        for i, rec in enumerate(records):
            stop[i] = self.stop_of(int(rec["slot"]))
        return np.tile(np.array([0.1, 0.9, 0.2], np.float32), (n, 1)), np.full(n, 0.3, np.float32), stop


def test_pick_split_is_best_first_and_stops():
    assert TR.pick_split([(0, 0.4), (1, 0.2), (2, 0.3)]) == 1
    assert TR.pick_split([(0, 0.2), (1, 0.2)]) == 0  # ties to the first listed
    assert TR.pick_split([(0, 0.5), (1, 0.9)]) is None  # all say stop
    assert TR.pick_split([]) is None
    with pytest.raises(ValueError):
        TR.pick_split([(0, float("nan"))])


@pytest.mark.parametrize("cap", [7, 15])
def test_expansion_never_exceeds_the_cap_with_a_real_graph(tmp_path, cap):
    _, path = _export(tmp_path, True)
    trees = TR.expand_views([0, 1, 2], TR.StepSession(path), cap, 4, fake_walk(), "t")
    for nodes in trees.values():
        assert 2 * len(nodes) + 1 <= cap


@pytest.mark.parametrize("cap", [7, 15])
def test_expansion_spends_exactly_the_budget_when_nothing_stops(cap):
    step = Scripted(lambda _slot: 0.0)
    trees = TR.expand_views([0], step, cap, 4, fake_walk(), "t")
    assert 2 * len(trees[0]) + 1 == cap


def test_expansion_follows_the_stop_scores_past_depth_three():
    # A spine: only the left child is ever willing to split.
    spine = {0: 0.1, 1: 0.2, 3: 0.3, 7: 0.4}
    step = Scripted(lambda s: spine.get(s, 0.9))
    trees = TR.expand_views([4], step, 15, 4, fake_walk(), "t")
    assert [n.node for n in trees[4]] == [0, 1, 3, 7]  # stops early: budget left, all stop
    assert all(n.axis == 1 and n.t == pytest.approx(0.3) for n in trees[4])


def test_expansion_never_decides_below_the_last_level():
    step = Scripted(lambda s: 0.0 if s < 15 else 1.0)
    trees = TR.expand_views([0], step, 15, 4, fake_walk(), "t")
    assert all(n.node < 15 for n in trees[0])
    # A stop score of zero on deeper nodes must not be able to pull one in either.
    step = Scripted(lambda s: 0.0 if s >= 7 else 0.1)
    assert all(n.node < 15 for n in TR.expand_views([0], step, 15, 4, fake_walk(), "t")[0])


def test_budget_lane_keeps_the_value_a_node_was_decided_at():
    step = Scripted(lambda s: 0.1 if s in (0, 1) else 0.9)
    TR.expand_views([0], step, 15, 4, fake_walk(), "t")
    assert step.budgets[0] == {0: pytest.approx(14.0 / 15.0)}
    assert step.budgets[1][0] == pytest.approx(14.0 / 15.0)
    assert step.budgets[1][1] == pytest.approx(12.0 / 15.0)
    assert step.budgets[2][0] == pytest.approx(14.0 / 15.0)
    assert step.budgets[2][1] == pytest.approx(12.0 / 15.0)  # decided last step, at that step's budget
    assert step.budgets[2][3] == pytest.approx(10.0 / 15.0)  # still on the frontier


def test_a_refused_split_spends_its_budget_and_has_no_children():
    step = Scripted(lambda s: 0.0 if s == 0 else 1.0)
    trees = TR.expand_views([0], step, 15, 4, fake_walk(refuse=frozenset({0})), "t")
    assert [n.node for n in trees[0]] == [0]


def test_a_root_that_stops_scores_as_the_no_split_row():
    trees = TR.expand_views([9], Scripted(lambda _s: 1.0), 15, 4, fake_walk(), "t")
    assert trees[9] == []
    assert T.trees_to_rows(trees) == [T.no_split_row(9)]
    assert T.is_no_split(T.no_split_row(9))
    assert T.splits_by_view(T.trees_to_rows(trees)) == {9: 0}


def test_views_run_independently_of_each_other():
    step = Scripted(lambda s: 0.1 if s == 0 else 0.9)
    together = TR.expand_views([0, 1], step, 7, 4, fake_walk(), "t")
    alone = TR.expand([0][0], Scripted(lambda s: 0.1 if s == 0 else 0.9), 7, 4, fake_walk())
    assert together[0] == alone


def test_rollout_is_deterministic_for_a_fixed_seed(tmp_path):
    _, one = _export(tmp_path, True, seed=7, name="a.onnx")
    _, two = _export(tmp_path, True, seed=7, name="b.onnx")
    assert one.read_bytes() == two.read_bytes()
    first = TR.expand_views([0, 1], TR.StepSession(one), 15, 4, fake_walk(), "t")
    second = TR.expand_views([0, 1], TR.StepSession(two), 15, 4, fake_walk(), "t")
    assert first == second


def test_fixed_rollout_stays_on_its_levels_and_reads_the_leaf_head(tmp_path):
    class Leafy:
        def __init__(self, leaf):
            self.leaf = leaf

        def run(self, records, budgets=None):
            assert budgets is None  # the control has no budget input
            return np.tile(np.array([0.9, 0.1, 0.2], np.float32), (15, 1)), np.full(15, 0.5, np.float32), np.full(15, self.leaf, np.float32)

    for levels, nodes in ((2, [0, 1, 2]), (3, [0, 1, 2, 3, 4, 5, 6])):
        got = TR.predict_fixed([0], Leafy(0.1), levels, fake_walk(), "t")
        assert [n.node for n in got[0]] == nodes
    assert TR.predict_fixed([0], Leafy(0.5), 3, fake_walk(), "t")[0] == []  # >= 0.5 stops the node

    _, path = _export(tmp_path, False)
    trees = TR.predict_fixed([0, 1], TR.StepSession(path), 3, fake_walk(), "t")
    T.assert_within_cap(T.trees_to_rows(trees), 15)


# -- training -------------------------------------------------------------------------

def _walked(views):
    deep = [s for s in range(31)]
    return {v: _records(deep, seed=v + 2) for v in views}


def _deep_rows(views):
    return [[v, s, 0, float(s % 3), 0.25 + 0.01 * s, 0.0, 0.0] for v in views for s in range(15)]


def test_fixed_batch_is_idea_09s_training_set():
    batch = TR.fixed_batch(_walked([0]), _deep_rows([0]), 3)
    assert len(batch.parent) == 15  # 7 splits and their 8 children
    assert int(batch.has_split.sum()) == 7 and batch.decide.all()
    assert batch.stop.tolist() == [0.0] * 7 + [1.0] * 8
    assert batch.camera.shape[1] == 12


def test_adaptive_batch_holds_one_tree_per_step_and_the_oracles_answers():
    mask = 0b10001011
    batch = TR.adaptive_batch(_walked([0]), _deep_rows([0]), {15: {0: mask}}, 4)
    assert batch.camera.shape[1] == 13
    steps = SL.replay(mask, 7, 4)
    assert len(batch.parent) == sum(len(s.decided) + len(s.frontier) for s in steps)
    assert int(batch.decide.sum()) == sum(len(s.frontier) for s in steps)
    assert int((batch.stop[batch.decide] == 0.0).sum()) == SL.popcount(mask)
    # The first tree is the root alone, at the full budget, and it splits.
    assert batch.parent[0] == -1 and batch.decide[0] and batch.stop[0] == 0.0
    assert batch.camera[0, 12] == pytest.approx(14.0 / 15.0)
    # Parents stay inside their own tree: the second tree's root is row 1.
    assert batch.parent[1] == -1 and batch.parent[2] == 1 and batch.parent[3] == 1


def test_adaptive_batch_labels_axis_and_t_on_stopped_nodes_too():
    batch = TR.adaptive_batch(_walked([0]), _deep_rows([0]), {7: {0: 0b1}}, 4)
    assert bool(batch.has_split[batch.stop == 1.0].any())


def test_training_runs_and_is_deterministic(tmp_path, monkeypatch):
    calls = []
    import onnx_provenance
    monkeypatch.setattr(onnx_provenance, "provenance_for_dataset", lambda ds, ck: {"nosp.dataset_sha256": "x"})
    monkeypatch.setattr(onnx_provenance, "stamp_onnx", lambda path, props: calls.append(path))
    dataset = tmp_path / "d.nospds"
    batch = TR.adaptive_batch(_walked([0, 1]), _deep_rows([0, 1]), {15: {0: 0b111, 1: 0b1011}, 7: {0: 0b111, 1: 0b1}}, 4)
    one = TR.train_step_model(batch, seed=1, epochs=3, out_dir=tmp_path / "a", dataset=dataset, budget=True)
    two = TR.train_step_model(batch, seed=1, epochs=3, out_dir=tmp_path / "b", dataset=dataset, budget=True)
    three = TR.train_step_model(batch, seed=2, epochs=3, out_dir=tmp_path / "c", dataset=dataset, budget=True)
    assert Path(one["onnx"]).read_bytes() == Path(two["onnx"]).read_bytes()
    assert Path(one["onnx"]).read_bytes() != Path(three["onnx"]).read_bytes()
    assert one["final_loss"] < one["first_loss"] and len(calls) == 3
    assert TR.StepSession(Path(one["onnx"])).camera_width == 13


def test_training_refuses_labels_without_a_split(tmp_path):
    batch = TR.fixed_batch({0: _records([0])}, [], 3)
    with pytest.raises(ValueError, match="no split"):
        TR.train_step_model(batch, seed=1, epochs=1, out_dir=tmp_path, dataset=tmp_path / "d", budget=False)


def test_pooled_ratio_refuses_other_views():
    assert T.pooled_ratio({1: 2.0, 2: 2.0}, {1: 4.0, 2: 4.0}) == 0.5
    with pytest.raises(ValueError):
        T.pooled_ratio({1: 2.0}, {2: 2.0})
