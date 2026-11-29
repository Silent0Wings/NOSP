"""Idea 226 - the pure rules: the arm list and the arm spec strings, the keep counter checks, the shares of the profile parts,
disjoint seeds and path ids (between draws and from ideas 217, 221, 224 and 225), the limits, the pins. No file of a run is read,
no tool is run, no GPU."""
import json
import sys
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
CFG = json.loads((IDEA / "configs" / "keep_better.json").read_text(encoding="utf-8"))
C225 = json.loads((REPO / "playground/225_drift_picker_confirm/configs/confirm.json").read_text(encoding="utf-8"))
C224 = json.loads((REPO / "playground/224_drift_picker_guarded/configs/guarded_picker.json").read_text(encoding="utf-8"))
sys.path.insert(0, str(IDEA / "scripts"))
import keep_core as CORE  # noqa: E402

GOOD = {"time_vs_growth_med": 0.94, "time_vs_growth_hi": 0.96, "time_vs_engine_med": 0.80, "tree_vs_growth_med_pct": -1.8,
        "tree_vs_growth_max_mesh_pct": 0.1}
SEEDS = ["1337", "2024", "7"]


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


def _specs():
    base = {s: f"mlp:model_{s}.bin:0.405465108" for s in SEEDS}
    out = {"baseline": "baseline", "baseline_twin": "baseline", "growth": "growth:2.5"}
    out.update({f"keep_s{s}": v + ":keep" for s, v in base.items()})
    out.update({f"nonet_s{s}": v for s, v in base.items()})
    out.update({f"net_s{s}": v + ":net=0.1,32,3" for s, v in base.items()})
    out["growth_keep"] = "growth:2.5:keep"
    return out


def test_worst_seed_model_within_a_draw_and_the_legs_come_from_idea_225s_code():
    models = {"keep_s1": dict(GOOD), "keep_s2": dict(GOOD, time_vs_growth_med=0.99, tree_vs_growth_max_mesh_pct=2.5),
              "keep_s3": dict(GOOD, time_vs_growth_hi=0.97, time_vs_engine_med=0.9, tree_vs_growth_med_pct=-0.5)}
    w = CORE.worst_stats(models, 1.001, 0.004)
    assert w["time_vs_growth_med"] == 0.99 and w["time_vs_growth_hi"] == 0.97 and w["tree_vs_growth_max_mesh_pct"] == 2.5
    assert all(CORE.draw_legs(w, 1.0, 3.0, 0.015, 0.015).values())
    bad = CORE.worst_stats({"a": dict(GOOD), "b": dict(GOOD, tree_vs_growth_max_mesh_pct=3.1)}, 1.0, 0.005)
    assert CORE.draw_legs(bad, 1.0, 3.0, 0.015, 0.015)["tree_within_tolerance"] == 0.0
    with pytest.raises(ValueError):
        CORE.worst_stats({}, 1.0, 0.0)


def test_gate_rows_are_one_per_draw_and_each_leg_can_fail_alone():
    base = dict(GOOD, aa_ratio=1.0, aa_half_width=0.005)
    rows = CORE.draw_rows({"A": base, "B": base, "C": base})
    assert [r["unit"] for r in rows] == ["draw A", "draw B", "draw C"]
    breaks = {"faster_than_growth": {"time_vs_growth_hi": 1.0}, "below_engine_time": {"time_vs_engine_med": 1.0},
              "tree_within_tolerance": {"tree_vs_growth_max_mesh_pct": 3.1}, "aa_control_ok": {"aa_ratio": 1.02}}
    for leg, change in breaks.items():
        row = CORE.draw_rows({"A": dict(base, **change)})[0]
        assert row[leg] == 0.0 and sum(row[k] for k in CORE.GATE_CRITERIA) == 3.0, leg


def test_the_arm_list_has_the_fourteen_arms_in_order():
    names = CORE.arm_names(SEEDS)
    assert names == ["baseline", "baseline_twin", "growth", "keep_s1337", "keep_s2024", "keep_s7", "nonet_s1337", "nonet_s2024",
                     "nonet_s7", "net_s1337", "net_s2024", "net_s7", "growth_keep", "perfect"]
    assert len(names) == 14 and names[-1] == "perfect"
    assert [CORE.family_of(n) for n in names] == ["", "", "", "keep", "keep", "keep", "nonet", "nonet", "nonet", "net", "net", "net", "", ""]


