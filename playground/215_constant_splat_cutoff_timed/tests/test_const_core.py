"""Tests of idea 215's pure helpers: the cut and clip, the tool's argument rules (with the lean arm), the level read
with its count and range, the per-view ratio, the seeded bootstrap, the anchor against idea 202's record (key sums and
quality), the render and timing checks, the count check, the shell-median check, the angle floor, the validity words,
the part savings, the shells a FAIL names, the gate sentence, the angles and the PNG writer. Small and deterministic:
no GPU, no built tool, no files written, no numpy random numbers."""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import const_core as CC  # noqa: E402


def test_the_three_cut_amounts_are_idea_202s():
    assert CC.CUT_AMOUNTS == {"const_m00": 0.0, "const_d05": 0.05, "const_d10": 0.10, "const_d15": 0.15}


def test_cut_value_lowers_the_median_and_clips_to_the_unit_interval():
    assert CC.cut_value(0.5, 0.05) == pytest.approx(0.45)
    assert CC.cut_value(0.02, 0.05) == 0.0
    assert CC.cut_value(1.2, 0.0) == 1.0
    assert CC.cut_value(0.3, 0.0) == pytest.approx(0.3)


def test_cut_value_refuses_a_negative_or_infinite_amount():
    with pytest.raises(ValueError):
        CC.cut_value(0.5, -0.1)
    with pytest.raises(ValueError):
        CC.cut_value(0.5, float("inf"))


def test_arm_args_build_the_tool_arguments_in_order():
    args = CC.arm_args([("full", "none"), ("full_lean", "lean"), ("const_inf", "inf"), ("const_d05", "cut:0.05")],
                       [0.4, 0.5, 0.6])
    assert args == ["--arm", "full=none", "--arm", "full_lean=lean", "--arm", "const_inf=inf",
                    "--arm", "const_d05=cut:0.05"]


def test_arm_kinds_include_the_lean_full_sort():
    assert CC.SPEC_KINDS == ("none", "lean", "inf", "cut")
    assert CC.arm_args([("full", "none"), ("full_lean", "lean")]) == ["--arm", "full=none", "--arm", "full_lean=lean"]


@pytest.mark.parametrize("arms, medians", [
    ([], []),
    ([("const_d05", "cut:0.05"), ("full", "none")], [0.5]),       # first arm must be the baseline
    ([("full", "none"), ("full", "inf")], []),                    # names unique
    ([("none", "none")], []),                                     # 'none' is reserved
    ([("full", "none"), ("c", "cut:0.1")], []),                   # cut needs the shell medians
    ([("full", "none"), ("c", "cut:-0.1")], [0.5]),               # cut amount >= 0
    ([("full", "none"), ("c", "blur:1")], [0.5]),                 # unknown spec
    ([("full", "none"), ("c", "none:1")], [0.5]),                 # none takes no value
    ([("full", "none"), ("c", "lean:1")], [0.5]),                 # lean takes no value
    ([("full", "none"), ("c", "inf:2")], [0.5]),                  # inf takes no value
    ([("full_lean", "lean"), ("full", "none")], [0.5]),           # lean cannot be the baseline
])
def test_arm_args_refuse_a_broken_arm_list(arms, medians):
    with pytest.raises(ValueError):
        CC.arm_args(arms, medians)


def test_share_at_db_counts_views_at_or_above_the_level_and_nan_as_below():
    psnrs = [31.0, 29.0, float("nan"), 35.0]
    assert CC.share_at_db(psnrs, 30.0) == pytest.approx(0.5)
    assert CC.share_at_db(psnrs, 25.0) == pytest.approx(0.75)  # 31, 29 and 35 are >= 25; the NaN view is not
    assert math.isnan(CC.share_at_db([], 30.0))


def test_view_medians_drop_the_warm_up_repeat():
    rows = [
        {"view_id": "1", "repeat": "0", "arm": "full", "total_ns": "900"},  # warm-up, dropped
        {"view_id": "1", "repeat": "1", "arm": "full", "total_ns": "100"},
        {"view_id": "1", "repeat": "2", "arm": "full", "total_ns": "300"},
        {"view_id": "1", "repeat": "3", "arm": "full", "total_ns": "200"},
    ]
    assert CC.view_medians(rows, warm_repeats=1) == {(1, "full"): 200.0}


