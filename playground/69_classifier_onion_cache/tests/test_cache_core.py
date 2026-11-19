"""
Idea 69: small tests, on small fixtures. No full run. Costs here are test fixtures and never reach a flow.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/69_classifier_onion_cache/tests -p no:cacheprovider
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
sys.path.insert(0, str(IDEA.parent / "_shared"))
sys.path.append(str(IDEA.parent / "56_classifier_vs_sah" / "scripts"))

import classifier_core as K  # noqa: E402
import cache_core as Q  # noqa: E402
import gate_spec  # noqa: E402
import run_flow as F  # noqa: E402


def test_neighbours_are_the_nearest_by_encoding():
    cache = np.array([[0.0], [1.0], [2.0], [10.0]])
    picks = np.array([3, 3, 3, 4])
    nb = Q.neighbours(np.array([[0.4]]), np.array([9]), cache, np.array([5, 6, 7, 8]), picks, k=2)
    assert np.isclose(nb.kth[0], 0.6)
    assert bool(nb.agree[0]) is True
    assert nb.pick[0] == 3


def test_a_view_never_takes_its_own_direction():
    cache = np.array([[0.0], [1.0], [2.0]])
    picks = np.array([3, 4, 4])
    # the nearest cached view shares the query's direction, so it is skipped
    nb = Q.neighbours(np.array([[0.0]]), np.array([5]), cache, np.array([5, 6, 7]), picks, k=2)
    assert nb.pick[0] == 4
    assert nb.kth[0] == 2.0


def test_disagreeing_picks_are_a_miss_and_the_classifier_pick_is_used():
    cache = np.array([[0.0], [0.1], [0.2], [0.3]])
    picks = np.array([3, 4, 3, 4])
    nb = Q.neighbours(np.array([[0.05]]), np.array([9]), cache, np.array([5, 6, 7, 8]), picks, k=3)
    assert bool(nb.agree[0]) is False
    assert Q.hits(nb, 1.0).tolist() == [False]
    assert Q.merged_picks(nb, 1.0, np.array([9])).tolist() == [9]


def test_a_hit_needs_the_kth_distance_within_d_max_and_no_d_max_means_no_hits():
    cache = np.array([[0.0], [0.5]])
    nb = Q.neighbours(np.array([[0.2]]), np.array([9]), cache, np.array([5, 6]), np.array([7, 7]), k=2)
    # the 2nd nearest is 0.5 away from the query at 0.2, so the k-th distance is 0.3
    assert Q.hits(nb, 0.31).tolist() == [True]
    assert Q.hits(nb, 0.29).tolist() == [False]
    assert Q.hits(nb, None).tolist() == [False]
    assert Q.merged_picks(nb, 0.31, np.array([2])).tolist() == [7]
    assert Q.merged_picks(nb, None, np.array([2])).tolist() == [2]


def test_a_cache_smaller_than_k_is_refused():
    try:
        Q.neighbours(np.array([[0.0]]), np.array([0]), np.array([[0.0]]), np.array([1]), np.array([0]), k=2)
    except ValueError:
        return
    raise AssertionError("a cache with fewer views than k must be refused")


def test_a_rejected_plane_scores_as_the_sah_tree():
    costs = np.array([[np.inf, 2.0], [1.0, 5.0]])
    sah = np.array([7.0, 3.0])
    got = Q.scored_cost(costs, sah, np.array([0, 1]), np.array([0, 1]))
    assert got.tolist() == [7.0, 5.0]


def test_inner_cap_takes_the_top_directions_by_height():
    dirs = np.array([0, 0, 1, 1, 2, 2, 3, 3, 4, 4])
    height = np.array([0.1, 0.1, 0.9, 0.9, 0.5, 0.5, 0.7, 0.7, 0.3, 0.3])
    assert Q.inner_cap_directions(dirs, height, 0.4).tolist() == [1, 3]
    assert len(Q.inner_cap_directions(dirs, height, 0.0)) == 1


def test_d_max_is_the_largest_candidate_whose_bound_holds():
    nb = Q.Neighbours(kth=np.array([0.1, 0.2, 0.3]), agree=np.array([True, True, True]), pick=np.array([3, 3, 3]))
    directions = np.array([0, 1, 2])
    draws = K.split_bootstrap_draws(3, 200, 1)  # test fixture only
    cheaper = Q.fit_d_max(nb, np.array([1.0, 1.0, 1.0]), np.array([2.0, 2.0, 2.0]), directions, draws, 0.95, 1.0)
    assert cheaper == 0.3
    dearer = Q.fit_d_max(nb, np.array([3.0, 3.0, 3.0]), np.array([2.0, 2.0, 2.0]), directions, draws, 0.95, 1.0)
    assert dearer is None


def test_d_max_with_no_unanimous_inner_view_is_none():
    nb = Q.Neighbours(kth=np.array([0.1]), agree=np.array([False]), pick=np.array([3]))
    draws = K.split_bootstrap_draws(1, 50, 1)  # test fixture only
    assert Q.fit_d_max(nb, np.array([1.0]), np.array([2.0]), np.array([0]), draws, 0.95, 1.0) is None


def test_gate_is_the_frozen_one():
    assert F.GATE_SPEC.quantifier == "every" and F.GATE_SPEC.unit == "mesh"
    assert F.GATE_SPEC.min_units == 3 and F.GATE_SPEC.model_scored and F.GATE_SPEC.baseline_nested
    assert F.GATE_SPEC.quantifier_phrase in F.GATE
    assert gate_spec.spec_consistency_errors(F.GATE_SPEC.to_dict(), F.GATE) == []
    assert isinstance(F.GATE_SPEC, gate_spec.GateSpec)


def _row(unit: str, ratio: float, upper: float) -> dict:
    return {"unit": unit, "ratio_vs_sah": ratio, "ratio_vs_sah_ci_upper": upper}


def test_gate_passes_just_under_the_bound():
    rows = [_row(m, 0.9999, 0.9999) for m in ("bunny", "dragon_res4", "dragon_res3")]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "PASS"


def test_gate_is_strict_so_a_ratio_at_one_fails():
    rows = [_row("bunny", 1.0, 0.9)] + [_row(m, 0.9, 0.9) for m in ("dragon_res4", "dragon_res3")]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"


def test_gate_fails_when_the_ci_upper_is_just_beyond_the_bound():
    rows = [_row("bunny", 0.9, 1.0001)] + [_row(m, 0.9, 0.9) for m in ("dragon_res4", "dragon_res3")]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"


def test_gate_fails_with_a_missing_mesh():
    rows = [_row(m, 0.9, 0.9) for m in ("bunny", "dragon_res4")]
    assert F.GATE_SPEC.evaluate(rows, expected=3).verdict == "FAIL"


def test_scripts_hold_no_random_draw_of_their_own():
    for path in sorted((IDEA / "scripts").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
        assert not names & {"default_rng", "RandomState", "rand", "randn"}, path.name


def test_the_flow_decides_only_through_the_gate_spec():
    source = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
    assert "ctx.decide(" not in source
    assert "ctx.decide_gate(" in source
