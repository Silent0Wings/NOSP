"""
Idea 163 tests: the camera path definitions and seeds, the path file, the cost and gain arithmetic, the A/A control, the
config pins and the gate text. Pure numpy; the GPU check (same_as_149_check.py) runs only when NOSP_RUN_TOOL_CHECKS=1.
Run: tools/training/.venv/Scripts/python.exe -m pytest playground/163_gpu_visibility_jumpy_camera/tests -q
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import jumpy_core as J  # noqa: E402

CFG = json.loads((IDEA / "configs" / "gpu_visibility_jumpy_camera.json").read_text(encoding="utf-8"))
RIG = np.array([1.0, 0.5, 0.5])
UP = np.array([0.0, 1.0, 0.0])


def _view():
    """A view 3 units from the rig, looking at it (the target is the rig, as in idea 95's poses)."""
    eye = RIG + np.array([3.0, 0.0, 0.0])
    return eye, RIG.copy(), UP.copy()


# -- settings and seeds ------------------------------------------------------------------------------------------------

def test_settings_are_the_six_of_the_precheck():
    names = [s["name"] for s in J.setting_list(CFG)]
    assert names == ["s0.125_nNone", "s0.5_nNone", "s2_nNone", "s0.125_n16", "s0.5_n16", "s0.125_n4"]


def test_setting_list_rejects_bad_values():
    with pytest.raises(ValueError):
        J.setting_list({"settings": [{"speed_deg": 0.0, "teleport_every": None}]})
    with pytest.raises(ValueError):
        J.setting_list({"settings": [{"speed_deg": 1.0, "teleport_every": 0}]})
    with pytest.raises(ValueError):
        J.setting_list({"settings": [{"speed_deg": 1.0, "teleport_every": None}, {"speed_deg": 1.0, "teleport_every": None}]})


def test_seeds_only_for_teleport_settings():
    sweep = {"seeded": False}
    jump = {"seeded": True}
    assert J.seeds_of(sweep, [1337, 2024, 7], 1337) == [1337]
    assert J.seeds_of(jump, [1337, 2024, 7], 1337) == [1337, 2024, 7]


def test_jump_directions_are_unit_and_fixed_by_their_key():
    d = J.jump_direction(1337, 924, 3, 2)
    assert abs(np.linalg.norm(d) - 1.0) < 1e-12
    assert np.array_equal(d, J.jump_direction(1337, 924, 3, 2))
    assert not np.allclose(d, J.jump_direction(2024, 924, 3, 2))
    assert not np.allclose(d, J.jump_direction(1337, 924, 3, 3))
    assert not np.allclose(d, J.jump_direction(1337, 924, 4, 2))


def test_jump_directions_cover_the_sphere_evenly():
    pts = np.array([J.jump_direction(1337, r, 0, j) for r in range(40) for j in range(50)])
    assert abs(pts[:, 2].mean()) < 0.05          # no preferred hemisphere
    assert abs((pts[:, 2] ** 2).mean() - 1.0 / 3.0) < 0.03  # Archimedes: E[z^2] = 1/3


# -- camera paths ------------------------------------------------------------------------------------------------------

def test_axis_is_unit_and_perpendicular_to_the_view():
    eye, target, up = _view()
    axis = J.camera_axis(eye, target, up)
    fwd = (target - eye) / np.linalg.norm(target - eye)
    assert abs(np.linalg.norm(axis) - 1.0) < 1e-12
    assert abs(axis @ fwd) < 1e-12


def test_sweep_turns_a_constant_angle_per_frame_about_the_rig():
    eye, rig, up = _view()
    axis = J.camera_axis(eye, rig, up)
    eyes = J.sweep_path(eye, rig, axis, 0.5, 64, None, (1, 0, 0))
    assert np.allclose(eyes[0], eye)
    radius = np.linalg.norm(eyes - rig, axis=1)
    assert np.allclose(radius, radius[0])  # the distance to the rig never changes
    for k in range(1, 64):
        prev, cur = eyes[k - 1] - rig, eyes[k] - rig
        cos = (prev @ cur) / (np.linalg.norm(prev) * np.linalg.norm(cur))
        assert abs(np.degrees(np.arccos(np.clip(cos, -1, 1))) - 0.5) < 1e-6
    total = np.degrees(np.arccos(np.clip((eyes[0] - rig) @ (eyes[63] - rig) / radius[0] ** 2, -1, 1)))
    assert abs(total - 0.5 * 63) < 1e-6  # 31.5 degrees after 63 steps, no reversal


def test_sweep_is_the_same_for_every_seed_without_jumps():
    eye, rig, up = _view()
    axis = J.camera_axis(eye, rig, up)
    a = J.sweep_path(eye, rig, axis, 2.0, 64, None, (1337, 0, 0))
    b = J.sweep_path(eye, rig, axis, 2.0, 64, None, (7, 0, 0))
    assert np.array_equal(a, b)


def test_teleports_land_every_n_frames_at_the_view_distance_and_the_turn_goes_on():
    eye, rig, up = _view()
    axis = J.camera_axis(eye, rig, up)
    radius = np.linalg.norm(eye - rig)
    eyes = J.sweep_path(eye, rig, axis, 0.125, 64, 16, (1337, 5, 3))
    for k in (16, 32, 48):
        assert abs(np.linalg.norm(eyes[k] - rig) - radius) < 1e-9
        # a jump moves the eye far from where the turn would have put it
        turned = J.rotate_about(eyes[k - 1], rig, axis, 0.125)
        assert np.linalg.norm(eyes[k] - turned) > 0.1
    for k in range(1, 64):
        if k % 16 != 0:
            assert np.allclose(eyes[k], J.rotate_about(eyes[k - 1], rig, axis, 0.125))


def test_teleport_every_4_jumps_at_4_8_12_and_no_jump_between():
    eye, rig, up = _view()
    axis = J.camera_axis(eye, rig, up)
    eyes = J.sweep_path(eye, rig, axis, 0.125, 64, 4, (1337, 9, 5))
    jumps = [k for k in range(1, 64) if not np.allclose(eyes[k], J.rotate_about(eyes[k - 1], rig, axis, 0.125))]
    assert jumps == [k for k in range(4, 64, 4)]


def test_path_file_round_trip_keeps_nine_digits(tmp_path):
    eye, rig, up = _view()
    axis = J.camera_axis(eye, rig, up)
    paths = {924: J.sweep_path(eye, rig, axis, 0.5, 64, 16, (1337, 924, 4)),
             1439: J.sweep_path(eye * 1.1, rig, axis, 0.5, 64, 16, (1337, 1439, 4))}
    f = tmp_path / "p.csv"
    J.write_path_file(f, paths, 64, "test")
    back = J.read_path_file(f, 64)
    for pose, eyes in paths.items():
        # nine significant digits: the file holds the eyes to about 1e-8 relative (the tool's own dumped paths, float32
        # values written with nine digits, come back exact: the same-as-149 check)
        assert np.allclose(back[pose], eyes, rtol=1e-8, atol=1e-8)


def test_path_file_rejects_bad_files(tmp_path):
    eye, rig, up = _view()
    axis = J.camera_axis(eye, rig, up)
    paths = {1: J.sweep_path(eye, rig, axis, 0.5, 8, None, (1, 1, 0))}
    f = tmp_path / "p.csv"
    J.write_path_file(f, paths, 8, "t")
    with pytest.raises(ValueError):
        J.read_path_file(f, 16)  # 8 frames in the file, 16 asked
    lines = f.read_text().splitlines()
    swapped = [lines[0]] + [lines[2], lines[1]] + lines[3:]
    bad = tmp_path / "bad.csv"
    bad.write_text("\n".join(swapped) + "\n")
    with pytest.raises(ValueError):
        J.read_path_file(bad, 8)


# -- cache rules and cost arithmetic -----------------------------------------------------------------------------------

def test_expected_runs_of_a_still_camera_are_one_cold_and_none_warm():
    eyes = np.tile(np.array([[3.0, 0.5, 0.5]]), (64, 1))
    out = J.expected_net_runs(eyes, [1.0, 0.5, 0.5], 3.8, 2.0, 2.0)
    assert out["v2"] == [1, 0] and out["v3"] == [1, 0]


def test_frame_cost_is_max_of_gpu_and_submit_plus_decide():
    cold = np.array([100.0, 100.0])
    warm = np.array([50.0, 300.0])
    submit = np.array([10.0, 200.0])
    decide = np.array([5.0, 7.0])
    got = J.frame_cost(cold, warm, submit, decide)
    assert np.allclose(got, [max(75.0, 10.0) + 5.0, max(200.0, 200.0) + 7.0])


def test_frame_cost_refuses_bad_input():
    with pytest.raises(ValueError):
        J.frame_cost([1.0], [1.0, 2.0], [1.0], [1.0])
    with pytest.raises(ValueError):
        J.frame_cost([0.0], [1.0], [1.0], [1.0])


def test_gain_arithmetic():
    whole = np.array([10.0, 10.0, 10.0, 10.0])
    assert J.gain_pct(whole, whole) == pytest.approx(0.0)
    assert J.gain_pct(whole / 2, whole) == pytest.approx(50.0)
    assert J.gain_pct(whole * 1.5, whole) == pytest.approx(-50.0)


def test_bootstrap_range_of_constant_gain_is_a_point():
    whole = np.full(20, 10.0)
    arm = np.full(20, 7.0)
    point, lo, hi = J.bootstrap_gain(arm, whole, 500, 1)
    assert point == pytest.approx(30.0) and lo == pytest.approx(30.0) and hi == pytest.approx(30.0)


def test_tier_gain_and_aa_of_identical_runs_are_neutral():
    rng = np.random.default_rng(3)
    meshes = {m: rng.uniform(5.0, 9.0, 30) for m in ("a", "b", "c")}
    point, lo, hi = J.tier_gain({m: v * 0.8 for m, v in meshes.items()}, meshes, 400, 2)
    assert point == pytest.approx(20.0, abs=1e-9)
    assert lo <= point <= hi
    ratio, half = J.aa_ratio(meshes, {m: v.copy() for m, v in meshes.items()}, 400, 2)
    assert ratio == pytest.approx(1.0) and half == pytest.approx(0.0)


def test_aa_control_detects_a_drift():
    rng = np.random.default_rng(4)
    live = {m: rng.uniform(5.0, 9.0, 40) for m in ("a", "b", "c")}
    drift = {m: v * 1.01 for m, v in live.items()}
    ratio, _ = J.aa_ratio(live, drift, 400, 2)
    assert ratio == pytest.approx(1.01, abs=1e-9)


def test_break_even_of_a_line():
    runs = np.array([0.0, 0.1, 0.2, 0.3])
    frame = 10.0 + 100.0 * runs  # microseconds
    assert J.break_even_runs(frame, runs, 60.0) == pytest.approx(0.5)
    assert np.isnan(J.break_even_runs(np.full(4, 5.0), runs, 60.0))


def test_percentiles_of_a_known_list():
    p = J.percentiles(np.arange(1, 101, dtype=float))
    assert p["p50"] == pytest.approx(50.5) and p["p99"] == pytest.approx(99.01)


# -- the config and its pins ---------------------------------------------------------------------------------------------

def test_the_gate_is_measurement_only_and_names_the_tiers():
    assert "MEASUREMENT ONLY, no pass or fail" in CFG["gate_status"]
    assert "for every size tier" in CFG["gate"]
    assert CFG["cpu_network_work"] == []


def test_tiers_hold_the_nine_meshes_of_idea_96():
    assert sorted(sum(CFG["tiers"].values(), [])) == sorted(CFG["meshes"]) and len(CFG["meshes"]) == 9


def test_weights_and_tools_match_their_pins():
    for m in CFG["meshes"]:
        rec = CFG["weights_149"][m]
        data = (REPO / rec["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == rec["sha256"], m
    for rel, want in CFG["pins"].items():
        assert hashlib.sha256((REPO / rel).read_bytes()).hexdigest() == want, rel
    frozen = REPO / CFG["frozen_tool"]
    assert hashlib.sha256(frozen.read_bytes()).hexdigest() == CFG["frozen_tool_sha256"]


def test_predictions_are_the_precheck_table():
    assert CFG["precheck_predicted"]["s0.125_nNone"]["gain_pct"]["T100k"] == {"v2": 30.8, "v3": 41.6}
    assert CFG["precheck_predicted"]["s2_nNone"]["gain_pct"]["T100k"]["v3"] == -51.8
    assert CFG["precheck_breakeven_runs_per_frame"]["T100k_1"] == {"v2": 0.162, "v3": 0.170}


@pytest.mark.skipif(os.environ.get("NOSP_RUN_TOOL_CHECKS") != "1", reason="GPU: set NOSP_RUN_TOOL_CHECKS=1 to run")
def test_same_as_149_on_one_mesh(tmp_path):
    import subprocess
    py = sys.executable
    proc = subprocess.run([py, str(IDEA / "scripts" / "same_as_149_check.py"), "--out", str(tmp_path), "--mesh", "T100k_1",
                           "--views", "2"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert json.loads((tmp_path / "same_as_149.json").read_text())["same_as_149"] is True


def test_bootstrap_draws_are_seeded_and_in_range():
    a = J.draw_indices(108, 50, 1337, 2)
    assert a.shape == (50, 108) and a.min() >= 0 and a.max() < 108
    assert np.array_equal(a, J.draw_indices(108, 50, 1337, 2))
    assert not np.array_equal(a, J.draw_indices(108, 50, 1338, 2))
    assert not np.array_equal(a, J.draw_indices(108, 50, 1337, 3))
    with pytest.raises(ValueError):
        J.draw_indices(0, 10, 1, 1)


def _synthetic_rows(views):
    """A small timing table in the tool's columns: whole 12 us, live 44 us (twice), V2 10 us, V3 8 us, per frame."""
    cols = {"whole": 12000.0, "live": 44000.0, "live_b": 44200.0, "v2": 10000.0, "v3": 8000.0}
    rows = []
    for v in views:
        for arm, ns in cols.items():
            rows.append({"view": v, "arm": arm, "cold_ns": ns, "warm_ns": ns, "host_submit_ns": 0.2 * ns,
                         "host_decide_ns": 50.0, "net_runs_cold": 8.0 if arm == "v2" else 0.0,
                         "net_runs_warm": 8.0 if arm == "v2" else 0.0, "holes_cold": 1.0, "holes_warm": 1.0,
                         "visible_parts": 10.0})
    return rows


def test_quick_table_gives_real_gains_not_nan():
    # Reproduces the quick run of 2026-11-19: one mesh, one jump-free speed. The gains must be finite numbers; the
    # break-even speed has nothing to cross and says so, with a reason, instead of nan.
    views = [924, 945]
    arms = J.run_arms(_synthetic_rows(views), views, 64)
    whole = arms["whole"]["cost_ns"]
    gain_v2 = J.gain_pct(arms["v2"]["cost_ns"], whole)
    gain_v3 = J.gain_pct(arms["v3"]["cost_ns"], whole)
    assert np.isfinite(gain_v2) and np.isfinite(gain_v3)
    assert gain_v2 == pytest.approx(100.0 * (1 - 10050.0 / 12050.0), abs=1e-6)  # frame = max(GPU, submit) + decide
    lo, hi = J.bootstrap_gain(arms["v2"]["cost_ns"], whole, 500, 1)[1:]
    assert np.isfinite(lo) and np.isfinite(hi)
    value, note = J.speed_break_even([(0.125, gain_v2)])
    assert value is None and "needs two" in note
    assert np.isfinite(arms["v2"]["runs_per_frame"]).all()
    assert arms["v2"]["runs_per_frame"].mean() == pytest.approx(8.0 / 64.0)


def test_speed_break_even_interpolates_a_sign_change():
    value, note = J.speed_break_even([(0.125, 30.0), (0.5, -10.0)])
    assert value == pytest.approx(0.125 * (0.5 / 0.125) ** (30.0 / 40.0), rel=1e-9)
    assert J.speed_break_even([(0.125, 30.0), (0.5, 20.0)])[0] is None
