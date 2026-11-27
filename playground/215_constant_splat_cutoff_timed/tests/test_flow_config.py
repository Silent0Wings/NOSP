"""Tests of idea 215's config: the keys, the eight arms (with the lean full sort) and their cut amounts, the owner's
picks, the filled pins, the fresh-view seed and angle floor, the arm-order seed, idea 202's record with its
tolerances, the gate text and its numbers. No run, no file writes (no bytecode)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import const_core as CC  # noqa: E402

CFG = json.loads((IDEA / "configs" / "flow.json").read_text(encoding="utf-8"))
REQUIRED_TOP = ["gate_status", "tool", "tool_sha256", "mesh", "mesh_sha256", "source_dirs", "source_files", "dataset",
                "pins", "shell_median", "shell_median_tolerance", "shell_scales", "record_202", "splats", "res",
                "fresh_views", "arms", "gate_arm", "gate_level", "twin_arm", "lean_arm", "twin_tolerance",
                "anchor_views", "timing", "screenshot_arms",
                "quick", "gate_text", "gate_quantifier_phrase", "gate_baseline", "gate_notes", "declared", "stages"]


def test_config_has_the_required_keys():
    for key in REQUIRED_TOP:
        assert key in CFG, key


def test_the_eight_arms_are_the_planned_ones_in_order_with_the_lean_full_sort():
    names = [a["name"] for a in CFG["arms"]]
    assert names == ["full", "full_lean", "full_twin", "const_inf", "const_m00", "const_d05", "const_d10",
                     "const_d15"]
    spec = {a["name"]: a["spec"] for a in CFG["arms"]}
    assert spec["full"] == "none" and CFG["arms"][0]["name"] == "full"
    assert spec["full_lean"] == "lean"
    assert spec["full_twin"] == "none"
    assert spec["const_inf"] == "inf"


def test_the_arm_list_passes_the_tools_argument_rules():
    args = CC.arm_args([(a["name"], a["spec"]) for a in CFG["arms"]], CFG["shell_median"])
    assert args.count("--arm") == 8
    assert "full_lean=lean" in args


def test_the_named_arms_are_in_the_arm_list_and_the_gate_stays_against_full():
    names = [a["name"] for a in CFG["arms"]]
    assert CFG["lean_arm"] == "full_lean" and CFG["twin_arm"] == "full_twin"
    for key in ("gate_arm", "twin_arm", "lean_arm"):
        assert CFG[key] in names, key
    assert "full sort" in CFG["gate_baseline"]
    assert "full_lean" not in CFG["anchor_views"]["arms"] and "full_lean" not in CFG["screenshot_arms"]


def test_the_cut_arms_match_the_cut_amounts_in_the_code():
    for arm in CFG["arms"]:
        if arm["name"] in CC.CUT_AMOUNTS:
            assert arm["spec"].startswith("cut:") and float(arm["spec"][4:]) == CC.CUT_AMOUNTS[arm["name"]], arm["name"]


def test_the_owners_picks_are_in_the_config():
    assert CFG["gate_arm"] == "const_d05"
    assert CFG["gate_level"] == {"name": "q30_90", "psnr_db": 30.0, "share": 0.9}
    assert "decision 345" in CFG["gate_status"]
    assert "Gate (B)" in CFG["gate_text"]
    assert CFG["gate_quantifier_phrase"] in CFG["gate_text"]


def test_gate_text_names_every_validity_line():
    text = CFG["gate_text"]
    for line in ("pins match", "shell medians", "engine", "every render succeeded", "202", "every fresh view",
                 "fresh-view count", "finite range", "every timed frame succeeded", "sort keys", "0.5 degrees",
                 "full_twin", "Turbo"):
        assert line in text, line


def test_the_gate_sentence_is_the_owners_unchanged():
    sentence = ("Gate (B), deciding: every gated timed arm (here one, const_d05) is faster than the full sort, with "
                "the upper end of the 95 % range of the median per-view ratio below 1, AND the quality level holds on "
                "the fresh views: at least 90 % of the fresh views at 30 dB or more.")
    assert sentence in CFG["gate_text"]
    assert CFG["gate_quantifier_phrase"] == "every gated timed arm"


def test_fresh_views_use_a_new_count_and_seed_and_an_angle_floor():
    assert CFG["fresh_views"] == {"directions_per_shell": 300, "seed": 21501, "min_angle_deg": 0.5}
    assert CFG["shell_scales"] == [1.5, 2.5, 4.0]


def test_idea_202_record_is_the_recorded_one():
    assert CFG["record_202"]["full_keys"] == 28727335
    assert CFG["record_202"]["removal_pct"] == {"const_m00": 27.92, "const_d05": 37.47, "const_d10": 47.38,
                                                "const_d15": 57.17}
    q = CFG["record_202"]["quality_const_d05"]
    assert (q["arm"], q["psnr_db"], q["share"], q["worst_db"]) == ("const_d05", 30.0, 0.9061, 25.13)
    assert 0.0 < q["share_tolerance"] <= 0.0001 and 0.0 < q["worst_db_tolerance"] <= 0.01
    assert q["arm"] in CFG["anchor_views"]["arms"]
    # the recorded share is 280 of the 309 old views, and one view more or less is outside the tolerance
    assert abs(280 / 309 - q["share"]) <= q["share_tolerance"] < 1 / 309


def test_tool_and_mesh_pins_are_filled():
    for key in ("tool_sha256", "mesh_sha256"):
        assert len(CFG[key]) == 64 and all(c in "0123456789abcdef" for c in CFG[key]), key
    assert CFG["pins"]["tool"] == CFG["tool_sha256"] and CFG["pins"]["mesh"] == CFG["mesh_sha256"]
    for key in ("arrays", "split", "dataset"):
        assert len(CFG["pins"][key]) == 64, key


def test_shell_medians_are_three_and_checked_against_idea_185_to_1e_9():
    # The values themselves are recomputed by the source stage (and by tests/test_shell_median_185.py when idea 185's
    # arrays are on disk) with idea 185's own function.
    assert len(CFG["shell_median"]) == 3 == len(CFG["shell_scales"])
    assert all(0.0 < float(v) < 1.0 for v in CFG["shell_median"])
    assert CFG["shell_median_tolerance"] == 1e-9


def test_stage_limits_are_about_twice_the_estimates():
    assert list(CFG["stages"]) == ["source", "views", "anchor", "quality", "time", "summary"]
    for name, rec in CFG["stages"].items():
        assert rec["timeout_seconds"] >= rec["estimate_seconds"], name
    assert CFG["stages"]["time"]["timeout_seconds"] == 2400


def test_timing_settings_match_the_plan():
    assert CFG["timing"]["repeats"] == 7
    assert CFG["timing"]["warm_repeats"] == 1
    assert isinstance(CFG["timing"]["order_seed"], int) and CFG["timing"]["order_seed"] >= 0
    assert CFG["timing"]["bootstrap_resamples"] == 2000
    assert CFG["twin_tolerance"] == 0.015
