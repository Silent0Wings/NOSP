"""
Model 1 exporter numerical-parity gate (backlog `onnx-exporter-validator`,
sub-task `numerical-parity-check`: "divergence < 1e-5 on 100 test samples;
argmax-axis agreement must be 100 %"). Mirrors test_model2_export_parity.py.

The exporter under test is tools/training/train_model1.py, used through its own
entry point only:

    train_model1.export_model1_onnx(model, path, dynamic_batch=...)

exports under the 4-output contract (input "camera_pose" [batch, 7]; outputs
axis_logits [batch, 3], split_offset [batch, 1], view_depth_distance [batch, 1],
mode_logits [batch, 4]) at opset 17.

A tiny seeded Model1ResMLP is built in-process and exported to a tmp dir. For
100 seeded pose rows the test runs the torch wrapper (eval, no_grad) and the
exported graph under onnxruntime (CPUExecutionProvider) and asserts:

  1. max |torch - ORT| < 1e-5 on EVERY output;
  2. 100 % argmax agreement on the axis head (argmax over axis_logits).

Both the default dynamic-batch graph (one run over 100 rows) and the
static-batch-1 graph (100 single-row runs) are checked.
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

import onnx  # noqa: E402

import train_model1 as train_cli  # noqa: E402
from nosp_train.model1_architecture import Model1ResMLP  # noqa: E402

N_SAMPLES = 100
PARITY_TOL = 1e-5
SAMPLE_SEED = 20261028
INPUT_DIM = 7
AXIS_OUTPUT = "axis_logits"


def _build_seeded_model1() -> Model1ResMLP:
    torch.manual_seed(0)
    return Model1ResMLP(input_dim=INPUT_DIM, hidden_width=16, depth=1,
                        fourier_bands=2).eval()


def _export(model: Model1ResMLP, tmp_path: Path, dynamic_batch: bool) -> Path:
    out = tmp_path / ("model1_dynamic.onnx" if dynamic_batch
                      else "model1_static.onnx")
    path = train_cli.export_model1_onnx(model, out, dynamic_batch=dynamic_batch)
    assert Path(path).is_file(), "export did not write the ONNX file"
    return Path(path)


def _run_torch(model: Model1ResMLP, rows: np.ndarray) -> dict:
    wrapper = train_cli._ExportWrapper(model).eval()
    with torch.no_grad():
        outputs = wrapper(torch.from_numpy(rows))
    return dict(zip(train_cli.EXPORT_OUTPUT_NAMES,
                    (t.cpu().numpy() for t in outputs)))


def _session(onnx_path: Path):
    return ort.InferenceSession(str(onnx_path),
                                providers=["CPUExecutionProvider"])


def _run_ort(session, rows: np.ndarray) -> dict:
    input_name = session.get_inputs()[0].name
    names = [o.name for o in session.get_outputs()]
    results = session.run(names, {input_name: rows})
    return dict(zip(names, results))


def _assert_parity(torch_out: dict, ort_out: dict) -> None:
    assert set(ort_out) == set(train_cli.EXPORT_OUTPUT_NAMES)
    for name in train_cli.EXPORT_OUTPUT_NAMES:
        diff = float(np.max(np.abs(torch_out[name] - ort_out[name])))
        assert diff < PARITY_TOL, (
            f"'{name}' max abs diff {diff:.3e} >= {PARITY_TOL:.0e}")

    torch_cls = np.argmax(torch_out[AXIS_OUTPUT], axis=1)
    ort_cls = np.argmax(ort_out[AXIS_OUTPUT], axis=1)
    agree = int(np.sum(torch_cls == ort_cls))
    assert agree == len(torch_cls), (
        f"argmax agreement {agree}/{len(torch_cls)} on axis head")


def _sample_rows() -> np.ndarray:
    rng = np.random.default_rng(SAMPLE_SEED)
    return rng.standard_normal((N_SAMPLES, INPUT_DIM), dtype=np.float32)


def test_export_parity_100_samples_dynamic_batch(tmp_path: Path) -> None:
    model = _build_seeded_model1()
    onnx_path = _export(model, tmp_path, dynamic_batch=True)
    graph = onnx.load(str(onnx_path)).graph
    assert graph.input[0].type.tensor_type.shape.dim[0].dim_param, (
        "default export must carry a dynamic batch axis")

    rows = _sample_rows()
    torch_out = _run_torch(model, rows)
    ort_out = _run_ort(_session(onnx_path), rows)
    for name in train_cli.EXPORT_OUTPUT_NAMES:
        assert ort_out[name].shape[0] == N_SAMPLES
    _assert_parity(torch_out, ort_out)


def test_export_parity_100_samples_static_batch_1(tmp_path: Path) -> None:
    model = _build_seeded_model1()
    onnx_path = _export(model, tmp_path, dynamic_batch=False)
    graph = onnx.load(str(onnx_path)).graph
    assert not graph.input[0].type.tensor_type.shape.dim[0].dim_param, (
        "static export must not carry a dynamic batch axis")
    assert graph.input[0].type.tensor_type.shape.dim[0].dim_value == 1

    rows = _sample_rows()
    torch_out = _run_torch(model, rows)
    session = _session(onnx_path)
    # One query per run, as the runtime feeds a static batch of 1.
    per_row = [_run_ort(session, rows[i:i + 1]) for i in range(N_SAMPLES)]
    ort_out = {name: np.concatenate([r[name] for r in per_row], axis=0)
               for name in train_cli.EXPORT_OUTPUT_NAMES}
    _assert_parity(torch_out, ort_out)
