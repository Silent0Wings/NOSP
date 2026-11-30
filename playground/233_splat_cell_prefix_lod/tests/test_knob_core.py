"""Tests for scripts/knob_core.py. Fixed literal arrays only; no scene files, no tool."""
from __future__ import annotations

import itertools
import os
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import knob_core as kc  # noqa: E402


def write_truth(path, width, height, region_tiles, regions, ladder, cap_ladder, prefix_ladder, views):
    """views: list of (view_id, rungs); rungs: one (walked, survivors, keys, se_flat, iters_flat) per prefix rung."""
    t, c, p = len(ladder), len(cap_ladder), len(prefix_ladder)
    parts = [struct.pack("<10I", 2331, 1, width, height, region_tiles, regions, t, c, p, len(views) * p)]
    parts.append(struct.pack("<%dd" % (t + c + p), *(list(ladder) + list(cap_ladder) + list(prefix_ladder))))
    head = struct.Struct("<qiIIQ")
    cell = struct.Struct("<%dd" % (regions * t * c))
    for view_id, rungs in views:
        for prung, (walked, survivors, keys, se_flat, iters_flat) in enumerate(rungs):
            parts.append(head.pack(view_id, prung, walked, survivors, keys))
            parts.append(cell.pack(*se_flat))
            parts.append(cell.pack(*iters_flat))
    with open(path, "wb") as fh:
        fh.write(b"".join(parts))


def small_truth_views():
    views = []
    for view_id in (7, 3):
        rungs = []
        for p in (0, 1):
            base = 100 * view_id + 10 * p
            se_flat = [float(base + i) for i in range(8)]
            iters_flat = [base + 0.5 + i for i in range(8)]
            rungs.append((1000 + p, 2000 + p, 50 + p, se_flat, iters_flat))
        views.append((view_id, rungs))
    return views


def test_read_truth_round_trip(tmp_path):
    path = tmp_path / "truth.bin"
    write_truth(path, 32, 16, 1, 2, [30.0, 40.0], [0.5, 1.0], [0.5, 1.0], small_truth_views())
    out = kc.read_truth(str(path))
    assert out["width"] == 32 and out["height"] == 16
    assert out["region_tiles"] == 1 and out["regions"] == 2
    assert out["ladder"] == [30.0, 40.0]
    assert out["cap_ladder"] == [0.5, 1.0]
    assert out["prefix_ladder"] == [0.5, 1.0]
    assert list(out["view_ids"]) == [7, 3]
    assert out["se"].shape == (2, 2, 2, 2, 2)
    assert out["iters"].shape == (2, 2, 2, 2, 2)
    # view 7 (index 0), prefix rung 1: flat index ((r * T) + t) * C + c = 5 for r=1, t=0, c=1
    assert out["se"][0, 1, 1, 0, 1] == pytest.approx(715.0)
    # view 3 (index 1), prefix rung 0: flat index 3 for r=0, t=1, c=1
    assert out["se"][1, 0, 0, 1, 1] == pytest.approx(303.0)
    assert out["iters"][1, 0, 0, 1, 1] == pytest.approx(303.5)
    assert out["walked"][0, 1] == 1001
    assert out["survivors"][1, 1] == 2001
    assert out["keys"][1, 0] == 50


def test_read_truth_rejects_bad_files(tmp_path):
    path = tmp_path / "truth.bin"
    write_truth(path, 32, 16, 1, 2, [30.0, 40.0], [0.5, 1.0], [0.5, 1.0], small_truth_views())
    good = bytearray(path.read_bytes())

    def check(data):
        bad = tmp_path / "bad.bin"
        bad.write_bytes(bytes(data))
        with pytest.raises(ValueError):
            kc.read_truth(str(bad))

    wrong_magic = bytearray(good)
    struct.pack_into("<I", wrong_magic, 0, 1234)
    check(wrong_magic)

    wrong_version = bytearray(good)
    struct.pack_into("<I", wrong_version, 4, 9)
    check(wrong_version)

    check(good[:-8])  # truncated: size mismatch

    # The first record starts after the 40-byte header and 6 ladder doubles (48 bytes);
    # its prefixRung field is 8 bytes further (after the int64 viewId).
    wrong_order = bytearray(good)
    struct.pack_into("<i", wrong_order, 40 + 48 + 8, 1)
    check(wrong_order)


