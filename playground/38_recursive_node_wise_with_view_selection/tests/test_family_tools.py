"""
Idea 38 against the real binaries, on a 4-view dataset: single-family label files, the walk
against the labeler and against idea 09's training features, and nosp_pred_eval accepting
the trees. Skipped when a binary is not built. Costs here only check the wiring; nothing
reaches a report.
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

import family_arms as A  # noqa: E402
import flow_common as fc  # noqa: E402
import predict_onnx as po  # noqa: E402

CFG = A.load_config()
IDS = CFG.family_ids
BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", A.TREE_TOOL)
pytestmark = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 4
RAYS = 16


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x38")
    dataset = root / "d.nospds"
    fc.run([fc.BIN / "nosp_datagen.exe", "--out", dataset, "--views", str(VIEWS), "--rays", str(RAYS), "--seed", "1337"])
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hiers = {"axis": root / "axis.hier"}
    fc.run([fc.BIN / "nosp_hier_datagen.exe", "--mesh", prov["mesh_path"], "--out", hiers["axis"], "--views", str(VIEWS),
            "--rays", str(RAYS), "--seed", "1337", "--max-depth", "3", "--families", "axis", "--dataset", dataset])
    for family in ("camera_frame", "pca", "view_depth"):
        hiers[family] = root / f"{family}.hier"
        fc.run([fc.BIN / A.TREE_TOOL, "label", "--dataset", dataset, "--family", family, "--out", hiers[family]])
    return {"root": root, "dataset": dataset, "hiers": hiers, "mesh": prov["mesh_path"],
            "walk": A.tree_walker(fc.BIN / A.TREE_TOOL, dataset, root / "walks")}


def test_label_tool_refuses_the_axis_family(world):
    proc = fc.run([fc.BIN / A.TREE_TOOL, "label", "--dataset", world["dataset"], "--family", "axis",
                   "--out", world["root"] / "x.hier"], ok_codes=(3,))
    assert "non-axis" in proc.stderr


def test_mixed_labels_really_are_mixed(world):
    """Why this idea has its own labeler: --families pca also lets axis win."""
    mixed = world["root"] / "mixed.hier"
    fc.run([fc.BIN / "nosp_hier_datagen.exe", "--mesh", world["mesh"], "--out", mixed, "--views", str(VIEWS),
            "--rays", str(RAYS), "--seed", "1337", "--max-depth", "3", "--families", "pca",
            "--dataset", world["dataset"]])
    with pytest.raises(A.LabelMismatch, match="expected pca"):
        A.label_rows(mixed, range(VIEWS), "pca", IDS)


@pytest.mark.parametrize("family", ["axis", "camera_frame", "pca", "view_depth"])
def test_each_file_holds_only_its_family_and_the_walk_reproduces_it(world, family):
    rows, index = A.label_rows(world["hiers"][family], range(VIEWS), family, IDS)
    assert rows and all(int(r[2]) == IDS[family] for r in rows)
    walked = world["walk"](rows, list(range(VIEWS)), f"t_{family}")
    A.assert_walk_matches_labels(walked, index)  # triangles and rays, every node of every view
    for view, recs in walked.items():
        assert int(recs["slot"][0]) == 0 and int(recs["parentRow"][0]) == -1
        for i, rec in enumerate(recs):
            assert int(rec["parentRow"]) < i  # a parent precedes its children


def test_walk_features_match_idea_09s_training_features(world):
    """The lanes this flow trains on are the lanes idea 09 trains on (CONTRACT.md 3.3)."""
    from nosp_hier_features import build_dataset_samples

    rows, _ = A.label_rows(world["hiers"]["axis"], range(VIEWS), "axis", IDS)
    walked = world["walk"](rows, list(range(VIEWS)), "t_parity")
    samples = build_dataset_samples(world["hiers"]["axis"], world["mesh"])
    assert len(samples) == VIEWS
    for sample in samples:
        recs = walked[sample.view_index]
        assert len(recs) == sample.node_count
        # Preorder there, breadth first here: match through the heap slot.
        heap = {}
        seen = {}
        for j in range(sample.node_count):
            p = int(sample.parent_index[j])
            if p < 0:
                heap[j] = 0
            else:
                k = seen.get(p, 0)
                seen[p] = k + 1
                heap[j] = 2 * heap[p] + 1 + k
        row_of = {int(r["slot"]): i for i, r in enumerate(recs)}
        for j in range(sample.node_count):
            rec = recs[row_of[heap[j]]]
            assert np.allclose(rec["features"], sample.features[j], atol=2e-4), f"view {sample.view_index} node {j}"
            assert np.allclose(rec["camera"], sample.camera[j], atol=2e-4), f"view {sample.view_index} node {j}"


def test_walk_is_deterministic(world):
    rows, _ = A.label_rows(world["hiers"]["pca"], range(VIEWS), "pca", IDS)
    one = world["walk"](rows, list(range(VIEWS)), "t_a")
    two = world["walk"](rows, list(range(VIEWS)), "t_b")
    for view in one:
        assert one[view].tobytes() == two[view].tobytes()


def test_walk_refuses_rows_of_an_unlisted_view(world):
    with pytest.raises(fc.StepFailed):
        world["walk"]([[1, 0, 0, 0.0, 0.5, 0.0, 0.0]], [0], "t_unlisted")


@pytest.mark.parametrize("family", ["axis", "camera_frame", "pca", "view_depth"])
def test_pred_eval_reproduces_and_scores_each_label_tree(world, family):
    """nosp_pred_eval refuses a label tree its resolver cannot reproduce (exit 3). Fed the
    tree's own rows, the predicted tree is the label tree, so the two costs are one number."""
    rows, _ = A.label_rows(world["hiers"][family], range(VIEWS), family, IDS)
    sha = po.sha256_file(world["dataset"])
    csv_path = world["root"] / f"score_{family}.csv"
    po.write_predictions_csv(csv_path, "tree", rows, onnx=Path("none"), model_sha256="t", train_sha256=sha, eval_sha256=sha)
    prefix = world["root"] / f"score_{family}"
    fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", world["hiers"][family],
            "--predictions", csv_path, "--out", prefix], ok_codes=(0, 1))
    report = json.loads(Path(str(prefix) + ".json").read_text(encoding="utf-8"))
    assert report["views"] == VIEWS and report["degenerateCount"] == 0
    assert report["costRatio"] == pytest.approx(report["oracleCostRatio"])


@pytest.mark.parametrize("family", ["axis", "camera_frame", "pca", "view_depth"])
def test_built_trees_trace_like_all_triangles(world, family):
    rows, _ = A.label_rows(world["hiers"][family], range(VIEWS), family, IDS)
    csv_path = world["root"] / f"parity_{family}.csv"
    po.write_predictions_csv(csv_path, "tree", rows, onnx=Path("none"), model_sha256="t", train_sha256="t", eval_sha256="t")
    proc = fc.run([fc.BIN / A.TREE_TOOL, "parity", "--dataset", world["dataset"], "--rows", csv_path, "--max-views", "2",
                   "--samples", "64"])
    fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
    assert int(fields["rays"]) > 0 and int(fields["hits"]) > 0 and int(fields["forcedNodes"]) > 0
    assert int(fields["mismatches"]) == 0
