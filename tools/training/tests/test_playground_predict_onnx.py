"""
Playground ONNX prediction stages (plan_playground_fake_data_purge.md Stage 1
Items 3 + 7, Stage 2 Item 3; agent_fake_data_program 2D.1).

`predict_onnx.predict` must run the DEPLOYED artifact, write CSV contract v1 with
the five fingerprint lines, and refuse models not bound to a dataset. The shared
stages must end INCOMPLETE (never ERROR, never a stand-in) when a dependency is
missing. The model here is a tiny deterministic export: this tests the plumbing,
not any result.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch
import torch.nn as nn

REPO = Path(__file__).resolve().parents[3]
SHARED = REPO / "playground" / "_shared"
TRAINING = REPO / "tools" / "training"
for p in (str(SHARED), str(TRAINING)):
    if p not in sys.path:
        sys.path.insert(0, p)

import predict_onnx as po  # noqa: E402
import stages as S  # noqa: E402
from onnx_provenance import (KEY_CHECKPOINT, KEY_DATASET, KEY_MESH,  # noqa: E402
                             KEY_SCENE_SOURCE, stamp_onnx)
from pipeline import Incomplete  # noqa: E402


class TinyHeads(nn.Module):
    def __init__(self):
        super().__init__()
        torch.manual_seed(7)
        self.trunk = nn.Linear(7, 8)
        self.axis = nn.Linear(8, 3)
        self.offset = nn.Linear(8, 1)

    def forward(self, x):
        h = torch.tanh(self.trunk(x))
        return self.axis(h), torch.sigmoid(self.offset(h))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture()
def bound_model(tmp_path: Path):
    dataset = tmp_path / "views.nospds"
    dataset.write_bytes(b"measured-dataset-stand-in-bytes-for-hashing-only")
    model = TinyHeads().eval()
    onnx_path = tmp_path / "tiny.onnx"
    torch.onnx.export(model, torch.zeros(1, 7), str(onnx_path), input_names=["pose"],
                      output_names=["axis_logits", "split_offset"],
                      dynamic_axes={"pose": {0: "b"}, "axis_logits": {0: "b"}, "split_offset": {0: "b"}},
                      dynamo=False)
    stamp_onnx(onnx_path, {KEY_DATASET: _sha(dataset), KEY_MESH: "", KEY_CHECKPOINT: "",
                           KEY_SCENE_SOURCE: "bunny"})
    return model, onnx_path, dataset


def _decode_axis(outputs, view_ids):
    axis = outputs["axis_logits"].argmax(axis=1)
    t = outputs["split_offset"][:, 0]
    return [(vid, 0, int(a), float(tt), 0.0, 0.0) for vid, a, tt in zip(view_ids, axis, t)]


def test_predict_runs_the_deployed_model_and_fingerprints_the_csv(bound_model, tmp_path):
    model, onnx_path, dataset = bound_model
    x = np.random.default_rng(3).standard_normal((12, 7)).astype(np.float32)
    view_ids = list(range(100, 112))
    prov = po.predict(onnx_path, {"pose": x}, view_ids, _decode_axis, mode="root",
                      out=tmp_path / "pred.csv", eval_dataset=dataset)

    lines = Path(prov.csv).read_text(encoding="utf-8").splitlines()
    assert lines[:5] == ["# nosp_predictions v1", "# mode=root",
                         f"# train_dataset_sha256={_sha(dataset)}",
                         f"# eval_dataset_sha256={_sha(dataset)}",
                         f"# model_sha256={_sha(onnx_path)}"]
    assert prov.rows == 12 and len(lines) == 17
    with torch.no_grad():
        ref_axis, ref_t = model(torch.from_numpy(x))
    for line, vid, a, t in zip(lines[5:], view_ids, ref_axis.argmax(1).tolist(), ref_t[:, 0].tolist()):
        cols = line.split(",")
        assert int(cols[0]) == vid and int(cols[1]) == 0 and int(cols[2]) == a
        assert abs(float(cols[3]) - t) < 1e-5


def test_unbound_model_is_refused(tmp_path):
    onnx_path = tmp_path / "unbound.onnx"
    torch.onnx.export(TinyHeads().eval(), torch.zeros(1, 7), str(onnx_path), input_names=["pose"],
                      dynamo=False)
    stamp_onnx(onnx_path, {KEY_DATASET: "", KEY_MESH: "", KEY_CHECKPOINT: "",
                           KEY_SCENE_SOURCE: "synthetic"})
    with pytest.raises(ValueError, match="not bound"):
        po.train_dataset_sha(onnx_path)


@pytest.mark.parametrize("rows,needle", [
    ([(1, 0, 2, 0.5, 0, 0), (1, 0, 1, 0.4, 0, 0)], "duplicate"),
    ([(1, 0, 2, 0.5, 0)], "needs 6"),
    ([(1, 0, 2, float("nan"), 0, 0)], "non-finite"),
])
def test_invalid_rows_are_refused(tmp_path, rows, needle):
    with pytest.raises(ValueError, match=needle):
        po.write_predictions_csv(tmp_path / "x.csv", "root", rows, onnx=tmp_path / "m.onnx",
                                 model_sha256="0" * 64, train_sha256="0" * 64, eval_sha256="0" * 64)


def _ctx(tmp_path, **out):
    return SimpleNamespace(out=out, stage_dir=tmp_path, p={}, metrics={})


def test_missing_evaluator_is_incomplete_not_error(tmp_path, monkeypatch):
    monkeypatch.setattr(S.fc, "BIN", tmp_path / "no_bin_here")
    stage = S.measured_eval(0.85, label_key="dataset")
    with pytest.raises(Incomplete, match="nosp_pred_eval.exe is not built"):
        stage.fn(_ctx(tmp_path, dataset="d", predictions={"interleaved": {"1": "p.csv"}}))


def test_no_exports_is_incomplete(tmp_path):
    stage = S.onnx_predictions("root", ["interleaved"], encode=lambda *a: None, decode=_decode_axis)
    with pytest.raises(Incomplete, match="no exported ONNX"):
        stage.fn(_ctx(tmp_path, dataset="d"))
