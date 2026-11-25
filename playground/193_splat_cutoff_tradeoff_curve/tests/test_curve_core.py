"""Pure tests of idea 193's helpers (curve_core). No run, no torch, no file access."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import curve_core as CC  # noqa: E402


def test_clip_caps_at_one_and_keeps_zero_margin():
    assert np.allclose(CC.clip_unit([0.2, 0.95, 1.0], 0.1), [0.3, 1.0, 1.0])
    assert np.allclose(CC.clip_unit([0.4, 0.9], 0.0), [0.4, 0.9])


def test_negative_margin_is_refused():
    try:
        CC.clip_unit([0.5], -0.01)
    except ValueError:
        return
    raise AssertionError("a negative margin was accepted")


def test_quality_shares_on_a_toy_table():
    psnr = [41.0, 40.0, 39.0, 36.0, 31.0]
    assert CC.share_at(psnr, 40.0) == 0.4  # 41 and 40 reach 40 dB
    assert CC.share_at(psnr, 35.0) == 0.8  # 41, 40, 39, 36
    assert CC.share_at(psnr, 30.0) == 1.0
    assert abs(CC.share_at([float("nan"), 41.0], 40.0) - 0.5) < 1e-12  # NaN counts below the floor


def test_arm_summary_on_a_toy_arm():
    s = CC.arm_summary([41.0, 36.0], arm_keys=80.0, b0_keys=100.0)
    assert abs(s["removal_pct"] - 20.0) < 1e-12
    assert s["worst_psnr_db"] == 36.0
    assert abs(s["mean_psnr_db"] - 38.5) < 1e-12
    assert s["share_40db"] == 0.5


def _toy_rows():
    return [
        {"arm": "A", "margin": 0.00, "label": "list", "removal_pct": 10.0, "share_40db": 0.995},
        {"arm": "A", "margin": 0.01, "label": "list", "removal_pct": 20.0, "share_40db": 0.99},
        {"arm": "A", "margin": 0.02, "label": "list", "removal_pct": 30.0, "share_40db": 0.97},
        {"arm": "B", "margin": 0.00, "label": "list", "removal_pct": 50.0, "share_40db": 0.90},
    ]


def test_matched_quality_picks_the_largest_removal_that_meets_the_level():
    rows = _toy_rows()
    best = CC.best_margin(rows, "A", 40.0, 0.99)
    # margin 0.02 removes more but holds only 0.97 of the views at 40 dB, so 0.01 is the pick.
    assert best is not None and best["margin"] == 0.01 and best["removal_pct"] == 20.0


def test_no_margin_meeting_the_level_gives_none():
    rows = _toy_rows()
    assert CC.best_margin(rows, "B", 40.0, 0.99) is None
    matched = CC.matched_quality(rows, ["A", "B"], 40.0, 0.99)
    assert matched["B"] is None
    assert CC.points_minus(matched, "A", "B") is None


def test_points_minus_when_both_arms_meet_the_level():
    rows = _toy_rows()
    rows.append({"arm": "B", "margin": 0.01, "label": "list", "removal_pct": 15.0, "share_40db": 0.99})
    matched = CC.matched_quality(rows, ["A", "B"], 40.0, 0.99)
    assert abs(CC.points_minus(matched, "A", "B") - 5.0) < 1e-12


def test_share_arithmetic_skips_unmeasured_parts():
    s = CC.shares({"feature": 300.0, "net": 100.0, "gpu": None})
    assert abs(s["feature"] - 75.0) < 1e-12
    assert abs(s["net"] - 25.0) < 1e-12
    assert s["gpu"] is None
    assert CC.shares({"a": None}) == {"a": None}
    assert abs(sum(v for v in CC.shares({"a": 1.0, "b": 3.0}).values()) - 100.0) < 1e-12


def test_margin_list_holds_each_arm_own_margin_once():
    out = CC.margins_for_arm([0.0, 0.01, 0.05], 0.05)
    assert [m for m, _ in out] == [0.0, 0.01, 0.05]
    assert [lab for _, lab in out] == ["list", "list", "list+own"]
    out2 = CC.margins_for_arm([0.0, 0.05], 0.0654334)
    assert [m for m, _ in out2].count(0.0654334) == 1
    assert [lab for _, lab in out2] == ["list", "list", "own"]
    out3 = CC.margins_for_arm([0.0, 0.05], 0.0654334, include_own=False)
    assert [m for m, _ in out3] == [0.0, 0.05]
