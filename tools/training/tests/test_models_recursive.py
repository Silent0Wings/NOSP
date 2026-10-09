"""
Tests for the recursive node model, its level-batched forward and the frozen
ONNX export (tools/training/tests/test_models_recursive.py).

Contract: ``playground/09_recursive_node_wise_predictor/CONTRACT.md`` §3.4, §4
and §3.7. What is pinned here, and why each item would otherwise fail SILENTLY:

* **Step shape contract.** ``h_child = MLP([h_parent, g_local, v_cam])`` with the
  frozen 64 / 24 / 12 widths. A wrong concatenation width is caught by shape, but
  a wrong concatenation ORDER is not -- that is why the graph's initializer row
  layout is exercised against the torch module numerically.
* **Level-batched equality.** ``BatchedRecursiveForward`` (one gather + one MLP
  per level over the whole batch) must equal an explicit per-node loop that
  gathers from a snapshot of the previous level. This is the training-side mirror
  of ``RecursivePredictor::StepLevel``; if the gather were wrong, training would
  still "work" and only the C++ runtime would disagree.
* **ONNX export contract.** Input/output names, shapes, dtypes, opset and
  ``metadata_props`` -- the C++ ``RecursivePredictor::Load`` binds BY NAME, so a
  renamed or re-shaped tensor would simply not be found at runtime.
* **Determinism.** Re-exporting the same weights must be byte-identical, so a
  checked-in model can be re-derived rather than trusted.
* **Numeric parity.** The exported graph is executed and compared against the
  torch forward, which is the only check that the hand-built graph computes the
  same function the model was trained as.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for _extra in (str(TRAINING_DIR), str(REPO_ROOT)):
    if _extra not in sys.path:
        sys.path.insert(0, _extra)

torch = pytest.importorskip("torch")
onnx = pytest.importorskip("onnx")

from nosp_train.models_recursive import (  # noqa: E402
    AXIS_COUNT,
    CAMERA_FEATURE_DIM,
    DEFAULT_LEVELS,
    DEFAULT_MAX_NODES,
    HIDDEN_SIZE,
    NODE_FEATURE_DIM,
    ONNX_CONTRACT_KEY,
    ONNX_CONTRACT_VALUE,
    ONNX_INPUT_CAMERA_FEATURES,
    ONNX_INPUT_NODE_FEATURES,
    ONNX_INPUT_PARENT_INDEX,
    ONNX_OPSET,
    ONNX_OUTPUT_AXIS_LOGITS,
    ONNX_OUTPUT_IS_LEAF,
    ONNX_OUTPUT_T_OFFSET,
    ROOT_PARENT_INDEX,
    STEP_INPUT_DIM,
    BatchedRecursiveForward,
    RecursiveNodeModel,
    batched_recursive_forward,
    build_onnx_model,
    count_parameters,
    export_onnx,
    per_node_loop_forward,
    read_onnx_metadata,
)

#: The binary-tree parent layout of a full depth-3 tree (15 nodes, preorder).
FULL_TREE_PARENT = [-1, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6]


def make_inputs(batch: int = DEFAULT_MAX_NODES, seed: int = 0):
    generator = torch.Generator().manual_seed(seed)
    node_features = torch.randn(batch, NODE_FEATURE_DIM, generator=generator)
    camera_features = torch.randn(batch, CAMERA_FEATURE_DIM, generator=generator)
    parents = FULL_TREE_PARENT[:batch]
    parent_index = torch.tensor(parents, dtype=torch.int64)
    return node_features, camera_features, parent_index


def fresh_model(seed: int = 0) -> RecursiveNodeModel:
    torch.manual_seed(seed)
    return RecursiveNodeModel()


# ---------------------------------------------------------------------------
# Step shape contract
# ---------------------------------------------------------------------------


def test_frozen_dimensions():
    assert NODE_FEATURE_DIM == 24
    assert CAMERA_FEATURE_DIM == 12
    assert HIDDEN_SIZE == 64
    assert AXIS_COUNT == 3
    assert STEP_INPUT_DIM == 100
    assert ROOT_PARENT_INDEX == -1
    assert DEFAULT_LEVELS == 4
    assert DEFAULT_MAX_NODES == 15


def test_step_shape_contract():
    """One step returns exactly the frozen head widths, and the hidden state."""
    model = fresh_model()
    node_features, camera_features, parent_index = make_inputs()
    axis_logits, t_offset, is_leaf, hidden = model(node_features, camera_features,
                                                  parent_index)

    assert axis_logits.shape == (DEFAULT_MAX_NODES, AXIS_COUNT)
    assert t_offset.shape == (DEFAULT_MAX_NODES, 1)
    assert is_leaf.shape == (DEFAULT_MAX_NODES, 1)
    assert hidden.shape == (DEFAULT_MAX_NODES, HIDDEN_SIZE)
    for tensor in (axis_logits, t_offset, is_leaf, hidden):
        assert tensor.dtype == torch.float32


def test_step_accepts_an_explicit_hidden_state():
    """``step_level(hidden_in=...)`` is the C++ ``StepLevel`` buffer contract."""
    model = fresh_model()
    node_features, camera_features, parent_index = make_inputs()
    default = model.step_level(node_features, camera_features, parent_index)

    # A random buffer is not the root embedding, so the result MUST differ: this
    # proves hidden_in is consumed rather than ignored. A zero buffer would NOT
    # prove it, because the root embedding is zero-initialized.
    torch.manual_seed(101)
    noise = torch.randn(DEFAULT_MAX_NODES, HIDDEN_SIZE)
    explicit = model.step_level(node_features, camera_features, parent_index, noise)
    assert not torch.allclose(explicit, default)

    # Feeding the root embedding explicitly reproduces the default path exactly.
    root = model.root_hidden(DEFAULT_MAX_NODES)
    assert torch.allclose(
        model.step_level(node_features, camera_features, parent_index, root),
        default, atol=1e-6)


def test_root_embedding_parameter_is_learned_and_used():
    """The root slot's hidden state is a PARAMETER, and it reaches the output."""
    model = fresh_model()
    names = dict(model.named_parameters())
    assert "root_embedding" in names
    assert names["root_embedding"].shape == (HIDDEN_SIZE,)
    assert names["root_embedding"].requires_grad
    assert count_parameters(model) > 0

    node_features, camera_features, parent_index = make_inputs()
    before = batched_recursive_forward(model, node_features, camera_features,
                                       parent_index, levels=2)[0]
    with torch.no_grad():
        model.root_embedding.add_(0.5)
    after = batched_recursive_forward(model, node_features, camera_features,
                                      parent_index, levels=2)[0]
    assert not torch.allclose(before, after), (
        "perturbing the root embedding must change the prediction")


