"""Idea 199 tests: pure arithmetic on synthetic data (nothing is run on the GPU, no tool call, no network).

Run with: python -m pytest playground/199_shaped_velocity_aware_onion/tests (not run by this idea's build).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import shape_core as SC  # noqa: E402

CONFIG = json.loads((IDEA / "configs" / "shaped_onion.json").read_text(encoding="utf-8"))
STEPS_SIDE = tuple(CONFIG["ladder"]["steps_sideways"])
STEPS_RAD = tuple(CONFIG["ladder"]["steps_radial"])
QUADS = tuple(tuple(q) for q in CONFIG["diagonal"]["quadrants"])
EDGES = tuple(CONFIG["bands"]["edges_units"])


def test_ladder_recovers_known_reach_within_one_step():
    """A synthetic answer that is good inside a known reach per direction: the ladder finds the reach to one step."""
    true = {"toward": 0.05, "away": 0.03, "left": 0.2, "right": 0.2, "up": 0.1, "down": 0.1}
    eye, rig, up = [3.0, 0.0, 0.0], [0.0, 0.0, 0.0], [0.0, 1.0, 0.0]
    pe = SC.probe_eyes(eye, rig, up, STEPS_SIDE, STEPS_RAD, QUADS)
    for name in SC.DIRS:
        steps = STEPS_RAD if name in SC.RADIAL else STEPS_SIDE
        passes = []
        for e in pe["axis"][name]:
            f = SC.to_frame(eye, rig, up, e)
            comp = {"toward": f[2], "away": -f[2], "left": -f[0], "right": f[0], "up": f[1], "down": -f[1]}[name]
            passes.append(comp <= true[name] + 1e-12)
        reach, censored = SC.reach_from_series(steps, passes)
        assert not censored
        assert true[name] - 0.04 - 1e-9 <= reach <= true[name] + 1e-12, (name, reach)


def test_radial_probe_inside_bounding_sphere_is_flagged_and_sideways_are_not():
    rig = [0.0, 0.0, 0.0]
    assert SC.inside_bounding([0.5, 0.0, 0.0], rig, 1.0)
    assert not SC.inside_bounding([1.5, 0.0, 0.0], rig, 1.0)
    pe = SC.probe_eyes([2.0, 0.0, 0.0], rig, [0.0, 1.0, 0.0], STEPS_SIDE, STEPS_RAD, QUADS)
    assert len(pe["axis"]["toward"]) == len(STEPS_RAD) == 9
    assert len(pe["axis"]["left"]) == len(STEPS_SIDE) == 7
    assert len(pe["diag"]["right-up"]) == 7


def test_censored_when_every_step_passes():
    reach, censored = SC.reach_from_series(STEPS_RAD, [True] * len(STEPS_RAD))
    assert censored and reach == STEPS_RAD[-1] == 1.28
    reach0, c0 = SC.reach_from_series(STEPS_SIDE, [False] + [True] * (len(STEPS_SIDE) - 1))
    assert not c0 and reach0 == 0.0


def test_plane_with_equal_reaches_is_an_octahedron_and_rejects_a_diagonal_the_sphere_accepts():
    inv = SC.inverse_reaches([1.0] * 6)
    diag = np.array([0.7, 0.7, 0.0])
    assert float(np.linalg.norm(diag)) <= 1.0          # the sphere of radius 1 accepts it
    assert not SC.plane_inside(diag, inv)              # the plane (octahedron) rejects it
    assert SC.plane_inside([0.5, 0.5, 0.0], inv)       # on the boundary: accepted
    assert SC.plane_inside([0.6, 0.3, 0.0], inv)
    assert not SC.plane_inside([0.0, 0.0, 1.01], inv)
    assert SC.plane_inside([0.0, 0.0, 0.99], inv)


def test_plane_sign_uses_the_matching_reach():
    r = [0.1, 0.4, 0.1, 0.1, 0.1, 0.1]     # toward 0.1, away 0.4
    inv = SC.inverse_reaches(r)
    assert not SC.plane_inside([0.0, 0.0, 0.2], inv)
    assert SC.plane_inside([0.0, 0.0, -0.2], inv)


def test_leave_scale_is_monotone():
    rng = np.random.default_rng(7)
    inv = SC.inverse_reaches(rng.uniform(0.05, 0.3, size=6))
    pts = rng.uniform(-0.4, 0.4, size=(400, 3))
    n10 = n12 = 0
    for p in pts:
        a = SC.plane_inside(p, inv, 1.0)
        b = SC.plane_inside(p, inv, 1.2)
        if a:
            assert b, "a point inside at leave scale 1.0 must stay inside at 1.2"
        n10 += int(a)
        n12 += int(b)
    assert n12 >= n10 > 0


def test_zero_velocity_equals_no_lead():
    e = np.array([1.0, 2.0, 3.0])
    assert np.allclose(SC.lead_point(e, e, 4), e)
    assert np.allclose(SC.lead_point(e, None, 4), e)
    assert np.allclose(SC.lead_point(e, e - np.array([0.1, 0.0, 0.0]), 4), e + np.array([0.4, 0.0, 0.0]))
    assert np.allclose(SC.lead_point(e, e - np.array([0.1, 0.0, 0.0]), 0), e)


def test_momentum_holder_prefers_the_stored_point_that_contains_the_lead_point(tmp_path):
    inside = np.array([True, True, False])          # two stored points contain the current eye
    lead_in = np.array([False, True, True])         # only the second contains the lead point
    eyes = np.zeros((3, 3))
    assert SC.pick_holder(inside, -1, lead_in, eyes, [0.0, 0.0, 0.0]) == 1
    # the held point wins when it also contains the lead point
    assert SC.pick_holder(inside, 1, lead_in, eyes, [0.0, 0.0, 0.0]) == 1
    # no stored point contains the lead point: the nearest containing point is chosen
    lead_none = np.array([False, False, False])
    eyes2 = np.array([[5.0, 0.0, 0.0], [0.5, 0.0, 0.0], [0.0, 0.0, 0.0]])
    assert SC.pick_holder(np.array([True, True, False]), -1, lead_none, eyes2, [0.0, 0.0, 0.0]) == 1


def test_momentum_cannot_hit_when_the_current_eye_is_outside_every_region():
    """The lead point never creates a hit: with no containing point the answer is -1 whatever the lead point says."""
    inside = np.array([False, False])
    assert SC.pick_holder(inside, -1, np.array([True, True]), np.zeros((2, 3)), [0.0, 0.0, 0.0]) == -1
    assert SC.pick_holder(inside, -1, None, np.zeros((2, 3)), [0.0, 0.0, 0.0]) == -1


def test_probe_csv_round_trips(tmp_path):
    rows = [(np.array([1.2212, -1.0077, 0.4858]), np.array([1.05, 0.5, 0.4909]), np.array([0.0, 1.0, 0.0]), 45.0),
            (np.array([0.1, 0.2, 0.3]), np.array([1.0, 0.5, 0.5]), np.array([0.0, 1.0, 0.0]), 45.0)]
    path = tmp_path / "poses.csv"
    assert SC.write_pose_csv(path, rows) == 2
    back = SC.read_pose_csv(path)
    assert back["eyes"].shape == (2, 3)
    assert np.allclose(back["eyes"], [r[0] for r in rows], atol=1e-7)
    assert np.allclose(back["targets"], [r[1] for r in rows], atol=1e-7)
    assert np.allclose(back["ups"], [r[2] for r in rows], atol=1e-7)
    assert np.allclose(back["fovy"], [45.0, 45.0])


def test_packed_hidden_flags_round_trip():
    rng = np.random.default_rng(3)
    h = rng.random((5, 13)) < 0.4
    back = SC.unpack_bits(SC.pack_bits(h), (5, 13))
    assert back.dtype == bool and np.array_equal(back, h)


def test_wrong_share_on_hand_values():
    hidden = [True, False, True, False]
    counts = [10, 5, 0, 20]
    # visible parts: 0, 1, 3 (35 pixels). Hidden and visible: part 0 (10 pixels).
    assert abs(SC.wrong_share(hidden, counts) - 10.0 / 35.0) < 1e-12
    assert SC.wrong_share([False] * 4, counts) == 0.0
    assert SC.wrong_share([True] * 4, [0, 0, 0, 0]) == 0.0


def test_diagonal_guard_counts_and_shrinks_so_the_plane_rejects_the_failed_step():
    raw = [0.1] * 6
    passes = {k: [True, True, False, False, False, False, False] for k in ("right-up", "right-down",
                                                                           "left-up", "left-down")}
    fails, new, shrunk = SC.guard_diagonals(raw, STEPS_SIDE, passes, QUADS, shrink_margin=0.99)
    assert fails == 4 * 2          # per quadrant 0.02 and 0.04 are accepted by the plane (0.4 and 0.8) and fail
    assert set(shrunk) == {"right-up", "right-down", "left-up", "left-down"}
    sideways = [SC.DIR_INDEX[n] for n in ("left", "right", "up", "down")]
    assert all(0.0 < new[i] < 0.1 for i in sideways)
    assert new[SC.DIR_INDEX["toward"]] == 0.1 and new[SC.DIR_INDEX["away"]] == 0.1
    # the smallest failing step (0.02) is now rejected by the plane for the first quadrant
    ia, ib = SC.DIR_INDEX["right"], SC.DIR_INDEX["up"]
    assert 0.02 * (1.0 / new[ia] + 1.0 / new[ib]) > 1.0


def test_diagonal_guard_does_not_depend_on_quadrant_order():
    raw = [0.1, 0.12, 0.3, 0.08, 0.2, 0.05]
    passes = {"right-up": [True, False, False, False, False, False, False],
              "right-down": [True, True, True, False, False, False, False],
              "left-up": [True, True, False, False, False, False, False],
              "left-down": [True, False, False, False, False, False, False]}
    a = SC.guard_diagonals(raw, STEPS_SIDE, passes, QUADS)
    b = SC.guard_diagonals(raw, STEPS_SIDE, passes, tuple(reversed(QUADS)))
    assert a[0] == b[0]
    assert np.allclose(a[1], b[1])
    assert sorted(a[2]) == sorted(b[2])


def test_lopsided_ratio_infinite_nan_and_normal():
    assert abs(SC.lopsided_ratio([0.1, 0.1, 0.4, 0.4, 0.4, 0.4]) - 4.0) < 1e-12
    assert SC.lopsided_ratio([0.0, 0.0, 0.1, 0.1, 0.1, 0.1]) == float("inf")
    assert np.isnan(SC.lopsided_ratio([0.0, 0.0, 0.0, 0.0, 0.0, 0.0]))


def test_volumes():
    assert abs(SC.plane_volume([0.5] * 6) - 1.0 / 6.0) < 1e-12
    assert abs(SC.plane_volume([1.0] * 6) - 8.0 / 6.0) < 1e-12
    assert SC.winner_volume(2.0, 2.0) > 0.0


def test_frame_is_orthonormal_and_points_at_the_object():
    eye, rig = [0.3, -1.0, 2.0], [0.0, 0.0, 0.0]
    M = SC.frame_matrix(eye, rig, [0.0, 1.0, 0.0])
    assert np.allclose(M @ M.T, np.eye(3), atol=1e-9)
    assert np.allclose(M[2], SC.unit(np.array(rig) - np.array(eye)), atol=1e-9)
    frac = SC.to_frame(eye, rig, [0.0, 1.0, 0.0], rig)
    assert np.allclose(frac, [0.0, 0.0, 1.0], atol=1e-9)


def test_band_edges_put_the_anchor_distances_in_three_different_bands():
    assert [SC.band_of(d, EDGES) for d in (2.0, 4.0, 8.0)] == [0, 1, 2]
    assert SC.band_of(2.83, EDGES) == 1 and SC.band_of(5.66, EDGES) == 2


def test_largest_zone_at_most_never_goes_above_the_target():
    pairs = [(2.0, 0.030), (3.0, 0.025), (4.0, 0.022), (6.0, 0.021), (8.0, 0.02)]
    assert SC.largest_zone_at_most(pairs, 0.022) == 8.0    # 4, 6 and 8 qualify (at most 0.022); 8 is the largest
    assert SC.largest_zone_at_most(pairs, 0.010) is None   # none qualifies: the caller reports the 2 degree point
    assert SC.largest_zone_at_most([(2.0, None), (3.0, 0.001)], 0.5) == 3.0


def test_lru_slot_takes_the_first_empty_slot_then_the_least_recently_used():
    assert SC.lru_slot([True, True, False, False], [5, 2, -1, -1]) == 2     # empty first
    assert SC.lru_slot([True, True, True, True], [5, 2, 9, 7]) == 1          # least recently used
    assert SC.lru_slot([True, True], [3, 3]) == 0                            # ties: lowest index
    assert SC.lru_slot([True], [4]) == 0                                     # capacity one


def test_winner180_rule_fields_are_read_from_its_own_config():
    cfg = json.loads((IDEA.parents[1] / "winning_ideas" / "180_two_layer_prefetch_onion" / "configs"
                      / "two_layer.json").read_text(encoding="utf-8"))
    fields = ("K", "zone_deg", "shells_per_octave", "store", "mode", "lead", "split", "share", "margin",
              "use_accel", "keep_retired", "window", "min_outcomes", "sleep_frames", "miss_ahead", "wide_steps",
              "zone_max_deg", "chain", "chain_frames", "same_frame", "retire_miss")
    w = SC.winner_fields(cfg["v2_setting"], cfg["layer2"], fields)
    assert w["K"] == 1 and w["zone_deg"] == 2.0 and w["shells_per_octave"] == 2.0 and w["store"] == "ring"
    assert w["mode"] == "arc2" and w["lead"] == 2 and w["split"] == 1 and w["share"] == 0.25 and w["margin"] == 0.1
    assert w["miss_ahead"] is True and w["wide_steps"] == 1 and w["zone_max_deg"] == 4.0 and w["chain"] == 2
    assert w["same_frame"] is True and w["retire_miss"] is True
    assert "second_candidate" not in w            # a key the rule does not define is not read


def test_tier_verdict_rules():
    assert SC.tier_verdict(2.5, False, 2.5) == (True, "GO")
    assert SC.tier_verdict(1.9, False, 1.9) == (False, "NO GO")
    assert SC.tier_verdict(float("nan"), False, float("nan")) == (False, "NO GO")
    assert SC.tier_verdict(float("inf"), False, float("inf")) == (True, "GO")
    ok, label = SC.tier_verdict(2.5, True, 2.5)
    assert ok and label == "GO (upper bound: radial reach censored)"
    assert SC.tier_verdict(2.5, True, 1.5) == (False, "NO GO")
