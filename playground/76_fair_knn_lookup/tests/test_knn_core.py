"""Idea 76: pure tests of scripts/knn_core.py and the gate text. Synthetic arrays only: no binaries, no datasets, no torch."""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "73_direction_distance_table" / "scripts"))

import bar_core as BAR  # noqa: E402
import knn_core as KC  # noqa: E402

# plan_enhance_top_ideas.md section 2, verbatim
GATE_TEXT = ("for every mesh measured, at least 8 meshes, taking the worst of 3 seeds where the idea has seeds: on the "
             "held-out unseen directions (cap_holdout), pooled cost / pooled default SAH cost < 1, the upper end of its "
             "95 % bootstrap CI over whole directions < 1, and the pooled cost is below that of more than half of the "
             "measured panel members on that mesh, on the same views and rays.")


def make_data(dirs, log_r=None, shells=None, sah=None):
    n = len(dirs)
    return SimpleNamespace(
        direction_id=np.arange(n, dtype=np.int64),
        key_direction=np.asarray(dirs, dtype=np.float64),
        key_log_radius=np.zeros(n) if log_r is None else np.asarray(log_r, dtype=np.float64),
        shell_id=np.zeros(n, dtype=np.int64) if shells is None else np.asarray(shells, dtype=np.int64),
        sah=np.ones(n) if sah is None else np.asarray(sah, dtype=np.float64),
    )


def test_gate_text_and_spec():
    assert BAR.GATE == GATE_TEXT
    assert "for every mesh measured" in GATE_TEXT
    spec = BAR.make_gate_spec()
    assert spec.quantifier == "every"
    assert spec.unit == "mesh"
    assert spec.min_units == 8
    assert {c.metric for c in spec.criteria} == {"ratio_vs_sah", "ci_upper", "panel_beaten_fraction"}


def test_cost_mean_argmin_hand_case():
    # query 3 sits between fit rows 0 and 1 (equal distance); row 2 is far and not among 2 neighbours
    dirs = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]]
    data = make_data(dirs)
    cost = np.array([[1, 2, 9], [3, 1, 0], [9, 9, 9], [-1e9, -1e9, -1e9]], dtype=np.float64)
    picks = KC.fit_predict(data, [0, 1, 2], [3], cost, k=2, beta=0.0, lam=0.0)
    # mean of [1,2,9] and [3,1,0] is [2,1.5,4.5]: plane 1 (each neighbour alone would pick 0 or 2)
    assert picks.tolist() == [1]


def test_query_costs_are_never_read():
    dirs = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0]]
    data = make_data(dirs)
    clean = np.array([[1, 2, 9], [3, 1, 0], [9, 9, 9], [5, 5, 5]], dtype=np.float64)
    poisoned = clean.copy()
    poisoned[3] = np.nan
    a = KC.fit_predict(data, [0, 1, 2], [3], clean, k=2, beta=0.5, lam=2.0)
    b = KC.fit_predict(data, [0, 1, 2], [3], poisoned, k=2, beta=0.5, lam=2.0)
    assert a.tolist() == b.tolist()


def test_same_shell_restricts_neighbours():
    # row 0 is the nearest direction but lies in shell 1; the query is in shell 0
    dirs = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.99, 0.01, 0]]
    shells = [1, 0, 0, 0]
    data = make_data(dirs, shells=shells)
    cost = np.array([[0, 9, 9], [9, 0, 9], [9, 9, 0], [-1e9, -1e9, -1e9]], dtype=np.float64)
    assert KC.fit_predict(data, [0, 1, 2], [3], cost, k=1, beta=0.5, lam=0.0).tolist() == [0]
    assert KC.fit_predict(data, [0, 1, 2], [3], cost, k=1, beta="same_shell", lam=0.0).tolist() == [1]


def test_shrinkage_returns_to_constant_for_large_lam():
    # the nearest fit row (2) prefers plane 1; the pooled constant prefers plane 0
    dirs = [[1, 0, 0], [0, 1, 0], [0, 0, 1], [0.01, 0, 1]]
    data = make_data(dirs)
    cost = np.array([[0, 9, 9], [1, 9, 9], [9, 0, 9], [-1e9, -1e9, -1e9]], dtype=np.float64)
    assert KC.fit_predict(data, [0, 1, 2], [3], cost, k=1, beta=0.0, lam=0.0).tolist() == [1]
    assert KC.fit_predict(data, [0, 1, 2], [3], cost, k=1, beta=0.0, lam=1e9).tolist() == [0]
    constant = KC.constant_pick(data, cost, [0, 1, 2])
    assert constant == 0
    assert KC.fit_predict(data, [0, 1, 2], [3], cost, k=1, beta=0.0, lam=1e9).tolist() == [constant]


