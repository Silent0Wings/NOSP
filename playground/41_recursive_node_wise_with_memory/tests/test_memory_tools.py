"""
Idea 41 against the real binaries, on a 4-view dataset: label trees against the engine labeler,
the walk against idea 38's, the measured residual, training features against inference features
on a real walk, and the scorer and ray check taking this idea's rows. Skipped when a binary is not
built. Costs here only check the wiring; nothing reaches a report.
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

import flow_common as fc  # noqa: E402
import memory_tool as T  # noqa: E402
import predict_onnx as po  # noqa: E402
import residual_features as RF  # noqa: E402
import train_memory as TR  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", T.TREE_TOOL, T.PARITY_TOOL)
pytestmark = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 4
RAYS = 16
LEVELS = 3
CFG = T.load_config()


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x41")
    dataset = root / "d.nospds"
    fc.run([fc.BIN / "nosp_datagen.exe", "--out", dataset, "--views", str(VIEWS), "--rays", str(RAYS), "--seed", "1337"])
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "axis.hier"
    fc.run([fc.BIN / "nosp_hier_datagen.exe", "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS),
            "--rays", str(RAYS), "--seed", "1337", "--max-depth", "3", "--families", "axis", "--dataset", dataset])
    walk = T.tree_walker(fc.BIN / T.TREE_TOOL, dataset, root / "walks")
    labels = TR.rollout(range(VIEWS), None, CFG.arm("M3"), LEVELS, walk, "label", rate=0.0, with_targets=True)
    return {"root": root, "dataset": dataset, "hier": hier, "walk": walk, "labels": labels}


def _graph(world, name):
    arm = CFG.arm(name)
    torch.manual_seed(1337)
    extra = RF.lane_count(arm)
    core = TR.build_core(extra)
    torch.nn.init.constant_(core.leaf_head.bias, -5.0)  # an untrained model that still builds a tree
    return TR.StepSession(TR.export_step_graph(core, world["root"] / f"{name}.onnx", extra))


def test_label_trees_are_the_engine_labelers(world):
    rows = TR.tree_rows(world["labels"], fill_empty=False)
    assert T.assert_rows_match_hier(rows, T.hier_rows(world["hier"], range(VIEWS))) == len(rows) > VIEWS


def test_a_label_split_measures_a_zero_residual(world):
    for tree in world["labels"].values():
        assert tree.measured
        assert all(residual == 0.0 for residual in tree.measured.values())


def test_the_walk_is_idea_38s_walk(world):
    """Same rows, same 36 lanes and counts as x38_family_tree features, record for record."""
    rows = TR.tree_rows(world["labels"], fill_empty=False)
    root = world["root"]
    csv_path, views, out = root / "x38_rows.csv", root / "x38_views.txt", root / "x38.bin"
    T.write_rows(csv_path, rows)
    views.write_text("".join(f"{v}\n" for v in range(VIEWS)), encoding="utf-8")
    fc.run([fc.BIN / T.PARITY_TOOL, "features", "--dataset", world["dataset"], "--rows", csv_path, "--views", views, "--out", out])
    raw = out.read_bytes()
    assert raw[:8] == b"NOSPX38N"
    count = int(np.frombuffer(raw, "<u8", 1, 16)[0])
    shared = [(n, T.NODE_RECORD.fields[n][0]) for n in T.NODE_RECORD.names if n not in ("labelAxis", "labelT", "appliedCost", "referenceCost")]
    theirs = np.frombuffer(raw, np.dtype(shared), count, 24)
    mine = world["walk"](rows, range(VIEWS), "x38_tie")
    mine = np.concatenate([mine[v] for v in range(VIEWS)])
    assert len(mine) == count > VIEWS
    for name in theirs.dtype.names:
        np.testing.assert_array_equal(mine[name], theirs[name], err_msg=name)


def test_off_label_split_measures_a_residual_the_labeler_cannot_beat_on_its_grid(world):
    rows = [T.node_row(v, T.TreeNode(0, (world["labels"][v].applied[0].axis + 1) % 3, 0.5)) for v in range(VIEWS)]
    nodes = world["walk"](rows, range(VIEWS), "off", None, 0)
    residuals = [RF.measured_residual(nodes[v][0]) for v in range(VIEWS) if not int(nodes[v][0]["refused"])]
    assert residuals
    assert all(r >= 0.0 for r in residuals) and any(r > 0.0 for r in residuals)


def test_a_predicted_parents_children_get_their_own_labels(world):
    """The point of the tool: a child's label follows the plane its parent actually applied."""
    labels = world["labels"]
    rows = [T.node_row(v, T.TreeNode(0, (labels[v].applied[0].axis + 1) % 3, 0.5)) for v in range(VIEWS)]
    nodes = world["walk"](rows, range(VIEWS), "own", 1)
    moved = 0
    for v in range(VIEWS):
        for rec in nodes[v]:
            if int(rec["depth"]) == 1:
                assert int(rec["labelAxis"]) != T.LABEL_NOT_ASKED
                slot = int(rec["slot"])
                if int(rec["labelAxis"]) >= 0 and slot in labels[v].applied:
                    node = labels[v].applied[slot]
                    moved += (node.axis, round(node.t, 5)) != (int(rec["labelAxis"]), round(float(rec["labelT"]), 5))
    assert moved > 0