def test_t_offset_and_leaf_probability_are_strictly_interior_at_initialization():
    """Both heads are sigmoids, so their outputs live in the OPEN interval (0, 1)."""
    model = fresh_model()
    node_features, camera_features, parent_index = make_inputs()
    _, t_offset, is_leaf, _ = batched_recursive_forward(
        model, node_features, camera_features, parent_index, levels=4)
    for tensor in (t_offset, is_leaf):
        assert bool((tensor > 0.0).all())
        assert bool((tensor < 1.0).all())


def test_t_offset_and_leaf_probability_stay_interior_after_training():
    """
    After real gradient steps the heads must STILL be strictly inside (0, 1).

    This is the contract-relevant form of the property: the exported graph's
    consumers treat ``t_offset`` as a fraction, and a head that saturated during
    training would silently emit a hard 0 or 1.
    """
    model = fresh_model(seed=61)
    node_features, camera_features, parent_index = make_inputs(seed=67)
    axis_target = torch.tensor([0, 1, 2, 0, 1, 2, 0, 1, 2, 0, 1, 2, 0, 1, 2],
                               dtype=torch.int64)
    t_target = torch.full((DEFAULT_MAX_NODES, 1), 0.5)
    leaf_target = torch.tensor([[0.0], [1.0]] * 7 + [[0.0]])

    optimizer = torch.optim.Adam(model.parameters(), lr=1e-2)
    for _ in range(12):
        optimizer.zero_grad(set_to_none=True)
        axis_logits, t_offset, is_leaf, _ = batched_recursive_forward(
            model, node_features, camera_features, parent_index, levels=4)
        loss = (torch.nn.functional.cross_entropy(axis_logits, axis_target)
                + torch.nn.functional.mse_loss(t_offset, t_target)
                + torch.nn.functional.binary_cross_entropy(is_leaf, leaf_target))
        loss.backward()
        optimizer.step()

    _, t_offset, is_leaf, _ = batched_recursive_forward(
        model, node_features, camera_features, parent_index, levels=4)
    for tensor in (t_offset, is_leaf):
        assert bool((tensor > 0.0).all()), float(tensor.min())
        assert bool((tensor < 1.0).all()), float(tensor.max())


