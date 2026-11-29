"""Idea 230 -- config sanity. No GPU, no scene files, no tool, no run: reads this idea's config and idea 220's and
idea 219's configs (text only) and checks the fixed settings of plan_230 (section 1, 3.9 and the owner's answers)."""
from __future__ import annotations

import json
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
PLAYGROUND = IDEA.parent
CFG = json.loads((IDEA / "configs" / "splat_cells.json").read_text(encoding="utf-8"))
REF220 = json.loads((PLAYGROUND / "220_opacity_stop_real_scenes" / "configs" / "opacity_stop.json").read_text(encoding="utf-8"))
REF219 = json.loads((PLAYGROUND / "219_constant_splat_cutoff_real_scenes" / "configs" / "flow.json").read_text(encoding="utf-8"))

# The owner's gate of 2026-11-29 (decision 397, on top of 392 and 395), word for word.
OWNER_GATE = (
    "Idea 230 gate (owner's picks of 2026-11-29, decisions 392, 395 and 397, fixed before any full run). PASS when, on all "
    "four real scenes, the arm's median per-view frame time ratio against the best constant stop level of that scene "
    "(arm const_best) and the upper end of its 95 % range are at or below 1.015 (faster or equal, within the 1.5 % "
    "stopwatch tolerance), and every judged view is at 30 dB or more against the full sort, with the cache lookup and the "
    "model's inference time counted inside the frame time. The best constant of a scene is the loosest level of the "
    "ladder that keeps every calibration view at 30.5 dB or more, chosen on calibration views only before any timing. "
    "Winner 220's arm (stop 0.03) is timed and reported, not a criterion. A quality loss down to the floor and a larger "
    "memory use do not fail the arm: both are measured and stated. The benefit the idea claims over a constant, adapting "
    "to the view and the scene, is counted and stated. The three arms are judged separately; the idea passes if arm both "
    "passes; the other two are reported with their own pass or fail. Holes (wrongly hidden parts) are reported only, never "
    "a criterion, but the 30 dB bar is a criterion."
)


def test_arms_are_the_plan_arms():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["full", "base_t03", "base_twin", "const_best", "const_twin", "frustum_t03", "cells", "level",
                     "both", "both_model", "oracle_both"]
    assert len(set(names)) == len(names)
    specs = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert specs == {"full": "none", "base_t03": "stop:0.03", "base_twin": "stop:0.03", "const_best": "const",
                     "const_twin": "const", "frustum_t03": "frustum:0.03", "cells": "cells:0.03", "level": "level",
                     "both": "both", "both_model": "both_model", "oracle_both": "oracle_both"}


def test_roles_and_judged_arms():
    assert CFG["full_arm"] == "full"
    assert CFG["gate_baseline_arm"] == "const_best"
    assert CFG["const_twin_arm"] == "const_twin"
    assert CFG["reported_baseline_arm"] == "base_t03"
    assert CFG["twin_arm"] == "base_twin"
    assert CFG["judged_arms"] == ["cells", "level", "both"]
    assert CFG["deciding_arm"] == "both"
    assert set(CFG["reported_arms"]) == {"full", "base_t03", "base_twin", "frustum_t03", "both_model", "oracle_both"}
    roles = {a["name"]: a["role"] for a in CFG["arms"]}
    assert "DECIDES" in roles["both"]
    assert "BASELINE of the gate" in roles["const_best"]
    assert "reported" in roles["base_t03"] and "not a criterion" in roles["base_t03"]


def test_gate_ratio_threshold_is_1_015():
    assert CFG["gate_ratio_max"] == 1.015
    assert "1.015" in CFG["gate_text"]
    assert "below 1," not in CFG["gate_text"] and "below 1 " not in CFG["gate_text"]  # the old strict rule


def test_timing_estimates_grow_with_the_arms():
    # two more timed arms: 11 arms against 9, so each timing estimate is raised by 11/9 (rounded)
    old = {"time_bonsai": 600, "time_truck": 600, "time_garden": 1200, "time_stump": 840}
    for name, base in old.items():
        est = CFG["stages"][name]["estimate_seconds"]
        assert abs(est - base * 11 / 9) <= 1, name
        assert CFG["stages"][name]["timeout_seconds"] == 2 * est, name


def test_gate_baseline_names_the_constant():
    assert "const_best" in CFG["gate_baseline"]
    assert "30.5" in CFG["gate_baseline"]


def test_gate_text_is_the_owner_gate_word_for_word():
    assert CFG["gate_text"] == OWNER_GATE


def test_gate_notes_record_the_loosening():
    notes = CFG["gate_notes"]
    assert ("The first gate asked for 35 dB against winner 220 (decision 392); the owner loosened the bar to 30 dB on "
            "2026-11-29 (decision 395).") in notes


