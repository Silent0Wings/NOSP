"""
Idea 60's flow (copied from idea 43) against the real graph and the real tools, on a tiny dataset (plan Stage 3 Items 1 and
4): the exposed hidden state is the graph's own, collapse conserves triangles on a real walk, the
table agrees with nosp_pred_eval on every kind of tree, and the head's exported graph is the head.
The graph is untrained, with its leaf head biased so it still builds trees; the head is trained on a
stand-in rule. These check wiring, and numbers never leave them.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import predict_onnx as po  # noqa: E402
import rollback_oracle as O  # noqa: E402
import train_rollback as TR  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
pytest.importorskip("onnx")

from nosp_train.models_recursive import STEP_INPUT_DIM, RecursiveNodeModel, batched_recursive_forward, build_onnx_model  # noqa: E402

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", O.TREE_TOOL, O.COLLAPSE_TOOL)
needs_tools = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 4
RAYS = 16


def _export_graph(root):
    import onnx

    torch.manual_seed(1337)
    core = RecursiveNodeModel()
    torch.nn.init.constant_(core.leaf_head.bias, -5.0)  # an untrained model that still builds a tree
    path = root / "step.onnx"
    onnx.save(build_onnx_model(core), str(path))
    return core, path


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x43")
    dataset = root / "d.nospds"
    fc.run([fc.BIN / "nosp_datagen.exe", "--out", dataset, "--views", str(VIEWS), "--rays", str(RAYS), "--seed", "1337"])
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "t.hier"
    fc.run([fc.BIN / "nosp_hier_datagen.exe", "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS), "--rays", str(RAYS),
            "--seed", "1337", "--max-depth", "3", "--dataset", dataset])
    core, graph = _export_graph(root)
    step = TR.StepSession(graph)
    walk = O.tree_walker(fc.BIN / O.TREE_TOOL, dataset, root / "walks")
    trees = TR.rollout(range(VIEWS), step, 3, walk, "t")
    return {"root": root, "dataset": dataset, "hier": hier, "core": core, "graph": graph, "step": step, "walk": walk, "trees": trees}


def _table(world, clean, tag):
    return O.collapse_table(fc.BIN / O.COLLAPSE_TOOL, world["dataset"], clean.values(), world["root"] / "collapse", tag)


def _pred_eval(world, name, rows):
    pred, prefix = world["root"] / f"{name}.csv", world["root"] / name
    sha = po.sha256_file(world["dataset"])
    po.write_predictions_csv(pred, "tree", rows, onnx=world["graph"], model_sha256="t", train_sha256=sha, eval_sha256=sha)
    fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", world["hier"], "--predictions", pred,
            "--out", prefix, "--split-name", name], ok_codes=(0, 1))
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): float(r["pred_cost"]) for r in csv.DictReader(f)}


# -- the graph --------------------------------------------------------------------------

def test_the_exposed_hidden_state_is_the_graphs_own(tmp_path):
    core, graph = _export_graph(tmp_path)
    records = np.zeros(5, O.NODE_RECORD)
    rng = np.random.default_rng(1)
    records["features"] = rng.random((5, 24))
    records["camera"] = rng.random((5, 12))
    records["parentRow"] = [-1, 0, 0, 1, 1]
    logits, t, leaf, hidden = TR.StepSession(graph).run(records)

    full = np.zeros((15, 24), np.float32), np.zeros((15, 12), np.float32), np.full(15, -1, np.int64)
    full[0][:5], full[1][:5], full[2][:5] = records["features"], records["camera"], records["parentRow"]
    with torch.no_grad():
        got = batched_recursive_forward(core, *(torch.from_numpy(a) for a in full))
    np.testing.assert_allclose(hidden, got[3][:5].numpy(), atol=1e-5)
    np.testing.assert_allclose(logits, got[0][:5].numpy(), atol=1e-5)
    np.testing.assert_allclose(t, got[1][:5].numpy().ravel(), atol=1e-5)
    np.testing.assert_allclose(leaf, got[2][:5].numpy().ravel(), atol=1e-5)


def test_exposing_the_hidden_state_leaves_the_three_outputs_alone(tmp_path):
    import onnxruntime as ort

    _, graph = _export_graph(tmp_path)
    records = np.zeros(3, O.NODE_RECORD)
    records["features"] = 0.25
    records["camera"] = 0.5
    records["parentRow"] = [-1, 0, 0]
    logits, t, leaf, _ = TR.StepSession(graph).run(records)
    features, camera, parents = np.zeros((15, 24), np.float32), np.zeros((15, 12), np.float32), np.full(15, -1, np.int64)
    features[:3], camera[:3], parents[:3] = records["features"], records["camera"], records["parentRow"]
    plain = ort.InferenceSession(str(graph), providers=["CPUExecutionProvider"]).run(
        None, {"node_features": features, "camera_features": camera, "parent_index": parents})
    np.testing.assert_array_equal(logits, plain[0][:3])
    np.testing.assert_array_equal(t, plain[1].ravel()[:3])
    np.testing.assert_array_equal(leaf, plain[2].ravel()[:3])


def test_a_graph_that_is_not_idea_09s_is_refused(tmp_path):
    import onnx
    from onnx import TensorProto, helper

    graph = helper.make_graph([helper.make_node("Identity", ["a"], ["b"])], "g",
                              [helper.make_tensor_value_info("a", TensorProto.FLOAT, [15, 1])],
                              [helper.make_tensor_value_info("b", TensorProto.FLOAT, [15, 1])])
    proto = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
    entry = proto.metadata_props.add()
    entry.key, entry.value = "levels", "4"
    onnx.save(proto, str(tmp_path / "other.onnx"))
    with pytest.raises(O.TreeMismatch):
        TR.StepSession(tmp_path / "other.onnx")


# -- the head ---------------------------------------------------------------------------

def test_the_heads_graph_is_the_head(tmp_path):
    import onnx

    torch.manual_seed(5)
    head = TR.RollbackHead(32)
    onnx.save(TR.build_head_graph(head), str(tmp_path / "h.onnx"))
    x = np.random.default_rng(2).random((9, STEP_INPUT_DIM)).astype(np.float32)
    with torch.no_grad():
        want = head(torch.from_numpy(x)).numpy().ravel()
    np.testing.assert_allclose(TR.HeadSession(tmp_path / "h.onnx").run(x), want, atol=1e-5)


def _rule_rows(n=300):
    x = np.random.default_rng(4).random((n, STEP_INPUT_DIM)).astype(np.float32)
    return x, (x[:, 70] > 0.5).astype(np.float32)


@needs_tools
def test_train_head_learns_a_rule_and_writes_a_bound_graph(world, tmp_path):
    x, y = _rule_rows()
    info = TR.train_head(x, y, seed=7, epochs=400, hidden=64, learning_rate=1e-3, out_dir=tmp_path, dataset=world["dataset"])
    assert info["final_loss"] < info["first_loss"] and info["rows"] == 300 and info["positives"] == int(y.sum())
    assert po.train_dataset_sha(Path(info["onnx"]))  # bound: the flow would refuse it otherwise
    p = TR.HeadSession(Path(info["onnx"])).run(x)
    assert np.mean((p >= 0.5) == (y > 0.5)) > 0.9


@needs_tools
def test_train_head_is_deterministic_per_seed_and_takes_all_zero_targets(world, tmp_path):
    x, y = _rule_rows(40)
    y = np.zeros_like(y)
    a = TR.train_head(x, y, seed=7, epochs=5, hidden=8, learning_rate=1e-3, out_dir=tmp_path / "a", dataset=world["dataset"])
    b = TR.train_head(x, y, seed=7, epochs=5, hidden=8, learning_rate=1e-3, out_dir=tmp_path / "b", dataset=world["dataset"])
    assert a["final_loss"] == b["final_loss"] and a["positives"] == 0


class _HeadStub:
    """Fires on the rows it is told to: only the threshold's reading is under test."""

    def __init__(self, values):
        self.values = np.array(values, np.float32)

    def run(self, x):
        assert len(x) == len(self.values)
        return self.values


