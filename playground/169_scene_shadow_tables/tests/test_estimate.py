"""Estimate arithmetic of idea 169: the minutes, the refusal over 180, the shrink order, the projection for sizes the quick
run did not build (no KeyError), and the recorded triangle counts."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import flow_math as F  # noqa: E402

CFG = json.loads((IDEA / "configs" / "scene_shadow_tables.json").read_text(encoding="utf-8"))


def test_minutes_of_a_tiny_plan():
    plan = {"sizes": {"S10": {"frames": 3}}, "runs": [["S10", "fixed", "mix_1", 1337]], "arms": ["a", "b"], "rounds": 2,
            "fixed_s": 10.0}
    est = F.estimate_minutes(plan, {"a": {"S10": 1e9}, "b": {"S10": 1e9}})
    # 10 s fixed + 2 rounds x 3 frames x 2 arms x 1 s = 22 s
    assert est["minutes"] == pytest.approx(22.0 / 60.0)


def test_a_missing_rate_raises():
    plan = {"sizes": {"S10": {"frames": 3}}, "runs": [["S10", "fixed", "mix_1", 1]], "arms": ["a"], "rounds": 2,
            "fixed_s": 0.0}
    with pytest.raises(ValueError):
        F.estimate_minutes(plan, {})


def test_the_refusal_is_over_180_minutes_only():
    F.check_estimate(180.0, 180.0)  # exactly at the limit passes
    with pytest.raises(ValueError):
        F.check_estimate(180.5, 180.0)
    with pytest.raises(ValueError):
        F.check_estimate(0.0, 180.0)


def test_shrink_cuts_rounds_then_moving_sets_and_never_the_fixed_sun():
    runs = [[s, name, "mix_1", seed] for s in ("S10", "S40", "S160") for name in ("fixed", "moving_0p1", "moving_1p0")
            for seed in (1337, 2024, 7)]
    plan = {"sizes": {s: {"frames": 8} for s in ("S10", "S40", "S160")}, "runs": runs, "arms": ["a", "b", "c", "d"],
            "rounds": 20, "fixed_s": 1.0}
    rates = {arm: {"S10": 5e8, "S40": 5e9, "S160": 5e10} for arm in plan["arms"]}
    small, notes = F.shrink(plan, rates, 1.0)
    assert small["rounds"] < 20 and any("rounds" in n for n in notes)
    assert any(r[1] == "fixed" for r in small["runs"])
    assert len(small["runs"]) < len(runs)
    assert {r[3] for r in small["runs"]} == {1337, 2024, 7}   # seeds are never cut


def test_projection_builds_no_key_error_for_sizes_the_quick_run_did_not_build():
    tri = F.triangles_for({"S10": {"triangles": 2258561}})
    assert tri == {"S10": 2258561, "S40": 9174383, "S160": 38146919}
    proj = F.projected_minutes({"a": 1e6, "b": 2e6}, tri, ["S10", "S40", "S160"], {"S10": 128, "S40": 32, "S160": 8},
                               20, 5.0, ["a", "b"], {"fixed": ["mix_1"], "moving_0p1": ["mix_1"]}, [1337, 2024, 7],
                               tri["S10"])
    assert proj["runs"] == 3 * 2 * 3 and proj["minutes_unshrunk"] > 0


def test_projection_refuses_a_size_without_a_triangle_count():
    with pytest.raises(ValueError):
        F.projected_minutes({"a": 1e6}, {"S10": 1}, ["S10", "S99"], {"S10": 1, "S99": 1}, 2, 0.0, ["a"],
                            {"fixed": ["mix_1"]}, [1], 1)


def test_the_config_records_the_layout_triangle_counts():
    assert {k: int(v) for k, v in CFG["triangles_recorded"].items()} == F.TRIANGLES_RECORDED
    assert CFG["estimate_limit_minutes"] == 180 and CFG["estimate_target_minutes"] == 150
