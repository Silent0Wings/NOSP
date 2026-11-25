"""
Idea 177: the time limit and the stall check on every command. Tiny child processes, a few seconds in all.
These tests wait on wall-clock limits, so run this file on its own process, not in parallel with heavy work.

  tools/training/.venv/Scripts/python.exe -B -m pytest playground/177_axis_split_near_view_holdout/tests -p no:cacheprovider
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

IDEA = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IDEA / "scripts"))

import watched_run as W  # noqa: E402

PY = sys.executable


def test_a_good_command_returns_its_output_and_writes_the_log(tmp_path):
    got = W.run_watched([PY, "-c", "print('one'); print('two')"], log=tmp_path / "a.log", timeout_s=30, stall_s=30, quiet=True)
    assert got.returncode == 0 and got.stdout.split() == ["one", "two"]
    assert (tmp_path / "a.log").read_text(encoding="utf-8").split() == ["one", "two"]


def test_a_wrong_exit_code_is_a_failure_unless_it_is_accepted(tmp_path):
    with pytest.raises(W.RunFailed):
        W.run_watched([PY, "-c", "raise SystemExit(5)"], log=tmp_path / "b.log", timeout_s=30, stall_s=30, quiet=True)
    got = W.run_watched([PY, "-c", "raise SystemExit(5)"], log=tmp_path / "b.log", timeout_s=30, stall_s=30,
                        ok_codes=(0, 5), quiet=True)
    assert got.returncode == 5


def test_the_time_limit_stops_a_command_that_keeps_talking(tmp_path):
    code = "import time\nwhile True:\n    print('alive', flush=True)\n    time.sleep(0.1)\n"
    t0 = time.monotonic()
    with pytest.raises(W.RunStopped, match="time limit"):
        W.run_watched([PY, "-c", code], log=tmp_path / "c.log", timeout_s=1.5, stall_s=30, poll_s=0.1, quiet=True)
    assert time.monotonic() - t0 < 20
    assert "STOPPED" in (tmp_path / "c.log").read_text(encoding="utf-8")


def test_the_stall_check_stops_a_silent_command(tmp_path):
    t0 = time.monotonic()
    with pytest.raises(W.RunStopped, match="stalled"):
        W.run_watched([PY, "-c", "import time; print('start', flush=True); time.sleep(60)"], log=tmp_path / "d.log",
                      timeout_s=60, stall_s=1.5, poll_s=0.1, quiet=True)
    assert time.monotonic() - t0 < 20


def test_a_growing_watched_file_counts_as_a_sign_of_life(tmp_path):
    """A tool that prints nothing but keeps writing its output file has not stalled."""
    out = tmp_path / "data.bin"
    code = ("import sys, time\n"
            "for i in range(12):\n"
            "    open(sys.argv[1], 'ab').write(b'x' * 10)\n"
            "    time.sleep(0.25)\n")
    got = W.run_watched([PY, "-c", code, str(out)], log=tmp_path / "e.log", timeout_s=60, stall_s=1.5, poll_s=0.1,
                        watch=[out], quiet=True)
    assert got.returncode == 0 and out.stat().st_size == 120
    with pytest.raises(W.RunStopped, match="stalled"):  # the same silence without the watched file is a stall
        W.run_watched([PY, "-c", code, str(tmp_path / "other.bin")], log=tmp_path / "f.log", timeout_s=60, stall_s=1.5,
                      poll_s=0.1, quiet=True)


def test_a_missing_program_is_a_failure_not_a_crash(tmp_path):
    with pytest.raises(W.RunFailed, match="cannot launch"):
        W.run_watched([str(tmp_path / "no_such_tool.exe")], log=tmp_path / "g.log", timeout_s=5, stall_s=5, quiet=True)


def test_limits_must_be_positive(tmp_path):
    with pytest.raises(ValueError):
        W.run_watched([PY, "-c", "pass"], log=tmp_path / "h.log", timeout_s=0, stall_s=5, quiet=True)


def test_the_wrapper_returns_the_commands_code_and_124_on_a_stop(tmp_path):
    assert W.main(["30", "30", str(tmp_path / "w.log"), PY, "-c", "raise SystemExit(4)"]) == 4
    assert W.main(["1.5", "30", str(tmp_path / "w2.log"), PY, "-c", "import time; time.sleep(60)"]) == 124
    assert W.main(["1"]) == 2
