"""
Idea 42 against the real binaries, on a 4-view dataset: the trained-on lanes against the walked
lanes, k = 1 against idea 41's independent greedy rollout on a real graph, candidate counts on real
geometry, and scoring and the ray check on the beam's rows. Skipped when a binary is not built.
Costs here only check the wiring; nothing reaches a report.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import beam_expand as B  # noqa: E402
import flow_common as fc  # noqa: E402
import predict_onnx as po  # noqa: E402
import run_flow as flow  # noqa: E402
from nosp_hier_features import build_dataset_samples  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
from nosp_train.models_recursive import RecursiveNodeModel, export_onnx  # noqa: E402

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", B.TREE_TOOL)
pytestmark = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 4
RAYS = 16


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x42")
    dataset = root / "d.nospds"
    fc.run([fc.BIN / "nosp_datagen.exe", "--out", dataset, "--views", str(VIEWS), "--rays", str(RAYS), "--seed", "1337"])
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "trees.hier"
    fc.run([fc.BIN / "nosp_hier_datagen.exe", "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS),
            "--rays", str(RAYS), "--seed", "1337", "--max-depth", "3", "--dataset", dataset])
    torch.manual_seed(1337)
    model = RecursiveNodeModel()
    torch.nn.init.constant_(model.leaf_head.bias, -5.0)  # an untrained model that still builds a tree
    graph = export_onnx(model, root / "model.onnx")
    walk = B.tree_walker(fc.BIN / B.TREE_TOOL, dataset, root / "walks")
    trees = B.beam_trees(range(VIEWS), B.StepSession(graph), 3, 2, walk, "beam")
    return {"root": root, "dataset": dataset, "hier": hier, "mesh": prov["mesh_path"], "graph": graph, "walk": walk, "trees": trees}


def _ctx(world):
    stage = world["root"] / "stage"
    stage.mkdir(exist_ok=True)
    return SimpleNamespace(out={"dataset": str(world["dataset"]), "hier": str(world["hier"])}, stage_dir=stage)


def test_the_walk_feeds_the_lanes_idea_09s_trainer_trained_on(world):
    """The trainer builds its lanes in Python and inference reads them from the tool, so the model
    only sees at inference what it trained on if the two agree, on the label tree's own nodes."""
    samples = build_dataset_samples(world["hier"], world["mesh"], list(range(VIEWS)))
    rows, want = [], {}
    for view, sample in enumerate(samples):
        slots = {}
        seen = {}
        for i, parent in enumerate(sample.parent_index):
            parent = int(parent)
            if parent < 0:
                slots[i] = 0
            else:
                slots[i] = 2 * slots[parent] + 1 + seen.get(parent, 0)
                seen[parent] = seen.get(parent, 0) + 1
            want[(view, slots[i])] = (sample.features[i], sample.camera[i])
            if int(sample.axis[i]) >= 0:
                rows.append([view, slots[i], B.AXIS_FAMILY, int(sample.axis[i]), float(sample.t[i]), 0.0, 0.0])
    walked = world["walk"](rows, range(VIEWS), "label")
    seen_nodes = 0
    for view, records in walked.items():
        for rec in records:
            features, camera = want[(view, int(rec["slot"]))]
            np.testing.assert_allclose(rec["features"], features, atol=1e-4, err_msg=f"view {view} node {int(rec['slot'])}")
            np.testing.assert_allclose(rec["camera"], camera, atol=1e-4, err_msg=f"view {view} node {int(rec['slot'])}")
            assert not int(rec["refused"])
            seen_nodes += 1
    assert seen_nodes == len(want) > VIEWS


def test_k1_reproduces_idea_41s_greedy_rollout_on_a_real_graph(world, tmp_path):
    """An independent greedy reading of the same graph: idea 41's M0 rollout, imported read-only."""
    x41 = IDEA.parent / "41_recursive_node_wise_with_memory" / "scripts"
    if not (fc.BIN / "x41_memory_tree.exe").is_file() or not x41.is_dir():
        pytest.skip("idea 41 is not built")
    sys.path.insert(0, str(x41))
    try:
        import memory_tool as MT
        import train_memory as TR
    finally:
        sys.path.remove(str(x41))
    other = MT.tree_walker(fc.BIN / MT.TREE_TOOL, world["dataset"], tmp_path)
    arm = MT.load_config().arm(MT.CONTROL_ARM)
    theirs = TR.rollout(range(VIEWS), TR.StepSession(world["graph"]), arm, 2, other, "m0")
    ours = B.beam_trees(range(VIEWS), B.StepSession(world["graph"]), 1, 2, world["walk"], "k1")
    for view in range(VIEWS):
        assert len(ours[view]) == 1
        mine = {s.node: (s.axis, s.t) for s in ours[view][0].splits}
        assert mine and mine == {n.node: (n.axis, n.t) for n in theirs[view].applied.values()}
        assert ours[view][0].splits == world["trees"][view][0].splits  # and the wide beam's first tree


def test_candidate_counts_on_real_geometry(world):
    limit = B.candidate_count(3, 2)
    for view, trees in world["trees"].items():
        assert 1 <= len(trees) <= limit
        keys = [tuple((s.node, s.axis) for s in tree.splits) for tree in trees]
        assert len(set(keys)) == len(keys)
        unrefused = sum(1 for tree in trees if not tree.refused)
        assert unrefused >= 1, f"view {view}: every candidate holds a refused plane"
        for tree in trees:
            assert all(s.node < 3 for s in tree.splits)  # depth 2: nodes 0, 1, 2


def test_the_scorer_takes_every_candidate_and_b1_cannot_lose(world):
    ctx = _ctx(world)
    trees = world["trees"]
    costs = {view: [] for view in trees}
    for i in range(max(len(t) for t in trees.values())):
        batch = [t[i] for t in trees.values() if i < len(t)]
        got, degenerate, prov = flow._score(ctx, f"tree{i}", B.rows_of(batch), str(world["graph"]))
        assert set(got) == {tree.view for tree in batch}
        assert degenerate == sum(1 for tree in batch if tree.refused or not tree.splits)
        assert prov.model_sha256 == po.sha256_file(world["graph"])
        for tree in batch:
            costs[tree.view].append(got[tree.view])
    assert len({round(c, 3) for values in costs.values() for c in values}) > len(trees)  # the trees differ
    as_json = {str(v): c for v, c in costs.items()}
    b1, b1_costs, b2, traced = flow._choose(trees, as_json, 3)
    assert traced == sum(len(t) for t in trees.values())
    for view in trees:
        assert b1_costs[view] == min(costs[view]) <= costs[view][0]
    # The chosen trees, in one batch, cost what they cost in their own batches.
    for chosen, expected in ((b1, b1_costs), (b2, {v: costs[v][trees[v].index(b2[v])] for v in trees})):
        again, _, _ = flow._score(ctx, f"again{id(chosen)}", B.rows_of(list(chosen.values())), str(world["graph"]))
        for view, cost in expected.items():
            assert again[view] == pytest.approx(cost, rel=flow.MATCH_TOLERANCE)


def test_built_trees_pass_the_ray_check(world, tmp_path):
    rows = B.rows_of([t[-1] for t in world["trees"].values()])
    path = tmp_path / "rows.csv"
    B.write_rows(path, rows)
    proc = fc.run([fc.BIN / B.TREE_TOOL, "parity", "--dataset", world["dataset"], "--rows", path, "--max-views", "4", "--samples", "64"])
    fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
    assert int(fields["hits"]) > 0 and int(fields["mismatches"]) == 0
