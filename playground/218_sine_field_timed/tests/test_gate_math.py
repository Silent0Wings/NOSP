"""Idea 218: the gate arithmetic (option A), the time by part and the quick projection. Small, deterministic, no GPU."""
from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import gate_math as GM  # noqa: E402


def test_frame_time_is_max_of_gpu_and_submit_plus_decide():
    assert GM.frame_ns(100.0, 80.0, 5.0) == 105.0
    assert GM.frame_ns(70.0, 90.0, 5.0) == 95.0


def test_per_view_value_is_the_median_of_rounds():
    rounds = {"field": {"v0": [1.0, 9.0, 2.0]}}
    got = GM.per_view_median(rounds)
    assert got["field"]["v0"] == 2.0


def _rows():
    rows = []
    for view in ("0", "1"):
        for arm, gpu in (("field", 100.0), ("sine", 90.0)):
            for rnd in range(3):
                rows.append({"view": view, "arm": arm, "round": str(rnd), "gpu_ns": str(gpu + rnd), "submit_ns": "50",
                             "decide_ns": "4"})
    return rows


def test_rows_become_frames_and_parts():
    frames = GM.rows_to_frames(_rows())
    assert frames["frame"]["sine"]["0"] == [94.0, 95.0, 96.0]
    assert frames["decide_ns"]["field"]["1"] == [4.0, 4.0, 4.0]
    per_view = {part: GM.per_view_median(frames[part]) for part in frames}
    parts = GM.time_parts(per_view, "field")
    assert parts["gpu_ns"] == 101.0 and parts["submit_ns"] == 50.0 and parts["decide_ns"] == 4.0
    assert parts["frame_ns"] == 105.0 and parts["bound_by"] == "gpu"
    assert abs(parts["share_decide"] - 4.0 / 105.0) < 1e-12


def test_rounds_complete_names_a_short_arm():
    rows = _rows()
    assert GM.rounds_complete(rows, ["field", "sine"], 2, 3) == []
    assert GM.rounds_complete(rows[:-1], ["field", "sine"], 2, 3) == ["sine"]
    assert GM.rounds_complete(rows, ["field", "whole"], 2, 3) == ["whole"]


def test_ratios_need_positive_denominators_and_keep_view_order():
    assert GM.ratios({"9": 2.0, "10": 3.0}, {"9": 1.0, "10": 2.0}) == [2.0, 1.5]      # view 9 before view 10
    try:
        GM.ratios({"a": 1.0}, {"a": 0.0})
    except ValueError:
        return
    raise AssertionError("a zero denominator must be refused")


def test_bootstrap_is_deterministic_and_brackets_the_median():
    vals = [0.9 + 0.001 * i for i in range(30)]
    a = GM.bootstrap_median(vals, 200, 7, "s")
    b = GM.bootstrap_median(vals, 200, 7, "s")
    assert a == b
    mid, lo, hi = a
    assert lo <= mid <= hi
    assert GM.bootstrap_median([1.25], 50, 7, "s") == (1.25, 1.25, 1.25)


def test_seed_cell_takes_the_worst_seed_and_the_largest_upper_end():
    cell = GM.seed_cell({"1337": [0.95] * 20, "2024": [1.01] * 20}, 50, 3, "c")
    assert cell["worst_seed"] == "2024" and cell["worst_median"] == 1.01 and cell["upper_max"] == 1.01
    try:
        GM.seed_cell({"1337": [1.0]}, 10, 3, "c", expected_seeds=3)
    except ValueError:
        return
    raise AssertionError("a full run with a missing seed must be refused")


def test_extra_skip_takes_the_worst_seed():
    got = GM.extra_skip_pp({"1337": 0.40, "2024": 0.38}, {"1337": 0.30, "2024": 0.35})
    assert abs(got["worst_pp"] - 3.0) < 1e-9
    assert got["worst_seed"] == "2024"


def test_option_a_pass_rule():
    good = {"unit": "u", "ratio_median": 1.01, "ratio_upper": 1.012, "whole_ratio_median": 0.8, "whole_ratio_upper": 0.85,
            "extra_skip_pp": 0.5}
    slow = dict(good, ratio_median=1.02, ratio_upper=1.03)
    upper_only = dict(good, ratio_upper=1.016)
    no_more_skipped = dict(good, extra_skip_pp=0.0)
    not_faster_than_whole = dict(good, whole_ratio_upper=1.0)
    missing = {k: v for k, v in good.items() if k != "whole_ratio_median"}
    assert GM.passes_option_a(good) is True
    for row in (slow, upper_only, no_more_skipped, not_faster_than_whole, missing):
        assert GM.passes_option_a(row) is False


