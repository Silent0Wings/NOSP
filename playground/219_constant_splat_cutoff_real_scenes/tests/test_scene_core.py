"""Tests of idea 219's pure helpers (scripts/scene_core.py) on toy tables: the cut depth, the oracle read-off, the
percentile constants, the pick of the gated arm, the arm rules, the lost-region measure, the validity checks, the
gate row. No tool, no GPU, no files, no bytecode."""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import scene_core as SC  # noqa: E402

LEVEL = {"name": "q30_90_floor25", "psnr_db": 30.0, "share": 0.9, "floor_db": 25.0}
INF = float("inf")


# -- the cut value ---------------------------------------------------------------------------------------------------

def test_cut_depth_and_its_inverse():
    # camera 6 from the look-at point, robust radius 2: the interval is 4 to 8
    assert SC.cut_depth(6.0, 2.0, 0.0) == 4.0
    assert SC.cut_depth(6.0, 2.0, 1.0) == 8.0
    assert SC.cut_depth(6.0, 2.0, 0.5) == 6.0  # t = 0.5 is the depth of the look-at point
    assert SC.cut_depth(6.0, 2.0, 1.5) == 10.0  # beyond the radius is allowed: real scenes have a background
    assert SC.cut_depth(6.0, 2.0, INF) == INF
    assert SC.t_of_depth(7.0, 4.0, 4.0) == 0.75
    assert SC.t_of_depth(INF, 4.0, 4.0) == INF
    with pytest.raises(ValueError):
        SC.t_of_depth(7.0, 4.0, 0.0)


def test_oracle_cut_is_the_nearest_station_with_every_farther_one_passing():
    stations = [(9.0, 60.0), (8.0, 45.0), (7.0, 36.0), (6.0, 31.0), (5.0, 28.0)]  # far to near
    assert SC.oracle_cut(stations, 30.0) == 6.0
    assert SC.oracle_cut(stations, 35.0) == 7.0
    assert SC.oracle_cut(stations, 40.0) == 8.0
    assert SC.oracle_cut(stations, 70.0) == INF  # even the farthest station is under the level
    # a nearer station that passes again does not count once a farther one failed
    assert SC.oracle_cut([(9.0, 50.0), (8.0, 20.0), (7.0, 50.0)], 30.0) == 9.0
    assert SC.oracle_cut([(9.0, float("nan"))], 30.0) == INF
    assert SC.oracle_cut([], 30.0) == INF


def test_percentile_constant_is_the_value_a_share_of_views_allow():
    ts = [0.1 * k for k in range(1, 11)]  # 0.1 .. 1.0
    assert SC.percentile_constant(ts, 0.9) == pytest.approx(0.9)   # 9 of 10 views have an oracle t at or below it
    assert SC.percentile_constant(ts, 0.5) == pytest.approx(0.5)
    assert SC.percentile_constant(ts, 0.25) == pytest.approx(0.3)  # 3 of 10 is the first count at or above 25 %
    assert SC.percentile_constant(ts, 1.0) == pytest.approx(1.0)
    assert SC.percentile_constant([0.2, INF, 0.4, 0.3], 0.9) == INF  # a no-cut view pushes the cautious end out
    assert SC.percentile_constant([0.2, INF, 0.4, 0.3], 0.5) == 0.3
    with pytest.raises(ValueError):
        SC.percentile_constant([], 0.5)


def test_scene_constants_are_ordered_from_cautious_to_deep_and_padded():
    ts = [0.05 * k for k in range(1, 33)]
    c = SC.scene_constants(ts, {"const_p90": 0.9, "const_p75": 0.75, "const_p50": 0.5, "const_p25": 0.25}, 1e-6)
    assert c["const_p90"] > c["const_p75"] > c["const_p50"] > c["const_p25"]
    assert c["const_p90"] == pytest.approx(0.05 * 29 + 1e-6)  # 29 of 32 is the first count at or above 90 %
    assert SC.t_text(INF) == "inf" and SC.t_text(0.123456789012) == "0.123456789"


# -- the quality level and the gated arm ---------------------------------------------------------------------------

def test_holds_level_needs_the_share_and_the_floor():
    good = [35.0] * 9 + [26.0]
    assert SC.holds_level(good, LEVEL) == (True, True)
    assert SC.holds_level([35.0] * 9 + [24.9], LEVEL) == (True, False)       # one view under 25 dB
    assert SC.holds_level([35.0] * 8 + [29.0, 28.0], LEVEL) == (False, True)   # 80 % at 30 dB
    assert SC.holds_level([35.0] * 9 + [float("nan")], LEVEL) == (True, False)  # a missing view never passes a floor
    assert SC.holds_level([], LEVEL) == (False, False)


