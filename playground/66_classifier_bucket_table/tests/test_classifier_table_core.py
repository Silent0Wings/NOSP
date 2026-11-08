"""
Idea 66: small tests, on small data. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/66_classifier_bucket_table/tests -p no:cacheprovider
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
import classifier_table_core as CT  # noqa: E402
import run_flow as F  # noqa: E402


def test_each_cell_keeps_the_pick_with_the_largest_summed_sah_cost():
    # Cell 0: pick 5 has total 10, pick 7 has total 30, so 7 wins. Cell 1 has one view, pick 5.
    cells = np.array([0, 0, 1])
    picks = np.array([5, 7, 5])
    sah = np.array([10.0, 30.0, 4.0])
    table = CT.fit_cell_candidates(cells, picks, sah, per_side=1)
    assert table.candidate_of_cell[0] == 7
    assert table.candidate_of_cell[1] == 5


def test_a_tie_keeps_the_lower_candidate_id():
    cells = np.array([0, 0])
    picks = np.array([9, 3])
    sah = np.array([5.0, 5.0])
    table = CT.fit_cell_candidates(cells, picks, sah, per_side=1)
    assert table.candidate_of_cell[0] == 3


def test_an_empty_cell_takes_a_candidate_of_a_filled_cell():
    cells = np.array([0, 0, 1])
    picks = np.array([5, 7, 5])
    sah = np.array([10.0, 30.0, 4.0])
    table = CT.fit_cell_candidates(cells, picks, sah, per_side=1)
    assert table.empty_cells == 4
    assert set(table.candidate_of_cell.tolist()) <= {5, 7}


def test_held_out_views_get_their_cells_candidate():
    cells = np.array([0, 1])
    picks = np.array([2, 8])
    sah = np.array([1.0, 1.0])
    table = CT.fit_cell_candidates(cells, picks, sah, per_side=1)
    assert CT.apply_cell_candidates(table, np.array([1, 0])).tolist() == [8, 2]


def test_nothing_to_fit_refuses():
    with pytest.raises(ValueError):
        CT.fit_cell_candidates(np.array([], np.int64), np.array([], np.int64), np.array([]), per_side=1)


def test_the_gate_text_names_its_unit_verbatim():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.min_units == len(F.MESHES) == 3


def _row(mesh: str, ratio: float, upper: float) -> dict:
    return {"unit": mesh, "ratio_vs_sah": ratio, "ratio_vs_sah_ci_upper": upper}


def test_the_gate_passes_just_under_the_bound():
    rows = [_row(m, 0.9999, 0.99999) for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "PASS"


def test_the_gate_fails_at_the_bound_because_the_criterion_is_strict():
    # The gate says < 1, so a ratio of exactly 1 is not a pass.
    rows = [_row(m, 1.0, 0.99) for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"


def test_the_gate_fails_just_beyond_the_bound_on_the_ci_upper():
    rows = [_row("bunny", 0.9, 1.0001), _row("dragon_res4", 0.9, 0.99), _row("dragon_res3", 0.9, 0.99)]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"


def test_the_gate_fails_with_a_missing_unit():
    rows = [_row("bunny", 0.5, 0.6), _row("dragon_res4", 0.5, 0.6)]
    result = F.GATE_SPEC.evaluate(rows, expected=3)
    assert result.verdict == "FAIL"


def test_scripts_hold_no_random_draw_of_their_own():
    banned = {"random", "default_rng", "rand", "randn", "permutation", "shuffle", "integers", "choice"}
    for name in ("run_flow.py", "classifier_table_core.py"):
        tree = ast.parse((IDEA / "scripts" / name).read_text(encoding="utf-8"))
        used = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
        used |= {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
        assert not (used & banned), f"{name} draws at random: {sorted(used & banned)}"
