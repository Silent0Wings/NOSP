"""
Idea 54's flow against the real graph and the real tools, on a tiny dataset (plan Stage 3 Items 1 and
4): the sweep at a node is the labeler's own answer for that node, down the whole label tree; one
member builds the single model's tree; every arm's rows are accepted and scored, and the sweep's cost
is the cost the scorer measures. The graphs are untrained, with leaf heads biased so they still build
trees. These check wiring, and numbers never leave them.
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
import vote_tree as V  # noqa: E402
from nosp_hier_schema import load_hier_dataset  # noqa: E402

H = V.H

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
pytest.importorskip("onnx")

from nosp_train.models_recursive import RecursiveNodeModel, build_onnx_model  # noqa: E402

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", H.TREE_TOOL, V.SWEEP_TOOL)
needs_tools = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 6
RAYS = 16


def _graph(root, seed):
    import onnx

    torch.manual_seed(seed)
    core = RecursiveNodeModel()
    torch.nn.init.constant_(core.leaf_head.bias, -5.0)  # an untrained model that still builds a tree
    path = root / f"step{seed}.onnx"
    onnx.save(build_onnx_model(core), str(path))
    return H.StepSession(path)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x54")
    dataset = root / "d.nospds"
    fc.ensure_dataset(dataset, views=VIEWS, radius_scales=None, rays=RAYS, seed=1337, existing=None, log_dir=root)
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "trees.hier"
    fc.run([fc.BIN / H.AXIS_LABELS, "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS), "--rays", str(RAYS),
            "--seed", "1337", "--max-depth", "3", "--dataset", dataset], log=root / "hier.log")
    return dict(root=root, dataset=dataset, hier=hier, walk=H.tree_walker(fc.BIN / H.TREE_TOOL, dataset, root / "walks"),
                sweep=V.node_sweeper(fc.BIN / V.SWEEP_TOOL, dataset, root / "sweeps"),
                members=[_graph(root, seed) for seed in (1, 2, 3)])


def _label_tree(hier, view):
    """{heap: label node} of one view's label tree."""
    _, views, nodes = load_hier_dataset(hier)
    first, count = int(views[view]["firstNodeIndex"]), int(views[view]["nodeCount"])
    heap, seen, out = {}, {}, {}
    for j in range(count):
        node = nodes[first + j]
        parent = int(node["parent"])
        if parent == 0xFFFFFFFF:
            heap[j] = 0
        else:
            k = seen.get(parent, 0)
            seen[parent] = k + 1
            heap[j] = 2 * heap[parent] + 1 + k
        out[heap[j]] = node
    return out


def _score(world, name, rows):
    sha = po.sha256_file(world["dataset"])
    pred = world["root"] / f"{name}.csv"
    po.write_predictions_csv(pred, "tree", rows, onnx=Path("none"), model_sha256="test", train_sha256=sha, eval_sha256=sha)
    prefix = world["root"] / name
    fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", world["hier"], "--predictions", pred, "--out", prefix,
            "--split-name", name], log=world["root"] / f"{name}.log", ok_codes=(0, 1))
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): r for r in csv.DictReader(f)}


@needs_tools
@pytest.mark.parametrize("view", range(VIEWS))
def test_the_sweep_is_the_labelers_answer_at_every_label_node(world, view):
    """Given the label's own splits above a node, the tool must give the label's split there."""
    tree = _label_tree(world["hier"], view)
    checked = 0
    for slot, node in sorted(tree.items()):
        if slot >= 7:
            continue
        above, s = [], slot
        while s:
            s = (s - 1) // 2
            above.append(H.Split(s, int(tree[s]["axis"]), float(tree[s]["t"])))
        rows = H.rows_of({view: above}) if above else []
        answer = world["sweep"](rows, [(view, slot)], f"label_{view}_{slot}")[(view, slot)]
        assert (answer.tri_count, answer.ray_count) == (int(node["triCount"]), int(node["rayCount"]))
        if int(node["isLeaf"]):
            assert answer.axis is None, f"slot {slot}: the label is a leaf"
        else:
            assert answer.axis == int(node["axis"]) and np.float32(answer.t) == node["t"]  # %.9g round-trips a float32
            checked += 1
    assert checked >= 3


@needs_tools
def test_the_sweeps_counts_are_the_walks(world):
    tree = _label_tree(world["hier"], 2)
    root = H.Split(0, int(tree[0]["axis"]), float(tree[0]["t"]))
    rows = H.rows_of({2: [root]})
    records = world["walk"](rows, [2], "counts")[2]
    answers = world["sweep"](rows, [(2, 1), (2, 2)], "counts")
    for rec in records:
        if int(rec["depth"]) == 1:
            answer = answers[(2, int(rec["slot"]))]
            assert (answer.tri_count, answer.ray_count) == (int(rec["triCount"]), int(rec["rayCount"]))


