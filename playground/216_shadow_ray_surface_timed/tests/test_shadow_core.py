"""Idea 216: the pure rules of scripts/shadow_core.py on small hand-made values. Deterministic, no GPU, no tool, no field
file is read. Run by the main session with pytest (nothing here runs the flow)."""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import shadow_core as S  # noqa: E402


def test_a_facing_point_in_a_hidden_cell_is_declared_with_no_walk_and_a_lit_one_keeps_the_exact_answer():
    cell = np.array([0, 1, 2, 1])
    kept = np.array([True, False, True])          # cell 1 is hidden from the light
    exact = np.array([False, False, True, False])  # the walk's answer
    facing = np.array([True, True, True, False])   # the last point faces away: dark by the normal test, not walked
    r = S.surface_answer(cell, kept, exact, facing)
    assert r["declared"].tolist() == [False, True, False, False]
    assert r["answer"].tolist() == [False, True, True, False]
    assert r["false"].tolist() == [False, True, False, False]   # answered shadow, exactly lit
    assert r["missed"].tolist() == [False, False, False, False]  # zero by construction


def test_a_missed_shadow_cannot_come_from_the_surface_rule():
    cell = np.zeros(5, int)
    kept = np.array([False])
    exact = np.array([True, True, False, True, False])
    facing = np.ones(5, bool)
    r = S.surface_answer(cell, kept, exact, facing)
    assert not np.any(r["missed"])
    assert r["answer"].all()


def test_mask_bits_follow_cell_i_in_bit_i_and_word_i_over_32():
    kept = np.zeros(40, bool)
    kept[[0, 33]] = True
    words = S.pack_mask_bits(kept)
    assert words.size == 2
    assert int(words[0]) == 1                # cell 0 is bit 0 of word 0
    assert int(words[1]) == 2                # cell 33 is bit 1 of word 1
    assert np.array_equal(S.unpack_mask_bits(words, 40), kept)


def test_mask_round_trip_on_random_looking_pattern():
    kept = np.arange(100) % 3 == 0
    assert np.array_equal(S.unpack_mask_bits(S.pack_mask_bits(kept), 100), kept)


def test_wrong_shares_and_saved_walk_share():
    w = S.wrong_shares(lit=200, declared=50, false=4)
    assert w["false_of_lit_pct"] == pytest.approx(2.0)
    assert w["false_of_declared_pct"] == pytest.approx(8.0)
    assert S.wrong_shares(0, 0, 0) == {"false_of_lit_pct": None, "false_of_declared_pct": None}
    assert S.saved_walk_share(declared=25, facing=100) == pytest.approx(25.0)
    assert S.saved_walk_share(0, 0) is None


def test_light_sets_are_read_from_the_distance_in_radii():
    on = [3.0, 6.0, 12.0]
    assert S.range_class(3.0, 3.0, 12.0, on) == S.SET_ON_RANGE
    assert S.range_class(12.0, 3.0, 12.0, on) == S.SET_ON_RANGE
    assert S.range_class(4.2, 3.0, 12.0, on) == S.SET_BETWEEN
    assert S.range_class(10.4, 3.0, 12.0, on) == S.SET_BETWEEN
    assert S.range_class(1.5, 3.0, 12.0, on) == S.SET_OUTSIDE
    assert S.range_class(15.0, 3.0, 12.0, on) == S.SET_OUTSIDE


def test_camera_facing_normal_is_turned_toward_the_eye():
    n = np.array([[0.0, 0.0, -1.0], [0.0, 0.0, 1.0]])
    eye = np.array([0.0, 0.0, 5.0])
    point = np.zeros((2, 3))
    out = S.camera_facing_normal(n, eye, point)
    assert np.allclose(out, [[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]])


def test_facing_light_is_a_strict_dot_product_test():
    n = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, -1.0], [1.0, 0.0, 0.0]])
    to_light = np.array([0.0, 0.0, 1.0])
    assert S.facing_light(n, to_light).tolist() == [True, False, False]


def test_split_fresh_directions_are_unit_and_repeat_for_one_seed():
    a = S.split_fresh_directions(50, 216101)
    b = S.split_fresh_directions(50, 216101)
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0)
    assert np.array_equal(a, b)


