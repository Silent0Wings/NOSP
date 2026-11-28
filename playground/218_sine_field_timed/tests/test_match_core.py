"""Idea 218: the match rule, the view seeds and the collision check. Small, deterministic, no GPU, no tool."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import match_core as MC  # noqa: E402


def test_view_seeds_are_the_planned_ones():
    assert MC.view_seed("match", 0) == 202621870
    assert MC.view_seed("quality", 4) == 202621824
    assert MC.view_seed("timed", 2) == 202621862
    assert MC.round_order_seed(0) == 202621840
    assert MC.round_order_seed(2) == 202621842
    assert MC.BOOTSTRAP_SEED == 202621850


def test_view_seed_rejects_unknown_kind():
    try:
        MC.view_seed("held", 0)
    except ValueError:
        return
    raise AssertionError("an unknown view set must be refused")


def test_used_seeds_cover_the_shell_index_and_do_not_overlap():
    used = MC.used_view_seeds(5, 3, 3)
    assert used["match"] == list(range(202621870, 202621877))       # statue 0 to 4, plus shell 0 to 2
    assert used["timed"][-1] == 202621866
    assert used["round_order"] == [202621840, 202621841, 202621842]
    assert MC.own_seed_overlaps(used) == []
    assert MC.own_seed_overlaps({"a": [1, 2], "b": [2, 3]}) == [("a", "b", 2)]


def test_seed_values_are_collected_from_a_config():
    cfg = {"view_seed": 20261791, "seeds": [1337, 2024, 7], "other": {"bootstrap_seed": 20261830, "frames": 64},
           "quick": {"seeds": [1337]}, "flag_seed": True}
    assert MC.collect_seed_values(cfg) == [7, 1337, 2024, 20261791, 20261830]


def test_earlier_seeds_widen_and_clashes_are_found():
    old = MC.earlier_seeds([20261791], offsets=[7], model_seeds=[1337])
    assert 20261791 in old and 20261798 in old                       # the base and idea 183's offset
    assert 20261791 + 100 * 4 + 2 in old                             # statue 4, shell 2
    assert 20261791 + 1337 in old                                    # a round-order seed
    new = [s for vals in MC.used_view_seeds(5, 3, 3).values() for s in vals]
    assert MC.seed_clashes(new, old) == []
    assert MC.seed_clashes([20261798, 5], old) == [20261798]


def test_wrong_px_per_view_counts_hidden_covered_pixels():
    f = [np.array([1.0, -1.0, 2.0]), np.array([0.0, 0.0, 0.0])]
    px = [np.array([4.0, 2.0, 0.0]), np.array([1.0, 3.0, 0.0])]
    # view 0: hidden units are f < 0.5, so unit 1 (2 px) of 6 covered px; view 1: all hidden, 4 of 4
    got = MC.wrong_px_per_view(f, px, 0.5)
    assert abs(got[0] - 2.0 / 6.0) < 1e-12
    assert abs(got[1] - 1.0) < 1e-12


def test_share_stats_median_and_p95():
    st = MC.share_stats([0.0, 0.1, 0.2, 0.3, 0.4])
    assert abs(st["median"] - 0.2) < 1e-12
    assert abs(st["p95"] - 0.38) < 1e-12
    assert st["views"] == 5


def _tail_case():
    # Ten views, four cells, the sine score is the cell index. Nine views carry their pixels on cells 2 and 3; one view
    # carries all its pixels on cell 1. Hiding cells 0 and 1 leaves the median at 0 but puts that one view at 100 %.
    fs = [np.arange(4, dtype=np.float64) for _ in range(10)]
    px = [np.array([0.0, 0.0, 5.0, 5.0]) for _ in range(9)] + [np.array([0.0, 10.0, 0.0, 0.0])]
    atlas = [0.1] * 10
    return fs, px, atlas


def test_match_threshold_needs_the_tail_too():
    fs, px, atlas = _tail_case()
    mt = MC.match_threshold(fs, px, atlas, candidates=5)
    # candidates: -1 (hides nothing), 0, 0.75, 1.5, 2.25, 3. At 1.5 the median is 0 (a median-only rule would take it)
    # but the 95th percentile is 0.55, above the atlas's 0.1: the rule stops at 0.75.
    assert abs(mt["tau"] - 0.75) < 1e-12
    assert mt["sine_median"] <= mt["atlas_median"] and mt["sine_p95"] <= mt["atlas_p95"]
    at_median_only = MC.share_stats(MC.wrong_px_per_view(fs, px, 1.5))
    assert at_median_only["median"] <= 0.1 < at_median_only["p95"]
    assert mt["match_views"] == 10 and mt["hides_nothing"] is False


def test_match_threshold_is_the_largest_that_meets_the_rule():
    fs, px, atlas = _tail_case()
    mt = MC.match_threshold(fs, px, atlas, candidates=5)
    ref = MC.share_stats(atlas)
    for tau in MC.candidate_taus(fs, 5):
        ok = MC.meets_rule(MC.share_stats(MC.wrong_px_per_view(fs, px, float(tau))), ref)
        assert ok == (tau <= mt["tau"])                              # a prefix of the sorted candidates, as the bisection assumes


def test_match_threshold_can_hide_nothing_when_the_atlas_has_no_wrong_pixel():
    fs = [np.array([0.0, 1.0]) for _ in range(4)]
    px = [np.array([3.0, 3.0]) for _ in range(4)]
    mt = MC.match_threshold(fs, px, [0.0] * 4, candidates=3)
    assert mt["sine_median"] == 0.0 and mt["sine_p95"] == 0.0
    assert MC.wrong_px_per_view(fs, px, mt["tau"]) == [0.0] * 4
    assert mt["hides_nothing"] is True


def test_match_threshold_rejects_other_views():
    fs, px, atlas = _tail_case()
    try:
        MC.match_threshold(fs, px, atlas[:-1])
    except ValueError:
        return
    raise AssertionError("shares of other views must be refused")


def test_holds_on_fresh_uses_point_tolerances():
    a = {"median": 0.010, "p95": 0.020}
    s_ok = {"median": 0.0104, "p95": 0.0224}      # +0.04 and +0.24 points
    s_bad = {"median": 0.0110, "p95": 0.0200}     # +0.10 points on the median
    assert MC.holds_on_fresh(s_ok, a, 0.05, 0.25)["holds"] is True
    assert MC.holds_on_fresh(s_bad, a, 0.05, 0.25)["holds"] is False


def test_collisions_find_close_views_only():
    old = np.array([[3.0, 0.0, 0.0], [0.0, 6.0, 0.0]])
    near = np.array([[3.0, 1e-4, 0.0]])       # within 0.05 degrees and the same distance
    far = np.array([[0.0, 0.0, 12.0]])
    other_shell = np.array([[6.0, 0.0, 0.0]])  # the same direction, another distance shell: not the same view
    assert MC.collisions(near, old, 0.05, 0.05) == [(0, 0)]
    assert MC.collisions(far, old, 0.05, 0.05) == []
    assert MC.collisions(other_shell, old, 0.05, 0.05) == []
    assert MC.within_collision_limit(MC.collisions(far, old, 0.05, 0.05))
    assert not MC.within_collision_limit(MC.collisions(near, old, 0.05, 0.05))


def test_nearest_angle_reads_the_same_shell_only():
    old = np.array([[3.0, 0.0, 0.0], [0.0, 6.0, 0.0]])
    new = np.array([[0.0, 3.0, 0.0]])
    assert abs(MC.nearest_angle_deg(new, old, 0.05) - 90.0) < 1e-9
    assert MC.nearest_angle_deg(np.array([[0.0, 0.0, 12.0]]), old, 0.05) == 360.0
