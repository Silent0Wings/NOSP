"""Idea 212: the pure rules of the batch arm, of the mean-frame gate and of the flow's checks (scripts/batch_core.py), on
synthetic rows. No GPU, no tool, no random draws. Each test names the rule it checks."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
SHARED = IDEA.parent / "_shared"
for _p in (SCRIPTS, SHARED):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import batch_core as B  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402


def _row(size, seed, path, arm, frame_ns, rounds=1):
    return [{"size": size, "seed": str(seed), "path": path, "arm": arm, "frame_ns": float(frame_ns)} for _ in range(rounds)]


def _rows(*groups):
    out = []
    for g in groups:
        out += g
    return out


# -- the mean statistic (the gate) and the median (reported) -----------------------------------------------------------

def test_mean_is_taken_over_the_timed_rows_of_a_path_and_seed():
    # Rows are the timed samples only (the flow drops the warm-up rows when it reads the CSV).
    rows = _rows([{"size": "S160", "seed": "1337", "path": "p", "arm": "shared_batch", "frame_ns": v}
                  for v in (100.0, 200.0, 600.0)])
    assert abs(B.path_stat(rows, "mean")["S160"]["1337"]["p"]["shared_batch"] - 300.0) < 1e-12


def test_mean_and_median_differ_when_the_slow_frames_are_slow():
    # The median does not see the slow sample; the mean does (the reason idea 212 gates on the mean).
    rows = _rows([{"size": "S640", "seed": "7", "path": "q", "arm": "shared", "frame_ns": v} for v in (10.0, 10.0, 1000.0)])
    assert abs(B.path_stat(rows, "median")["S640"]["7"]["q"]["shared"] - 10.0) < 1e-12
    assert abs(B.path_stat(rows, "mean")["S640"]["7"]["q"]["shared"] - 340.0) < 1e-9


def test_pooled_path_mean_is_the_mean_over_the_seeds_of_the_seed_means():
    rows = _rows(_row("S160", 1337, "p", "shared_batch", 100, rounds=3), _row("S160", 2024, "p", "shared_batch", 300, rounds=1))
    assert abs(B.path_pooled_means(rows)["S160"]["p"]["shared_batch"] - 200.0) < 1e-12


def test_unknown_statistic_is_refused():
    try:
        B.path_stat([], "trimmed")
    except ValueError:
        return
    raise AssertionError("only mean and median are statistics of the flow")


def test_pooled_values_are_the_rows_of_one_size_and_arm():
    rows = _rows(_row("S160", 1, "a", "live_hiz", 5), _row("S640", 1, "a", "live_hiz", 9), _row("S160", 1, "a", "shared", 7))
    assert B.pooled_values(rows, "S160", "live_hiz") == [5.0]


# -- the live baseline: the faster of the two live arms on pooled MEAN frame times --------------------------------------

def test_live_baseline_is_the_faster_arm_on_the_mean_not_the_median():
    # live_frustum: median 1, mean 334 (one slow frame); live_hiz: median 300, mean 300. The faster on the mean is live_hiz.
    pooled = {"live_frustum": [1.0, 1.0, 1000.0], "live_hiz": [300.0, 300.0, 300.0]}
    assert B.faster_of_mean(pooled, ("live_frustum", "live_hiz")) == "live_hiz"
    assert B.faster_of_mean({"live_frustum": [1.0], "live_hiz": []}, ("live_frustum", "live_hiz")) == "live_frustum"


# -- per-path ratios and the worst path --------------------------------------------------------------------------------

def test_ratios_per_path_are_arm_over_base_in_path_name_order():
    by_path = {"p2": {"shared_batch": 90.0, "live_hiz": 100.0}, "p1": {"shared_batch": 50.0, "live_hiz": 100.0},
               "p3": {"shared_batch": 1.0}}
    assert B.ratios_per_path(by_path, "shared_batch", "live_hiz") == [0.5, 0.9]


def test_worst_path_is_the_largest_path_ratio_of_one_seed_and_the_worst_seed_is_the_largest_of_the_seeds():
    rows = _rows(
        _row("S160", 1337, "p1", "shared_batch", 50), _row("S160", 1337, "p1", "live_hiz", 100),
        _row("S160", 1337, "p2", "shared_batch", 90), _row("S160", 1337, "p2", "live_hiz", 100),
        _row("S160", 2024, "p1", "shared_batch", 70), _row("S160", 2024, "p1", "live_hiz", 100),
        _row("S160", 2024, "p2", "shared_batch", 120), _row("S160", 2024, "p2", "live_hiz", 100),
    )
    by_seed = B.path_stat(rows, "mean")["S160"]
    per_seed = {seed: B.worst_path_ratio(by_path, "shared_batch", "live_hiz") for seed, by_path in by_seed.items()}
    assert abs(per_seed["1337"] - 0.9) < 1e-12 and abs(per_seed["2024"] - 1.2) < 1e-12
    assert max(per_seed.values()) > 1.0  # the gate fails on this worst path


def test_worst_path_is_nan_when_no_path_was_compared():
    assert B.worst_path_ratio({"p": {"shared_batch": 1.0}}, "shared_batch", "live_hiz") != B.worst_path_ratio(
        {"p": {"shared_batch": 1.0}}, "shared_batch", "live_hiz")


# -- wins from the raw timing rows (on the path means) ----------------------------------------------------------------

def test_wins_count_paths_where_the_arm_mean_is_strictly_faster_than_its_base():
    # Three paths, two seeds. p1: faster in both seeds. p2: slower. p3: equal (not a win).
    rows = _rows(
        _row("S160", 1337, "p1", "shared_batch", 100), _row("S160", 1337, "p1", "shared", 200),
        _row("S160", 2024, "p1", "shared_batch", 110), _row("S160", 2024, "p1", "shared", 210),
        _row("S160", 1337, "p2", "shared_batch", 300), _row("S160", 1337, "p2", "shared", 200),
        _row("S160", 2024, "p2", "shared_batch", 310), _row("S160", 2024, "p2", "shared", 210),
        _row("S160", 1337, "p3", "shared_batch", 150), _row("S160", 1337, "p3", "shared", 150),
    )
    res = B.compare_paths(rows, "shared_batch", {"S160": "shared"})["S160"]
    assert res["wins"] == 1 and res["paths"] == 3
    assert abs(res["worst_ratio"] - 305.0 / 205.0) < 1e-12  # p2: pooled means (305 over 205)


def test_a_size_without_the_base_has_no_compared_paths_and_nan_worst():
    rows = _row("S160", 1337, "p1", "shared_batch", 100)
    res = B.compare_paths(rows, "shared_batch", {"S160": "tables_168"})["S160"]
    assert res["paths"] == 0 and res["wins"] == 0 and res["worst_ratio"] != res["worst_ratio"]


# -- the A/A rule -------------------------------------------------------------------------------------------------------

def test_aa_within_accepts_one_and_a_half_percent_and_refuses_more_or_nan():
    assert B.aa_within(1.0, 0.015) and B.aa_within(1.015, 0.015) and B.aa_within(0.9851, 0.015)
    assert not B.aa_within(1.02, 0.015) and not B.aa_within(0.97, 0.015)
    assert not B.aa_within(float("nan"), 0.015)


# -- the gate ---------------------------------------------------------------------------------------------------------

BASES = ["shared", "live", "tables_168"]
SPEC = GateSpec(quantifier="every", unit="scene size",
                criteria=tuple(Criterion(m, "<", 1.0) for m in B.gate_metric_names(BASES) + ["worst_path_vs_live"]),
                quantifier_phrase="for every scene size", min_units=2, model_scored=True)


def _ratios(values):
    """values: {size: {base: (median, ci_hi)}} to the ratio dict the flow builds."""
    return {size: {base: {"median": m, "ci_hi": h} for base, (m, h) in per.items()} for size, per in values.items()}


def _gate_rows(values, worst):
    rows = B.gate_rows(list(values), _ratios(values), BASES)
    for row in rows:
        row["worst_path_vs_live"] = worst[row["unit"]]
    return rows


def test_gate_passes_when_every_size_and_baseline_holds_and_the_worst_path_is_below_one():
    values = {"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95), "tables_168": (0.6, 0.99)},
              "S640": {"shared": (0.2, 0.3), "live": (0.3, 0.4), "tables_168": (0.5, 0.6)}}
    result = SPEC.evaluate(_gate_rows(values, {"S160": 0.97, "S640": 0.8}), expected=2)
    assert result.verdict == "PASS" and result.passed == 2 and result.total == 2


def test_gate_fails_when_one_upper_end_reaches_one_at_one_size():
    values = {"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95), "tables_168": (0.6, 0.99)},
              "S640": {"shared": (0.2, 0.3), "live": (0.3, 1.02), "tables_168": (0.5, 0.6)}}
    result = SPEC.evaluate(_gate_rows(values, {"S160": 0.9, "S640": 0.8}), expected=2)
    assert result.verdict == "FAIL" and result.failing_units == ("S640",)


def test_gate_fails_when_one_path_is_slower_than_live_even_if_the_means_pass():
    values = {"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95), "tables_168": (0.6, 0.99)},
              "S640": {"shared": (0.2, 0.3), "live": (0.3, 0.4), "tables_168": (0.5, 0.6)}}
    result = SPEC.evaluate(_gate_rows(values, {"S160": 0.9, "S640": 1.05}), expected=2)
    assert result.verdict == "FAIL" and result.failing_units == ("S640",)


def test_gate_fails_on_a_missing_baseline_never_passes():
    values = {"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95)},
              "S640": {"shared": (0.2, 0.3), "live": (0.3, 0.4), "tables_168": (0.5, 0.6)}}
    assert SPEC.evaluate(_gate_rows(values, {"S160": 0.9, "S640": 0.8}), expected=2).verdict == "FAIL"


def test_gate_is_a_fail_with_fewer_sizes_than_expected():
    values = {"S160": {"shared": (0.1, 0.2), "live": (0.1, 0.2), "tables_168": (0.1, 0.2)}}
    result = SPEC.evaluate(_gate_rows(values, {"S160": 0.5}), expected=2)
    assert result.verdict == "FAIL" and "only 1/2" in result.detail


def test_gate_metric_names_are_median_and_upper_end_per_baseline():
    assert B.gate_metric_names(["shared", "tables_168"]) == ["vs_shared_med", "vs_shared_hi", "vs_tables_168_med", "vs_tables_168_hi"]


def test_gate_passes_helper_is_strict_below_the_limit():
    row = {"vs_shared_med": 1.0, "vs_shared_hi": 0.9}
    assert B.gate_passes(row, ["shared"], 1.0) == {"shared": False}


# -- parity (the batch rule: shared_batch is the same sequence as shared) ------------------------------------------------

HEADER = "arm,frame,owner,key,eye_x,eye_y,eye_z,fwd_x,fwd_y,fwd_z,listed,hash,check_hash\n"


def _parity_text(*lines):
    return HEADER + "".join(lines)


def _p(arm, frame, owner, key, eye, h, check="-1", listed=3):
    return f"{arm},{frame},{owner},{key},{eye[0]},{eye[1]},{eye[2]},0,0,0,{listed},{h},{check}\n"


def test_parity_passes_when_batch_rows_match_shared_rows_one_for_one():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared", 1, -1, 8, (4, 5, 6), 88),
                        _p("shared_batch", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch", 1, -1, 8, (4, 5, 6), 88))
    assert B.parity_verdict(B.read_parity(text)) == ("PASS", [])


def test_parity_ignores_rows_of_the_tables_arm_the_holes_pass_also_runs():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch", 0, -1, 7, (1, 2, 3), 77),
                        _p("tables_168", 0, -1, 9, (1, 2, 3), 99), _p("tables_168", 1, -1, 9, (1, 2, 3), 98))
    assert B.parity_verdict(B.read_parity(text)) == ("PASS", [])


def test_parity_fails_when_a_batch_row_has_no_shared_row_with_the_same_eye_and_hash():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch", 0, -1, 7, (1, 2, 3.5), 77))
    verdict, problems = B.parity_verdict(B.read_parity(text))
    assert verdict == "FAIL" and "no matching shared row" in problems[0]


def test_parity_fails_when_the_batch_and_shared_row_counts_differ():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared", 1, -1, 8, (4, 5, 6), 88),
                        _p("shared_batch", 0, -1, 7, (1, 2, 3), 77))
    verdict, problems = B.parity_verdict(B.read_parity(text))
    assert verdict == "FAIL" and any("has 1 rows, shared has 2" in p for p in problems)


def test_parity_is_incomplete_without_batch_rows():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77))
    assert B.parity_verdict(B.read_parity(text))[0] == "INCOMPLETE"


def test_parity_reader_skips_comment_and_blank_lines():
    text = "# tool=nosp_x212\n\n" + _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77))
    rows = B.read_parity(text)
    assert len(rows) == 1 and rows[0]["arm"] == "shared"


# -- pins and the tool's self-check ---------------------------------------------------------------------------------------

def test_unpinned_lists_exactly_the_empty_pins():
    assert B.unpinned({"a": "", "b": "x" * 64, "c": ""}) == ["a", "c"]
    assert B.unpinned({"b": "x" * 64}) == []


def test_selfcheck_passes_only_on_failures_zero_with_its_own_tag():
    assert B.selfcheck_passed("junk\nBATCH_CHECK ring_full_requests_nothing PASS\nBATCH_CHECK failures=0\n", "BATCH_CHECK")
    assert not B.selfcheck_passed("BATCH_CHECK failures=1\n", "BATCH_CHECK")
    assert not B.selfcheck_passed("SHARED_CHECK failures=0\n", "BATCH_CHECK")
    assert B.selfcheck_passed("SHARED_CHECK failures=0\r\n", "SHARED_CHECK")


def test_median_and_p99_of_plain_lists():
    assert B.median([3.0, 1.0, 2.0]) == 2.0 and B.median([1.0, 2.0, 3.0, 4.0]) == 2.5
    assert abs(B.p99(list(range(1, 101))) - float(np.percentile(np.arange(1, 101, dtype=float), 99.0))) < 1e-12
    assert B.p99([]) != B.p99([])
