"""
Idea 71: small tests, on small fixtures. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/71_structure_kmeans_swap/tests -p no:cacheprovider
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
import swap_core as Q  # noqa: E402
import run_flow as F  # noqa: E402


def test_clean_table_puts_sah_first_and_scores_non_finite_entries_as_sah():
    entrants = np.array([[1.0, np.inf], [np.nan, 4.0]])
    sah = np.array([2.0, 3.0])
    table = Q.clean_table(entrants, sah)
    assert table.tolist() == [[2.0, 1.0, 2.0], [3.0, 3.0, 4.0]]
    assert np.isinf(entrants[0, 1])  # the input is not changed


def test_clean_table_refuses_a_sah_cost_that_is_not_finite_and_positive():
    with pytest.raises(ValueError):
        Q.clean_table(np.ones((1, 2)), np.array([0.0]))
    with pytest.raises(ValueError):
        Q.clean_table(np.ones((1, 2)), np.array([np.inf]))


def test_view_keys_are_the_unit_direction_and_the_log_radius():
    directions = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0]])
    radii = np.array([2.0, 4.0])
    keys = Q.view_keys(directions, radii)
    assert keys.shape == (2, 4)
    assert np.allclose(keys[:, :3], directions)
    assert np.allclose(keys[:, 3], np.log(radii))


def test_view_keys_refuse_a_view_on_its_target():
    with pytest.raises(ValueError):
        Q.view_keys(np.array([[0.0, 0.0, 1.0]]), np.array([0.0]))


def test_direction_keep_keeps_every_stride_th_direction_in_each_shell():
    # Two shells of 10 directions: views 0..19. Stride 5 keeps directions 0, 5 of each shell.
    assert Q.direction_keep(20, 10, 5).tolist() == [0, 5, 10, 15]
    assert Q.direction_keep(20, 10, 1).tolist() == list(range(20))


def test_best_single_is_the_lowest_pooled_column_and_a_tie_keeps_the_lower():
    costs = np.array([[2.0, 1.0, 3.0], [2.0, 3.0, 1.0], [2.0, 1.0, 3.0]])
    assert Q.best_single(costs, np.array([0, 1, 2])) == 1  # pooled: 6, 5, 7
    assert Q.best_single(np.array([[1.0, 1.0], [1.0, 1.0]]), np.array([0, 1])) == 0


def test_cluster_structures_gives_an_empty_cluster_the_fallback_column():
    costs = np.array([[1.0, 5.0], [4.0, 2.0]])
    labels = np.array([0, 0])
    # Cluster 0 pools to 5 on column 0 and 7 on column 1; cluster 1 has no member and takes the fallback 1.
    assert Q.cluster_structures(costs, labels, 2, fallback=1).tolist() == [0, 1]


def test_pooled_ratio_is_nan_unless_every_value_is_finite():
    assert Q.pooled_ratio(np.array([1.0, 2.0]), np.array([2.0, 2.0])) == pytest.approx(0.75)
    assert np.isnan(Q.pooled_ratio(np.array([np.inf]), np.array([1.0])))


def test_time_priced_ratio_prices_each_pick_and_the_single_column():
    km = np.array([1.0, 1.0])
    picks = np.array([0, 1])
    single = np.array([2.0, 2.0])
    price = np.array([1.0, 3.0])
    # Numerator: 1*1 + 1*3 = 4. Denominator: the single column 1 at price 3: (2 + 2) * 3 = 12.
    assert Q.time_priced_ratio(km, picks, single, 1, price) == pytest.approx(4.0 / 12.0)


def _fixture():
    """Eight training views and two held-out views. Group A sits near x = 0, group B near x = 10.
    Column 0 is SAH (2.0 everywhere). Column 1 costs 1.0 on A and 3.0 on B; column 2 is the reverse."""
    a_keys = [[0.0, 0.01 * i, 0.0, 0.0] for i in range(4)]
    b_keys = [[10.0, 0.01 * i, 0.0, 0.0] for i in range(4)]
    held_keys = [[0.0, 0.005, 0.0, 0.0], [10.0, 0.005, 0.0, 0.0]]
    keys = np.array(a_keys + b_keys + held_keys)
    costs = Q.clean_table(np.array([[1.0, 3.0]] * 4 + [[3.0, 1.0]] * 4 + [[1.0, 3.0], [3.0, 1.0]]),
                          np.full(10, 2.0))
    dirs = np.arange(10, dtype=np.int64)  # each view its own direction: no group spans the folds
    train = np.array([True] * 8 + [False] * 2)
    test = ~train
    return keys, costs, dirs, train, test


def test_one_cluster_per_training_view_pays_the_nearest_training_views_cheapest_column():
    keys, costs, dirs, train, test = _fixture()
    res = Q.evaluate(keys, costs, dirs, train, test, 1, k=8, iters=1)
    rows = res.pop("rows")
    assert res["single_column"] == 0                      # pooled 16, 16, 16: the tie keeps SAH
    assert rows["kmeans_cost"].tolist() == [1.0, 1.0]    # held A -> column 1, held B -> column 2
    assert res["kmeans_vs_single"] == pytest.approx(0.5)
    assert res["kmeans_vs_sah"] == pytest.approx(0.5)
    assert res["ceiling_vs_single"] == pytest.approx(0.5)
    assert res["picks_by_column"] == [0, 1, 1]
    assert res["empty_clusters"] == 0
    assert res["train_views"] == 8 and res["heldout_views"] == 2


def test_the_fit_never_reads_the_held_out_costs():
    keys, costs, dirs, train, test = _fixture()
    first = Q.evaluate(keys, costs, dirs, train, test, 2, k=2, iters=5)
    changed = costs.copy()
    changed[test] = 9.0 * changed[test]
    second = Q.evaluate(keys, changed, dirs, train, test, 2, k=2, iters=5)
    assert first["single_column"] == second["single_column"]
    assert first["empty_clusters"] == second["empty_clusters"]


def test_the_same_seed_gives_the_same_result():
    keys, costs, dirs, train, test = _fixture()
    a = Q.evaluate(keys, costs, dirs, train, test, 3, k=2, iters=5)
    b = Q.evaluate(keys, costs, dirs, train, test, 3, k=2, iters=5)
    assert a["picks_by_column"] == b["picks_by_column"]
    assert a["kmeans_vs_single"] == b["kmeans_vs_single"]


def test_evaluate_refuses_costs_that_were_not_cleaned():
    keys, costs, dirs, train, test = _fixture()
    costs[0, 1] = np.inf
    with pytest.raises(ValueError):
        Q.evaluate(keys, costs, dirs, train, test, 1, k=2, iters=1)


def _gate_rows(ratio: float, upper: float, meshes=None):
    return [{"unit": m, "ratio_vs_best_single": ratio, "ratio_vs_best_single_ci_upper": upper}
            for m in (meshes or F.MESHES)]


def test_gate_spec_is_quoted_verbatim_and_names_the_unit():
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.min_units == 3
    assert F.GATE_SPEC.baseline_nested is True
    assert gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []


def test_gate_passes_just_below_the_bound():
    assert F.GATE_SPEC.evaluate(_gate_rows(0.99999, 0.999999), expected=3).verdict == "PASS"


def test_gate_fails_at_the_bound_because_the_bound_is_strict():
    assert F.GATE_SPEC.evaluate(_gate_rows(1.0, 0.9), expected=3).verdict == "FAIL"


def test_gate_fails_when_the_ci_upper_bound_reaches_the_bound():
    assert F.GATE_SPEC.evaluate(_gate_rows(0.9, 1.0), expected=3).verdict == "FAIL"


def test_gate_fails_with_a_mesh_missing():
    result = F.GATE_SPEC.evaluate(_gate_rows(0.9, 0.95, meshes=F.MESHES[:2]), expected=3)
    assert result.verdict == "FAIL"
    assert "only 2/3" in result.detail


def test_gate_fails_on_a_nan_row():
    assert F.GATE_SPEC.evaluate(_gate_rows(float("nan"), 0.9), expected=3).verdict == "FAIL"


def _random_calls(path: Path):
    """(call text, enclosing function name or None) of every call that draws random numbers."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    parents = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            text = ast.unparse(node.func)
            if "random" in text or "default_rng" in text:
                cur, fname = node, None
                while cur in parents:
                    cur = parents[cur]
                    if isinstance(cur, ast.FunctionDef):
                        fname = cur.name
                        break
                yield text, fname


@pytest.mark.parametrize("name", ["swap_core.py", "run_flow.py"])
def test_random_draws_live_only_in_split_functions(name):
    path = IDEA / "scripts" / name
    for text, fname in _random_calls(path):
        assert fname is not None and fname.startswith("split_"), f"{name}: {text} outside a split_ function"
