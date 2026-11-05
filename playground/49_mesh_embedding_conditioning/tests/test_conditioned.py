"""
Unit tests for idea 49 (plan Stage 3 Item 1): normalization reads nothing of the held-out mesh, the folds
are idea 50's, a descriptor of zeros reproduces the no-descriptor trainer to the byte, the deployed graph is
idea 09's contract and computes the conditioned model, and the gate is the plan's. Costs and batches here
are stand-ins: the tests check wiring, and numbers never leave them. The last section runs the real tools on
a tiny dataset; it checks wiring too.
"""
from __future__ import annotations

import ast
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import flow_common as fc  # noqa: E402
from gate_spec import spec_consistency_errors  # noqa: E402

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
import run_flow as flow  # noqa: E402

P, T, TC = flow.P, flow.T, flow.TC
REPO = IDEA.parents[1]
MESHES = ["bunny", "elongated_diagonal", "high_depth_complexity", "curved_torus", "ellipsoid_cluster"]
DIM = 8


def _batch(rng, nodes=7):
    parents = [-1] + [(i - 1) // 2 for i in range(1, nodes)]
    axis = rng.integers(-1, 3, nodes)
    return {"features": torch.as_tensor(rng.normal(size=(nodes, 24)), dtype=torch.float32),
            "camera": torch.as_tensor(rng.normal(size=(nodes, 12)), dtype=torch.float32),
            "parent_index": torch.as_tensor(parents, dtype=torch.int64),
            "axis": torch.as_tensor(axis, dtype=torch.int64),
            "t": torch.as_tensor(rng.uniform(size=nodes), dtype=torch.float32),
            "is_leaf": torch.as_tensor((axis < 0).astype(np.float32)),
            "internal": torch.as_tensor(axis >= 0, dtype=torch.bool)}


@pytest.fixture
def batches():
    rng = np.random.default_rng(5)
    return {view: _batch(rng) for view in range(4)}


Z = np.array([1.5, -2.0, 0.25, 3.0, -0.5, 0.75, -1.25, 2.5])


# -- normalization ----------------------------------------------------------------------

def _raw():
    return {name: np.arange(DIM, dtype=np.float64) * (i + 1) + i * i for i, name in enumerate(MESHES)}


def test_normalization_uses_no_statistic_of_the_held_out_mesh():
    fold = P.folds(MESHES)[0]
    one, other = _raw(), _raw()
    other[fold.held_out] = other[fold.held_out] * 1000.0 + 77.0
    first, second = TC.fit_normalization(fold.train, one, 1e-9), TC.fit_normalization(fold.train, other, 1e-9)
    assert np.array_equal(first.mean, second.mean) and np.array_equal(first.std, second.std)
    for name in fold.train:
        assert np.array_equal(first.apply(one[name]), second.apply(other[name]))
    assert not np.array_equal(first.apply(one[fold.held_out]), second.apply(other[fold.held_out]))


def test_normalization_does_not_read_the_held_out_entry_at_all():
    fold = P.folds(MESHES)[0]
    raw = _raw()
    del raw[fold.held_out]
    TC.fit_normalization(fold.train, raw, 1e-9)


def test_normalization_is_a_population_z_score_on_the_training_meshes():
    fold = P.folds(MESHES)[2]
    raw = _raw()
    norm = TC.fit_normalization(fold.train, raw, 1e-9)
    stacked = np.stack([raw[name] for name in fold.train])
    z = np.stack([norm.apply(raw[name]) for name in fold.train])
    assert np.allclose(z.mean(axis=0), 0.0) and np.allclose(z.std(axis=0), 1.0)
    assert np.array_equal(norm.mean, stacked.mean(axis=0))


def test_a_feature_constant_on_the_training_meshes_gets_a_std_of_one_and_a_z_of_zero():
    raw = {name: np.array([1.0, float(i)]) for i, name in enumerate("abcd")}
    norm = TC.fit_normalization("abc", raw, 1e-9)
    assert norm.std[0] == 1.0 and norm.apply(raw["a"])[0] == 0.0


# -- folds, config, pins ----------------------------------------------------------------

def test_the_folds_are_idea_50s():
    assert Path(P.__file__).resolve() == REPO / "playground" / "50_leave_one_mesh_out_protocol" / "scripts" / "lomo_protocol.py"
    assert P.mesh_names(flow.CFG.meshes) == MESHES
    assert flow.FOLDS == P.folds(MESHES)
    for fold in flow.FOLDS:
        assert fold.held_out not in fold.train and len(fold.train) == 4


def test_the_protocol_file_is_pinned_and_in_the_params():
    pinned = flow.PIPE.params.common["pinned_sha256"]
    rel = "playground/50_leave_one_mesh_out_protocol/scripts/lomo_protocol.py"
    assert pinned[rel] == P.sha256_of(REPO / rel)
    assert "scripts/geometry_descriptors.py" in pinned and flow.pinned_sha256() == pinned


def test_the_config_is_the_plans_and_refuses_other_features(tmp_path):
    cfg = TC.load_config()
    assert (cfg.max_ratio_vs_heuristic, cfg.max_ratio_vs_no_descriptor) == (1.0, 0.99)
    raw = json.loads(TC.CONFIG.read_text(encoding="utf-8"))
    raw["features"] = raw["features"][:-1]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="features"):
        TC.load_config(bad)


