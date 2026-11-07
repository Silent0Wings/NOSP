"""
Idea 47's flow against the real graph and the real tools, on a tiny dataset (plan Stage 3 Items 1, 2
and 5): the labels below a root hold that root on every view, conserve triangles and reproduce in
nosp_pred_eval, the sweep cost read from nosp_hier_datagen's file is the cost the tool measures for
the same plane, a rollout starts from the given root, and the trainer accepts the file. The graph is
untrained, with its leaf head biased so it still builds trees. These check wiring, and numbers never
leave them.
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
import train_hybrid as H  # noqa: E402
from nosp_hier_schema import load_hier_dataset  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
pytest.importorskip("onnx")

from nosp_train.models_recursive import RecursiveNodeModel, build_onnx_model  # noqa: E402

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", H.TREE_TOOL, H.ROOT_TOOL)
needs_tools = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 6
RAYS = 16
TRAIN, HELDOUT = [0, 1, 2, 3], [4, 5]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x47")
    dataset = root / "d.nospds"
    fc.ensure_dataset(dataset, views=VIEWS, radius_scales=None, rays=RAYS, seed=1337, existing=None, log_dir=root)
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "trees.hier"
    fc.run([fc.BIN / H.AXIS_LABELS, "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS), "--rays", str(RAYS),
            "--seed", "1337", "--max-depth", "3", "--dataset", dataset], log=root / "hier.log")
    costs = H.root_cost_vectors(hier, range(VIEWS))
    fixed, _ = H.select_fixed_root(costs, TRAIN, 50)
    below = root / "below.hier"
    fc.run([fc.BIN / H.ROOT_TOOL, "--dataset", dataset, "--axis", str(fixed.axis), "--t", repr(fixed.t), "--out", below],
           log=root / "below.log")
    return dict(root=root, dataset=dataset, hier=hier, below=below, fixed=fixed, costs=costs, mesh=prov["mesh_path"],
                walk=H.tree_walker(fc.BIN / H.TREE_TOOL, dataset, root / "walks"))


def _score(world, name, rows, hier):
    sha = po.sha256_file(world["dataset"])
    pred = world["root"] / f"{name}.csv"
    po.write_predictions_csv(pred, "tree", rows, onnx=Path("none"), model_sha256="test", train_sha256=sha, eval_sha256=sha)
    prefix = world["root"] / name
    fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", hier, "--predictions", pred, "--out", prefix,
            "--split-name", name], log=world["root"] / f"{name}.log", ok_codes=(0, 1))
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): r for r in csv.DictReader(f)}


def _label_rows(hier, view_ids):
    """Heap rows of a label file."""
    _, views, nodes = load_hier_dataset(hier)
    rows = []
    for v in view_ids:
        first, count = int(views[v]["firstNodeIndex"]), int(views[v]["nodeCount"])
        heap, seen = {}, {}
        for j in range(count):
            n = nodes[first + j]
            parent = int(n["parent"])
            if parent == 0xFFFFFFFF:
                heap[j] = 0
            else:
                k = seen.get(parent, 0)
                seen[parent] = k + 1
                heap[j] = 2 * heap[parent] + 1 + k
            if not int(n["isLeaf"]):
                rows.append([v, heap[j], 0, float(n["axis"]), float(n["t"]), 0.0, 0.0])
    return rows


def _graph(root):
    import onnx

    torch.manual_seed(47)
    core = RecursiveNodeModel()
    torch.nn.init.constant_(core.leaf_head.bias, -5.0)  # an untrained model that still builds a tree
    path = root / "step.onnx"
    onnx.save(build_onnx_model(core), str(path))
    return path


@needs_tools
def test_the_root_is_the_fixed_plane_on_every_view(world):
    assert H.check_label_roots(world["below"], world["fixed"]) == VIEWS


@needs_tools
def test_labels_conserve_triangles_at_every_split(world):
    _, views, nodes = load_hier_dataset(world["below"])
    for v in range(VIEWS):
        first, count = int(views[v]["firstNodeIndex"]), int(views[v]["nodeCount"])
        tree = nodes[first:first + count]
        children = {}
        for j, n in enumerate(tree):
            if int(n["parent"]) != 0xFFFFFFFF:
                children.setdefault(int(n["parent"]), []).append(j)
        for parent, kids in children.items():
            assert len(kids) == 2 and int(tree[kids[0]]["triCount"]) + int(tree[kids[1]]["triCount"]) == int(tree[parent]["triCount"])
        leaves = [j for j in range(count) if j not in children]
        assert sum(int(tree[j]["triCount"]) for j in leaves) == int(tree[0]["triCount"])
        assert count > 3  # below the root the labeler did work


@needs_tools
def test_labels_below_the_root_still_vary_with_the_view(world):
    rows = [r for r in _label_rows(world["below"], range(VIEWS)) if r[1] == 1]
    assert len({(r[3], r[4]) for r in rows}) > 1


@needs_tools
def test_nosp_pred_eval_reproduces_the_file_and_the_sweep_cost_is_its_cost(world):
    """Refusing to reproduce would be exit 3. A root-only row is the sweep's own candidate: the cost
    read from nosp_hier_datagen's file, which choose_root pools, is what the scorer measures."""
    fixed = world["fixed"]
    rows = H.rows_of({v: [H.Split(0, fixed.axis, fixed.t)] for v in range(VIEWS)})
    scored = _score(world, "root_only", rows, world["below"])
    assert set(scored) == set(range(VIEWS))
    for view, row in scored.items():
        assert float(row["pred_cost"]) == pytest.approx(float(world["costs"][view][fixed.candidate]), rel=1e-5)
        assert int(row["degenerate"]) == 0