def test_gate_quantifier_phrase_is_in_the_gate_text():
    assert CFG["gate_quantifier_phrase"] == "on all four real scenes"
    assert CFG["gate_quantifier_phrase"] in CFG["gate_text"]


def test_ladder_starts_at_the_stop_of_winner_220_and_holds_its_levels():
    ladder = CFG["ladder"]
    assert ladder == sorted(ladder)
    assert ladder[0] == 0.03
    assert 0.05 in ladder and 0.10 in ladder
    assert len(ladder) == 8  # the C++ limit kMaxLadder
    assert ladder == [0.03, 0.04, 0.05, 0.065, 0.08, 0.10, 0.15, 0.20]
    assert 0.035 not in ladder


def test_scenes_and_pins_equal_idea_220():
    ours = {s["name"]: s for s in CFG["scenes"]}
    theirs = {s["name"]: s for s in REF220["scenes"]}
    assert list(ours) == list(theirs) == ["bonsai", "truck", "garden", "stump"]
    for name in ours:
        for key in ("file", "sha256", "splats", "up", "position", "look_at"):
            assert ours[name][key] == theirs[name][key], (name, key)
    assert CFG["quick_scene"] == REF220["quick_scene"]
    assert CFG["decode_confirmed"] == REF220["decode_confirmed"]
    for k, v in CFG["decode_confirmed"].items():
        if k in REF219["decode_confirmed"]:
            assert REF219["decode_confirmed"][k] == v, k


def test_image_size_depth_and_view_counts():
    assert CFG["res"] == 512
    assert CFG["cells_depth"] == 12
    assert CFG["views"]["train"]["count"] == 384
    assert CFG["views"]["calib"]["count"] == 48
    assert CFG["views"]["timed"]["count"] == 32
    assert CFG["views"]["quality_only"]["count"] == 64
    assert CFG["views"]["min_angle_deg"] == 2.0


def test_seeds_are_new():
    mine = {CFG["views"][s]["seed"] for s in ("train", "calib", "timed", "quality_only")}
    mine |= {CFG["timing"]["order_seed"], CFG["timing"]["bootstrap_seed"], CFG["fit_seed"]}
    assert len(mine) == 7
    old = {21901, 21902, 21903, 21905, 22001, 22002, 22003, 22004}
    assert mine.isdisjoint(old)


def test_id_bases_are_new():
    mine = {CFG["views"][s]["id_base"] for s in ("train", "calib", "timed", "quality_only")}
    assert len(mine) == 4
    old = {rec["id_base"] for rec in REF219["views"].values() if isinstance(rec, dict) and "id_base" in rec}
    old |= {3000, 4000}  # idea 220's timed and quality-only id bases
    assert mine.isdisjoint(old)


def test_truth_estimates_grow_by_one_seventh_for_eight_rungs():
    old = {"truth_bonsai": 420, "truth_truck": 420, "truth_garden": 780, "truth_stump": 540}
    for name, base in old.items():
        assert abs(CFG["stages"][name]["estimate_seconds"] - base * 8 / 7) <= 1, name


def test_stage_limits_are_twice_the_estimates():
    for name, rec in CFG["stages"].items():
        if not isinstance(rec, dict):
            continue
        assert rec["timeout_seconds"] == 2 * rec["estimate_seconds"], name


def test_stages_cover_the_scenes():
    names = set(CFG["stages"])
    for s in CFG["scenes"]:
        for prefix in ("truth", "policy", "quality", "time"):
            assert f"{prefix}_{s['name']}" in names
    assert {"source", "views", "summary"} <= names


def test_quality_levels_and_calibration_grids():
    assert CFG["quality"]["level_db"] == 30.0
    assert CFG["quality"]["calib_level_db"] == 30.5
    assert CFG["quality"]["calib_level_db"] - CFG["quality"]["level_db"] == 0.5
    assert CFG["quality"]["db_levels"] == [40.0, 35.0, 30.0]
    assert CFG["calibration"]["zone_ring"] == [0, 1]
    assert CFG["calibration"]["cell_ring"] == [0, 1, 2]
    assert CFG["calibration"]["leaf_sizes"] == [2, 4, 8]
    assert CFG["calibration"]["gbt_tau_fallback"] == 0.01
    assert CFG["calibration"]["cache_extra_choices"] == [0, 1, 2, 3]
    assert CFG["calibration"]["both_extra_choices"] == [0, 1, 2]


def test_key_steps_match_the_plan():
    key = CFG["key"]
    assert key["az_step_deg"] == 15
    assert key["el_step_deg"] == 10
    assert abs(float(key["dist_log_step"]) - 0.18232156) < 1e-12
    assert key["off_axis_deg"] == 2.5
    assert key["min_views"] == 3