def test_pick_gate_arm_takes_the_deepest_constant_that_holds_on_the_tuning_views():
    constants = {"const_p90": 0.9, "const_p75": 0.7, "const_p50": 0.5, "const_p25": 0.3}
    psnr = {"const_p90": [40.0] * 10, "const_p75": [36.0] * 10, "const_p50": [33.0] * 9 + [26.0],
            "const_p25": [31.0] * 6 + [27.0] * 4}
    assert SC.pick_gate_arm(constants, psnr, LEVEL) == ("const_p50", SC.GATE_HOLDS)
    psnr["const_p50"] = [33.0] * 9 + [24.0]  # now it breaks the floor
    assert SC.pick_gate_arm(constants, psnr, LEVEL) == ("const_p75", SC.GATE_HOLDS)
    with pytest.raises(ValueError):
        SC.pick_gate_arm({}, {}, LEVEL)


def test_pick_gate_arm_has_no_fallback_when_no_constant_holds():
    # decision 352: not even the most cautious candidate holds -> nothing is gated, the scene is a FAIL there
    constants = {"const_floor": 1.1, "const_p90": 0.9, "const_p75": 0.7, "const_p50": 0.5, "const_p25": 0.3}
    none_hold = {k: [35.0] * 8 + [29.0, 24.0] for k in constants}
    assert SC.pick_gate_arm(constants, none_hold, LEVEL) == (None, SC.GATE_NO_CONSTANT)
    # only the floor candidate holds: it is gated, as the deepest (and only) candidate that holds
    only_floor = dict(none_hold, const_floor=[35.0] * 9 + [26.0])
    assert SC.pick_gate_arm(constants, only_floor, LEVEL) == ("const_floor", SC.GATE_HOLDS)
    # a candidate with no tuning rows at all never holds
    assert SC.pick_gate_arm({"const_floor": 1.0}, {}, LEVEL) == (None, SC.GATE_NO_CONSTANT)


def test_pick_gate_arm_never_gates_an_infinite_constant():
    # an infinite constant removes nothing: its picture is the full picture, so it would "hold" for free
    perfect = [200.0] * 10
    all_inf = {"const_floor": INF, "const_p90": INF}
    assert SC.pick_gate_arm(all_inf, {k: perfect for k in all_inf}, LEVEL) == (None, SC.GATE_NO_CUT)
    mixed = {"const_floor": INF, "const_p90": INF, "const_p50": 0.5}
    psnr = {"const_floor": perfect, "const_p90": perfect, "const_p50": [20.0] * 10}
    assert SC.pick_gate_arm(mixed, psnr, LEVEL) == (None, SC.GATE_NO_CUT)
    psnr["const_p50"] = [35.0] * 10  # the finite one holds: it is gated, the infinite ones are passed over
    assert SC.pick_gate_arm(mixed, psnr, LEVEL) == ("const_p50", SC.GATE_HOLDS)
    assert set(SC.GATE_REASON_WORDS) == {SC.GATE_HOLDS, SC.GATE_NO_CONSTANT, SC.GATE_NO_CUT}
    assert "no cut possible" in SC.GATE_REASON_WORDS[SC.GATE_NO_CUT]
    assert "no constant holds here" in SC.GATE_REASON_WORDS[SC.GATE_NO_CONSTANT]


def test_floor_constant_is_the_deepest_cut_that_keeps_every_view_at_the_floor_and_the_share_at_the_level():
    # five tuning views: oracle t at 25 dB (deeper) and at 30 dB (more cautious)
    t25 = [0.30, 0.42, 0.35, 0.60, 0.38]
    t30 = [0.40, 0.50, 0.45, 0.80, 0.48]
    # every view at 25 dB needs t >= 0.60; 90 % of 5 views at 30 dB needs all five, so t >= 0.80
    assert SC.floor_constant(t25, t30, 0.9) == pytest.approx(0.80)
    assert SC.floor_constant(t25, t30, 0.9, pad=1e-6) == pytest.approx(0.80 + 1e-6)
    # with a share of 0.8 (four of five) the 30 dB part is 0.50, so the 25 dB floor decides: 0.60
    assert SC.floor_constant(t25, t30, 0.8) == pytest.approx(0.60)
    # never deeper than the 90 % percentile constant at 30 dB
    ts = [0.05 * k for k in range(1, 33)]
    assert SC.floor_constant([t - 0.02 for t in ts], ts, 0.9) >= SC.percentile_constant(ts, 0.9)


