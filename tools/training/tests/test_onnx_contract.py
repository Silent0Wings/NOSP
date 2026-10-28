"""
ONNX export-contract guard (tools/training/tests/test_onnx_contract.py).

Backlog `consolidate-loss-and-architecture-duplication`, sub-tasks
`onnx-contract-guard` and `export-input-name-reconciliation`: pin the exported
ONNX graph names so the Python-side consolidation cannot silently change the
C++ bridge contract. Every property here fails SILENTLY at runtime if it
breaks — the C++ bridge binds outputs BY NAME and discards what it does not
know, so a renamed output would otherwise just go missing.

Frozen contracts pinned here:

  * Model 1 export (through tools/training/train_model1.py's export path,
    `export_model1_onnx`): exactly one input and EXACTLY the outputs
    {axis_logits, split_offset, view_depth_distance, mode_logits} in export
    order, with axis_logits [B, 3] and mode_logits [B, 4].
  * Model 2 export (the READ-ONLY `--dummy` CLI flow of
    tools/training/export_model2_onnx.py, invoked into a tmp path; that module
    is never edited): exactly one input and EXACTLY the outputs
    {axis_offset, view_depth_distance}.
  * Both graphs take the input name `camera_pose` — the name the C++ bridge
    binds (`export-input-name-reconciliation`: the Model 1 export was realigned
    from the old `pose_features` name to match Model 2's graph and the bridge).
  * Cross-check against the C++ frozen lists `kModel1OutputNames` /
    `kModel2OutputNames` in include/nosp/neural/OnnxRuntimeBridge.hpp and the
    bridge's expected input name, READ from those files at test time. The C++
    files are never edited from here (they belong to the C++ workstream).
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

TESTS_DIR = Path(__file__).resolve().parent
TRAINING_DIR = TESTS_DIR.parent
REPO_ROOT = TRAINING_DIR.parent.parent
for _p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")

import onnx  # noqa: E402

import train_model1 as train_cli  # noqa: E402
from nosp_train.model1_architecture import Model1ResMLP  # noqa: E402

# The frozen Python-side export contract (mirrors the C++ bridge expectations).
MODEL1_OUTPUT_NAMES = ["axis_logits", "split_offset", "view_depth_distance",
                       "mode_logits"]
MODEL2_OUTPUT_NAMES = ["axis_offset", "view_depth_distance"]
CANONICAL_INPUT_NAME = "camera_pose"

ONNX_BRIDGE_HEADER = REPO_ROOT / "include" / "nosp" / "neural" / "OnnxRuntimeBridge.hpp"
ONNX_BRIDGE_IMPL = REPO_ROOT / "src" / "neural" / "OnnxRuntimeBridge.cpp"
DYNAMIC_CONTROLLER = REPO_ROOT / "src" / "neural" / "DynamicPartitionController.cpp"
MODEL2_EXPORTER = TRAINING_DIR / "export_model2_onnx.py"


def _graph_io(path: Path):
    """(graph, runtime input names, output names) with initializers filtered."""
    graph = onnx.load(str(path)).graph
    initializer_names = {i.name for i in graph.initializer}
    inputs = [i.name for i in graph.input if i.name not in initializer_names]
    outputs = [o.name for o in graph.output]
    return graph, inputs, outputs


def _export_model1(tmp_path: Path) -> Path:
    torch.manual_seed(0)
    model = Model1ResMLP(input_dim=7, hidden_width=16, depth=1,
                         fourier_bands=2).eval()
    return train_cli.export_model1_onnx(model, tmp_path / "model1_contract.onnx")


def _export_model2_dummy(tmp_path: Path) -> Path:
    """The documented `--dummy` CLI flow of export_model2_onnx.py (read-only)."""
    out = tmp_path / "model2_contract.onnx"
    proc = subprocess.run(
        [sys.executable, str(MODEL2_EXPORTER), "--dummy", "unused.pt", str(out)],
        capture_output=True, text=True, cwd=str(REPO_ROOT))
    assert proc.returncode == 0, proc.stderr
    return out


# ---------------------------------------------------------------------------
# 1. Model 1 export: exactly the four contract outputs + the canonical input
# ---------------------------------------------------------------------------

def test_model1_export_pins_input_and_output_names(tmp_path):
    path = _export_model1(tmp_path)
    _graph, inputs, outputs = _graph_io(path)

    # The constants themselves must not drift from the frozen contract.
    assert list(train_cli.EXPORT_OUTPUT_NAMES) == MODEL1_OUTPUT_NAMES
    assert train_cli.EXPORT_INPUT_NAME == CANONICAL_INPUT_NAME

    # EXACTLY the contract outputs, in export order: adding, dropping or
    # renaming any name fails here.
    assert outputs == MODEL1_OUTPUT_NAMES
    assert set(outputs) == {"axis_logits", "split_offset", "view_depth_distance",
                            "mode_logits"}
    assert inputs == [CANONICAL_INPUT_NAME]


def test_model1_export_strips_invocation_dependent_node_metadata(tmp_path):
    """Node `namespace` / `pkg.torch.*` metadata carries the exporting module
    path, so it must not survive into the file: identical weights exported as
    a script or as an import would otherwise hash differently."""
    path = _export_model1(tmp_path)
    graph = onnx.load(str(path)).graph
    assert len(graph.node) > 0
    for node in graph.node:
        keys = {entry.key for entry in node.metadata_props}
        assert "namespace" not in keys, node.name
        assert not any(k.startswith("pkg.torch.") for k in keys), node.name


def test_model1_export_pins_output_widths(tmp_path):
    onnx_mod = pytest.importorskip("onnx")
    graph, _inputs, outputs = _graph_io(_export_model1(tmp_path))
    assert outputs == MODEL1_OUTPUT_NAMES
    by_name = {o.name: o for o in graph.output}
    for name in MODEL1_OUTPUT_NAMES:
        assert by_name[name].type.tensor_type.elem_type == onnx_mod.TensorProto.FLOAT
        assert len(by_name[name].type.tensor_type.shape.dim) == 2
    assert by_name["axis_logits"].type.tensor_type.shape.dim[1].dim_value == 3
    assert by_name["mode_logits"].type.tensor_type.shape.dim[1].dim_value == 4
    assert by_name["split_offset"].type.tensor_type.shape.dim[1].dim_value == 1
    assert (by_name["view_depth_distance"].type.tensor_type.shape.dim[1].dim_value
            == 1)


def test_model1_export_runtime_names_and_batched_shapes(tmp_path):
    ort = pytest.importorskip("onnxruntime")
    path = _export_model1(tmp_path)
    sess = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    assert [i.name for i in sess.get_inputs()] == [CANONICAL_INPUT_NAME]
    assert [o.name for o in sess.get_outputs()] == MODEL1_OUTPUT_NAMES

    outputs = sess.run(None, {
        CANONICAL_INPUT_NAME: np.random.default_rng(0).normal(
            size=(2, 7)).astype(np.float32)})
    by_name = dict(zip([o.name for o in sess.get_outputs()], outputs))
    assert by_name["axis_logits"].shape == (2, 3)
    assert by_name["split_offset"].shape == (2, 1)
    assert by_name["view_depth_distance"].shape == (2, 1)
    assert by_name["mode_logits"].shape == (2, 4)


# ---------------------------------------------------------------------------
# 2. Model 2 export: the --dummy CLI flow pins its two-output contract
# ---------------------------------------------------------------------------

def test_model2_dummy_cli_export_pins_input_and_output_names(tmp_path):
    path = _export_model2_dummy(tmp_path)
    _graph, inputs, outputs = _graph_io(path)
    assert outputs == MODEL2_OUTPUT_NAMES
    assert set(outputs) == {"axis_offset", "view_depth_distance"}
    assert inputs == [CANONICAL_INPUT_NAME]


# ---------------------------------------------------------------------------
# 3. Cross-check against the C++ frozen lists (read-only)
# ---------------------------------------------------------------------------

def _parse_cpp_output_names(text: str, symbol: str):
    """The string literals of `inline constexpr const char* <symbol>[] = {...};`."""
    match = re.search(re.escape(symbol) + r"\s*\[\s*\]\s*=\s*\{(.*?)\};", text, re.S)
    assert match is not None, f"{symbol} not found in the C++ bridge header"
    return re.findall(r'"([^"]+)"', match.group(1))


def test_cpp_frozen_output_lists_agree_with_the_python_contract():
    header = ONNX_BRIDGE_HEADER.read_text(encoding="utf-8")
    cpp_model1 = _parse_cpp_output_names(header, "kModel1OutputNames")
    cpp_model2 = _parse_cpp_output_names(header, "kModel2OutputNames")

    # Model 2: the C++ list and the exported graph must be the same set.
    assert cpp_model2 == MODEL2_OUTPUT_NAMES

    # Model 1: the C++ list is the export contract minus the coordinated
    # `mode_logits` append (the bridge discards outputs it does not consume
    # until its decoder reads the new head, and the C++ list is extended by the
    # C++ workstream). Either state passes; any rename, reorder or width drift
    # — in the header OR in the Python export — fails here.
    assert cpp_model1 in (MODEL1_OUTPUT_NAMES, MODEL1_OUTPUT_NAMES[:-1]), (
        f"C++ kModel1OutputNames {cpp_model1} disagrees with the Python export "
        f"contract {MODEL1_OUTPUT_NAMES}")


def test_cpp_bridge_binds_the_camera_pose_input_name():
    # The C++ side owns the input-name expectation: it must be the canonical
    # `camera_pose` the Python export writes, and the retired `pose_features`
    # name must not survive anywhere in the bridge or its consumers.
    for rel_path in (ONNX_BRIDGE_HEADER, ONNX_BRIDGE_IMPL, DYNAMIC_CONTROLLER):
        text = rel_path.read_text(encoding="utf-8")
        assert "pose_features" not in text, (
            f"{rel_path.name} still references the retired 'pose_features' input name")
    assert '"camera_pose"' in ONNX_BRIDGE_IMPL.read_text(encoding="utf-8")
    assert '"camera_pose"' in DYNAMIC_CONTROLLER.read_text(encoding="utf-8")


def test_both_exports_share_the_canonical_input_name(tmp_path):
    """One input name across both models: the bridge binds it identically."""
    for path in (_export_model1(tmp_path), _export_model2_dummy(tmp_path)):
        _graph, inputs, _outputs = _graph_io(path)
        assert inputs == [CANONICAL_INPUT_NAME], path.name
