"""
Idea 65: small tests, on small data. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/65_structure_bucket_table/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gate_spec  # noqa: E402
import table_core as T  # noqa: E402
import run_flow as F  # noqa: E402


def fibonacci(n: int) -> np.ndarray:
    i = np.arange(n) + 0.5
    y = 1.0 - 2.0 * i / n
    r = np.sqrt(1.0 - y * y)
    phi = i * np.pi * (3.0 - np.sqrt(5.0))
    return np.stack([r * np.cos(phi), y, r * np.sin(phi)], axis=1)


def test_cell_index_covers_the_cube_map_and_matches_the_centres():
    per_side = 4
    cells = T.cell_index(fibonacci(4000), per_side)
    assert cells.min() >= 0 and cells.max() < T.FACES * per_side ** 2
    assert len(np.unique(cells)) == T.FACES * per_side ** 2
    centers = T.cell_centers(per_side)
    assert np.array_equal(T.cell_index(centers, per_side), np.arange(len(centers)))


def test_each_cell_keeps_its_cheapest_entrant():
    directions = np.array([[1.0, 0.0, 0.0], [-1.0, 0.0, 0.0]])
    costs = np.array([[5.0, 1.0], [1.0, 5.0]])
    table = T.fit_table(costs, directions, np.array([0, 1]), 1)
    picked, picks = T.apply_table(table, costs, directions, np.array([0, 1]))
    assert picks.tolist() == [1, 0]
    assert picked.tolist() == [1.0, 1.0]


def test_the_fit_reads_training_rows_only():
    directions = np.array([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    costs = np.array([[1.0, 5.0], [9.0, 2.0]])
    first = T.fit_table(costs, directions, np.array([0]), 1)
    changed = costs.copy()
    changed[1] = [1000.0, 0.5]
    second = T.fit_table(changed, directions, np.array([0]), 1)
    assert np.array_equal(first.entrant_of_cell, second.entrant_of_cell)


def test_an_empty_cell_uses_the_nearest_filled_cell():
    directions = np.array([[1.0, 0.0, 0.0]])
    costs = np.array([[5.0, 1.0]])
    table = T.fit_table(costs, directions, np.array([0]), 1)
    assert table.empty_cells == T.FACES - 1
    assert set(table.entrant_of_cell.tolist()) == {1}


def test_an_entrant_with_no_cost_is_never_chosen():
    directions = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    costs = np.array([[np.inf, 3.0], [np.inf, 4.0]])
    assert T.best_single(costs, np.array([0, 1])) == 1
    with pytest.raises(ValueError):
        T.best_single(np.full((2, 2), np.inf), np.array([0, 1]))


def test_the_table_cannot_beat_the_per_view_ceiling():
    rng = np.random.default_rng(3)  # test fixture only
    directions = fibonacci(300)
    costs = rng.uniform(1.0, 2.0, (300, 4))
    train, heldout = np.arange(0, 300, 2), np.arange(1, 300, 2)
    table = T.fit_table(costs, directions, train, 2)
    picked, _ = T.apply_table(table, costs, directions, heldout)
    assert picked.sum() >= T.oracle_costs(costs, heldout, range(4)).sum()


def test_gate_is_the_declared_one():
    assert F.CFG["gate_max_ratio"] == 0.97
    assert tuple(F.MESHES) == ("bunny", "dragon_res4", "dragon_res3")
    assert F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.min_units == 6
    good = [{"unit": f"m{i}", "ratio_vs_best_single": 0.97} for i in range(6)]
    assert F.GATE_SPEC.evaluate(good, expected=6).verdict == "PASS"
    bad = good[:5] + [{"unit": "m5", "ratio_vs_best_single": 0.9701}]
    assert F.GATE_SPEC.evaluate(bad, expected=6).verdict == "FAIL"
    assert F.GATE_SPEC.evaluate(good[:5], expected=6).verdict == "FAIL"
    assert isinstance(F.GATE_SPEC, gate_spec.GateSpec)


def test_scripts_hold_no_random_draw_of_their_own():
    for path in sorted((IDEA / "scripts").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        assert not names & {"default_rng", "RandomState", "rand", "randn"}, path.name