def test_floor_constant_uses_the_largest_finite_oracle_value():
    # a view where the sweep found no cut at all is left out: the largest FINITE oracle t is used
    assert SC.floor_constant([0.3, INF, 0.5], [0.4, INF, 0.7], 0.9) == pytest.approx(0.7)
    assert SC.floor_constant([0.3, 0.5, INF], [INF, INF, INF], 0.9) == pytest.approx(0.5)
    assert SC.floor_constant([INF, INF], [INF, INF], 0.9) == INF  # no cut possible on these views
    assert SC.floor_constant([], [], 0.9) == INF


def test_near_share_of_closest_band():
    assert SC.near_share_of_closest_band(0.02, [0.7, 1.0, 1.4]) == pytest.approx(0.02 / 0.7)
    assert SC.near_share_of_closest_band(0.02, [1.0]) == 0.02
    with pytest.raises(ValueError):
        SC.near_share_of_closest_band(0.02, [0.0, 1.0])


# -- arms ------------------------------------------------------------------------------------------------------------

ARMS = [{"name": "full", "spec": "none"}, {"name": "full_lean", "spec": "lean"}, {"name": "const_inf", "spec": "inf"},
        {"name": "const_p50", "spec": "const"}, {"name": "stop_t03", "spec": "stop:0.03"}]


def test_resolve_arms_and_arm_args():
    pairs = SC.resolve_arms(ARMS, {"const_p50": 0.25})
    assert pairs[3] == ("const_p50", "cut:0.25")
    assert SC.resolve_arms(ARMS, {"const_p50": INF})[3] == ("const_p50", "cut:inf")
    args = SC.arm_args(pairs)
    assert args[:2] == ["--arm", "full=none"] and args.count("--arm") == 5
    assert "stop_t03=stop:0.03" in args
    with pytest.raises(ValueError):
        SC.resolve_arms(ARMS, {})  # a const arm without its constant


@pytest.mark.parametrize("pairs", [
    [],
    [("const", "cut:0.1")],                      # the first arm must be the baseline
    [("full", "none"), ("full", "none")],        # names must be unique
    [("none", "none")],                          # reserved name
    [("full", "none"), ("a", "cut:x")],
    [("full", "none"), ("a", "stop:0")],
    [("full", "none"), ("a", "stop:1.5")],
    [("full", "none"), ("a", "lean:1")],
    [("full", "none"), ("a", "grid")],
])
def test_arm_args_refuses_broken_rules(pairs):
    with pytest.raises(ValueError):
        SC.arm_args(pairs)


def test_band_counts():
    assert SC.band_counts(32, 3) == [11, 11, 10]
    assert SC.band_counts(64, 3) == [22, 21, 21]
    assert SC.band_counts(4, 3) == [2, 1, 1]
    assert SC.band_counts(3, 3) == [1, 1, 1]


# -- pictures --------------------------------------------------------------------------------------------------------

def test_largest_region_on_toy_pictures():
    w, h = 6, 4
    mask = [0] * (w * h)
    for i in (0, 1, 6):            # an L of three cells, top left
        mask[i] = 1
    for i in (10, 11, 16, 17, 23):  # five cells on the right
        mask[i] = 1
    mask[8] = 1                     # touches the L only by a corner (cells 2, 7 and 9 are clear): not connected
    size, members = SC.largest_region(mask, w, h)
    assert size == 5 and sorted(members) == [10, 11, 16, 17, 23]
    assert SC.largest_region([0] * 24, w, h) == (0, [])
    assert SC.largest_region([1] * 24, w, h)[0] == 24
    with pytest.raises(ValueError):
        SC.largest_region([1] * 23, w, h)


def test_region_does_not_wrap_round_the_picture_edge():
    # the last cell of row 0 and the first cell of row 1 are neighbours in memory, not in the picture
    w, h = 4, 2
    mask = [0, 0, 0, 1, 1, 0, 0, 0]
    assert SC.largest_region(mask, w, h)[0] == 1


def test_region_outline():
    w, h = 5, 5
    block = [y * w + x for y in range(1, 4) for x in range(1, 4)]  # a 3 x 3 block in the middle
    assert SC.region_outline(block, w, h) == sorted(set(block) - {12})  # only the centre cell is inside


