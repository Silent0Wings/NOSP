"""Idea 200 tests: text and arithmetic only (nothing is run, no GPU, no network).

Run with: python -m pytest playground/200_many_copies_shared_onion/tests (not run by this idea's build).
"""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import copies_core as CC  # noqa: E402
import lod_core as LC  # noqa: E402

RUN_FLOW = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
CONFIG = json.loads((IDEA / "configs" / "many_copies.json").read_text(encoding="utf-8"))


def _rot_y(theta: float) -> np.ndarray:
    c, s = math.cos(theta), math.sin(theta)
    return np.array([[c, 0.0, s, 0.0], [0.0, 1.0, 0.0, 0.0], [-s, 0.0, c, 0.0], [0.0, 0.0, 0.0, 1.0]])


def _trans(v) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = v
    return m


def _object_transform(rig, p, yaw) -> np.ndarray:
    """166's object_transform: M = T(p) RotY(yaw) T(-rig)."""
    return _trans(p) @ _rot_y(yaw) @ _trans(-np.asarray(rig, float))


# -- object frame ----------------------------------------------------------------------------------------------------

def test_object_frame_eye_maps_back_to_world():
    rig = np.array([1.0, 2.0, 3.0])
    M = _object_transform(rig, np.array([5.0, 0.0, -2.0]), 0.7)
    R, t = CC.copy_frames(M[None])
    eyes = np.array([[7.0, 1.0, 0.5], [-3.0, 4.0, 2.0]])
    eo = CC.object_frame_eyes(eyes, R, t)  # (2, 1, 3)
    for f in range(2):
        back = R[0] @ eo[f, 0] + t[0]
        assert np.allclose(back, eyes[f], atol=1e-12)


def test_object_frame_rig_maps_to_sphere_centre():
    rig = np.array([1.0, 2.0, 3.0])
    p = np.array([5.0, 0.0, -2.0])
    M = _object_transform(rig, p, 0.7)
    centre = M @ np.append(rig, 1.0)
    assert np.allclose(centre[:3], p, atol=1e-12)


def test_object_frame_dir_is_rotation_only():
    M = _object_transform(np.zeros(3), np.zeros(3), math.pi / 2)
    R, _ = CC.copy_frames(M[None])
    d = CC.object_frame_dirs(np.array([[1.0, 0.0, 0.0]]), R)
    assert np.allclose(np.linalg.norm(d[0, 0]), 1.0, atol=1e-12)


# -- frustum ---------------------------------------------------------------------------------------------------------

def test_frustum_keeps_in_front_and_drops_behind_and_aside():
    centres = np.array([[0.0, 0.0, -5.0], [0.0, 0.0, 5.0], [100.0, 0.0, 5.0]])
    radii = np.array([1.0, 1.0, 1.0])
    eyes = np.array([[0.0, 0.0, 0.0]])
    dirs = np.array([[0.0, 0.0, -1.0]])
    kept = CC.frustum_kept(centres, radii, eyes, dirs)
    assert kept.tolist() == [[True, False, False]]


# -- zone key and validity ball --------------------------------------------------------------------------------------

def test_zone_key_same_direction_same_distance_same_key():
    rig = np.zeros(3)
    a = np.array([[1.0, 0.5, 3.0]])  # off the azimuth cell edge (an eye on an edge is a boundary case)
    b = a + 1e-6
    ka = CC.zone_keys(a, rig, 1.0, 2.0, 2.0)
    kb = CC.zone_keys(b, rig, 1.0, 2.0, 2.0)
    assert ka[0] == kb[0]


def test_zone_key_distance_shell_and_direction():
    rig = np.zeros(3)
    near = CC.zone_keys(np.array([[0.0, 0.0, 2.0]]), rig, 1.0, 2.0, 2.0)[0]
    far = CC.zone_keys(np.array([[0.0, 0.0, 4.0]]), rig, 1.0, 2.0, 2.0)[0]
    opposite = CC.zone_keys(np.array([[0.0, 0.0, -2.0]]), rig, 1.0, 2.0, 2.0)[0]
    assert near != far  # two octaves: two shells at 2 shells per octave
    assert near != opposite