def test_the_descriptor_is_geometry_descriptors_on_the_real_file():
    mesh = P.checked_mesh_paths(flow.CFG.meshes, REPO)["curved_torus"]
    got = TC.descriptor(mesh)
    assert got.shape == (DIM,) and np.array_equal(got, np.asarray(TC.gd.extract_mesh_descriptors(mesh), np.float64))


def test_the_quick_and_full_params_are_the_controls():
    full, common = flow.PIPE.params.full, flow.PIPE.params.common
    assert (full["views"], full["rays"], full["epochs"], full["views_holdout"]) == (240, 64, 60, 60)
    assert common["seeds"] == [1337, 7, 42]


# -- the model --------------------------------------------------------------------------

def test_for_one_seed_the_arms_start_from_the_same_weights():
    torch.manual_seed(7)
    plain = TC.RecursiveNodeModel()
    after_plain = torch.rand(1)
    torch.manual_seed(7)
    conditioned = TC.ConditionedStep(DIM)
    assert torch.equal(torch.rand(1), after_plain)  # the descriptor weights drew nothing
    for name, value in plain.state_dict().items():
        assert torch.equal(value, conditioned.state_dict()[name])
    assert not conditioned.descriptor_weight.any()


def test_the_plans_forward_signature_and_the_descriptor_reach_the_heads():
    model = TC.ConditionedStep(DIM)
    h, g, v = torch.zeros(3, 64), torch.ones(3, 24), torch.ones(3, 12)
    d = torch.ones(3, DIM)
    axis, t, leaf, hidden = model(h, g, v, d)
    assert axis.shape == (3, 3) and t.shape == (3, 1) and leaf.shape == (3, 1) and hidden.shape == (3, 64)
    with torch.no_grad():
        model.descriptor_weight.fill_(0.5)
    assert not torch.equal(model(h, g, v, d)[0], axis)


def test_conditioned_batches_add_columns_and_keep_the_camera(batches):
    out = TC.conditioned_batches(batches, Z)
    assert out[0]["camera"].shape == (7, 12 + DIM)
    assert torch.equal(out[0]["camera"][:, :12], batches[0]["camera"])
    assert batches[0]["camera"].shape == (7, 12) and out[0]["features"] is batches[0]["features"]
    assert np.allclose(out[0]["camera"][3, 12:].numpy(), Z)


def test_a_descriptor_of_zeros_writes_the_no_descriptor_trainers_graph_to_the_byte(batches, tmp_path):
    """The two arms differ only by the descriptor: the rest of this trainer is that one."""
    plain = tmp_path / "plain.onnx"
    conditioned = tmp_path / "conditioned.onnx"
    T.train(batches, {key: 1.0 for key in batches}, seed=7, epochs=5, out_path=plain)
    model, _ = TC.train(TC.conditioned_batches(batches, np.zeros(DIM)), seed=7, epochs=5)
    assert not model.descriptor_weight.any()
    TC.export_graph(model, np.zeros(DIM), conditioned)
    assert plain.read_bytes() == conditioned.read_bytes()


