"""
Idea 48's trainer against idea 09's script and the real tools, on a tiny dataset (plan Stage 3 Items 1
and 4): at uniform weights the trainer writes the script's graph to the byte, a view's weight reaches the
loss in the way the flow assumes, a zero-weight view cannot influence training, and a fold model's trees
are scored on its own fold by nosp_pred_eval. These check wiring, and numbers never leave them.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
pytest.importorskip("onnx")

import flow_common as fc  # noqa: E402
import mine_hardness as M  # noqa: E402
import predict_onnx as po  # noqa: E402
import run_flow as flow  # noqa: E402
import train_recursive_predictor as recipe  # noqa: E402
import train_weighted as T  # noqa: E402
from nosp_train.models_recursive import RecursiveNodeModel  # noqa: E402

H = flow.H
BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_pred_eval.exe", H.TREE_TOOL)
needs_tools = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")

VIEWS = 8
RAYS = 16
EPOCHS = 3
HOLDOUT = 2


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    root = tmp_path_factory.mktemp("x48")
    dataset = root / "d.nospds"
    fc.ensure_dataset(dataset, views=VIEWS, radius_scales=None, rays=RAYS, seed=1337, existing=None, log_dir=root)
    prov = json.loads(Path(str(dataset) + ".provenance.json").read_text(encoding="utf-8"))
    hier = root / "trees.hier"
    fc.run([fc.BIN / H.AXIS_LABELS, "--mesh", prov["mesh_path"], "--out", hier, "--views", str(VIEWS), "--rays", str(RAYS),
            "--seed", "1337", "--max-depth", "3", "--dataset", dataset], log=root / "hier.log")
    return {"root": root, "dataset": dataset, "hier": hier, "mesh": Path(prov["mesh_path"])}


@pytest.fixture(scope="module")
def recipe_run(world):
    """Idea 09's script itself, as the control arm runs it."""
    out = world["root"] / "script"
    fc.run([fc.PY, fc.TRAINING / "train_recursive_predictor.py", "--hier", world["hier"], "--mesh", world["mesh"], "--out-dir", out,
            "--seed", "7", "--epochs", str(EPOCHS), "--views-holdout", str(HOLDOUT), "--device", "cpu"], log=world["root"] / "script.log")
    return json.loads((out / "run.json").read_text(encoding="utf-8")), out / "model.onnx"


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@needs_tools
def test_uniform_weights_write_the_recipes_graph_to_the_byte(world, recipe_run):
    """The test that keeps train_weighted.py's restatement of the script honest."""
    run, script_graph = recipe_run
    batches = T.load_batches(world["hier"], world["mesh"], run["train_view_indices"])
    out = world["root"] / "uniform" / "model.onnx"
    T.train(batches, {v: 1.0 for v in run["train_view_indices"]}, seed=7, epochs=EPOCHS, out_path=out)
    assert _sha(out) == _sha(script_graph)


@needs_tools
def test_uniform_loss_is_the_recipes_loss(world, recipe_run):
    run, _ = recipe_run
    views = run["train_view_indices"]
    batches = T.load_batches(world["hier"], world["mesh"], views)
    torch.manual_seed(7)
    model = RecursiveNodeModel()
    ours, parts = T.weighted_loss(model, batches, {v: 1.0 for v in views})
    theirs, their_parts = recipe.compute_loss(model, [batches[v] for v in views], 4)
    assert float(ours.detach()) == float(theirs.detach())
    assert all(parts[k] == their_parts[k] for k in ("axis_ce", "t_mse", "leaf_bce"))


@needs_tools
def test_a_weight_counts_a_view_that_many_times(world, recipe_run):
    run, _ = recipe_run
    a, b = run["train_view_indices"][:2]
    batches = T.load_batches(world["hier"], world["mesh"], [a, b])
    torch.manual_seed(7)
    model = RecursiveNodeModel()
    two_of_a, _ = T.weighted_loss(model, {0: batches[a], 1: batches[a], 2: batches[b]}, {0: 1.0, 1: 1.0, 2: 1.0})
    weighted, _ = T.weighted_loss(model, batches, {a: 2.0, b: 1.0})
    assert float(weighted.detach()) == pytest.approx(float(two_of_a.detach()), rel=1e-6)
    uniform, _ = T.weighted_loss(model, batches, {a: 1.0, b: 1.0})
    assert float(weighted.detach()) != float(uniform.detach())