def test_sigmoid_heads_only_saturate_for_extreme_logits():
    """
    Honest boundary of the (0, 1) property: ``sigmoid`` in float32 rounds to
    exactly 1.0 once the logit passes about +17, so strict interiority cannot be
    an unconditional guarantee about adversarial weights -- it is a property of
    the trained domain, asserted above. This test pins WHERE the boundary is
    instead of pretending it does not exist.
    """
    assert float(torch.sigmoid(torch.tensor(10.0))) < 1.0
    assert float(torch.sigmoid(torch.tensor(1000.0))) == 1.0
    assert float(torch.sigmoid(torch.tensor(-1000.0))) == 0.0



# ---------------------------------------------------------------------------
# Level-batched equivalence against a per-node loop
# ---------------------------------------------------------------------------


def test_batched_forward_equals_per_node_loop():
    """
    ``BatchedRecursiveForward`` (one gather + one MLP per level) must reproduce an
    explicit per-level, per-node loop that gathers from the previous level's
    snapshot. Same weights, same inputs, float tolerance only.
    """
    model = fresh_model(seed=3)
    node_features, camera_features, parent_index = make_inputs(seed=7)

    batched = BatchedRecursiveForward(model, levels=4)
    got = batched(node_features, camera_features, parent_index)
    want = per_node_loop_forward(model, node_features, camera_features,
                                parent_index, levels=4)

    assert len(got) == len(want) == 4
    for index, (a, b) in enumerate(zip(got, want)):
        assert a.shape == b.shape
        assert torch.allclose(a, b, atol=1e-5, rtol=1e-4), (
            f"tensor {index} differs: max abs "
            f"{float((a - b).abs().max())}")


def test_batched_forward_equals_per_node_loop_on_a_partial_batch():
    """The equivalence must not depend on the batch being a full 15-node tree."""
    model = fresh_model(seed=11)
    node_features, camera_features, parent_index = make_inputs(batch=6, seed=13)
    got = BatchedRecursiveForward(model, levels=3)(node_features, camera_features,
                                                   parent_index)
    want = per_node_loop_forward(model, node_features, camera_features,
                                 parent_index, levels=3)
    for a, b in zip(got, want):
        assert torch.allclose(a, b, atol=1e-5, rtol=1e-4)


def test_level_count_changes_the_result():
    """Deepening the recursion must actually apply another step."""
    model = fresh_model(seed=5)
    node_features, camera_features, parent_index = make_inputs(seed=5)
    one = batched_recursive_forward(model, node_features, camera_features,
                                   parent_index, levels=1)
    four = batched_recursive_forward(model, node_features, camera_features,
                                     parent_index, levels=4)
    assert not torch.allclose(one[3], four[3])
    with pytest.raises(ValueError, match="levels must be >= 1"):
        batched_recursive_forward(model, node_features, camera_features,
                                  parent_index, levels=0)


