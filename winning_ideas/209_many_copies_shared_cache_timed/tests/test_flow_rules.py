"""Idea 209: text and arithmetic checks of the flow, the config and the gate. Nothing here runs the flow, the tool or the GPU;
the checks read files as text and evaluate the gate on toy rows."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
CONFIG = IDEA / "configs" / "many_copies_timed.json"
FLOW = SCRIPTS / "run_flow.py"
README = IDEA / "README.md"
BANNED = "a" + "gent"  # built from pieces so this file does not contain the word itself

CFG = json.loads(CONFIG.read_text(encoding="utf-8"))
FLOW_TEXT = FLOW.read_text(encoding="utf-8")


def test_gate_phrase_is_the_owner_text_and_is_in_the_gate_text():
    assert CFG["gate_quantifier_phrase"] == "for every scene size"
    assert "for every scene size" in CFG["gate"]


def test_gate_spec_quantifier_is_every_and_unit_is_scene_size():
    assert 'quantifier="every"' in FLOW_TEXT
    assert 'unit="scene size"' in FLOW_TEXT


def test_gate_rows_are_the_four_criteria_against_whole_and_live():
    for metric in ("whole_med", "whole_hi", "live_med", "live_hi"):
        assert f'Criterion("{metric}", "<", 1.0)' in FLOW_TEXT


def test_gate_arithmetic_on_toy_rows():
    # every size must pass: one failing size fails the whole rule (quantifier every); evaluated by plain comparisons here.
    rows = [{"unit": "S160", "whole_med": 0.8, "whole_hi": 0.9, "live_med": 0.95, "live_hi": 0.99},
            {"unit": "S640", "whole_med": 0.7, "whole_hi": 1.02, "live_med": 0.9, "live_hi": 0.95}]
    keys = ("whole_med", "whole_hi", "live_med", "live_hi")
    passes = {r["unit"]: all(r[k] < 1.0 for k in keys) for r in rows}
    assert passes == {"S160": True, "S640": False}
    assert not all(passes.values())


def test_quick_run_never_decides_and_raises_incomplete():
    body = FLOW_TEXT[FLOW_TEXT.index("def summary_stage"):FLOW_TEXT.index("PARAMS = Params")]
    assert 'ctx.mode == "quick"' in body
    assert "raise Incomplete" in body
    assert body.index('ctx.mode == "quick"') < body.index("decide_gate")


def test_no_direct_decide_call_and_no_function_named_decide():
    assert not re.search(r"ctx\.decide\(", FLOW_TEXT)
    assert not re.search(r"^def decide\b", FLOW_TEXT, re.M)
    assert "ctx.decide_gate(" in FLOW_TEXT


def test_random_draws_only_inside_split_or_train_functions():
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "timed_core.py", SCRIPTS / "retrain_core.py"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"default_rng\(|np\.random\.|random\.", text):
            head = text[:m.start()]
            defs = re.findall(r"^def (\w+)\(", head, re.M)
            assert defs and (defs[-1].startswith("split") or defs[-1].startswith("train")), (path.name, m.start())


def test_banned_word_absent_from_idea_files():
    for path in list(SCRIPTS.glob("*.py")) + [CONFIG, README, IDEA / "run_all.bat"] + list((IDEA / "cpp").rglob("*.*")):
        if path.is_file():
            assert BANNED not in path.read_text(encoding="utf-8", errors="ignore").lower(), path.name


def test_timeouts_are_at_least_twice_the_estimates():
    for stage, spec in CFG["stages"].items():
        assert spec["timeout_seconds"] >= 2 * 60 * spec["estimate_minutes"], stage
    for stage in re.findall(r'Stage\("(\w+)"', FLOW_TEXT):
        assert stage in CFG["stages"], stage


def test_every_config_key_the_flow_reads_exists():
    used = set(re.findall(r'CFG\["(\w+)"\]', FLOW_TEXT)) | set(re.findall(r'CFG\["(\w+)"\]\["(\w+)"\]', FLOW_TEXT) and [])
    for key in used:
        assert key in CFG, key
    for first, second in re.findall(r'CFG\["(\w+)"\]\["(\w+)"\]', FLOW_TEXT):
        assert second in CFG[first], (first, second)


def test_every_pin_is_empty_for_the_main_session_or_names_a_sha256():
    for rel, want in CFG["pins"].items():
        assert want == "" or re.fullmatch(r"[0-9a-f]{64}", want), rel
    assert CFG["tool_sha256"] == "" or re.fullmatch(r"[0-9a-f]{64}", CFG["tool_sha256"])


def test_scene_timing_arms_are_the_tool_names():
    tool_names = set(CFG["timed_arms_built"])
    assert {"draw_all", "draw_all_b", "obj_frustum", "shared", "per_copy", "shared_fixed2"} <= tool_names


def test_pyramid_arm_is_in_the_tool_and_the_flow_maps_it_to_live_hiz():
    tool = (IDEA / "cpp" / "src" / "nosp_x209_many_copies.cpp").read_text(encoding="utf-8")
    assert "obj_frustum_pyr" in tool
    assert "obj_frustum_pyr" in CFG["timed_arms_built"]
    assert '"obj_frustum_pyr": "live_hiz"' in FLOW_TEXT
    assert '"obj_frustum": "live_frustum"' in FLOW_TEXT