def test_split_fresh_views_keep_their_angle_from_every_held_view():
    held = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    dirs = S.split_fresh_views(40, 216101, held, 5.0)
    assert dirs.shape == (40, 3)
    assert np.all(S.min_angle_deg(dirs, held) >= 5.0 - 1e-9)


def test_light_positions_give_every_light_its_own_direction_at_its_distance():
    centre = np.array([1.0, 2.0, 3.0])
    dirs = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 2.0], [-3.0, 0.0, 0.0]])   # 2 views x 2 distances
    pos = S.light_positions(centre, 2.0, [3.0, 6.0], dirs)
    assert pos.shape == (4, 3)
    assert np.allclose(np.linalg.norm(pos - centre, axis=1), [6.0, 12.0, 6.0, 12.0])
    assert np.allclose(pos[0], [7.0, 2.0, 3.0]) and np.allclose(pos[1], [1.0, 14.0, 3.0])
    assert np.allclose(pos[2], [1.0, 2.0, 9.0]) and np.allclose(pos[3], [-11.0, 2.0, 3.0])
    # The lights of one view do not sit on one ray from the centre.
    first_view = S.unit(pos[:2] - centre)
    assert abs(float(first_view[0] @ first_view[1])) < 0.999
    with pytest.raises(ValueError):
        S.light_positions(centre, 2.0, [3.0, 6.0], dirs[:3])      # 3 directions are not views x 2


def test_lights_drawn_from_a_seed_are_independent_within_a_view():
    dirs = S.split_fresh_directions(6 * 3, 216600)
    pos = S.light_positions(np.zeros(3), 1.0, [3.0, 6.0, 12.0], dirs)
    cos = [abs(float(S.unit(pos[3 * v:3 * v + 1])[0] @ S.unit(pos[3 * v + 1:3 * v + 2])[0])) for v in range(6)]
    assert max(cos) < 0.9999, "two lights of a view share a direction"


def test_fitted_fovy_fits_the_bounding_sphere_and_zooms_in_with_the_fill():
    assert S.fitted_fovy_deg(6.0, 1.0) == pytest.approx(2.0 * np.degrees(np.arcsin(1.0 / 6.0)))
    assert S.fitted_fovy_deg(6.0, 1.4) < S.fitted_fovy_deg(6.0, 1.0) < 45.0
    half = np.radians(S.fitted_fovy_deg(6.0, 1.4)) / 2.0
    assert np.tan(half) * 1.4 == pytest.approx(np.tan(np.arcsin(1.0 / 6.0)))
    with pytest.raises(ValueError):
        S.fitted_fovy_deg(1.0, 1.0)
    with pytest.raises(ValueError):
        S.fitted_fovy_deg(6.0, 0.0)


def test_shell_angles_read_only_the_eyes_on_the_lights_own_shell():
    centre = np.array([0.0, 0.0, 0.0])
    lights = np.array([[3.0, 0.0, 0.0], [0.0, 6.0, 0.0], [0.0, 0.0, 20.0]])
    eyes = np.array([[0.0, 3.0, 0.0],        # shell 3, 90 degrees from light 0
                     [3.0, 3.0, 0.0],        # distance 4.24: no light's shell
                     [0.0, 6.1, 0.0],        # shell 6 (within 5 %), 0 degrees from light 1
                     [6.0, 0.0, 0.0]])       # shell 6, 90 degrees from light 1
    a = S.shell_angles(lights, eyes, centre, 1.0, 0.05)
    assert a[0] == pytest.approx(90.0) and a[1] == pytest.approx(0.0, abs=1e-6) and np.isnan(a[2])
    assert np.isnan(S.shell_angles(lights[:1], eyes[2:], centre, 1.0, 0.05)[0]), "no eye on the light's shell"


def test_view_csv_has_the_header_the_tool_reads():
    txt = S.view_csv_text(np.array([[0.0, 0.0, 6.0]]), np.array([[0.0, 0.0, 0.0]]), (0.0, 1.0, 0.0), 45.0)
    lines = txt.splitlines()
    assert lines[0] == "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy"
    assert len(lines[1].split(",")) == 11


