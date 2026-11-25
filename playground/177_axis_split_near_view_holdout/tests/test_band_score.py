"""
Idea 177: the band arithmetic and the baselines' picks. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/177_axis_split_near_view_holdout/tests -p no:cacheprovider
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import band_score as BS  # noqa: E402
import knn_lookup as K  # noqa: E402

D = 10  # directions in the toy lattice; view = shell * D + direction


def arms_for(model_factor_by_seed, views, *, sah=100.0, opt=90.0, constant=96.0, lookup=93.0):
    def rows(cost):
        return {str(v): {"cost": float(cost), "sah": sah, "opt": opt, "degenerate": 0} for v in views}
    arms = {"constant": rows(constant), "lookup": rows(lookup)}
    for seed, factor in model_factor_by_seed.items():
        arms[f"early_seed{seed}"] = rows(sah * factor)
    return arms


# -- pooled numbers -----------------------------------------------------------------------------------------

def test_the_ratio_is_of_sums_not_a_mean_of_ratios():
    assert BS.pooled_ratio(np.array([1.0, 90.0]), np.array([2.0, 100.0])) == pytest.approx(91.0 / 102.0)


def test_non_finite_or_empty_input_gives_nan():
    assert np.isnan(BS.pooled_ratio(np.array([1.0, np.inf]), np.array([1.0, 1.0])))
    assert np.isnan(BS.pooled_ratio(np.array([]), np.array([])))
    assert np.isnan(BS.pooled_eta(np.array([1.0]), np.array([np.nan]), np.array([1.0])))


def test_eta_is_the_share_of_the_oracles_gain_kept():
    sah, opt = np.array([100.0, 200.0]), np.array([90.0, 170.0])
    assert BS.pooled_eta(opt, sah, opt) == pytest.approx(1.0)
    assert BS.pooled_eta(sah, sah, opt) == pytest.approx(0.0)
    assert BS.pooled_eta(np.array([94.0, 182.0]), sah, opt) == pytest.approx((300 - 276) / (300 - 260))
    assert BS.pooled_eta(np.array([110.0, 210.0]), sah, opt) < 0  # worse than SAH


def test_eta_is_undefined_when_the_oracle_has_no_gain():
    sah = np.array([100.0, 100.0])
    assert np.isnan(BS.pooled_eta(sah, sah, sah))


# -- the bootstrap ------------------------------------------------------------------------------------------

def test_draws_are_reproducible_and_in_range():
    a = BS.split_bootstrap_draws(7, 50, 3)
    assert a.shape == (50, 7) and a.min() >= 0 and a.max() < 7
    assert (a == BS.split_bootstrap_draws(7, 50, 3)).all()
    assert not (a == BS.split_bootstrap_draws(7, 50, 4)).all()
    with pytest.raises(ValueError):
        BS.split_bootstrap_draws(0, 50, 3)


def test_a_constant_ratio_has_no_width():
    sah = np.array([10.0, 20.0, 30.0, 40.0])
    got = BS.ratio_ci(0.9 * sah, sah, np.array([0, 1, 2, 3]), BS.split_bootstrap_draws(4, 200, 1), 0.95)
    assert got == pytest.approx((0.9, 0.9, 0.9))


def test_views_of_one_direction_move_together():
    """Two directions over two distances. A view-level resample could mix them; a direction-level one has only
    three outcomes."""
    cost, sah = np.array([9.0, 9.0, 11.0, 11.0]), np.full(4, 10.0)
    dirs = np.array([0, 0, 1, 1])
    draws = np.array([[0, 0], [1, 1], [0, 1]])
    assert BS.ratio_ci(cost, sah, dirs, draws, 1.0)[1:] == pytest.approx((0.9, 1.1))


def test_the_eta_range_uses_the_same_draws_and_skips_gainless_resamples():
    cost, sah, opt = np.array([95.0, 100.0]), np.array([100.0, 100.0]), np.array([90.0, 100.0])
    dirs = np.array([0, 1])
    draws = np.array([[0, 0], [1, 1], [0, 1]])  # the [1, 1] resample has no oracle gain: left out
    point, low, high = BS.eta_ci(cost, sah, opt, dirs, draws, 1.0)
    assert point == pytest.approx(0.5) and low == pytest.approx(0.5) and high == pytest.approx(0.5)


def test_mismatched_draws_are_refused():
    with pytest.raises(ValueError):
        BS.ratio_ci(np.ones(4), np.ones(4), np.array([0, 1, 2, 3]), BS.split_bootstrap_draws(3, 10, 1), 0.95)


# -- a region -----------------------------------------------------------------------------------------------

def test_measure_region_reads_every_arm_on_the_same_views():
    views = [0, 1, 2, 10, 11, 12]  # directions 0..2 at two distances
    arms = arms_for({1: 0.92, 2: 0.99}, views)
    m = BS.measure_region(arms, views, D, [1, 2], model_arm="early", resamples=100, seed=1, level=0.95)
    assert m["views"] == 6 and m["directions"] == 3 and not m["empty"]
    assert m["oracle_vs_sah"][0] == pytest.approx(0.9) and m["constant_vs_sah"][0] == pytest.approx(0.96)
    assert m["oracle_gain_vs_constant_pct"] == pytest.approx(100 * (1 - 90 / 96))
    assert m["seeds"]["1"]["vs_sah"][0] == pytest.approx(0.92)
    assert m["seeds"]["1"]["vs_constant"][0] == pytest.approx(92 / 96)
    assert m["seeds"]["1"]["eta"][0] == pytest.approx(0.8)
    assert m["seeds"]["2"]["eta"][0] == pytest.approx(0.1)
    assert m["seeds"]["1"]["vs_lookup"][0] == pytest.approx(92 / 93)
    assert m["lookup"]["eta"][0] == pytest.approx(0.7)


def test_an_empty_region_is_marked_empty_and_passes_nothing():
    m = BS.measure_region(arms_for({1: 0.9}, [0]), [], D, [1], model_arm="early", resamples=10, seed=1, level=0.95)
    assert m["empty"]
    row = BS.gate_row(1, m)
    assert not BS.row_passes(row, min_eta=0.85, max_ci_upper=1.0)


def test_rejected_picks_are_counted():
    arms = arms_for({1: 0.92}, [0, 1])
    arms["early_seed1"]["1"]["degenerate"] = 1
    m = BS.measure_region(arms, [0, 1], D, [1], model_arm="early", resamples=10, seed=1, level=0.95)
    assert m["seeds"]["1"]["rejected_picks"] == 1


# -- the sentence and the lookup note -----------------------------------------------------------------------

def _band(factors, n_dirs=3):
    views = list(range(n_dirs)) + [D + i for i in range(n_dirs)]
    return BS.measure_region(arms_for(factors, views), views, D, list(factors), model_arm="early", resamples=50, seed=1,
                             level=0.95)


def test_works_up_to_stops_at_the_first_band_a_seed_fails():
    per_band = {"0-3": {"empty": True, "views": 0, "directions": 0, "seeds": {}},
                "3-6": _band({1: 0.91, 2: 0.905}), "6-15": _band({1: 0.91, 2: 0.99}), "over 15": _band({1: 0.91, 2: 0.91})}
    got = BS.works_up_to(["0-3", "3-6", "6-15", "over 15"], [3, 6, 15, 20], per_band, [1, 2], min_eta=0.85,
                         max_ci_upper=1.0, min_directions=300)
    assert got["limit_deg"] == 6.0 and "works up to 6 degrees" in got["sentence"]
    assert got["notes"][0] == "0-3: no test direction"
    assert "thin: 3 directions" in got["notes"][1] and "1/2 seeds pass" in got["notes"][2]
    assert len(got["notes"]) == 3  # nothing beyond the first failing band is read


def test_works_up_to_says_so_when_the_nearest_band_fails():
    got = BS.works_up_to(["0-3", "3-6"], [3, 6], {"0-3": _band({1: 0.99}), "3-6": _band({1: 0.9})}, [1], min_eta=0.85,
                         max_ci_upper=1.0, min_directions=1)
    assert got["limit_deg"] is None and "does not work" in got["sentence"]


def test_ranges_overlap():
    assert BS.ranges_overlap((0.95, 0.94, 0.96), (0.955, 0.95, 0.97))
    assert not BS.ranges_overlap((0.95, 0.94, 0.96), (0.98, 0.97, 0.99))
    assert not BS.ranges_overlap(BS.NO_CI, (0.98, 0.97, 0.99))


def test_the_lookup_note_says_when_a_table_is_enough():
    views = [0, 1, 2, 10, 11, 12]
    same = BS.measure_region(arms_for({1: 0.93, 2: 0.93}, views, lookup=93.0), views, D, [1, 2], model_arm="early",
                             resamples=50, seed=1, level=0.95)
    note = BS.lookup_note(same, [1, 2])
    assert note["table_is_enough"] and "a table, not a network, is enough" in note["line"]
    better = BS.measure_region(arms_for({1: 0.91, 2: 0.91}, views, lookup=95.0), views, D, [1, 2], model_arm="early",
                               resamples=50, seed=1, level=0.95)
    assert not BS.lookup_note(better, [1, 2])["table_is_enough"]


def test_the_band_table_has_one_column_per_band_and_marks_empty_bands():
    per_band = {"0-3": {"empty": True}, "3-6": _band({1: 0.91})}
    lines = BS.band_table(["0-3", "3-6"], per_band, [1])
    assert lines[0] == "| | 0-3 deg | 3-6 deg |"
    assert all(line.count("|") == 4 for line in lines)
    assert "no views" in lines[2] and "seed 1: eta" in lines[-1]


# -- the baselines' picks -----------------------------------------------------------------------------------

def test_candidate_cells_map_to_axis_and_offset():
    assert K.candidate_params(0) == (0, 0.0)
    assert K.candidate_params(50) == (0, 1.0)
    assert K.candidate_params(51 + 25) == (1, 0.5)
    assert K.candidate_params(152) == (2, 1.0)
    with pytest.raises(ValueError):
        K.candidate_params(153)


def test_root_rows_are_family_zero_and_refuse_nonsense():
    assert K.root_row(7, 2, 0.25) == [7, 0, 2, 0.25, 0.0, 0.0]
    assert K.root_row(7, 2, 1.5)[3] == 1.0
    with pytest.raises(ValueError):
        K.root_row(7, 3, 0.5)
    with pytest.raises(ValueError):
        K.root_row(7, 1, float("nan"))


def test_the_best_fixed_plane_is_the_cheapest_cell_over_training_views_with_rejections_charged_sah():
    costs = np.full((3, 153), 10.0)
    costs[:, 60] = [5.0, 5.0, np.inf]   # cheapest where valid, rejected on one view (charged SAH = 30)
    costs[:, 100] = [9.0, 9.0, 9.0]
    sah = np.array([30.0, 30.0, 30.0])
    assert K.best_constant_cell(costs, sah) == 100          # 27 < 5 + 5 + 30
    assert K.best_constant_cell(costs[:2], sah[:2]) == 60
    assert K.constant_cost(costs, sah, 60).tolist() == [5.0, 5.0, 30.0]
    assert K.constant_rows([4, 5], 60) == [[4, 0, 1, 0.18, 0.0, 0.0], [5, 0, 1, 0.18, 0.0, 0.0]]
    with pytest.raises(ValueError):
        K.best_constant_cell(costs[:, :10], sah)


def test_the_lookup_answers_with_the_nearest_trained_direction_at_the_same_distance():
    dirs = np.array([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0], [0.9, 0.1, 0], [0.1, 0.1, 0.99]])
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    n = len(dirs)
    train = [0, 1, 2]
    test_views = [3, 4, n + 3, n + 4]  # directions 3 and 4 at two distances
    assert K.nearest_train_views(test_views, dirs, train, n).tolist() == [0, 2, n + 0, n + 2]
    best_axis = np.arange(2 * n) % 3
    best_t = np.linspace(0.1, 0.9, 2 * n)
    rows = K.lookup_rows(test_views, dirs, train, n, best_axis, best_t)
    assert rows[0] == [3, 0, int(best_axis[0]), float(best_t[0]), 0.0, 0.0]
    assert rows[3] == [n + 4, 0, int(best_axis[n + 2]), float(best_t[n + 2]), 0.0, 0.0]


def test_the_lookup_refuses_a_test_view_on_a_training_direction():
    dirs = np.eye(3)
    with pytest.raises(ValueError):
        K.nearest_train_views([0], dirs, [0, 1], 3)
