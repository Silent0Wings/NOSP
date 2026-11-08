"""
Idea 70: small tests, on small fixtures. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/70_onion_kmeans_fallback/tests -p no:cacheprovider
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
import combo_core as Q  # noqa: E402
import run_flow as F  # noqa: E402
import selector_core as C  # noqa: E402


def fibonacci(n: int) -> np.ndarray:
    i = np.arange(n) + 0.5
    y = 1.0 - 2.0 * i / n
    r = np.sqrt(1.0 - y * y)
    phi = i * np.pi * (3.0 - np.sqrt(5.0))
    return np.stack([r * np.cos(phi), y, r * np.sin(phi)], axis=1)


def test_non_finite_costs_score_as_that_views_sah():
    costs = np.array([[1.0, np.inf], [np.nan, 4.0]])
    sah = np.array([2.0, 3.0])
    cleaned = Q.clean_costs(costs, sah)
    assert cleaned.tolist() == [[1.0, 2.0], [3.0, 4.0]]
    assert np.isfinite(costs[0, 0]) and np.isinf(costs[0, 1])  # the input is not changed


def test_sah_must_be_finite_and_positive():
    with pytest.raises(ValueError):
        Q.clean_costs(np.ones((1, 2)), np.array([0.0]))
    with pytest.raises(ValueError):
        Q.clean_costs(np.ones((1, 2)), np.array([np.inf]))


def test_view_keys_are_unit_direction_and_log_radius_from_the_shell0_mean():
    # Shell-0 eyes (1,2,5) and (1,2,1) average to the target (1,2,3).
    eye = np.array([[1.0, 2.0, 5.0], [1.0, 2.0, 1.0], [1.0, 4.0, 3.0]])
    keys, radii = Q.view_keys(eye, np.array([True, True, False]))
    assert np.allclose(radii, [2.0, 2.0, 2.0])
    assert np.allclose(np.linalg.norm(keys[:, :3], axis=1), 1.0)
    assert np.allclose(keys[:, 3], np.log(radii))
    assert np.allclose(keys[0, :3], [0.0, 0.0, 1.0])
    assert np.allclose(keys[2, :3], [0.0, 1.0, 0.0])


def test_view_keys_refuse_a_view_on_the_target():
    with pytest.raises(ValueError):
        Q.view_keys(np.array([[0.0, 0.0, 0.0]]), np.array([True]))


def test_nearest_is_sorted_and_chunking_does_not_change_it():
    rng = np.random.default_rng(3)  # test fixture only
    anchors = rng.normal(size=(40, 4))
    query = rng.normal(size=(7, 4))
    idx, dist = Q.nearest(query, anchors, 5)
    assert np.all(np.diff(dist, axis=1) >= 0)
    brute = np.sqrt(((query[:, None, :] - anchors[None]) ** 2).sum(axis=2))
    assert np.allclose(dist[:, 0], brute.min(axis=1))
    assert np.array_equal(idx[:, 0], brute.argmin(axis=1))


def test_onion_vote_takes_the_most_voted_plane_and_ties_go_to_the_nearest_voter():
    anchors = np.array([[0.0], [1.0], [2.0], [3.0]])
    winners = np.array([7, 9, 9, 7])
    plane, agree, dist = Q.onion_signals(np.array([[0.1]]), anchors, winners, 4)
    assert plane.tolist() == [7]  # 2 votes for 7, 2 for 9; the nearest voter (index 0) is plane 7
    assert agree.tolist() == [0.5]
    assert dist[0] == pytest.approx(0.1)
    # 3 nearest to 2.9 are anchors 3, 2, 1: votes 7, 9, 9
    plane, agree, _ = Q.onion_signals(np.array([[2.9]]), anchors, winners, 3)
    assert plane.tolist() == [9] and agree[0] == pytest.approx(2.0 / 3.0)
    plane, agree, _ = Q.onion_signals(np.array([[2.9]]), anchors, np.array([5, 5, 5, 5]), 3)
    assert plane.tolist() == [5] and agree.tolist() == [1.0]


def test_hit_rule_bounds_are_inclusive():
    agree = np.array([0.4, 0.39, 0.9])
    dist = np.array([1.0, 0.5, 1.5])
    assert Q.hit_mask(agree, dist, 0.4, 1.0).tolist() == [True, False, False]
    assert Q.hit_mask(agree, dist, 0.4, 1.5).tolist() == [True, False, True]


def test_choose_hit_rule_takes_the_lowest_calibration_ratio():
    agree = np.array([1.0, 1.0, 0.2, 0.2])
    dist = np.array([0.1, 0.2, 5.0, 6.0])
    onion = np.array([0, 0, 1, 1])
    km = np.array([1, 1, 0, 0])
    costs = np.array([[1.0, 9.0], [1.0, 9.0], [9.0, 1.0], [9.0, 1.0]])
    sah = np.full(4, 1.0)
    # Only agreement 0.2 with distance 6 hits every row and every row's onion plane is its cheap one.
    a, d, ratio = Q.choose_hit_rule(agree, dist, onion, km, costs, sah, (0.2, 1.0), Q.quantile_levels(4))
    assert ratio == pytest.approx(1.0)
    assert a == 0.2 and d == pytest.approx(6.0)


def test_quantile_levels_end_at_one():
    assert np.allclose(Q.quantile_levels(10), np.arange(1, 11) / 10)
    assert Q.quantile_levels(4)[-1] == 1.0


def test_an_empty_cluster_takes_the_fallback_plane():
    costs = np.array([[1.0, 5.0], [1.0, 5.0]])
    planes = Q.cluster_planes(costs, np.array([0, 0]), 3, fallback=1)
    assert planes.tolist() == [0, 1, 1]


def test_pooled_ratio_is_nan_for_non_finite_cost():
    assert np.isnan(Q.pooled_ratio(np.array([np.inf]), np.array([1.0])))
    assert Q.pooled_ratio(np.array([1.0, 2.0]), np.array([2.0, 2.0])) == pytest.approx(0.75)


def test_calibration_draw_is_reproducible_and_sized_by_the_fraction():
    dirs = np.repeat(np.arange(40), 6)
    first = Q.split_calibration_directions(dirs, 0.15, 1)
    assert np.array_equal(first, Q.split_calibration_directions(dirs, 0.15, 1))
    assert len(first) == round(0.15 * 40)
    assert set(first.tolist()) <= set(range(40))
    with pytest.raises(ValueError):
        Q.split_calibration_directions(np.arange(3), 0.99, 1)


def test_kmeans_start_is_reproducible_and_refuses_too_many_clusters():
    x = fibonacci(20)
    assert np.array_equal(Q.split_kmeans_centres(x, 5, 2), Q.split_kmeans_centres(x, 5, 2))
    with pytest.raises(ValueError):
        Q.split_kmeans_centres(x, 21, 1)


def _fixture(seed: int = 0):
    """Two shells of 60 directions, costs with a plane that is cheap in one half of the sphere."""
    dirs = fibonacci(60)
    keys_dir = np.concatenate([dirs, dirs])
    shells = np.repeat([0, 1], 60)
    radii = np.where(shells == 0, 2.0, 4.0)
    eye = keys_dir * radii[:, None]
    keys, _ = Q.view_keys(eye, shells == 0)
    direction = np.tile(np.arange(60), 2)
    rng = np.random.default_rng(seed)  # test fixture only
    costs = rng.uniform(1.0, 2.0, (120, 3))
    upper = keys_dir[:, 1] > 0.0
    costs[upper, 0] = 0.5
    costs[~upper, 1] = 0.5
    sah = np.full(120, 1.0)
    return keys, costs, sah, direction, shells


def test_held_out_costs_never_change_the_fit_or_the_rule():
    keys, costs, sah, direction, _ = _fixture()
    test = direction % 5 == 0
    train = ~test
    kwargs = dict(k=4, iters=5, fraction=0.15, neighbours=5, agreements=(0.4, 0.6, 0.8, 1.0), quantile_count=10)
    first = Q.evaluate(keys, costs, sah, direction, train, test, 1, **kwargs)
    changed = costs.copy()
    changed[test] = 1000.0
    second = Q.evaluate(keys, changed, sah, direction, train, test, 1, **kwargs)
    assert first["agreement"] == second["agreement"] and first["distance"] == second["distance"]
    assert first["single_plane"] == second["single_plane"]
    assert second["combo"] > first["combo"]


def test_evaluate_reports_finite_ratios_and_the_oracle_is_a_lower_bound():
    keys, costs, sah, direction, _ = _fixture(2)
    test = direction % 5 == 0
    res = Q.evaluate(keys, costs, sah, direction, ~test, test, 3, k=4, iters=5, fraction=0.15, neighbours=5,
                     agreements=(0.4, 1.0), quantile_count=4)
    for key in ("combo", "onion", "kmeans", "single", "oracle"):
        assert np.isfinite(res[key])
    assert res["oracle"] <= res["combo"] + 1e-12


# -- gate, the flow's constants, and the rule-9 random-draw rule --------------------------

def test_gate_sentence_is_the_plan_sentence_and_quotes_its_units():
    assert F.GATE == ("for every mesh (bunny, dragon_res4, dragon_res3), taking the worst of 3 k-means seeds: on the "
                      "held-out unseen directions (cap_holdout), pooled combo cost / pooled SAH cost <= 0.99")
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.min_units == 3
    assert isinstance(F.GATE_SPEC, gate_spec.GateSpec)


def test_gate_passes_at_the_bound_and_fails_just_beyond_it():
    good = [{"unit": m, "ratio_vs_sah": 0.99} for m in F.MESHES]
    assert F.GATE_SPEC.evaluate(good, expected=3).verdict == "PASS"
    bad = good[:2] + [{"unit": F.MESHES[2], "ratio_vs_sah": 0.9901}]
    assert F.GATE_SPEC.evaluate(bad, expected=3).verdict == "FAIL"


def test_gate_fails_with_a_missing_unit():
    partial = [{"unit": m, "ratio_vs_sah": 0.5} for m in F.MESHES[:2]]
    assert F.GATE_SPEC.evaluate(partial, expected=3).verdict == "FAIL"


def test_the_configured_threshold_and_meshes_are_the_planned_ones():
    assert F.CFG["gate_max_ratio"] == 0.99
    assert tuple(F.MESHES) == ("bunny", "dragon_res4", "dragon_res3")
    assert F.CFG["seeds"] == [1, 2, 3] and F.CFG["k_clusters"] == 64 and F.CFG["kmeans_iters"] == 25
    assert F.CFG["calibration_fraction"] == 0.15 and F.CFG["neighbours"] == 5
    assert F.CFG["agreement_grid"] == [0.4, 0.6, 0.8, 1.0] and F.CFG["distance_quantiles"] == 10


def test_fold_definitions_come_from_selector_core():
    dirs = fibonacci(40)
    poses = C.Poses(view_ids=np.arange(40, dtype=np.int64), directions=dirs, radii=np.ones(40),
                    shells=np.zeros(40, dtype=np.int64))
    train, held = F.split_masks(poses, "interleaved")
    assert np.array_equal(held, np.arange(40) % 5 == 0)
    train, held = F.split_masks(poses, "cap_holdout")
    assert np.array_equal(held, dirs[:, 1] > C.CAP_DEFAULT)


RANDOM_CALLS = {"default_rng", "RandomState", "rand", "randn", "random", "choice", "integers", "permutation",
                "shuffle", "normal", "uniform"}


def test_random_draws_only_inside_split_functions():
    for path in sorted((IDEA / "scripts").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        offenders = []

        def walk(node, enclosing):
            for child in ast.iter_child_nodes(node):
                scope = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else enclosing
                if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) \
                        and child.func.attr in RANDOM_CALLS and not (enclosing or "").startswith("split"):
                    offenders.append(f"{path.name}:{child.lineno} in {enclosing or '<module>'}")
                walk(child, scope)

        walk(tree, None)
        assert not offenders, offenders
