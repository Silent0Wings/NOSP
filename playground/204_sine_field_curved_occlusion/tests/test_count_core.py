"""Idea 204: the count's rules and numbers on hand values. Deterministic; nothing trained, nothing scored on a GPU."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import count_core as CC  # noqa: E402

CFG = {"budget_B": 0.25, "p95_cap": 1.0, "p99_cap": 1.0}


def test_the_margin_is_minus_the_threshold():
    assert CC.margin_of(0.3) == -0.3
    o = np.array([-1.0, 0.0, 0.5, 2.0])
    assert CC.hidden_by_margin(o, CC.margin_of(0.0)).tolist() == [False, False, True, True]


def test_a_higher_margin_never_hides_more():
    rng = np.random.default_rng(0)
    o = rng.normal(size=5000)
    counts = [int(CC.hidden_by_margin(o, m).sum()) for m in np.linspace(-2.0, 2.0, 41)]
    assert all(b <= a for a, b in zip(counts, counts[1:]))


def test_validation_threshold_on_a_toy_has_the_known_answer():
    f = [np.arange(10.0)]            # ten units, one pixel each: hiding k units gives a wrong share of k / 10
    px = [np.ones(10)]
    tau = CC.validation_tau(f, px, CFG)["tau"]
    assert 1.0 < tau <= 2.0          # the budget 0.25 allows two hidden units (0.2), not three (0.3)
    assert int((f[0] < tau).sum()) == 2


def test_matched_on_validation_on_a_toy_reaches_the_atlas_share_from_below():
    # two validation views, ten units, one pixel each. The atlas hides 3 units (wrong share 0.3) on these views, so the
    # sine field must reach a median of at most 0.3: the largest such threshold hides 3 units (f < tau for f = 0, 1, 2).
    f_sine_val = [np.arange(10.0), np.arange(10.0)]
    px_val = [np.ones(10), np.ones(10)]
    target = float(np.median(CC.view_wrong_px([np.arange(10.0), np.arange(10.0)], px_val, 3.0)))
    assert abs(target - 0.3) < 1e-12
    out = CC.matched_tau(f_sine_val, px_val, target)
    assert out["median_wrong_px"] <= target + 1e-12
    assert 2.0 < out["tau"] <= 3.0
    assert int((f_sine_val[0] < out["tau"]).sum()) == 3


def test_matched_threshold_reaches_the_target_from_below():
    f = [np.arange(10.0), np.arange(10.0)]
    px = [np.ones(10), np.ones(10)]
    out = CC.matched_tau(f, px, target=0.25)
    assert 1.0 < out["tau"] <= 2.0
    assert out["median_wrong_px"] <= 0.25 + 1e-12
    assert abs(out["median_wrong_px"] - 0.2) < 1e-12


def test_wrong_px_statistics_of_a_list():
    s = CC.wrong_px_stats([0.0, 0.1, 0.2, 0.3, 1.0])
    assert abs(s["median"] - 0.2) < 1e-12 and s["max"] == 1.0 and abs(s["p95"] - 0.86) < 1e-9


def test_view_numbers_on_hand_values():
    drawn = np.array([True, False, True])
    px = np.array([1.0, 2.0, 0.0])
    tri = np.array([1.0, 1.0, 2.0])
    vis = np.array([True, True, False])
    facing = np.array([True, True, False])
    n = CC.view_numbers(drawn, px, tri, vis, facing)
    assert abs(n["skipped_tri_share"] - 0.25) < 1e-12
    assert abs(n["cells_hidden_share"] - 1.0 / 3.0) < 1e-12
    assert n["cells_wrongly_hidden"] == 1          # unit 1 is hidden and seen
    assert n["cells_wrongly_kept"] == 1            # unit 2 is drawn with no pixel
    assert abs(n["wrong_px"] - 2.0 / 3.0) < 1e-12
    assert abs(n["facing_skipped_share"] - 0.5) < 1e-12   # facing cells 0 and 1; of these, unit 1 is skipped


def test_the_go_rule_needs_at_least_four_of_five():
    ok = [{"unit": f"m{i}", "delta_pp_worst": 6.0, "cost_ratio": 1.5} for i in range(4)]
    bad = {"unit": "m4", "delta_pp_worst": 1.0, "cost_ratio": 1.5}
    assert CC.go_rule(ok + [bad], min_pp=5.0, max_ratio=2.0, at_least=4, of=5)["verdict"] == "GO"
    assert CC.go_rule(ok[:3] + [bad, bad], min_pp=5.0, max_ratio=2.0, at_least=4, of=5)["verdict"] == "NO GO"


def test_the_go_rule_checks_the_cost_ratio_too():
    rows = [{"unit": f"m{i}", "delta_pp_worst": 9.0, "cost_ratio": 2.5 if i == 0 else 1.0} for i in range(5)]
    out = CC.go_rule(rows, min_pp=5.0, max_ratio=2.0, at_least=4, of=5)
    assert out["verdict"] == "GO" and out["passed"] == 4 and out["passed_units"] == ["m1", "m2", "m3", "m4"]


def test_the_go_rule_is_no_go_when_a_value_or_a_unit_is_missing():
    rows = [{"unit": "m0", "delta_pp_worst": None, "cost_ratio": 1.0}] + \
           [{"unit": f"m{i}", "delta_pp_worst": 9.0, "cost_ratio": 1.0} for i in range(1, 4)]
    rows.append({"unit": "m4", "delta_pp_worst": 9.0, "cost_ratio": None})
    assert CC.go_rule(rows, min_pp=5.0, max_ratio=2.0, at_least=4, of=5)["verdict"] == "NO GO"  # a missing value fails its statue: 3 of 5 pass
    assert CC.go_rule(rows[1:], min_pp=5.0, max_ratio=2.0, at_least=4, of=5)["verdict"] == "NO GO"


def test_the_under_training_rule():
    assert CC.converged(best_epoch=380, max_epochs=400, patience=20)        # 380 <= 380: converged
    assert not CC.converged(best_epoch=381, max_epochs=400, patience=20)    # still improving in the last 20 epochs
    assert CC.converged(best_epoch=1, max_epochs=3, patience=2)


def test_the_device_timer_excludes_the_host_preparation():
    calls = {"prep": 0, "dev": 0}

    def prepare():
        calls["prep"] += 1
        time.sleep(0.05)            # host preparation: slow on purpose
        return 1

    def device(p):
        calls["dev"] += 1
        return p

    out = CC.time_device_pass(prepare, device, warmup=2, repeats=3)
    assert calls == {"prep": 5, "dev": 5}          # warm-up and repeats both prepare
    assert len(out["device"]) == 3 and len(out["prep"]) == 3
    assert max(out["device"]) < 0.02               # the 50 ms of preparation is not in the device interval
    assert min(out["prep"]) >= 0.045


def test_per_camera_times_and_percentiles():
    us = CC.per_camera_us([0.001, 0.002], cameras=1)
    assert np.allclose(us, [1000.0, 2000.0])
    assert np.allclose(CC.per_camera_us([0.001], cameras=16), [62.5])
    stat = CC.p50_p95(list(range(1, 101)))
    assert abs(stat["p50"] - 50.5) < 1e-9 and stat["n"] == 100


def test_flat_at_end_measures_the_fall_over_the_last_epochs():
    flat = [1.0] * 30 + [0.999] * 20                      # fell 0.1 % over the last 20 epochs
    ok, gain = CC.flat_at_end(flat, patience=20, limit=0.005)
    assert ok and abs(gain - 0.001 / 0.999) < 1e-9
    falling = [2.0 - 0.01 * i for i in range(50)]         # still falling fast
    ok, gain = CC.flat_at_end(falling, patience=20, limit=0.005)
    assert not ok and gain > 0.1
    assert CC.flat_at_end([1.0, 0.9], patience=20, limit=0.005) == (False, float("inf"))   # too short a history
