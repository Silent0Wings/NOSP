"""Static rules of idea 229, read from the folder's own files (no run, no import of the flow): no random numbers in any
script, no script writes outside its stage or run folder, the flow never calls a refill or training mode of the tool,
and the launcher has its stub branch. This file is never searched (it lives in tests/, not in scripts/).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
SCRIPTS = IDEA / "scripts"
THIS_FILE = Path(__file__).resolve()
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

RUN_FLOW = (SCRIPTS / "run_flow.py").read_text(encoding="utf-8")
RUN_ALL = (IDEA / "run_all.bat").read_text(encoding="utf-8", errors="replace")
SCRIPT_FILES = sorted(p for p in SCRIPTS.glob("*.py") if p.resolve() != THIS_FILE)

RANDOM_IMPORT = re.compile(r"^\s*(import\s+random\b|from\s+random\b)", re.M)
# A call that writes a file or a folder. open() counts only with a write mode (w, a, x).
WRITE_CALL = re.compile(r"\.write_text\(|\.write_bytes\(|\.mkdir\(|\bopen\([^)]*,\s*[\"'][wax]|\.unlink\(|"
                        r"\bshutil\.|\bos\.remove\(")
# The tool modes this flow may call: self-checks (read-only), the timed scene mode. No refill, no training.
TOOL_MODES_ALLOWED = {"selfcheck", "shadow_selfcheck", "scene_mixed_selfcheck", "shadow_pixels_selfcheck",
                      "fill_selfcheck", "scene"}
REFILL_OR_TRAIN_MODES = {"fill_table", "fill", "train", "train_table", "refill"}


def test_no_script_imports_the_random_module():
    for path in SCRIPT_FILES:
        text = path.read_text(encoding="utf-8")
        assert RANDOM_IMPORT.search(text) is None, path.name


def test_no_script_uses_numpy_random():
    for path in SCRIPT_FILES:
        text = path.read_text(encoding="utf-8")
        assert "np.random" not in text and "numpy.random" not in text, path.name


def test_the_flow_writes_only_under_its_stage_or_run_folder():
    stage_names = set(re.findall(r"^\s*(\w+)\s*=\s*ctx\.stage_dir\b", RUN_FLOW, re.M))
    assert {"log_dir", "run_dir", "report"} <= stage_names
    bad = []
    for n, line in enumerate(RUN_FLOW.splitlines(), 1):
        if not WRITE_CALL.search(line):
            continue
        anchored = any(tok in line for tok in ("ctx.stage_dir", "ctx.root", "QUICK_RATES"))
        named = any(re.search(rf"\b{re.escape(name)}\.(write_text|write_bytes|mkdir)\(", line) for name in stage_names)
        if not (anchored or named):
            bad.append(f"line {n}: {line.strip()}")
    assert bad == []


def test_the_quick_rates_file_stays_in_this_ideas_output_folder():
    line = next(ln for ln in RUN_FLOW.splitlines() if ln.lstrip().startswith("QUICK_RATES ="))
    assert '"_output"' in line and "IDEA.name" in line


def test_every_log_of_the_flow_is_under_a_stage_or_log_folder():
    for n, line in enumerate(RUN_FLOW.splitlines(), 1):
        if re.search(r"\blog=", line):
            assert "ctx.stage_dir" in line or "log_dir" in line, f"line {n}: {line.strip()}"


def test_the_tool_outputs_of_the_timing_stage_go_to_the_run_folder():
    assert re.search(r"^\s*run_dir\s*=\s*ctx\.stage_dir\s*/", RUN_FLOW, re.M)
    assert re.search(r"^\s*out\s*=\s*run_dir\s*/", RUN_FLOW, re.M)
    assert re.search(r"^\s*stats\s*=\s*run_dir\s*/", RUN_FLOW, re.M)


def test_the_summary_writes_its_arms_and_breakdown_into_the_run_folder_only():
    assert "RA.write_reported_arms(ctx.root," in RUN_FLOW
    assert "BD.write_breakdown(ctx.root," in RUN_FLOW


def test_flow_math_and_seeded_write_nothing():
    for name in ("flow_math.py", "seeded.py"):
        text = (SCRIPTS / name).read_text(encoding="utf-8")
        assert WRITE_CALL.search(text) is None, name


def test_scene_layout_writes_only_inside_write_layout_and_the_flow_never_calls_it():
    text = (SCRIPTS / "scene_layout.py").read_text(encoding="utf-8")
    start = text.index("def write_layout(")
    end = text.index("\ndef ", start + 1)
    outside = [ln for ln in (text[:start] + text[end:]).splitlines() if WRITE_CALL.search(ln)]
    assert outside == []
    assert "write_layout" not in RUN_FLOW


def test_the_flow_never_refills_a_sun_table():
    # Idea 169's flow refilled its tables with the tool mode fill_table. This flow reads the nine tables and pins them.
    assert "fill_table" not in RUN_FLOW
    assert "tables_dir" in RUN_FLOW and "never refills" in RUN_FLOW


def test_the_tool_modes_the_flow_calls_are_checks_and_the_timed_scene_mode():
    # fill_selfcheck is a check of the stored tables (reported only), not a refill.
    modes = set(re.findall(r"--mode\",\s*\"([a-z_]+)\"", RUN_FLOW))
    assert {"selfcheck", "scene"} <= modes
    assert modes <= TOOL_MODES_ALLOWED
    assert not modes & REFILL_OR_TRAIN_MODES


def test_the_flow_refuses_cpu_training():
    assert "NOSP_ALLOW_CPU_TRAIN" in RUN_FLOW and "refused" in RUN_FLOW


def test_the_launcher_has_a_stub_branch():
    assert re.search(r"^:stub\s*$", RUN_ALL, re.M)
    assert "goto :stub" in RUN_ALL
    assert "stub_verdict.py" in RUN_ALL


def test_the_launcher_runs_the_integrity_check_before_the_flow():
    assert "check_integrity.bat" in RUN_ALL
    assert RUN_ALL.index("check_integrity.bat") < RUN_ALL.index("run_flow.py")
