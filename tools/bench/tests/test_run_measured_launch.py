"""
Unit tests for how tools/bench/run_measured.py records a command that could not launch.

Nothing was measured, so the status must not read VALID, in either mode. A command that
did run and exited non-zero stays VALID: that word judges the load, not the exit code.
The hardware probes are stubbed (no nvidia-smi, no PowerShell); the subprocess is real.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

BENCH_DIR = Path(__file__).resolve().parents[1]
if str(BENCH_DIR) not in sys.path:
    sys.path.insert(0, str(BENCH_DIR))

import run_measured  # noqa: E402

preflight = run_measured.preflight


class _QuietMonitor:
    duration_s = 0.0
    errors = []

    def __init__(self, *_args):
        pass

    def start(self):
        return self

    def stop(self):
        return []


@pytest.fixture(autouse=True)
def stub_probes(monkeypatch):
    monkeypatch.setattr(preflight, "load_machines", lambda: {})
    monkeypatch.setattr(preflight, "collect", lambda sampler=None: {})
    monkeypatch.setattr(preflight, "run_checks", lambda *a, **k: [])
    monkeypatch.setattr(preflight, "load_limit", lambda *a, **k: 10.0)
    monkeypatch.setattr(preflight, "markdown", lambda *a, **k: "")
    monkeypatch.setattr(preflight, "nvidia_state", lambda: None)
    monkeypatch.setattr(preflight, "LoadMonitor", _QuietMonitor)
    monkeypatch.setattr(preflight, "check_during", lambda *a: ("P5 load", "OK", "stub"))
    monkeypatch.setattr(preflight, "check_after_run", lambda *a: ("P6 thermal (after run)", "OK", "stub"))


def _run(tmp_path, command, *flags):
    return run_measured.main(["--record-dir", str(tmp_path), *flags, "--", *command])


def _record(tmp_path):
    return (json.loads((tmp_path / "measured_run.json").read_text(encoding="utf-8")),
            (tmp_path / "measured_run.md").read_text(encoding="utf-8"))


@pytest.mark.parametrize("flags", [(), ("--record-only",)])
def test_launch_failure_is_not_valid(tmp_path, capsys, flags):
    rc = _run(tmp_path, ["build/no_such_dir/no_such_tool.exe"], *flags)
    data, md = _record(tmp_path)
    assert rc == 3
    assert data["exit"] == 3
    assert "VALID" not in data["status"]
    assert data["status"].startswith("NOT MEASURED")
    assert data["command_exit"] is None
    assert data["launch_error"]
    assert "could NOT be launched" in md
    assert "VALID" not in md.splitlines()[0]
    assert (tmp_path / "measured_run.LAUNCH_FAILED").is_file()
    assert "VALID" not in capsys.readouterr().out.replace("INVALID", "")


def test_nonzero_exit_of_a_real_command_stays_valid(tmp_path):
    rc = _run(tmp_path, [sys.executable, "-c", "raise SystemExit(3)"])
    data, md = _record(tmp_path)
    assert rc == 3
    assert data["status"] == "VALID"
    assert data["command_exit"] == 3
    assert data["launch_error"] is None
    assert "command exit code 3" in md
    assert not (tmp_path / "measured_run.LAUNCH_FAILED").exists()


def test_stale_launch_marker_is_cleared(tmp_path):
    (tmp_path / "measured_run.LAUNCH_FAILED").write_text("old\n", encoding="utf-8")
    assert _run(tmp_path, [sys.executable, "-c", "pass"]) == 0
    assert not (tmp_path / "measured_run.LAUNCH_FAILED").exists()
