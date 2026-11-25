"""Idea 191: static checks of the Turbo re-time (the text of run_flow.py, make_commands.py and run_all.bat; nothing is run).
They pin: the batch calls the venv interpreter with -B, the flow checks the power plan before and after the timing, no
training import, no write under winning_ideas/, no tool build, no battery switch, and the generator writes one file."""
from __future__ import annotations

from pathlib import Path

IDEA = Path(__file__).resolve().parents[1]
FLOW = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
MAKE = (IDEA / "scripts" / "make_commands.py").read_text(encoding="utf-8")
BAT = (IDEA / "run_all.bat").read_text(encoding="utf-8")


def test_batch_uses_the_venv_interpreter_with_b():
    assert '"%NOSP_PY%" -B' in BAT


def test_power_guard_is_called_twice():
    assert FLOW.count("power_guard.check(") == 2
    assert FLOW.index("guard = power_guard.check(mode)") < FLOW.index("    try:\n        _import_stack()\n")


def test_flow_never_imports_training():
    assert "import torch" not in FLOW
    assert "import torch" not in MAKE


def test_no_write_under_winning_ideas():
    for line in (FLOW + MAKE).splitlines():
        if "write" in line:
            assert "winning_ideas" not in line, line


def test_no_tool_build_and_no_battery_switch():
    assert "cmake" not in FLOW.lower()
    assert "build_tool" not in FLOW
    assert "build_stage(" not in FLOW
    assert "--allow-battery" not in FLOW
    assert "--allow-battery" not in BAT
    assert "--allow-battery" not in MAKE


def test_make_commands_writes_one_file_only():
    assert MAKE.count("write_text(") == 1
    assert "OUT_FILE.write_text" in MAKE
    assert "'wb'" not in MAKE and '"wb"' not in MAKE and "'w'" not in MAKE and '"w"' not in MAKE