class _StepStub:
    def run(self, records):
        return None, None, None, np.zeros((len(records), 64), np.float32)


def _walk_records(*slots):
    records = np.zeros(len(slots), O.NODE_RECORD)
    records["slot"] = slots
    return records


def test_learned_rollback_reads_the_threshold_and_the_tree():
    tree = O.Tree(1, tuple(O.Split(n, 0, 0.5) for n in (0, 1, 2)))
    records = _walk_records(0, 1, 2, 3, 4, 5, 6)
    kept, fired = TR.learned_rollback(tree, records, _StepStub(), _HeadStub([0.1, 0.5, 0.49]), 0.5)
    assert fired == [1] and kept.nodes == (0, 2)
    kept, fired = TR.learned_rollback(tree, records, _StepStub(), _HeadStub([0.1, 0.1, 0.1]), 0.5)
    assert kept is tree and fired == []
    kept, fired = TR.learned_rollback(tree, records, _StepStub(), _HeadStub([0.9, 0.9, 0.9]), 0.5)
    assert kept.nodes == () and fired == [0, 1, 2]


def test_learned_rollback_refuses_a_non_finite_head_and_leaves_an_empty_tree_alone():
    tree = O.Tree(1, (O.Split(0, 0, 0.5),))
    with pytest.raises(ValueError):
        TR.learned_rollback(tree, _walk_records(0, 1, 2), _StepStub(), _HeadStub([float("nan")]), 0.5)
    empty = O.Tree(1, ())
    assert TR.learned_rollback(empty, _walk_records(0), _StepStub(), None, 0.5) == (empty, [])


