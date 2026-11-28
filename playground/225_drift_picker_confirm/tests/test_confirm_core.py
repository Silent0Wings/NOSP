"""Idea 225 - the pure rules: worst seed model within a draw, the arm list, the fixed-setting check, disjoint seeds and path ids,
the draw plan. No file of a run is read, no tool is run."""
import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "confirm.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(IDEA / "scripts"))
import confirm_core as CORE  # noqa: E402

GOOD = {"time_vs_growth_med": 0.94, "time_vs_growth_hi": 0.96, "time_vs_engine_med": 0.80, "tree_vs_growth_med_pct": -1.8,
        "tree_vs_growth_max_mesh_pct": 0.1}


def _ints(path, floor=20000000):
    out = []

    def walk(v):
        if isinstance(v, dict):
            for x in v.values():
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, int) and not isinstance(v, bool) and v >= floor:
            out.append(v)
    walk(json.loads(Path(path).read_text(encoding="utf-8")))
    return out


def test_worst_seed_model_within_a_draw_is_the_largest_of_every_leg_value():
    models = {"picker_s1": dict(GOOD), "picker_s2": dict(GOOD, time_vs_growth_med=0.99, tree_vs_growth_max_mesh_pct=2.5),
              "picker_s3": dict(GOOD, time_vs_growth_hi=0.97, time_vs_engine_med=0.9, tree_vs_growth_med_pct=-0.5)}
    w = CORE.worst_stats(models, 1.001, 0.004)
    assert w["time_vs_growth_med"] == 0.99 and w["time_vs_growth_hi"] == 0.97 and w["time_vs_engine_med"] == 0.9
    assert w["tree_vs_growth_med_pct"] == -0.5 and w["tree_vs_growth_max_mesh_pct"] == 2.5
    assert w["aa_ratio"] == 1.001 and w["aa_half_width"] == 0.004
    assert all(CORE.draw_legs(w, 1.0, 3.0, 0.015, 0.015).values())


def test_one_bad_seed_model_fails_the_draw_and_a_nan_is_the_worst():
    models = {"a": dict(GOOD), "b": dict(GOOD, time_vs_growth_hi=1.01), "c": dict(GOOD)}
    legs = CORE.draw_legs(CORE.worst_stats(models, 1.0, 0.005), 1.0, 3.0, 0.015, 0.015)
    assert legs["faster_than_growth"] == 0.0 and legs["tree_within_tolerance"] == 1.0
    models["b"] = dict(GOOD, tree_vs_growth_max_mesh_pct=float("nan"))
    legs = CORE.draw_legs(CORE.worst_stats(models, 1.0, 0.005), 1.0, 3.0, 0.015, 0.015)
    assert legs["tree_within_tolerance"] == 0.0
    with pytest.raises(ValueError):
        CORE.worst_stats({}, 1.0, 0.0)


def test_each_leg_can_fail_alone_and_the_rows_are_one_per_draw():
    base = dict(GOOD, aa_ratio=1.0, aa_half_width=0.005)
    rows = CORE.draw_rows({"A": base, "B": base, "C": base})
    assert [r["unit"] for r in rows] == ["draw A", "draw B", "draw C"]
    assert all(all(r[k] == 1.0 for k in CORE.GATE_CRITERIA) for r in rows)
    breaks = {"faster_than_growth": {"time_vs_growth_hi": 1.0}, "below_engine_time": {"time_vs_engine_med": 1.0},
              "tree_within_tolerance": {"tree_vs_growth_max_mesh_pct": 3.1}, "aa_control_ok": {"aa_ratio": 1.02}}
    for leg, change in breaks.items():
        row = CORE.draw_rows({"A": dict(base, **change)})[0]
        assert row[leg] == 0.0 and sum(row[k] for k in CORE.GATE_CRITERIA) == 3.0, leg


def test_arm_list_has_the_ten_arms_and_no_dropped_arm():
    names = CORE.arm_names(["1337", "2024", "7"])
    assert names == ["baseline", "baseline_twin", "growth", "picker_s1337", "picker_s2024", "picker_s7", "nonet_s1337", "nonet_s2024",
                     "nonet_s7", "perfect"]
    assert not set(CORE.DROPPED_ARMS) & set(names) and set(CORE.DROPPED_ARMS) == {"ref217_net", "growth_net"}


def _record(margin=0.1, gap=32, retries=3, go=True):
    return {"picked": {"margin": margin, "gap": gap, "retries": retries}, "go": go}


def test_fixed_setting_check_accepts_the_picked_net_and_refuses_any_other():
    fixed = CFG["fixed"]
    assert (fixed["margin"], fixed["gap"], fixed["retries"]) == (0.1, 32, 3)
    assert CORE.fixed_setting_problems(_record(), fixed) == []
    for bad in (_record(margin=0.25), _record(gap=16), _record(retries=2), _record(go=False), {"go": True}, {"picked": None, "go": True}, []):
        assert CORE.fixed_setting_problems(bad, fixed), bad
    other = {"setting": "mlp_ratio_h8_k0", "tau": 0.5}
    assert CORE.fixed_setting_problems(_record(), fixed, other)
    same = {"setting": fixed["setting"], "tau": fixed["tau"]}
    assert CORE.fixed_setting_problems(_record(), fixed, same) == []


