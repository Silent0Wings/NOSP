"""Idea 175: the full-run estimate, the 180-minute limit, the shrink order and the projection's triangle counts.
Made-up rates only; no GPU."""
import conftest  # noqa: F401
import pytest

import flow_math as F
import run_flow as R

ARMS = R.ARMS


def _plan(runs, rounds=20):
    sizes = {"S10": {"frames": 128, "triangles": 2258561}, "S40": {"frames": 64, "triangles": 9174383},
             "S160": {"frames": 32, "triangles": 38146919}}
    return {"sizes": sizes, "runs": runs, "arms": ARMS, "rounds": rounds, "warmup": 5, "fixed_s": 0.0}


def test_estimate_scales_by_frames_rounds_and_rate():
    plan = _plan([["S10", "walk_through", "mix_1", 1337]])
    rates = {a: {"S10": 1000.0, "S40": 1000.0, "S160": 1000.0} for a in ARMS}
    est = F.estimate_minutes(plan, rates)
    expect_s = 20 * 128 * len(ARMS) * 1000.0 * 1e-9
    assert est["minutes"] == pytest.approx(expect_s / 60.0)


def test_a_missing_rate_is_an_error_not_a_zero():
    plan = _plan([["S10", "walk_through", "mix_1", 1337]])
    rates = {a: {"S10": 1000.0} for a in ARMS if a != "comb_b"}
    with pytest.raises(ValueError):
        F.estimate_minutes(plan, rates)


def test_limit_status_refuses_over_180_and_warns_over_150():
    assert F.limit_status(100, 150, 180) == "ok"
    assert F.limit_status(160, 150, 180) == "warn"
    assert F.limit_status(181, 150, 180) == "refuse"
    assert R.LIMIT_MIN == 180 and R.TARGET_MIN == 150


def test_shrink_cuts_rounds_first_and_never_a_walk_through_path():
    runs = [[s, n, p, sd] for s in ("S10", "S40", "S160") for n, ps in (
        ("walk_through", ["mix_1", "mix_2", "mix_3", "mix_4"]), ("slow", ["slow_5", "slow_6"]),
        ("fast", ["fast_7", "fast_8"]), ("in_place", ["inplace_9"])) for p in ps for sd in (1337, 2024, 7)]
    plan = _plan(runs, rounds=20)
    rates = {a: {"S10": 8e6, "S40": 8e6 * 4, "S160": 8e6 * 17} for a in ARMS}
    assert F.estimate_minutes(plan, rates)["minutes"] > 1.0  # the test must start over the target
    shrunk, notes = F.shrink(plan, rates, 1.0)
    assert shrunk["rounds"] < 20 and any("rounds" in n for n in notes)
    assert any(r[1] == "walk_through" for r in shrunk["runs"])
    assert all(r[2] in {"mix_1", "mix_2", "mix_3", "mix_4"} for r in shrunk["runs"] if r[1] == "walk_through")


def test_the_projection_triangles_are_the_layout_counts():
    tri = R.CFG["projection_triangles"]
    assert tri == {"S10": 2258561, "S40": 9174383, "S160": 38146919}


def test_the_quick_plan_is_six_runs_of_one_seed():
    plan = R._plan("quick", dict(R.CFG["projection_triangles"]), R.CFG["frames_per_sample"], 0.0)
    assert len(plan["runs"]) == 6  # 4 walk-through paths + 2 slow paths, S10, seed 1337
    assert {r[0] for r in plan["runs"]} == {"S10"}


def test_the_full_plan_is_81_runs_three_sizes_three_seeds_nine_paths():
    plan = R._plan("full", dict(R.CFG["projection_triangles"]), R.CFG["frames_per_sample"], 0.0)
    assert len(plan["runs"]) == 81
    walk = [r for r in plan["runs"] if r[1] == "walk_through"]
    assert len(walk) == 36  # the gated runs: 3 sizes x 4 paths x 3 seeds
