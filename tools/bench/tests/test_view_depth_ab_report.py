"""
The view_depth_ab_analyze.py report states repeats per mode, not the number of metrics.

`samples[mode]` is a dict metric -> per-repeat medians, so its own length is always 3: a
30-repeat run used to print "3 off / 3 on" instead of 15 each.
"""

from __future__ import annotations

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
