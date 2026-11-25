"""The fair-timing rules, the verdict table's words, the validity rule, the cooldown rule and the watched runner, on
made-up numbers. Nothing here measures anything."""
from __future__ import annotations

import sys

import numpy as np
import pytest

import flow_common as fc
import gate_math as G
import report as RP
import timed_run
import timing_rule as T


# ---- the verdict table's words ----------------------------------------------------------------------------------------

def test_verdict_words_follow_the_plan():
    assert G.verdict_label(0.90, 0.96, 0.93, 0.92) == "holds"          # upper end below 1, most of the recorded gain kept
    assert G.verdict_label(0.97, 0.995, 0.985, 0.90) == "shrinks"      # holds, but under half the recorded 10 %
    assert G.verdict_label(0.98, 1.01, 0.995, 0.95) == "gone"          # the range contains 1
    assert G.verdict_label(1.0, 1.02, 1.01, 0.95) == "gone"            # 1 is inside (lower end not above 1)
    assert G.verdict_label(1.01, 1.05, 1.03, 0.95) == "reverses"
    assert G.verdict_label(0.90, 1.0, 0.95, 0.9) == "gone"             # an upper end of exactly 1 is not below 1
    assert G.verdict_label(0.90, 0.96, 0.93, None) == "holds"          # no recorded ratio: cannot shrink
    assert G.verdict_label(0.90, 0.96, 0.93, 1.01) == "holds"          # the record showed no gain: any GPU gain holds
    assert G.verdict_label(float("nan"), 0.9, 0.8, 0.9) == "not feasible"
    assert G.count_labels(["holds", "gone", "holds"]) == {"holds": 2, "shrinks": 0, "gone": 1, "reverses": 0, "not feasible": 0}


def test_validity_is_a_measurement_rule_never_a_verdict_on_a_tree():
    assert G.validity(0, [], [], [], 26) == {"valid": True, "reasons": []}
    v = G.validity(2, ["root/bunny"], ["root/x: the A/A control is 1.004"], ["power_end='0'"], 3)
    assert not v["valid"] and len(v["reasons"]) == 4
    assert not G.validity(0, [], [], [], 0)["valid"]


def test_estimate_and_timeouts():
    assert G.estimate_minutes(1_000_000, 0.0015, 2e9, 1e-6, 600) == pytest.approx((1500 + 2000 + 600) / 60)
    assert G.command_timeout_s(10.0, 900.0) == 900.0 and G.command_timeout_s(1000.0, 900.0) == 2000.0


def test_cooldown_rule_two_hours_then_fifty_minutes_unless_below_47_c():
    assert not G.cooldown_due(7199.0, 7200.0) and G.cooldown_due(7200.0, 7200.0)
    assert G.cooldown_done(0.0, 46.9, 3000.0, 47.0)            # cool: skipped at once
    assert not G.cooldown_done(100.0, 47.0, 3000.0, 47.0)      # 47 C is not below 47 C
    assert not G.cooldown_done(2999.0, None, 3000.0, 47.0)     # an unreadable temperature never cuts the wait short
    assert G.cooldown_done(3000.0, 70.0, 3000.0, 47.0)


def test_small_report_numbers():
    assert G.per_megaray_us(2073.6, 1920, 1080) == pytest.approx(1000.0)
    assert G.switch_us(900.0, 850.0) == 50.0 and G.switch_us(None, 1.0) is None
    assert RP.pct(0.97) == "3.0 % faster" and RP.pct(1.02) == "2.0 % slower" and RP.pct(None) == "n/a"
    row = G.gate_row("root/bunny", {"abs_error": 0.001, "half_width": 0.002}, 0, 0)
    assert row == {"unit": "root/bunny", "aa_abs_error": 0.001, "aa_half_width": 0.002, "picture_bad_rows": 0, "baseline_parity_bad": 0}


# ---- the timing statistic -----------------------------------------------------------------------------------------------