def test_inside_ball_angle_and_scaled_reach():
    rig = (0.0, 0.0, 0.0)
    stored = (0.0, 0.0, 3.0)

    def at(deg):
        r = math.radians(deg)
        return (3.0 * math.sin(r), 0.0, 3.0 * math.cos(r))

    assert CC.inside_scaled(at(0.9), stored, rig, 2.0, 2.0)
    assert not CC.inside_scaled(at(1.6), stored, rig, 2.0, 2.0)
    assert CC.inside_scaled(at(1.1), stored, rig, 2.0, 2.0, 1.2)  # held with leave scale 1.2
    assert not CC.inside_scaled(at(1.1), stored, rig, 2.0, 2.0, 1.0)


def test_inside_ball_distance_half_shell():
    rig = (0.0, 0.0, 0.0)
    stored = (0.0, 0.0, 3.0)
    # half a shell at 2 shells per octave: a factor of 2 ** 0.25 in distance
    ok = (0.0, 0.0, 3.0 * 2 ** 0.2)
    bad = (0.0, 0.0, 3.0 * 2 ** 0.4)
    assert CC.inside_scaled(ok, stored, rig, 2.0, 2.0)
    assert not CC.inside_scaled(bad, stored, rig, 2.0, 2.0)


# -- cache replay ----------------------------------------------------------------------------------------------------

def _const_keys(F, C, eye, zone=2.0, spo=2.0):
    key = CC.zone_keys(np.asarray([eye], float), np.zeros(3), 1.0, zone, spo)[0]
    return np.full((F, C), key, dtype=np.int64)


def test_shared_cache_hits_for_a_copy_that_arrives_later_per_object_misses():
    F, C = 10, 2
    eye = (0.0, 0.0, 3.0)
    eyes_o = np.tile(np.asarray(eye, float), (F, C, 1))
    kept = np.zeros((F, C), bool)
    kept[0:5, 0] = True  # copy 0 is in view on frames 0..4
    kept[5:10, 1] = True  # copy 1 arrives on frames 5..9, with the same view
    keys = _const_keys(F, C, eye)
    rig_of = np.zeros((C, 3))
    shared = CC.replay(eyes_o, keys, kept, np.array([0, 0]), rig_of, np.array([1464]), 2.0, 2.0, 1.0)
    per_obj = CC.replay(eyes_o, keys, kept, np.array([0, 1]), rig_of, np.array([1464, 1464]), 2.0, 2.0, 1.0)
    assert shared["misses"] == 1  # frame 0 only: copy 1 hits copy 0's stored entry on frame 5
    assert per_obj["misses"] == 2  # frame 0 for copy 0, frame 5 for copy 1 (its own cache is empty)
    assert shared["network_calls"] == 1 and per_obj["network_calls"] == 2


def test_distinct_missing_keys_in_one_frame_cost_one_call_for_shared():
    F, C = 1, 2
    eye = (0.0, 0.0, 3.0)
    eyes_o = np.tile(np.asarray(eye, float), (F, C, 1))
    kept = np.ones((F, C), bool)
    keys = _const_keys(F, C, eye)
    rig_of = np.zeros((C, 3))
    shared = CC.replay(eyes_o, keys, kept, np.array([0, 0]), rig_of, np.array([1464]), 2.0, 2.0, 1.0)
    per_obj = CC.replay(eyes_o, keys, kept, np.array([0, 1]), rig_of, np.array([1464, 1464]), 2.0, 2.0, 1.0)
    assert shared["misses"] == 2 and shared["network_calls"] == 1
    assert per_obj["misses"] == 2 and per_obj["network_calls"] == 2


def test_hysteresis_keeps_a_held_entry_inside_the_scaled_reach():
    F, C = 2, 1
    a = (0.0, 0.0, 3.0)
    r = math.radians(1.1)
    b = (3.0 * math.sin(r), 0.0, 3.0 * math.cos(r))
    eyes_o = np.zeros((F, C, 3))
    eyes_o[0, 0] = a
    eyes_o[1, 0] = b
    kept = np.ones((F, C), bool)
    keys = np.zeros((F, C), np.int64)
    keys[:, 0] = CC.zone_keys(np.asarray([a, b], float), np.zeros(3), 1.0, 2.0, 2.0)
    keys[0, 0] = CC.zone_keys(np.asarray([a], float), np.zeros(3), 1.0, 2.0, 2.0)[0]
    keys[1, 0] = CC.zone_keys(np.asarray([b], float), np.zeros(3), 1.0, 2.0, 2.0)[0]
    rig_of = np.zeros((C, 3))
    strict = CC.replay(eyes_o, keys, kept, np.array([0]), rig_of, np.array([1464]), 2.0, 2.0, 1.0)
    held = CC.replay(eyes_o, keys, kept, np.array([0]), rig_of, np.array([1464]), 2.0, 2.0, 1.2)
    assert strict["hits"] == 0 and strict["misses"] == 2
    assert held["hits"] == 1 and held["held_hits"] == 1 and held["misses"] == 1