def test_keep_only_on_the_keep_arms_and_growth_keep_and_never_with_a_net():
    specs = _specs()
    assert CORE.spec_problems(specs) == []
    assert sorted(n for n, s in specs.items() if s.endswith(":keep")) == ["growth_keep", "keep_s1337", "keep_s2024", "keep_s7"]
    assert all(":net=" not in s for n, s in specs.items() if n.startswith(("keep_s", "nonet_s")) or n == "growth_keep")
    assert all(s.endswith(":net=0.1,32,3") for n, s in specs.items() if n.startswith("net_s"))
    assert specs["growth"] == "growth:2.5" and specs["growth_keep"] == "growth:2.5:keep"
    for name, mutate in (("nonet_s7", lambda s: s + ":keep"), ("keep_s7", lambda s: s[: -len(":keep")]),
                         ("keep_s7", lambda s: s + ":net=0.1,32,3"), ("net_s7", lambda s: s + ":keep"),
                         ("growth", lambda s: s + ":keep"), ("baseline", lambda s: s + ":keep")):
        broken = dict(specs, **{name: mutate(specs[name])})
        assert CORE.spec_problems(broken), name
    assert CORE.spec_problems(dict(specs, growth_keep="growth:2.5"))
    assert CORE.spec_problems(dict(specs, keep_s7=specs["keep_s7"] + ":keep"))


def _totals(keep_checks=100.0, plain_keep=0.0):
    row = lambda k: {1: {"keep_checks": k, "keep_rejected": 0.0, "keep_rejected_nodes": 0.0}}  # noqa: E731
    out = {a: row(plain_keep) for a in ("baseline", "growth", "nonet_s1337", "net_s1337")}
    out.update({a: row(keep_checks) for a in ("keep_s1337", "keep_s2024", "keep_s7", "growth_keep")})
    return out


def test_keep_counter_checks_end_incomplete_not_fail():
    keeps = ["keep_s1337", "keep_s2024", "keep_s7"]
    plain = ["baseline", "growth", "nonet_s1337", "net_s1337"]
    assert CORE.keep_counter_problems(_totals(), keeps, plain) == ([], [])
    t = _totals()
    t["keep_s7"] = {1: {"keep_checks": 0.0, "keep_rejected": 0.0, "keep_rejected_nodes": 0.0}}
    assert CORE.keep_counter_problems(t, keeps, plain) == (["keep_s7"], [])
    t = _totals()
    t["nonet_s1337"][1]["keep_rejected_nodes"] = 4.0
    assert CORE.keep_counter_problems(t, keeps, plain) == ([], ["nonet_s1337"])
    assert CORE.rejected_share(200.0, 10.0) == 0.05 and CORE.rejected_share(0.0, 0.0) != CORE.rejected_share(0.0, 0.0)


def test_part_shares_add_up_and_keep_is_its_own_part():
    sums = {"refit": 100.0, "rebuild": 300.0, "keep": 50.0}
    sh = CORE.part_shares(sums, 1000.0)
    assert sh["keep"] == 0.05 and abs(sum(sh.values()) - 1.0) < 1e-12 and sh["rest"] == 0.55
    with pytest.raises(ValueError):
        CORE.part_shares({"a": 2000.0}, 1000.0)
    with pytest.raises(ValueError):
        CORE.part_shares({"a": 1.0}, 0.0)