def test_ratio_table_is_the_arm_over_the_full_sort_per_view():
    per_view = {(1, "full"): 100.0, (1, "const_d05"): 80.0, (2, "full"): 200.0, (2, "const_d05"): 150.0}
    ratios = CC.ratio_table(per_view, "full")
    assert ratios["const_d05"] == pytest.approx([0.8, 0.75])
    assert "full" not in ratios


def test_bootstrap_is_seeded_and_brackets_the_median():
    values = [0.70, 0.72, 0.75, 0.78, 0.80, 0.81, 0.83, 0.85]
    a = CC.split_bootstrap_ci(values, resamples=500, seed=21501)
    b = CC.split_bootstrap_ci(values, resamples=500, seed=21501)
    assert a == b
    lo, hi = a
    assert lo <= CC.median(values) <= hi
    assert lo < hi


def test_bootstrap_of_equal_values_is_a_point():
    assert CC.split_bootstrap_ci([0.9] * 20, resamples=100, seed=1) == (0.9, 0.9)


def test_removal_pct_and_the_anchor_against_idea_202s_record():
    full = 28727335.0
    record = {"full_keys": 28727335,
              "removal_pct": {"const_m00": 27.92, "const_d05": 37.47, "const_d10": 47.38, "const_d15": 57.17}}
    sums = {"full": full}
    for arm, pct in record["removal_pct"].items():
        sums[arm] = full * (1.0 - pct / 100.0)
    assert CC.anchor_problems(sums, record) == []
    assert CC.removal_pct(full * 0.6253, full) == pytest.approx(37.47, abs=1e-6)


def test_anchor_reports_a_changed_sum():
    record = {"full_keys": 100, "removal_pct": {"const_d05": 37.47}}
    problems = CC.anchor_problems({"full": 101.0, "const_d05": 63.0}, record)
    assert any("full sort keys" in p for p in problems)
    assert any("const_d05" in p for p in problems)


def test_angles_and_nearest_directions():
    assert CC.angle_deg((1, 0, 0), (0, 1, 0)) == pytest.approx(90.0)
    assert CC.angle_deg((1, 2, 3), (2, 4, 6)) == pytest.approx(0.0, abs=1e-6)
    # nearest old direction: (1,0,0) -> (1,0,0.1) is atan(0.1) = 5.7106 deg; (0,0,1) -> (1,0,0.1) is 84.289 deg
    smallest, med = CC.nearest_angles([(1, 0, 0), (0, 0, 1)], [(0, 1, 0), (1, 0, 0.1)])
    assert smallest == pytest.approx(5.7106, abs=1e-3)
    assert med == pytest.approx((5.7106 + 84.289) / 2.0, abs=1e-2)


def test_count_at_db_gives_the_count_behind_the_share():
    assert CC.count_at_db([31.0, 29.0, float("nan"), 35.0], 30.0) == (2, 4)
    assert CC.count_at_db([], 30.0) == (0, 0)


def test_wilson_interval_brackets_the_share_and_stays_in_the_unit_interval():
    lo, hi = CC.wilson_interval(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-3) and hi == pytest.approx(0.7634, abs=1e-3)
    lo, hi = CC.wilson_interval(812, 900)
    assert lo < 812 / 900 < hi and hi - lo < 0.05
    lo0, hi0 = CC.wilson_interval(0, 10)
    assert lo0 == pytest.approx(0.0, abs=1e-12) and 0.0 <= lo0 and 0.2 < hi0 < 0.4
    lo1, hi1 = CC.wilson_interval(10, 10)
    assert hi1 == pytest.approx(1.0, abs=1e-12) and hi1 <= 1.0 and 0.6 < lo1 < 0.8
    assert all(math.isnan(v) for v in CC.wilson_interval(0, 0))


def test_render_problems_flag_a_failed_render_and_a_missing_ok_column():
    good = [{"view_id": "1", "arm": "full", "ok": "1"}, {"view_id": "1", "arm": "c", "ok": "1"}]
    assert CC.render_problems(good) == []
    bad = [{"view_id": "1", "arm": "full", "ok": "1"}, {"view_id": "1", "arm": "c", "ok": "0"}]
    assert len(CC.render_problems(bad)) == 1 and "arm c" in CC.render_problems(bad)[0]
    assert len(CC.render_problems([{"view_id": "1", "arm": "full"}])) == 1  # an older tool: no ok column


def _timing_row(view, repeat, arm, keys, ok="1"):
    return {"view_id": str(view), "repeat": str(repeat), "arm": arm, "tile_keys": str(keys), "ok": ok,
            "total_ns": "100"}


