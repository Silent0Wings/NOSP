"""
Export metadata and graph-validation guard (backlog `onnx-exporter-validator`,
sub-tasks `model-metadata` and `graph-validation`).

  * Every Model 1 and Model 2 export carries `nosp.feature_contract_version`
    (onnx_provenance.FEATURE_CONTRACT_VERSION) and `nosp.build_git_commit`
    (`git rev-parse HEAD` at export time, or "unknown").
  * onnx_provenance.build_git_commit returns "unknown" when git fails.
  * onnx_validation.check_ops_supported rejects an op outside ALLOWED_OPS and
    names it; both real exports pass it.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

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
from onnx import helper, TensorProto  # noqa: E402

import onnx_provenance as prov  # noqa: E402
import onnx_validation  # noqa: E402
import train_model1 as train_cli  # noqa: E402
import export_model2_onnx as export_model2  # noqa: E402
from nosp_train.model1_architecture import Model1ResMLP  # noqa: E402

GIT_SHA_RE = re.compile(r"[0-9a-f]{40,64}|unknown")


def test_cpp_runtime_expects_the_stamped_contract_version():
    """OnnxRuntimeBridge refuses any other version, so the two constants must agree."""
    header = Path(__file__).resolve().parents[3] / "include" / "nosp" / "neural" / "OnnxRuntimeBridge.hpp"
    match = re.search(r'kFeatureContractVersion = "([^"]*)"', header.read_text(encoding="utf-8"))
    assert match is not None, "kFeatureContractVersion not found in OnnxRuntimeBridge.hpp"
    assert match.group(1) == prov.FEATURE_CONTRACT_VERSION


def _assert_identity(props: dict) -> None:
    assert props.get(prov.KEY_FEATURE_CONTRACT_VERSION) == prov.FEATURE_CONTRACT_VERSION
    assert prov.FEATURE_CONTRACT_VERSION == "1"
    commit = props.get(prov.KEY_BUILD_GIT_COMMIT)
    assert commit is not None, "build_git_commit key missing from export"
    assert GIT_SHA_RE.fullmatch(commit), f"not a git sha or 'unknown': {commit!r}"


def test_model1_export_stamps_identity_keys(tmp_path: Path) -> None:
    torch.manual_seed(0)
    model = Model1ResMLP(input_dim=7, hidden_width=16, depth=1,
                         fourier_bands=2).eval()
    path = train_cli.export_model1_onnx(model, tmp_path / "m1.onnx")
    props = prov.read_onnx_provenance(path)
    _assert_identity(props)
    # Identity is not a dataset binding: the model stays UNBOUND.
    assert not prov.is_bound(props)


def test_model2_export_stamps_identity_keys(tmp_path: Path) -> None:
    exporter = export_model2.Model2LUTExporter("unused.pt",
                                               str(tmp_path / "m2.onnx"))
    assert exporter.load_dummy(hidden_width=32, depth=2)
    assert exporter.export_to_onnx()
    _assert_identity(prov.read_onnx_provenance(exporter.output_path))


def test_build_git_commit_unknown_when_git_fails(monkeypatch) -> None:
    def _missing(*args, **kwargs):
        raise FileNotFoundError("git not installed")

    monkeypatch.setattr(prov.subprocess, "run", _missing)
    assert prov.build_git_commit() == "unknown"

    def _nonzero(*args, **kwargs):
        return subprocess.CompletedProcess(args, 128, stdout="",
                                           stderr="not a git repository")

    monkeypatch.setattr(prov.subprocess, "run", _nonzero)
    assert prov.build_git_commit() == "unknown"


def test_build_git_commit_rejects_non_hex_output(monkeypatch) -> None:
    def _garbage(args, **kwargs):
        return subprocess.CompletedProcess(args, 0, stdout="not-a-sha\n", stderr="")

    monkeypatch.setattr(prov.subprocess, "run", _garbage)
    assert prov.build_git_commit() == "unknown"


def _single_node_model(op_type: str) -> onnx.ModelProto:
    x = helper.make_tensor_value_info("x", TensorProto.FLOAT, [1, 2])
    y = helper.make_tensor_value_info("y", TensorProto.FLOAT, [1, 2])
    node = helper.make_node(op_type, ["x"], ["y"])
    graph = helper.make_graph([node], "single_op", [x], [y])
    return helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])


def test_check_ops_supported_rejects_unlisted_op() -> None:
    model = _single_node_model("Relu")
    with pytest.raises(ValueError, match="Relu"):
        onnx_validation.check_ops_supported(model)
    assert onnx_validation.op_inventory(model) == {"Relu": 1}


def test_check_ops_supported_accepts_listed_op() -> None:
    model = _single_node_model("Sigmoid")
    assert onnx_validation.check_ops_supported(model) == {"Sigmoid": 1}


def test_real_exports_pass_op_whitelist(tmp_path: Path) -> None:
    torch.manual_seed(0)
    model = Model1ResMLP(input_dim=7, hidden_width=16, depth=1,
                         fourier_bands=2).eval()
    m1 = train_cli.export_model1_onnx(model, tmp_path / "m1.onnx",
                                      dynamic_batch=False)
    assert set(onnx_validation.op_inventory(m1)) <= onnx_validation.ALLOWED_OPS
    exporter = export_model2.Model2LUTExporter("unused.pt",
                                               str(tmp_path / "m2.onnx"))
    assert exporter.load_dummy(hidden_width=32, depth=2)
    assert exporter.export_to_onnx()
    assert set(onnx_validation.op_inventory(exporter.output_path)) <= onnx_validation.ALLOWED_OPS