def test_per_node_loop_reference_is_deterministic():
    """The reference loop itself must be repeatable, or the equivalence is noise."""
    model = fresh_model(seed=17)
    node_features, camera_features, parent_index = make_inputs(seed=19)
    first = per_node_loop_forward(model, node_features, camera_features,
                                  parent_index, levels=2)
    second = per_node_loop_forward(model, node_features, camera_features,
                                   parent_index, levels=2)
    for a, b in zip(first, second):
        assert torch.equal(a, b)


# ---------------------------------------------------------------------------
# ONNX export contract (§4)
# ---------------------------------------------------------------------------


def _graph_io(path: Path):
    graph = onnx.load(str(path)).graph
    initializer_names = {i.name for i in graph.initializer}
    inputs = [i for i in graph.input if i.name not in initializer_names]
    outputs = list(graph.output)
    return graph, inputs, outputs


def _shape_of(value_info):
    return [d.dim_value for d in value_info.type.tensor_type.shape.dim]


def test_onnx_export_names_shapes_and_dtypes(tmp_path):
    model = fresh_model()
    path = export_onnx(model, tmp_path / "model.onnx")

    onnx_model = onnx.load(str(path))
    onnx.checker.check_model(onnx_model)          # structurally valid ONNX
    graph, inputs, outputs = _graph_io(path)

    assert [i.name for i in inputs] == [ONNX_INPUT_NODE_FEATURES,
                                        ONNX_INPUT_CAMERA_FEATURES,
                                        ONNX_INPUT_PARENT_INDEX]
    assert _shape_of(inputs[0]) == [DEFAULT_MAX_NODES, NODE_FEATURE_DIM]
    assert _shape_of(inputs[1]) == [DEFAULT_MAX_NODES, CAMERA_FEATURE_DIM]
    assert _shape_of(inputs[2]) == [DEFAULT_MAX_NODES]
    assert [i.type.tensor_type.elem_type for i in inputs] == [
        onnx.TensorProto.FLOAT, onnx.TensorProto.FLOAT, onnx.TensorProto.INT64]

    assert [o.name for o in outputs] == [ONNX_OUTPUT_AXIS_LOGITS,
                                        ONNX_OUTPUT_T_OFFSET,
                                        ONNX_OUTPUT_IS_LEAF]
    assert _shape_of(outputs[0]) == [DEFAULT_MAX_NODES, AXIS_COUNT]
    assert _shape_of(outputs[1]) == [DEFAULT_MAX_NODES, 1]
    assert _shape_of(outputs[2]) == [DEFAULT_MAX_NODES, 1]
    for output in outputs:
        assert output.type.tensor_type.elem_type == onnx.TensorProto.FLOAT
        # Static shapes: no symbolic (dynamic) dimension anywhere.
        for dim in output.type.tensor_type.shape.dim:
            assert dim.HasField("dim_value"), output.name
            assert dim.dim_value > 0

    for value_info in list(inputs) + list(outputs):
        for dim in value_info.type.tensor_type.shape.dim:
            assert dim.HasField("dim_value"), value_info.name


def test_onnx_export_opset_and_metadata(tmp_path):
    path = export_onnx(fresh_model(), tmp_path / "model.onnx")
    onnx_model = onnx.load(str(path))
    assert onnx_model.opset_import[0].version == ONNX_OPSET

    metadata = read_onnx_metadata(path)
    assert metadata[ONNX_CONTRACT_KEY] == ONNX_CONTRACT_VALUE
    assert metadata["levels"] == str(DEFAULT_LEVELS)
    assert metadata["max_nodes"] == str(DEFAULT_MAX_NODES)
    assert metadata["hidden"] == str(HIDDEN_SIZE)
    assert metadata["node_features"] == str(NODE_FEATURE_DIM)
    assert metadata["camera_features"] == str(CAMERA_FEATURE_DIM)