def test_png_bytes():
    png = SC.png_bytes([0.0, 0.5, 1.0] * 4, 2, 2)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and png[12:16] == b"IHDR"
    assert SC.png_bytes_raw(bytes(12), 2, 2)[:8] == png[:8]
    with pytest.raises(ValueError):
        SC.png_bytes_raw(bytes(11), 2, 2)


# -- time ------------------------------------------------------------------------------------------------------------

def _timing(view, repeat, arm, total, keys=10, ok="1"):
    return {"view_id": str(view), "repeat": str(repeat), "arm": arm, "total_ns": str(total),
            "tile_keys": str(keys), "ok": ok}


def test_view_medians_drop_the_warm_repeat_and_ratio_table():
    rows = [_timing(1, 0, "full", 900), _timing(1, 1, "full", 100), _timing(1, 2, "full", 120),
            _timing(1, 3, "full", 110), _timing(1, 0, "cut", 900), _timing(1, 1, "cut", 55),
            _timing(1, 2, "cut", 50), _timing(1, 3, "cut", 60)]
    per_view = SC.view_medians(rows, warm_repeats=1)
    assert per_view == {(1, "full"): 110.0, (1, "cut"): 55.0}
    assert SC.ratio_table(per_view, "full") == {"cut": [0.5]}


def test_split_bootstrap_ci_is_seeded_and_brackets_the_median():
    vals = [0.7 + 0.01 * k for k in range(32)]
    a = SC.split_bootstrap_ci(vals, resamples=500, seed=7)
    assert a == SC.split_bootstrap_ci(vals, resamples=500, seed=7)
    assert a[0] <= SC.median(vals) <= a[1] and a[1] < 1.0
    assert all(math.isnan(v) for v in SC.split_bootstrap_ci([], resamples=10, seed=1))


def test_wilson_interval_and_counts():
    lo, hi = SC.wilson_interval(87, 96)
    assert lo < 87 / 96 < hi and 0.82 < lo < 0.84 and 0.94 < hi < 0.96
    assert SC.count_at_db([31.0, 29.9, float("nan"), 30.0], 30.0) == (2, 4)
    assert SC.share_at_db([31.0, 29.9, float("nan"), 30.0], 30.0) == 0.5
    assert SC.removal_pct(60.0, 100.0) == pytest.approx(40.0)


def test_part_savings_names_the_main_part():
    base = {"frustum_ns": 10.0, "emit_ns": 20.0, "sort_ns": 10.0, "blend_ns": 60.0}
    arm = {"frustum_ns": 10.0, "emit_ns": 15.0, "sort_ns": 8.0, "blend_ns": 47.0}
    s = SC.part_savings(base, arm)
    assert s["main_part"] == "blend_ns" and s["total_saved_ns"] == 20.0
    assert s["share_pct"]["blend_ns"] == pytest.approx(65.0)
    assert SC.part_savings(base, base)["main_part"] is None


# -- validity --------------------------------------------------------------------------------------------------------

def _quality(view, arm, keys=10, parity="1", equal="0", psnr="35", ok="1"):
    return {"view_id": str(view), "arm": arm, "tile_keys": str(keys), "parity": parity, "equal_full": equal,
            "psnr_vs_full": psnr, "ok": ok}


def test_render_parity_and_control_checks():
    rows = [_quality(1, "full", equal="1"), _quality(1, "const_inf", equal="1"), _quality(1, "stop_t03", parity="-1")]
    assert SC.render_problems(rows) == []
    assert SC.parity_problems(rows, ["stop_t03"]) == []
    assert SC.equal_full_problems(rows, ["const_inf"]) == []
    assert SC.render_problems([_quality(1, "full", ok="0")]) != []
    assert SC.render_problems([{"view_id": "1", "arm": "full"}]) != []          # no ok column at all
    assert SC.parity_problems([_quality(1, "const_p50", parity="0")], ["stop_t03"]) != []
    assert SC.parity_problems([_quality(1, "stop_t03", parity="1")], ["stop_t03"]) != []  # it has no engine twin
    assert SC.equal_full_problems([_quality(1, "const_inf", equal="0")], ["const_inf"]) != []


def test_the_stop_guard():
    assert SC.stop_guard_floor_db(0.03) == pytest.approx(30.457, abs=1e-3)
    ok = [_quality(1, "stop_t03", psnr="31.2"), _quality(2, "const_p50", psnr="20")]
    assert SC.stop_guard_problems(ok, "stop_t03", 30.45) == []
    assert SC.stop_guard_problems([_quality(1, "stop_t03", psnr="30.1")], "stop_t03", 30.45) != []
    assert SC.stop_guard_problems([_quality(1, "stop_t03", psnr="nan")], "stop_t03", 30.45) != []