def test_cache_bytes_are_entries_times_ceil_parts_over_eight():
    F, C = 1, 1
    eyes_o = np.zeros((F, C, 3))
    eyes_o[0, 0] = (0.0, 0.0, 3.0)
    kept = np.ones((F, C), bool)
    keys = _const_keys(F, C, (0.0, 0.0, 3.0))
    res = CC.replay(eyes_o, keys, kept, np.array([0]), np.zeros((C, 3)), np.array([1464]), 2.0, 2.0, 1.0)
    assert res["entries_end"] == 1
    assert res["cache_bytes_end"] == math.ceil(1464 / 8) == 183


def test_band_of_distance_edges():
    edges = (0.0, 2.0, 8.0, 1.0e9)
    got = CC.band_of_distance(np.array([0.5, 2.0, 7.9, 8.0, 50.0]), edges).tolist()
    assert got == [0, 1, 1, 2, 2]


def test_hit_rate_guard_on_zero_lookups():
    assert CC.hit_rate(0, 0) == 0.0
    assert CC.hit_rate(3, 4) == 0.75


def _two_copy_frame(angle_deg):
    r = math.radians(angle_deg)
    b = (3.0 * math.sin(r), 0.0, 3.0 * math.cos(r))
    eyes_o = np.zeros((1, 2, 3))
    eyes_o[0, 0] = (0.0, 0.0, 3.0)
    eyes_o[0, 1] = b
    keys = np.zeros((1, 2), np.int64)
    keys[:, :] = CC.zone_keys(np.asarray([(0.0, 0.0, 3.0)], float), np.zeros(3), 1.0, 2.0, 2.0)[0]
    return eyes_o, keys


def test_same_key_outside_the_ball_costs_its_own_call():
    eyes_o, keys = _two_copy_frame(3.0)  # 3 degrees apart: outside the 1-degree half ball of zone 2
    res = CC.replay(eyes_o, keys, np.ones((1, 2), bool), np.array([0, 0]), np.zeros((2, 3)),
                    np.array([1464]), 2.0, 2.0, 1.0)
    assert res["misses"] == 2 and res["network_calls"] == 2


def test_same_key_inside_the_ball_costs_one_call():
    eyes_o, keys = _two_copy_frame(0.5)  # inside the ball of the first copy's answer
    res = CC.replay(eyes_o, keys, np.ones((1, 2), bool), np.array([0, 0]), np.zeros((2, 3)),
                    np.array([1464]), 2.0, 2.0, 1.0)
    assert res["misses"] == 2 and res["network_calls"] == 1


def test_capacity_replaces_the_entry_written_longest_ago():
    tab = {}
    CC._store(tab, 1, "a", 2)
    CC._store(tab, 2, "b", 2)
    CC._store(tab, 3, "c", 2)  # full: key 1 (written first) goes
    assert sorted(tab) == [2, 3]
    CC._store(tab, 2, "d", 2)  # rewriting key 2 makes it the newest
    CC._store(tab, 4, "e", 2)  # key 3 is now the oldest
    assert sorted(tab) == [2, 4]


def test_unbounded_capacity_keeps_all_entries():
    tab = {}
    for k in range(100):
        CC._store(tab, k, k, None)
    assert len(tab) == 100


# -- second count: distance-aware zone, budget, pixel weighting, the choice -------------------------------------------

def _eye_at(dist, az_deg, el_deg=0.0):
    a, b = math.radians(az_deg), math.radians(el_deg)
    return np.array([dist * math.cos(b) * math.cos(a), dist * math.sin(b), dist * math.cos(b) * math.sin(a)])


def test_zone_clamps_at_z0_and_zmax_and_is_monotone():
    d = np.array([0.5, 2.0, 4.0, 8.0, 16.0, 64.0, 512.0])
    z = LC.zone_deg_of_distance(d, 2.0, 2.0, 1.0, 16.0)
    assert z[0] == 2.0 and z[1] == 2.0
    assert z[-1] == 16.0
    assert np.all(np.diff(z) >= 0)
    z_half = LC.zone_deg_of_distance(d, 2.0, 2.0, 0.5, 32.0)
    assert np.all(np.diff(z_half) >= 0) and z_half[-1] <= 32.0 and z_half[0] == 2.0