def test_pair_ratios_and_the_finite_median():
    r = S.pair_ratios(np.array([2.0, 3.0, 4.0, 0.0]), np.array([4.0, 3.0, 2.0, 0.0]))
    assert r[0] == pytest.approx(0.5) and r[1] == pytest.approx(1.0) and r[2] == pytest.approx(2.0)
    assert np.isnan(r[3])
    assert S.finite_median(r) == pytest.approx(1.0)


def test_bootstrap_range_is_seeded_and_brackets_the_median():
    v = np.linspace(0.8, 1.2, 101)
    lo1, hi1 = S.split_bootstrap_range(v, 2000, 216)
    lo2, hi2 = S.split_bootstrap_range(v, 2000, 216)
    assert (lo1, hi1) == (lo2, hi2)
    assert lo1 <= S.finite_median(v) <= hi1


def test_worst_seed_takes_the_largest_median_and_the_largest_upper_end_separately():
    per = {"A": {"median": 0.97, "upper": 0.99}, "B": {"median": 0.96, "upper": 1.01}}
    w = S.worst_seed(per)
    assert w["median"] == 0.97 and w["median_seed"] == "A"
    assert w["upper"] == 1.01 and w["upper_seed"] == "B" and w["seeds"] == 2
    assert not S.statue_passes(w["median"], w["upper"]), "seed B's range reaches 1: the statue must not pass"
    row = S.gate_rows({"statue": w})[0]
    assert row["surface_median_ratio_worst_seed"] == 0.97 and row["surface_upper_ratio_worst_seed"] == 1.01
    # Each seed alone at its own median would have hidden B's upper end.
    assert S.statue_passes(per["A"]["median"], per["A"]["upper"])


def test_worst_seed_never_drops_a_seed_without_a_finite_ratio():
    per = {"1337": {"median": 0.90, "upper": 0.95}, "2024": {"median": float("nan"), "upper": float("nan")}}
    with pytest.raises(ValueError):
        S.worst_seed(per)
    lenient = S.worst_seed(per, require_all=False)
    assert lenient["seeds"] == 1 and lenient["median"] == 0.90
    with pytest.raises(ValueError):
        S.worst_seed({"7": {"median": float("nan"), "upper": 1.0}}, require_all=False)


def test_completeness_needs_every_seed_finite_with_every_frame():
    good = {str(s): {"median": 0.9, "upper": 0.95, "frames": 36, "missing": 0} for s in (1337, 2024, 7)}
    assert S.completeness_problems(good, [1337, 2024, 7], 36) == []
    two = {k: v for k, v in good.items() if k != "7"}
    assert S.completeness_problems(two, [1337, 2024, 7], 36) == ["seed 7 was not timed"]
    short = dict(good)
    short["2024"] = {"median": 0.9, "upper": 0.95, "frames": 35, "missing": 1}
    msgs = S.completeness_problems(short, [1337, 2024, 7], 36)
    assert len(msgs) == 2 and "35 gated frames, expected 36" in msgs[0] and "lacks 1 frame" in msgs[1]
    nan = dict(good)
    nan["1337"] = {"median": float("nan"), "upper": 0.95, "frames": 36, "missing": 0}
    assert S.completeness_problems(nan, [1337, 2024, 7], 36) == ["seed 1337 has no finite ratio"]


def test_bootstrap_by_view_resamples_whole_views():
    # Two values per view that agree inside a view and differ between views: resampling views gives a wide range,
    # resampling single values as if they were 12 independent draws gives a narrower one.
    values = np.repeat(np.array([0.80, 0.85, 0.90, 1.00, 1.10, 1.20]), 2)
    views = np.repeat(np.arange(6), 2)
    lo, hi = S.split_bootstrap_range_by_view(values, views, 4000, 216)
    assert (lo, hi) == S.split_bootstrap_range_by_view(values, views, 4000, 216), "seeded"
    assert lo <= 0.95 <= hi
    lo_p, hi_p = S.split_bootstrap_range(values, 4000, 216)
    assert (hi - lo) >= (hi_p - lo_p) - 0.03, "6 views carry less than 12 independent values would"
    # One value per view: every resampled median is one of the values or a midpoint of two.
    lo1, hi1 = S.split_bootstrap_range_by_view(np.array([0.9, 1.0, 1.1]), ["a", "b", "c"], 500, 1)
    assert 0.9 <= lo1 <= hi1 <= 1.1
    # Views of unequal size, and a NaN that is dropped with its view id.
    lo2, hi2 = S.split_bootstrap_range_by_view(np.array([0.9, 0.9, 1.1, float("nan")]), ["a", "a", "b", "c"], 500, 1)
    assert 0.9 <= lo2 <= hi2 <= 1.1
    assert all(np.isnan(x) for x in S.split_bootstrap_range_by_view(np.array([]), [], 10, 1))
    with pytest.raises(ValueError):
        S.split_bootstrap_range_by_view(np.array([1.0, 2.0]), ["a"], 10, 1)