def test_timing_problems_link_the_timed_frames_to_the_quality_pass():
    arms = ["full", "cut"]
    quality = [_quality(1, "full", keys=10), _quality(1, "cut", keys=6)]
    timing = [_timing(1, r, "full", 100, keys=10) for r in range(2)] + \
             [_timing(1, r, "cut", 60, keys=6) for r in range(2)]
    assert SC.timing_problems(timing, quality, arms) == []
    assert any("ok != 1" in p for p in SC.timing_problems(timing[:-1] + [_timing(1, 1, "cut", 0, 6, ok="0")],
                                                          quality, arms))
    assert any("differ in tile keys" in p for p in SC.timing_problems(
        timing[:-1] + [_timing(1, 1, "cut", 60, keys=7)], quality, arms))
    assert any("exactly once" in p for p in SC.timing_problems(timing[:-1], quality, arms))
    assert any("never timed" in p for p in SC.timing_problems(timing, quality + [_quality(2, "full")], arms))
    assert any("no quality cell" in p for p in SC.timing_problems(timing, quality[:1], arms))


def test_count_problems():
    args = dict(arm_names=["full", "cut", "twin"], needed_arms=["cut", "twin"])
    full = {"full": 96, "cut": 96, "twin": 96}
    assert SC.count_problems("bonsai", 32, 96, {"cut": 32, "twin": 32}, full, gate_range=(0.7, 0.8), **args) == []
    assert SC.count_problems("bonsai", 32, 96, {"cut": 31, "twin": 32}, full, gate_range=(0.7, 0.8), **args) != []
    assert SC.count_problems("bonsai", 32, 96, {"cut": 32, "twin": 32}, dict(full, cut=95), gate_range=(0.7, 0.8),
                             **args) != []
    assert SC.count_problems("bonsai", 32, 96, {"cut": 32, "twin": 32}, full, gate_range=(float("nan"), 0.8),
                             **args) != []
    assert SC.count_problems("bonsai", 0, 0, {}, {}, gate_range=(0.7, 0.8), **args) != []


def test_smallest_angle_between_judged_and_tuning_views():
    tuning = [[1.0, 0.0, 0.0]]
    judged = [[0.0, 1.0, 0.0], [math.cos(math.radians(3.0)), math.sin(math.radians(3.0)), 0.0]]
    assert SC.smallest_angle(judged, tuning) == pytest.approx(3.0)
    assert SC.smallest_angle([[0.0, 0.0, 0.0]], tuning) == 0.0  # a degenerate direction is a failure


def test_sanity_problems_on_a_decode_report():
    limits = {"min_rot_length_in_range_share": 0.999, "max_median_scale_frac_of_radius": 0.1}
    good = {"decoded_splats": 10, "splat_count": 10, "file_bytes": 500, "expected_file_bytes": 500,
            "non_finite_values": 0, "rot_length_in_range_share": 1.0, "non_positive_scales": 0,
            "robust_radius": 4.0, "scale_median_of_largest_axis": 0.02}
    assert SC.sanity_problems(good, limits) == []
    assert SC.sanity_problems(dict(good, rot_length_in_range_share=0.6), limits) != []  # a wrong half-float read
    assert SC.sanity_problems(dict(good, non_finite_values=3), limits) != []
    assert SC.sanity_problems(dict(good, scale_median_of_largest_axis=9.0), limits) != []  # giant blobs
    assert SC.sanity_problems(dict(good, robust_radius=None), limits) != []
    assert SC.sanity_problems(dict(good, decoded_splats=9), limits) != []
    assert SC.sanity_problems(dict(good, non_positive_scales=1), limits) != []  # 1 of 10 is above 0.5 %
    big = dict(good, decoded_splats=1000, splat_count=1000)
    assert SC.sanity_problems(dict(big, non_positive_scales=3, scale_min=0.0), limits) == []  # a few flat splats are data
    assert SC.sanity_problems(dict(big, non_positive_scales=3, scale_min=-0.1), limits) != []  # a negative scale is a fault


