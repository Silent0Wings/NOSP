"""Idea 167: the object-frame camera (the transform the C++ tool applies per object) and the scene's transforms.

The C++ selfcheck (`--mode scene_part_selfcheck`) proves the decisions; these tests prove the arithmetic on its own.
"""
import math
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
SCENE = REPO / "playground/_output/166_real_scene_harness/full/03_scene/S10.scene.txt"


def yaw(theta, t):
    """A rigid transform: a rotation about the up axis by theta, then a translation t (world = R p + t)."""
    c, s = math.cos(theta), math.sin(theta)
    r = np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])
    return r, np.asarray(t, dtype=float)


def to_object(r, t, p):
    """A world point in the object's frame: R^T (p - t)."""
    return r.T @ (np.asarray(p, dtype=float) - t)


def to_world(r, t, p):
    return r @ np.asarray(p, dtype=float) + t


def test_identity_object_keeps_the_camera():
    r, t = yaw(0.0, [0.0, 0.0, 0.0])
    eye = np.array([1.5, 2.0, -3.0])
    assert np.array_equal(to_object(r, t, eye), eye)


def test_object_frame_round_trip():
    rng = np.random.default_rng(20261119)  # test data only; not a flow draw
    for theta in (0.7, -2.1, 3.0):
        r, t = yaw(theta, [2.5, 0.3, -1.7])
        for p in rng.normal(size=(20, 3)) * 5.0:
            assert np.allclose(to_world(r, t, to_object(r, t, p)), p, atol=1e-12)


def test_camera_in_object_frame_sees_the_same_relative_pose():
    """The object-frame eye and target keep their distance and their direction relative to the object."""
    r, t = yaw(0.7, [2.5, 0.3, -1.7])
    eye, target = np.array([4.0, 1.0, 2.0]), np.array([0.5, 0.2, -1.0])
    eo, to_ = to_object(r, t, eye), to_object(r, t, target)
    assert math.isclose(np.linalg.norm(eo - to_), np.linalg.norm(eye - target), rel_tol=1e-12)
    # The up axis is unchanged by a yaw: R^T up = up.
    up = np.array([0.0, 1.0, 0.0])
    assert np.allclose(r.T @ up, up)


def test_moved_object_matches_the_transformed_camera():
    """A mesh camera c, its world copy (R c + t) and the object-frame camera of that world copy give back c."""
    r, t = yaw(-2.1, [-4.0, 0.2, 3.1])
    local_eye = np.array([0.8, 0.6, 1.9])
    world_eye = to_world(r, t, local_eye)
    assert np.allclose(to_object(r, t, world_eye), local_eye, atol=1e-12)


def test_scene_transforms_are_rigid_yaws():
    """The layout places each copy by a yaw about the up axis and a translation (the frame the tool relies on)."""
    if not SCENE.exists():
        return  # the scene file is an input of idea 166; absent in a clean checkout it is not checked here
    rows = [line.split() for line in SCENE.read_text(encoding="utf-8").splitlines() if line.startswith("obj ")]
    assert len(rows) == 10
    for row in rows:
        m = np.array([float(v) for v in row[2:18]]).reshape(4, 4)  # row-major, as the scene file stores it
        r = m[:3, :3]
        assert np.allclose(r @ r.T, np.eye(3), atol=1e-6)
        assert math.isclose(np.linalg.det(r), 1.0, rel_tol=1e-6)
        assert np.allclose(r[1], [0.0, 1.0, 0.0], atol=1e-6)  # yaw only: the up row is untouched
        assert np.allclose(m[3], [0.0, 0.0, 0.0, 1.0])