@pytest.mark.parametrize("name", ["M0", "M2", "M3"])
def test_training_and_inference_features_match_on_a_real_walk(world, name):
    arm = CFG.arm(name)
    session = _graph(world, name)
    inference = TR.rollout(range(VIEWS), session, arm, LEVELS, world["walk"], f"{name}_i")
    training = TR.rollout(range(VIEWS), session, arm, LEVELS, world["walk"], f"{name}_t", rate=1.0, with_targets=True)
    for v in range(VIEWS):
        assert inference[v].applied == training[v].applied
        assert inference[v].applied
        at_i, at_t = inference[v].records, training[v].records
        by_slot = {int(r["slot"]): i for i, r in enumerate(at_t)}
        rows = [by_slot[int(r["slot"])] for r in at_i]
        np.testing.assert_array_equal(at_i["features"], at_t["features"][rows])
        np.testing.assert_array_equal(at_i["camera"], at_t["camera"][rows])
        for got, want in zip(RF.memory_lanes(at_i, inference[v].applied, inference[v].measured, arm),
                             RF.memory_lanes(at_t, training[v].applied, training[v].measured, arm)):
            np.testing.assert_array_equal(got, want[rows])


def test_the_scorer_and_the_ray_check_take_this_ideas_rows(world):
    session = _graph(world, "M2")
    trees = TR.rollout(range(VIEWS), session, CFG.arm("M2"), LEVELS, world["walk"], "scored")
    rows = TR.tree_rows(trees)
    sha = po.sha256_file(world["dataset"])
    pred = world["root"] / "scored.csv"
    po.write_predictions_csv(pred, "tree", rows, onnx=Path("none"), model_sha256="t", train_sha256=sha, eval_sha256=sha)
    prefix = world["root"] / "scored"
    fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", world["hier"], "--predictions", pred,
            "--out", prefix], ok_codes=(0, 1))
    assert Path(str(prefix) + "_views.csv").is_file()
    proc = fc.run([fc.BIN / T.PARITY_TOOL, "parity", "--dataset", world["dataset"], "--rows", pred, "--max-views", "2", "--samples", "64"])
    assert "mismatches=0" in proc.stdout


def test_the_tool_refuses_a_bad_depth_and_usage(world):
    root = world["root"]
    csv_path, views = root / "bad_rows.csv", root / "bad_views.txt"
    T.write_rows(csv_path, [])
    views.write_text("0\n", encoding="utf-8")
    base = [fc.BIN / T.TREE_TOOL, "walk", "--dataset", world["dataset"], "--rows", csv_path, "--views", views, "--out", root / "bad.bin"]
    assert fc.run([*base, "--label-depth", "4"], ok_codes=(3,)).returncode == 3
    assert fc.run([fc.BIN / T.TREE_TOOL, "other"], ok_codes=(3,)).returncode == 3
