"""timed_lock.py: create, release on error, stale detection, the CLI exit codes. No GPU, no run; real pids only."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import timed_lock as TL


def dead_pid() -> int:
    """The pid of a process that has exited (its pid is not alive now)."""
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def write_lock(path: Path, pid: int, idea: str = "900_x", mode: str = "full") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"idea": idea, "mode": mode, "pid": pid, "start": "2026-11-18T10:00:00"}),
                    encoding="utf-8")


@pytest.fixture
def lock(tmp_path):
    return tmp_path / "state" / "TIMED_RUN.lock"


def test_pid_alive_for_self_and_dead_child():
    assert TL.pid_alive(os.getpid()) is True
    assert TL.pid_alive(dead_pid()) is False
    assert TL.pid_alive(0) is False


def test_create_then_release(lock):
    assert TL.state(lock) == ("free", None)
    rec, stale = TL.acquire("900_x", "full", lock)
    assert stale is None
    info = json.loads(lock.read_text(encoding="utf-8"))
    assert info["idea"] == "900_x" and info["mode"] == "full" and info["pid"] == os.getpid()
    assert info["start"] and info == rec
    assert TL.state(lock)[0] == "live"
    assert TL.release(lock) is True
    assert not lock.exists()
    assert TL.release(lock) is False            # nothing to release any more


def test_live_lock_refuses_a_second_start(lock):
    TL.acquire("900_x", "quick", lock)
    with pytest.raises(TL.LockHeld) as e:
        TL.acquire("901_y", "full", lock)
    assert e.value.info["idea"] == "900_x" and e.value.info["mode"] == "quick"


def test_window_released_on_exception(lock):
    with pytest.raises(RuntimeError):
        with TL.timed_window("900_x", "full", lock):
            assert lock.exists()
            raise RuntimeError("the measured command broke")
    assert not lock.exists()


def test_window_released_on_normal_end(lock):
    with TL.timed_window("900_x", "quick", lock):
        assert TL.state(lock)[0] == "live"
    assert not lock.exists()


def test_stale_lock_is_reported_and_ignored(lock):
    write_lock(lock, dead_pid())
    assert TL.state(lock)[0] == "stale"
    rec, stale = TL.acquire("901_y", "full", lock)
    assert stale is not None and stale["idea"] == "900_x"
    assert json.loads(lock.read_text(encoding="utf-8"))["idea"] == "901_y"


def test_unreadable_lock_counts_as_stale(lock):
    lock.parent.mkdir(parents=True)
    lock.write_text("{not json", encoding="utf-8")
    assert TL.state(lock)[0] == "stale"
    TL.acquire("901_y", "full", lock)
    assert TL.state(lock)[0] == "live"


def test_release_leaves_another_runs_lock_alone(lock):
    write_lock(lock, pid=os.getpid() + 1000000)
    assert TL.release(lock) is False
    assert lock.exists()


def test_cli_free_prints_no_timed_run(lock, capsys):
    assert TL.main(["--check", "--path", str(lock)]) == 0
    assert capsys.readouterr().out.strip() == "no timed run"


def test_cli_live_exits_3_with_content(lock, capsys):
    TL.acquire("900_x", "full", lock)
    assert TL.main(["--check", "--path", str(lock)]) == 3
    out = capsys.readouterr().out
    assert "timed run in progress" in out and '"idea": "900_x"' in out


def test_cli_stale_exits_0_and_says_so(lock, capsys):
    write_lock(lock, dead_pid())
    assert TL.main(["--check", "--path", str(lock)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("no timed run") and "stale" in out


def test_cli_wait_times_out_on_a_live_lock(lock, capsys):
    TL.acquire("900_x", "full", lock)
    assert TL.main(["--wait", "0", "--path", str(lock)]) == 3
    assert "timed run in progress" in capsys.readouterr().out


def test_cli_wait_returns_when_free(lock, capsys):
    assert TL.main(["--wait", "5", "--path", str(lock)]) == 0


def test_cli_needs_an_option(lock):
    with pytest.raises(SystemExit):
        TL.main(["--path", str(lock)])


def test_real_script_exit_codes(tmp_path):
    lock = tmp_path / "TIMED_RUN.lock"
    script = str(Path(TL.__file__))
    free = subprocess.run([sys.executable, script, "--check", "--path", str(lock)], capture_output=True, text=True)
    assert free.returncode == 0 and "no timed run" in free.stdout
    TL.acquire("900_x", "full", lock)
    held = subprocess.run([sys.executable, script, "--check", "--path", str(lock)], capture_output=True, text=True)
    assert held.returncode == 3 and "900_x" in held.stdout
