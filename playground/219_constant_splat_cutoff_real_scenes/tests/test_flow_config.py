"""Tests of idea 219's config: the keys, the four scenes and their demo cameras, the nine arms, the owner's picks
(decision 351), the empty pins with their notes, the view sets, the gate text and its quantifier phrase, the stage
list. Also the flow's refusal to go on while the decode pictures are not confirmed. No run, no tool, no bytecode."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
for _p in (IDEA.parent / "_shared", SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import scene_core as SC  # noqa: E402

CFG = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
REQUIRED_TOP = ["gate_status", "tool", "tool_sha256", "scenes", "quick_scene", "decode_reading", "decode_confirmed",
                "res", "res_switch", "fovy_deg", "near_frac", "max_tile_keys_default", "key_reserve_margin", "views",
                "tune", "arms", "cautious_arm", "twin_arm", "lean_arm", "inf_arm", "stop_arm", "stop_guard_floor_db",
                "gate_level", "twin_tolerance", "quality", "timing", "screenshot_arms", "sanity", "quick",
                "gate_text", "gate_quantifier_phrase", "gate_baseline", "gate_notes", "declared", "stages"]
CONSTS = ["const_p90", "const_p75", "const_p50", "const_p25"]


def test_config_has_the_required_keys():
    for key in REQUIRED_TOP:
        assert key in CFG, key


def test_the_four_scenes_are_the_planned_ones_with_the_demo_cameras():
    assert [s["name"] for s in CFG["scenes"]] == ["bonsai", "truck", "garden", "stump"]
    splats = {s["name"]: s["splats"] for s in CFG["scenes"]}
    assert splats == {"bonsai": 866002, "truck": 1214167, "garden": 3135539, "stump": 3060987}
    # the camera distances of plan section 5 (start position to look-at point)
    want = {"garden": 5.72, "truck": 3.58, "bonsai": 7.99, "stump": 4.43}
    for s in CFG["scenes"]:
        d = math.dist(s["position"], s["look_at"])
        assert abs(d - want[s["name"]]) < 0.01, s["name"]
        assert s["file"] == f"external/splat_scenes/markkellogg/{s['name']}/{s['name']}.ksplat"
        up = math.sqrt(sum(v * v for v in s["up"]))
        elevation = math.degrees(math.asin(sum((p - c) * u for p, c, u in zip(s["position"], s["look_at"], s["up"]))
                                           / (d * up)))
        assert 15.0 < elevation < 45.0, s["name"]  # the demo camera looks down on the scene from above


def test_the_quick_scene_is_the_trimmed_multi_section_file():
    q = CFG["quick_scene"]
    assert q["name"] == "bonsai_trimmed" and q["splats"] == 175745
    assert q["file"] == "external/splat_scenes/markkellogg/bonsai/bonsai_trimmed.ksplat"
    assert (CFG["quick"]["res"], CFG["quick"]["tuning"], CFG["quick"]["repeats"]) == (256, 4, 2)
    assert CFG["quick"]["timed"] + CFG["quick"]["quality_only"] == 6


def test_pins_are_filled_by_the_main_session():
    hexes = [CFG["tool_sha256"], CFG["quick_scene"]["sha256"]] + [s["sha256"] for s in CFG["scenes"]]
    assert all(len(h) == 64 and all(c in "0123456789abcdef" for c in h) for h in hexes)
    assert set(CFG["decode_confirmed"]) == {"bonsai", "truck", "garden", "stump", "bonsai_trimmed"}
    assert all(v == "" or len(v) == 64 for v in CFG["decode_confirmed"].values())


def test_the_two_unconfirmed_facts_default_to_the_plans_best_reading():
    assert CFG["decode_reading"] == {"rot_order": "wxyz", "colour_bytes": "display"}


def test_the_nine_arms_are_the_planned_ones_in_order():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["full", "full_lean", "full_twin", "const_inf", *CONSTS, "stop_t03"]
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert spec["full"] == "none" and spec["full_lean"] == "lean" and spec["full_twin"] == "none"
    assert spec["const_inf"] == "inf" and spec["stop_t03"] == "stop:0.03"
    assert all(spec[c] == "const" for c in CONSTS)
    assert not any("guard" in n for n in names if n != "stop_t03")  # no tile-guarded arm (decision 351)


def test_the_arm_list_passes_the_tools_argument_rules():
    pairs = SC.resolve_arms(CFG["arms"], {c: 0.5 for c in CONSTS})
    assert SC.arm_args(pairs).count("--arm") == 9


def test_the_named_arms_are_in_the_arm_list():
    names = [a["name"] for a in CFG["arms"]]
    for key in ("cautious_arm", "twin_arm", "lean_arm", "inf_arm", "stop_arm"):
        assert CFG[key] in names, key
    assert CFG["cautious_arm"] == "const_p90" and CFG["stop_arm"] == "stop_t03"
    assert set(CFG["screenshot_arms"]) == {*CONSTS, "stop_t03"}
    assert CFG["tune"]["percentiles"] == {"const_p90": 0.9, "const_p75": 0.75, "const_p50": 0.5, "const_p25": 0.25}


def test_the_owners_picks_are_in_the_config():
    assert CFG["gate_level"] == {"name": "q30_90_floor25", "psnr_db": 30.0, "share": 0.9, "floor_db": 25.0}
    assert "decision 351" in CFG["gate_status"] and "decision 351" in CFG["gate_text"]
    assert CFG["res"] == 512 and CFG["views"]["timed"]["count"] == 32
    sw = CFG["res_switch"]
    assert (sw["threshold_s"], sw["fallback_res"], sw["use_fallback"]) == (3.5, 384, False)
    assert CFG["twin_tolerance"] == 0.015


def test_the_gate_text_holds_the_owners_gate_and_the_quantifier_phrase():
    text = CFG["gate_text"]
    assert CFG["gate_quantifier_phrase"] == "in every scene"
    assert CFG["gate_quantifier_phrase"] in text
    for piece in ("(bonsai, truck, garden, stump)", "faster than the full sort", "upper end of its 95 % range below 1",
                  "at least 90 % of the judged views are at 30 dB or more", "no judged view is under 25 dB",
                  "best passing constant", "deepest tuned constant", "fixed before the timed views are read",
                  "512 x 512", "384 x 384", "32 timed views per scene"):
        assert piece in text, piece


def test_the_gate_spec_phrase_names_its_unit_and_states_every():
    from gate_spec import Criterion, GateSpec, spec_consistency_errors
    spec = GateSpec(quantifier="every", unit="scene",
                    criteria=(Criterion("faster_ci_upper_below_1", "==", 1),),
                    quantifier_phrase=CFG["gate_quantifier_phrase"], min_units=4)
    assert spec_consistency_errors(spec.to_dict(), CFG["gate_text"]) == []


def test_gate_text_names_every_validity_line():
    text = CFG["gate_text"]
    for line in ("match their pins", "round-number", "decode pictures are confirmed", "view lists",
                 "frozen constants", "at least 2 degrees", "engine's Render exactly", "const_inf, full_lean and "
                 "full_twin pictures equal", "every render succeeded", "no key overflow", "view counts complete",
                 "finite range", "every timed frame succeeded", "tile keys equal the quality pass", "full_twin is "
                 "within 1.5 %", "Turbo before and after", "stop_t03 is at 30.45 dB"):
        assert line in text, line


def test_the_stop_guard_floor_is_the_guarantee_of_its_stop_level():
    stop_spec = next(a["spec"] for a in CFG["arms"] if a["name"] == CFG["stop_arm"])
    assert CFG["stop_guard_floor_db"] <= SC.stop_guard_floor_db(float(stop_spec.split(":")[1]))
    assert CFG["stop_guard_floor_db"] > CFG["gate_level"]["psnr_db"]


def test_the_three_view_sets_are_fixed_with_their_own_seeds_and_ids():
    v = CFG["views"]
    assert (v["tuning"]["count"], v["timed"]["count"], v["quality_only"]["count"]) == (32, 32, 64)
    seeds = [v[s]["seed"] for s in ("tuning", "timed", "quality_only")]
    assert len(set(seeds)) == 3
    bases = [v[s]["id_base"] for s in ("tuning", "timed", "quality_only")]
    assert bases[1] - bases[0] >= v["tuning"]["count"] and bases[2] - bases[1] >= v["timed"]["count"]
    assert v["bands"] == [0.7, 1.0, 1.4] and v["min_angle_deg"] == 2.0 and v["elev_min_deg"] == 8.0
    assert v["guard"] == {"res": 128, "fog_share": 0.05, "fog_depth_frac": 0.15, "min_filled_share": 0.7,
                          "max_boxes": 3}


def test_quality_and_timing_settings_match_the_plan():
    assert CFG["quality"]["bad_level"] == 0.1 and CFG["quality"]["part_lost_region_share"] == 0.005
    assert CFG["quality"]["db_levels"] == [40.0, 35.0, 30.0, 25.0]
    assert CFG["timing"]["repeats"] == 4 and CFG["timing"]["warm_repeats"] == 1
    assert CFG["timing"]["bootstrap_resamples"] == 2000
    assert CFG["tune"]["stations"] == 24 and CFG["tune"]["floor_db"] == 30.0
    assert CFG["tune"]["floor_db"] in CFG["tune"]["report_levels_db"]
    assert CFG["near_frac"] == 0.02 and CFG["fovy_deg"] == 45.0


def test_stages_are_the_planned_ones_with_limits_above_the_estimates():
    assert list(CFG["stages"]) == ["source", "decode", "look", "views", "tune", "freeze", "quality", "time_bonsai",
                                   "time_truck", "time_garden", "time_stump", "summary"]
    for name, rec in CFG["stages"].items():
        assert rec["timeout_seconds"] >= rec["estimate_seconds"], name
    for scene in CFG["scenes"]:
        assert CFG["stages"][f"time_{scene['name']}"]["timeout_seconds"] == 3600


# -- the flow: wiring facts and the refusal while the decode pictures are unconfirmed ----------------------------

@pytest.fixture(scope="module")
def flow():
    pytest.importorskip("numpy")
    import run_flow
    return run_flow


def test_the_flow_declares_the_gate_per_scene_and_times_four_stages(flow):
    desc = flow.PIPE.describe_gate()
    assert desc["stages"] == list(CFG["stages"])
    assert desc["timed_stages"] == ["time_bonsai", "time_truck", "time_garden", "time_stump"]
    spec = desc["gate_spec"]
    assert spec["quantifier"] == "every" and spec["unit"] == "scene" and spec["min_units"] == 4
    assert [c["metric"] for c in spec["criteria"]] == ["faster_ci_upper_below_1", "quality_level_holds",
                                                       "no_view_under_floor"]
    assert spec["quantifier_phrase"] in desc["gate"]


def test_the_confirmed_sheet_hashes_are_not_part_of_the_resume_parameters(flow):
    assert "decode_confirmed" not in flow.PARAMS.common["config"]
    assert flow.PARAMS.common["config"]["decode_reading"] == CFG["decode_reading"]
    assert flow.PARAMS.resolve(True)["res"] == 256 and flow.PARAMS.resolve(False)["res"] in (512, 384)


def _ctx_with_sheet(flow, tmp_path):
    sheet = tmp_path / "look_bonsai_trimmed.png"
    sheet.write_bytes(SC.png_bytes([0.5] * 12, 2, 2))
    sha = flow.fc.sha256_file(sheet)
    key = flow._reading_key()
    ctx = SimpleNamespace(mode="quick", out={"look_sheets": {"bonsai_trimmed": {key: {"path": str(sheet),
                                                                                      "sha256": sha}}}})
    return ctx, sheet, sha


def test_the_flow_refuses_to_go_on_while_decode_confirmed_is_empty(flow, tmp_path, monkeypatch):
    ctx, _sheet, sha = _ctx_with_sheet(flow, tmp_path)
    monkeypatch.setitem(flow.CFG, "decode_confirmed", {"bonsai_trimmed": ""})
    with pytest.raises(flow.Incomplete) as exc:
        flow._confirm_decode(ctx)
    assert "not confirmed" in str(exc.value) and sha in str(exc.value)


def test_the_flow_goes_on_with_the_confirmed_sheet_and_stops_on_another_one(flow, tmp_path, monkeypatch):
    ctx, sheet, sha = _ctx_with_sheet(flow, tmp_path)
    monkeypatch.setitem(flow.CFG, "decode_confirmed", {"bonsai_trimmed": sha})
    flow._confirm_decode(ctx)  # confirmed: no exception
    monkeypatch.setitem(flow.CFG, "decode_confirmed", {"bonsai_trimmed": "0" * 64})
    with pytest.raises(flow.fc.StepFailed):
        flow._confirm_decode(ctx)
    monkeypatch.setitem(flow.CFG, "decode_confirmed", {"bonsai_trimmed": sha})
    sheet.write_bytes(b"changed")  # the picture on disk is no longer the one the look stage hashed
    with pytest.raises(flow.fc.StepFailed):
        flow._confirm_decode(ctx)


def test_quick_mode_uses_only_the_trimmed_scene_and_full_mode_the_four(flow):
    assert [s["name"] for s in flow._scenes("quick")] == ["bonsai_trimmed"]
    assert [s["name"] for s in flow._scenes("full")] == ["bonsai", "truck", "garden", "stump"]
