"""
Idea 39 against the real binaries, on a 4-view dataset: deep labels against the engine labeler,
the collapse table and the scorer against nosp_pred_eval, the walk at depth 4 and the ray parity
check. Skipped when a binary is not built. Costs here only check the wiring; nothing reaches
a report.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import predict_onnx as po  # noqa: E402
import stop_labels as SL  # noqa: E402
import tree_tool as T  # noqa: E402

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", T.TREE_TOOL)
pytestmark = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 4
RAYS = 16
TOOL = fc.BIN / T.TREE_TOOL


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x39")
    dataset = root / "d.nospds"
    fc.run([fc.BIN / "nosp_datagen.exe", "--out", dataset, "--views", str(VIEWS), "--rays", str(RAYS), "--seed", "1337"])
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "axis.hier"
    fc.run([fc.BIN / "nosp_hier_datagen.exe", "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS),
            "--rays", str(RAYS), "--seed", "1337", "--max-depth", "3", "--families", "axis", "--dataset", dataset])
    deep = root / "deep.csv"
    fc.run([TOOL, "label", "--dataset", dataset, "--out", deep, "--levels", "4"])
    return {"root": root, "dataset": dataset, "hier": hier, "deep": deep, "rows": T.read_tree_rows(deep),
            "walk": T.tree_walker(TOOL, dataset, root / "walks")}


def _pred_eval(world, rows, name):
    sha = po.sha256_file(world["dataset"])
    csv_path = world["root"] / f"{name}.csv"
    po.write_predictions_csv(csv_path, "tree", rows, onnx=Path("none"), model_sha256="t", train_sha256=sha, eval_sha256=sha)
    prefix = world["root"] / name
    fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", world["hier"], "--predictions", csv_path,
            "--out", prefix], ok_codes=(0, 1))
    import csv
    with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
        return {int(r["view_id"]): float(r["pred_cost"]) for r in csv.DictReader(f)}


def _score(world, rows, name):
    csv_path = world["root"] / f"{name}_x39.csv"
    T.write_rows(csv_path, rows)
    out = world["root"] / f"{name}_x39_views.csv"
    fc.run([TOOL, "score", "--dataset", world["dataset"], "--rows", csv_path, "--out", out])
    return T.read_score_csv(out)


def _shape(rows, mask):
    return [r for r in rows if (mask >> int(r[1])) & 1]


def test_deep_labels_extend_the_engine_labels_and_go_deeper(world):
    compared = T.assert_deep_extends_hier(world["rows"], T.hier_rows(world["hier"], range(VIEWS)))
    assert compared == 7 * VIEWS
    assert sum(1 for r in world["rows"] if int(r[1]) >= 7) > 0
    assert max(int(r[1]) for r in world["rows"]) <= 14


def test_label_tool_is_deterministic(world):
    again = world["root"] / "again.csv"
    fc.run([TOOL, "label", "--dataset", world["dataset"], "--out", again, "--levels", "4", "--threads", "1"])
    assert again.read_bytes() == world["deep"].read_bytes()


def test_shallow_score_is_nosp_pred_evals_number(world):
    """Same kernel, same settings: the flow's cross-check, on label trees of three levels."""
    rows = _shape(world["rows"], SL.full_mask(3))
    mine, theirs = _score(world, rows, "three"), _pred_eval(world, rows, "three")
    assert set(mine) == set(theirs) == set(range(VIEWS))
    for v in theirs:
        assert mine[v]["cost"] == pytest.approx(theirs[v], rel=1e-6)
        assert mine[v]["forced"] == 7 and mine[v]["refused"] == 0
        assert mine[v]["bvh_nodes"] > 15


def test_collapse_table_is_the_scorers_number(world):
    masks = [0, 1, SL.full_mask(2), SL.full_mask(3), 0b10001011]
    masks_file = world["root"] / "m.txt"
    SL.write_masks(masks_file, masks)
    out = world["root"] / "table.csv"
    fc.run([TOOL, "collapse", "--dataset", world["dataset"], "--rows", world["deep"], "--masks", masks_file, "--out", out])
    table = SL.read_table(out)
    assert set(table) == set(range(VIEWS))
    for mask in masks[1:]:
        scored = _score(world, _shape(world["rows"], mask), f"shape{mask}")
        for v in range(VIEWS):
            assert table[v][mask] == pytest.approx(scored[v]["cost"], rel=1e-6)
    # The empty shape is the SAH tree, the record every other idea compares with.
    no_split = _score(world, [T.no_split_row(v) for v in range(VIEWS)], "sah")
    for v in range(VIEWS):
        assert table[v][0] == pytest.approx(no_split[v]["cost"], rel=1e-6)
        assert no_split[v]["refused"] == 1 and no_split[v]["forced"] == 0
    # A shape deeper than three levels really traces another tree.
    assert any(table[v][masks[4]] != table[v][SL.full_mask(2)] for v in range(VIEWS))


def test_collapse_refuses_a_tree_with_a_refused_node(world):
    bad = world["root"] / "bad.csv"
    T.write_rows(bad, [T.no_split_row(0)])
    masks = world["root"] / "m1.txt"
    SL.write_masks(masks, [1])
    proc = fc.run([TOOL, "collapse", "--dataset", world["dataset"], "--rows", bad, "--masks", masks,
                   "--out", world["root"] / "x.csv"], ok_codes=(1,))
    assert "refused" in proc.stderr


def test_walk_reaches_depth_four_and_matches_the_rows(world):
    walked = world["walk"](world["rows"], list(range(VIEWS)), "deep")
    for view, recs in walked.items():
        assert int(recs["slot"][0]) == 0 and int(recs["parentRow"][0]) == -1
        assert int(recs["depth"].max()) == 4
        assert not recs["refused"].any()
        splits = sum(1 for r in world["rows"] if int(r[0]) == view)
        assert len(recs) == 2 * splits + 1
        for i, rec in enumerate(recs):
            assert int(rec["parentRow"]) < i
        # Depth lane: the three caller-patched lanes keep nosp_recursive_eval's scale.
        assert all(abs(float(r["features"][20]) - int(r["depth"]) / 4.0) < 1e-6 for r in recs)


def test_walk_refuses_rows_of_an_unlisted_view(world):
    with pytest.raises(fc.StepFailed):
        world["walk"]([[1, 0, 0, 0.0, 0.5, 0.0, 0.0]], [0], "unlisted")


def test_tool_refuses_a_node_past_the_table(world):
    bad = world["root"] / "past.csv"
    T.write_rows(bad, [[0, 15, 0, 0.0, 0.5, 0.0, 0.0]])
    fc.run([TOOL, "score", "--dataset", world["dataset"], "--rows", bad, "--out", world["root"] / "y.csv"], ok_codes=(2,))


def test_built_deep_trees_trace_like_all_triangles(world):
    csv_path = world["root"] / "parity.csv"
    T.write_rows(csv_path, world["rows"])
    proc = fc.run([TOOL, "parity", "--dataset", world["dataset"], "--rows", csv_path, "--max-views", "2", "--samples", "64"])
    fields = dict(tok.split("=") for tok in proc.stdout.split() if "=" in tok)
    assert int(fields["rays"]) > 0 and int(fields["hits"]) > 0
    assert int(fields["forcedNodes"]) > 14  # more than two depth-3 trees hold: level four is forced too
    assert int(fields["mismatches"]) == 0
