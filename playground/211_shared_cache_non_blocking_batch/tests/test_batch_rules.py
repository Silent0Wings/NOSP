"""Idea 211: the pure rules of the batch arms and of the flow's checks (scripts/batch_core.py), on synthetic rows. No GPU, no
tool, no random draws. Each test names the rule it checks."""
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


# -- wins from the raw timing rows ------------------------------------------------------------------------------------

def test_wins_count_paths_where_the_arm_is_strictly_faster_than_its_base():
    # Three paths at S160, two seeds. p1: async faster in both seeds. p2: slower. p3: equal (not a win).
    rows = _rows(
        _row("S160", 1337, "p1", "shared_async", 100), _row("S160", 1337, "p1", "shared", 200),
        _row("S160", 2024, "p1", "shared_async", 110), _row("S160", 2024, "p1", "shared", 210),
        _row("S160", 1337, "p2", "shared_async", 300), _row("S160", 1337, "p2", "shared", 200),
        _row("S160", 2024, "p2", "shared_async", 310), _row("S160", 2024, "p2", "shared", 210),
        _row("S160", 1337, "p3", "shared_async", 150), _row("S160", 1337, "p3", "shared", 150),
    )
    res = B.compare_paths(rows, "shared_async", {"S160": "shared"})["S160"]
    assert res["wins"] == 1 and res["paths"] == 3
    assert abs(res["worst_ratio"] - 305.0 / 205.0) < 1e-12  # p2: median over seeds (300, 310) over (200, 210)


def test_median_is_taken_over_rounds_then_over_seeds():
    # One path, two seeds. Seed 1337: rounds 10, 10, 1000 (median 10). Seed 2024: rounds 20, 20, 20 (median 20).
    # Median over the seeds' medians (10, 20) is 15. The base is a flat 30: the arm wins.
    rows = _rows(
        [{"size": "S640", "seed": "1337", "path": "q", "arm": "shared_async", "frame_ns": v} for v in (10.0, 10.0, 1000.0)],
        [{"size": "S640", "seed": "2024", "path": "q", "arm": "shared_async", "frame_ns": v} for v in (20.0, 20.0, 20.0)],
        _row("S640", 1337, "q", "shared", 30), _row("S640", 2024, "q", "shared", 30),
    )
    meds = B.path_medians(rows)
    assert abs(meds["S640"]["q"]["shared_async"] - 15.0) < 1e-12
    assert B.compare_paths(rows, "shared_async", {"S640": "shared"})["S640"]["wins"] == 1


def test_a_size_without_the_base_has_no_compared_paths_and_nan_worst():
    rows = _row("S160", 1337, "p1", "shared_async", 100)
    res = B.compare_paths(rows, "shared_async", {"S160": "tables_168"})["S160"]
    assert res["paths"] == 0 and res["wins"] == 0 and res["worst_ratio"] != res["worst_ratio"]


def test_live_baseline_is_the_faster_of_the_two_pooled_arms():
    pooled = {"live_frustum": [500.0, 520.0], "live_hiz": [300.0, 310.0]}
    assert B.faster_of(pooled, ("live_frustum", "live_hiz")) == "live_hiz"
    assert B.faster_of({"live_frustum": [1.0], "live_hiz": []}, ("live_frustum", "live_hiz")) == "live_frustum"


def test_p99_of_a_plain_list():
    vals = list(range(1, 101))
    assert abs(B.p99(vals) - float(np.percentile(np.asarray(vals, float), 99.0))) < 1e-12
    assert B.p99([]) != B.p99([])  # NaN for no values


# -- the gate ---------------------------------------------------------------------------------------------------------

BASES = ["shared", "live", "tables_168"]
SPEC = GateSpec(quantifier="every", unit="scene size",
                criteria=tuple(Criterion(m, "<", 1.0) for m in B.gate_metric_names(BASES)),
                quantifier_phrase="for every scene size", min_units=2, model_scored=True)


def _ratios(values):
    """values: {size: {base: (median, ci_hi)}} to the ratio dict the flow builds."""
    return {size: {base: {"median": m, "ci_hi": h} for base, (m, h) in per.items()} for size, per in values.items()}


def test_gate_passes_when_every_size_and_baseline_has_median_and_upper_end_below_one():
    ratio = _ratios({"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95), "tables_168": (0.6, 0.99)},
                     "S640": {"shared": (0.2, 0.3), "live": (0.3, 0.4), "tables_168": (0.5, 0.6)}})
    rows = B.gate_rows(["S160", "S640"], ratio, BASES)
    result = SPEC.evaluate(rows, expected=2)
    assert result.verdict == "PASS" and result.passed == 2 and result.total == 2


def test_gate_fails_when_one_upper_end_reaches_one_at_one_size():
    ratio = _ratios({"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95), "tables_168": (0.6, 0.99)},
                     "S640": {"shared": (0.2, 0.3), "live": (0.3, 1.02), "tables_168": (0.5, 0.6)}})
    rows = B.gate_rows(["S160", "S640"], ratio, BASES)
    result = SPEC.evaluate(rows, expected=2)
    assert result.verdict == "FAIL" and result.failing_units == ("S640",)
    assert B.gate_passes(rows[1], BASES, 1.0) == {"shared": True, "live": False, "tables_168": True}