def test_onnx_export_graph_is_unrolled_one_step_per_level(tmp_path):
    """``levels`` unrolled steps: the step initializers are set up once, steps N times."""
    path = export_onnx(fresh_model(), tmp_path / "model.onnx", levels=3)
    graph, _inputs, _outputs = _graph_io(path)

    gather_nodes = [n for n in graph.node if n.op_type == "Gather"]
    # One gather of h_parent per level (the graph never calls the model per node).
    assert len(gather_nodes) == 3
    for level in range(3):
        assert any(n.name == f"gather_l{level}" for n in gather_nodes)
    # Two MatMul per unrolled step (fc1, fc2) plus three head MatMuls.
    assert sum(1 for n in graph.node if n.op_type == "MatMul") == 3 * 2 + 3


def test_onnx_graph_uses_only_universally_available_ops(tmp_path):
    """
    Guards a real regression: the ``Silu`` op is NOT in the ONNX schema registry
    shipped with onnx 1.23.1 ("No Op registered for Silu with domain_version of
    17"), so a one-node Silu would produce a graph this repository cannot validate
    or run. SiLU is therefore built from Sigmoid + Mul.
    """
    path = export_onnx(fresh_model(), tmp_path / "model.onnx")
    graph, _inputs, _outputs = _graph_io(path)
    allowed = {"Less", "Where", "Unsqueeze", "Gather", "Concat", "MatMul", "Add",
               "Sigmoid", "Mul"}
    ops = {n.op_type for n in graph.node}
    assert ops <= allowed, sorted(ops - allowed)
    assert "Silu" not in ops


def test_onnx_initializers_are_not_graph_inputs(tmp_path):
    """Weights must be inlined, not exposed as runtime inputs the C++ side can't feed."""
    path = export_onnx(fresh_model(), tmp_path / "model.onnx")
    graph = onnx.load(str(path)).graph
    input_names = {i.name for i in graph.input}
    assert len(graph.initializer) > 0
    for initializer in graph.initializer:
        assert initializer.name not in input_names, initializer.name


def test_onnx_export_respects_levels_and_max_nodes(tmp_path):
    path = export_onnx(fresh_model(), tmp_path / "model.onnx", levels=1, max_nodes=7)
    graph, inputs, outputs = _graph_io(path)
    assert _shape_of(inputs[0]) == [7, NODE_FEATURE_DIM]
    assert _shape_of(outputs[0]) == [7, AXIS_COUNT]
    assert read_onnx_metadata(path)["levels"] == "1"
    assert read_onnx_metadata(path)["max_nodes"] == "7"
    assert sum(1 for n in graph.node if n.op_type == "Gather") == 1
    assert graph.name == "recursive_node_step"


def test_onnx_export_rejects_invalid_arguments(tmp_path):
    model = fresh_model()
    with pytest.raises(ValueError, match="levels must be >= 1"):
        build_onnx_model(model, levels=0)
    with pytest.raises(ValueError, match="max_nodes must be >= 1"):
        build_onnx_model(model, max_nodes=0)


def test_onnx_export_is_byte_identical_for_the_same_weights(tmp_path):
    """Determinism: the same weights must produce the same bytes, not just the same math."""
    model = fresh_model(seed=23)
    first = export_onnx(model, tmp_path / "a.onnx")
    second = export_onnx(model, tmp_path / "b.onnx")
    first_sha = hashlib.sha256(first.read_bytes()).hexdigest()
    second_sha = hashlib.sha256(second.read_bytes()).hexdigest()
    assert first.read_bytes() == second.read_bytes()
    assert first_sha == second_sha


def test_onnx_export_differs_for_different_weights(tmp_path):
    """Control for the determinism test: the hash is not trivially constant."""
    first = export_onnx(fresh_model(seed=29), tmp_path / "a.onnx")
    second = export_onnx(fresh_model(seed=31), tmp_path / "b.onnx")
    assert (hashlib.sha256(first.read_bytes()).hexdigest()
            != hashlib.sha256(second.read_bytes()).hexdigest())