def test_statue_row_reads_both_ratios():
    f = {"worst_median": 1.0, "upper_max": 1.01, "worst_seed": "7"}
    w = {"worst_median": 0.8, "upper_max": 0.82, "worst_seed": "7"}
    row = GM.statue_row("lucy_2m5", f, w, {"worst_pp": 2.5})
    assert row == {"unit": "lucy_2m5", "ratio_median": 1.0, "ratio_upper": 1.01, "whole_ratio_median": 0.8,
                   "whole_ratio_upper": 0.82, "extra_skip_pp": 2.5, "worst_seed": "7"}
    assert set(GM.ROW_KEYS) <= set(row)


def test_aa_check_on_medians():
    near = [1.0 + 0.0005 * (i % 3 - 1) for i in range(40)]
    cell = GM.seed_cell({"1337": near}, 100, 3, "aa")
    assert GM.aa_ok(cell, 0.0025, 0.005) is True
    far = GM.seed_cell({"1337": [1.05] * 40}, 100, 3, "aa")
    assert GM.aa_ok(far, 0.0025, 0.005) is False


def test_skipped_share_from_drawn_triangles():
    assert abs(GM.skipped_share(300.0, 1000.0) - 0.7) < 1e-12


def test_pass_time_by_difference():
    # every frame: draw 80 + pass 40 = 120; cached with a rescoring on a quarter of the frames: 80 + 10 = 90
    assert abs(GM.pass_ns(120.0, 90.0, 0.25) - 40.0) < 1e-9
    assert GM.pass_ns(120.0, 120.0, 1.0) is None


def test_profile_lines_are_parsed():
    lines = ["[x218] noise", 'PROFILE_META renderer="x" units=5',
             'PROFILE name=draw_only gpu_us=76.50 wall_us=81.39 gpu_minus_draw_us=0.00 what="the list, drawn again"',
             'PROFILE name=vertex_side gpu_us=133.46 gpu_minus_draw_us=56.95 what="a pass"']
    rows = GM.parse_profile(lines)
    assert [r["name"] for r in rows] == ["draw_only", "vertex_side"]
    assert rows[1]["gpu_us"] == 133.46 and rows[1]["gpu_minus_draw_us"] == 56.95


def _measured(ratio):
    return {"ratio": ratio, "field_ns": 100.0, "whole_ns": 200.0, "units": 10.0, "triangles": 1000.0,
            "rescoring_rate": 0.1, "sine_pass_ns": 300.0, "field_pass_ns": 100.0, "field_skip": 0.5}


def test_quick_projection_uses_the_measured_ratio_for_measured_statues():
    proj = GM.project_quick({"armadillo": _measured(1.10), "dragon_res1": _measured(0.90)}, {}, 1.015)
    assert proj["losers"] == ["armadillo"]
    assert proj["loses_on_most"] is False            # 1 of 2 is not most
    proj = GM.project_quick({"armadillo": _measured(1.10), "dragon_res1": _measured(1.02)}, {}, 1.015)
    assert proj["loses_on_most"] is True             # 2 of 2


def test_quick_projection_of_a_statue_that_was_not_timed():
    # rates from the measured statue: 20 ns of extra pass per unit, a rescoring on a tenth of the frames, 0.2 ns of
    # draw per triangle, field = half of whole, 0.2 ns saved per skipped triangle
    other = {"units": 20.0, "triangles": 2000.0, "extra_skip": 0.05}
    proj = GM.project_quick({"armadillo": _measured(1.10)}, {"lucy_2m5": other}, 1.015)
    lucy = proj["statues"]["lucy_2m5"]
    assert abs(lucy["field_ns"] - 200.0) < 1e-9
    assert abs(lucy["extra_pass_ns_per_frame"] - 40.0) < 1e-9
    assert abs(lucy["saved_draw_ns_per_frame"] - 20.0) < 1e-9
    assert abs(lucy["ratio"] - 1.1) < 1e-9
    assert proj["loses_on_most"] is True
    better = GM.project_quick({"armadillo": _measured(1.10)}, {"lucy_2m5": dict(other, extra_skip=0.30)}, 1.015)
    assert abs(better["statues"]["lucy_2m5"]["ratio"] - 0.6) < 1e-9
    assert better["loses_on_most"] is False          # 1 of 2
    assert better["measured"] == ["armadillo"] and better["projected"] == ["lucy_2m5"]


def test_quick_projection_needs_the_pass_times_to_project():
    m = dict(_measured(1.0), sine_pass_ns=None)
    try:
        GM.project_quick({"armadillo": m}, {"lucy_2m5": {"units": 1.0, "triangles": 1.0, "extra_skip": 0.0}}, 1.015)
    except ValueError:
        return
    raise AssertionError("a projection without pass times must be refused")
