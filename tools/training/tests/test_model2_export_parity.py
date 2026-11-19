"""
Model 2 exporter numerical-parity gate (backlog `onnx-exporter-validator`,
sub-task `numerical-parity-check`: "divergence < 1e-5 on 100 test samples;
argmax-axis agreement must be 100 %").

The exporter under test is tools/training/export_model2_onnx.py, used through
its own entry points only:

    Model2LUTExporter.load_dummy()        seeded Model2LUT (same class/factory
                                          the --dummy CLI path uses)
    Model2LUTExporter.export_to_onnx()    the exporter's export (input
                                          "camera_pose" [batch, 28], outputs
                                          "axis_offset" [batch, 4] and
                                          "view_depth_distance" [batch, 1],
                                          opset OPSET_VERSION = 17, dynamic
                                          batch axis by default)

For 100 seeded input rows the test runs the torch module (eval, no_grad) and the
exported graph under onnxruntime (CPUExecutionProvider) and asserts:

  1. max |torch - ORT| < 1e-5 on EVERY output (both contract outputs);
  2. 100 % argmax agreement on the classification output: argmax over the three
     axis columns axis_offset[:, 0:3] (axis_x, axis_y, axis_z); the depth output
     is a regression head and has no argmax.

Opset and baked normalisation are NOT changed here: the exporter pins
opset 17 and takes pre-encoded Fourier features (28 inputs). Both are open
backlog items (`torch-onnx-export`, `bake-normalization`) and are reported, not
asserted, by this file.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
ort = pytest.importorskip("onnxruntime")

TRAINING_DIR = Path(__file__).resolve().parents[1]  # tools/training
REPO_ROOT = Path(__file__).resolve().parents[3]
for _root in (TRAINING_DIR, REPO_ROOT):
    if str(_root) not in sys.path:
        sys.path.insert(0, str(_root))

import export_model2_onnx as export_model2  # noqa: E402

N_SAMPLES = 100
PARITY_TOL = 1e-5
SAMPLE_SEED = 20261028
HIDDEN_WIDTH = 32   # small seeded Model 2; the exporter seeds weights itself
DEPTH = 2
AXIS_CLASS_COLUMNS = slice(0, 3)  # axis_x, axis_y, axis_z


def _export_seeded_model2(tmp_path: Path) -> tuple:
    """Build the seeded reference Model 2 and export it with the exporter's own
    `export_to_onnx`. Returns (torch_model, onnx_path)."""
    out = tmp_path / "model2_parity.onnx"
    exporter = export_model2.Model2LUTExporter("unused.pt", str(out))
    assert exporter.load_dummy(hidden_width=HIDDEN_WIDTH, depth=DEPTH)
    is_valid, error = exporter.validate_model_signature()
    assert is_valid, error
    assert exporter.export_to_onnx(), "exporter rejected its own graph"
    assert out.is_file(), "export did not write the ONNX file"
    return exporter.model, out


def _run_torch(model, rows: np.ndarray) -> tuple:
    with torch.no_grad():
        axis, depth = model(torch.from_numpy(rows))
    return axis.cpu().numpy(), depth.cpu().numpy()


def _run_ort(onnx_path: Path, rows: np.ndarray) -> dict:
    session = ort.InferenceSession(
        str(onnx_path),
        providers=["CPUExecutionProvider"],
    )
    input_name = session.get_inputs()[0].name
    names = [o.name for o in session.get_outputs()]
    results = session.run(names, {input_name: rows})
    return dict(zip(names, results))


def test_export_parity_100_samples(tmp_path: Path) -> None:
    model, onnx_path = _export_seeded_model2(tmp_path)

    rng = np.random.default_rng(SAMPLE_SEED)
    rows = rng.standard_normal(
        (N_SAMPLES, export_model2.INPUT_FEATURE_DIM), dtype=np.float32)

    torch_axis, torch_depth = _run_torch(model, rows)
    ort_out = _run_ort(onnx_path, rows)

    # The graph must expose exactly the two contract outputs.
    assert set(ort_out) == {export_model2.OUTPUT_NAME,
                            export_model2.DEPTH_OUTPUT_NAME}

    ort_axis = ort_out[export_model2.OUTPUT_NAME]
    ort_depth = ort_out[export_model2.DEPTH_OUTPUT_NAME]
    assert ort_axis.shape == (N_SAMPLES, export_model2.OUTPUT_DIM)
    assert ort_depth.shape == (N_SAMPLES, export_model2.DEPTH_OUTPUT_DIM)

    # 1. Numerical parity on every output.
    axis_diff = float(np.max(np.abs(torch_axis - ort_axis)))
    depth_diff = float(np.max(np.abs(torch_depth - ort_depth)))
    assert axis_diff < PARITY_TOL, (
        f"'{export_model2.OUTPUT_NAME}' max abs diff {axis_diff:.3e} "
        f">= {PARITY_TOL:.0e}")
    assert depth_diff < PARITY_TOL, (
        f"'{export_model2.DEPTH_OUTPUT_NAME}' max abs diff {depth_diff:.3e} "
        f">= {PARITY_TOL:.0e}")

    # 2. 100 % argmax agreement on the classification (axis) output.
    torch_cls = np.argmax(torch_axis[:, AXIS_CLASS_COLUMNS], axis=1)
    ort_cls = np.argmax(ort_axis[:, AXIS_CLASS_COLUMNS], axis=1)
    agree = int(np.sum(torch_cls == ort_cls))
    assert agree == N_SAMPLES, (
        f"argmax agreement {agree}/{N_SAMPLES} on axis classification output")
