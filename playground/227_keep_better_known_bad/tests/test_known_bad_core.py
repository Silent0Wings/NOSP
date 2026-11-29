"""Idea 227 - the pure rules (no GPU, no tool, no file read besides this idea's config): arms, worst of the three seed models, the two
legs of the gate, gate rows, the consistency rule, keep counters, stage limits."""
import json
import math
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))
import known_bad_core as CORE  # noqa: E402

CFG = json.loads((IDEA / "configs" / "known_bad.json").read_text(encoding="utf-8"))
SEEDS = ["1337", "2024", "7"]


def test_the_ten_arms_and_their_families():
    names = CORE.arm_names(SEEDS)
    assert names == ["growth", "nonet_s1337", "nonet_s2024", "nonet_s7", "keep_s1337", "keep_s2024", "keep_s7",
                     "net_s1337", "net_s2024", "net_s7"]
    assert [CORE.family_of(a) for a in names] == ["", "nonet", "nonet", "nonet", "keep", "keep", "keep", "net", "net", "net"]
    assert CORE.arms_of("keep", SEEDS) == ["keep_s1337", "keep_s2024", "keep_s7"] and CORE.seed_of("keep_s2024") == "2024"
    assert CORE.GATED_FAMILY == "keep" and CORE.FAMILIES == ("nonet", "net", "keep")


def test_spec_rules_accept_the_planned_strings_and_refuse_swaps():
    base = {s: f"mlp:C:/m/seed{s}.bin:0.405465108" for s in SEEDS}
    net = (0.1, 32, 3)
    specs = {"growth": "growth:2.5", **{f"nonet_s{s}": v for s, v in base.items()},
             **{f"keep_s{s}": v + ":keep" for s, v in base.items()}, **{f"net_s{s}": v + ":net=0.1,32,3" for s, v in base.items()}}
    assert CORE.spec_problems(specs, net) == []
    assert CORE.spec_model_file(specs["nonet_s7"]) == "C:/m/seed7.bin"
    for name, bad in (("keep_s7", base["7"]), ("nonet_s7", base["7"] + ":keep"), ("net_s7", base["7"] + ":net=0.1,32,2"),
                      ("keep_s7", base["7"] + ":keep:net=0.1,32,3"), ("growth", "growth:2.4"), ("keep_s7", base["2024"] + ":keep")):
        assert CORE.spec_problems({**specs, name: bad}, net), (name, bad)


def test_worst_of_the_three_seed_models_is_taken_per_statistic():
    per_arm = {"keep_s1337": {"a": 0.5, "b": 0.6, "c": 0.7, "d": 9.0},      # median 0.65, worst mesh 9.0
               "keep_s2024": {"a": 0.9, "b": 1.1, "c": 1.2, "d": 1.3},      # median 1.15 (the largest), worst mesh 1.3
               "keep_s7": {"a": -1.0, "b": -1.0, "c": -1.0, "d": 2.0}}
    s = CORE.family_stats(per_arm)
    assert math.isclose(s["median"], 1.15) and s["median_seed"] == "2024"
    assert s["max_mesh"] == 9.0 and s["max_mesh_seed"] == "1337"            # a different seed model gives the worst mesh
    assert CORE.worst_per_mesh(per_arm) == {"a": 0.9, "b": 1.1, "c": 1.2, "d": 9.0}
    assert math.isnan(CORE.family_stats({"keep_s7": {"a": float("nan")}})["median"])


def test_mesh_cost_adds_the_paths_first_and_the_worst_path_is_found():
    assert math.isclose(CORE.mesh_pct([10.0, 30.0], [20.0, 20.0]), 0.0)
    assert math.isclose(CORE.mesh_pct([21.0, 21.0], [20.0, 20.0]), 5.0)
    assert math.isnan(CORE.tree_cost_pct(1.0, 0.0))
    pct, idx = CORE.worst_path([10.0, 33.0, 5.0], [10.0, 30.0, 10.0])
    assert idx == 1 and math.isclose(pct, 10.0)