def test_pooled_ratio_and_the_direction_bootstrap():
    base = np.array([100.0, 100.0, 200.0, 200.0, 300.0, 300.0])
    arm = base * 0.9
    ci = T.ratio_ci(arm, base, [0, 0, 1, 1, 2, 2], 2000, 7)
    assert ci["ratio"] == pytest.approx(0.9) and ci["lower"] == pytest.approx(0.9) and ci["upper"] == pytest.approx(0.9)
    assert ci["groups"] == 3 and ci["views"] == 6
    again = T.ratio_ci(arm, base, [0, 0, 1, 1, 2, 2], 2000, 7)
    assert again == ci                                           # seeded: the same range every time
    noisy = base * np.array([0.8, 0.8, 1.0, 1.0, 0.9, 0.9])
    ci2 = T.ratio_ci(noisy, base, [0, 0, 1, 1, 2, 2], 4000, 7)
    assert ci2["lower"] < ci2["ratio"] < ci2["upper"] and 0.8 <= ci2["lower"] and ci2["upper"] <= 1.0
    with pytest.raises(ValueError):
        T.ratio_ci(arm, base, [0, 1], 10, 1)
    assert np.isnan(T.pooled_ratio(np.array([1.0]), np.array([0.0])))


def test_whole_directions_are_resampled_together():
    draws = T.split_bootstrap_draws(5, 100, 3)
    assert draws.shape == (100, 5) and draws.min() >= 0 and draws.max() <= 4
    assert (T.split_bootstrap_draws(5, 100, 3) == draws).all()


def test_aa_control_limits():
    a = np.full(40, 1000.0)
    groups = list(range(40))
    ok = T.aa_check(a, a * 1.001, groups, 1000, 1, 0.0025, 0.005)
    assert ok["ok"] and ok["abs_error"] == pytest.approx(0.001)
    off = T.aa_check(a, a * 1.004, groups, 1000, 1, 0.0025, 0.005)
    assert not off["ok"] and "A/A control" in T.aa_problem("root/bunny", off, 0.0025, 0.005)
    noisy = a * (1.0 + 0.2 * np.sin(np.arange(40)))
    wide = T.aa_check(a, noisy, groups, 1000, 1, 0.0025, 0.005)
    assert not wide["ok"] and wide["half_width"] > 0.005
    assert T.aa_problem("x", ok, 0.0025, 0.005) is None


def test_quantiles_in_microseconds_skip_unmeasured_samples():
    q = T.quantiles_us([1000.0, 2000.0, 3000.0, -1.0])
    assert q == {"p50": 2.0, "p95": pytest.approx(2.9), "p99": pytest.approx(2.98), "n": 3}
    assert T.quantiles_us([-1.0])["p50"] is None


HEADER = """# tool=nosp_x182_gpu_trace mode=time
# renderer=NVIDIA GeForce RTX 3080 Laptop GPU/PCIe/SSE2
# gl_version=4.3
# timer=GL_TIME_ELAPSED around one glDispatchCompute; glFinish before each query; results read after the view's last round
# order={order}
# warmup=5 repeats=20 order_seed=20261125 stream=8 stack=32 pool_mb=2048
# power_start=1 power_end=1 allow_battery=0
# adjacent_same_tree=0
# timed_frames=160
# triangle_bytes=238464 triangle_upload_ns=1000
# seconds=1.000
"""


def test_header_problems_name_what_makes_a_timing_unusable(tmp_path):
    path = tmp_path / "x_time.csv"
    path.write_text(HEADER.format(order=T.ORDER_RULE) + ",".join(T.TIME_COLUMNS) + "\n", encoding="utf-8")
    head = T.read_header(path)
    assert head["renderer"].startswith("NVIDIA GeForce RTX 3080") and head["order"] == T.ORDER_RULE and head["timed_frames"] == "160"
    assert T.header_problems(head, 20261125, "RTX 3080") == []
    assert len(T.header_problems(head, 1, "RTX 3080")) == 1
    bad = dict(head, power_end="0", adjacent_same_tree="2", order="rotate", renderer="AMD Radeon(TM) Graphics")
    probs = T.header_problems(bad, 20261125, "RTX 3080")
    assert len(probs) == 4 and any("AC power" in p for p in probs) and any("RTX 3080" in p for p in probs)
    assert T.read_time(path) == []
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        T.read_time(path)


