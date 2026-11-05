"""
Unit tests for idea 41's flow logic (plan Stage 3 Item 1): residual features use only data
available at inference, training features match inference features for the same tree, plus the
arms, the schedule, the ONNX export against PyTorch and the gate declaration. Graphs here are
real exports of untrained models and the walker is a stand-in for the tool: the tests check wiring,
and numbers never leave them. No C++ binary.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import memory_tool as T  # noqa: E402
import residual_features as RF  # noqa: E402
import run_flow as flow  # noqa: E402
import train_memory as TR  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
from nosp_train.models_recursive import batched_recursive_forward  # noqa: E402

CFG = T.load_config()
ARMS = {a.name: a for a in CFG.arms}


def _record(view=0, slot=0, parent_row=-1, depth=0, tris=100, rays=50, extents=(1.0, 1.0, 1.0)):
    rec = np.zeros(1, T.NODE_RECORD)[0]
    rec["view"], rec["slot"], rec["parentRow"], rec["depth"] = view, slot, parent_row, depth
    rec["triCount"], rec["rayCount"] = tris, rays
    rec["features"][3:6] = extents
    rec["labelAxis"] = T.LABEL_NOT_ASKED
    rec["appliedCost"] = rec["referenceCost"] = -1.0
    return rec


def _family():
    """A parent and its two children: 100 triangles split 75 / 25."""
    return np.array([_record(slot=0, tris=100, extents=(2.0, 1.0, 1.0)),
                     _record(slot=1, parent_row=0, depth=1, tris=75, extents=(1.5, 1.0, 1.0)),
                     _record(slot=2, parent_row=0, depth=1, tris=25, extents=(0.5, 1.0, 1.0))], T.NODE_RECORD)


class FakeWalk:
    """A stand-in for the tool: every applied row splits, children are deterministic in the
    slot and the parent's plane, and labels and costs appear only when asked for."""

    def __init__(self, label_axis=1, label_t=0.25, no_label_below=None):
        self.calls = []
        self.label_axis, self.label_t, self.no_label_below = label_axis, label_t, no_label_below

    def __call__(self, rows, view_ids, tag, label_depth=None, measure_depth=None):
        self.calls.append((tag, label_depth, measure_depth))
        out = {}
        for view in view_ids:
            planes = {int(r[1]): r for r in rows if int(r[0]) == view}
            recs, queue = [], [(0, -1, 0, 1000)]
            while queue:
                slot, parent, depth, tris = queue.pop(0)
                rec = _record(view, slot, parent, depth, tris=tris, rays=tris // 2, extents=(1.0 + slot, 1.0, 0.5 + depth))
                rec["features"][0] = 0.1 * (slot + 1) + 0.01 * view
                rec["camera"][0] = 0.5 + view
                row = len(recs)
                if slot in planes:
                    left = max(1, int(tris * (0.25 + 0.5 * float(planes[slot][4]))))
                    queue += [(2 * slot + 1, row, depth + 1, left), (2 * slot + 2, row, depth + 1, max(1, tris - left))]
                    if depth == measure_depth:
                        rec["appliedCost"], rec["referenceCost"] = 3.0 + float(planes[slot][4]), 3.0
                elif depth == label_depth:
                    stopped = self.no_label_below is not None and depth >= self.no_label_below
                    rec["labelAxis"] = T.LABEL_NO_SPLIT if stopped else self.label_axis
                    rec["labelT"] = 0.0 if stopped else self.label_t
                recs.append(rec)
            out[int(view)] = np.array(recs, T.NODE_RECORD)
        return out


def _graph(tmp_path, arm, seed=1337):
    torch.manual_seed(seed)
    extra = RF.lane_count(arm)
    core = TR.build_core(extra)
    # A negative leaf head so an untrained model splits, and the rollout has something to walk.
    torch.nn.init.constant_(core.leaf_head.bias, -5.0)
    return core, TR.export_step_graph(core, tmp_path / f"{arm.name}.onnx", extra)


# -- config and gate ------------------------------------------------------------------

def test_config_is_the_plans():
    assert [a.name for a in CFG.arms] == ["M0", "M1", "M2", "M3"]
    assert ARMS["M0"].inputs == () and ARMS["M2"].inputs == ("parent_prediction", "geometric_residual")
    assert ARMS["M3"].has("measured_residual") and not ARMS["M2"].has("measured_residual")
    assert CFG.levels == 3 and CFG.gate_max_ratio == 0.99 and CFG.precheck_max_ratio == 0.99
    assert [RF.lane_count(a) for a in CFG.arms] == [0, 5, 7, 8]


@pytest.mark.parametrize("field,value,match", [
    ("levels", 4, "1 to 3"), ("predicted_parent_rates", [0.5, 1.0], "rise from 0 to 1"),
    ("predicted_parent_rates", [0.0, 0.5], "rise from 0 to 1"), ("predicted_parent_rates", [0.0, 0.7, 0.3, 1.0], "rise from 0 to 1"),
    ("arms", {"M0": [], "M1": ["geometric_residual"], "M2": [], "M3": []}, "adds one input"),
    ("arms", {"M0": [], "M2": []}, "the plan declares")])
def test_config_refuses_what_would_break_the_comparison(tmp_path, field, value, match):
    raw = json.loads(T.CONFIG.read_text(encoding="utf-8"))
    raw[field] = value
    path = tmp_path / "a.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match=match):
        T.load_config(path)


def test_gate_declaration_is_consistent():
    assert flow.GATE == ("for every seed: pooled M2 (parent prediction + geometric residual) cost / pooled M0 "
                         "(hidden state only) cost at depth 3 on the held-out views <= 0.99")
    assert spec_consistency_errors(flow.GATE_SPEC.to_dict(), flow.GATE) == []
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.unit == "seed" and spec.min_units == 3 and spec.model_scored
    assert not spec.baseline_nested  # the control is another model's tree, not one of M2's choices
    assert spec.evaluate([{"unit": f"seed {s}", "ratio_vs_hidden_only": 0.99} for s in (1, 2, 3)], expected=3).verdict == "PASS"
    one_off = spec.evaluate([{"unit": "seed 1", "ratio_vs_hidden_only": 0.98}, {"unit": "seed 2", "ratio_vs_hidden_only": 0.98},
                             {"unit": "seed 3", "ratio_vs_hidden_only": 0.991}], expected=3)
    assert one_off.verdict == "FAIL" and one_off.passed == 2


def test_stages_are_the_declared_flow_and_nothing_is_called_decide():
    assert [s.name for s in flow.PIPE.stages] == ["dataset", "labels", "train_bound", "score_bound", "precheck",
                                                  "train_other", "score_other", "parity", "summary"]
    assert set(flow.BOUND_ARMS) | set(flow.OTHER_ARMS) == set(ARMS)
    assert flow.OTHER_ARMS == ("M1", "M2")
    for script in (IDEA / "scripts").glob("*.py"):
        text = script.read_text(encoding="utf-8")
        assert "def decide" not in text and ".decide(" not in text


def test_the_flow_keeps_the_controls_scale():
    full, quick = flow.PIPE.params.full, flow.PIPE.params.quick
    assert (full["views"], full["rays"], full["epochs"], full["views_holdout"]) == (240, 64, 60, 60)
    assert flow.PIPE.params.common["seeds"] == [1337, 7, 42]
    assert full["precheck_stops"] and not quick["precheck_stops"]
    assert full["epochs"] % len(CFG.predicted_parent_rates) == 0 and quick["epochs"] % len(CFG.predicted_parent_rates) == 0


# -- residual features ----------------------------------------------------------------

def test_geometric_residual_by_hand():
    parent, left, right = _family()
    got = RF.geometric_residual(parent, left, right)
    area = lambda x, y, z: 2.0 * (x * y + y * z + z * x)
    expected = (area(1.5, 1, 1) * 75 + area(0.5, 1, 1) * 25) / (area(2, 1, 1) * 100)
    assert got[0] == pytest.approx(0.5)
    assert got[1] == pytest.approx(expected)


def test_geometric_residual_of_a_flat_parent_box_has_no_proxy():
    parent, left, right = _family()
    parent["features"][3:6] = 0.0
    assert RF.geometric_residual(parent, left, right)[1] == 0.0


def test_geometric_residual_refuses_an_empty_split():
    parent, left, right = _family()
    parent["triCount"] = 0
    with pytest.raises(T.TreeMismatch, match="no triangles"):
        RF.geometric_residual(parent, left, right)


def test_measured_residual():
    rec = _record()
    rec["appliedCost"], rec["referenceCost"] = 3.3, 3.0
    assert RF.measured_residual(rec) == pytest.approx(0.1, abs=1e-6)
    rec["appliedCost"], rec["referenceCost"] = 0.0, 0.0  # no ray reached it
    assert RF.measured_residual(rec) == 0.0
    rec["appliedCost"], rec["referenceCost"] = -1.0, -1.0
    with pytest.raises(T.TreeMismatch, match="not measured"):
        RF.measured_residual(rec)


def test_memory_lanes_widths_and_values():
    records = _family()
    applied = {0: T.TreeNode(0, 2, 0.75)}
    assert RF.memory_lanes(records, applied, {}, ARMS["M0"])[0].shape == (3, 0)
    assert RF.memory_lanes(records, applied, {}, ARMS["M0"])[1].shape == (3, 0)
    prediction, residual = RF.memory_lanes(records, applied, {0: 0.2}, ARMS["M3"])
    assert prediction.shape == (3, 5) and residual.shape == (3, 3)
    np.testing.assert_array_equal(prediction[0], np.zeros(5))  # a root has no parent
    np.testing.assert_array_equal(residual[0], np.zeros(3))
    np.testing.assert_allclose(prediction[1], [0, 0, 1, 0.75, 1])
    np.testing.assert_allclose(prediction[2], prediction[1])
    assert residual[1, 0] == pytest.approx(0.5) and residual[2, 0] == pytest.approx(-0.5)  # signed toward the reader
    assert residual[1, 1] == residual[2, 1]
    assert residual[1, 2] == pytest.approx(0.2) and residual[2, 2] == pytest.approx(0.2)


def test_memory_lanes_refuse_a_child_without_its_parents_split():
    with pytest.raises(T.TreeMismatch, match="no applied split"):
        RF.memory_lanes(_family(), {}, {}, ARMS["M1"])


def test_deployable_lanes_read_nothing_only_a_trace_can_supply():
    """Plan Stage 3 Item 1. Rays and everything the labeler or a per-node trace produced can be
    garbage, and M1 and M2 do not move. M3 is the one arm that does."""
    records = _family()
    applied = {0: T.TreeNode(0, 1, 0.5)}
    clean = {name: RF.memory_lanes(records, applied, {0: 0.1}, ARMS[name]) for name in ("M1", "M2", "M3")}
    dirty = records.copy()
    dirty["rayCount"] = 1
    dirty["labelAxis"] = 2
    dirty["labelT"] = 0.9
    dirty["appliedCost"] = 99.0
    dirty["referenceCost"] = 1.0
    for name in ("M1", "M2"):
        got = RF.memory_lanes(dirty, applied, {0: 123.0}, ARMS[name])
        np.testing.assert_array_equal(got[0], clean[name][0])
        np.testing.assert_array_equal(got[1], clean[name][1])
    assert not np.array_equal(RF.memory_lanes(dirty, applied, {0: 123.0}, ARMS["M3"])[1], clean["M3"][1])


def test_a_trace_is_asked_for_only_by_m3_and_a_label_only_in_training(tmp_path):
    for name in ("M0", "M1", "M2"):
        walk = FakeWalk()
        _, graph = _graph(tmp_path, ARMS[name])
        TR.rollout([0], TR.StepSession(graph), ARMS[name], 3, walk, "t")
        assert all(label is None and measure is None for _, label, measure in walk.calls), name
    walk = FakeWalk()
    _, graph = _graph(tmp_path, ARMS["M3"])
    TR.rollout([0], TR.StepSession(graph), ARMS["M3"], 3, walk, "t")
    assert [c[1:] for c in walk.calls] == [(None, None), (None, 0), (None, 1)]


# -- rollout --------------------------------------------------------------------------

def test_rate_zero_is_the_label_tree_without_a_model():
    trees = TR.rollout([0, 1], None, ARMS["M3"], 3, FakeWalk(), "t", rate=0.0, with_targets=True)
    for tree in trees.values():
        assert sorted(tree.applied) == list(range(7))
        assert all((n.axis, n.t) == (1, 0.25) for n in tree.applied.values())
        assert sorted(s for s, v in tree.targets.items() if v is not None) == list(range(7))
        assert sorted(tree.measured) == list(range(7))
        assert sorted(int(s) for s in tree.records["slot"]) == list(range(15))


def test_labels_that_stop_leave_the_node_a_leaf():
    trees = TR.rollout([0], None, ARMS["M0"], 3, FakeWalk(no_label_below=1), "t", rate=0.0, with_targets=True)
    assert sorted(trees[0].applied) == [0]
    assert trees[0].targets[1] is None and trees[0].targets[2] is None
    batch = TR.node_batch(trees, ARMS["M0"], 3)
    np.testing.assert_array_equal(batch.has_split, [True, False, False])
    np.testing.assert_array_equal(batch.stop, [0.0, 1.0, 1.0])


def test_rollout_refuses_a_mode_it_cannot_serve(tmp_path):
    with pytest.raises(ValueError, match="needs a step graph"):
        TR.rollout([0], None, ARMS["M0"], 3, FakeWalk(), "t", rate=1.0)
    with pytest.raises(ValueError, match="needs them asked for"):
        TR.rollout([0], None, ARMS["M0"], 3, FakeWalk(), "t", rate=0.0)
    _, graph = _graph(tmp_path, ARMS["M0"])
    with pytest.raises(ValueError, match="needs a generator"):
        TR.rollout([0], TR.StepSession(graph), ARMS["M0"], 3, FakeWalk(), "t", rate=0.5, with_targets=True)


def test_a_partial_rate_mixes_model_and_label_splits(tmp_path):
    _, graph = _graph(tmp_path, ARMS["M2"])
    trees = TR.rollout(range(6), TR.StepSession(graph), ARMS["M2"], 3, FakeWalk(label_axis=1, label_t=0.123), "t", rate=0.5,
                       rng=np.random.default_rng(3), with_targets=True)
    from_label = [abs(n.t - 0.123) < 1e-6 for tree in trees.values() for n in tree.applied.values()]
    assert any(from_label) and not all(from_label)


def test_a_graph_given_the_wrong_lanes_refuses(tmp_path):
    _, graph = _graph(tmp_path, ARMS["M2"])
    with pytest.raises(ValueError, match="camera lanes"):
        TR.StepSession(graph).run(_family(), np.zeros((3, 0), np.float32), np.zeros((3, 0), np.float32))


@pytest.mark.parametrize("name", ["M0", "M1", "M2", "M3"])
def test_training_and_inference_features_match_for_the_same_tree(tmp_path, name):
    """Plan Stage 3 Item 1: the same graph builds the same tree whether or not targets are asked
    for, and every node of it carries the same feature lanes and memory lanes either way."""
    arm = ARMS[name]
    _, graph = _graph(tmp_path, arm)
    session = TR.StepSession(graph)
    inference = TR.rollout([0, 1], session, arm, 3, FakeWalk(), "i")
    training = TR.rollout([0, 1], session, arm, 3, FakeWalk(), "t", rate=1.0, with_targets=True)
    for view in (0, 1):
        assert inference[view].applied == training[view].applied
        assert inference[view].applied, "the fixture must build a tree"
        at_inference = inference[view].records
        at_training = training[view].records
        by_slot = {int(r["slot"]): i for i, r in enumerate(at_training)}
        rows = [by_slot[int(r["slot"])] for r in at_inference]
        np.testing.assert_array_equal(at_inference["features"], at_training["features"][rows])
        np.testing.assert_array_equal(at_inference["camera"], at_training["camera"][rows])
        memory_i = RF.memory_lanes(at_inference, inference[view].applied, inference[view].measured, arm)
        memory_t = RF.memory_lanes(at_training, training[view].applied, training[view].measured, arm)
        np.testing.assert_array_equal(memory_i[0], memory_t[0][rows])
        np.testing.assert_array_equal(memory_i[1], memory_t[1][rows])
    batch = TR.node_batch(training, arm, 3)
    assert batch.camera.shape[1] == 12 + RF.lane_count(arm)
    view0 = len(training[0].records)
    expect = np.concatenate([training[0].records["camera"], *RF.memory_lanes(training[0].records, training[0].applied, training[0].measured, arm)], axis=1)
    np.testing.assert_array_equal(batch.camera[:view0], expect)


# -- batches --------------------------------------------------------------------------

def test_batches_offset_parents_per_tree():
    trees = TR.rollout([0, 1], None, ARMS["M0"], 2, FakeWalk(), "t", rate=0.0, with_targets=True)
    batch = TR.node_batch(trees, ARMS["M0"], 2)
    n = len(trees[0].records)
    assert batch.parent[0] == -1 and batch.parent[n] == -1
    np.testing.assert_array_equal(batch.parent[n + 1:], trees[1].records["parentRow"][1:] + n)
    twice = TR.merge_batches([batch, batch])
    assert len(twice.parent) == 2 * len(batch.parent)
    np.testing.assert_array_equal(twice.parent[len(batch.parent) + 1:n + len(batch.parent)], batch.parent[1:n] + len(batch.parent))


def test_batch_refuses_a_reached_node_without_a_label():
    trees = TR.rollout([0], None, ARMS["M0"], 2, FakeWalk(), "t", rate=0.0, with_targets=True)
    del trees[0].targets[1]
    with pytest.raises(T.TreeMismatch, match="no label"):
        TR.node_batch(trees, ARMS["M0"], 2)


def test_the_last_level_is_stop_and_no_split_target():
    trees = TR.rollout([0], None, ARMS["M0"], 2, FakeWalk(), "t", rate=0.0, with_targets=True)
    batch = TR.node_batch(trees, ARMS["M0"], 2)
    depth = trees[0].records["depth"]
    assert not batch.has_split[depth == 2].any() and (batch.stop[depth == 2] == 1.0).all()
    assert batch.has_split[depth < 2].all() and (batch.stop[depth < 2] == 0.0).all()


# -- model and training ---------------------------------------------------------------

def test_m0_is_idea_09s_frozen_graph_shape(tmp_path):
    _, graph = _graph(tmp_path, ARMS["M0"])
    assert TR.StepSession(graph).camera_width == 12


@pytest.mark.parametrize("name", ["M0", "M1", "M2", "M3"])
def test_onnx_matches_pytorch_and_the_memory_step(tmp_path, name):
    arm = ARMS[name]
    core, graph = _graph(tmp_path, arm)
    records = FakeWalk()([T.node_row(0, T.TreeNode(0, 1, 0.5))], [0], "t")[0]
    records = np.array(records, T.NODE_RECORD)
    prediction, residual = RF.memory_lanes(records, {0: T.TreeNode(0, 1, 0.5)}, {0: 0.1}, arm)
    logits, t, leaf = TR.StepSession(graph).run(records, prediction, residual)
    features = torch.from_numpy(records["features"].astype(np.float32))
    camera = torch.from_numpy(np.concatenate([records["camera"].astype(np.float32), prediction, residual], axis=1))
    parent = torch.from_numpy(records["parentRow"].astype(np.int64))
    with torch.no_grad():
        want_logits, want_t, want_leaf, _ = batched_recursive_forward(core, features, camera, parent)
        step = TR.MemoryStep(RF.lane_count(arm))
        step.core = core
        h_root = core.root_hidden(1, device=features.device, dtype=features.dtype)
        _, one_logits, one_t, one_leaf = step(h_root, features[:1], torch.from_numpy(records["camera"][:1].astype(np.float32)),
                                              torch.from_numpy(prediction[:1]), torch.from_numpy(residual[:1]))
    n = len(records)
    np.testing.assert_allclose(logits[:n], want_logits.numpy(), atol=1e-5)
    np.testing.assert_allclose(t[:n], want_t.numpy().reshape(-1), atol=1e-5)
    np.testing.assert_allclose(leaf[:n], want_leaf.numpy().reshape(-1), atol=1e-5)
    np.testing.assert_allclose(one_logits.numpy()[0], logits[0], atol=1e-5)
    np.testing.assert_allclose(float(one_t), t[0], atol=1e-5)
    np.testing.assert_allclose(float(one_leaf), leaf[0], atol=1e-5)


def _trained(tmp_path, name, seed=1337):
    arm = ARMS[name]
    walk = FakeWalk()
    base = TR.rollout([0, 1, 2], None, CFG.arm("M3"), 2, walk, "label", rate=0.0, with_targets=True)
    dataset = tmp_path / "d.nospds"
    dataset.write_bytes(b"not read past its hash")
    info = TR.train_arm(arm, base, seed=seed, epochs=4, rates=(0.0, 0.5), levels=2, walk=walk, out_dir=tmp_path / name, dataset=dataset, tag="t")
    return info, walk


@pytest.mark.parametrize("name", ["M0", "M2", "M3"])
def test_training_is_deterministic_and_learns(tmp_path, name):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    one, _ = _trained(tmp_path / "a", name)
    two, walk = _trained(tmp_path / "b", name)
    assert one["first_loss"] == two["first_loss"] and one["final_loss"] == two["final_loss"]
    assert one["final_loss"] < one["first_loss"]
    assert Path(one["onnx"]).read_bytes() != b""
    assert any(tag.startswith("t_round1") for tag, _, _ in walk.calls)


def test_training_refuses_a_schedule_it_cannot_run(tmp_path):
    base = TR.rollout([0], None, CFG.arm("M3"), 2, FakeWalk(), "l", rate=0.0, with_targets=True)
    dataset = tmp_path / "d"
    with pytest.raises(ValueError, match="do not divide"):
        TR.train_arm(ARMS["M0"], base, seed=1, epochs=5, rates=(0.0, 1.0), levels=2, walk=FakeWalk(), out_dir=tmp_path, dataset=dataset, tag="t")
    with pytest.raises(ValueError, match="must start at 0"):
        TR.train_arm(ARMS["M0"], base, seed=1, epochs=4, rates=(0.5, 1.0), levels=2, walk=FakeWalk(), out_dir=tmp_path, dataset=dataset, tag="t")


# -- tools ----------------------------------------------------------------------------

def test_pooled_ratio_refuses_different_views():
    assert T.pooled_ratio({0: 1.0, 1: 3.0}, {0: 2.0, 1: 2.0}) == pytest.approx(1.0)
    with pytest.raises(ValueError, match="same views"):
        T.pooled_ratio({0: 1.0}, {1: 1.0})


def test_node_file_refuses_another_format(tmp_path):
    bad = tmp_path / "n.bin"
    bad.write_bytes(b"NOSPX39N" + b"\0" * 16)
    with pytest.raises(T.TreeMismatch, match="not an x41"):
        T.read_node_records(bad)


def test_rows_and_no_split_rows():
    rows = T.trees_to_rows({1: [T.TreeNode(1, 0, 0.5), T.TreeNode(0, 2, 0.25)], 0: []})
    assert [r[:2] for r in rows] == [[0, 0], [1, 0], [1, 1]]
    assert rows[0][3] == -1.0
    assert T.trees_to_rows({0: []}, fill_empty=False) == []


def test_hier_tie_catches_a_moved_plane():
    a = [[0, 0, 0, 1.0, 0.5, 0.0, 0.0]]
    assert T.assert_rows_match_hier(a, a) == 1
    with pytest.raises(T.TreeMismatch):
        T.assert_rows_match_hier(a, [[0, 0, 0, 1.0, 0.6, 0.0, 0.0]])
    with pytest.raises(T.TreeMismatch):
        T.assert_rows_match_hier(a, [[0, 1, 0, 1.0, 0.5, 0.0, 0.0]])
