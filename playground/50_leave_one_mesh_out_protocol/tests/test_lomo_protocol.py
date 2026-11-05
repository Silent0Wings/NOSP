"""
Unit tests for the protocol module and idea 50's flow (plan Stage 3 Item 1): folds are disjoint, a leaked
mesh raises an error, rows carry mesh, seed and baseline, and the config and the gate declaration are the
plan's. Costs here are stand-ins: the tests check wiring, and numbers never leave them. The last section
runs the real tools on a tiny dataset; it checks wiring too.
"""
from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
import lomo_protocol as P  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

MESHES = ["a", "b", "c", "d", "e"]
REPO = IDEA.parents[1]


def _entry(name, mesh=None, data=None):
    return {"mesh": name, "mesh_sha256": mesh or f"mesh-{name}", "data_sha256": data or f"data-{name}"}


def _manifest(fold):
    return P.fold_manifest(fold, {name: _entry(name) for name in MESHES})


# -- folds ------------------------------------------------------------------------------

def test_one_fold_per_mesh_and_each_is_disjoint():
    folds = P.folds(MESHES)
    assert [f.held_out for f in folds] == MESHES
    for fold in folds:
        assert fold.held_out not in fold.train
        assert sorted((*fold.train, fold.held_out)) == MESHES


def test_a_fold_trains_on_the_others_in_the_given_order():
    assert P.folds(MESHES)[2].train == ("a", "b", "d", "e")


@pytest.mark.parametrize("names", [[], ["a"], ["a", "b", "a"]])
def test_folds_refuse_what_they_cannot_cut(names):
    with pytest.raises(ValueError):
        P.folds(names)


# -- leaks ------------------------------------------------------------------------------

def test_a_clean_manifest_passes():
    for fold in P.folds(MESHES):
        P.assert_no_mesh_leak(fold, _manifest(fold))


def test_the_held_out_mesh_among_the_training_entries_raises():
    fold = P.folds(MESHES)[0]
    manifest = _manifest(fold)
    manifest["train"].append(_entry("a"))
    with pytest.raises(P.MeshLeak):
        P.assert_no_mesh_leak(fold, manifest)


def test_the_held_out_mesh_bytes_under_another_name_raise():
    fold = P.folds(MESHES)[0]
    manifest = _manifest(fold)
    manifest["train"][0]["mesh_sha256"] = manifest["held_out"]["mesh_sha256"]
    with pytest.raises(P.MeshLeak, match="mesh_sha256"):
        P.assert_no_mesh_leak(fold, manifest)


def test_the_held_out_labels_under_another_name_raise():
    fold = P.folds(MESHES)[0]
    manifest = _manifest(fold)
    manifest["train"][1]["data_sha256"] = manifest["held_out"]["data_sha256"]
    with pytest.raises(P.MeshLeak, match="data_sha256"):
        P.assert_no_mesh_leak(fold, manifest)


def test_a_missing_training_mesh_raises():
    fold = P.folds(MESHES)[0]
    manifest = _manifest(fold)
    del manifest["train"][0]
    with pytest.raises(P.MeshLeak):
        P.assert_no_mesh_leak(fold, manifest)


def test_a_manifest_of_another_fold_raises():
    folds = P.folds(MESHES)
    with pytest.raises(P.MeshLeak):
        P.assert_no_mesh_leak(folds[0], _manifest(folds[1]))


def test_the_manifest_hashes_the_files_it_is_given(tmp_path):
    mesh, data = tmp_path / "m", tmp_path / "d"
    mesh.write_bytes(b"mesh")
    data.write_bytes(b"data")
    entry = P.manifest_entry("m", mesh, data)
    assert entry["mesh_sha256"] == P.sha256_of(mesh) != entry["data_sha256"] == P.sha256_of(data)


# -- pooling ----------------------------------------------------------------------------

def test_the_pool_cannot_hold_the_held_out_mesh():
    fold = P.folds(MESHES)[0]
    by_mesh = {name: {0: name, 1: name} for name in MESHES}
    pool = P.pool_by_mesh(fold, by_mesh)
    assert "a" not in pool.values() and len(pool) == 8


def test_pool_keys_run_by_mesh_then_view():
    fold = P.Fold("x", ("p", "q"))
    pool = P.pool_by_mesh(fold, {"p": {5: "p5", 2: "p2"}, "q": {0: "q0"}, "x": {7: "x7"}})
    assert [pool[key] for key in sorted(pool)] == ["p2", "p5", "q0"]


def test_a_view_outside_the_stride_is_refused():
    with pytest.raises(ValueError, match="stride"):
        P.pool_by_mesh(P.Fold("x", ("p",)), {"p": {P.VIEW_KEY_STRIDE: 0}})


def test_the_split_is_the_recipes():
    pytest.importorskip("torch")
    import train_recursive_predictor as recipe

    assert P.load_config().split_seed == recipe.SPLIT_SEED
    for views, holdout in ((240, 60), (24, 6), (4, 100), (2, 1)):
        assert P.split_views(views, holdout, recipe.SPLIT_SEED) == recipe.split_views(views, holdout)


