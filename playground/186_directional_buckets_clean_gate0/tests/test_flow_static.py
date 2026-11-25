"""Idea 186 static tests: text and config checks only. No build, no flow run, no tool run.
Run: tools/training/.venv/Scripts/python.exe -m pytest playground/186_directional_buckets_clean_gate0/tests -q"""
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # never write __pycache__ into idea 34's folder or this one

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]
SCRIPTS = IDEA / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(REPO / "playground" / "_shared"))

import run_flow as F  # noqa: E402  (declarations only; the stage bodies are not called)

CFG = json.loads((IDEA / "configs" / "gate.json").read_text(encoding="utf-8"))
FLOW = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
CPP = IDEA / "cpp"
COLLECT_H = (CPP / "src" / "x186_collect.hpp").read_text(encoding="utf-8")
TOOL = (CPP / "src" / "nosp_x186_dsb_gate0.cpp").read_text(encoding="utf-8")
ALL_TEXT = {p: p.read_text(encoding="utf-8", errors="replace") for p in IDEA.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".csv", ".nospdsb")}


def test_gate_sentence_of_idea_34_is_quoted():
    sentence = ("the direct-optimized buckets (E1) must improve the pooled mean ray composite on the P_E workloads "
                "of S01-S07 over static SAH by at least 5 %.")
    assert sentence in " ".join(F.GATE.split())
    assert F.GATE0_MIN_IMPROVEMENT == 0.05


def test_flow_decides_only_through_gate_spec():
    assert "ctx.decide_gate(" in FLOW
    assert not re.search(r"ctx\.decide\(", FLOW)
    assert not re.search(r"def\s+decide", FLOW)
    assert "GATE_SPEC.evaluate(" in FLOW


def test_quick_mode_ends_incomplete():
    assert 'if STATE["mode"] == "quick":' in FLOW
    assert "raise Incomplete(" in FLOW


def test_stages_run_through_pipeline_main():
    assert "PIPE.main()" in FLOW
    assert "PIPE = Pipeline(" in FLOW


def test_stage_names_and_timeouts_declared():
    names = re.findall(r'_stage\("([a-z0-9_]+)"', FLOW)
    assert names == ["build", "build_check", "self_check", "collect_gate_arm", "collect_reported_arms",
                     "gate0_summary"]
    for name in names:
        limits = CFG["stage_limits"][name]
        assert limits["estimate_s"] > 0
        assert limits["timeout_s"] >= 1.5 * limits["estimate_s"]


def test_self_check_limits_match_the_plan_revision():
    assert CFG["stage_limits"]["self_check"] == {"estimate_s": 900, "timeout_s": 2400}


def test_flow_stops_the_process_tree_at_timeout():
    assert "taskkill" in FLOW and '"/T"' in FLOW
    assert "subprocess.Popen" in FLOW


def test_resume_key_covers_the_cpp():
    assert "common=dict(cpp_sha256=cpp_hash())" in FLOW
    assert "SOURCE34_COMPILED" in FLOW and "include" in FLOW


def test_no_random_in_flow_or_report():
    for name in ("run_flow.py", "report.py"):
        text = (SCRIPTS / name).read_text(encoding="utf-8")
        assert "random" not in text


def test_batch_uses_nosp_py_with_B():
    bat = (IDEA / "run_all.bat").read_text(encoding="utf-8")
    assert '"%NOSP_PY%" -B' in bat


def test_pose_seeds_agree_with_the_tool():
    assert f"kSeedBuild = {CFG['poses']['B']['seed']}" in COLLECT_H
    assert f"kSeedSelect = {CFG['poses']['S']['seed']}" in COLLECT_H
    assert f"kSeedScore = {CFG['poses']['E']['seed']}" in COLLECT_H
    assert f"kDirsFull = {CFG['poses']['B']['directions']}" in COLLECT_H
    assert f"kGridFull = {CFG['poses']['B']['gridM']}" in COLLECT_H
    assert f"kDirsScore = {CFG['poses']['E']['directions']}" in COLLECT_H
    assert f"kGridScore = {CFG['poses']['E']['gridM']}" in COLLECT_H


def test_select_set_has_its_own_azimuth_offset():
    assert CFG["poses"]["S"]["azimuth_offset_deg"] != 0
    assert f"kAzimuthOffsetS = {float(CFG['poses']['S']['azimuth_offset_deg'])}f" in COLLECT_H
    assert "BuildFaceWorkloadsOffset(" in COLLECT_H


def test_cold_rules_as_declared():
    builder = (CPP / "src" / "x186_builder.hpp").read_text(encoding="utf-8")
    assert "kOldRule{1, false}" in builder
    assert "kCleanRule{64, true}" in builder
    assert "kRule16{16, true}" in builder


def test_only_arm_g_writes_a_gate_file():
    assert 'a.Has("gate-out") && arm != Arm::G' in TOOL
    assert '"--gate-out", str(gate)' in FLOW
    reported = FLOW[FLOW.index("def body_collect_reported_arms"):FLOW.index("def body_gate0_summary")]
    assert "--gate-out" not in reported


def test_idea34_sources_are_read_only_inputs():
    cmake = (CPP / "CMakeLists.txt").read_text(encoding="utf-8")
    assert "DirectionalTreeBuilder.cpp" not in cmake.split("set(X34_SOURCES")[1].split(")")[0]
    assert "playground/34_directional_scene_buckets" in cmake
    assert "add_subdirectory(" not in cmake


def test_word_agent_absent_everywhere():
    for path, text in ALL_TEXT.items():
        assert not re.search(r"\bagents?\b", text, re.IGNORECASE), path


def test_gate_spec_consistent_with_gate_text():
    assert CFG["gate_threshold"] == 0.05
    assert "pooled_improvement" in FLOW
    assert 'quantifier="every"' in FLOW