@needs_tools
def test_the_label_files_own_trees_are_what_the_walk_sees(world):
    rows = _label_rows(world["below"], TRAIN)
    _, views, nodes = load_hier_dataset(world["below"])
    walked = world["walk"](rows, TRAIN, "labels")
    for v in TRAIN:
        first, count = int(views[v]["firstNodeIndex"]), int(views[v]["nodeCount"])
        assert len(walked[v]) == count
        assert not walked[v]["refused"].any()
        assert sorted(walked[v]["triCount"].tolist()) == sorted(nodes[first:first + count]["triCount"].tolist())
        assert sorted(walked[v]["rayCount"].tolist()) == sorted(nodes[first:first + count]["rayCount"].tolist())


@needs_tools
def test_a_rollout_keeps_the_given_root_and_scores(world):
    fixed = world["fixed"]
    choose = H.model_chooser(H.StepSession(_graph(world["root"])))
    given = {v: H.Split(0, fixed.axis, fixed.t) for v in HELDOUT}
    trees = H.rollout(HELDOUT, choose, 2, world["walk"], "h1", roots=given)
    for view in HELDOUT:
        assert trees[view][0] == given[view]
        assert {s.node for s in trees[view]} == {0, 1, 2}
    rows = H.rows_of(trees)
    final = world["walk"](rows, HELDOUT, "h1_final")
    assert all(H.leaves_cover_root(records) for records in final.values())
    scored = _score(world, "h1", rows, world["below"])
    assert set(scored) == set(HELDOUT)


@needs_tools
def test_heuristic_matches_the_tools_longest_axis(world):
    """The rule reads extents from the feature lanes; the walk's child boxes confirm the axis on a
    node whose triangles really split along it."""
    trees = H.rollout(HELDOUT, H.heuristic_chooser, 2, world["walk"], "heuristic")
    records = world["walk"](H.rows_of(trees), HELDOUT, "heuristic_final")
    for view in HELDOUT:
        by_slot = {int(r["slot"]): r for r in records[view]}
        for split in trees[view]:
            assert split.t == H.HEURISTIC_T
            assert split.axis == int(np.argmax(by_slot[split.node]["features"][3:6]))


@needs_tools
def test_label_roots_of_each_view_become_arm_h2s_roots(world):
    own = H.label_root_splits(world["hier"], HELDOUT)
    rows = _label_rows(world["hier"], HELDOUT)
    for view in HELDOUT:
        row = next(r for r in rows if r[0] == view and r[1] == 0)
        assert (own[view].axis, own[view].t) == (int(row[3]), row[4])


@needs_tools
def test_the_trainer_takes_the_below_root_file(world):
    out = world["root"] / "train"
    fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", world["below"], "--mesh", world["mesh"], "--out-dir", out,
            "--seed", "7", "--epochs", "1", "--views-holdout", "2", "--device", "cpu"], log=world["root"] / "train.log")
    run = json.loads((out / "run.json").read_text(encoding="utf-8"))
    assert run["hier_sha256"] == po.sha256_file(world["below"])
    assert (out / "model.onnx").is_file()


@needs_tools
def test_tool_refusals(world):
    for extra, code in ((["--axis", "0", "--t", "0.501"], 3), (["--axis", "0", "--t", "0"], 3), (["--axis", "5", "--t", "0.5"], 3)):
        proc = fc.run([fc.BIN / H.ROOT_TOOL, "--dataset", world["dataset"], *extra, "--out", world["root"] / "bad.hier"],
                      log=world["root"] / "bad.log", ok_codes=(code,))
        assert proc.returncode == code
    assert not (world["root"] / "bad.hier").exists()