@needs_tools
def test_a_swept_root_costs_what_the_scorer_measures(world):
    """A root-only row is the sweep's own candidate: the labeler's cost is the scorer's."""
    views = list(range(VIEWS))
    tool_out = world["root"] / "root_cost.csv"
    rows_path, requests = world["root"] / "root_rows.csv", world["root"] / "root_requests.txt"
    H.write_rows(rows_path, [])
    requests.write_text("".join(f"{v} 0\n" for v in views), encoding="utf-8")
    fc.run([fc.BIN / V.SWEEP_TOOL, "--dataset", world["dataset"], "--rows", rows_path, "--requests", requests, "--out", tool_out],
           log=world["root"] / "root_cost.log")
    with open(tool_out, newline="", encoding="utf-8") as f:
        lines = {int(r["view"]): r for r in csv.DictReader(f)}
    splits = {v: [H.Split(0, int(lines[v]["axis"]), float(lines[v]["t"]))] for v in views}
    scored = _score(world, "root_only", H.rows_of(splits))
    for view in views:
        assert int(scored[view]["degenerate"]) == 0
        assert float(scored[view]["pred_cost"]) == pytest.approx(float(lines[view]["cost"]), rel=1e-5)


@needs_tools
def test_one_member_builds_the_single_models_tree(world):
    member = world["members"][0]
    views = list(range(VIEWS))
    voted = V.build_trees(views, [member], None, None, 2, world["walk"], "one")
    single = H.rollout(views, H.model_chooser(member), 2, world["walk"], "single")
    assert H.rows_of(V.splits_of(voted)) == H.rows_of(single)
    assert any(tree.splits for tree in voted.values())


@needs_tools
def test_every_arm_scores_on_the_same_rays_and_a_swept_tree_keeps_its_triangles(world):
    views = list(range(VIEWS))
    arms = {"vote": V.build_trees(views, world["members"], None, None, 2, world["walk"], "vote"),
            "swept_all": V.build_trees(views, world["members"], 1e-9, world["sweep"], 2, world["walk"], "swept_all")}
    assert V.sweep_rate(arms["swept_all"]) == pytest.approx(1.0)  # untrained members never agree exactly
    sah = None
    for name, trees in arms.items():
        rows = H.rows_of(V.splits_of(trees))
        scored = _score(world, name, rows)
        assert set(scored) == set(views)
        got = {v: float(r["sah_cost_rebuilt"]) for v, r in scored.items()}
        assert sah is None or got == sah
        sah = got
        for view, records in world["walk"](rows, views, f"{name}_conserved").items():
            assert H.leaves_cover_root(records)
            assert not records["refused"].any() or name == "vote"  # the labeler never gives a refused plane
        proc = fc.run([fc.BIN / H.TREE_TOOL, "parity", "--dataset", world["dataset"], "--rows", world["root"] / f"{name}.csv",
                       "--max-views", "2", "--samples", "64"], log=world["root"] / f"{name}_parity.log")
        assert "mismatches=0" in proc.stdout


@needs_tools
def test_the_ensemble_is_a_real_vote(world):
    """Untrained members differ, and the voted t is their mean: no member wrote these rows alone."""
    views = list(range(VIEWS))
    voted = V.build_trees(views, world["members"], None, None, 1, world["walk"], "real")
    alone = [H.rollout(views, H.model_chooser(m), 1, world["walk"], f"alone{i}") for i, m in enumerate(world["members"])]
    assert any(voted[v].disagreements[0] > 0.0 for v in views)
    assert any(all(voted[v].splits != one[v] for one in alone) for v in views)


@needs_tools
@pytest.mark.parametrize("requests, rows, code", [
    ("0 3\n", [], 3),                     # its ancestors have no rows
    ("0 0\n", [[0, 0, 0, 0.0, 0.5, 0.0, 0.0]], 3),  # the node already has a row
    ("0 1\n", [[0, 0, 0, -1.0, 0.0, 0.0, 0.0]], 3),  # the parent's row is refused
    ("99 0\n", [], 2),                    # outside the dataset
    ("0 7\n", [], 2),                     # outside the heap
    ("zero 0\n", [], 2),
])
def test_tool_refusals(world, requests, rows, code):
    rows_path, requests_path = world["root"] / "refuse_rows.csv", world["root"] / "refuse_requests.txt"
    H.write_rows(rows_path, rows)
    requests_path.write_text(requests, encoding="utf-8")
    proc = fc.run([fc.BIN / V.SWEEP_TOOL, "--dataset", world["dataset"], "--rows", rows_path, "--requests", requests_path,
                   "--out", world["root"] / "refuse.csv"], log=world["root"] / "refuse.log", ok_codes=(1, 2, 3))
    assert proc.returncode == code


@needs_tools
def test_tool_usage_is_exit_3(world):
    proc = fc.run([fc.BIN / V.SWEEP_TOOL, "--dataset", world["dataset"]], log=world["root"] / "usage.log", ok_codes=(3,))
    assert proc.returncode == 3
