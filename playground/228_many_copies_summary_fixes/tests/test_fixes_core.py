"""Idea 228 - tests of fixes_core.py's pure rules on small hand-made rows (no file read, no GPU, no tool)."""
import math
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
import fixes_core as CORE  # noqa: E402

NAN = float("nan")


def test_arm_names_map_the_live_arm_and_keep_unknown_names():
    assert CORE.arm_name("obj_frustum") == "live_frustum"
    assert CORE.arm_name("obj_frustum_pyr") == "live_hiz"
    assert CORE.arm_name("shared") == "shared"
    assert CORE.arm_name("mystery_arm") == "mystery_arm"


def test_median_of_odd_even_empty_and_non_finite_values():
    assert CORE.median([3.0, 1.0, 2.0]) == 2.0
    assert CORE.median([4.0, 1.0, 3.0, 2.0]) == 2.5
    assert CORE.median([5.0, NAN, 1.0]) == 3.0
    assert math.isnan(CORE.median([]))
    assert math.isnan(CORE.median([NAN]))


def test_timed_rows_skip_comment_lines_and_keep_only_timed_rounds():
    lines = ["# recorded by the tool", "arm,phase,frame_ns", "shared,warmup,9", "shared,timed,10", "# end"]
    rows = CORE.timed_rows(lines)
    assert len(rows) == 1 and rows[0]["arm"] == "shared" and rows[0]["frame_ns"] == "10"


def test_run_medians_names_each_arm_and_takes_the_median_of_its_rounds():
    rows = [{"arm": "obj_frustum", "frame_ns": "100"}, {"arm": "obj_frustum", "frame_ns": "300"},
            {"arm": "shared", "frame_ns": "50"}]
    assert CORE.run_medians(rows) == {"live_frustum": 200.0, "shared": 50.0}


def test_selected_runs_drops_cold_runs_and_other_sizes_and_limits_paths():
    runs = {
        "a": {"size": "S160", "path": "p2", "seed": 7, "cold": False, "csv": "a.csv"},
        "b": {"size": "S160", "path": "p1", "seed": 1337, "cold": False, "csv": "b.csv"},
        "c": {"size": "S160", "path": "p1", "seed": 7, "cold": True, "csv": "c.csv"},
        "d": {"size": "S640", "path": "p1", "seed": 1337, "cold": False, "csv": "d.csv"},
        "e": {"size": "S999", "path": "p1", "seed": 1337, "cold": False, "csv": "e.csv"},
    }
    full = CORE.selected_runs(runs, ["S160", "S640"], None)
    assert [(r["size"], r["path"], r["seed"]) for r in full] == [
        ("S160", "p1", 1337), ("S160", "p2", 7), ("S640", "p1", 1337)]
    quick = CORE.selected_runs(runs, ["S160", "S640"], 1)
    assert [(r["size"], r["path"]) for r in quick] == [("S160", "p1"), ("S640", "p1")]


def test_path_medians_take_the_median_over_the_seed_models():
    entries = [("S160", 1337, "p1", {"shared": 10.0, "live_frustum": 20.0}),
               ("S160", 2024, "p1", {"shared": 30.0, "live_frustum": 25.0}),
               ("S160", 7, "p1", {"shared": 20.0, "live_frustum": 40.0})]
    fs = CORE.frame_table(entries)["S160"]
    assert set(fs) == {1337, 2024, 7}
    assert CORE.path_medians(fs, "shared") == {"p1": 20.0}
    assert CORE.path_medians(fs, "live_frustum") == {"p1": 25.0}


def test_wins_against_live_frustum_count_the_live_arm_by_its_summary_name():
    fs = {1337: {"p1": {"shared": 10.0, "live_frustum": 20.0},
                 "p2": {"shared": 30.0, "live_frustum": 20.0},
                 "p3": {"shared": 20.0, "live_frustum": 20.0}}}
    assert CORE.wins(fs, "live_frustum") == {"won": 1, "total": 3, "lost": ["p2", "p3"]}
    assert CORE.wins(fs, "live") == {"won": 0, "total": 0, "lost": []}   # the old name matches no path (defect 1)


def test_win_count_from_raw_rows_uses_the_live_name():
    entries = [("S160", 1337, "p1", CORE.run_medians([{"arm": "obj_frustum", "frame_ns": "20"},
                                                      {"arm": "shared", "frame_ns": "10"}])),
               ("S160", 1337, "p2", CORE.run_medians([{"arm": "obj_frustum", "frame_ns": "20"},
                                                      {"arm": "shared", "frame_ns": "30"}]))]
    fs = CORE.frame_table(entries)["S160"]
    assert CORE.wins(fs, "live_frustum") == {"won": 1, "total": 2, "lost": ["p2"]}


