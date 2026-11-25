"""Idea 178: run one tool command with a timeout and a stall check (every command of this flow goes through here).

The swap scheduler's `build` and `label` print nothing until they end, so "no new output" cannot be the stall
signal. A command is stalled when, for `stall_s` seconds, its log did not grow AND its process used no CPU time.
While a command runs, one heartbeat line is printed every `heartbeat_s` seconds (elapsed time, CPU seconds used
since the last line), so the run's own log always moves and an outer watcher can use "no new line" as its signal.

A timeout or a stall kills the command with its children and raises flow_common.StepFailed (verdict ERROR).
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
import flow_common as fc  # noqa: E402

POLL_S = 1.0


class TimedOut(fc.StepFailed):
    """The command passed its timeout and was stopped."""
CPU_PROGRESS_S = 0.5   # CPU seconds inside a stall window that count as "still working"


def cpu_seconds(pid: int) -> Optional[float]:
    """User + kernel CPU seconds of a process, or None when it cannot be read (the check then rests on the log)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes
    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel32.GetProcessTimes(wintypes.HANDLE(handle), *[ctypes.byref(t) for t in times]):
            return None
        ticks = sum((t.dwHighDateTime << 32) | t.dwLowDateTime for t in times[2:])
        return ticks / 1e7
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


def kill_tree(proc: subprocess.Popen) -> None:
    """Stop the command and every child it started."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


class StallWatch:
    """Decides "stalled" from two progress signals: log size and CPU seconds."""

    def __init__(self, stall_s: float, now: float):
        self.stall_s = float(stall_s)
        self.last_progress = now
        self.log_size = 0
        self.cpu = None  # type: Optional[float]

    def update(self, now: float, log_size: int, cpu: Optional[float]) -> bool:
        """Feed the current readings; True when the command is stalled."""
        moved = log_size > self.log_size
        if cpu is not None and (self.cpu is None or cpu - self.cpu >= CPU_PROGRESS_S):
            moved = moved or self.cpu is not None
            self.cpu = cpu
        self.log_size = max(self.log_size, log_size)
        if moved:
            self.last_progress = now
        return now - self.last_progress > self.stall_s


def run(cmd: Sequence, *, log: Path, timeout_s: float, stall_s: float, what: str,
        ok_codes: Sequence[int] = (0,), cwd: Optional[Path] = None, heartbeat_s: float = 60.0,
        clock: Callable[[], float] = time.time) -> int:
    """Run `cmd`, send its output to `log`, and return its exit code (one of `ok_codes`).
    StepFailed on any other exit code, on `timeout_s` seconds of wall time, or on a stall of `stall_s` seconds."""
    cmd = [str(c) for c in cmd]
    if not (timeout_s > 0 and stall_s > 0):
        raise fc.StepFailed(f"{what}: no time left for this command (timeout {timeout_s:.0f} s)")
    fc._record_binary(cmd[0])  # the binary ledger of verdict.json (integrity check)
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    print(f"  ({what}: timeout {timeout_s:.0f} s, stall check {stall_s:.0f} s)", flush=True)
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = clock()
    with log.open("wb") as sink:
        try:
            proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, stdout=sink, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL)
        except OSError as exc:
            raise fc.StepFailed(f"cannot launch {cmd[0]}: {exc}") from exc
        watch = StallWatch(stall_s, t0)
        beat_at, beat_cpu = t0 + heartbeat_s, cpu_seconds(proc.pid) or 0.0
        try:
            while proc.poll() is None:
                try:
                    proc.wait(timeout=POLL_S)   # returns at once when the command ends
                    break
                except subprocess.TimeoutExpired:
                    pass
                now = clock()
                cpu = cpu_seconds(proc.pid)
                size = log.stat().st_size if log.exists() else 0
                if now - t0 > timeout_s:
                    kill_tree(proc)
                    raise TimedOut(f"{what}: stopped after the {timeout_s:.0f} s timeout; log {log}")
                if proc.poll() is None and watch.update(now, size, cpu):
                    kill_tree(proc)
                    raise fc.StepFailed(f"{what}: stalled (no output and no CPU use for {stall_s:.0f} s); log {log}")
                if now >= beat_at:
                    used = (cpu - beat_cpu) if cpu is not None else float("nan")
                    print(f"  ... {what}: {(now - t0) / 60.0:.1f} min elapsed, {used:.0f} CPU s since the last line",
                          flush=True)
                    beat_at, beat_cpu = now + heartbeat_s, cpu if cpu is not None else beat_cpu
        finally:
            kill_tree(proc)
    text = log.read_text(encoding="utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-15:])
    if tail:
        print(tail, flush=True)
    print(f"  -> exit {proc.returncode} ({clock() - t0:.1f}s)", flush=True)
    if proc.returncode not in ok_codes:
        raise fc.StepFailed(f"{what}: command failed with exit {proc.returncode}: {' '.join(cmd)}")
    return int(proc.returncode)
