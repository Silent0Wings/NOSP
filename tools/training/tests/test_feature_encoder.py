"""
Unit tests for Camera Pose Feature Encoder (tools/training/tests/test_feature_encoder.py)
"""

import math
import sys
from pathlib import Path
import numpy as np
import pytest

# Ensure tools/training is on import path
REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from feature_encoder import (
    BASE_FEATURE_DIM,
    FOURIER_BANDS,
    FOURIER_FEATURE_DIM,
    encode_pose_numpy,
)


def test_feature_dimensions():
    # Base feature vector (no fourier)
    feat_base = encode_pose_numpy(1.0, 2.0, 3.0, include_fourier=False)
    assert feat_base.shape == (BASE_FEATURE_DIM,)
    assert feat_base.shape[0] == 12

    # Fourier feature vector (4 bands)
    feat_fourier = encode_pose_numpy(1.0, 2.0, 3.0, include_fourier=True, fourier_bands=4)
    assert feat_fourier.shape == (FOURIER_FEATURE_DIM,)
    assert feat_fourier.shape[0] == 28


def test_cardinal_positions():
    R = 5.0
    # 1. On +X axis: eye = (5, 0, 0), target = (0, 0, 0)
    # u = (1, 0, 0), theta = atan2(0, 1) = 0, phi = asin(0) = 0
    f_x = encode_pose_numpy(R, 0.0, 0.0, bounding_radius=R, fov_degrees=90.0, include_fourier=False)
    assert f_x[0] == pytest.approx(1.0)   # p_hat_x
    assert f_x[1] == pytest.approx(0.0)   # p_hat_y
    assert f_x[2] == pytest.approx(0.0)   # p_hat_z
    assert f_x[3] == pytest.approx(1.0)   # u_x
    assert f_x[4] == pytest.approx(0.0)   # u_y
    assert f_x[5] == pytest.approx(0.0)   # u_z
    assert f_x[6] == pytest.approx(1.0)   # r / R
    assert f_x[7] == pytest.approx(0.0)   # sin(theta) = sin(0) = 0
    assert f_x[8] == pytest.approx(1.0)   # cos(theta) = cos(0) = 1
    assert f_x[9] == pytest.approx(0.0)   # sin(phi) = sin(0) = 0
    assert f_x[10] == pytest.approx(1.0)  # cos(phi) = cos(0) = 1
    assert f_x[11] == pytest.approx(math.pi / 2.0) # 90 deg = pi/2 rad

    # 2. On +Z axis: eye = (0, 0, 5)
    # u = (0, 0, 1), theta = atan2(1, 0) = pi/2, phi = 0
    f_z = encode_pose_numpy(0.0, 0.0, R, bounding_radius=R, include_fourier=False)
    assert f_z[3] == pytest.approx(0.0)
    assert f_z[4] == pytest.approx(0.0)
    assert f_z[5] == pytest.approx(1.0)
    assert f_z[7] == pytest.approx(1.0)   # sin(pi/2) = 1
    assert f_z[8] == pytest.approx(0.0, abs=1e-6) # cos(pi/2) = 0
    assert f_z[9] == pytest.approx(0.0)   # sin(phi) = 0
    assert f_z[10] == pytest.approx(1.0)  # cos(phi) = 1

    # 3. On +Y axis (North pole): eye = (0, 5, 0)
    # u = (0, 1, 0), phi = asin(1) = pi/2
    f_y = encode_pose_numpy(0.0, R, 0.0, bounding_radius=R, include_fourier=False)
    assert f_y[4] == pytest.approx(1.0)
    assert f_y[9] == pytest.approx(1.0)   # sin(pi/2) = 1
    assert f_y[10] == pytest.approx(0.0, abs=1e-6) # cos(pi/2) = 0


def test_batch_consistency():
    n = 20
    px = np.random.uniform(-10.0, 10.0, size=n)
    py = np.random.uniform(-10.0, 10.0, size=n)
    pz = np.random.uniform(-10.0, 10.0, size=n)
    fov = np.random.uniform(30.0, 90.0, size=n)

    batch_encoded = encode_pose_numpy(px, py, pz, fov_degrees=fov, include_fourier=True)
    assert batch_encoded.shape == (n, 28)

    for i in range(n):
        single_encoded = encode_pose_numpy(px[i], py[i], pz[i], fov_degrees=fov[i], include_fourier=True)
        assert np.allclose(batch_encoded[i], single_encoded, atol=1e-6)


def test_fourier_harmonics_identities():
    feat = encode_pose_numpy(3.0, 4.0, 5.0, include_fourier=True, fourier_bands=4)

    # For each frequency band k, sin^2 + cos^2 == 1
    for k in range(FOURIER_BANDS):
        idx = BASE_FEATURE_DIM + k * 4
        sin_t = feat[idx]
        cos_t = feat[idx + 1]
        sin_p = feat[idx + 2]
        cos_p = feat[idx + 3]

        assert (sin_t * sin_t + cos_t * cos_t) == pytest.approx(1.0, abs=1e-5)
        assert (sin_p * sin_p + cos_p * cos_p) == pytest.approx(1.0, abs=1e-5)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