def test_res_choice_and_key_reserve():
    assert SC.res_choice(1.7, 3.5, 512, 384) == 512
    assert SC.res_choice(3.5, 3.5, 512, 384) == 512
    assert SC.res_choice(3.6, 3.5, 512, 384) == 384
    assert SC.res_choice(None, 3.5, 512, 384) is None
    assert SC.res_choice(float("nan"), 3.5, 512, 384) is None
    assert SC.key_reserve(1000, 3.0) == 3000
    assert SC.key_reserve(1000, 3.0, 10000) == 10000          # never under the floor
    assert SC.key_reserve(5000000, 3.0, 10000000) == 15000000  # three times the largest tuning view
    assert SC.key_reserve(7, 1.5) == 11                        # rounded up
    with pytest.raises(ValueError):
        SC.key_reserve(0, 3.0)
    with pytest.raises(ValueError):
        SC.key_reserve(1000, 0.5)  # a reserve under the largest count seen makes no sense


# -- the gate --------------------------------------------------------------------------------------------------------

def test_faster_than_needs_the_median_and_the_upper_end_below_1():
    assert SC.faster_than(0.8, 0.85) is True
    assert SC.faster_than(0.98, 1.0) is False    # the upper end must be below 1, not at it
    assert SC.faster_than(1.01, 0.99) is False
    assert SC.faster_than(float("nan"), 0.9) is False
    assert SC.faster_than(0.9, float("nan")) is False
    assert SC.faster_than(None, 0.9) is False


def test_no_gate_row_fails_every_leg_and_the_scene_fails_the_gate():
    row = SC.no_gate_row("stump")
    assert row == {"unit": "stump", "faster_ci_upper_below_1": 0.0, "quality_level_holds": 0.0,
                   "no_view_under_floor": 0.0}
    sys.path.insert(0, str(IDEA.parent / "_shared"))
    from gate_spec import Criterion, GateSpec
    spec = GateSpec(quantifier="every", unit="scene",
                    criteria=(Criterion("faster_ci_upper_below_1", "==", 1), Criterion("quality_level_holds", "==", 1),
                              Criterion("no_view_under_floor", "==", 1)),
                    quantifier_phrase="in every scene", min_units=4)
    good = [35.0] * 96
    rows = [SC.scene_gate_row(s, 0.8, 0.85, good, LEVEL) for s in ("bonsai", "truck", "garden")]
    result = spec.evaluate(rows + [row], expected=4)
    assert result.verdict == "FAIL" and result.failing_units == ("stump",) and result.passed == 3
    assert spec.evaluate(rows + [SC.scene_gate_row("stump", 0.8, 0.85, good, LEVEL)], expected=4).verdict == "PASS"


def test_count_problems_without_a_gated_arm_checks_no_range():
    full = {"full": 96, "twin": 96}
    assert SC.count_problems("stump", 32, 96, {"twin": 32}, full, ["full", "twin"], ["twin"], None) == []
    assert SC.count_problems("stump", 32, 96, {"twin": 30}, full, ["full", "twin"], ["twin"], None) != []


def test_scene_gate_row_needs_all_three_legs():
    good = [35.0] * 90 + [27.0] * 6
    row = SC.scene_gate_row("garden", 0.8, 0.85, good, LEVEL)
    assert row == {"unit": "garden", "faster_ci_upper_below_1": 1.0, "quality_level_holds": 1.0,
                   "no_view_under_floor": 1.0}
    assert SC.scene_gate_row("garden", 0.98, 1.01, good, LEVEL)["faster_ci_upper_below_1"] == 0.0
    assert SC.scene_gate_row("garden", float("nan"), 0.9, good, LEVEL)["faster_ci_upper_below_1"] == 0.0
    assert SC.scene_gate_row("garden", 0.8, 0.85, [35.0] * 86 + [27.0] * 10, LEVEL)["quality_level_holds"] == 0.0
    assert SC.scene_gate_row("garden", 0.8, 0.85, [35.0] * 95 + [24.0], LEVEL)["no_view_under_floor"] == 0.0


def test_validity_words_and_the_gate_sentence():
    validity = {"a": True, "b": None, "c": False}
    assert SC.validity_broken(validity, "quick") == ["c"]
    assert SC.validity_broken(validity, "full") == ["b", "c"]
    assert SC.validity_text(validity) == "a yes, b not run (quick), c NO"
    quick = SC.gate_sentence("quick", [], verdict="PASS", passed=1, total=1, detail="x")
    assert "not judged" in quick and "PASS" not in quick
    broken = SC.gate_sentence("full", ["c"], verdict="PASS", passed=4, total=4, detail="x")
    assert "not judged" in broken and "PASS" not in broken
    full = SC.gate_sentence("full", [], verdict="FAIL", passed=3, total=4, detail="x")
    assert "FAIL" in full and "3 of 4 scenes" in full and "not judged" not in full
