"""The full-run estimate: the 180 minute refusal, the projection of a quick run into sizes it did not build, the shrink order
(seeds never cut), and the frames per timed sample (at least 32 at every size). Made-up rates; no measurement."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import flow_math as F  # noqa: E402

ARMS = ["draw_all", "obj_frustum", "obj_frustum_b", "t145", "t147", "t147_oracle", "t147_gpu"]
SETS = {"walk_through": ["mix_1", "mix_2", "mix_3", "mix_4"], "slow": ["slow_5", "slow_6"],
        "fast": ["fast_7", "fast_8"], "in_place": ["inplace_9"]}
SEEDS = [1337, 2024, 7]
FRAMES = {"S10": 128, "S40": 64, "S160": 32}
RATES = {"draw_all": 900_000.0, "obj_frustum": 500_000.0, "obj_frustum_b": 500_000.0, "t145": 400_000.0,
         "t147": 380_000.0, "t147_oracle": 370_000.0, "t147_gpu": 390_000.0}


def test_over_180_minutes_is_refused_and_the_limit_itself_is_not():
    F.check_estimate(180.0, 180.0)  # exactly at the limit: allowed
    with pytest.raises(ValueError, match="over the 180 minute limit"):
        F.check_estimate(180.5, 180.0)


def test_a_non_positive_estimate_is_refused():
    with pytest.raises(ValueError):
        F.check_estimate(0.0, 180.0)


def test_every_timed_sample_has_at_least_32_frames_at_every_size():
    assert min(FRAMES.values()) >= 32
    assert FRAMES == {"S10": 128, "S40": 64, "S160": 32}


def test_recorded_triangle_counts_are_idea_166s_and_fill_missing_sizes():
    assert F.TRIANGLES_RECORDED == {"S10": 2258561, "S40": 9174380, "S160": 38146900}
    tri = F.triangles_for({"S10": {"triangles": 2258561}})
    assert tri["S40"] == 9174380 and tri["S160"] == 38146900


def test_projection_from_a_quick_run_that_built_only_s10_does_not_crash():
    tri = F.triangles_for({"S10": {"triangles": 2258561}})
    proj = F.projected_minutes(RATES, tri, ["S10", "S40", "S160"], FRAMES, 20, 0.5, ARMS, SETS, SEEDS, tri["S10"])
    assert set(proj["per_size_minutes"]) == {"S10", "S40", "S160"}
    assert proj["minutes_unshrunk"] > 0 and proj["runs"] == 3 * 9 * 3


def test_projection_refuses_a_size_with_no_triangle_count():
    with pytest.raises(ValueError, match="no triangle count"):
        F.projected_minutes(RATES, {"S10": 2258561}, ["S10", "S40"], FRAMES, 20, 0.5, ARMS, SETS, SEEDS, 2258561)


def test_shrink_cuts_rounds_and_paths_but_never_seeds():
    tri = {"S10": 2258561, "S40": 9174380, "S160": 38146900}
    plan = {"sizes": {s: {"frames": FRAMES[s], "triangles": t} for s, t in tri.items()},
            "runs": [[s, n, p, sd] for s in ("S10", "S40", "S160") for n, ps in SETS.items() for p in ps for sd in SEEDS],
            "arms": ARMS, "rounds": 20, "warmup": 5, "fixed_s": 1.0}
    rates = {arm: {s: RATES[arm] * t / 2258561 for s, t in tri.items()} for arm in ARMS}
    shrunk, notes = F.shrink(plan, rates, target_min=1.0)
    assert {r[3] for r in shrunk["runs"]} == set(SEEDS)  # no seed was cut
    assert shrunk["rounds"] <= 20 and notes