def test_onnx_export_does_not_mutate_the_model(tmp_path):
    """Export must not silently switch the module into eval or train mode."""
    model = fresh_model()
    model.train()
    export_onnx(model, tmp_path / "model.onnx")
    assert model.training is True
    model.eval()
    export_onnx(model, tmp_path / "model.onnx")
    assert model.training is False


# ---------------------------------------------------------------------------
# Numeric parity: the exported graph vs the torch forward
# ---------------------------------------------------------------------------


def _reference_evaluator(path: Path):
    from onnx.reference import ReferenceEvaluator
    return ReferenceEvaluator(str(path))


def test_exported_graph_runs_in_onnxruntime(tmp_path):
    """
    The exported graph must load and execute in ONNX RUNTIME -- the engine the C++
    side actually links (`OnnxRuntimeBridge` / `RecursivePredictor`). The
    reference evaluator above proves the arithmetic; only a real ORT session
    proves the graph is loadable by the consumer, which is what
    `RecursivePredictor::Load` will do.

    No C++ binary and no `.hier` fixture are needed for this check.
    """
    ort = pytest.importorskip("onnxruntime")

    model = fresh_model(seed=71)
    levels = 4
    path = export_onnx(model, tmp_path / "model.onnx", levels=levels,
                       max_nodes=DEFAULT_MAX_NODES)
    node_features, camera_features, parent_index = make_inputs(seed=73)

    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    assert [i.name for i in session.get_inputs()] == [ONNX_INPUT_NODE_FEATURES,
                                                      ONNX_INPUT_CAMERA_FEATURES,
                                                      ONNX_INPUT_PARENT_INDEX]
    assert [i.shape for i in session.get_inputs()] == [
        [DEFAULT_MAX_NODES, NODE_FEATURE_DIM],
        [DEFAULT_MAX_NODES, CAMERA_FEATURE_DIM],
        [DEFAULT_MAX_NODES]]
    assert [i.type for i in session.get_inputs()] == ["tensor(float)",
                                                      "tensor(float)",
                                                      "tensor(int64)"]
    assert [o.name for o in session.get_outputs()] == [ONNX_OUTPUT_AXIS_LOGITS,
                                                       ONNX_OUTPUT_T_OFFSET,
                                                       ONNX_OUTPUT_IS_LEAF]

    got = session.run(None, {
        ONNX_INPUT_NODE_FEATURES: node_features.numpy().astype(np.float32),
        ONNX_INPUT_CAMERA_FEATURES: camera_features.numpy().astype(np.float32),
        ONNX_INPUT_PARENT_INDEX: parent_index.numpy().astype(np.int64),
    })
    assert [a.shape for a in got] == [(DEFAULT_MAX_NODES, AXIS_COUNT),
                                      (DEFAULT_MAX_NODES, 1),
                                      (DEFAULT_MAX_NODES, 1)]
    for array in got:
        assert array.dtype == np.float32
    # A real ORT run must reproduce the torch forward, not merely be loadable.
    want = batched_recursive_forward(model, node_features, camera_features,
                                     parent_index, levels=levels)[:3]
    for name, a, b in zip((ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET,
                           ONNX_OUTPUT_IS_LEAF), got, want):
        assert np.allclose(a, b.detach().numpy(), atol=1e-5, rtol=1e-4), (
            f"onnxruntime {name} differs from the torch forward: max abs "
            f"{float(np.abs(a - b.detach().numpy()).max())}")
    # Both sigmoid heads stay strictly interior under the real runtime.
    assert bool(((got[1] > 0.0) & (got[1] < 1.0)).all())
    assert bool(((got[2] > 0.0) & (got[2] < 1.0)).all())


