"""Unit test suite for ViewConditionedParameterPredictor Python pipeline."""

from __future__ import annotations

import math
import sys
from pathlib import Path
import tempfile
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import view_parameter_predictor as vpp

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False


def test_geometry_descriptors():
    # Elongated cluster along X
    pts = np.array([
        [-5.0, 0.1, 0.0],
        [-2.0, -0.1, 0.0],
        [0.0, 0.0, 0.0],
        [3.0, 0.1, 0.0],
        [5.0, -0.1, 0.0],
    ], dtype=np.float32)

    desc = vpp.compute_geometry_descriptors(pts)
    assert desc.primitive_count == 5
    assert abs(desc.centroid[1]) < 0.2
    assert desc.extents[0] > desc.extents[1]
    # Dominant PCA axis should be heavily aligned with X
    assert abs(desc.pca_axis[0]) > 0.95
    assert abs(np.linalg.norm(desc.pca_axis) - 1.0) < 1e-5


def test_feature_encoding_shape_and_range():
    cam_pos = np.array([0.0, 5.0, 10.0], dtype=np.float32)
    target = np.array([0.0, 0.0, 0.0], dtype=np.float32)
    up = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    fovy = 60.0

    pts = vpp.generate_diagonal_band_points(50)
    desc = vpp.compute_geometry_descriptors(pts)

    feat = vpp.encode_features(cam_pos, target, up, fovy, desc)
    assert feat.shape == (vpp.INPUT_FEATURE_DIM,)
    assert feat.dtype == np.float32

    # Verify camera direction is unit vector
    cam_dir = feat[3:6]
    assert abs(np.linalg.norm(cam_dir) - 1.0) < 1e-4

    # Verify harmonics
    sin_t, cos_t = feat[11], feat[12]
    assert abs(sin_t ** 2 + cos_t ** 2 - 1.0) < 1e-4


@pytest.mark.skipif(not TORCH_AVAILABLE, reason="PyTorch not available")
def test_model_forward_shapes():
    model = vpp.ViewConditionedParameterMLP()
    model.eval()

    batch_size = 4
    x = torch.randn(batch_size, vpp.INPUT_FEATURE_DIM)
    with torch.no_grad():
        n, d, p = model(x)

    assert n.shape == (batch_size, 3)
    assert d.shape == (batch_size, 1)
    assert p.shape == (batch_size, 1)

    # Unit normals
    norms = torch.norm(n, dim=-1)
    assert torch.allclose(norms, torch.ones_like(norms), atol=1e-4)

    # Offsets and split probs in (0, 1)
    assert (d >= 0.0).all() and (d <= 1.0).all()
    assert (p >= 0.0).all() and (p <= 1.0).all()


@pytest.mark.skipif(not TORCH_AVAILABLE, reason="PyTorch not available")
def test_sign_symmetric_loss():
    loss_fn = vpp.SignSymmetricNormalLoss()

    n = torch.tensor([[0.0, 1.0, 0.0]], dtype=torch.float32)
    n_same = torch.tensor([[0.0, 1.0, 0.0]], dtype=torch.float32)
    n_opp = torch.tensor([[0.0, -1.0, 0.0]], dtype=torch.float32)
    n_orth = torch.tensor([[1.0, 0.0, 0.0]], dtype=torch.float32)

    l_same = loss_fn(n, n_same).item()
    l_opp = loss_fn(n, n_opp).item()
    l_orth = loss_fn(n, n_orth).item()

    assert abs(l_same - 0.0) < 1e-5
    assert abs(l_opp - 0.0) < 1e-5
    assert abs(l_orth - 1.0) < 1e-5


@pytest.mark.skipif(not TORCH_AVAILABLE, reason="PyTorch not available")
def test_view_smoothness_loss():
    smooth_fn = vpp.ViewSmoothnessLoss()

    # Identical views along trajectory
    normals = torch.tensor([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    offsets = torch.tensor([[0.5], [0.5], [0.5]])
    loss_zero = smooth_fn(normals, offsets).item()
    assert abs(loss_zero - 0.0) < 1e-5

    # Changing views
    normals_jitter = torch.tensor([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    offsets_jitter = torch.tensor([[0.2], [0.8], [0.3]])
    loss_pos = smooth_fn(normals_jitter, offsets_jitter).item()
    assert loss_pos > 0.5


@pytest.mark.skipif(not TORCH_AVAILABLE, reason="PyTorch not available")
def test_train_and_onnx_export():
    pts = vpp.generate_diagonal_band_points(100, seed=123)
    ds = vpp.create_dataset_from_orbit(pts, num_views=16)

    model, summary = vpp.train_proposal_model(ds, epochs=3, batch_size=8)
    assert summary["final_val_loss"] is not None

    with tempfile.TemporaryDirectory() as tmpdir:
        onnx_file = Path(tmpdir) / "test_model.onnx"
        vpp.export_to_onnx(model, onnx_file)
        assert onnx_file.is_file()
        assert onnx_file.stat().st_size > 1000


def test_five_baseline_benchmark():
    pts = vpp.generate_diagonal_band_points(150, seed=456)
    bench = vpp.run_five_baseline_benchmark(pts, model=None, num_test_views=8)

    assert bench["mean_cost_aa_sah"] > 0
    assert bench["mean_cost_median"] > 0
    assert bench["mean_cost_pca"] > 0
    assert bench["mean_cost_oracle"] > 0
    assert bench["mean_cost_nosp"] > 0
    # Oracle is best or tied with all
    assert bench["mean_cost_oracle"] <= bench["mean_cost_aa_sah"] + 1e-3
