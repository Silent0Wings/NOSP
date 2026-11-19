"""Tests for tools/training/model2_path_memorization.py (no training, no real dataset)."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

_TRAINING = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_TRAINING))

import model2_path_memorization as mp  # noqa: E402


def _circle(n, radius=2.0, center=(0.0, 0.0, 0.0)):
    a = np.arange(n) * 2.0 * np.pi / n
    return np.column_stack([radius * np.cos(a), np.zeros(n), radius * np.sin(a)]) + np.asarray(center)


def test_mean_step_on_a_closed_circle():
    assert mp.mean_step_deg(_circle(64), np.zeros(3), closed=True) == pytest.approx(5.625, abs=1e-6)


def test_mean_step_is_measured_from_the_given_center():
    c = np.array([3.0, -1.0, 2.0])
    assert mp.mean_step_deg(_circle(64, center=c), c, closed=True) == pytest.approx(5.625, abs=1e-6)


def test_open_path_does_not_count_the_closing_step():
    half = _circle(64)[:32]
    assert mp.mean_step_deg(half, np.zeros(3), closed=False) == pytest.approx(5.625, abs=1e-6)
    assert mp.mean_step_deg(half, np.zeros(3), closed=True) > 5.625


def test_azimuth_sort_keeps_elevation_jumps():
    """The defect this script exists to avoid: sorted azimuth, wild elevation."""
    rng = np.random.default_rng(3)
    d = rng.normal(size=(4000, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    order = mp.azimuth_sort_order(d, 64)
    assert len(order) == 64
    assert mp.mean_step_deg(d[order], np.zeros(3), closed=True) > 30.0


def test_scatter_dataset_is_refused(tmp_path):
    ds = tmp_path / "scatter.nospds"
    ds.write_bytes(b"")
    Path(str(ds) + ".provenance.json").write_text(json.dumps({"orbit_path_kind": "scatter"}), encoding="utf-8")
    with pytest.raises(ValueError, match="not an ordered path"):
        mp.load_path(ds)


def test_old_provenance_counts_as_scatter(tmp_path):
    ds = tmp_path / "old.nospds"
    ds.write_bytes(b"")
    Path(str(ds) + ".provenance.json").write_text(json.dumps({}), encoding="utf-8")
    with pytest.raises(ValueError, match="not an ordered path"):
        mp.load_path(ds)


def test_missing_provenance_is_refused(tmp_path):
    ds = tmp_path / "bare.nospds"
    ds.write_bytes(b"")
    with pytest.raises(ValueError, match="no provenance"):
        mp.load_path(ds)


def test_scene_sphere_is_center_and_half_diagonal():
    c, r = mp.scene_sphere({"aabb_min_x": -1, "aabb_min_y": -2, "aabb_min_z": -2,
                            "aabb_max_x": 1, "aabb_max_y": 2, "aabb_max_z": 2})
    assert c.tolist() == [0.0, 0.0, 0.0]
    assert r == pytest.approx(3.0)


def test_priced_cost_reads_the_right_cell_and_flags_rejected_ones():
    costs = np.full((2, 153), 10.0)
    costs[0, 1 * 51 + 25] = 7.0   # axis 1, t = 0.5
    costs[1, 2 * 51 + 50] = np.inf  # axis 2, t = 1.0: rejected
    path = {"cost_vector": costs, "best_cost": np.array([7.0, 5.0]), "sah_cost": np.array([14.0, 10.0])}
    out = mp.priced_cost(path, np.array([1, 2]), np.array([0.5, 1.0]))
    assert out["non_finite_cells"] == 1
    assert out["mean_c_pred_over_c_best"] == pytest.approx(1.0)
    assert out["mean_c_pred_over_c_sah"] == pytest.approx(0.5)
    assert out["mean_c_best_over_c_sah"] == pytest.approx(0.5)