def test_time_against_rays_separates_the_fixed_part_from_the_per_ray_part():
    rays = np.array([100_000.0, 200_000.0, 300_000.0, 400_000.0])
    per_ray = S.time_against_rays(rays, 0.01 * rays)                 # all per-ray work
    assert per_ray["us_per_1000_rays"] == pytest.approx(10.0) and per_ray["fixed_share_pct"] == pytest.approx(0.0, abs=1e-6)
    assert per_ray["r2"] == pytest.approx(1.0)
    flat = S.time_against_rays(rays, np.array([5000.0, 5001.0, 4999.0, 5000.0]))   # a flat pass
    assert flat["fixed_share_pct"] == pytest.approx(100.0, abs=0.5) and abs(flat["us_per_1000_rays"]) < 0.01
    mixed = S.time_against_rays(rays, 1000.0 + 0.01 * rays)
    assert mixed["fixed_us"] == pytest.approx(1000.0) and mixed["fixed_share_pct"] == pytest.approx(100.0 * 1000.0 / 3500.0)
    assert S.time_against_rays([1.0, 2.0], [1.0, 2.0])["us_per_1000_rays"] is None
    assert S.time_against_rays([5.0, 5.0, 5.0], [1.0, 2.0, 3.0])["fixed_us"] is None


def test_run_seed_table_gives_the_quick_run_its_own_seeds():
    t = S.run_seed_table(216501, 216600, meshes=5, sets=3, quick_offset=50000)
    full = {k: v for k, v in t.items() if not k.startswith("quick ")}
    quick = {k: v for k, v in t.items() if k.startswith("quick ")}
    assert len(full) == len(quick) == 5 + 5 * 3
    assert not set(full.values()) & set(quick.values()), "a quick run never draws a gated view or light"
    assert t["quick views[mesh 0]"] == 266501 and t["quick lights[set 2][mesh 4]"] == 266804
    assert S.fresh_seed_problems(t, {216101, 216200, 1337}) == []
    assert len(S.fresh_seed_problems(t, {266501})) == 1
    with pytest.raises(ValueError):
        S.run_seed_table(216501, 216600, 5, 3, 0)


def test_a_statue_passes_only_when_both_median_and_upper_are_below_one():
    assert S.statue_passes(0.9, 0.99)
    assert not S.statue_passes(0.9, 1.0)
    assert not S.statue_passes(1.0, 0.99)
    assert not S.statue_passes(float("nan"), 0.5)


def test_gate_rows_name_the_two_criteria_the_gate_reads():
    rows = S.gate_rows({"armadillo": {"seed": "1337", "median": 0.9, "upper": 0.95}})
    assert rows == [{"unit": "armadillo", "surface_median_ratio_worst_seed": 0.9, "surface_upper_ratio_worst_seed": 0.95}]


def test_aa_check_needs_both_the_ratio_and_the_half_width():
    assert S.aa_check(1.0010, 0.002, 0.0025, 0.005)["ok"]
    assert not S.aa_check(1.0030, 0.002, 0.0025, 0.005)["ok"]
    assert not S.aa_check(1.0, 0.006, 0.0025, 0.005)["ok"]


def test_time_shares_sum_to_one_hundred_and_break_even_is_scoring_over_saving():
    sh = S.time_shares({"host": 1.0, "score": 3.0, "shadow": 6.0})
    assert sum(sh.values()) == pytest.approx(100.0)
    assert sh["shadow"] == pytest.approx(60.0)
    assert S.break_even(score_us=30.0, saved_us=60.0) == pytest.approx(0.5)
    assert S.break_even(30.0, 0.0) is None