def test_gate_fails_on_a_missing_baseline_never_passes():
    ratio = _ratios({"S160": {"shared": (0.8, 0.9), "live": (0.7, 0.95)},
                     "S640": {"shared": (0.2, 0.3), "live": (0.3, 0.4), "tables_168": (0.5, 0.6)}})
    rows = B.gate_rows(["S160", "S640"], ratio, BASES)
    assert SPEC.evaluate(rows, expected=2).verdict == "FAIL"


def test_gate_is_incomplete_as_a_fail_with_fewer_sizes_than_expected():
    ratio = _ratios({"S160": {"shared": (0.1, 0.2), "live": (0.1, 0.2), "tables_168": (0.1, 0.2)}})
    rows = B.gate_rows(["S160"], ratio, BASES)
    result = SPEC.evaluate(rows, expected=2)
    assert result.verdict == "FAIL" and "only 1/2" in result.detail


def test_gate_metric_names_are_median_and_upper_end_per_baseline():
    assert B.gate_metric_names(["shared", "tables_168"]) == ["vs_shared_med", "vs_shared_hi", "vs_tables_168_med", "vs_tables_168_hi"]


# -- parity ---------------------------------------------------------------------------------------------------------

HEADER = "arm,frame,owner,key,eye_x,eye_y,eye_z,fwd_x,fwd_y,fwd_z,listed,hash,check_hash\n"


def _parity_text(*lines):
    return HEADER + "".join(lines)


def _p(arm, frame, owner, key, eye, h, check="-1", listed=3):
    return f"{arm},{frame},{owner},{key},{eye[0]},{eye[1]},{eye[2]},0,0,0,{listed},{h},{check}\n"


def test_parity_passes_when_batch_rows_match_shared_rows_and_a_recheck_agrees():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared", 1, -1, 8, (4, 5, 6), 88),
                        _p("shared_batch_sync", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch_sync", 1, -1, 8, (4, 5, 6), 88),
                        _p("shared_async", 0, -1, 7, (1, 2, 3), 77, check="77"),
                        _p("shared_async", 1, -1, 8, (4, 5, 6), 88, check="-1"))
    assert B.parity_verdict(B.read_parity(text)) == ("PASS", [])


def test_parity_fails_when_a_recheck_disagrees_with_its_hash():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch_sync", 0, -1, 7, (1, 2, 3), 77),
                        _p("shared_async", 0, -1, 7, (1, 2, 3), 77, check="78"))
    verdict, problems = B.parity_verdict(B.read_parity(text))
    assert verdict == "FAIL" and "recheck 78" in problems[0]


def test_parity_fails_when_a_batch_row_has_no_shared_row_with_the_same_eye_and_hash():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch_sync", 0, -1, 7, (1, 2, 3.5), 77),
                        _p("shared_async", 0, -1, 7, (1, 2, 3), 77, check="77"))
    verdict, problems = B.parity_verdict(B.read_parity(text))
    assert verdict == "FAIL" and "no matching shared row" in problems[0]


def test_parity_fails_when_the_batch_and_shared_row_counts_differ():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared", 1, -1, 8, (4, 5, 6), 88),
                        _p("shared_batch_sync", 0, -1, 7, (1, 2, 3), 77),
                        _p("shared_async", 0, -1, 7, (1, 2, 3), 77, check="77"))
    verdict, problems = B.parity_verdict(B.read_parity(text))
    assert verdict == "FAIL" and any("has 1 rows, shared has 2" in p for p in problems)


def test_parity_is_incomplete_when_no_async_row_was_rechecked():
    text = _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77), _p("shared_batch_sync", 0, -1, 7, (1, 2, 3), 77),
                        _p("shared_async", 0, -1, 7, (1, 2, 3), 77, check="-1"))
    verdict, problems = B.parity_verdict(B.read_parity(text))
    assert verdict == "INCOMPLETE" and problems


def test_parity_reader_skips_comment_and_blank_lines():
    text = "# tool=nosp_x211\n\n" + _parity_text(_p("shared", 0, -1, 7, (1, 2, 3), 77))
    rows = B.read_parity(text)
    assert len(rows) == 1 and rows[0]["arm"] == "shared"


# -- pins and the tool's self-check -----------------------------------------------------------------------------------

def test_unpinned_lists_exactly_the_empty_pins():
    assert B.unpinned({"a": "", "b": "x" * 64, "c": ""}) == ["a", "c"]
    assert B.unpinned({"b": "x" * 64}) == []


def test_selfcheck_passes_only_on_failures_zero_with_its_own_tag():
    assert B.selfcheck_passed("junk\nBATCH_CHECK ring_full_requests_nothing PASS\nBATCH_CHECK failures=0\n", "BATCH_CHECK")
    assert not B.selfcheck_passed("BATCH_CHECK failures=1\n", "BATCH_CHECK")
    assert not B.selfcheck_passed("SHARED_CHECK failures=0\n", "BATCH_CHECK")
    assert B.selfcheck_passed("SHARED_CHECK failures=0\r\n", "SHARED_CHECK")
