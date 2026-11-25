"""Idea 178: unit conversion, pooled gains, the 95 % range and the per-cell line. Pure arithmetic."""
import math

import pytest

import conftest  # noqa: F401
import recheck_math as rm


def ray_rows(scale_by_tree):
    """Two trees + the whole-path tree, three segments; ms = scale x cost."""
    rows = []
    costs = {"0": [100.0, 200.0, 300.0], "1": [150.0, 100.0, 400.0], "2": [120.0, 180.0, 330.0]}
    for tree, cs in costs.items():
        for seg, c in enumerate(cs):
            rows.append({"tree": tree, "role": "whole_path" if tree == "2" else "schedulable", "segment": str(seg),
                         "frames": "10", "cost_units": repr(c), "median_ms": repr(c * scale_by_tree[tree])})
    return rows


def test_fit_recovers_an_exact_rate_with_no_error():
    fit = rm.fit_ms_per_cost_unit(ray_rows({"0": 0.002, "1": 0.002, "2": 0.002}))
    assert fit["ms_per_cost_unit"] == pytest.approx(0.002)
    assert fit["cost_units_per_ms"] == pytest.approx(500.0)
    assert fit["fit_error_pct"] == pytest.approx(0.0, abs=1e-9)


def test_fit_error_shows_when_trees_have_different_rates():
    fit = rm.fit_ms_per_cost_unit(ray_rows({"0": 0.002, "1": 0.003, "2": 0.002}))
    assert fit["fit_error_pct"] > 10.0
    assert fit["fit_error_pct"] == max(fit["fit_mean_abs_error_pct"], fit["fit_worst_tree_error_pct"])


def test_fit_refuses_empty_or_zero_input():
    with pytest.raises(ValueError):
        rm.fit_ms_per_cost_unit([])
    with pytest.raises(ValueError):
        rm.fit_ms_per_cost_unit(ray_rows({"0": 0.0, "1": 0.0, "2": 0.0}))


def test_repeat_spread_is_the_worst_tree():
    rows = [{"tree": "0", "rep": str(i), "total_ms": "100"} for i in range(11)]
    rows += [{"tree": "1", "rep": str(i), "total_ms": str(100 + 2 * i)} for i in range(11)]  # 100..120
    assert rm.repeat_spread_pct(rows) == pytest.approx(100.0 * (118 - 102) / 110)


def test_traced_bound_takes_the_best_schedulable_tree_per_segment():
    rows = ray_rows({"0": 1.0, "1": 1.0, "2": 1.0})
    # best per segment: 100, 100, 300 = 500; whole path: 120 + 180 + 330 = 630
    assert rm.traced_free_swap_bound_pct(rows) == pytest.approx(100.0 * (1 - 500 / 630))


def test_lambda_multiplier_prices_one_ms_of_load_as_one_ms_of_ray_work():
    # idea 26's unit: 1,279,573 cost units per ms. A machine tracing 500,000 units per ms gives x0.39.
    x = rm.lambda_multiplier(500000.0, 1279572.8422210005)
    assert x * 1279572.8422210005 == pytest.approx(500000.0)
    assert x == pytest.approx(0.3908, abs=1e-4)
    with pytest.raises(ValueError):
        rm.lambda_multiplier(0.0, 1.0)
    with pytest.raises(ValueError):
        rm.lambda_multiplier(1.0, 0.0)


def test_quantile_matches_the_tools_rule():
    assert rm.median([3.0, 1.0, 2.0, 4.0]) == pytest.approx(2.5)
    assert rm.quantile([1.0, 2.0, 3.0, 4.0, 5.0], 0.99) == pytest.approx(4.96)
    assert math.isnan(rm.median([]))


def runs(oracle, whole, best, swap_ms=0.0, lam=0.0, swaps=0.0):
    out = []
    for i, (o, w, b) in enumerate(zip(oracle, whole, best)):
        r = {"seed": float(20000 + i), "lambda": lam, "oracle": o, "whole": w, "best_single": b,
             "ray": o - lam * swap_ms, "swaps": swaps, "swap_ms": swap_ms}
        r.update({f"to_{j}": 0.0 for j in range(rm.MAX_TREES)})
        r["to_1"] = swaps
        out.append(r)
    return out


