"""
The view_depth_ab_analyze.py report states repeats per mode, not the number of metrics.

`samples[mode]` is a dict metric -> per-repeat medians, so its own length is always 3: a
30-repeat run used to print "3 off / 3 on" instead of 15 each.

On a recorded real run: Mann-Whitney and the bootstrap consume per-repeat medians, and the
verdict is CI against threshold, not the p-value.
"""

from __future__ import annotations

import csv
import statistics
import sys
from pathlib import Path

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import view_depth_ab_analyze as analyze  # noqa: E402


def _write_csv(path, repeats_off, repeats_on, poses=4):
    modes = ["off"] * repeats_off + ["on"] * repeats_on
    lines = ["repeat,pose,instances,view_depth,setview_ms,query_ms,visible_count"]
    for repeat, mode in enumerate(modes):
        for pose in range(poses):
            lines.append(f"{repeat},{pose},1000,{mode},{0.1 + 0.001 * repeat:.4f},{0.2 + 0.001 * pose:.4f},{pose + 1}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _report(tmp_path, repeats_off, repeats_on):
    csv_path, out = tmp_path / "run.csv", tmp_path / "report.md"
    _write_csv(csv_path, repeats_off, repeats_on)
    sys_argv = sys.argv
    sys.argv = ["view_depth_ab_analyze.py", str(csv_path), "--out", str(out), "--resamples", "50"]
    try:
        analyze.main()
    finally:
        sys.argv = sys_argv
    return out.read_text(encoding="utf-8")


def test_equal_repeats_are_counted_per_mode(tmp_path):
    assert "repeats per mode: 15 off / 15 on" in _report(tmp_path, 15, 15)


def test_unequal_repeats_are_counted_per_mode(tmp_path):
    assert "repeats per mode: 2 off / 4 on" in _report(tmp_path, 2, 4)


# --- recorded real run: rows copied unchanged from the 2026-11-04 measured CSV ---

REAL_CSV = Path(__file__).with_name("data") / "view_depth_ab_real_excerpt.txt"
REPEATS_PER_MODE = 4


def _expected_medians():
    """(instances, metric, mode) -> per-repeat medians, computed without the module."""
    with open(REAL_CSV, encoding="utf-8") as handle:
        rows = list(csv.DictReader(line for line in handle if not line.startswith("#")))
    grouped = {}
    for row in rows:
        if row["after_toggle"] == "1":
            continue
        setview, query = float(row["setview_ms"]), float(row["query_ms"])
        for metric, value in (("setview_ms", setview), ("query_ms", query), ("total_ms", setview + query)):
            key = (int(row["instances"]), metric, row["view_depth"])
            grouped.setdefault(key, {}).setdefault(int(row["repeat"]), []).append(value)
    return {key: [statistics.median(found[r]) for r in sorted(found)] for key, found in grouped.items()}


def test_excerpt_is_a_valid_recorded_run():
    meta, rows = analyze.load_csv(REAL_CSV)
    assert meta["check.parity"].startswith("PASS")
    assert meta["check.determinism"].startswith("PASS")
    assert {row["instances"] for row in rows} == {1000, 10000}
    assert all(bool(row["after_toggle"]) == (row["pose"] == 0) for row in rows)


def test_mwu_and_bootstrap_consume_per_repeat_medians(monkeypatch):
    meta, rows = analyze.load_csv(REAL_CSV)
    mwu_calls, bootstrap_calls = [], []
    real_mwu, real_bootstrap = analyze.mann_whitney_u, analyze.bootstrap_ci

    def spy_mwu(x, y):
        mwu_calls.append((list(x), list(y)))
        return real_mwu(x, y)

    def spy_bootstrap(off, on, resamples, seed):
        bootstrap_calls.append((list(off), list(on)))
        return real_bootstrap(off, on, resamples, seed)

    monkeypatch.setattr(analyze, "mann_whitney_u", spy_mwu)
    monkeypatch.setattr(analyze, "bootstrap_ci", spy_bootstrap)
    analyze.build_report(meta, rows, 50, 1, "excerpt")

    expected = _expected_medians()
    wanted = [(expected[(instances, metric, "off")], expected[(instances, metric, "on")])
              for instances in (1000, 10000) for metric in analyze.METRICS]
    assert mwu_calls == wanted
    assert bootstrap_calls == wanted
    for off, on in mwu_calls:
        assert len(off) == len(on) == REPEATS_PER_MODE


def test_first_call_after_toggle_stays_out_of_the_samples():
    _, rows = analyze.load_csv(REAL_CSV)
    before, _ = analyze.per_repeat_medians(rows, 10000)
    for row in rows:
        if row["after_toggle"]:
            row["setview_ms"] += 1000.0
            row["total_ms"] += 1000.0
    after, _ = analyze.per_repeat_medians(rows, 10000)
    assert after == before
    assert analyze.after_toggle_medians(rows, 10000)["on"][0] == REPEATS_PER_MODE


def _real_totals(instances):
    _, rows = analyze.load_csv(REAL_CSV)
    samples, _ = analyze.per_repeat_medians(rows, instances)
    return samples["off"]["total_ms"], samples["on"]["total_ms"]


def test_real_verdicts_follow_the_ci_not_the_p_value(monkeypatch):
    off_1k, on_1k = _real_totals(1000)
    off_10k, on_10k = _real_totals(10000)

    small = analyze.analyze_metric(off_1k, on_1k, 2000, 1)
    assert small["significant"], "the 1k cost is real against 0..."
    assert small["ci_high"] < small["threshold"]
    assert small["verdict"] == "indistinguishable at the threshold", "...but below the threshold"
    assert analyze.analyze_metric(off_10k, on_10k, 2000, 1)["verdict"] == "real loss"

    for forced_p in (0.0, 1.0):
        monkeypatch.setattr(analyze, "mann_whitney_u", lambda x, y, p=forced_p: (0.0, 0.0, 0.0, p))
        assert analyze.analyze_metric(off_1k, on_1k, 2000, 1)["verdict"] == small["verdict"]
        assert analyze.analyze_metric(off_10k, on_10k, 2000, 1)["verdict"] == "real loss"


def test_real_verdict_moves_only_when_the_ci_crosses_the_threshold(monkeypatch):
    off, on = _real_totals(1000)
    threshold = analyze.analyze_metric(off, on, 50, 1)["threshold"]
    cases = (
        ((threshold + 0.001, threshold + 0.002), "real loss"),
        ((-threshold - 0.002, -threshold - 0.001), "real gain"),
        ((threshold - 0.001, threshold + 0.002), "indistinguishable at the threshold"),
        ((-threshold - 0.002, threshold + 0.002), "indistinguishable at the threshold"),
    )
    for ci, verdict in cases:
        monkeypatch.setattr(analyze, "bootstrap_ci", lambda *args, c=ci: c)
        assert analyze.analyze_metric(off, on, 50, 1)["verdict"] == verdict