def test_lod_keys_with_a_constant_zone_equal_the_first_counts_keys():
    eo = np.array([_eye_at(3.0, 10.0, 20.0), _eye_at(7.0, 200.0, -30.0), _eye_at(1.5, 350.0, 5.0)])
    rig = np.zeros((3, 3))
    unit = np.ones(3)
    k_lod, _s, _z, _d = LC.lod_keys(eo, rig, unit, 2.0, 2.0, 1.0, 2.0, 2.0)
    k_first = CC.zone_keys(eo, rig, unit, 2.0, 2.0)
    assert np.array_equal(k_lod, k_first)


def test_wider_shell_zone_groups_two_directions_that_a_two_degree_zone_separates():
    rig = np.zeros((2, 3))
    unit = np.ones(2)
    e = np.array([_eye_at(8.5, 1.0), _eye_at(8.5, 3.0)])
    wide, _s1, zw, _d1 = LC.lod_keys(e, rig, unit, 2.0, 2.0, 1.0, 8.0, 2.0)
    tight, _s2, zt, _d2 = LC.lod_keys(e, rig, unit, 2.0, 2.0, 1.0, 2.0, 2.0)
    assert zw[0] == 8.0 and zt[0] == 2.0  # the shell at 8 units gets zone 8 with d0 = 2, p = 1
    assert wide[0] == wide[1]
    assert tight[0] != tight[1]


def test_budget_order_is_by_screen_size_then_copy_index():
    assert LC.budget_order([1.0, 4.0, 2.0], [0, 1, 2]) == [1, 2, 0]
    assert LC.budget_order([2.0, 2.0, 5.0], [7, 3, 4]) == [2, 1, 0]


def test_budget_never_answers_more_than_b():
    eo = np.array([[_eye_at(3.0, 0.0), _eye_at(3.0, 120.0), _eye_at(3.0, 240.0)]])
    res = LC.lod_replay(eo, np.ones((1, 3), bool), np.zeros(3, np.int64), np.zeros((3, 3)), np.ones(3),
                        np.array([1464]), 2.0, 2.0, 1.0, 2.0, 2.0, 1.0, budget=1)
    assert res["network_calls"] == 1 and res["max_calls_per_frame"] == 1
    assert int(res["cat_tot"][2]) == 1 and int(res["cat_tot"][4]) == 2  # one answered, two unculled (no held entry)


def test_held_unanswered_miss_is_stale_and_one_without_held_entry_is_unculled():
    eo = np.zeros((2, 3, 3))
    eo[0, 0] = _eye_at(3.0, 0.0)
    eo[0, 1] = _eye_at(3.0, 0.0)
    eo[1, 0] = _eye_at(3.0, 30.0)
    eo[1, 1] = _eye_at(3.0, 150.0)
    eo[1, 2] = _eye_at(3.0, 240.0)
    kept = np.array([[True, True, False], [True, True, True]])
    res = LC.lod_replay(eo, kept, np.zeros(3, np.int64), np.zeros((3, 3)), np.ones(3), np.array([1464]),
                        2.0, 2.0, 1.0, 2.0, 2.0, 1.0, budget=1)
    assert int(res["cat_tot"][3]) == 1  # copy 1 in frame 1: held entry, answer not in budget -> stale
    assert int(res["cat_tot"][4]) == 1  # copy 2 in frame 1: no held entry -> unculled
    assert int(res["cat_tot"][2]) == 3 and res["network_calls"] == 2
    assert np.allclose(res["stale_angles"], [150.0], atol=1e-6)
    assert res["stale_runs"].tolist() == [1]
    assert res["identity_violations"] == 0 and res["budget_violations"] == 0


def test_pooled_pixel_share_is_screen_weighted_and_the_pair_mean_is_not():
    wrong = [100.0, 50.0]   # a near pair with many pixels, a far pair with few
    vis = [10000.0, 100.0]
    assert abs(LC.pooled_share(wrong, vis) - 150.0 / 10100.0) < 1e-12
    assert abs(LC.mean_share(wrong, vis) - (0.01 + 0.5) / 2.0) < 1e-12