def test_seeds_in_text_takes_the_whole_numbers_after_the_word_seed():
    text = '"seeds": [1337, 2024, 7],\nview_seed: 20261791\n"depth": 48\n"bootstrap_seed": 20261830,\nratio: 0.44\n'
    assert S.seeds_in_text(text) == {1337, 2024, 7, 20261791, 20261830}
    assert S.seeds_in_text("split: 0.25 of the views\nseed_offset: 0.5\n") == set(), "a decimal is not a seed"
    assert S.seeds_in_text("no number names a s-e-e-d here: 12") == set()
    assert S.seeds_in_text("") == set()


def test_fresh_seed_table_follows_the_views_stage_rule():
    t = S.fresh_seed_table(216101, 216200, meshes=2, sets=3)
    assert t["views[mesh 0]"] == 216101 and t["views[mesh 1]"] == 216102
    assert t["lights[set 0][mesh 0]"] == 216200 and t["lights[set 2][mesh 1]"] == 216401
    assert len(t) == 2 + 2 * 3 and len(set(t.values())) == len(t)


def test_fresh_seed_problems_name_a_seed_used_before_and_a_seed_used_twice():
    ours = S.fresh_seed_table(216101, 216200, meshes=5, sets=3)
    assert S.fresh_seed_problems(ours, {1337, 2024, 7, 20261791}) == []
    used = S.fresh_seed_problems(ours, {216103})
    assert len(used) == 1 and "216103" in used[0] and "earlier idea" in used[0]
    twice = S.fresh_seed_problems(S.fresh_seed_table(216101, 216102, meshes=2, sets=1), set())
    assert len(twice) == 1 and "share the seed 216102" in twice[0]


def test_at_eye_lights_stand_at_the_eyes_of_the_views_further_on():
    views = ["0,1.5,0,0,9,9,9,0,1,0,45", "1,0,2.5,0,9,9,9,0,1,0,45", "2,0,0,3.5,9,9,9,0,1,0,45", "3,7,7,7,9,9,9,0,1,0,45"]
    lines = S.at_eye_light_lines(views, [1, 2], views=3)
    assert len(lines) == 3 * 2
    assert lines[0] == "0,at_eye,0,0,2.5,0,0,at_eye"      # view 0, light 0: the eye of view 1
    assert lines[1] == "0,at_eye,1,0,0,3.5,0,at_eye"      # view 0, light 1: the eye of view 2
    assert lines[5] == "2,at_eye,1,0,2.5,0,0,at_eye"      # view 2, light 1: the eye of view (2 + 2) mod 3 = 1
    assert all("7,7,7" not in ln for ln in lines), "a view past the limit lends no eye"


def test_at_eye_lights_refuse_a_light_at_its_own_views_eye():
    views = ["0,1,0,0", "1,0,1,0", "2,0,0,1"]
    with pytest.raises(ValueError):
        S.at_eye_light_lines(views, [3])
    with pytest.raises(ValueError):
        S.at_eye_light_lines(views, [1], views=5)


def test_share_difference_is_in_points_and_a_missing_value_is_never_within():
    d = S.share_difference(12.9, 12.7, 1.0)
    assert d["within"] and d["difference_points"] == pytest.approx(0.2)
    assert not S.share_difference(14.0, 12.7, 1.0)["within"]
    nan = S.share_difference(float("nan"), 12.7, 1.0)
    assert not nan["within"] and np.isnan(nan["difference_points"])


def test_mask_reference_check_allows_a_flip_only_near_the_threshold():
    scores = np.array([[0.5, 0.1004, -0.3, 0.0996], [9.0, 9.0, -9.0, -9.0]])
    tau = 0.1
    ref = scores >= tau
    inside = np.array([False, False])
    assert S.mask_reference_check(scores, tau, ref, inside, 1e-3) == {"differ": 0, "hard": 0, "in_band": 2}
    gpu = ref.copy()
    gpu[0, 1] = not gpu[0, 1]          # 0.1004: within 0.001 of the threshold
    assert S.mask_reference_check(scores, tau, gpu, inside, 1e-3) == {"differ": 1, "hard": 0, "in_band": 2}
    assert S.mask_offenders(scores, tau, gpu, inside, 1e-3) == []
    gpu[0, 2] = not gpu[0, 2]          # -0.3: far from the threshold
    assert S.mask_reference_check(scores, tau, gpu, inside, 1e-3) == {"differ": 2, "hard": 1, "in_band": 2}
    bad = S.mask_offenders(scores, tau, gpu, inside, 1e-3)
    assert len(bad) == 1 and bad[0]["light"] == 0 and bad[0]["cell"] == 2 and bad[0]["tool_kept"] is True
    assert bad[0]["score"] == pytest.approx(-0.3) and bad[0]["score_minus_threshold"] == pytest.approx(-0.4)