def test_the_two_legs_hold_at_the_limit_and_fail_beyond_it():
    leg = lambda med, worst: CORE.draw_legs({"median": med, "max_mesh": worst}, 1.0, 3.0)  # noqa: E731
    assert leg(1.0, 3.0) == {"tree_median_within": 1, "tree_mesh_within": 1}
    assert leg(1.01, 0.0) == {"tree_median_within": 0, "tree_mesh_within": 1}
    assert leg(-5.0, 3.01) == {"tree_median_within": 1, "tree_mesh_within": 0}
    assert leg(float("nan"), float("nan")) == {"tree_median_within": 0, "tree_mesh_within": 0}


def test_only_gated_draws_get_a_gate_row():
    good = {"median": -2.0, "max_mesh": 0.5}
    bad = {"median": 5.0, "max_mesh": 20.0}
    by_draw = {"217": good, "221": good, "224": bad, "225A": good, "225B": bad, "225C": good}
    rows = CORE.gate_rows(by_draw, CORE.gated_draw_names(CFG), 1.0, 3.0)
    assert [r["unit"] for r in rows] == ["draw 217", "draw 221", "draw 225A", "draw 225C"]
    assert all(r["tree_median_within"] and r["tree_mesh_within"] for r in rows)       # the failing reported draws never decide


def test_consistency_within_001_passes_002_fails_and_a_missing_mesh_fails():
    rec = {"m1": -1.0, "m2": 2.0, "m3": 0.5}
    ok = CORE.consistency({"m1": -1.009, "m2": 2.0, "m3": 0.5}, rec, 0.01)
    assert ok["ok"] and ok["differing"] == [] and ok["largest_diff"] < 0.01 + 1e-9
    bad = CORE.consistency({"m1": -1.0, "m2": 2.02, "m3": 0.5}, rec, 0.01)
    assert not bad["ok"] and [x["mesh"] for x in bad["differing"]] == ["m2"]
    gone = CORE.consistency({"m1": -1.0, "m4": 0.0}, rec, 0.01)
    assert not gone["ok"] and gone["differing"][0]["mesh"] == "m4" and gone["differing"][0]["recorded"] is None
    worst_first = CORE.consistency({"m1": -0.5, "m2": 2.5, "m3": 0.5}, rec, 0.01)
    assert [x["mesh"] for x in worst_first["differing"]] == ["m1", "m2"] or [x["mesh"] for x in worst_first["differing"]] == ["m2", "m1"]
    assert worst_first["differing"][0]["diff"] >= worst_first["differing"][1]["diff"]


def test_record_arms_per_idea_and_idea_217_is_skipped():
    d = CFG["draws"]
    assert d["217"]["record"] is None and CORE.record_arm(d["217"]["record"], "nonet", "1337") is None
    assert CORE.record_arm(d["221"]["record"], "nonet", "7") == "picker_s7" and CORE.record_arm(d["221"]["record"], "net", "7") is None
    for k in ("224", "225A", "225B", "225C"):
        assert CORE.record_arm(d[k]["record"], "nonet", "2024") == "nonet_s2024"
        assert CORE.record_arm(d[k]["record"], "net", "2024") == "picker_s2024"       # the retry net is idea 224/225's picker_s*
        assert CORE.record_arm(d[k]["record"], "keep", "2024") is None                # keep-better has no record
    assert CFG["consistency_tolerance_pct"] == CORE.CONSISTENCY_TOLERANCE_PCT == 0.01


def test_keep_counter_rules():
    z = {c: 0.0 for c in CORE.KEEP_COLS}
    judged = dict(z, keep_checks=5.0, keep_rejected=1.0)
    totals = {"keep_s7": {0: judged, 1: z}, "keep_s1": {0: z, 1: z}, "growth": {0: z}, "nonet_s7": {0: dict(z, keep_checks=1.0)}}
    none_judged, wrong = CORE.keep_counter_problems(totals, ["keep_s7", "keep_s1"], ["growth", "nonet_s7"])
    assert none_judged == ["keep_s1"] and wrong == ["nonet_s7"]
    assert math.isclose(CORE.rejected_share(10, 1), 0.1) and math.isnan(CORE.rejected_share(0, 0))


def test_stage_limits_are_twice_the_estimates():
    assert CORE.stage_limit_problems(CFG["stage_limits"]) == []
    assert CORE.stage_limit_problems({"replay": {"estimate_min": 12, "timeout_s": 1000}})
    assert CORE.stage_limit_problems({"replay": {"estimate_min": 0, "timeout_s": 0}})