def test_choose_best_rule_on_toy_rows():
    rows = [
        {"d0": 2, "p": 1, "zmax": 16, "leave_scale": 1.0, "network_calls": 100, "frames": 600},  # zone 8 at shell 6
        {"d0": 8, "p": 1, "zmax": 16, "leave_scale": 1.0, "network_calls": 50, "frames": 600},   # zone 2 at shell 6
        {"d0": 8, "p": 0.5, "zmax": 32, "leave_scale": 1.0, "network_calls": 50, "frames": 600},  # tie: larger zmax
        {"d0": 8, "p": 1, "zmax": 16, "leave_scale": 1.2, "network_calls": 60, "frames": 600},
    ]
    best = LC.choose_best(rows, 6, 2.0, 2.0)
    assert best["d0"] == 8.0 and best["p"] == 1.0 and best["zmax"] == 16.0 and best["L"] == 1.0
    assert best["zone_at_nearest"] == 2.0


def test_lod_replay_with_a_constant_zone_matches_copies_replay():
    """Parity: the second count's replay with a constant zone (d0 = 1e9) reproduces copies_core.replay, for both cache
    models and leave scales 1.0 and 1.2: hits, held hits, misses and network calls per frame."""
    F, C = 6, 4
    eo = np.zeros((F, C, 3))
    for f in range(F):
        for c in range(C):
            az = (f * 7 + c * 31) % 360
            el = ((f * 3 + c * 5) % 40) - 20
            eo[f, c] = _eye_at(3.0 + 0.7 * c + 0.4 * (f % 2), az, el)
    rig = np.zeros((C, 3))
    unit = np.ones(C)
    kept = np.ones((F, C), bool)
    kept[2, 1] = False
    kept[4, 3] = False
    keys = CC.zone_keys(eo.reshape(-1, 3), np.zeros((F * C, 3)), np.ones(F * C), 2.0, 2.0).reshape(F, C)
    models = (("shared", np.zeros(C, np.int64), np.array([1464])),
              ("per_object", np.arange(C, dtype=np.int64), np.full(C, 1464)))
    for _name, cache_of, parts in models:
        for L in (1.0, 1.2):
            ref = CC.replay(eo, keys, kept, cache_of, rig, parts, 2.0, 2.0, L)
            new = LC.lod_replay(eo, kept, cache_of, rig, unit, parts, 2.0, 1.0e9, 1.0, 2.0, 2.0, L)
            assert ref["hits"] == int(new["cat_tot"][0] + new["cat_tot"][1])
            assert ref["held_hits"] == int(new["cat_tot"][0])
            assert ref["misses"] == new["misses"]
            assert np.array_equal(ref["calls_per_frame"], new["calls_per_frame"])


# -- flow text: gate phrases, decision path, banned word, timeouts ----------------------------------------------------

def test_gate_phrases_present():
    for phrase in ("for every run", "PASS means the count is valid, never a win.",
                   "Tested for copies that are moved and rotated",
                   "uniformly scaled in principle", "no stretch (non-uniform scale), no deformation"):
        assert phrase in RUN_FLOW, phrase


def test_quick_run_raises_incomplete_and_no_direct_decision():
    assert 'raise Incomplete("quick run' in RUN_FLOW
    direct = "ctx." + "decide("
    assert direct not in RUN_FLOW
    assert "ctx.decide_gate(" in RUN_FLOW


def test_no_function_named_decide():
    assert re.search(r"def\s+decide\b", RUN_FLOW) is None


def test_random_calls_only_in_split_functions():
    lines = RUN_FLOW.splitlines()
    current = ""
    for line in lines:
        m = re.match(r"def\s+(\w+)\(", line)
        if m:
            current = m.group(1)
        if "default_rng(" in line or "rng." in line:
            assert current.startswith("split") or current.startswith("train"), current


def test_hole_sample_function_is_named_and_seeded():
    assert "def split_hole_sample(" in RUN_FLOW
    assert CONFIG["holes"]["seed"] == 20261126


def test_banned_word_absent():
    word = "ag" + "ent"
    pattern = re.compile(r"\b" + word, re.IGNORECASE)
    for path in (IDEA / "scripts").glob("*.py"):
        assert pattern.search(path.read_text(encoding="utf-8")) is None, path.name
    assert pattern.search((IDEA / "README.md").read_text(encoding="utf-8")) is None


def test_timeouts_at_least_twice_the_estimates():
    for name, rec in CONFIG["stages"].items():
        assert rec["timeout_seconds"] >= 2 * rec["estimate_seconds"], name


def test_settings_grid_size():
    s = CONFIG["settings"]
    assert len(s["zone_deg"]) * len(s["shells_per_octave"]) * len(s["leave_scale"]) * len(s["capacity"]) == 48
    assert CONFIG["frozen_setting"]["shells_per_octave"] == 2.0
    assert CONFIG["frozen_setting"]["zone_deg"] == 2.0
