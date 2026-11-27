"""Idea 209: toy checks of the timed cache rule and the distance-aware zone. Text and arithmetic only; nothing is run here
by the build (the flow's parity and self-check stages run the tool). Each test names the rule it checks."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import timed_core as TC  # noqa: E402


def _unit_rig(n: int):
    return np.zeros((n, 3)), np.ones(n)


def _eye_at(dist: float, az_deg: float, el_deg: float = 0.0):
    az, el = np.radians(az_deg), np.radians(el_deg)
    return dist * np.array([np.cos(el) * np.cos(az), np.sin(el), np.cos(el) * np.sin(az)])


def test_zone_table_distance_aware():
    # zone(shell) = clamp(d_low, 2, 32) with d_low = 2 ** (shell / 2) units (2 shells per octave, doubling per octave).
    expect = {-2: 2.0, 0: 2.0, 2: 2.0, 4: 4.0, 6: 8.0, 8: 16.0, 10: 32.0, 12: 32.0}
    got = TC.zone_table(list(expect))
    for shell, want in expect.items():
        assert abs(got[shell] - want) < 1e-9, (shell, got[shell], want)


def test_screen_size_is_inverse_square():
    assert TC.screen_of(1.0) == 1.0
    assert abs(TC.screen_of(2.0) - 0.25) < 1e-12


def test_two_copies_with_the_same_relative_view_share_one_entry_and_one_answer():
    # Two copies of one mesh, the same object-frame eye (same relative view): one key, one answer, both miss, both
    # answered this frame (no whole draw).
    eo = np.zeros((1, 2, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    eo[0, 1] = _eye_at(4.0, 30.0)
    rig, unit = _unit_rig(2)
    kept = np.ones((1, 2), bool)
    mesh = np.zeros(2, np.int64)
    r = TC.timed_replay(eo, kept, mesh, rig, unit, record=True)
    assert r["total"]["misses"] == 2
    assert r["total"]["calls"] == 1
    assert r["total"]["answered"] == 2
    assert r["total"]["whole"] == 0


def test_fix_b_two_meshes_at_the_same_relative_view_give_two_entries():
    # Idea 213, fix B: the shared arm's owner is the copy's MESH. Two copies of different meshes with the same relative
    # view must not share one entry (idea 209's replay put every copy on owner -1 and merged them).
    eo = np.zeros((1, 2, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    eo[0, 1] = _eye_at(4.0, 30.0)
    rig, unit = _unit_rig(2)
    kept = np.ones((1, 2), bool)
    mesh = np.array([0, 1], np.int64)
    r = TC.timed_replay(eo, kept, mesh, rig, unit, record=True)
    assert r["total"]["calls"] == 2 and r["total"]["entries_end"] == 2
    assert sorted(e[1] for e in r["events"]) == [0, 1]  # one answer owned by each mesh


def test_per_copy_cache_costs_one_answer_per_copy():
    eo = np.zeros((1, 2, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    eo[0, 1] = _eye_at(4.0, 30.0)
    rig, unit = _unit_rig(2)
    kept = np.ones((1, 2), bool)
    mesh = np.zeros(2, np.int64)
    r = TC.timed_replay(eo, kept, mesh, rig, unit, per_copy=True)
    assert r["total"]["calls"] == 2


def test_budget_answers_the_largest_on_screen_first():
    # Three copies of three different keys; the budget is 2. The two nearest (largest on screen) are answered, the
    # farthest is drawn whole.
    eo = np.zeros((1, 3, 3))
    eo[0, 0] = _eye_at(8.0, 0.0)     # far
    eo[0, 1] = _eye_at(1.5, 90.0)    # near
    eo[0, 2] = _eye_at(3.0, 180.0)   # middle
    rig, unit = _unit_rig(3)
    kept = np.ones((1, 3), bool)
    mesh = np.zeros(3, np.int64)
    r = TC.timed_replay(eo, kept, mesh, rig, unit, budget=2, record=True)
    answered = sorted(e[4] for e in r["events"])
    assert answered == [1, 2], answered
    assert r["total"]["whole"] == 1 and r["frames"][0]["whole"] == 1
    assert r["total"]["whole"] == 1


def test_unanswered_miss_is_drawn_whole_never_from_a_stale_entry():
    # Frame 0: copy 0 answered at eye A. Frame 1: copy 1 at a far-away eye with a key that is NOT stored and the budget
    # is 0: it is a miss and must be drawn whole.
    eo = np.zeros((2, 2, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    eo[1, 0] = _eye_at(4.0, 30.0)
    eo[0, 1] = _eye_at(4.0, 200.0)
    eo[1, 1] = _eye_at(4.0, 200.0)
    rig, unit = _unit_rig(2)
    kept = np.ones((2, 2), bool)
    mesh = np.zeros(2, np.int64)
    r = TC.timed_replay(eo, kept, mesh, rig, unit, budget=0, record=True)
    assert r["total"]["answered"] == 0
    assert r["total"]["whole"] == r["total"]["misses"] == 4


def test_answered_mask_is_used_the_same_frame_inside_its_ball():
    # One copy alone: a miss in frame 0, answered and used the same frame (not whole).
    eo = np.zeros((1, 1, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    rig, unit = _unit_rig(1)
    r = TC.timed_replay(eo, np.ones((1, 1), bool), np.zeros(1, np.int64), rig, unit)
    assert r["total"]["misses"] == 1 and r["total"]["answered"] == 1 and r["total"]["whole"] == 0


def test_stored_entry_is_a_hit_next_frame_inside_its_ball_and_a_miss_outside():
    eo = np.zeros((2, 2, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    eo[1, 0] = _eye_at(4.0, 30.0)                 # same eye: a hit in frame 1
    eo[0, 1] = eo[1, 1] = _eye_at(4.0, 30.0)
    rig, unit = _unit_rig(2)
    r = TC.timed_replay(eo, np.array([[True, False], [True, False]]), np.zeros(2, np.int64), rig, unit)
    assert r["frames"][0]["misses"] == 1
    assert r["frames"][1]["hits"] == 1
    assert r["frames"][1]["misses"] == 0


def test_hit_rule_needs_the_same_frame_start_state():
    # The copy answered in frame 0 is not a hit inside frame 0 for a second copy with the same key: it is answered
    # from the frame's own answer (the miss pair is shared), not counted as a hit.
    eo = np.zeros((1, 2, 3))
    eo[0, 0] = _eye_at(4.0, 30.0)
    eo[0, 1] = _eye_at(4.0, 30.0)
    rig, unit = _unit_rig(2)
    r = TC.timed_replay(eo, np.ones((1, 2), bool), np.zeros(2, np.int64), rig, unit)
    assert r["total"]["hits"] == 0


def test_held_entry_survives_another_copy_taking_the_table_entry():
    # Two copies in one cell (4 degrees wide at distance 4, zone 4), 2.5 degrees apart: outside each other's ball (2 deg).
    # Frame 0: copy 0 answered (its own eye inside its ball), copy 1 drawn whole.
    # Frame 1: copy 0 is a HELD hit; copy 1 misses (the table entry is copy 0's and not inside copy 1's ball) and is
    #          answered with a NEW entry, which becomes the table entry; copy 0's held entry is not overwritten.
    # Frame 2: both copies are held hits (copy 0 still holds its own first entry).
    eo = np.zeros((3, 2, 3))
    for f in range(3):
        eo[f, 0] = _eye_at(4.0, 28.5)
        eo[f, 1] = _eye_at(4.0, 31.0)
    rig, unit = _unit_rig(2)
    kept = np.ones((3, 2), bool)
    r = TC.timed_replay(eo, kept, np.zeros(2, np.int64), rig, unit)
    assert r["frames"][0]["whole"] == 1 and r["frames"][0]["answered"] == 1
    assert r["frames"][1]["hits"] == 1 and r["frames"][1]["answered"] == 1 and r["frames"][1]["whole"] == 0
    assert r["frames"][1]["entries"] == 2
    assert r["frames"][2]["hits"] == 2 and r["frames"][2]["misses"] == 0
    assert r["total"]["held_hits"] == 3


def test_hit_and_miss_counts_add_up_to_kept():
    # Fixed toy data (no random draws in tests): a grid of eyes at distances 1.5 to 9.5 and a fixed keep pattern.
    f_idx, c_idx = np.meshgrid(np.arange(6), np.arange(5), indexing="ij")
    az = np.radians(37.0 * c_idx + 11.0 * f_idx)
    dist = 1.5 + (np.sin(0.9 * f_idx + 0.4 * c_idx) + 1.0) * 4.0
    eo = np.stack([dist * np.cos(az), dist * np.sin(0.5 * az), dist * np.sin(az)], axis=2)
    kept = (f_idx + 2 * c_idx) % 5 != 0
    rig, unit = _unit_rig(5)
    r = TC.timed_replay(eo, kept, np.zeros(5, np.int64), rig, unit, budget=2)
    t = r["total"]
    assert t["hits"] + t["misses"] == t["kept"]
    assert t["answered"] + t["whole"] == t["misses"]
    assert t["calls"] <= 2 * 6
