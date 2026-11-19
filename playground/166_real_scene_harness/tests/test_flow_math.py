"""Tests of the flow's arithmetic (idea 166): the bootstrap, the medians, the shares, the A/A control, the estimate and the
shrink order. Pure Python; no GPU."""
import pytest

import flow_math as F


def test_draw_indices_are_fixed_and_in_range():
    a = F.draw_indices(4, 50, 20261119, "x")
    b = F.draw_indices(4, 50, 20261119, "x")
    assert a == b
    assert all(0 <= i < 4 for row in a for i in row)
    assert F.draw_indices(4, 50, 20261119, "y") != a


def test_mean_with_range_of_constant_values_has_no_width():
    mean, lo, hi = F.mean_with_range([1.0, 1.0, 1.0], 200, 1, "c")
    assert mean == lo == hi == 1.0


def test_mean_with_range_contains_the_mean():
    mean, lo, hi = F.mean_with_range([0.9, 1.0, 1.1, 1.05], 2000, 7, "m")
    assert lo <= mean <= hi
    assert mean == pytest.approx(1.0125)


def test_median_odd_and_even():
    assert F.median([3.0, 1.0, 2.0]) == 2.0
    assert F.median([4.0, 1.0, 3.0, 2.0]) == 2.5
    with pytest.raises(ValueError):
        F.median([])


def test_share_removed():
    assert F.share_removed(10.0, 4.0) == pytest.approx(0.6)
    assert F.share_removed(10.0, 10.0) == 0.0
    with pytest.raises(ValueError):
        F.share_removed(0.0, 1.0)


def test_aa_control_error_is_distance_from_one():
    aa = F.aa_control([1.0, 1.0, 1.0], 200, 1, "aa")
    assert aa["aa_abs_error"] == 0.0 and aa["aa_halfwidth"] == 0.0
    aa = F.aa_control([1.01, 1.01], 200, 1, "aa")
    assert aa["aa_abs_error"] == pytest.approx(0.01)
    assert aa["ratio"] == pytest.approx(1.01)


def _plan(runs=1, frames=10, rounds=25, arms=2):
    return {"sizes": {"S10": {"frames": frames, "triangles": 1}}, "runs": [["S10", "mix", f"p{i}", 1] for i in range(runs)],
            "arms": [f"a{i}" for i in range(arms)], "rounds": rounds, "startup_s": 5.0, "warmup": 5}


def test_estimate_counts_every_run_and_arm():
    rates = {"a0": {"S10": 1.0e6}, "a1": {"S10": 1.0e6}}  # 1 ms per frame
    est = F.estimate_minutes(_plan(runs=2), rates)
    # per run: 5 s start-up + 25 rounds x 10 frames x 2 arms x 1 ms = 5.5 s; two runs = 11 s
    assert est["minutes"] == pytest.approx(11.0 / 60.0)
    assert est["per_size"]["S10"] == pytest.approx(est["minutes"])


def test_estimate_refuses_a_missing_or_zero_rate():
    with pytest.raises(ValueError):
        F.estimate_minutes(_plan(), {"a0": {"S10": 1.0e6}})
    with pytest.raises(ValueError):
        F.estimate_minutes(_plan(), {"a0": {"S10": 0.0}, "a1": {"S10": 1.0e6}})


def test_rounds_for_a_size_change_the_estimate():
    plan = _plan(runs=1)
    rates = {"a0": {"S10": 1.0e6}, "a1": {"S10": 1.0e6}}
    full = F.estimate_minutes(plan, rates)["minutes"]
    plan["rounds_for"] = {"S10": 5}
    assert F.estimate_minutes(plan, rates)["minutes"] < full


def _big_plan():
    runs = []
    for s in ("S10", "S160"):
        for name, paths in (("mix", ["m1", "m2", "m3", "m4"]), ("slow", ["s1", "s2"]), ("fast", ["f1", "f2"]), ("inplace", ["i1"])):
            for p in paths:
                for seed in (1337, 2024, 7):
                    runs.append([s, name, p, seed])
    return {"sizes": {"S10": {"frames": 128, "triangles": 1}, "S160": {"frames": 8, "triangles": 1}}, "runs": runs,
            "arms": ["a0", "a1"], "rounds": 25, "startup_s": 5.0, "warmup": 5}


def test_shrink_does_nothing_under_the_limit():
    plan = _big_plan()
    rates = {"a0": {"S10": 1.0, "S160": 1.0}, "a1": {"S10": 1.0, "S160": 1.0}}
    new, notes = F.shrink(plan, rates, limit_min=180.0)
    assert notes == [] and len(new["runs"]) == len(plan["runs"])


def test_shrink_applies_rounds_then_paths_on_s160_and_keeps_seeds():
    plan = _big_plan()
    rates = {"a0": {"S10": 1.0e5, "S160": 1.0e8}, "a1": {"S10": 1.0e5, "S160": 1.0e8}}  # S160 slow on purpose
    before = F.estimate_minutes(plan, rates)["minutes"]
    five = dict(plan, rounds_for={"S160": 5})
    limit = F.estimate_minutes(five, rates)["minutes"] * 0.5  # rounds alone cannot reach it: paths must go too
    new, notes = F.shrink(plan, rates, limit_min=limit)
    assert notes[0].startswith("S160 rounds (warm-up + timed) set to 10")
    assert notes[1].startswith("S160 rounds (warm-up + timed) set to 5")
    assert any("dropped the inplace path" in n for n in notes)
    assert F.estimate_minutes(new, rates)["minutes"] < before
    # seeds are never cut: every remaining (size, set, path) keeps all three seeds
    seeds_of = {}
    for s, name, p, seed in new["runs"]:
        seeds_of.setdefault((s, name, p), set()).add(seed)
    assert all(v == {1337, 2024, 7} for v in seeds_of.values())
    # S10 keeps its rounds
    assert "S10" not in new.get("rounds_for", {})


def test_shrink_reports_when_it_still_cannot_fit():
    plan = _big_plan()
    rates = {"a0": {"S10": 1.0e9, "S160": 1.0e9}, "a1": {"S10": 1.0e9, "S160": 1.0e9}}
    new, notes = F.shrink(plan, rates, limit_min=1.0)
    assert F.estimate_minutes(new, rates)["minutes"] > 1.0  # the caller prints STILL OVER
    assert notes