def test_the_split_is_a_partition():
    train, heldout = P.split_views(24, 6, 1337)
    assert len(heldout) == 6 and sorted(train + heldout) == list(range(24))


# -- rows and pooling costs -------------------------------------------------------------

def test_a_row_carries_mesh_seed_and_baseline():
    fold = P.folds(MESHES)[1]
    one = P.row(fold, 7, 3.0, 4.0)
    assert (one["mesh"], one["seed"], one["baseline"], one["cost"]) == ("b", 7, 4.0, 3.0)
    assert one["train_meshes"] == ["a", "c", "d", "e"]
    assert one[P.RATIO_METRIC] == 0.75 and one["unit"] == "b x seed 7"


@pytest.mark.parametrize("cost, baseline", [(float("nan"), 1.0), (1.0, float("nan")), (1.0, 0.0), (0.0, 1.0), (float("inf"), 1.0)])
def test_a_broken_measurement_is_refused_not_failed(cost, baseline):
    with pytest.raises(ValueError):
        P.row(P.folds(MESHES)[0], 1, cost, baseline)


def test_pooled_sums_the_named_views():
    costs = {0: 1.0, 1: 2.0, 2: 4.0}
    assert P.pooled(costs) == 7.0 and P.pooled(costs, [0, 2]) == 5.0


@pytest.mark.parametrize("costs, views", [({0: 1.0}, [1]), ({0: float("nan")}, None), ({0: 0.0}, None), ({0: 1.0}, []), ({}, None)])
def test_pooled_refuses_what_is_not_a_measurement(costs, views):
    with pytest.raises(ValueError):
        P.pooled(costs, views)


# -- the config -------------------------------------------------------------------------

def test_the_config_is_the_plans():
    cfg = P.load_config()
    assert P.mesh_names(cfg.meshes) == ["bunny", "elongated_diagonal", "high_depth_complexity", "curved_torus", "ellipsoid_cluster"]
    assert (cfg.levels, cfg.baseline_levels, cfg.label_depth, cfg.max_ratio_vs_heuristic) == (2, 1, 3, 1.0)


def test_the_pinned_meshes_are_todays_files():
    assert set(P.checked_mesh_paths(P.load_config().meshes, REPO)) == set(P.mesh_names(P.load_config().meshes))


def test_a_changed_mesh_is_refused(tmp_path):
    (tmp_path / "m.obj").write_bytes(b"changed")
    mesh = P.Mesh("m", "m.obj", "0" * 64)
    with pytest.raises(P.MeshChanged, match="pins"):
        P.checked_mesh_paths([mesh], tmp_path)
    with pytest.raises(P.MeshChanged, match="does not exist"):
        P.checked_mesh_paths([P.Mesh("n", "n.obj", "0" * 64)], tmp_path)


# -- what idea 49 imports ---------------------------------------------------------------

def test_the_module_imports_nothing_heavy():
    """Idea 49 imports this module. It must load without torch or a playground module, and from any folder."""
    code = ("import sys; sys.path.insert(0, sys.argv[1]); import lomo_protocol as P; "
            "bad = {'torch', 'onnx', 'onnxruntime', 'flow_common', 'pipeline', 'stages'} & set(sys.modules); "
            "assert not bad, bad; assert P.CONFIG.is_file(); assert len(P.load_config().meshes) == 5")
    subprocess.run([sys.executable, "-c", code, str(IDEA / "scripts")], check=True, cwd=str(Path(sys.executable).parent))


def test_the_module_decides_nothing():
    tree = ast.parse((IDEA / "scripts" / "lomo_protocol.py").read_text(encoding="utf-8"))
    names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert "decide" not in names and "decide_gate" not in names


# -- the flow's declaration -------------------------------------------------------------

def _flow():
    pytest.importorskip("onnx")
    import run_flow as flow
    return flow


def test_the_gate_is_the_plans():
    flow = _flow()
    assert flow.GATE == ("for every held-out mesh x seed: pooled depth-2 model cost / pooled depth-2 heuristic cost "
                         "on the held-out mesh < 1.0")
    assert spec_consistency_errors(flow.GATE_SPEC.to_dict(), flow.GATE) == []
    assert flow.GATE_SPEC.min_units == 15 and flow.GATE_SPEC.model_scored and not flow.GATE_SPEC.baseline_nested
    assert flow.GATE_SPEC.criteria[0].metric == P.RATIO_METRIC


def test_a_ratio_of_exactly_one_fails_and_every_unit_must_pass():
    flow = _flow()
    folds = P.folds(MESHES)
    good = [P.row(f, s, 0.9, 1.0) for f in folds for s in (1, 2, 3)]
    assert flow.GATE_SPEC.evaluate(good).verdict == "PASS"
    assert flow.GATE_SPEC.evaluate(good[:-1] + [P.row(folds[-1], 3, 1.0, 1.0)]).verdict == "FAIL"
    assert flow.GATE_SPEC.evaluate(good[:-1]).verdict == "FAIL"