def test_mask_offenders_come_farthest_first_and_stop_at_the_limit():
    scores = np.array([[0.5, 0.9, -0.2, 0.2]])
    wrong = ~(scores >= 0.1)
    bad = S.mask_offenders(scores, 0.1, wrong, np.array([False]), 1e-3, limit=3)
    assert [b["cell"] for b in bad] == [1, 0, 2]


def test_mask_reference_check_keeps_every_cell_of_an_outside_light():
    scores = np.array([[9.0, -9.0, 0.1]])
    all_kept = np.array([[True, True, True]])
    assert S.mask_reference_check(scores, 0.1, all_kept, np.array([True]), 1e-3) == {"differ": 0, "hard": 0, "in_band": 0}
    one_hidden = np.array([[True, False, True]])
    assert S.mask_reference_check(scores, 0.1, one_hidden, np.array([True]), 1e-3) == {"differ": 1, "hard": 1, "in_band": 0}
    assert S.mask_offenders(scores, 0.1, one_hidden, np.array([True]), 1e-3)[0]["outside_shells"] is True


def test_half_table_is_the_run_times_rounding_and_can_move_a_score_past_the_band():
    """The cause of the round 3 stop: a score on the exact cosines and a score on the half-float table are two
    quantities. One table entry moves by up to half a step of a half float (about 0.00024 near 1), and a few hundred
    entries add up to more than the 0.001 band."""
    a = np.linspace(0.0, 6.0, 512).reshape(2, 256)
    c, s = S.half_table(np.cos(a), np.sin(a))
    assert c.dtype == np.float64 and c.shape == (2, 256)
    assert np.array_equal(c, np.cos(a).astype(np.float32).astype(np.float16).astype(np.float64))
    gap = np.abs(c - np.cos(a))
    assert 0.0 < gap.max() <= 2.5e-4
    worst_case = float(np.sum(gap[0]) + np.sum(np.abs(s[0] - np.sin(a[0]))))   # unit weights, every error on one side
    assert worst_case > 1.0e-3, "the table's rounding alone can exceed the band: the band must be applied to the table's score"
    assert np.array_equal(S.half_table(c, s)[0], c), "a table that is already half floats does not move again"


def test_fitted_fill_follows_the_square_root_of_the_ray_shortfall():
    assert S.fitted_fill(60000.0, 1.0, 240000.0, 1.0, 2.5) == pytest.approx(2.0)
    assert S.fitted_fill(171782.0, 1.4, 240000.0, 1.0, 3.0) == pytest.approx(1.4 * np.sqrt(240000.0 / 171782.0))
    assert S.fitted_fill(10000.0, 1.0, 240000.0, 1.0, 2.0) == 2.0, "kept under the largest zoom"
    assert S.fitted_fill(453370.0, 1.4, 240000.0, 1.0, 2.0) == pytest.approx(1.4 * np.sqrt(240000.0 / 453370.0))
    assert S.fitted_fill(900000.0, 1.0, 240000.0, 1.0, 2.0) == 1.0, "never zoomed out past the fitted sphere"
    for bad in ((0.0, 1.0, 1.0, 1.0, 2.0), (1.0, 0.0, 1.0, 1.0, 2.0), (1.0, 1.0, 1.0, 2.0, 1.0)):
        with pytest.raises(ValueError):
            S.fitted_fill(*bad)