def test_training_rows_read_one_row_per_split_and_the_oracles_decisions():
    tree = O.Tree(1, tuple(O.Split(n, 0, 0.5) for n in (0, 2)))
    records = _walk_records(0, 1, 2, 5, 6)
    records["features"][:, 0] = [10.0, 11.0, 12.0, 15.0, 16.0]
    x, y = TR.collect_training_rows({1: tree, 2: O.Tree(2, ())}, {1: records, 2: _walk_records(0)}, {1: (2,), 2: ()}, _StepStub())
    assert x.shape == (2, STEP_INPUT_DIM) and y.tolist() == [0.0, 1.0]
    assert x[:, 64].tolist() == [10.0, 12.0]  # the node's own features, after the 64 hidden lanes


def test_training_rows_refuse_a_decision_outside_the_tree_and_an_empty_set():
    tree = O.Tree(1, (O.Split(0, 0, 0.5),))
    with pytest.raises(O.TreeMismatch):
        TR.collect_training_rows({1: tree}, {1: _walk_records(0, 1, 2)}, {1: (5,)}, _StepStub())
    with pytest.raises(ValueError):
        TR.collect_training_rows({1: O.Tree(1, ())}, {1: _walk_records(0)}, {1: ()}, _StepStub())


# -- the real tools ---------------------------------------------------------------------

@needs_tools
def test_rollout_builds_a_depth_3_tree(world):
    for view, (tree, records) in world["trees"].items():
        assert len(tree.splits) == 7 and not tree.refused
        assert sorted(tree.nodes) == list(range(7))
        assert len(records) == 15 and all(int(r["view"]) == view for r in records)


@needs_tools
@pytest.mark.parametrize("node", [None, 0, 1, 2, 3, 6])
def test_collapse_conserves_triangles_on_a_real_walk(world, node):
    """Plan Stage 3 Item 1: every triangle stays in exactly one leaf, whatever is collapsed. A collapsed
    root is the no-split row, whose root holds them all."""
    trees = {v: (O.collapse(t, node) if node is not None else t) for v, (t, _) in world["trees"].items()}
    walked = world["walk"](O.rows_of(trees.values()), list(trees), f"conserve{node}")
    roots = {view: int(records["triCount"][0]) for view, records in walked.items()}
    assert len(set(roots.values())) == 1 and next(iter(roots.values())) > 0
    for records in walked.values():
        assert O.leaves_cover_root(records)


@needs_tools
def test_empty_rollback_walks_the_same_tree(world):
    trees = {v: t for v, (t, _) in world["trees"].items()}
    a = world["walk"](O.rows_of(trees.values()), list(trees), "a")
    b = world["walk"](O.rows_of(O.rollback(t, []) for t in trees.values()), list(trees), "b")
    for view in trees:
        assert a[view].tobytes() == b[view].tobytes()