def test_psnr_and_budget_round_trip():
    for level in (30.0, 33.5):
        se = kc.budget_se(level, 512, 512)
        assert kc.psnr_of_se(se, 512, 512) == pytest.approx(level, abs=1e-9)
    assert kc.budget_se(10.0, 1, 1) == pytest.approx(0.3)
    assert kc.psnr_of_se(3.0, 1, 1) == pytest.approx(0.0)
    assert kc.psnr_of_se(0.0, 4, 4) == 100.0
    assert kc.psnr_of_se(-1.0, 4, 4) == 100.0


def test_greedy_hand_example():
    # Region 0 and region 1 both offer SE 0 / 1 / 2 (or 3) at cost 3 / 2 / 1.
    se = [[0.0, 1.0, 2.0], [0.0, 1.0, 3.0]]
    cost = [[3.0, 2.0, 1.0], [3.0, 2.0, 1.0]]
    choice = kc.greedy(se, cost, 2.5, [0, 0])
    # Moves: r0 to 1 (ratio 1), r0 to 2 (ratio 1), r1 to 1 (ratio 1); the tie goes to r0 option 1.
    # Then r0 to 2 (ratio 1) fits the 1.5 left. Nothing else fits the last 0.5.
    assert list(choice) == [2, 0]
    assert sum(cost[r][choice[r]] for r in range(2)) == pytest.approx(4.0)


def brute_best_cost(se, cost, budget):
    n_reg, n_opt = len(se), len(se[0])
    best = None
    for combo in itertools.product(range(n_opt), repeat=n_reg):
        total_se = sum(se[r][combo[r]] for r in range(n_reg))
        if total_se > budget:
            continue
        total_cost = sum(cost[r][combo[r]] for r in range(n_reg))
        if best is None or total_cost < best:
            best = total_cost
    return best


GREEDY_TABLES = [
    (
        [[0.0, 1.0, 4.0], [0.0, 2.0, 3.0], [0.5, 1.5, 2.5]],
        [[9.0, 5.0, 2.0], [8.0, 6.0, 1.0], [7.0, 4.0, 3.0]],
        4.0,
    ),
    (
        [[0.0, 0.5, 1.0], [0.0, 1.0, 2.0], [0.0, 0.25, 3.0]],
        [[4.0, 3.0, 1.0], [5.0, 2.0, 2.0], [6.0, 5.0, 4.0]],
        2.0,
    ),
    (
        [[1.0, 2.0, 3.0], [0.2, 0.9, 5.0], [0.0, 0.0, 0.0]],
        [[6.0, 4.0, 4.0], [9.0, 8.0, 2.0], [3.0, 3.0, 1.0]],
        3.0,
    ),
]


@pytest.mark.parametrize("se, cost, budget", GREEDY_TABLES)
def test_greedy_against_brute_force(se, cost, budget):
    start = [0, 0, 0]
    choice = kc.greedy(se, cost, budget, start)
    total_se = sum(se[r][choice[r]] for r in range(3))
    total_cost = sum(cost[r][choice[r]] for r in range(3))
    start_cost = sum(cost[r][start[r]] for r in range(3))
    optimum = brute_best_cost(se, cost, budget)
    assert optimum is not None
    assert total_se <= budget * (1.0 + 1e-12)
    assert total_cost <= start_cost + 1e-12
    assert total_cost >= optimum - 1e-12  # brute force is a lower bound on any feasible choice


def test_greedy_rejects_start_over_budget():
    with pytest.raises(ValueError):
        kc.greedy([[0.0, 1.0]], [[2.0, 1.0]], 0.5, [1])


# Fixed tables for the region picks: se_rtc and iters_rtc are (R=2, T=3, C=2).
# Column 1 is no cap; column 0 is the cap rung (fewer iterations, more SE).
SE_RTC = [
    [[1.0, 0.4], [1.3, 0.8], [2.5, 2.0]],
    [[0.6, 0.3], [1.0, 0.5], [1.8, 1.2]],
]
ITERS_RTC = [
    [[4.0, 6.0], [3.0, 4.0], [2.0, 2.0]],
    [[5.0, 7.0], [3.0, 5.0], [1.0, 2.0]],
]
# Prefix tables: se_prtc and iters_prtc are (P=2, R=2, T=3, C=2).
SE_PRTC = [
    SE_RTC,
    [[[0.5, 0.2], [0.9, 0.4], [1.4, 1.0]], [[0.3, 0.1], [0.6, 0.3], [1.0, 0.7]]],
]
ITERS_PRTC = [
    ITERS_RTC,
    [[[2.0, 3.0], [1.0, 2.0], [1.0, 1.0]], [[2.0, 3.0], [2.0, 2.0], [1.0, 1.0]]],
]
KEYS_P = [100.0, 60.0]
WALKED_P = [20.0, 10.0]
W_KEY, W_WALK = 0.01, 0.05


