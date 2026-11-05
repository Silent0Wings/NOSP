"""The report's conclusion follows the verdict: only a PASS may claim generalization."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import run_flow  # noqa: E402


def test_pass_confirms():
    text = run_flow.conclusion_text("PASS", 0.31)
    assert "confirming cross-mesh generalization" in text
    assert "0.3100" in text


@pytest.mark.parametrize("verdict", ["FAIL", "INCOMPLETE"])
def test_other_verdicts_do_not_confirm(verdict):
    text = run_flow.conclusion_text(verdict, -13.7643)
    assert "confirming" not in text
    assert "not confirmed" in text
    assert verdict in text
    assert "-13.7643" in text