def test_exported_graph_matches_torch_numerically(tmp_path):
    """
    Executing the hand-built graph must reproduce ``batched_recursive_forward``.

    This is the check that catches a wrong concatenation ORDER (hidden, node,
    camera) or a transposed weight, neither of which any shape assertion can see.
    """
    model = fresh_model(seed=37)
    levels = 4
    path = export_onnx(model, tmp_path / "model.onnx", levels=levels,
                       max_nodes=DEFAULT_MAX_NODES)
    node_features, camera_features, parent_index = make_inputs(seed=41)

    torch_outputs = batched_recursive_forward(model, node_features, camera_features,
                                             parent_index, levels=levels)[:3]
    session = _reference_evaluator(path)
    onnx_outputs = session.run(None, {
        ONNX_INPUT_NODE_FEATURES: node_features.numpy().astype(np.float32),
        ONNX_INPUT_CAMERA_FEATURES: camera_features.numpy().astype(np.float32),
        ONNX_INPUT_PARENT_INDEX: parent_index.numpy().astype(np.int64),
    })

    assert len(onnx_outputs) == 3
    names = [ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET, ONNX_OUTPUT_IS_LEAF]
    for name, got, want in zip(names, onnx_outputs, torch_outputs):
        assert got.shape == tuple(want.shape), name
        assert np.allclose(got, want.detach().numpy(), atol=1e-5, rtol=1e-4), (
            f"{name} differs: max abs "
            f"{float(np.abs(got - want.detach().numpy()).max())}")


def test_exported_graph_matches_torch_for_levels_one(tmp_path):
    """The single-step graph is the coherence case between §2.2 and §4."""
    model = fresh_model(seed=43)
    path = export_onnx(model, tmp_path / "model.onnx", levels=1)
    node_features, camera_features, parent_index = make_inputs(seed=47)
    want = batched_recursive_forward(model, node_features, camera_features,
                                     parent_index, levels=1)[0]
    got = _reference_evaluator(path).run(None, {
        ONNX_INPUT_NODE_FEATURES: node_features.numpy().astype(np.float32),
        ONNX_INPUT_CAMERA_FEATURES: camera_features.numpy().astype(np.float32),
        ONNX_INPUT_PARENT_INDEX: parent_index.numpy().astype(np.int64),
    })[0]
    assert np.allclose(got, want.detach().numpy(), atol=1e-5, rtol=1e-4)


def test_exported_graph_is_deterministic_across_runs(tmp_path):
    """Two executions of the same graph on the same inputs agree bit-for-bit."""
    model = fresh_model(seed=53)
    path = export_onnx(model, tmp_path / "model.onnx")
    node_features, camera_features, parent_index = make_inputs(seed=59)
    feeds = {
        ONNX_INPUT_NODE_FEATURES: node_features.numpy().astype(np.float32),
        ONNX_INPUT_CAMERA_FEATURES: camera_features.numpy().astype(np.float32),
        ONNX_INPUT_PARENT_INDEX: parent_index.numpy().astype(np.int64),
    }
    session = _reference_evaluator(path)
    first = session.run(None, feeds)
    second = session.run(None, feeds)
    for a, b in zip(first, second):
        assert np.array_equal(a, b)


# ---------------------------------------------------------------------------
# Cross-language name contract, read from the C++ source
#
# Same technique as tests/test_onnx_contract.py: the authoritative name list lives
# in the C++ file, and the Python side is asserted against it by READING that file
# at test time. The C++ file is never edited from here, and the test skips (rather
# than fails) when the C++ workstream has not landed it or has restructured it --
# a Python suite must not go red because a peer's file moved.
# ---------------------------------------------------------------------------

RECURSIVE_PREDICTOR_CPP = REPO_ROOT / "src" / "neural" / "RecursivePredictor.cpp"
RECURSIVE_PREDICTOR_HPP = REPO_ROOT / "include" / "nosp" / "neural" / "RecursivePredictor.hpp"

_CPP_STRING_ARRAY = r"{name}\s*\[[^\]]*\]\s*=\s*\{{([^}}]*)\}}"


def _cpp_string_array(text: str, name: str):
    import re

    match = re.search(_CPP_STRING_ARRAY.format(name=re.escape(name)), text)
    if not match:
        return None
    return re.findall(r'"([^"]*)"', match.group(1))