def test_a_real_descriptor_trains_its_weights_and_changes_the_graph(batches, tmp_path):
    plain, conditioned = tmp_path / "plain.onnx", tmp_path / "conditioned.onnx"
    T.train(batches, {key: 1.0 for key in batches}, seed=7, epochs=5, out_path=plain)
    model, info = TC.train(TC.conditioned_batches(batches, Z), seed=7, epochs=5)
    assert model.descriptor_weight.abs().sum() > 0 and info["views"] == len(batches) and info["final_loss"] < info["first_loss"]
    TC.export_graph(model, Z, conditioned)
    assert plain.read_bytes() != conditioned.read_bytes()


# -- the deployed graph -----------------------------------------------------------------

def test_the_graph_is_the_contracts_and_computes_the_conditioned_model(batches, tmp_path):
    ort = pytest.importorskip("onnxruntime")
    held_z = -0.5 * Z
    model, _ = TC.train(TC.conditioned_batches(batches, Z), seed=7, epochs=5)
    graph = TC.export_graph(model, held_z, tmp_path / "model.onnx")
    session = ort.InferenceSession(str(graph), providers=["CPUExecutionProvider"])
    assert [i.name for i in session.get_inputs()] == ["node_features", "camera_features", "parent_index"]
    assert [o.name for o in session.get_outputs()] == ["axis_logits", "t_offset", "is_leaf"]

    rng = np.random.default_rng(1)
    features = rng.normal(size=(15, 24)).astype(np.float32)
    camera = rng.normal(size=(15, 12)).astype(np.float32)
    parents = np.array([-1] + [(i - 1) // 2 for i in range(1, 15)], np.int64)
    axis, t, leaf = session.run(None, {"node_features": features, "camera_features": camera, "parent_index": parents})
    lanes = np.repeat(held_z.astype(np.float32).reshape(1, -1), 15, axis=0)
    from nosp_train.models_recursive import batched_recursive_forward
    with torch.no_grad():
        want = batched_recursive_forward(model, torch.as_tensor(features), torch.as_tensor(np.concatenate([camera, lanes], axis=1)),
                                         torch.as_tensor(parents))
    assert np.allclose(axis, want[0].numpy(), atol=1e-4) and np.allclose(t, want[1].numpy(), atol=1e-4)
    assert np.allclose(leaf, want[2].numpy(), atol=1e-4)


def test_baking_leaves_the_trained_model_alone_and_depends_on_the_descriptor(batches):
    model, _ = TC.train(TC.conditioned_batches(batches, Z), seed=7, epochs=3)
    before = {k: v.clone() for k, v in model.state_dict().items()}
    one, other = TC.baked(model, Z), TC.baked(model, -Z)
    assert all(torch.equal(before[k], v) for k, v in model.state_dict().items())
    assert not torch.equal(one.step_fc1.bias, other.step_fc1.bias)
    assert torch.equal(one.step_fc1.weight, other.step_fc1.weight) and torch.equal(one.axis_head.weight, model.axis_head.weight)


# -- the gate ---------------------------------------------------------------------------

def _costs(conditioned, control, heuristic=1.0, seeds=("1", "2"), views=2, meshes=MESHES):
    """Stand-ins: {arm: {mesh: {seed: {view: row}}}}, per mesh and seed a cost per view."""
    def run(cost):
        return {str(v): {"model": cost, "heuristic": heuristic, "labels": heuristic} for v in range(views)}
    return {"no_descriptor": {m: {s: run(control[m]) for s in seeds} for m in meshes},
            "conditioned": {m: {s: run(conditioned[m]) for s in seeds} for m in meshes}}


def test_the_gate_is_the_plans():
    assert flow.GATE == ("for every held-out mesh: pooled conditioned-model cost / pooled depth-2 heuristic cost < 1.0, "
                         "and pooled over all folds conditioned-model cost / no-descriptor cost <= 0.99")
    assert spec_consistency_errors(flow.GATE_SPEC.to_dict(), flow.GATE) == []
    spec = flow.GATE_SPEC
    assert spec.quantifier == "every" and spec.min_units == 5 and spec.model_scored and not spec.baseline_nested
    assert [(c.metric, c.op, c.threshold) for c in spec.criteria] == [("ratio_vs_heuristic", "<", 1.0), ("ratio_vs_no_descriptor", "<=", 0.99)]


def test_the_rows_pool_views_and_seeds_per_mesh_and_the_second_ratio_over_all_folds():
    conditioned = {m: 0.5 for m in MESHES}
    control = {m: 0.5 for m in MESHES}
    control["bunny"] = 2.5  # the all-folds ratio pools raw costs: (5 * 0.5) / (4 * 0.5 + 2.5)
    rows = flow.gate_rows(_costs(conditioned, control), MESHES, ["1", "2"])
    assert [r["unit"] for r in rows] == MESHES
    assert all(r[P.RATIO_METRIC] == 0.5 for r in rows)
    assert all(math.isclose(r[flow.RATIO_NO_DESCRIPTOR], 2.5 / 4.5) for r in rows)
    assert rows[0]["ratio_vs_no_descriptor_this_mesh"] == 0.2 and rows[1]["ratio_vs_no_descriptor_this_mesh"] == 1.0


def test_the_gate_boundaries():
    good = {m: 0.9 for m in MESHES}
    def verdict(conditioned, control):
        return flow.GATE_SPEC.evaluate(flow.gate_rows(_costs(conditioned, control), MESHES, ["1", "2"])).verdict
    assert verdict(good, {m: 1.0 for m in MESHES}) == "PASS"
    # A mesh at exactly the heuristic fails; the rest still pass the all-folds ratio.
    assert verdict({**good, "bunny": 1.0}, {m: 1.2 for m in MESHES}) == "FAIL"
    # Below the heuristic everywhere, but no gain against the arm without the descriptor.
    assert verdict(good, good) == "FAIL"
    # A gain of 1 percent passes and a gain just short of it does not: the threshold is <= 0.99.
    assert verdict({m: 0.75 for m in MESHES}, {m: 0.75 / 0.989 for m in MESHES}) == "PASS"
    assert verdict({m: 0.75 for m in MESHES}, {m: 0.75 / 0.991 for m in MESHES}) == "FAIL"


def test_one_mesh_missing_is_never_a_pass():
    rows = flow.gate_rows(_costs({m: 0.5 for m in MESHES}, {m: 1.0 for m in MESHES}), MESHES, ["1", "2"])
    assert flow.GATE_SPEC.evaluate(rows[:-1]).verdict == "FAIL"


def test_a_missing_measurement_is_refused_not_failed():
    costs = _costs({m: 0.5 for m in MESHES}, {m: 1.0 for m in MESHES})
    costs["conditioned"]["bunny"]["1"]["0"]["model"] = float("nan")
    with pytest.raises(ValueError):
        flow.gate_rows(costs, MESHES, ["1", "2"])


def test_the_spread_marks_a_gain_inside_the_seed_noise():
    costs = _costs({m: 1.0 for m in MESHES}, {m: 1.0 for m in MESHES})
    for mesh in MESHES:
        for view in costs["no_descriptor"][mesh]["1"]:
            costs["no_descriptor"][mesh]["1"][view]["model"] = 0.8
            costs["no_descriptor"][mesh]["2"][view]["model"] = 1.3
            costs["conditioned"][mesh]["1"][view]["model"] = 0.78
            costs["conditioned"][mesh]["2"][view]["model"] = 1.27
    noise = flow.seed_spread(costs, MESHES, ["1", "2"])
    assert math.isclose(noise["control_spread"], 0.5 / 1.05)
    assert 0.0 < noise["gain"] < noise["control_spread"] and noise["gain_inside_spread"]
    assert noise["seeds_better"] == 2
    assert noise["by_mesh"]["bunny"]["shift_inside_width"]


def test_the_spread_marks_a_gain_outside_the_seed_noise():
    noise = flow.seed_spread(_costs({m: 0.5 for m in MESHES}, {m: 1.0 for m in MESHES}), MESHES, ["1", "2"])
    assert noise["gain"] == 0.5 and noise["control_spread"] == 0.0 and not noise["gain_inside_spread"]
    assert not noise["by_mesh"]["bunny"]["shift_inside_width"]


def test_a_reference_cost_that_moves_between_runs_stops_the_flow():
    same = {"0": {"heuristic": 2.0}, "1": {"heuristic": 3.0}}
    flow.check_same_reference({"a": same, "b": same}, "heuristic", "m")
    with pytest.raises(fc.StepFailed, match="view 1"):
        flow.check_same_reference({"a": same, "b": {"0": {"heuristic": 2.0}, "1": {"heuristic": 3.5}}}, "heuristic", "m")


def test_the_flow_has_one_decision_and_nothing_named_decide():
    for name in ("run_flow.py", "train_conditioned.py"):
        tree = ast.parse((IDEA / "scripts" / name).read_text(encoding="utf-8"))
        calls = [n.func.attr for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        assert "decide" not in names and "decide" not in calls and "not_implemented" not in calls
        assert calls.count("decide_gate") == (name == "run_flow.py")


def test_the_report_states_no_conclusion_unless_measured():
    """Idea 17's report prints a confirming sentence on any verdict. This one reads its sentence from the gain."""
    source = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8").lower()
    assert "confirm" not in source.replace("owner confirmation", "")


# -- the real tools, on a tiny dataset ----------------------------------------------------

BINARIES = ("nosp_datagen.exe", "nosp_hier_datagen.exe", "nosp_recursive_eval.exe")
needs_tools = pytest.mark.skipif(not all((fc.BIN / b).is_file() for b in BINARIES), reason="binaries not built")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Two procedural meshes' labels, 8 views and 8 rays."""
    root = tmp_path_factory.mktemp("conditioned")
    out = {}
    for mesh in flow.CFG.meshes[2:4]:
        path = REPO / mesh.path
        hier = root / f"{mesh.name}.hier"
        subprocess.run([str(fc.BIN / "nosp_hier_datagen.exe"), "--mesh", str(path), "--out", str(hier), "--views", "8", "--rays", "8",
                        "--seed", "1337", "--max-depth", "3"], check=True, capture_output=True)
        out[mesh.name] = {"mesh": path, "hier": hier}
    yield out
    shutil.rmtree(root, ignore_errors=True)


@needs_tools
def test_the_tool_scores_a_conditioned_graph_on_a_mesh_it_never_saw(world, tmp_path):
    train_name, held_name = list(world)
    train, held = world[train_name], world[held_name]
    raw = {name: TC.descriptor(one["mesh"]) for name, one in world.items()}
    norm = TC.fit_normalization([train_name], raw, 1e-9)
    # One training mesh makes every feature constant, so z is zero and would train nothing; add 1 so that W_d moves.
    assert not norm.apply(raw[train_name]).any()
    batches = TC.conditioned_batches(T.load_batches(train["hier"], train["mesh"], range(8)), norm.apply(raw[train_name]) + 1.0)
    model, _ = TC.train(batches, seed=7, epochs=1)
    assert model.descriptor_weight.any()
    graph = TC.export_graph(model, norm.apply(raw[held_name]), tmp_path / "model.onnx")
    proc = subprocess.run([str(fc.BIN / "nosp_recursive_eval.exe"), "--hier", str(held["hier"]), "--mesh", str(held["mesh"]), "--onnx", str(graph),
                           "--levels", "2", "--baseline-levels", "1", "--rays", "8", "--latency-repeats", "1"],
                          check=True, capture_output=True, text=True)
    records = flow.parse_view_records(proc.stdout)
    assert sorted(r["view"] for r in records) == list(range(8)) and all(r["cost_depth2"] > 0.0 for r in records)


def test_the_no_descriptor_arm_is_idea_50s_when_both_quick_runs_exist():
    """Idea 50's arm, retrained here: the same bytes, or this flow's control is not that idea's."""
    ours = fc.REPO / "playground" / "_output" / IDEA.name / "quick" / "04_train"
    theirs = fc.REPO / "playground" / "_output" / "50_leave_one_mesh_out_protocol" / "quick" / "03_train"
    pairs = [(g, theirs / g.relative_to(ours).parent / "model.onnx") for g in ours.glob("*/seed*/no_descriptor.onnx")] if ours.is_dir() else []
    pairs = [p for p in pairs if p[1].is_file()]
    if not pairs:
        pytest.skip("no quick run of both flows to compare")
    for mine, other in pairs:
        assert mine.read_bytes() == other.read_bytes(), mine
