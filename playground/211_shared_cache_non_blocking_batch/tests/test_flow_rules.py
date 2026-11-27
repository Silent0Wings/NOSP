"""Idea 211: text checks of the flow, the config and the gate block. Nothing here runs the flow, the tool or the GPU; the
checks read files as text, and the pure rules are tested in test_batch_rules.py."""
from __future__ import annotations

import json
import re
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


def test_proposed_gate_block_is_marked_and_names_the_owner_step():
    assert "PROPOSED GATE - owner confirms by multiple choice before the full run" in FLOW_TEXT
    assert FLOW_TEXT.index("PROPOSED GATE") < FLOW_TEXT.index("GATE_SPEC = GateSpec(")


def test_gate_baselines_are_shared_live_and_tables_168_in_flow_and_config():
    assert CFG["baselines_gated"] == ["shared", "live", "tables_168"]
    assert '"baselines": ["shared", "live", "tables_168"]' in FLOW_TEXT
    assert 'criteria=tuple(Criterion(m, "<", float(PROPOSED_GATE["limit"])) for m in B.gate_metric_names(GATE_BASES))' in FLOW_TEXT
    assert '"limit": 1.0' in FLOW_TEXT
    assert CFG["gated_arm"] == "shared_batch"
    assert '"gated_arm": "shared_batch"' in FLOW_TEXT


def test_gate_row_helper_is_used_and_no_decide_call_is_in_the_flow():
    assert "B.gate_rows(SIZES, ratio, GATE_BASES)" in FLOW_TEXT
    assert "GATE_SPEC.evaluate(rows, expected=len(SIZES))" in FLOW_TEXT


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
    for path in (SCRIPTS / "run_flow.py", SCRIPTS / "timed_core.py", SCRIPTS / "batch_core.py"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"default_rng\(|np\.random\.|random\.", text):
            head = text[:m.start()]
            defs = re.findall(r"^def (\w+)\(", head, re.M)
            assert defs and (defs[-1].startswith("split") or defs[-1].startswith("train")), (path.name, m.start())


def test_banned_word_absent_from_idea_files():
    files = list(SCRIPTS.glob("*.py")) + [CONFIG, README, IDEA / "run_all.bat"] + list(IDEA.glob("tests/*.py"))
    files += [p for p in (IDEA / "cpp").rglob("*.*") if p.is_file()]
    for path in files:
        assert BANNED not in path.read_text(encoding="utf-8", errors="ignore").lower(), path.name


def test_stage_names_and_timeouts_are_at_least_twice_the_estimates():
    for stage, spec in CFG["stages"].items():
        assert spec["timeout_seconds"] >= 2 * 60 * spec["estimate_minutes"], stage
    names = re.findall(r'Stage\("(\w+)"', FLOW_TEXT)
    assert names == ["source", "tool", "parity", "timing", "score", "summary"]
    for stage in names:
        assert stage in CFG["stages"], stage
    assert set(CFG["stages"]) == set(names)


def test_source_stage_refuses_empty_pins_and_lists_them():
    body = FLOW_TEXT[FLOW_TEXT.index("def source_stage"):FLOW_TEXT.index("def tool_stage")]
    assert "_unpinned()" in body and "raise Incomplete" in body and "pin(s) empty" in body
    assert 'SRC_PINS: Dict[str, str] = {name: str(_SRC_PIN_VALUES.get(name, "")) for name in source_pin_names()}' in FLOW_TEXT
    assert "retrain" not in body and "export" not in body


def test_every_config_key_the_flow_reads_exists():
    used = set(re.findall(r'CFG\["(\w+)"\]', FLOW_TEXT))
    for key in used:
        assert key in CFG, key
    for first, second in re.findall(r'CFG\["(\w+)"\]\["(\w+)"\]', FLOW_TEXT):
        assert second in CFG[first], (first, second)


def test_every_pin_is_empty_for_the_main_session_or_names_a_sha256():
    for rel, want in CFG["pins"].items():
        assert want == "" or re.fullmatch(r"[0-9a-f]{64}", want), rel
    assert CFG["tool_sha256"] == "" or re.fullmatch(r"[0-9a-f]{64}", CFG["tool_sha256"])


def test_idea_209_outputs_are_pinned_empty_in_the_flow_and_read_only():
    assert "playground/_output/209_many_copies_shared_cache_timed/full" in FLOW_TEXT
    assert not re.search(r"\bos\.(remove|unlink|rmdir)\b|\.unlink\(|shutil\.rmtree", FLOW_TEXT)
    assert "write_bytes" not in FLOW_TEXT.split("def source_stage", 1)[1].split("def tool_stage", 1)[0]


def test_timed_arms_are_the_tool_names_and_the_batch_arms_are_timed():
    expect = {"draw_all", "draw_all_b", "obj_frustum", "obj_frustum_b", "obj_frustum_pyr", "shared", "per_copy",
              "tables_168", "shared_batch", "shared_async", "shared_b4", "shared_batch_b4"}
    assert set(CFG["timed_arms_built"]) == expect
    assert "shared_fixed2" not in CFG["timed_arms_built"] and "shared_old_net" not in CFG["timed_arms_built"]


def test_tool_path_and_names_are_idea_211_not_209():
    assert CFG["tool"] == "build-variants/x211/bin/nosp_x211_many_copies.exe"
    assert "nosp_x211_many_copies" in CFG["tool_source"]
    assert "x209" not in json.dumps(CFG["tool"]) and "x209" not in CFG["tool_source"]
    assert "nosp_x209" not in FLOW_TEXT and "x209" not in FLOW_TEXT.replace("209_many_copies", "")


def test_pyramid_and_frustum_arms_map_to_the_live_names():
    assert '"obj_frustum_pyr": "live_hiz"' in FLOW_TEXT
    assert '"obj_frustum": "live_frustum"' in FLOW_TEXT


def test_self_checks_both_run_and_must_print_failures_zero():
    assert '"batch_selfcheck"' in FLOW_TEXT and '"shared_selfcheck"' in FLOW_TEXT
    assert '"BATCH_CHECK"' in FLOW_TEXT and '"SHARED_CHECK"' in FLOW_TEXT
    assert "B.selfcheck_passed(" in FLOW_TEXT


def test_parity_stage_runs_the_batch_rule_and_the_shared_replay():
    body = FLOW_TEXT[FLOW_TEXT.index("def parity_stage"):FLOW_TEXT.index("def timing_stage")]
    assert "--parity-out" in body and "--parity-frames" in body
    assert "B.parity_verdict(" in body and "TC.timed_replay(" in body
    assert "shared,shared_batch,shared_async" in FLOW_TEXT


def test_wins_are_counted_from_the_raw_rows_not_the_old_summary_line():
    assert "B.compare_paths(raw, GATED" in FLOW_TEXT
    assert 'wins["live"] = B.compare_paths(raw, GATED, dict(live_pick))' in FLOW_TEXT
    assert "live_frustum {wins" not in FLOW_TEXT


def test_no_retrain_or_scene_build_stage_is_left_in_the_stage_list():
    stages = FLOW_TEXT[FLOW_TEXT.index("STAGES = ["):FLOW_TEXT.index("TIMED_STAGES")]
    assert "retrain" not in stages and "scenes" not in stages and "export" not in stages
    assert "PIPE = Pipeline(" in FLOW_TEXT
