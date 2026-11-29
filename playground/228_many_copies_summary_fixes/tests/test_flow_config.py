"""Idea 228 - the config and the flow's declarations, read as JSON and as source text (the flow is neither run nor imported)."""
import json
import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
CFG = json.loads((IDEA / "configs" / "summary_fixes.json").read_text(encoding="utf-8"))
FLOW = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
STAGE_NAMES = ("source", "rescore", "consistency", "summary")
sys.path.insert(0, str(IDEA / "scripts"))
import fixes_core as CORE  # noqa: E402


def test_every_top_level_key_the_flow_reads_exists():
    read = set(re.findall(r'CFG\["(\w+)"\]', FLOW))
    assert read, "the flow reads no config key"
    assert sorted(k for k in read if k not in CFG) == []


def test_every_settings_key_the_flow_reads_exists():
    read = set(re.findall(r'\bS\["(\w+)"\]', FLOW))
    assert "consistency_tolerance" in read
    assert all(k in CFG["settings"] for k in read)


def test_nested_keys_and_per_size_entries_the_flow_reads_exist():
    assert {"sizes", "paths"} <= set(CFG["quick"])
    assert {"defect_2", "defect_3"} <= set(CFG["closed_elsewhere"])
    for size in CFG["sizes"]:
        assert size in CFG["holes"] and size in CFG["printed_by_209"]


def test_stage_names_match_the_stage_limits_and_the_flow():
    assert tuple(re.findall(r'_stage\("(\w+)"', FLOW)) == STAGE_NAMES
    assert tuple(CFG["stage_limits"]) == STAGE_NAMES
    for name in STAGE_NAMES:
        assert {"estimate_min", "timeout_s"} <= set(CFG["stage_limits"][name])


def test_stage_limits_are_twice_their_estimates():
    assert CORE.stage_limit_problems(CFG["stage_limits"]) == []


def test_quantifier_phrase_is_short_names_the_unit_and_has_no_one_of():
    phrase = CFG["gate_quantifier_phrase"]
    assert len(phrase.split()) <= 6 and len(phrase) <= 40
    assert "scene size" in phrase
    assert "one of" not in phrase.lower()
    assert 'unit="scene size"' in FLOW


def test_gate_text_says_a_pass_is_not_a_win():
    gate = CFG["gate_text"]
    assert "not a win" in gate.lower()
    assert "PASS means only" in gate
    assert "Not a win" in FLOW


def test_gate_criteria_match_the_row_key_the_flow_writes():
    assert CFG["gate_criteria"] == ["reproduces_record"]
    assert '"reproduces_record"' in FLOW


def test_sizes_and_quick_set():
    assert len(CFG["sizes"]) == 2 == len(set(CFG["sizes"]))
    assert set(CFG["quick"]["sizes"]) <= set(CFG["sizes"])
    assert isinstance(CFG["quick"]["paths"], int) and CFG["quick"]["paths"] >= 1


def test_settings_tolerance_gated_arm_and_bases_match_the_rules():
    s = CFG["settings"]
    assert s["consistency_tolerance"] == 0.0001
    assert s["gated_arm"] == "shared" == CORE.GATED_ARM
    assert tuple(s["win_bases"]) == CORE.WIN_BASES and tuple(s["ratio_bases"]) == CORE.RATIO_BASES


def test_pin_keys_exist_as_the_flow_expects():
    assert isinstance(CFG["pins"], dict) and isinstance(CFG["raw_pins"], dict)
    for key in (CFG["state"], CFG["record_summary"], *CFG["holes"].values()):
        assert key in CFG["pins"], key
    assert all(k.startswith("playground/") for k in CFG["pins"])
    assert all(k.startswith(CFG["source_root"] + "/") for k in CFG["raw_pins"])
    assert all(isinstance(v, str) for v in CFG["pins"].values())
    assert set(CORE.empty_pins(CFG["pins"])) <= set(CFG["pins"])


def test_printed_by_209_has_the_live_count_line_for_each_size():
    for size in CFG["sizes"]:
        assert "live_frustum" in CFG["printed_by_209"][size]


def test_closed_elsewhere_names_defects_2_and_3():
    assert "winners/213" in CFG["closed_elsewhere"]["defect_2"]
    assert "winners/211" in CFG["closed_elsewhere"]["defect_3"]


def test_the_flow_is_untimed():
    assert "timed_stages=[]" in FLOW