def test_pooled_gain_is_one_minus_the_ratio_of_sums():
    rs = runs([90.0, 95.0], [100.0, 100.0], [110.0, 120.0])
    assert rm.pooled_gain_pct(rs, "whole") == pytest.approx(7.5)
    assert rm.pooled_gain_pct(rs, "best_single") == pytest.approx(100.0 * (1 - 185 / 230))
    assert math.isnan(rm.pooled_gain_pct([], "whole"))


def test_bootstrap_range_is_seeded_and_holds_the_pooled_gain():
    rs = runs([90.0, 95.0, 92.0, 97.0, 88.0, 94.0], [100.0] * 6, [105.0] * 6)
    a = rm.bootstrap_low_high(rs, "whole", resamples=2000, seed=178)
    b = rm.bootstrap_low_high(rs, "whole", resamples=2000, seed=178)
    assert a == b
    assert a[0] <= rm.pooled_gain_pct(rs, "whole") <= a[1]
    assert 3.0 <= a[0] < a[1] <= 12.0


def test_bootstrap_of_identical_runs_has_no_width():
    rs = runs([95.0] * 4, [100.0] * 4, [100.0] * 4)
    lo, hi = rm.bootstrap_low_high(rs, "whole", resamples=200, seed=1)
    assert lo == pytest.approx(5.0) and hi == pytest.approx(5.0)


def test_cell_row_counts_ms_saved_against_swap_ms():
    rate = 1000.0  # cost units per ms
    free = runs([900.0, 900.0], [1000.0, 1000.0], [1100.0, 1100.0])
    # priced: 0.02 ms of loads per run at lambda = rate, so the oracle's J 940 = ray cost 920 + 20 for the loads
    priced = runs([940.0, 940.0], [1000.0, 1000.0], [1100.0, 1100.0], swap_ms=0.02, lam=rate, swaps=2.0)
    row = rm.cell_row("cell", free_runs=free, measured_runs=priced, cost_units_per_ms=rate, resamples=100, seed=1)
    assert row["free_gain_vs_whole_pct"] == pytest.approx(10.0)
    assert row["measured_gain_vs_whole_pct"] == pytest.approx(6.0)
    assert row["ms_saved_per_path"] == pytest.approx((1000.0 - 920.0) / rate)
    assert row["swap_ms_per_path"] == pytest.approx(0.02)
    assert row["ms_saved_minus_swap_ms"] == pytest.approx(0.06)
    assert row["measured_gain_low95_pct"] == min(row["measured_gain_vs_whole_low95_pct"],
                                                 row["measured_gain_vs_best_single_low95_pct"])
    assert row["measured_swaps_per_path"] == pytest.approx(2.0)


def test_ms_saved_is_counted_against_the_cheaper_baseline():
    rate = 1.0
    free = runs([80.0], [100.0], [90.0])
    priced = runs([85.0], [100.0], [90.0], swap_ms=1.0, lam=rate, swaps=1.0)   # ray cost 84
    row = rm.cell_row("cell", free_runs=free, measured_runs=priced, cost_units_per_ms=rate, resamples=10, seed=1)
    assert row["ms_saved_per_path"] == pytest.approx(90.0 - 84.0)


def test_cell_row_without_a_priced_run_has_no_priced_numbers():
    row = rm.cell_row("cell", free_runs=runs([99.0], [100.0], [100.0]), measured_runs=None,
                      cost_units_per_ms=1.0, resamples=10, seed=1)
    assert row["measured_run"] is False and "measured_gain_vs_whole_pct" not in row


def test_cell_row_refuses_different_run_sets():
    with pytest.raises(ValueError):
        rm.cell_row("cell", free_runs=runs([1.0, 1.0], [1.0, 1.0], [1.0, 1.0]),
                    measured_runs=runs([1.0], [1.0], [1.0]), cost_units_per_ms=1.0, resamples=10, seed=1)


def test_swap_ms_with_another_cost_column():
    rs = runs([1.0, 1.0], [1.0, 1.0], [1.0, 1.0], swaps=3.0)   # every swap goes to tree 1
    assert rm.swap_ms_with(rs, [5.0, 7.0, 9.0]) == pytest.approx(2 * 3 * 7.0)
