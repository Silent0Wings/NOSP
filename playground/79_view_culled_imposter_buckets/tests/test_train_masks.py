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
        "eval_every": 10,
        "patience_evals": 3,
        "threads": 1,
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


def test_make_weights_hard_flags_give_two_levels():
    visible = np.array([True, False, True, False])
    weights = TM.make_weights(visible, 8.0)
    assert weights.dtype == np.float32
    assert weights.tolist() == [8.0, 1.0, 8.0, 1.0]


def test_make_weights_accepts_numeric_flags():
    weights = TM.make_weights(np.array([1.0, 0.0, 0.0]), 3.0)
    assert weights.tolist() == [3.0, 1.0, 1.0]


def test_make_weights_is_continuous_on_soft_values():
    soft = np.linspace(0.0, 1.0, 101)
    weights = TM.make_weights(soft, 8.0)
    assert weights.dtype == np.float32
    assert weights[0] == 1.0
    assert weights[-1] == 8.0
    # Monotone, and no step larger than the full range (7) spread over 100 intervals.
    assert np.all(np.diff(weights) > 0.0)
    assert np.max(np.abs(np.diff(weights))) <= 7.0 / 100.0 + 1e-6
    # Values outside [0, 1] are clipped.
    assert TM.make_weights(np.array([-0.5, 1.5]), 8.0).tolist() == [1.0, 8.0]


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


@pytest.mark.parametrize("missing", ["ring_features", "ring_visible", "ring_weights"])
def test_train_visibility_raises_on_partial_ring(tmp_path, missing):
    # The ring check runs before torch is imported, so this test needs no torch.
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)
    ring = {"ring_features": x, "ring_visible": visible, "ring_weights": weights}
    del ring[missing]
    with pytest.raises(ValueError):
        TM.train_visibility(x, visible, weights, seed=1, cfg=_cfg(), out_dir=tmp_path, **ring)


def test_train_visibility_raises_on_ring_length_mismatch(tmp_path):
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)
    with pytest.raises(ValueError):
        TM.train_visibility(x, visible, weights, seed=1, cfg=_cfg(), out_dir=tmp_path,
                            ring_features=x, ring_visible=visible[:-1], ring_weights=weights)


def test_train_and_predict_agree_on_separable_data(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)

    result = TM.train_visibility(x, visible, weights, seed=7, cfg=_cfg(), out_dir=tmp_path)
    assert set(result) == {"onnx", "first_loss", "final_loss", "parameters", "best_step", "steps_run",
                           "ring_loss", "threads", "torch_version"}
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


def test_no_ring_reports_nan_loss_and_full_run(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)

    result = TM.train_visibility(x, visible, weights, seed=3, cfg=_cfg(), out_dir=tmp_path)
    assert np.isnan(result["ring_loss"])
    assert result["best_step"] == result["steps_run"] == 30
    assert result["threads"] == 1


def test_small_ring_gives_consistent_best_step_and_steps_run(tmp_path):
    torch = pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)

    result = TM.train_visibility(x, visible, weights, seed=5, cfg=_cfg(), out_dir=tmp_path,
                                 ring_features=x[::2], ring_visible=visible[::2],
                                 ring_weights=weights[::2])
    assert set(result) == {"onnx", "first_loss", "final_loss", "parameters", "best_step", "steps_run",
                           "ring_loss", "threads", "torch_version"}
    assert Path(result["onnx"]).is_file()
    assert 1 <= result["steps_run"] <= 30
    # Ring evaluations happen every 10 steps and at the last step, so both counts are evaluation steps.
    assert result["steps_run"] % 10 == 0
    assert result["best_step"] % 10 == 0
    assert 1 <= result["best_step"] <= result["steps_run"]
    assert np.isfinite(result["ring_loss"])
    assert result["threads"] == 1
    assert result["torch_version"] == torch.__version__


def test_early_stopping_stops_before_steps_when_ring_cannot_improve(tmp_path):
    pytest.importorskip("torch")
    pytest.importorskip("onnxruntime")
    x, visible = _separable_fixture()
    weights = TM.make_weights(visible, 8.0)
    # Random targets on the ring: the model fitted to the separable rows cannot keep lowering the ring loss.
    rng = np.random.default_rng(3)
    ring_x = rng.uniform(-1.0, 1.0, size=(40, 3)).astype(np.float32)
    ring_visible = rng.uniform(0.0, 1.0, size=40)
    ring_weights = TM.make_weights(ring_visible, 8.0)

    cfg = _cfg(steps=1000, eval_every=5, patience_evals=2)
    result = TM.train_visibility(x, visible, weights, seed=11, cfg=cfg, out_dir=tmp_path,
                                 ring_features=ring_x, ring_visible=ring_visible, ring_weights=ring_weights)
    assert result["steps_run"] < 1000
    assert result["steps_run"] % 5 == 0
    assert result["best_step"] <= result["steps_run"]
    assert np.isfinite(result["ring_loss"])
    assert Path(result["onnx"]).is_file()
