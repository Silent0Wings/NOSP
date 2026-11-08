"""Idea 68: the pure functions of onion_tree_core, on small fixtures, and the rule-9 scan of this idea's code."""
from __future__ import annotations

import ast
import math
import sys
from pathlib import Path

import numpy as np
import pytest

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import onion_tree_core as OC  # noqa: E402


def line_keys(values):
    """Keys of one dimension: a single column, so distances are easy to read."""
    return np.asarray(values, np.float64).reshape(-1, 1)


# -- keys ---------------------------------------------------------------------------------

def test_view_keys_is_direction_then_log_radius():
    dirs = np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]])
    keys = OC.view_keys(dirs, np.array([1.0, math.e]))
    assert keys.shape == (2, 4)
    assert np.allclose(keys[:, :3], dirs)
    assert np.allclose(keys[:, 3], [0.0, 1.0])


def test_view_keys_refuses_a_nonpositive_radius():
    with pytest.raises(ValueError):
        OC.view_keys(np.eye(3), np.array([1.0, 0.0, 2.0]))


# -- folds --------------------------------------------------------------------------------

def test_calibration_split_takes_a_quarter_and_partitions_the_training_views():
    train = np.arange(20)
    keys = np.zeros((20, 4))
    keys[:, 0] = np.arange(20)
    cache, calib = OC.calibration_split(keys, train, fraction=0.25)
    assert len(calib) == 5
    assert len(cache) == 15
    assert set(cache.tolist()) | set(calib.tolist()) == set(range(20))
    assert not set(cache.tolist()) & set(calib.tolist())


def test_calibration_split_spreads_the_calibration_views():
    keys = np.zeros((20, 4))
    keys[:, 0] = np.arange(20)
    _, calib = OC.calibration_split(keys, np.arange(20), fraction=0.25)
    assert calib.min() < 5 and calib.max() > 14  # spread over the ordering, not one end


def test_calibration_split_refuses_too_few_views():
    with pytest.raises(ValueError):
        OC.calibration_split(np.zeros((5, 4)), np.arange(5), fraction=0.15)


# -- lookup -------------------------------------------------------------------------------

def test_nearest_keys_sorted_by_distance():
    cache = line_keys([0, 1, 2, 3, 4, 5])
    rows, dist = OC.nearest_keys(cache, line_keys([0.0]))
    assert rows[0].tolist() == [0, 1, 2, 3, 4]
    assert np.allclose(dist[0], [0, 1, 2, 3, 4])


def test_nearest_keys_refuses_too_few_cached_keys():
    with pytest.raises(ValueError):
        OC.nearest_keys(line_keys([0, 1, 2]), line_keys([0.0]))


def test_lookup_hit_inside_d_max_with_one_root_axis():
    cache = line_keys([0, 1, 2, 3, 4, 5])
    hit, source, dist = OC.lookup(cache, [0, 0, 0, 0, 0, 0], line_keys([0.4]), d_max=0.5)
    assert bool(hit[0]) and int(source[0]) == 0
    assert dist[0] == pytest.approx(0.4)


def test_lookup_misses_beyond_d_max():
    cache = line_keys([0, 1, 2, 3, 4, 5])
    hit, source, _ = OC.lookup(cache, [0, 0, 0, 0, 0, 0], line_keys([0.4]), d_max=0.3)
    assert not bool(hit[0]) and int(source[0]) == -1


def test_lookup_misses_when_the_five_neighbours_disagree_on_the_root_axis():
    cache = line_keys([0, 1, 2, 3, 4, 5])
    hit, _, _ = OC.lookup(cache, [0, 0, 1, 0, 0, 0], line_keys([0.4]), d_max=10.0)
    assert not bool(hit[0])  # row 2 is one of the 5 nearest


def test_lookup_ignores_a_disagreement_outside_the_five_nearest():
    cache = line_keys([0, 1, 2, 3, 4, 5])
    hit, source, _ = OC.lookup(cache, [0, 0, 0, 0, 0, 1], line_keys([0.4]), d_max=10.0)
    assert bool(hit[0]) and int(source[0]) == 0  # row 5 is not among 0..4


def test_lookup_misses_without_a_root_split():
    cache = line_keys([0, 1, 2, 3, 4, 5])
    hit, _, _ = OC.lookup(cache, [OC.NO_ROOT] * 6, line_keys([0.4]), d_max=10.0)
    assert not bool(hit[0])


def test_pick_trees_uses_the_cached_tree_on_a_hit_and_the_model_on_a_miss():
    hit = np.array([True, False])
    source = np.array([3, -1])
    picked = OC.pick_trees(hit, source, ["c0", "c1", "c2", "c3"], ["m0", "m1"])
    assert picked == ["c3", "m1"]


# -- d_max --------------------------------------------------------------------------------

def test_quantile_candidates_are_ten_ascending_quantiles():
    values = np.arange(10, dtype=np.float64)
    cand = OC.quantile_candidates(values)
    assert len(cand) == OC.QUANTILES == 10
    assert np.all(np.diff(cand) >= 0)
    assert cand[-1] == pytest.approx(9.0)


def test_choose_d_max_takes_the_lowest_cost_and_ties_go_to_the_lower_index():
    index, d = OC.choose_d_max([0.1, 0.2, 0.3, 0.4], [3.0, 1.0, 1.0, 2.0])
    assert (index, d) == (1, 0.2)


def test_choose_d_max_skips_a_non_finite_cost():
    index, d = OC.choose_d_max([0.1, 0.2], [float("nan"), 5.0])
    assert (index, d) == (1, 0.2)


def test_choose_d_max_refuses_when_nothing_is_finite():
    with pytest.raises(ValueError):
        OC.choose_d_max([0.1], [float("inf")])


# -- rule 9 ------------------------------------------------------------------------------

def _random_calls_outside_split(path: Path):
    """Every call that touches a random module, in a function not named split*. Rule 9 allows draws only there."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    bad = []
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        if fn.name.startswith("split_"):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call) and "random" in ast.unparse(node.func):
                bad.append(f"{path.name}:{node.lineno} in {fn.name}")
    for node in tree.body:  # module level
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and "random" in ast.unparse(node.value.func):
            bad.append(f"{path.name}:{node.lineno} at module level")
    return bad


def test_no_random_draw_outside_split_functions():
    assert _random_calls_outside_split(SCRIPTS / "onion_tree_core.py") == []
    assert _random_calls_outside_split(SCRIPTS / "run_flow.py") == []
