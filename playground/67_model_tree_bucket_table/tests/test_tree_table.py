"""
Idea 67: small tests, on small fixtures. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/67_model_tree_bucket_table/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))

import gate_spec  # noqa: E402
import tree_table as M  # noqa: E402
import run_flow as F  # noqa: E402

PLAN_GATE = ("for every mesh (bunny, dragon_res4, dragon_res3): pooled merged cost / pooled SAH cost on the held-out "
             "views < 1, and the upper end of its 95 % cell-cluster bootstrap CI < 1")


def _rows(ratio: float, upper: float, meshes=("bunny", "dragon_res4", "dragon_res3")):
    return [{"unit": m, "ratio_vs_sah": ratio, "ratio_vs_sah_ci_upper": upper} for m in meshes]


# -- split_cell_draws and the cell-cluster CI ---------------------------------------------

def test_split_cell_draws_is_reproducible_and_in_range():
    a = M.split_cell_draws(7, 50, 11)
    b = M.split_cell_draws(7, 50, 11)
    c = M.split_cell_draws(7, 50, 12)
    assert a.shape == (50, 7)
    assert a.min() >= 0 and a.max() < 7
    assert np.array_equal(a, b)
    assert not np.array_equal(a, c)


def test_split_cell_draws_refuses_no_cells_or_no_resamples():
    with pytest.raises(ValueError):
        M.split_cell_draws(0, 10, 1)
    with pytest.raises(ValueError):
        M.split_cell_draws(4, 0, 1)


def test_pooled_ratio_refuses_mismatched_or_zero_sah():
    assert M.pooled_ratio([1.0, 2.0], [2.0, 2.0]) == pytest.approx(0.75)
    with pytest.raises(ValueError):
        M.pooled_ratio([1.0], [1.0, 2.0])
    with pytest.raises(ValueError):
        M.pooled_ratio([1.0], [0.0])


def test_ci_is_one_when_the_merged_cost_equals_sah():
    cells = np.array([0, 0, 1, 2, 2, 3])
    sah = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 6.0])
    draws = M.split_cell_draws(4, 200, 3)
    ci = M.cell_cluster_ci(sah, sah, cells, draws, 0.95)
    assert ci.ratio == pytest.approx(1.0)
    assert ci.low == pytest.approx(1.0) and ci.high == pytest.approx(1.0)


def test_ci_of_a_uniform_half_cost_is_one_half():
    cells = np.array([0, 0, 1, 1, 2])
    sah = np.array([2.0, 2.0, 4.0, 4.0, 8.0])
    draws = M.split_cell_draws(3, 300, 5)
    ci = M.cell_cluster_ci(sah / 2.0, sah, cells, draws, 0.95)
    assert ci.ratio == pytest.approx(0.5)
    assert ci.low == pytest.approx(0.5) and ci.high == pytest.approx(0.5)


def test_ci_resamples_whole_cells():
    cost = np.array([1.0, 1.0, 3.0])
    sah = np.array([2.0, 2.0, 2.0])
    cells = np.array([0, 0, 1])
    # Cell 0 drawn twice: its two views count twice. Cell 1 drawn twice: its one view counts twice.
    draws = np.array([[0, 0], [1, 1], [0, 1]])
    ci = M.cell_cluster_ci(cost, sah, cells, draws, 0.95)
    assert ci.ratio == pytest.approx(5.0 / 6.0)
    assert 0.5 - 1e-9 <= ci.low <= ci.ratio <= ci.high <= 1.5 + 1e-9


def test_ci_refuses_draws_of_the_wrong_width_and_bad_level():
    cost, sah, cells = np.ones(3), np.ones(3), np.array([0, 0, 1])
    with pytest.raises(ValueError):
        M.cell_cluster_ci(cost, sah, cells, np.zeros((4, 3), np.int64), 0.95)
    with pytest.raises(ValueError):
        M.cell_cluster_ci(cost, sah, cells, np.zeros((4, 2), np.int64), 1.5)


# -- the table's choices ------------------------------------------------------------------

def test_best_index_ties_to_the_lower_index_and_refuses_empty():
    assert M.best_index([2.0, 1.0, 1.0]) == 1
    with pytest.raises(ValueError):
        M.best_index([])
    with pytest.raises(ValueError):
        M.best_index([1.0, float("nan")])


def test_nearest_source_takes_filled_cells_and_ties_to_the_lower_index():
    centers = np.array([[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
    source = M.nearest_source(centers, [True, False, True])
    assert source.tolist() == [0, 0, 2]  # cell 1 is equidistant from 0 and 2: the lower index
    assert M.nearest_source(centers, [True, True, True]).tolist() == [0, 1, 2]
    with pytest.raises(ValueError):
        M.nearest_source(centers, [False, False, False])


# -- the gate ----------------------------------------------------------------------------

def test_gate_passes_below_the_bound_and_fails_at_or_beyond_it():
    spec = F.GATE_SPEC
    assert spec.evaluate(_rows(0.9, 0.99), expected=3).verdict == "PASS"
    assert spec.evaluate(_rows(0.9, 0.9999), expected=3).verdict == "PASS"
    # The criteria are strict (< 1): a value equal to the bound is not below it.
    assert spec.evaluate(_rows(0.9, 1.0), expected=3).verdict == "FAIL"
    assert spec.evaluate(_rows(1.0, 1.0000001), expected=3).verdict == "FAIL"
    assert spec.evaluate(_rows(1.0000001, 0.9), expected=3).verdict == "FAIL"


def test_gate_fails_with_a_missing_unit():
    assert F.GATE_SPEC.evaluate(_rows(0.9, 0.99, ("bunny", "dragon_res4")), expected=3).verdict == "FAIL"


def test_gate_text_and_spec_are_the_declared_ones():
    assert F.GATE == PLAN_GATE
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.unit == "mesh"
    assert F.GATE_SPEC.min_units == 3 and F.GATE_SPEC.model_scored is True
    assert F.GATE_SPEC.min_seeds_full == 3 and F.GATE_SPEC.min_views_full == 256
    assert [(c.metric, c.op, c.threshold) for c in F.GATE_SPEC.criteria] == [
        ("ratio_vs_sah", "<", 1.0), ("ratio_vs_sah_ci_upper", "<", 1.0)]
    assert isinstance(F.GATE_SPEC, gate_spec.GateSpec)


def test_configuration_is_the_declared_one():
    cfg = json.loads((IDEA / "configs" / "tree.json").read_text(encoding="utf-8"))
    assert tuple(F.MESHES) == ("bunny", "dragon_res4", "dragon_res3")
    assert cfg["views"] == 1024 and cfg["rays"] == 64 and cfg["datagen_seed"] == 1337
    assert cfg["seeds"] == [1337, 7, 42] and cfg["epochs"] == 120 and cfg["views_holdout"] == 256
    assert cfg["levels"] == 2 and cfg["labels_max_depth"] == 3 and F.T.FACES * cfg["cells_per_side"] ** 2 == 96
    assert cfg["ci_level"] == 0.95
    table = json.loads((IDEA.parent / "65_structure_bucket_table" / "configs" / "table.json").read_text(encoding="utf-8"))
    for mesh in ("dragon_res4", "dragon_res3"):
        assert cfg["meshes"][mesh] == table["meshes"][mesh]
    assert cfg["meshes"]["bunny"] is None and table["meshes"]["bunny"] is None


def test_a_model_with_no_split_stops_the_table_as_incomplete_not_a_crash():
    # Static check, so the flow never runs: the table stage must raise Incomplete, with the mesh and
    # seed named, before it calls nearest_source (which refuses a table with no candidate at all).
    source = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    guard = source.index("if not filled.any():")
    # The message is split across two string literals in run_flow.py, so each half is searched for alone.
    message = source.index("the model produced no split on any training view, ")
    assert source.index("so there is no tree to store") > message
    call = source.index("M.nearest_source(centers, filled)")
    assert guard < message < call
    assert "raise Incomplete(f\"{mesh} seed {seed}:" in source


# -- rule 9: no random draw outside a split_* function ---------------------------------------

BANNED = {"default_rng", "RandomState", "rand", "randn", "random", "shuffle", "permutation", "choice",
          "integers", "uniform", "normal"}


def test_random_draws_only_inside_split_functions():
    offenders = []
    for path in sorted((IDEA / "scripts").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                parents[child] = parent
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr in BANNED:
                cur = node
                while cur in parents and not isinstance(cur, ast.FunctionDef):
                    cur = parents[cur]
                name = cur.name if isinstance(cur, ast.FunctionDef) else "<module>"
                if not name.startswith("split_"):
                    offenders.append(f"{path.name}:{node.lineno} {node.attr} in {name}")
    assert not offenders, offenders