def test_by_arm_needs_every_view_and_arm_once():
    rows = [{"view": v, "arm": a, "layout": "n32", "width": 1920, "height": 1080, "median_ns": 100.0 * (1 + v)}
            for v in (3, 4) for a in ("sah", "pick")]
    tab = T.by_arm(rows, [4, 3], ["sah", "pick"], "n32", (1920, 1080))
    assert list(tab["sah"]) == [500.0, 400.0]
    with pytest.raises(ValueError):
        T.by_arm(rows + [rows[0]], [3, 4], ["sah"], "n32", (1920, 1080))
    with pytest.raises(ValueError):
        T.by_arm(rows, [3, 5], ["sah"], "n32", (1920, 1080))
    assert T.by_arm(rows, [3], ["sah"], "n32", (1920, 1080))["sah"][0] == 400.0


# ---- the winner rows ----------------------------------------------------------------------------------------------------

def test_winner_row_one_mesh_and_many_meshes():
    one = RP.winner_row("56", "classifier / SAH", 0.996, "counted cost", [{"mesh": "bunny", "ratio": 1.0, "lower": 0.99, "upper": 1.01,
                                                                           "recorded": 0.996}], 1000, 1)
    assert one["label"] == "gone" and one["meshes"] == 1
    many = [{"mesh": f"m{i}", "ratio": 0.90 + 0.001 * i, "lower": 0.88, "upper": 0.95, "recorded": 0.9} for i in range(20)]
    row = RP.winner_row("81", "pick / SAH", 0.9, "CPU time", many, 2000, 1)
    assert row["label"] == "holds" and row["meshes"] == 20 and row["by_label"]["holds"] == 20
    assert row["lower"] <= row["ratio"] <= row["upper"] < 1.0
    none = RP.winner_row("47", "H1 / heuristic", None, "counted cost", [], 10, 1)
    assert none["label"] == "not feasible" and none["ratio"] is None
    text = "\n".join(RP.verdict_table([one, row, none], {"09": "not a traversal"}))
    assert "| 09 |" in text and "**holds**" in text and "**gone**" in text and "not feasible" in text


# ---- the watched runner -------------------------------------------------------------------------------------------------

def test_stall_watch_uses_log_growth():
    w = timed_run.StallWatch(10.0, 0.0)
    assert not w.update(0, 5.0) and not w.update(100, 9.0) and not w.update(100, 18.0)
    assert w.update(100, 19.5)
    assert not w.update(101, 30.0)


def test_run_returns_the_exit_code_and_refuses_others(tmp_path):
    ok = timed_run.run([sys.executable, "-c", "print('hello')"], log=tmp_path / "a.log", timeout_s=60, stall_s=60, what="echo")
    assert ok == 0 and "hello" in (tmp_path / "a.log").read_text()
    assert timed_run.run([sys.executable, "-c", "raise SystemExit(3)"], log=tmp_path / "b.log", timeout_s=60, stall_s=60, what="three",
                         ok_codes=(0, 3)) == 3
    with pytest.raises(fc.StepFailed):
        timed_run.run([sys.executable, "-c", "raise SystemExit(7)"], log=tmp_path / "c.log", timeout_s=60, stall_s=60, what="seven")
    with pytest.raises(fc.StepFailed):
        timed_run.run([sys.executable, "-c", "pass"], log=tmp_path / "d.log", timeout_s=0, stall_s=60, what="no time")


def test_run_stops_a_command_that_passes_its_timeout_or_stalls(tmp_path):
    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    with pytest.raises(timed_run.TimedOut):
        timed_run.run(sleeper, log=tmp_path / "t.log", timeout_s=2, stall_s=60, what="sleeper")
    with pytest.raises(timed_run.Stalled):
        timed_run.run(sleeper, log=tmp_path / "s.log", timeout_s=60, stall_s=2, what="silent")