@needs_tools
def test_a_zero_weight_view_cannot_influence_training(world, recipe_run):
    run, _ = recipe_run
    views = run["train_view_indices"]
    batches = T.load_batches(world["hier"], world["mesh"], views)
    weights = {v: 1.0 for v in views}
    weights[views[0]] = 0.0
    out_a, out_b = world["root"] / "zero_a.onnx", world["root"] / "zero_b.onnx"
    T.train(batches, weights, seed=7, epochs=EPOCHS, out_path=out_a)
    changed = dict(batches)
    changed[views[0]] = {**batches[views[0]], "features": batches[views[0]]["features"] + 3.0}
    T.train(changed, weights, seed=7, epochs=EPOCHS, out_path=out_b)
    assert _sha(out_a) == _sha(out_b)


@needs_tools
def test_the_accuracy_line_is_the_recipes(world, recipe_run):
    run, _ = recipe_run
    views = run["holdout_view_indices"]
    batches = T.load_batches(world["hier"], world["mesh"], views)
    torch.manual_seed(7)
    model = RecursiveNodeModel()
    assert T.heldout_axis_accuracy(model, batches) == recipe.evaluate(model, [batches[v] for v in views], 4)["axis_accuracy"]


@pytest.mark.parametrize("bad", [{}, {0: 0.0}, {0: -1.0, 1: 2.0}, {0: float("nan")}])
def test_bad_weights_are_refused(bad):
    with pytest.raises(ValueError):
        T.check_weights(bad)


@needs_tools
def test_fold_models_score_only_their_own_fold(world, recipe_run):
    """The mining stage's steps on the real tools: the rows hold the fold's views, nosp_pred_eval scores
    exactly those, and the hardness it gives is a real cost over a real label cost."""
    run, _ = recipe_run
    train_views, heldout = run["train_view_indices"], run["holdout_view_indices"]
    assert not set(train_views) & set(heldout)
    batches = T.load_batches(world["hier"], world["mesh"], train_views)
    work = world["root"] / "folds"
    walk = H.tree_walker(fc.BIN / H.TREE_TOOL, world["dataset"], work)
    sha = po.sha256_file(world["dataset"])

    def fold_cost(fit, fold, index):
        graph = work / f"fold{index}" / "model.onnx"
        T.train({v: batches[v] for v in fit}, {v: 1.0 for v in fit}, seed=7, epochs=EPOCHS, out_path=graph)
        rows = H.rows_of(H.rollout(fold, H.model_chooser(H.StepSession(graph)), 2, walk, f"fold{index}"))
        assert {int(r[0]) for r in rows} == set(fold)
        pred = work / f"fold{index}.csv"
        po.write_predictions_csv(pred, "tree", rows, onnx=graph, model_sha256=po.sha256_file(graph), train_sha256=sha, eval_sha256=sha)
        prefix = work / f"fold{index}"
        proc = fc.run([fc.BIN / "nosp_pred_eval.exe", "--labels", world["dataset"], "--hier", world["hier"], "--predictions", pred,
                       "--out", prefix, "--split-name", "fold"], log=work / f"fold{index}.log", ok_codes=(0, 1))
        assert proc.returncode in (0, 1)
        with open(str(prefix) + "_views.csv", newline="", encoding="utf-8") as f:
            views = {int(r["view_id"]): (float(r["pred_cost"]), float(r["opt_cost"])) for r in csv.DictReader(f)}
        return views

    hardness = M.out_of_fold_hardness(train_views, 3, 7, heldout=heldout, fold_cost=fold_cost)
    assert hardness.shape == (len(train_views),) and np.all(np.isfinite(hardness)) and (hardness > 0.0).all()