def test_crop_share_is_what_the_zoom_cut_off_the_pilots_picture():
    assert S.crop_share_pct(100000.0, 1.0, 400000.0, 2.0) == pytest.approx(0.0)      # 4 times the pixels: nothing cut
    assert S.crop_share_pct(100000.0, 1.0, 300000.0, 2.0) == pytest.approx(25.0)
    assert S.crop_share_pct(100000.0, 1.0, 100000.0, 1.0) == pytest.approx(0.0)
    assert S.crop_share_pct(0.0, 1.0, 5.0, 2.0) is None


def _verify_row(view, light, set_name, arm, rays, shadow, declared=0, wrong_shadow=0, wrong_lit=0, mismatch=0):
    return {"view": str(view), "light": str(light), "set": set_name, "arm": arm, "rays": str(rays),
            "exact_shadow": str(shadow), "declared": str(declared), "wrong_shadow": str(wrong_shadow),
            "wrong_lit": str(wrong_lit), "mismatch": str(mismatch), "backfacing": "0"}


def test_truth_and_verify_must_count_the_same_rays_and_shadows():
    truth = [{"view": "0", "light": "0", "rays": "100", "in_shadow": "40"},
             {"view": "0", "light": "1", "rays": "80", "in_shadow": "10"}]
    verify = [_verify_row(0, 0, "on_range", "any_hit", 100, 40), _verify_row(0, 1, "on_range", "any_hit", 80, 10),
              _verify_row(0, 0, "on_range", "surface", 100, 40, declared=5)]
    assert S.truth_disagreements(truth, verify) == []
    verify[1] = _verify_row(0, 1, "on_range", "any_hit", 80, 11)
    bad = S.truth_disagreements(truth, verify)
    assert len(bad) == 1 and "light 1" in bad[0]
    assert S.truth_disagreements(truth, []) == ["the verify pass has no rows of the baseline arm"]
    assert "not in the truth pass" in S.truth_disagreements(truth[:1], verify[:2])[0]


def test_quality_rows_pool_the_pairs_and_keep_the_worst_pair():
    rows = [_verify_row(0, 0, "on_range", "surface", 100, 40, declared=30, wrong_shadow=3),   # 60 lit: 5 %
            _verify_row(0, 1, "on_range", "surface", 100, 80, declared=50, wrong_shadow=4),   # 20 lit: 20 %
            _verify_row(0, 2, "between", "surface", 100, 50, declared=10, wrong_shadow=9),
            _verify_row(0, 0, "on_range", "shadow_map_2048", 100, 40, wrong_shadow=6, wrong_lit=8)]
    q = S.quality_from_verify(rows, "on_range", "surface")
    assert q["pairs"] == 2 and q["facing"] == 200 and q["lit"] == 80 and q["shadowed"] == 120
    assert q["wrong_shadow_of_lit_pct"] == pytest.approx(100.0 * 7 / 80)
    assert q["wrong_shadow_of_declared_pct"] == pytest.approx(100.0 * 7 / 80)   # 7 of 80 declared points
    assert q["wrong_lit_of_shadowed_pct"] == pytest.approx(0.0)
    assert q["saved_walk_pct"] == pytest.approx(40.0)
    assert q["pair_median_wrong_shadow_of_lit_pct"] == pytest.approx(12.5)
    assert q["pair_worst_wrong_shadow_of_lit_pct"] == pytest.approx(20.0)
    m = S.quality_from_verify(rows, "on_range", "shadow_map_2048")
    assert m["wrong_shadow_of_lit_pct"] == pytest.approx(10.0) and m["wrong_lit_of_shadowed_pct"] == pytest.approx(20.0)
    assert m["wrong_shadow_of_declared_pct"] is None and m["saved_walk_pct"] == pytest.approx(0.0)
    empty = S.quality_from_verify(rows, "outside", "surface")
    assert empty["pairs"] == 0 and empty["wrong_shadow_of_lit_pct"] is None


def test_renderer_of_reads_the_tools_line():
    log = "$ tool --mode time\n[x216] mesh: triangles=3\nrenderer: NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2 (GL 4.3)\n"
    assert "RTX 3080" in S.renderer_of(log)
    assert S.renderer_of("no such line") is None