QUALITY_TOY = [{"view_id": "1", "arm": "full", "tile_keys": "100"}, {"view_id": "1", "arm": "c", "tile_keys": "60"}]


def test_timing_problems_are_empty_when_every_frame_is_ok_and_the_keys_match():
    rows = [_timing_row(1, r, a, k) for r in (0, 1) for a, k in (("full", 100), ("c", 60))]
    assert CC.timing_problems(rows, QUALITY_TOY, ["full", "c"]) == []


def test_timing_problems_flag_a_failed_frame():
    rows = [_timing_row(1, 0, "full", 100), _timing_row(1, 0, "c", 60, ok="0")]
    problems = CC.timing_problems(rows, QUALITY_TOY, ["full", "c"])
    assert len(problems) == 1 and "ok != 1" in problems[0]


def test_timing_problems_flag_keys_that_differ_from_the_quality_pass():
    rows = [_timing_row(1, 0, "full", 100), _timing_row(1, 0, "c", 61)]
    problems = CC.timing_problems(rows, QUALITY_TOY, ["full", "c"])
    assert len(problems) == 1 and "differ in tile keys" in problems[0]


def test_timing_problems_flag_a_missing_arm_and_an_unknown_cell():
    problems = CC.timing_problems([_timing_row(1, 0, "full", 100)], QUALITY_TOY, ["full", "c"])
    assert any("never timed" in p for p in problems)
    assert any("exactly once" in p for p in problems)
    rows = [_timing_row(1, 0, "full", 100), _timing_row(1, 0, "c", 60), _timing_row(2, 0, "full", 100),
            _timing_row(2, 0, "c", 60)]
    assert any("no quality cell" in p for p in CC.timing_problems(rows, QUALITY_TOY, ["full", "c"]))


def test_count_problems_are_empty_when_every_count_is_the_fresh_view_count():
    assert CC.count_problems(900, {"g": 900, "twin": 900}, {"full": 900, "g": 900, "twin": 900},
                             ["full", "g", "twin"], ["g", "twin"], (0.8, 0.9)) == []


def test_an_empty_or_short_ratio_list_is_a_validity_problem():
    quality = {"full": 900, "g": 900, "twin": 900}
    arms = ["full", "g", "twin"]
    assert any("g: 0 views" in p for p in CC.count_problems(900, {"twin": 900}, quality, arms, ["g", "twin"],
                                                           (float("nan"), float("nan"))))
    assert any("twin: 899 views" in p for p in CC.count_problems(900, {"g": 900, "twin": 899}, quality, arms,
                                                                ["g", "twin"], (0.8, 0.9)))
    assert any("not finite" in p for p in CC.count_problems(900, {"g": 900, "twin": 900}, quality, arms,
                                                           ["g", "twin"], (0.8, float("nan"))))
    short = {"full": 900, "g": 898, "twin": 900}
    assert any("g: 898 quality rows" in p for p in CC.count_problems(900, {"g": 900, "twin": 900}, short, arms,
                                                                    ["g", "twin"], (0.8, 0.9)))
    assert any("no fresh views" in p for p in CC.count_problems(0, {}, {}, arms, ["g"], (0.8, 0.9)))


def test_median_problems_compare_the_recomputed_medians_with_the_config():
    assert CC.median_problems({0: 0.5, 1: 0.6}, [0.5, 0.6]) == []
    assert CC.median_problems({0: 0.5, 1: 0.6 + 5e-10}, [0.5, 0.6]) == []
    assert len(CC.median_problems({0: 0.5, 1: 0.6000001}, [0.5, 0.6])) == 1
    assert len(CC.median_problems({0: 0.5}, [0.5, 0.6])) == 1          # a shell is missing
    assert len(CC.median_problems({0: float("nan"), 1: 0.6}, [0.5, 0.6])) == 1


RECORD_Q = {"arm": "const_d05", "psnr_db": 30.0, "share": 0.9061, "worst_db": 25.13, "share_tolerance": 0.0001,
            "worst_db_tolerance": 0.01}


def test_anchor_quality_matches_idea_202s_record_at_280_of_309_views():
    psnrs = [31.0] * 280 + [29.0] * 28 + [25.13]
    assert len(psnrs) == 309
    assert CC.anchor_quality_problems(psnrs, RECORD_Q) == []