def test_a_tie_is_not_a_win():
    fs = {1337: {"p1": {"shared": 20.0, "whole": 20.0}}}
    assert CORE.wins(fs, "whole") == {"won": 0, "total": 1, "lost": ["p1"]}


def test_empty_path_and_path_without_the_base_are_not_counted():
    fs = {1337: {"p1": {"shared": 10.0, "live_frustum": 20.0},
                 "p8": {"shared": 5.0},
                 "p9": {}}}
    assert CORE.wins(fs, "live_frustum") == {"won": 1, "total": 1, "lost": []}
    assert CORE.path_medians(fs, "shared") == {"p1": 10.0, "p8": 5.0}
    assert CORE.wins({}, "whole") == {"won": 0, "total": 0, "lost": []}
    assert CORE.seed_median_ratios({}, "whole") == {}


def test_seed_median_ratios_per_seed_over_paths_and_skip_a_zero_base():
    fs = {1337: {"p1": {"shared": 10.0, "whole": 20.0}, "p2": {"shared": 30.0, "whole": 20.0},
                 "p3": {"shared": 5.0, "whole": 0.0}}}
    assert CORE.seed_ratios(fs[1337], "whole") == [0.5, 1.5]
    assert CORE.seed_median_ratios(fs, "whole") == {"1337": 1.0}


def test_consistency_just_inside_the_limit_passes():
    rows = CORE.consistency_rows("S160", "whole", {"1337": 1.0}, {"1337": 1.00009}, 0.0001)
    assert len(rows) == 1 and rows[0]["ok"] is True


def test_consistency_at_exactly_the_limit_passes():
    rows = CORE.consistency_rows("S160", "whole", {"1337": 1.0}, {"1337": 1.0001}, 0.0001)
    assert rows[0]["ok"] is True


def test_consistency_just_outside_the_limit_fails():
    rows = CORE.consistency_rows("S160", "whole", {"1337": 1.0}, {"1337": 1.00011}, 0.0001)
    assert rows[0]["ok"] is False and rows[0]["diff"] > 0.0001


def test_consistency_missing_seed_or_non_finite_value_is_a_mismatch():
    rows = CORE.consistency_rows("S640", "live_frustum", {"1337": 1.0, "2024": 2.0}, {"1337": 1.0}, 0.0001)
    assert [r["seed"] for r in rows] == ["1337", "2024"]
    assert rows[0]["ok"] is True and rows[1]["ok"] is False and rows[1]["diff"] == float("inf")
    assert CORE.largest_difference(rows) == float("inf")
    nan_rows = CORE.consistency_rows("S640", "whole", {"7": 1.0}, {"7": NAN}, 0.0001)
    assert nan_rows[0]["ok"] is False


def test_largest_difference_is_nan_without_rows():
    assert math.isnan(CORE.largest_difference([]))
    assert CORE.largest_difference([{"diff": 0.5}, {"diff": 0.25}]) == 0.5


def test_recorded_seed_medians_read_the_record_and_an_arm_without_a_record_gives_nothing():
    record = {"whole": {"per_seed": {"1337": {"median": 0.5}, "7": {"median": 1.25}}}}
    assert CORE.recorded_seed_medians(record, "whole") == {"1337": 0.5, "7": 1.25}
    assert CORE.recorded_seed_medians(record, "tables_168") == {}
    assert CORE.recorded_seed_medians({}, "whole") == {}


def test_hole_totals_sum_the_bands_and_an_arm_without_rows_is_absent():
    lines = ["arm,band,visible_px,hidden_px", "shared,near,100,4", "", "shared,far,50,1", "shared_fixed2,near,100,0"]
    totals = CORE.hole_totals(lines)
    assert totals["shared"] == {"visible_px": 150.0, "hidden_px": 5.0}
    assert "tables_168" not in totals
    assert CORE.HOLE_ARM_TABLES == "tables_168" and CORE.NOT_RECORDED == "not recorded"
    assert math.isclose(CORE.hole_share(totals["shared"]), 5.0 / 150.0)
    assert math.isnan(CORE.hole_share({"visible_px": 0.0, "hidden_px": 0.0}))


def test_stage_limit_problems_flag_a_timeout_that_is_not_twice_the_estimate():
    assert CORE.stage_limit_problems({"rescore": {"estimate_min": 3, "timeout_s": 360}}) == []
    assert CORE.stage_limit_problems({"rescore": {"estimate_min": 3, "timeout_s": 300}})
    assert CORE.stage_limit_problems({"rescore": {"estimate_min": 0, "timeout_s": 0}})


def test_empty_pins_lists_blank_values_only():
    assert CORE.empty_pins({"x": "", "y": "   ", "z": "abc"}) == ["x", "y"]
    assert CORE.empty_pins({"z": "abc"}) == []