def test_the_flow_has_one_decision_and_it_is_through_the_gate_spec():
    source = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    calls = [n.func.attr for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    assert calls.count("decide_gate") == 1 and "decide" not in calls and "not_implemented" not in calls


def test_the_quick_and_full_params_are_the_controls():
    flow = _flow()
    assert flow.PIPE.params.full["views"] == 240 and flow.PIPE.params.full["rays"] == 64
    assert flow.PIPE.params.full["epochs"] == 60 and flow.PIPE.params.full["views_holdout"] == 60
    assert flow.PIPE.params.common["seeds"] == [1337, 7, 42]


# -- the real tools, on a tiny dataset ----------------------------------------------------

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_recursive_eval.exe", "nosp_pred_eval.exe")
needs_tools = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Two procedural meshes' dataset and labels, 8 views and 8 rays."""
    root = tmp_path_factory.mktemp("lomo")
    out = {}
    for mesh in P.load_config().meshes[2:4]:
        path = REPO / mesh.path
        ds, hier, bare = root / f"{mesh.name}.nospds", root / f"{mesh.name}.hier", root / f"{mesh.name}_bare.hier"
        common = ["--mesh", str(path), "--views", "8", "--rays", "8", "--seed", "1337"]
        subprocess.run([str(fc.BIN / "nosp_datagen.exe"), "--out", str(ds), *common], check=True, capture_output=True)
        subprocess.run([str(fc.BIN / "nosp_hier_datagen.exe"), "--out", str(hier), "--max-depth", "3", "--dataset", str(ds), *common],
                       check=True, capture_output=True)
        subprocess.run([str(fc.BIN / "nosp_hier_datagen.exe"), "--out", str(bare), "--max-depth", "3", *common], check=True, capture_output=True)
        out[mesh.name] = {"mesh": path, "dataset": ds, "hier": hier, "bare": bare}
    yield out
    shutil.rmtree(root, ignore_errors=True)


@needs_tools
def test_labels_on_the_datasets_poses_are_idea_09s_labels(world):
    """Idea 09 gives nosp_hier_datagen no --dataset; this flow does, to bind the trees to nosp_pred_eval's
    dataset. The flag must not change the labels, or this would not be idea 09's recipe."""
    for one in world.values():
        assert one["hier"].read_bytes() == one["bare"].read_bytes()


@needs_tools
def test_a_view_index_is_one_direction_on_every_mesh(world):
    flow = _flow()
    first, second = [flow._rotations(one["hier"]) for one in world.values()]
    assert abs(first - second).max() < flow.ROTATION_TOLERANCE


@needs_tools
def test_a_pooled_model_trains_and_is_scored_by_the_tools_on_a_mesh_it_never_saw(world, tmp_path):
    """Train on one mesh's views through the pool and the real trainer, then score on the other mesh."""
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    flow = _flow()
    train_name, held_name = list(world)
    fold = P.Fold(held_name, (train_name,))
    train, held = world[train_name], world[held_name]
    entries = {name: P.manifest_entry(name, one["mesh"], one["hier"]) for name, one in world.items()}
    P.assert_no_mesh_leak(fold, P.fold_manifest(fold, entries))
    pool = P.pool_by_mesh(fold, {train_name: flow.T.load_batches(train["hier"], train["mesh"], range(8))})
    graph = tmp_path / "model.onnx"
    flow.T.train(pool, {key: 1.0 for key in pool}, seed=7, epochs=1, out_path=graph)

    proc = subprocess.run([str(fc.BIN / "nosp_recursive_eval.exe"), "--hier", str(held["hier"]), "--mesh", str(held["mesh"]), "--onnx", str(graph),
                           "--levels", "2", "--baseline-levels", "1", "--rays", "8", "--latency-repeats", "1"],
                          check=True, capture_output=True, text=True)
    records = flow.parse_view_records(proc.stdout)
    assert sorted(r["view"] for r in records) == list(range(8))
    one = P.row(fold, 7, P.pooled({r["view"]: r["cost_depth2"] for r in records}), P.pooled({r["view"]: r["cost_heuristic"] for r in records}))
    assert one[P.RATIO_METRIC] > 0.0


@needs_tools
def test_nosp_pred_eval_refuses_a_cross_mesh_model_unless_forensic(world, tmp_path):
    """Why vs_sah runs as a forensic run: the CSV states the true fingerprints, and the tool binds a model
    to the dataset it scores. The flow accepts exit 6 only."""
    pytest.importorskip("onnxruntime")
    flow = _flow()
    one = next(iter(world.values()))
    pred = tmp_path / "pred.csv"
    sha = flow.po.sha256_file(one["dataset"])
    flow.po.write_predictions_csv(pred, "tree", [[v, 0, 0, -1.0, 0.0, 0.0, 0.0] for v in range(8)], onnx=Path("none"),
                                  model_sha256="0" * 64, train_sha256="1" * 64, eval_sha256=sha)
    base = [str(fc.BIN / "nosp_pred_eval.exe"), "--labels", str(one["dataset"]), "--hier", str(one["hier"]),
            "--predictions", str(pred), "--out", str(tmp_path / "out")]
    assert subprocess.run(base, capture_output=True).returncode == 4
    assert subprocess.run(base + ["--allow-unbound-forensics"], capture_output=True).returncode == 6
    assert json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