def test_anchor_quality_reports_a_changed_share_or_worst_view():
    one_less = [31.0] * 279 + [29.0] * 29 + [25.13]
    assert any("share" in p for p in CC.anchor_quality_problems(one_less, RECORD_Q))
    worse = [31.0] * 280 + [29.0] * 28 + [24.90]
    assert any("worst view" in p for p in CC.anchor_quality_problems(worse, RECORD_Q))
    with_nan = [31.0] * 280 + [29.0] * 28 + [float("nan")]
    assert any("worst view" in p for p in CC.anchor_quality_problems(with_nan, RECORD_Q))
    assert len(CC.anchor_quality_problems([], RECORD_Q)) == 1


def test_angle_floor():
    assert CC.angle_floor_ok(None, 0.5) is None
    assert CC.angle_floor_ok(0.5, 0.5) is True
    assert CC.angle_floor_ok(0.49, 0.5) is False
    assert CC.angle_floor_ok(float("nan"), 0.5) is False


def test_validity_words_never_turn_a_line_that_was_not_run_into_yes():
    validity = {"pins_match": True, "anchor_equal_202": None, "full_twin_within_tolerance": False}
    text = CC.validity_text(validity)
    assert "pins_match yes" in text
    assert "anchor_equal_202 not run (quick)" in text
    assert "full_twin_within_tolerance NO" in text
    assert CC.validity_broken(validity, "quick") == ["full_twin_within_tolerance"]
    assert CC.validity_broken(validity, "full") == ["anchor_equal_202", "full_twin_within_tolerance"]
    assert CC.validity_broken({"pins_match": True}, "full") == []


def test_part_savings_name_the_part_the_saving_comes_from():
    base = {"frustum_ns": 10.0, "emit_ns": 40.0, "sort_ns": 30.0, "blend_ns": 20.0}
    arm = {"frustum_ns": 10.0, "emit_ns": 30.0, "sort_ns": 15.0, "blend_ns": 15.0}
    out = CC.part_savings(base, arm)
    assert out["total_saved_ns"] == pytest.approx(30.0)
    assert out["main_part"] == "sort_ns"
    assert out["share_pct"]["sort_ns"] == pytest.approx(50.0)
    assert out["share_pct"]["emit_ns"] == pytest.approx(100.0 / 3.0)
    assert out["share_pct"]["frustum_ns"] == pytest.approx(0.0)
    assert sum(out["share_pct"].values()) == pytest.approx(100.0)


def test_part_savings_name_no_part_when_nothing_is_saved():
    base = {"frustum_ns": 10.0, "emit_ns": 40.0, "sort_ns": 30.0, "blend_ns": 20.0}
    out = CC.part_savings(base, base)
    assert out["main_part"] is None
    slower = dict(base, emit_ns=50.0)
    assert CC.part_savings(base, slower)["main_part"] is None


def test_shells_missing_name_the_shells_a_fail_points_at():
    assert CC.shells_missing({"0": 0.9, "1": 1.02, "2": 0.95}, 1.0, need="below") == ["1"]
    assert CC.shells_missing({"0": 0.95, "1": 0.85, "2": 0.9}, 0.9, need="at_least") == ["1"]
    assert CC.shells_missing({"0": float("nan")}, 1.0, need="below") == ["0"]
    assert CC.shells_missing({"0": 0.9}, 1.0, need="below") == []
    with pytest.raises(ValueError):
        CC.shells_missing({"0": 0.9}, 1.0, need="above")


def test_gate_sentence_states_no_result_in_quick_or_with_a_broken_validity_line():
    quick = CC.gate_sentence("quick", [], verdict="PASS", faster=True, holds=True, detail="numbers.")
    assert "not judged" in quick and "PASS" not in quick and "numbers." in quick
    broken = CC.gate_sentence("full", ["parity_exact"], verdict="PASS", faster=True, holds=True, detail="numbers.")
    assert "not judged" in broken and "parity_exact" in broken and "PASS" not in broken
    judged = CC.gate_sentence("full", [], verdict="FAIL", faster=True, holds=False, detail="numbers.")
    assert "deciding: FAIL" in judged and "not judged" not in judged
    assert "range below 1: yes" in judged and "fresh views: no" in judged


def test_png_writer_has_a_signature_and_the_size_in_its_header():
    rgb = [0.0, 0.5, 1.0] * (4 * 2)  # 4 x 2 pixels
    data = CC.png_bytes(rgb, 4, 2)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (4, 2)


def test_png_writer_refuses_a_size_mismatch():
    with pytest.raises(ValueError):
        CC.png_bytes([0.0] * 5, 2, 2)