@needs_tools
def test_the_table_and_the_scorer_agree_on_every_kind_of_tree(world):
    """Full, partly collapsed and rootless trees: the oracle's numbers are the gate's numbers."""
    clean = {v: O.effective(t) for v, (t, _) in world["trees"].items()}
    table = _table(world, clean, "agree")
    assert all(len(costs) == 26 for costs in table.values())
    for name, node in (("full", None), ("c1", 1), ("c5", 5), ("c0", 0)):
        trees = {v: (O.collapse(t, node) if node is not None else t) for v, t in clean.items()}
        scored = _pred_eval(world, name, O.rows_of(trees.values()))
        assert set(scored) == set(trees)
        for view, tree in trees.items():
            assert scored[view] == pytest.approx(table[view][tree.mask], rel=1e-5)


@needs_tools
def test_collapsed_root_is_the_sah_tree_and_collapsing_can_change_a_cost(world):
    clean = {v: O.effective(t) for v, (t, _) in world["trees"].items()}
    table = _table(world, clean, "root")
    for view, tree in clean.items():
        assert table[view][0] > 0.0 and table[view][tree.mask] > 0.0
    assert any(table[v][0] != table[v][t.mask] for v, t in clean.items())


@needs_tools
def test_oracle_on_real_costs_never_ends_above_the_tree(world):
    clean = {v: O.effective(t) for v, (t, _) in world["trees"].items()}
    table = _table(world, clean, "oracle")
    results = O.run_oracle(clean, table)
    for view, result in results.items():
        assert result.cost <= table[view][clean[view].mask]
        assert result.cost == table[view][result.tree.mask] and result.tested == 7
    fired, tested = O.firing_rate(results.values())
    assert 0 <= fired <= tested == 7 * VIEWS


@needs_tools
def test_a_trees_refused_rows_can_be_dropped_without_changing_its_cost(world):
    """A refused row is SAH with or without the row. Plane t = 0 cannot split anything."""
    view = 0
    tree, _ = world["trees"][view]
    keep = [s for s in tree.splits if s.node in (0, 1)]
    refused = [O.Split(2, 0, -5.0)]
    raw = O.Tree(view, tuple(keep + refused), (2,))
    walked = world["walk"](O.rows_of([raw]), [view], "refused")[view]
    assert int(walked[walked["slot"] == 2]["refused"][0]) == 1
    a = _pred_eval(world, "refused_raw", O.rows_of([raw]))
    b = _pred_eval(world, "refused_clean", O.rows_of([O.effective(raw)]))
    assert a[view] == pytest.approx(b[view], rel=1e-6)


@needs_tools
def test_parity_takes_this_ideas_rows(world):
    trees = [O.collapse(t, 1) for t, _ in world["trees"].values()]
    path = world["root"] / "parity.csv"
    O.write_rows(path, O.rows_of(trees))
    proc = fc.run([fc.BIN / O.TREE_TOOL, "parity", "--dataset", world["dataset"], "--rows", path, "--max-views", "2", "--samples", "64"])
    assert "mismatches=0" in proc.stdout


@needs_tools
def test_head_reads_a_real_walk_end_to_end(world, tmp_path):
    x, y = TR.collect_training_rows({v: O.effective(t) for v, (t, _) in world["trees"].items()},
                                    {v: r for v, (_, r) in world["trees"].items()}, {v: () for v in world["trees"]}, world["step"])
    assert x.shape == (7 * VIEWS, STEP_INPUT_DIM) and np.all(np.isfinite(x)) and y.sum() == 0
    info = TR.train_head(x, y, seed=1, epochs=3, hidden=16, learning_rate=1e-3, out_dir=tmp_path, dataset=world["dataset"])
    head = TR.HeadSession(Path(info["onnx"]))
    tree, records = world["trees"][0]
    kept, fired = TR.learned_rollback(O.effective(tree), records, world["step"], head, 0.5)
    assert set(kept.nodes) <= set(tree.nodes) and set(fired) <= set(tree.nodes)
