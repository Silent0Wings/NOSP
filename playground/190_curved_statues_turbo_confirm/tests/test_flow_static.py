"""Idea 190: static checks of the Turbo re-time (the text of run_flow.py and run_all.bat, and gate.yaml; nothing is run).
They pin: the batch calls the venv interpreter with -B and no FLOW_PY, the flow checks the power plan, no training
import, no write under winning_ideas/, and the confirmed gate's numbers."""
from __future__ import annotations

from pathlib import Path

import yaml

IDEA = Path(__file__).resolve().parents[1]
SRC = (IDEA / "scripts" / "run_flow.py").read_text(encoding="utf-8")
BAT = (IDEA / "run_all.bat").read_text(encoding="utf-8")
GATE = yaml.safe_load((IDEA / "configs" / "gate.yaml").read_text(encoding="utf-8"))


def test_batch_uses_the_venv_interpreter_and_no_flow_py():
    assert '"%NOSP_PY%" -B' in BAT
    assert "FLOW_PY" not in BAT


def test_flow_checks_the_power_plan():
    assert "power_guard" in SRC
    assert "power_guard.check(mode)" in SRC


def test_flow_never_imports_training():
    assert "import torch" not in SRC
    assert "field_train_gpu" not in SRC


def test_no_line_writes_under_winning_ideas():
    for line in SRC.splitlines():
        assert not ("write_text" in line and "winning_ideas" in line), line


def test_gate_is_the_confirmed_option_a_for_turbo():
    assert GATE["status"] == "CONFIRMED"
    assert GATE["at_least"] == 4
    assert GATE["of"] == 5
    assert GATE["power_plan_required"] == "Turbo"
    assert GATE["renderer_required"] == "RTX 3080"