def no_cap_column(table):
    return [[row[-1] for row in region] for region in table]


def test_pick_uniform_scans_all_rungs():
    se_rt = [[0.5, 1.0, 0.2], [0.5, 2.0, 0.3]]  # column sums 1.0, 3.0, 0.5
    iters_rt = [[1.0, 1.0, 1.0], [1.0, 1.0, 1.0]]
    assert kc.pick_uniform(se_rt, iters_rt, 1.5) == 2  # rung 1 does not fit, rung 2 does
    assert kc.pick_uniform(se_rt, iters_rt, 0.4) == -1
    assert kc.pick_uniform(se_rt, iters_rt, 3.0) == 2


def test_pick_region_stop_hand_case():
    se_rt = no_cap_column(SE_RTC)
    iters_rt = no_cap_column(ITERS_RTC)
    out = kc.pick_region_stop(se_rt, iters_rt, 1.2)
    # Uniform: rung 0 (sums 0.7; rung 1 gives 1.3). Greedy: region 1 to rung 1 (ratio 10),
    # then nothing fits the last 0.3.
    assert out["fits"] is True
    assert out["uniform_rung"] == 0
    assert list(out["rungs"]) == [0, 1]
    assert out["cost"] == pytest.approx(11.0)
    assert out["se"] == pytest.approx(0.9)
    assert out["uniform_cost"] == pytest.approx(13.0)


def test_pick_region_cap_hand_case():
    out = kc.pick_region_cap(SE_RTC, ITERS_RTC, 1.2)
    # Only rung 0 fits without a cap. Region 1 takes its cap (ratio 6.67); region 0 cannot.
    assert out["fits"] is True
    assert out["rung"] == 0
    assert list(out["caps"]) == [1, 0]
    assert out["cost"] == pytest.approx(11.0)
    assert out["se"] == pytest.approx(1.0)


def test_pick_region_stop_cap_hand_case():
    out = kc.pick_region_stop_cap(SE_RTC, ITERS_RTC, 1.2)
    assert out["fits"] is True
    assert list(out["rungs"]) == [0, 1]
    assert list(out["caps"]) == [1, 1]
    assert out["cost"] == pytest.approx(11.0)
    assert out["se"] == pytest.approx(0.9)


@pytest.mark.parametrize("budget", [0.8, 1.2, 2.5, 5.0])
def test_picks_fit_and_beat_uniform(budget):
    se_rt = no_cap_column(SE_RTC)
    iters_rt = no_cap_column(ITERS_RTC)
    u = kc.pick_uniform(se_rt, iters_rt, budget)
    assert u >= 0
    uniform_cost = float(np.asarray(iters_rt)[:, u].sum())
    uniform_c = kc.pick_uniform(
        np.asarray(SE_RTC)[:, :, -1], np.asarray(ITERS_RTC)[:, :, -1], budget)

    stop = kc.pick_region_stop(se_rt, iters_rt, budget)
    assert stop["se"] <= budget * (1 + 1e-9) and stop["cost"] <= uniform_cost + 1e-9

    cap = kc.pick_region_cap(SE_RTC, ITERS_RTC, budget)
    assert cap["se"] <= budget * (1 + 1e-9)
    assert cap["cost"] <= float(np.asarray(ITERS_RTC)[:, uniform_c, -1].sum()) + 1e-9

    both = kc.pick_region_stop_cap(SE_RTC, ITERS_RTC, budget)
    assert both["se"] <= budget * (1 + 1e-9)
    assert both["cost"] <= float(np.asarray(ITERS_RTC)[:, uniform_c, -1].sum()) + 1e-9