def test_config_mirrors_idea_224_and_its_record_names_the_fixed_setting():
    old = json.loads((REPO / "playground/224_drift_picker_guarded/configs/guarded_picker.json").read_text(encoding="utf-8"))
    keys = ("tool", "tool_sha256", "r_star", "tau", "tau_drift", "safety_area_ratio", "max_root_depth", "frames", "aa_ratio_max",
            "aa_half_width_max", "tree_tolerance_median_pct", "tree_tolerance_mesh_pct", "motion_seed", "motion", "timing",
            "calibration_meshes", "disk_margin", "idea217_config", "idea217_count", "idea217_inference", "idea217_validation_motion")
    assert CORE.mirror_problems(CFG, old, keys) == []
    assert CORE.pin_problems(CFG["pins"], old["pins"]) == []
    assert set(old["pins"]) <= set(CFG["pins"])
    empty = sorted(k for k, v in CFG["pins"].items() if not v)
    assert empty == []        # the three idea 224 pins were filled by the main session after the build
    assert CORE.fixed_setting_problems(_record(), CFG["fixed"], old["gated_picker"]) == []
    record = REPO / "playground/_output/224_drift_picker_guarded/full/04_count/count.json"
    if record.is_file():
        assert CORE.fixed_setting_problems(json.loads(record.read_text(encoding="utf-8")), CFG["fixed"], old["gated_picker"]) == []


def test_seeds_and_path_ids_are_the_planned_ones_and_disjoint():
    d = CFG["draws"]
    assert list(d) == ["A", "B", "C"]
    assert d["A"]["fresh_seeds"] == [20262501, 20262502, 20262503, 20262504] and d["A"]["spare_seeds"] == [20262505, 20262506]
    assert d["B"]["fresh_seeds"] == [20262511, 20262512, 20262513, 20262514] and d["B"]["spare_seeds"] == [20262515, 20262516]
    assert d["C"]["fresh_seeds"] == [20262521, 20262522, 20262523, 20262524] and d["C"]["spare_seeds"] == [20262525, 20262526]
    assert [d[n]["path_ids"] for n in "ABC"] == [[180, 195], [196, 211], [212, 227]]
    assert CFG["quick"]["draw"]["mesh_seed"] == 20262531 and CFG["quick"]["draw"]["path_ids"] == [228, 229]
    mine = {f"draw {n}": v["fresh_seeds"] + v["spare_seeds"] for n, v in d.items()}
    mine["quick"] = [CFG["quick"]["draw"]["mesh_seed"]]
    earlier = {rel: _ints(REPO / rel) for rel in CFG["earlier_configs"]}
    assert "playground/224_drift_picker_guarded/configs/guarded_picker.json" in earlier
    assert CORE.seed_problems(mine, earlier) == []
    ranges = {n: v["path_ids"] for n, v in d.items()}
    prior = {k: [tuple(r) for r in v] for k, v in CFG["earlier_path_ranges"].items()}
    assert CORE.path_problems(ranges, CFG["quick"]["draw"]["path_ids"], prior) == []
    ids = [i for lo, hi in ranges.values() for i in range(lo, hi + 1)]
    assert len(ids) == len(set(ids)) == 48 and all(hi - lo + 1 == 16 for lo, hi in ranges.values())


def test_overlaps_are_found():
    prior = {"idea 224": [(162, 177)]}
    assert CORE.path_problems({"A": [170, 185]}, [228], prior)
    assert CORE.path_problems({"A": [180, 195], "B": [195, 210]}, [228], prior)
    assert CORE.path_problems({"A": [180, 195]}, [190], prior)
    assert CORE.seed_problems({"draw A": [1, 2], "draw B": [2, 3]}, {})
    assert CORE.seed_problems({"draw A": [1, 2]}, {"idea 224": [2]})
    assert CORE.seed_problems({"draw A": [1, 2], "draw B": [3]}, {"idea 224": [9]}) == []


def test_draw_plan_full_and_quick():
    plan = CORE.draw_plan(CFG, True)
    assert [p["name"] for p in plan] == ["A", "B", "C"] and [len(p["ids"]) for p in plan] == [16, 16, 16]
    assert plan[0]["fresh"] == CFG["draws"]["A"]["fresh_seeds"] and plan[0]["spare"] == CFG["draws"]["A"]["spare_seeds"]
    assert len({p["prefix"] for p in plan}) == 3
    q = CORE.draw_plan(CFG, False, 2)
    assert len(q) == 1 and q[0]["ids"] == [228, 229] and q[0]["fresh"] == [20262531] and q[0]["spare"] == []


def test_stage_limits_are_twice_the_estimates():
    assert set(CFG["stage_limits"]) == {"source", "meshes", "motion", "inference", "timing", "score", "summary"}
    for name, v in CFG["stage_limits"].items():
        assert v["timeout_s"] == 2 * 60 * v["estimate_min"], name
    assert CORE.stage_limit_problems(CFG["stage_limits"]) == []
    assert CFG["stage_limits"]["meshes"]["estimate_min"] == 3 and CFG["stage_limits"]["timing"]["estimate_min"] == 40
    assert CORE.stage_limit_problems({"x": {"estimate_min": 2, "timeout_s": 100}})


def test_count_over():
    assert CORE.count_over({"a": 3.0, "b": 3.01, "c": float("nan"), "d": -2.0}, 3.0) == ["b", "c"]
