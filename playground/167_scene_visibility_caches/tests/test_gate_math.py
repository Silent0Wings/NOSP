"""Idea 167: the arithmetic of the flow on made-up numbers (no GPU, no tool run): the declared gate per arm, the A/A
control, the conditional table, the full-run estimate and its shrink order, the parsers, and the pins.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
IDEA = HERE.parents[1]
REPO = HERE.parents[3]
for p in (IDEA / "scripts", REPO / "playground" / "_shared"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import flow_math as F  # noqa: E402
from gate_spec import Criterion, GateSpec  # noqa: E402

SEEDS = [1337, 2024, 7]
GATE = GateSpec(
    quantifier="any", unit="cache arm",
    criteria=(Criterion("med_draw_all", "<", 1.0), Criterion("hi_draw_all", "<", 1.0),
              Criterion("med_obj_frustum", "<", 1.0), Criterion("hi_obj_frustum", "<", 1.0)),
    quantifier_phrase="at least one cache arm passes", min_units=3, model_scored=False, baseline="test",
    min_views_full=9, min_seeds_full=3)


def cells_for(ratio_by_seed):
    """seed -> list of path ratios; returns the output of F.seed_cells (worst over seeds)."""
    return F.seed_cells(ratio_by_seed, 200, 167, "test")


def made_arm(name, med, hi=None, sizes=("S10", "S40", "S160"), base_med=None):
    """An arm whose path ratios against both baselines give the requested median (every path the same value, so the
    bootstrap range is a point) and an upper end `hi` (one path raised)."""
    hi = med if hi is None else hi
    out = {}
    for s in sizes:
        out[s] = {}
        for base in ("draw_all", "obj_frustum"):
            per_seed = {}
            for sd in SEEDS:
                vals = [med, med, med, hi]  # the median is med; the upper end of the resampling can reach hi
                per_seed[sd] = vals
            out[s][base] = cells_for(per_seed)
    return F.arm_row(name, out)


def test_bootstrap_is_deterministic_and_bounded():
    a = F.median_with_range([0.9, 0.95, 0.97, 1.01], 500, 167, "x")
    b = F.median_with_range([0.9, 0.95, 0.97, 1.01], 500, 167, "x")
    assert a == b
    mid, lo, hi = a
    assert lo <= mid <= hi
    assert F.median_with_range([0.8], 10, 1, "y") == (0.8, 0.8, 0.8)


def test_arm_passes_when_every_size_is_below_both_baselines():
    row = made_arm("v2", 0.90, hi=0.95)
    res = GATE.evaluate([row, made_arm("v3", 1.10, hi=1.2), made_arm("onion4", 1.5, hi=1.6)], expected=3)
    assert res.verdict == "PASS"
    assert res.failing_units == ("v3", "onion4")


def test_arm_fails_when_one_size_is_above_one():
    base = made_arm("v2", 0.90, hi=0.95, sizes=("S10", "S40"))
    worse = dict(base)
    worse["med_obj_frustum"] = 1.02  # the worst size is above the frustum baseline
    res = GATE.evaluate([worse, made_arm("v3", 1.2), made_arm("onion4", 1.2)], expected=3)
    assert res.verdict == "FAIL"
    assert "v2" in res.failing_units


def test_upper_end_above_one_fails_even_with_a_median_below_one():
    row = made_arm("v3", 0.95, hi=1.01)
    assert not GATE.unit_passes(row)


def test_every_arm_fails_gives_fail():
    res = GATE.evaluate([made_arm(a, 1.1) for a in ("v3", "v2", "onion4")], expected=3)
    assert res.verdict == "FAIL"


def test_incomplete_rows_are_a_fail_not_a_pass():
    res = GATE.evaluate([made_arm("v2", 0.5, hi=0.6)], expected=3)
    assert res.verdict == "FAIL"  # fewer than the three arms: never a PASS


def test_holes_never_change_the_verdict():
    base = made_arm("v2", 0.9, hi=0.95)
    with_holes = dict(base, holes_share=0.99, wrongly_hidden=10 ** 6)
    no_holes = dict(base, holes_share=0.0)
    others = [made_arm("v3", 1.3), made_arm("onion4", 1.3)]
    assert GATE.evaluate([with_holes] + others, expected=3).verdict == GATE.evaluate([no_holes] + others, expected=3).verdict
    assert GATE.unit_passes(with_holes) and GATE.unit_passes(no_holes)


def test_each_arm_is_its_own_unit():
    rows = [made_arm("v3", 0.9, hi=0.95), made_arm("v2", 1.2), made_arm("onion4", 1.2)]
    per = {r["unit"]: GATE.unit_passes(r) for r in rows}
    assert per == {"v3": True, "v2": False, "onion4": False}


def test_worst_seed_decides():
    cells = F.seed_cells({1337: [0.9] * 4, 2024: [0.9] * 4, 7: [1.05] * 4}, 200, 167, "w")
    assert cells["worst_median"] == pytest.approx(1.05)
    assert set(cells["per_seed"]) == {"1337", "2024", "7"}


def test_aa_control_limits():
    good = F.aa_check({"S10": [1.001, 0.999, 1.0005, 1.0]}, 300, 167, 0.0025, 0.005)
    assert good["S10"]["ok"] and F.aa_status(good, ["S10"]) is None
    bad = F.aa_check({"S10": [1.02, 1.03, 1.01, 1.02]}, 300, 167, 0.0025, 0.005)
    assert not bad["S10"]["ok"]
    assert F.aa_status(bad, ["S10"]) is not None
    assert F.aa_status(good, ["S10", "S40"]) is not None  # a missing size is never a control


def test_conditional_rows_name_both_baselines():
    pooled = {("S10", "slow", "v2"): {"draw_all": [0.8, 0.9], "obj_frustum": [0.95, 0.97]},
              ("S10", "fast", "v2"): {"draw_all": [0.8, 0.9], "obj_frustum": [1.1, 1.2]},
              ("S10", "walk_through", "v3"): {"draw_all": [1.1], "obj_frustum": [0.5]}}
    rows = {(r["set"], r["arm"]): r for r in F.conditional_rows(pooled)}
    assert rows[("slow", "v2")]["beats_both"] is True
    assert rows[("fast", "v2")]["beats_both"] is False
    assert rows[("walk_through", "v3")]["beats_both"] is False


def test_turn_of_a_path():
    straight = [[0, 0, 0, 1, 0, 0]] * 5
    assert F.mean_turn_deg(straight) == pytest.approx(0.0)
    quarter = [[0, 0, 0, 1, 0, 0], [0, 0, 0, 0, 0, 1], [0, 0, 0, -1, 0, 0]]
    assert F.mean_turn_deg(quarter) == pytest.approx(90.0)
    with pytest.raises(ValueError):
        F.mean_turn_deg([[0, 0, 0, 0, 0, 0], [0, 0, 0, 1, 0, 0]])


def plan_for(runs_per_size=4, frames=8, rounds=20, fixed=5.0):
    runs = [[s, "walk_through", f"mix_{i}", sd] for s in ("S10", "S160") for i in range(runs_per_size) for sd in SEEDS]
    return {"sizes": {"S10": {"frames": frames}, "S160": {"frames": 8}}, "runs": runs,
            "arms": ["draw_all", "obj_frustum", "obj_frustum_b", "v3", "v2", "onion4"], "rounds": rounds,
            "warmup": 5, "fixed_s": fixed}


RATES = {a: {"S10": 200_000.0, "S160": 3_000_000.0} for a in ("draw_all", "obj_frustum", "obj_frustum_b", "v3", "v2", "onion4")}


def test_estimate_arithmetic():
    plan = plan_for(runs_per_size=1, frames=8, rounds=20, fixed=5.0)
    est = F.estimate_minutes(plan, RATES)
    # S10: 3 runs x (5 s + 20 rounds x 8 frames x 6 arms x 0.2 ms) ; S160 the same with 3 ms per frame
    s10 = 3 * (5.0 + 20 * 8 * 6 * 200_000 * 1e-9)
    s160 = 3 * (5.0 + 20 * 8 * 6 * 3_000_000 * 1e-9)
    assert est["minutes"] == pytest.approx((s10 + s160) / 60.0)


def test_estimate_refuses_a_missing_rate():
    plan = plan_for()
    with pytest.raises(ValueError):
        F.estimate_minutes(plan, {"draw_all": RATES["draw_all"]})


def test_shrink_brings_the_estimate_under_the_target_and_keeps_seeds():
    plan = plan_for(runs_per_size=9, frames=8, rounds=20, fixed=5.0)
    rates = {a: {"S10": 200_000.0, "S160": 40_000_000.0} for a in RATES}
    before = F.estimate_minutes(plan, rates)["minutes"]
    target = before * 0.5
    new, notes = F.shrink(plan, rates, target)
    assert F.estimate_minutes(new, rates)["minutes"] <= target or new["rounds"] == 10
    assert notes
    seeds_before = {r[3] for r in plan["runs"]}
    assert {r[3] for r in new["runs"]} == seeds_before  # seeds are never cut


def test_shrink_cuts_rounds_first_then_paths():
    plan = plan_for(runs_per_size=1, frames=8, rounds=20, fixed=5.0)
    plan["runs"] = [["S10", "in_place", "inplace_9", 1337], ["S10", "slow", "slow_5", 1337],
                    ["S10", "slow", "slow_6", 1337], ["S10", "fast", "fast_7", 1337], ["S10", "fast", "fast_8", 1337]]
    rates = {a: {"S10": 1.0e9, "S160": 1.0e9} for a in RATES}  # huge: forces every step
    new, notes = F.shrink(plan, rates, 0.0001)
    assert notes[0].startswith("rounds")
    assert new["rounds"] == 10
    assert any("dropped the in_place path inplace_9" in n for n in notes)


def test_parse_scene_ms_needs_exactly_one_line():
    ok = "[x149] renderer: x\nSCENE_MS setup=5679.6 rounds=29.9 stats=41.9\n"
    assert F.parse_scene_ms(ok) == {"setup_ms": 5679.6, "rounds_ms": 29.9, "stats_ms": 41.9}
    with pytest.raises(ValueError):
        F.parse_scene_ms("nothing here")
    with pytest.raises(ValueError):
        F.parse_scene_ms(ok + ok)


def test_pins_present_and_match_the_files():
    cfg = json.loads((IDEA / "configs" / "scene_visibility_caches.json").read_text(encoding="utf-8"))
    pins = cfg["pins"]
    names = cfg["meshes_pool"]
    for n in names:
        assert f"playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/{n}.obj" in pins
        for s in cfg["seeds"]:
            assert f"playground/_output/149_gpu_resident_visibility/full/05_export/{n}/seed{s}_all.x149net" in pins
    assert all(len(v) == 64 for v in pins.values())
    sample = REPO / "playground/_output/166_real_scene_harness/scene_build/scene_manifest.json"
    if sample.is_file():
        assert hashlib.sha256(sample.read_bytes()).hexdigest() == pins[
            "playground/_output/166_real_scene_harness/scene_build/scene_manifest.json"]
    tool = REPO / cfg["tool"]
    if tool.is_file():
        assert hashlib.sha256(tool.read_bytes()).hexdigest() == cfg["tool_sha256"]
