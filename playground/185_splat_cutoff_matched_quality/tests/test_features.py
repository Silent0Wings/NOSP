"""Pure tests of the pole-safe features (numpy only; nothing is run by the playground build)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import features as FT  # noqa: E402


def _pose(dirs: np.ndarray, dist: float = 2.0):
    tgt = np.zeros_like(dirs)
    pos = tgt + dist * dirs
    up = np.tile(np.array([[0.0, 1.0, 0.0]]), (dirs.shape[0], 1))
    return pos, tgt, up


def test_shape_and_width():
    rng = np.random.default_rng(0)
    d = rng.normal(size=(50, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    pos, tgt, up = _pose(d)
    feats = FT.pose_features(pos, tgt, up, 2.0)
    assert feats.shape == (50, FT.FEATURE_DIM)
    assert feats.dtype == np.float32
    assert FT.FEATURE_DIM == 30


def test_finite_exactly_at_the_pole():
    # The pole: the view looks along the up vector, the case where 33's azimuth is undefined.
    dirs = np.array([[0.0, 1.0, 0.0], [0.0, -1.0, 0.0], [0.0, 0.0, 1.0]])
    pos, tgt, up = _pose(dirs)
    feats = FT.pose_features(pos, tgt, up, 2.0)
    assert np.all(np.isfinite(feats))


def test_harmonics_smooth_through_the_pole():
    eps = 1e-7
    base = np.array([[0.0, 1.0, 0.0]])
    tilt = np.array([[np.sin(eps), np.cos(eps), 0.0]])
    a = FT.spherical_harmonics(base)
    b = FT.spherical_harmonics(tilt / np.linalg.norm(tilt, axis=1, keepdims=True))
    assert np.max(np.abs(a - b)) < 1e-5


def test_no_constant_column():
    rng = np.random.default_rng(1)
    d = rng.normal(size=(200, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    dist = rng.uniform(1.5, 4.0, size=(200, 1))
    pos = dist * d
    tgt = np.zeros_like(pos)
    up = np.tile(np.array([[0.0, 1.0, 0.0]]), (200, 1))
    feats = FT.pose_features(pos, tgt, up, 2.5)
    assert np.all(feats.std(axis=0) > 1e-4)


def test_refuses_view_on_target_and_bad_median():
    pos = np.zeros((1, 3))
    try:
        FT.unit_direction(pos, pos)
    except ValueError:
        pass
    else:
        raise AssertionError("a view on its target must be refused")
    d = np.array([[1.0, 0.0, 0.0]])
    try:
        FT.pose_features(d, np.zeros((1, 3)), d, 0.0)
    except ValueError:
        pass
    else:
        raise AssertionError("median must be positive")