def test_rejected_cells_never_picked():
    # planes 0 is rejected (+inf) on both fit rows, so no finite evidence exists for it
    dirs = [[1, 0, 0], [0, 1, 0], [0.99, 0.01, 0]]
    data = make_data(dirs)
    inf = np.inf
    cost = np.array([[inf, 5, 9], [inf, 6, 8], [-1e9, -1e9, -1e9]], dtype=np.float64)
    for lam in (0.0, 2.0):
        picks = KC.fit_predict(data, [0, 1], [2], cost, k=2, beta=0.0, lam=lam)
        assert picks.tolist() != [0]
        assert picks.tolist() == [1]


def test_winner_vote_ties_go_to_nearest_voter():
    dirs = [[1, 0, 0], [0.99, 0.1, 0], [0, 0, 1], [0.98, 0.2, 0]]
    data = make_data(dirs)
    cost = np.array([[0, 5, 5], [5, 0, 5], [5, 5, 0], [-1e9, -1e9, -1e9]], dtype=np.float64)
    # three different winners, one vote each: the nearest voter (row 1) wins the tie
    assert KC.winner_vote(data, [0, 1, 2], [3], cost, k=5).tolist() == [1]


def test_tuning_ties_go_to_smallest_k_then_lam(monkeypatch):
    data = make_data(np.eye(3).tolist() + [[1, 1, 0]])
    fit = np.array([0, 1, 2])
    inner = np.array([3])
    monkeypatch.setattr(KC, "inner_cap_rows", lambda _data: (fit, inner))
    cost = np.full((4, 3), 2.0)  # every plane costs the same everywhere: every setting ties
    grid = {"k": [5, 1, 3], "beta": [0.5, "same_shell"], "lam": [8, 0, 2]}
    choice = KC.tune(data, cost, grid)
    assert choice["k"] == 1
    assert choice["lam"] == 0.0
    assert choice["beta"] == 0.5
    assert choice["grid_size"] == 3 * 2 * 3


def test_tune_on_given_rows_uses_only_those_rows(monkeypatch):
    # knn_core imports bar_core.inner_cap_rows by name, so the fake is installed in knn_core. It splits the rows it is
    # given (data.train_rows) into a direction-disjoint inner cap (the lowest direction id) and fit rows.
    seen = []

    def fake_inner_cap_rows(data):
        rows = np.asarray(data.train_rows, dtype=np.int64)
        seen.append(rows.tolist())
        dirs = np.asarray(data.direction_id)[rows]
        inner_mask = dirs == dirs.min()
        return rows[~inner_mask], rows[inner_mask]

    monkeypatch.setattr(KC, "inner_cap_rows", fake_inner_cap_rows)
    # five directions, one per row; row 4 is outside `rows` and must never be read
    dirs = [[0, 1, 0], [0, 1, 0], [1, 0, 0], [0, 0, 1], [0, 0, 1]]
    data = make_data(dirs)
    cost = np.full((5, 3), 2.0)
    cost[4] = np.nan  # a row outside `rows` must never be read
    grid = {"k": [3, 1], "beta": [0.5], "lam": [2, 0]}
    choice = KC.tune(data, cost, grid, rows=[0, 1, 2, 3])
    assert seen == [[0, 1, 2, 3]]
    assert choice["k"] == 1
    assert choice["lam"] == 0.0
    assert choice["inner_pooled"] == pytest.approx(2.0)


def test_oracle_and_constant_are_scored_as_sah_when_rejected():
    data = make_data([[1, 0, 0], [0, 1, 0]], sah=[4.0, 4.0])
    cost = np.array([[np.inf, np.inf], [np.inf, 2.0]], dtype=np.float64)
    assert KC.oracle_picks(cost, [0, 1]).tolist() == [0, 1]
    assert KC.constant_pick(data, cost, [0, 1]) == 1
