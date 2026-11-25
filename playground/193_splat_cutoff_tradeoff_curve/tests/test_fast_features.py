"""Pure tests of scripts/fast_features.py against a hand-written degree-1 reference and, when present, against idea
185's pose_features loaded by path. No run, no torch, no file writes (bytecode is not written)."""
from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import fast_features as FF  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
FEAT_185 = REPO / "playground" / "185_splat_cutoff_matched_quality" / "scripts" / "features.py"
C1 = math.sqrt(3.0 / (4.0 * math.pi))  # degree-1 normalisation


def _unit_pos(u, tgt=(0.1, -0.2, 0.3), r=2.0):
    return [tgt[i] + r * u[i] for i in range(3)], list(tgt)


def test_degree_one_is_proportional_to_y_z_x_hand_reference():
    # Hand-written: the degree-1 harmonics are C1 * (y, z, x) in the order m = -1, 0, +1.
    for u in ((0.6, 0.0, 0.8), (0.0, 0.0, 1.0), (-0.48, 0.6, 0.64)):
        pos, tgt = _unit_pos(u)
        f = FF.pose_features_one(pos, tgt, (0.0, 1.0, 0.0), 1.0)
        x, y, z = u
        ref = [C1 * y, C1 * z, C1 * x]
        assert all(abs(a - b) < 1e-9 for a, b in zip(f[0:3], ref)), (f[0:3], ref)


def test_feature_width_and_types():
    pos, tgt = _unit_pos((0.0, 0.6, 0.8))
    f = FF.pose_features_one(pos, tgt, (0.0, 1.0, 0.0), 2.0)
    assert len(f) == FF.FEATURE_DIM == 30
    assert all(type(v) is float for v in f)
    assert abs(f[24] - math.log(2.0 / 2.0)) < 1e-12  # distance 2, median 2


def _load_185():
    if not FEAT_185.is_file():
        return None
    spec = importlib.util.spec_from_file_location("idea185_features_for_193_test", FEAT_185)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_matches_185_pose_features_at_three_directions_including_the_pole():
    m185 = _load_185()
    if m185 is None:
        print("skipped: idea 185's features.py is absent")
        return
    up = (0.0, 1.0, 0.0)
    cases = [
        ((0.6, 0.0, 0.8), (0.0, 0.0, 0.0)),       # generic direction
        ((-0.48, 0.6, 0.64), (0.2, 0.1, -0.3)),   # generic, off the target
        ((0.0, 1.0, 0.0), (0.0, 0.0, 0.0)),       # exact pole: camera on the up axis
    ]
    for u, tgt in cases:
        pos = [tgt[i] + 1.7 * u[i] for i in range(3)]
        ref = m185.pose_features(np.array([pos]), np.array([tgt]), np.array([up]), 1.3)[0].astype(np.float64)
        got = np.asarray(FF.pose_features_one(pos, tgt, up, 1.3), dtype=np.float64)
        assert np.max(np.abs(got - ref)) <= 1e-6, (u, np.max(np.abs(got - ref)))