def brute_prefix(budget):
    best = None  # (cost, -p, t) minimised: lowest cost, then largest p, then lowest t
    for p in range(2):
        for t in range(3):
            s = sum(SE_PRTC[p][r][t][-1] for r in range(2))
            if s > budget:
                continue
            c = (sum(ITERS_PRTC[p][r][t][-1] for r in range(2))
                 + W_KEY * KEYS_P[p] + W_WALK * WALKED_P[p])
            cand = (c, -p, t)
            if best is None or cand < best:
                best = cand
    return best


@pytest.mark.parametrize("budget", [1.2, 2.5])
def test_pick_prefix_matches_brute_force(budget):
    out = kc.pick_prefix(SE_PRTC, ITERS_PRTC, KEYS_P, WALKED_P, budget, W_KEY, W_WALK)
    cost, neg_p, t = brute_prefix(budget)
    assert out["fits"] is True
    assert out["cost"] == pytest.approx(cost)
    assert out["prefix"] == -neg_p
    assert out["rung"] == t
    assert out["se"] <= budget * (1 + 1e-9)


def test_pick_prefix_hand_case():
    out = kc.pick_prefix(SE_PRTC, ITERS_PRTC, KEYS_P, WALKED_P, 1.2, W_KEY, W_WALK)
    # Fitting candidates: (1, 0) cost 7.1 and (1, 1) cost 5.1. (0, 0) costs 15.0 and fits too;
    # (0, 1) and (1, 2) do not fit the budget of 1.2.
    assert out["prefix"] == 1 and out["rung"] == 1
    assert out["cost"] == pytest.approx(5.1)
    assert out["se"] == pytest.approx(0.7)


def test_nothing_fits_returns_rung_zero_no_cap():
    budget = 0.2
    se_rt = no_cap_column(SE_RTC)
    iters_rt = no_cap_column(ITERS_RTC)
    assert kc.pick_uniform(se_rt, iters_rt, budget) == -1

    stop = kc.pick_region_stop(se_rt, iters_rt, budget)
    assert stop["fits"] is False and list(stop["rungs"]) == [0, 0]

    cap = kc.pick_region_cap(SE_RTC, ITERS_RTC, budget)
    assert cap["fits"] is False and cap["rung"] == 0 and list(cap["caps"]) == [1, 1]

    both = kc.pick_region_stop_cap(SE_RTC, ITERS_RTC, budget)
    assert both["fits"] is False and list(both["rungs"]) == [0, 0] and list(both["caps"]) == [1, 1]

    pre = kc.pick_prefix(SE_PRTC, ITERS_PRTC, KEYS_P, WALKED_P, budget, W_KEY, W_WALK)
    assert pre["fits"] is False
    assert pre["prefix"] == 1 and pre["rung"] == 0


def test_write_read_knobs_round_trip_sorted(tmp_path):
    path = tmp_path / "knobs.bin"
    rows = [
        (9, 0.5, [0.25, 0.5], [1.0, 0.5]),
        (3, 1.0, [0.125, 0.75], [0.25, 1.0]),
    ]
    kc.write_knobs(str(path), 8, 2, rows)
    assert os.path.getsize(path) == 24 + 2 * (12 + 8 * 2)
    raw = path.read_bytes()
    assert struct.unpack_from("<q", raw, 24)[0] == 3  # first record is the smallest id

    out = kc.read_knobs(str(path))
    assert out["region_tiles"] == 8 and out["regions"] == 2
    assert list(out["view_ids"]) == [3, 9]
    assert list(out["prefix"]) == [1.0, 0.5]
    assert out["stop"].tolist() == [[0.125, 0.75], [0.25, 0.5]]
    assert out["cap"].tolist() == [[0.25, 1.0], [1.0, 0.5]]


def test_write_knobs_rejects_duplicate_id(tmp_path):
    rows = [(4, 1.0, [0.5], [1.0]), (4, 0.5, [0.25], [0.5])]
    with pytest.raises(ValueError):
        kc.write_knobs(str(tmp_path / "dup.bin"), 8, 1, rows)


def test_write_knobs_rejects_wrong_length(tmp_path):
    rows = [(4, 1.0, [0.5, 0.25, 0.125], [1.0, 1.0])]
    with pytest.raises(ValueError):
        kc.write_knobs(str(tmp_path / "len.bin"), 8, 2, rows)