def _time_row(view, lights, set_name, arm, rnd, cpu, score, shadow, wall=None, rays=300000):
    """One row of the tool's time.csv: one frame (the lights of one set of one view), one arm, one round."""
    total = cpu + score + shadow
    return {"view": str(view), "set": set_name, "arm": arm, "round": str(rnd), "lights": str(lights), "rays": str(rays),
            "cpu_us": str(cpu), "gpu_score_us": str(score), "gpu_shadow_us": str(shadow),
            "wall_us": str(total if wall is None else wall)}


def test_frame_medians_and_ratios_use_the_whole_frame_and_count_what_is_missing():
    rows = []
    for rnd, (base, surf) in enumerate([(100.0, 70.0), (102.0, 72.0), (98.0, 300.0)]):   # one slow round of the arm
        rows.append(_time_row(0, 3, "on_range", "any_hit", rnd, 2.0, 0.0, base, wall=base + 12.0))
        rows.append(_time_row(0, 3, "on_range", "surface", rnd, 5.0, 10.0, surf, wall=surf + 30.0))
    rows.append(_time_row(1, 3, "on_range", "any_hit", 0, 0.0, 0.0, 200.0, rays=500000))
    rows.append(_time_row(1, 3, "on_range", "surface", 0, 0.0, 20.0, 200.0, rays=500000))
    rows.append(_time_row(10, 3, "on_range", "any_hit", 0, 0.0, 0.0, 50.0))          # a frame without the surface arm
    rows.append(_time_row(9, 3, "between", "any_hit", 0, 0.0, 0.0, 50.0))
    med = S.frame_medians(rows)
    assert med[("on_range", "0", "any_hit")]["total"] == pytest.approx(102.0)
    assert med[("on_range", "0", "surface")]["total"] == pytest.approx(87.0)       # the median ignores the slow round
    assert med[("on_range", "0", "any_hit")]["wall"] == pytest.approx(112.0)
    assert med[("on_range", "1", "surface")]["rays"] == pytest.approx(500000.0) and med[("on_range", "0", "any_hit")]["rounds"] == 3
    fr = S.frame_ratios(med, "on_range", "surface", "any_hit")
    assert fr["ratios"].tolist() == pytest.approx([87.0 / 102.0, 220.0 / 200.0])
    assert fr["views"] == ["0", "1"] and fr["missing"] == 1, "the frame without the arm is counted, not dropped silently"
    wall = S.frame_ratios(med, "on_range", "surface", "any_hit", column="wall")
    assert wall["ratios"][0] == pytest.approx(102.0 / 112.0)
    lone = S.frame_ratios(med, "between", "surface", "any_hit")
    assert lone["ratios"].size == 0 and lone["missing"] == 1


def test_part_medians_and_the_part_that_costs_most():
    rows = [_time_row(0, 0, "on_range", "any_hit", 0, 2.0, 0.0, 100.0), _time_row(0, 0, "on_range", "any_hit", 1, 4.0, 0.0, 110.0),
            _time_row(0, 0, "on_range", "surface", 0, 6.0, 30.0, 80.0), _time_row(0, 0, "on_range", "surface", 1, 8.0, 34.0, 84.0),
            _time_row(0, 0, "outside", "surface", 0, 900.0, 900.0, 900.0)]
    pm = S.part_medians(rows, "on_range")
    assert set(pm) == {"any_hit", "surface"}
    assert pm["any_hit"]["cpu_us"] == pytest.approx(3.0) and pm["any_hit"]["total_us"] == pytest.approx(108.0)
    assert pm["surface"]["gpu_score_us"] == pytest.approx(32.0) and pm["surface"]["total_us"] == pytest.approx(121.0)
    lost = S.losing_part(pm["surface"], pm["any_hit"])
    assert lost["part"] == "gpu_score_us" and lost["extra_us"]["gpu_shadow_us"] == pytest.approx(-23.0)
    assert S.losing_part(pm["any_hit"], pm["any_hit"])["part"] is None


def test_write_png_writes_a_valid_signature_and_ihdr(tmp_path):
    img = np.zeros((2, 3, 3), np.uint8)
    img[0, 0] = (255, 0, 0)
    p = tmp_path / "t.png"
    S.write_png(str(p), img)
    raw = p.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert raw[12:16] == b"IHDR"
    w, h = struct.unpack(">II", raw[16:24])
    assert (w, h) == (3, 2)
