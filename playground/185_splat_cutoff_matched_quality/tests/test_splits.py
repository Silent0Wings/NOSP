"""Pure tests of the direction-grouped splits (numpy only)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import splits as SP  # noqa: E402


def _twins(n_dirs: int = 12, shells=(1.5, 2.5, 4.0)):
    """view_id = shell * n_dirs + direction, as the 33 dataset numbers them."""
    rng = np.random.default_rng(7)
    d = rng.normal(size=(n_dirs, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    pos, tgt, vid = [], [], []
    for s, dist in enumerate(shells):
        for k in range(n_dirs):
            pos.append(dist * d[k])
            tgt.append(np.zeros(3))
            vid.append(s * n_dirs + k)
    return np.array(pos), np.array(tgt), np.array(vid, dtype=np.int64)


def test_three_twins_share_one_group():
    pos, tgt, vid = _twins()
    groups, n = SP.direction_groups(vid, 12)
    assert n == 12
    SP.check_twins(groups, n, 3, pos, tgt)


def test_twin_tolerance_violation_is_refused():
    pos, tgt, vid = _twins()
    pos[12] = pos[12] + np.array([1e-3, 0.0, 0.0])  # a twin moved by 1e-3: not a twin
    groups, n = SP.direction_groups(vid, 12)
    with pytest.raises(ValueError):
        SP.check_twins(groups, n, 3, pos, tgt)


def test_small_twin_noise_is_accepted():
    pos, tgt, vid = _twins()
    pos = pos * (1.0 + 7e-8)
    groups, n = SP.direction_groups(vid, 12)
    SP.check_twins(groups, n, 3, pos, tgt)


def test_every_direction_stays_in_one_split():
    _, _, vid = _twins()
    groups, n = SP.direction_groups(vid, 12)
    sizes = SP.resolve_sizes(n, {"test": 2, "calibration": 2, "selection": 2})
    names = SP.split_assign_groups(n, sizes, seed=185)[groups]
    for g in range(n):
        assert len(set(names[groups == g])) == 1


def test_splits_disjoint_and_cover_all_rows():
    _, _, vid = _twins()
    groups, n = SP.direction_groups(vid, 12)
    sizes = SP.resolve_sizes(n, None)
    names = SP.split_assign_groups(n, sizes, seed=3)[groups]
    counts = {k: int(np.sum(names == k)) for k in SP.SPLITS}
    assert sum(counts.values()) == vid.size
    assert all(v > 0 for v in counts.values())
    assert counts["test"] == 3 * sizes["test"]


def test_full_sizes_give_train_of_204_directions_612_views():
    sizes = SP.resolve_sizes(512, {"test": 103, "calibration": 103, "selection": 102})
    assert 512 - sum(sizes.values()) == 204
    assert 3 * 204 == 612


def test_too_many_directions_refused():
    with pytest.raises(ValueError):
        SP.resolve_sizes(6, {"test": 2, "calibration": 2, "selection": 2})


def test_assignment_is_deterministic():
    a = SP.split_assign_groups(40, {"test": 5, "calibration": 5, "selection": 5}, seed=185)
    b = SP.split_assign_groups(40, {"test": 5, "calibration": 5, "selection": 5}, seed=185)
    assert list(a) == list(b)


def test_cap_flags_marks_north_pole_views():
    pos = np.array([[0.0, 2.0, 0.0], [2.0, 0.0, 0.0]])
    tgt = np.zeros((2, 3))
    assert list(SP.cap_flags(pos, tgt, 25.0)) == [True, False]
