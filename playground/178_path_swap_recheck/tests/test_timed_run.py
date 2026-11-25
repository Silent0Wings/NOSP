"""Idea 178: every tool command has a timeout and a stall check. Sleeping child processes only; a few seconds."""
import sys
import time

import pytest

import conftest  # noqa: F401
import flow_common as fc
import timed_run

PY = sys.executable


def test_a_command_that_ends_returns_its_exit_code_and_its_log(tmp_path):
    log = tmp_path / "ok.log"
    code = timed_run.run([PY, "-c", "print('hello 178')"], log=log, timeout_s=60, stall_s=60, what="echo")
    assert code == 0 and "hello 178" in log.read_text(encoding="utf-8")


def test_an_allowed_non_zero_exit_code_is_returned_and_any_other_fails(tmp_path):
    cmd = [PY, "-c", "import sys; sys.exit(4)"]
    assert timed_run.run(cmd, log=tmp_path / "a.log", timeout_s=60, stall_s=60, what="exit 4", ok_codes=(0, 4)) == 4
    with pytest.raises(fc.StepFailed, match="exit 4"):
        timed_run.run(cmd, log=tmp_path / "b.log", timeout_s=60, stall_s=60, what="exit 4")


def test_the_timeout_stops_a_command_that_keeps_working(tmp_path):
    t0 = time.time()
    with pytest.raises(timed_run.TimedOut, match="timeout"):
        timed_run.run([PY, "-c", "while True: pass"], log=tmp_path / "t.log", timeout_s=2, stall_s=60, what="busy loop")
    assert time.time() - t0 < 20


def test_the_stall_check_stops_a_command_that_does_nothing(tmp_path):
    t0 = time.time()
    with pytest.raises(fc.StepFailed, match="stalled") as err:
        timed_run.run([PY, "-c", "import time; time.sleep(120)"], log=tmp_path / "s.log", timeout_s=60, stall_s=3,
                      what="sleeper")
    assert not isinstance(err.value, timed_run.TimedOut)
    assert time.time() - t0 < 25


def test_a_missing_program_and_no_time_left_are_step_failures(tmp_path):
    with pytest.raises(fc.StepFailed, match="cannot launch"):
        timed_run.run([str(tmp_path / "no_such_tool.exe")], log=tmp_path / "m.log", timeout_s=5, stall_s=5, what="missing")
    with pytest.raises(fc.StepFailed, match="no time left"):
        timed_run.run([PY, "-c", "pass"], log=tmp_path / "n.log", timeout_s=0, stall_s=5, what="late")


def test_stall_watch_counts_output_or_cpu_as_progress():
    w = timed_run.StallWatch(stall_s=10, now=0.0)
    assert not w.update(5.0, 0, 0.0)             # first CPU reading: no progress yet, still inside the window
    assert not w.update(9.0, 0, 0.1)             # 0.1 CPU s: not enough to count
    assert w.update(11.0, 0, 0.2)                # 11 s with neither output nor CPU: stalled
    w = timed_run.StallWatch(stall_s=10, now=0.0)
    w.update(1.0, 0, 0.0)
    assert not w.update(9.0, 0, 5.0)             # CPU moved: progress at 9 s
    assert not w.update(18.0, 0, 5.1)
    assert w.update(19.5, 0, 5.2)
    w = timed_run.StallWatch(stall_s=10, now=0.0)
    assert not w.update(9.0, 100, None)          # output grew; no CPU reading available
    assert not w.update(18.0, 100, None)
    assert w.update(19.5, 100, None)


def test_cpu_seconds_reads_this_process():
    import os
    value = timed_run.cpu_seconds(os.getpid())
    if sys.platform == "win32":
        assert value is not None and value >= 0.0
    else:
        assert value is None