def test_seeds_and_path_ids_are_the_planned_ones_and_disjoint():
    d = CFG["draws"]
    assert list(d) == ["A", "B", "C"]
    assert d["A"]["fresh_seeds"] == [20262601, 20262602, 20262603, 20262604] and d["A"]["spare_seeds"] == [20262605, 20262606]
    assert d["B"]["fresh_seeds"] == [20262611, 20262612, 20262613, 20262614] and d["B"]["spare_seeds"] == [20262615, 20262616]
    assert d["C"]["fresh_seeds"] == [20262621, 20262622, 20262623, 20262624] and d["C"]["spare_seeds"] == [20262625, 20262626]
    assert [d[n]["path_ids"] for n in "ABC"] == [[230, 245], [246, 261], [262, 277]]
    assert CFG["quick"]["draw"]["mesh_seed"] == 20262631 and CFG["quick"]["draw"]["path_ids"] == [278, 279]
    mine = {f"draw {n}": v["fresh_seeds"] + v["spare_seeds"] for n, v in d.items()}
    mine["quick"] = [CFG["quick"]["draw"]["mesh_seed"]]
    earlier = {rel: _ints(REPO / rel) for rel in CFG["earlier_configs"]}
    for need in ("playground/217_drift_node_picker/configs/drift_picker.json", "playground/221_drift_picker_cautious/configs/cautious_picker.json",
                 "playground/224_drift_picker_guarded/configs/guarded_picker.json", "playground/225_drift_picker_confirm/configs/confirm.json"):
        assert need in earlier and earlier[need], need
    assert CORE.seed_problems(mine, earlier) == []
    ranges = {n: v["path_ids"] for n, v in d.items()}
    prior = {k: [tuple(r) for r in v] for k, v in CFG["earlier_path_ranges"].items()}
    assert (230, 277) > (180, 227) and any(v == [(180, 227)] for v in prior.values())
    assert CORE.path_problems(ranges, CFG["quick"]["draw"]["path_ids"], prior) == []
    ids = [i for lo, hi in ranges.values() for i in range(lo, hi + 1)]
    assert len(ids) == len(set(ids)) == 48 and all(hi - lo + 1 == 16 for lo, hi in ranges.values())
    # idea 225's own seeds and ids really are the earlier ones
    assert set(C225["draws"]["A"]["fresh_seeds"]).isdisjoint(d["A"]["fresh_seeds"])
    assert CORE.path_problems({"A": [180, 195]}, [278], prior)


def test_overlaps_are_found():
    prior = {"idea 225": [(180, 227)]}
    assert CORE.path_problems({"A": [220, 235]}, [278], prior)
    assert CORE.path_problems({"A": [230, 245], "B": [245, 260]}, [278], prior)
    assert CORE.seed_problems({"draw A": [1, 2], "draw B": [2, 3]}, {})
    assert CORE.seed_problems({"draw A": [1, 2]}, {"idea 225": [2]})


def test_draw_plan_full_and_quick():
    plan = CORE.draw_plan(CFG, True)
    assert [p["name"] for p in plan] == ["A", "B", "C"] and [len(p["ids"]) for p in plan] == [16, 16, 16]
    q = CORE.draw_plan(CFG, False, 2)
    assert len(q) == 1 and q[0]["ids"] == [278, 279] and q[0]["fresh"] == [20262631] and q[0]["spare"] == []


def test_stage_limits_are_twice_the_estimates_and_the_timing_estimate_is_fifty_minutes():
    assert set(CFG["stage_limits"]) == {"source", "meshes", "motion", "inference", "timing", "score", "summary"}
    for name, v in CFG["stage_limits"].items():
        assert v["timeout_s"] == 2 * 60 * v["estimate_min"], name
    assert CORE.stage_limit_problems(CFG["stage_limits"]) == []
    assert CFG["stage_limits"]["timing"]["estimate_min"] == 50 and CFG["stage_limits"]["meshes"]["estimate_min"] == 3


def test_pins_mirror_idea_225s_and_the_empty_ones_are_the_four_to_fill():
    assert CORE.pin_problems(CFG["pins"], C225["pins"]) == [] and CORE.pin_problems(CFG["pins"], C224["pins"]) == []
    assert set(C225["pins"]) <= set(CFG["pins"])
    assert all(CFG["pins"][k] == v for k, v in C225["pins"].items())
    empty = sorted(k for k, v in CFG["pins"].items() if not v)
    assert empty == []        # the four pins were filled by the main session after the build
    assert CFG["tool"] == "build-variants/x226/bin/nosp_x226_drift_picker.exe" and len(CFG["tool_sha256"]) == 64
    assert "_todo" in CFG


def test_config_mirrors_idea_224_except_the_tool_and_the_fixed_net_is_the_same():
    keys = ("r_star", "tau", "tau_drift", "safety_area_ratio", "max_root_depth", "frames", "aa_ratio_max", "aa_half_width_max",
            "tree_tolerance_median_pct", "tree_tolerance_mesh_pct", "motion_seed", "motion", "timing", "calibration_meshes", "disk_margin",
            "idea217_config", "idea217_count", "idea217_inference", "idea217_validation_motion")
    assert CORE.mirror_problems(CFG, C224, keys) == []
    assert CFG["fixed"]["margin"] == 0.1 and CFG["fixed"]["gap"] == 32 and CFG["fixed"]["retries"] == 3
    assert CFG["fixed"]["tau"] == C225["fixed"]["tau"] and CFG["fixed"]["setting"] == "mlp_ratio_h8_k0"
    assert CFG["tool"] != C225["tool"]
