"""Idea 179: the nearest-view stored mask and the headroom rows, on tiny synthetic labels. numpy only."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import field_core as FC  # noqa: E402
import headroom as H  # noqa: E402
import stored_mask as SM  # noqa: E402


def _labels(eyes: np.ndarray, pixels: np.ndarray) -> FC.Labels:
    units = np.zeros(pixels.shape[1], FC.UNIT_DTYPE)
    units["centroid"] = FC.fibonacci_dirs(pixels.shape[1]) * 0.5
    return FC.Labels(units, pixels.astype(np.uint32), np.ones(pixels.shape, np.uint8), eyes)


def test_the_stored_mask_uses_the_nearest_training_view_and_counts_what_it_hides():
    train_eyes = np.array([[3.0, 0, 0], [0, 3.0, 0], [0, 0, 3.0]])
    train = _labels(train_eyes, np.array([[5, 5, 0, 0], [0, 5, 5, 0], [0, 0, 5, 5]]))
    held = _labels(np.array([[3.0, 0.3, 0.0], [0.2, 0.1, 3.0]]), np.array([[4, 4, 2, 0], [0, 0, 6, 6]]))
    rows = SM.evaluate(train, held, (0, 0, 0), 1.0, 0.25)
    assert [r["anchor"] for r in rows] == [0, 2]
    assert np.isclose(rows[0]["P"], 2 / 10) and np.isclose(rows[0]["S"], 2 / 4)   # units 2 and 3 hidden; unit 2 had 2 px
    assert rows[1]["P"] == 0.0 and np.isclose(rows[1]["S"], 2 / 4)
    assert 0.0 < rows[0]["angle_deg"] < 10.0


def test_the_mask_file_holds_the_training_views_and_their_visible_units(tmp_path):
    train = _labels(np.array([[3.0, 0, 0], [0, 3.0, 0]]), np.array([[5, 0, 1], [0, 0, 2]]))
    back = FC.read_mask(SM.write(tmp_path / "mask.x179m.bin", train, (0, 0, 0), 1.0, 0.25))
    assert np.array_equal(back["draw"], [[True, False, True], [False, False, True]])
    assert np.allclose(back["anchors"], train.eyes)


def test_headroom_rows_compare_the_curved_fit_the_planar_cut_and_the_mask_at_the_same_budget():
    # Four facing units; the view sees units 0 and 1. A perfect curved score, a planar score that ranks unit 2 too high.
    pixels = np.array([[10, 10, 0, 0]], np.uint32)
    front = np.ones((1, 4), bool)
    curved = np.array([[2.0, 1.0, -1.0, -2.0]])
    planar = np.array([[2.0, 0.0, 1.0, -2.0]])
    mask_rows = [{"view": 0, "anchor": 0, "angle_deg": 3.0, "P": 0.0, "S": 0.25}]
    row = H.view_rows(curved, planar, pixels, front, 0.0, mask_rows)[0]
    assert row["curved_S"] == 0.5 and row["curved_P"] == 0.0
    assert row["planar_S"] == 0.25 and row["planar_P"] == 0.0     # the plane cannot hide unit 2 without hiding unit 1
    assert row["curved_S_at_mask_P"] == 0.5 and row["mask_S"] == 0.25
    mesh = H.mesh_row("toy", [row], 10.0)
    assert mesh["delta_points"] == 25.0 and mesh["has_headroom"] and not mesh["mask_matches_curved"]
    assert not H.mesh_row("toy", [row], 30.0)["has_headroom"]
    assert H.mesh_row("toy", [dict(row, mask_S=0.6)], 10.0)["mask_matches_curved"]


def test_the_density_check_flags_a_loss_that_grows_with_the_distance_to_the_nearest_anchor():
    angle = np.arange(9, dtype=float)
    grows = H.density_rows(angle, np.array([0.001] * 3 + [0.002] * 3 + [0.01] * 3), np.full(9, 0.2))
    flat = H.density_rows(angle, np.full(9, 0.002), np.full(9, 0.2))
    assert grows["grows_with_distance"] and not flat["grows_with_distance"]
    assert [g["group"] for g in grows["groups"]] == ["near", "middle", "far"] and grows["angle_deg_median"] == 4.0
