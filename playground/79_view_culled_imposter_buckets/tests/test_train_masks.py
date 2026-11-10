"""Unit tests for scripts/train_masks.py (idea 79).

Every array in this file is a test fixture built inline from fixed numbers. The tests need no binaries, no
data files and no mesh. The torch and onnxruntime tests skip when those packages are missing.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import train_masks as TM  # noqa: E402


def _cfg(**overrides):
    cfg = {
        "hidden": 8,
        "blocks": 1,
        "steps": 30,
        "batch": 16,
        "learning_rate": 0.01,
        "weight_decay": 0.0,
        "false_removal_weight": 8.0,
    }
    cfg.update(overrides)
    return cfg


def _separable_fixture():
    """40 rows, 3 features. The visible label is the sign of feature 0, so the data is separable."""
    n = 40
    x = np.zeros((n, 3), dtype=np.float32)
    x[:, 0] = np.linspace(-1.0, 1.0, n)
    x[:, 1] = 0.5 * np.linspace(1.0, -1.0, n)
    x[:, 2] = 0.25
    visible = x[:, 0] > 0.0
    return x, visible


def test_make_weights_marks_visible_rows_only():
    visible = np.array([True, False, True, False])
    weights = TM.make_weights(visible, 8.0)
    assert weights.dtype == np.float32
    assert weights.tolist() == [8.0, 1.0, 8.0, 1.0]


def test_make_weights_accepts_numeric_flags():
    weights = TM.make_weights(np.array([1.0, 0.0, 0.0]), 3.0)
    assert weights.tolist() == [3.0, 1.0, 1.0]


def test_train_visibility_raises_on_empty_input(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    features = np.zeros((0, 3), dtype=np.float32)
    visible = np.zeros(0, dtype=bool)
    weights = np.zeros(0, dtype=np.float32)
    with pytest.raises(ValueError):
        TM.train_visibility(features, visible, weights, seed=1, cfg=_cfg(), out_dir=tmp_path)


def test_train_visibility_raises_on_length_mismatch(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)
    with pytest.raises(ValueError):
        TM.train_visibility(x, visible[:-1], weights, seed=1, cfg=_cfg(), out_dir=tmp_path)


def test_train_and_predict_agree_on_separable_data(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)

    result = TM.train_visibility(x, visible, weights, seed=7, cfg=_cfg(), out_dir=tmp_path)
    assert set(result) == {"onnx", "first_loss", "final_loss", "parameters"}
    assert Path(result["onnx"]).name == "visibility_seed7.onnx"
    assert Path(result["onnx"]).is_file()
    assert result["parameters"] > 0
    assert result["final_loss"] < result["first_loss"]

    prob = TM.predict_visible(result["onnx"], x)
    assert prob.dtype == np.float32
    assert prob.shape == (len(x),)
    assert np.all(prob >= 0.0) and np.all(prob <= 1.0)
    assert prob[visible].mean() > prob[~visible].mean()

    # Same rows in reverse order give the same values in reverse order: output follows input order.
    reversed_prob = TM.predict_visible(result["onnx"], x[::-1])
    assert np.allclose(prob, reversed_prob[::-1], atol=1e-6)

    # Batch size does not change the values.
    small_batches = TM.predict_visible(result["onnx"], x, batch=7)
    assert np.allclose(prob, small_batches, atol=1e-6)
