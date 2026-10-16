"""
Unit & Integration Tests for Model 2 Learned LUT
(tools/training/tests/test_model2_learned_lut.py)
"""

from __future__ import annotations

import sys
from pathlib import Path
import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")
pytest.importorskip("onnxruntime")

TRAINING_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = Path(__file__).resolve().parents[3]
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

import model2_learned_lut as m2
import export_model2_onnx as export_m2


def test_model2_architecture_contract():
    model = m2.Model2LearnedLUT(in_dim=28, hidden_width=64, depth=2)
    batch_size = 8
    dummy_pose = torch.randn(batch_size, 28, dtype=torch.float32)

    axis_offset, view_depth = model(dummy_pose)

    assert axis_offset.shape == (batch_size, 4)
    assert view_depth.shape == (batch_size, 1)

    # Check softmax sum along axis probabilities
    axis_probs = axis_offset[:, :3]
    prob_sums = axis_probs.sum(dim=1)
    np.testing.assert_allclose(prob_sums.detach().numpy(), np.ones(batch_size), atol=1e-5)

    # Check offset bounded in [0, 1]
    offsets = axis_offset[:, 3].detach().numpy()
    assert np.all(offsets >= 0.0) and np.all(offsets <= 1.0)

    # Check view depth bounded in [0.05, 0.95]
    depths = view_depth[:, 0].detach().numpy()
    assert np.all(depths >= m2.VIEW_DEPTH_T_MIN) and np.all(depths <= m2.VIEW_DEPTH_T_MAX)


def test_synthetic_trajectory_generation():
    num_views = 32
    traj = m2.generate_synthetic_trajectory(num_views=num_views, radius=2.5, seed=42)

    assert traj["num_views"] == num_views
    assert traj["radius"] == 2.5
    assert traj["positions"].shape == (num_views, 3)
    assert traj["features"].shape == (num_views, 28)
    assert traj["best_axis"].shape == (num_views,)
    assert traj["best_t"].shape == (num_views,)
    assert traj["candidate_costs"].shape == (num_views, 153)
    assert traj["best_costs"].shape == (num_views,)


def test_exact_memorization_training_and_verification():
    num_views = 24
    traj = m2.generate_synthetic_trajectory(num_views=num_views, seed=123)

    model = m2.Model2LearnedLUT(in_dim=28, hidden_width=64, depth=2)

    train_res = m2.train_memorized_lut(
        model,
        traj["features"],
        traj["best_axis"],
        traj["best_t"],
        traj["best_depth"],
        epochs=150,
        lr=3e-3,
        verbose=False,
    )

    verify_res = m2.verify_lut_memorization(
        model,
        traj["features"],
        traj["best_axis"],
        traj["best_t"],
        traj["best_depth"],
    )

    assert verify_res["axis_accuracy"] >= m2.MEMORIZATION_ACCURACY_THRESHOLD
    assert verify_res["offset_mae"] <= m2.MEMORIZATION_OFFSET_MAE_THRESHOLD
    assert verify_res["misclassifications"] == 0
    assert verify_res["passed"] is True


def test_off_trajectory_probe_fallback_gates():
    num_views = 20
    traj = m2.generate_synthetic_trajectory(num_views=num_views, seed=99)
    model = m2.Model2LearnedLUT(in_dim=28, hidden_width=64, depth=2)

    # Train model to memorize trajectory
    m2.train_memorized_lut(
        model,
        traj["features"],
        traj["best_axis"],
        traj["best_t"],
        traj["best_depth"],
        epochs=100,
        lr=3e-3,
    )

    probe_res = m2.probe_off_trajectory(model, traj, num_steps=10)

    assert "radial_sweep" in probe_res
    assert "angular_sweep" in probe_res
    assert probe_res["probe_passed"] is True

    # At zero perturbation, fallback should NOT trigger
    assert probe_res["radial_sweep"][0]["fallback_required"] is False
    assert probe_res["angular_sweep"][0]["fallback_required"] is False

    # At high radial perturbation (Delta d > 0.25R), spatial fallback MUST trigger
    assert probe_res["radial_sweep"][-1]["spatial_gate_triggered"] is True
    assert probe_res["radial_sweep"][-1]["fallback_required"] is True

    # At high angular perturbation (Delta theta > 15 deg), angular fallback MUST trigger
    assert probe_res["angular_sweep"][-1]["angular_gate_triggered"] is True
    assert probe_res["angular_sweep"][-1]["fallback_required"] is True


def test_size_budget(tmp_path):
    model = m2.Model2LearnedLUT(in_dim=28, hidden_width=64, depth=2)
    onnx_file = tmp_path / "model2_budget_test.onnx"

    budget = m2.measure_size_and_latency_budget(model, onnx_path=onnx_file, num_runs=10)

    # File size must be under 2 MB (deterministic: stays in the correctness suite)
    assert budget["file_size_bytes"] < m2.MAX_ONNX_SIZE_BYTES
    assert budget["passed_size_budget"] is True
    assert budget["file_size_mb"] < 0.2  # Expected ~0.05 MB


@pytest.mark.perf
def test_latency_budget(tmp_path):
    # Wall-clock budget: runs only with --perf (conftest.py). Measured 2026-10-16 on
    # AC power: mean 0.0255 ms against the 0.02 ms target (owner decision: keep the
    # target, move the assert out of the correctness suite).
    model = m2.Model2LearnedLUT(in_dim=28, hidden_width=64, depth=2)
    onnx_file = tmp_path / "model2_budget_test.onnx"

    budget = m2.measure_size_and_latency_budget(model, onnx_path=onnx_file, num_runs=500)

    # CPU inference latency target < 0.02 ms (20 us)
    assert budget["mean_latency_ms"] < m2.MAX_LATENCY_MS
    assert budget["passed_latency_budget"] is True
    assert budget["passed"] is True


def test_export_model2_onnx_roundtrip(tmp_path):
    num_views = 20
    traj = m2.generate_synthetic_trajectory(num_views=num_views, seed=55)
    model = m2.Model2LearnedLUT(in_dim=28, hidden_width=64, depth=2)

    m2.train_memorized_lut(
        model,
        traj["features"],
        traj["best_axis"],
        traj["best_t"],
        traj["best_depth"],
        epochs=80,
    )

    ckpt_path = tmp_path / "lut_model.pt"
    torch.save({"model_state_dict": model.state_dict()}, ckpt_path)

    onnx_out = tmp_path / "exported_lut.onnx"
    exporter = export_m2.Model2LUTExporter(str(ckpt_path), str(onnx_out))
    assert exporter.load_model() is True
    is_valid, err = exporter.validate_model_signature()
    assert is_valid is True, err
    assert exporter.export_to_onnx() is True

    # Validate exported ONNX file
    assert onnx_out.is_file()
    assert exporter.validate_onnx_graph(str(onnx_out)) is True
    assert exporter.test_onnx_inference(str(onnx_out), batches=(1, 2)) is True
