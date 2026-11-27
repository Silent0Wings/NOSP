"""Idea 214 - the per-bin statistics, the time ratios, the A/A limits and the model line, on hand values.
Text and arithmetic only: no tool is run, no file is written."""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import budget_core as BC  # noqa: E402


def test_bin_frames_clip_and_mark_empty_bins():
    got = BC.bin_frames([[1, 2], [3, 4], [5, 9]], 6)
    assert [label for label, _ in got] == ["1-2", "3-4", "5-9"]
    assert got[0][1].tolist() == [0, 1]
    assert got[1][1].tolist() == [2, 3]
    assert got[2][1].tolist() == [4, 5]  # 5-9 on 6 frames: 0-based 4 and 5
    empty = BC.bin_frames([[201, 400]], 64)[0][1]
    assert empty.size == 0
    with pytest.raises(ValueError):
        BC.bin_frames([[0, 3]], 6)


def test_sah_ratio_by_bin_hand_values():
    base = np.ones((1, 2, 6))
    arm = np.zeros((1, 2, 6))
    arm[0, :, :] = np.arange(1, 7)  # per frame 1..6 in both paths
    out = BC.sah_ratio_by_bin(arm, base, [[1, 2], [3, 4], [5, 9]], 6)
    assert out["1-2"]["ratio"] == pytest.approx((1 + 2) / 2)  # 2 paths, each frame 1 and 2: sum 6 over sum 4
    assert out["1-2"]["ratio"] == pytest.approx(1.5)
    assert out["3-4"]["ratio"] == pytest.approx(3.5)
    assert out["5-9"]["frames"] == 2
    assert BC.sah_ratio_all(arm, base) == pytest.approx(21 / 6)


def test_sah_ratio_by_bin_reports_empty_bins_as_nan():
    base = np.ones((1, 1, 4))
    out = BC.sah_ratio_by_bin(base * 2, base, [[1, 4], [201, 400]], 4)
    assert out["1-4"]["ratio"] == pytest.approx(2.0)
    assert math.isnan(out["201-400"]["ratio"]) and out["201-400"]["frames"] == 0


def test_time_ratio_pooled_with_bootstrap_range_hand_values():
    arm = np.array([[2.0, 4.0], [2.0, 4.0]])   # two meshes, two paths
    base = np.array([[1.0, 2.0], [1.0, 2.0]])
    draws = np.array([[0, 0], [1, 1]])          # two resamples: path 0 twice, path 1 twice
    r = BC.time_ratio(arm, base, draws, level=0.95)
    assert r["ratio"] == pytest.approx(12.0 / 6.0)
    assert r["lo"] == pytest.approx(2.0) and r["hi"] == pytest.approx(2.0)


def test_control_and_limits():
    base = np.array([[1.0, 1.0, 1.0, 1.0]])
    hand_draws = np.array([[0, 1, 2, 3], [3, 2, 1, 0], [1, 1, 2, 2]])  # the draws are an argument: built by hand here
    same = BC.control(base, base, hand_draws)
    assert same["ratio"] == pytest.approx(1.0) and same["half_width"] == pytest.approx(0.0)
    assert BC.control_problems("aa", same, 0.015, 0.015) == []
    bad_ratio = {"ratio": 1.02, "half_width": 0.01}
    assert len(BC.control_problems("aa", bad_ratio, 0.015, 0.015)) == 1
    wide = {"ratio": 1.001, "half_width": 0.02}
    assert len(BC.control_problems("aa", wide, 0.015, 0.015)) == 1


def test_us_per_frame_and_rebuilds_hand_values():
    # one cell of 4000 ns per run of a whole path, 4 frames: 4000 / 4 = 1000 ns per frame = 1.0 us
    assert BC.us_per_frame(np.full((1, 1), 4000.0), 4) == pytest.approx(1.0)
    # two cells of 1000 and 3000 ns per run: each counts once (no weight by K): mean 2000 over 4 frames = 0.5 us
    assert BC.us_per_frame(np.array([[1000.0, 3000.0]]), 4) == pytest.approx(0.5)
    reb = np.arange(8, dtype=float).reshape(1, 2, 4)  # path 0: 0..3, path 1: 4..7
    out = BC.rebuilds_per_frame(reb, [[1, 2], [3, 4]], 4)
    assert out["all"] == pytest.approx(3.5)
    assert out["1-2"] == pytest.approx((0 + 1 + 4 + 5) / 4)
    assert out["3-4"] == pytest.approx((2 + 3 + 6 + 7) / 4)


def test_cycle_bins_are_full_cycles_then_a_partial_one():
    bins = BC.cycle_bins(32, 400)
    assert len(bins) == 13
    assert bins[0] == [1, 32] and bins[11] == [353, 384]
    assert bins[12] == [385, 400]  # the partial cycle
    assert BC.cycle_bins(32, 64) == [[1, 32], [33, 64]]


def test_model_line_arithmetic():
    m = BC.model_line(10.0, 1.05)  # saved 10 us per frame, SAH excess 0.05: 10 / 0.05 = 200 us
    assert m["threshold_us"] == pytest.approx(200.0)
    assert "a model, not a measurement" in m["text"]
    assert "200.0 us" in m["text"]
    assert BC.model_line(-1.0, 1.05)["threshold_us"] == 0.0
    assert BC.model_line(5.0, 0.98)["threshold_us"] is None
    assert math.isnan(BC.model_line(float("nan"), 1.0)["threshold_us"])
