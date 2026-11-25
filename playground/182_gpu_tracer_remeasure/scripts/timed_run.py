"""Idea 182: run one command with a timeout and a stall check. Every command of the flow goes through here.

    run(cmd, log=..., timeout_s=..., stall_s=..., what=...)

  * timeout_s  wall-clock limit, about twice the command's estimate; the process tree is stopped when it passes.
  * stall_s    the longest silence allowed: the log did not grow for this long. The tool prints a progress line while it
               builds trees and after every ten views, so a silent tool is a stuck tool.
  * a heartbeat line every HEARTBEAT_S seconds says how long the command has run and how large its log is.

A timeout or a stall stops the command with its children and raises flow_common.StepFailed (verdict ERROR). Nothing
here reads the GPU (no nvidia-smi during a timed command). Standard library only.
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "_shared"))
import flow_common as fc  # type: ignore # noqa: E402

POLL_S = 1.0
HEARTBEAT_S = 60.0


class TimedOut(fc.StepFailed):
    """The command passed its timeout and was stopped."""


class Stalled(fc.StepFailed):
    """The command wrote nothing for the stall limit and was stopped."""


def stop_tree(proc: subprocess.Popen) -> None:
    """Stops the process and its children (only a process this module started)."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
    else:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        pass


class StallWatch:
    """Decides "stalled" from the log size: no growth for `stall_s` seconds."""

    def __init__(self, stall_s: float, now: float):
        self.stall_s = float(stall_s)
        self.last_size = -1
        self.last_progress = float(now)

    def update(self, size: int, now: float) -> bool:
        """Feed the current log size; True when the command is stalled."""
        if size != self.last_size:
            self.last_size = size
            self.last_progress = float(now)
        return now - self.last_progress > self.stall_s


def run(cmd: Sequence, *, log: Path, timeout_s: float, stall_s: float, what: str, ok_codes: Sequence[int] = (0,),
        cwd: Optional[Path] = None, clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep) -> int:
    """Runs `cmd` with its output in `log`. Returns the exit code (one of `ok_codes`). StepFailed on any other exit
    code, TimedOut after `timeout_s` seconds, Stalled after `stall_s` seconds without a new log byte."""
    cmd = [str(c) for c in cmd]
    if not (timeout_s > 0 and stall_s > 0):
        raise fc.StepFailed(f"{what}: no time left for this command (timeout {timeout_s:.0f} s)")
    fc._record_binary(cmd[0])
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in cmd), flush=True)
    print(f"  ({what}: timeout {timeout_s:.0f} s, stall check {stall_s:.0f} s)", flush=True)
    t0 = clock()
    with open(log, "wb") as out:
        try:
            proc = subprocess.Popen(cmd, cwd=str(cwd) if cwd else None, stdout=out, stderr=subprocess.STDOUT)
        except OSError as exc:
            raise fc.StepFailed(f"{what}: cannot launch {cmd[0]}: {exc}") from exc
        watch = StallWatch(stall_s, t0)
        beat = t0
        try:
            while proc.poll() is None:
                sleep(POLL_S)
                now = clock()
                size = log.stat().st_size if log.exists() else 0
                if now - t0 > timeout_s:
                    stop_tree(proc)
                    raise TimedOut(f"{what}: stopped after the {timeout_s:.0f} s timeout; log {log}")
                if watch.update(size, now):
                    stop_tree(proc)
                    raise Stalled(f"{what}: stalled (no output for {stall_s:.0f} s); log {log}")
                if now - beat >= HEARTBEAT_S:
                    beat = now
                    print(f"  ... {what}: {now - t0:.0f} s of {timeout_s:.0f} s, log {size} bytes", flush=True)
        finally:
            stop_tree(proc)
    text = log.read_text(encoding="utf-8", errors="replace")
    tail = "\n".join(text.strip().splitlines()[-8:])
    if tail:
        print(tail, flush=True)
    print(f"  -> exit {proc.returncode} ({clock() - t0:.1f}s)", flush=True)
    if proc.returncode not in ok_codes:
        raise fc.StepFailed(f"{what}: exit {proc.returncode}; log {log}")
    return int(proc.returncode)
