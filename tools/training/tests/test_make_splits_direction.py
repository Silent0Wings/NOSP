"""
Direction identity of the `interleaved` split (todo
`interleaved-split-direction-identity`; plan multi-distance-orbit-sampling §9.5).

`dataset_preprocessor.make_splits(strategy="interleaved")` holds record i out
when i % 5 == 0 (val: i % 10 == 0, test: i % 10 == 5). In a Shells-mode dataset
record i = shell * N + direction (OrbitRig: pose index = shell * count +
direction, stored as viewpointId), so the rule is a rule on POSE INDEX, not on
direction. Pinned here:

* N % 5 == 0: the same direction subset (d % 5 == 0) is held out in every
  shell -- a direction-generalisation split, identical at every distance.
* N % 5 != 0: the held-out directions shift by (shell * N) % 5, so the same
  split name silently means a different thing per shell.

These tests are characterisation tests: they document the current rule and do
not change it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

_TRAINING = Path(__file__).resolve().parents[1]
if str(_TRAINING) not in sys.path:
    sys.path.insert(0, str(_TRAINING))

import dataset_preprocessor as dp  # noqa: E402
from nosp_schema import DATASET_RECORD_DTYPE  # noqa: E402

SHELLS = 3
N_VALUES = (999, 1000, 1001)


def _shell_records(n_shells: int, n_dirs: int) -> np.ndarray:
    """Records only need length and pose index here: viewpointId = i (shell-major)."""
    n = n_shells * n_dirs
    recs = np.zeros(n, dtype=DATASET_RECORD_DTYPE)
    recs["pose"]["viewpointId"] = np.arange(n, dtype=np.uint32)
    return recs


def _held_directions(held: np.ndarray, shell: int, n_dirs: int) -> set:
    """Direction indices (0..N-1) of `shell` that the split holds out (val or test)."""
    lo = shell * n_dirs
    inside = held[(held >= lo) & (held < lo + n_dirs)]
    return set((inside - lo).tolist())


@pytest.mark.parametrize("n_dirs", N_VALUES)
def test_interleaved_split_is_a_rule_on_pose_index(n_dirs):
    recs = _shell_records(SHELLS, n_dirs)
    n = len(recs)
    splits = dp.make_splits(recs, strategy="interleaved")
    train = np.asarray(splits.train)
    val = np.asarray(splits.val)
    test = np.asarray(splits.test)

    held = np.sort(np.concatenate([val, test]))
    assert len(np.intersect1d(val, test)) == 0, "val and test overlap"
    assert len(np.intersect1d(train, held)) == 0, "train overlaps the held-out set"
    assert np.array_equal(np.sort(np.concatenate([train, held])), np.arange(n)), (
        "train/val/test do not cover the dataset")
    # The rule itself: record (pose index) i is held out iff i % 5 == 0.
    assert np.array_equal(held, np.flatnonzero(np.arange(n) % 5 == 0))


@pytest.mark.parametrize("n_dirs", N_VALUES)
def test_held_out_directions_per_shell(n_dirs):
    recs = _shell_records(SHELLS, n_dirs)
    splits = dp.make_splits(recs, strategy="interleaved")
    held = np.sort(np.concatenate([np.asarray(splits.val), np.asarray(splits.test)]))
    per_shell = [_held_directions(held, s, n_dirs) for s in range(SHELLS)]

    same_in_every_shell = all(d == per_shell[0] for d in per_shell)
    assert same_in_every_shell == (n_dirs % 5 == 0), (
        f"N={n_dirs}: held-out directions identical across shells must hold iff N % 5 == 0")

    if n_dirs % 5 == 0:
        assert per_shell[0] == set(range(0, n_dirs, 5))
        assert all(len(d) == n_dirs // 5 for d in per_shell)
    else:
        # Held iff (s * N + d) % 5 == 0, i.e. d shifted by (s * N) % 5 per shell.
        for s in range(SHELLS):
            shift = (s * n_dirs) % 5
            assert per_shell[s] == {d for d in range(n_dirs) if (d + shift) % 5 == 0}, (
                f"N={n_dirs}, shell {s}: held-out directions do not follow the pose-index rule")