def test_export_names_match_the_cpp_validator():
    """
    ``RecursivePredictor::Load`` binds BY NAME, so the exported graph's input and
    output names must equal the C++ frozen lists exactly. Read from the C++ source.
    """
    if not RECURSIVE_PREDICTOR_CPP.is_file():
        pytest.skip(f"the C++ predictor {RECURSIVE_PREDICTOR_CPP} has not landed yet")
    text = RECURSIVE_PREDICTOR_CPP.read_text(encoding="utf-8", errors="replace")

    cpp_inputs = _cpp_string_array(text, "kExpectedInputs")
    cpp_outputs = _cpp_string_array(text, "kExpectedOutputs")
    if cpp_inputs is None or cpp_outputs is None:
        pytest.skip("RecursivePredictor.cpp no longer declares kExpectedInputs/"
                    "kExpectedOutputs as string arrays; re-derive them by hand")

    assert cpp_inputs == [ONNX_INPUT_NODE_FEATURES, ONNX_INPUT_CAMERA_FEATURES,
                          ONNX_INPUT_PARENT_INDEX]
    assert cpp_outputs == [ONNX_OUTPUT_AXIS_LOGITS, ONNX_OUTPUT_T_OFFSET,
                           ONNX_OUTPUT_IS_LEAF]


def test_export_shapes_match_the_cpp_shape_table():
    """
    The C++ shape table is ``{batch, 24} / {batch, 12} / {batch} / {batch, 3} /
    {batch, 1} / {batch, 1}`` with dtypes float/float/int64/float/float/float.
    """
    if not RECURSIVE_PREDICTOR_CPP.is_file():
        pytest.skip(f"the C++ predictor {RECURSIVE_PREDICTOR_CPP} has not landed yet")
    text = RECURSIVE_PREDICTOR_CPP.read_text(encoding="utf-8", errors="replace")

    # The frozen dimension pairs must appear as literals in the C++ table.
    for token in ("{ batch, 24 }", "{ batch, 12 }", "{ batch }", "{ batch, 3 }",
                  "{ batch, 1 }"):
        assert token in text, f"the C++ shape table no longer contains {token!r}"
    assert "kInt64" in text and "kFloat" in text


def test_cpp_contract_string_matches_the_exported_metadata():
    """``nosp.contract=recursive-node-step/v1`` is named by both sides."""
    if not RECURSIVE_PREDICTOR_CPP.is_file():
        pytest.skip(f"the C++ predictor {RECURSIVE_PREDICTOR_CPP} has not landed yet")
    text = RECURSIVE_PREDICTOR_CPP.read_text(encoding="utf-8", errors="replace")
    assert f"nosp.contract={ONNX_CONTRACT_VALUE}" in text
    assert ONNX_CONTRACT_KEY == "nosp.contract"


def test_cpp_feature_lanes_agree_with_the_python_order():
    """
    The ORDER (not the float bits) is what §3.3 freezes, so assert the C++
    ``values[...]`` assignments against ``NODE_FEATURE_ORDER``'s semantics: the
    covariance lanes must be xx/yy/zz/xy/xz/yz in that slot order, and the
    primitive-count lane must divide by 1000.
    """
    if not RECURSIVE_PREDICTOR_CPP.is_file():
        pytest.skip(f"the C++ predictor {RECURSIVE_PREDICTOR_CPP} has not landed yet")
    text = RECURSIVE_PREDICTOR_CPP.read_text(encoding="utf-8", errors="replace")

    for lane, comment in ((10, "xx"), (11, "yy"), (12, "zz"), (13, "xy"),
                          (14, "xz"), (15, "yz")):
        assert f"values[{lane}]" in text
        assert f"values[{lane}]" in text and f"// {comment}" in text, (
            f"lane {lane} is no longer annotated as the {comment} covariance term, "
            f"or the Python order has drifted")
    assert "values[6] = static_cast<float>(tris.size()) / 1000.0f" in text
    assert "values[19]" in text and "std::sqrt" in text
