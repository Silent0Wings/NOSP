#!/usr/bin/env python3
"""The timed-run lock: says whether a measured window (a timed run) is running right now.

The run queue (lanes.py) creates tools/runq/state/TIMED_RUN.lock when a measured window starts and removes it when
the window ends, also on an error (try / finally). The main session and its workers call --check before a commit, a
worker launch or a file change, so nothing changes while a timed run is timing.

  python tools/runq/timed_lock.py --check              exit 0 "no timed run" when free; exit 3 with the lock's
                                                       content when a live run holds it
  python tools/runq/timed_lock.py --wait SECONDS       waits (polling every 5 s) until free: exit 0; exit 3 on timeout
  --path FILE                                          another lock file (tests)

The lock is a JSON object: {"idea", "mode", "pid", "start"}. A lock whose pid is not alive is STALE: it is reported
as "stale" and ignored (acquire replaces it). An unreadable lock counts as stale too (no pid can be checked).
Pids are checked on Windows with OpenProcess + GetExitCodeProcess (os.kill(pid, 0) would terminate the process there).
Known gap: a pid the system has reused for another live process looks alive.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional, Tuple

HERE = Path(__file__).resolve().parent
LOCK = HERE / "state" / "TIMED_RUN.lock"

STILL_ACTIVE = 259
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
ERROR_ACCESS_DENIED = 5


class LockHeld(RuntimeError):
    """A live timed run holds the lock; info is its content."""

    def __init__(self, info: Optional[dict]):
        self.info = info or {}
        super().__init__(f"timed run lock held by {json.dumps(self.info, sort_keys=True)}")


def pid_alive(pid: int) -> bool:
    """True while the process with this pid runs (on Windows: GetExitCodeProcess reports STILL_ACTIVE)."""
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        handle = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            # access denied means the process exists (someone else's); any other failure means no such pid
            return ctypes.get_last_error() == ERROR_ACCESS_DENIED
        try:
            code = wintypes.DWORD()
            if not k32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == STILL_ACTIVE
        finally:
            k32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def read(path: Path = LOCK) -> Optional[dict]:
    """The lock's content; None when there is no lock; {"unreadable": True} when it cannot be parsed."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return {"unreadable": True}
    try:
        data = json.loads(text)
    except ValueError:
        return {"unreadable": True}
    return data if isinstance(data, dict) else {"unreadable": True}


def state(path: Path = LOCK) -> Tuple[str, Optional[dict]]:
    """("free", None) | ("live", content) | ("stale", content)."""
    info = read(path)
    if info is None:
        return "free", None
    try:
        pid = int(info.get("pid"))
    except (TypeError, ValueError):
        return "stale", info
    return ("live" if pid_alive(pid) else "stale"), info


def acquire(idea: str, mode: str, path: Path = LOCK, pid: Optional[int] = None,
            now: Optional[float] = None) -> Tuple[dict, Optional[dict]]:
    """Creates the lock for this window. Returns (our content, the stale lock it replaced or None). A live lock
    raises LockHeld; creation is exclusive (O_EXCL), so two starters cannot both win."""
    st, info = state(path)
    if st == "live":
        raise LockHeld(info)
    stale = info if st == "stale" else None
    if stale is not None:
        path.unlink(missing_ok=True)
    rec = {"idea": idea, "mode": mode, "pid": pid if pid is not None else os.getpid(),
           "start": dt.datetime.fromtimestamp(now if now is not None else time.time()).isoformat(timespec="seconds")}
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise LockHeld(read(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(rec, indent=1) + "\n")
    return rec, stale


def release(path: Path = LOCK, pid: Optional[int] = None) -> bool:
    """Removes the lock when it is ours (same pid). Returns True when a lock was removed."""
    info = read(path)
    if info is None:
        return False
    if info.get("pid") != (pid if pid is not None else os.getpid()):
        return False
    path.unlink(missing_ok=True)
    return True


@contextmanager
def timed_window(idea: str, mode: str, path: Path = LOCK, now: Optional[float] = None) -> Iterator[dict]:
    """The lock for the duration of a measured window; released on every exit, errors included."""
    rec, _ = acquire(idea, mode, path, now=now)
    try:
        yield rec
    finally:
        release(path, rec["pid"])


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="report whether a timed run holds the lock (no waiting)")
    ap.add_argument("--wait", type=float, metavar="SECONDS", help="wait until the lock is free, at most SECONDS")
    ap.add_argument("--path", type=Path, default=LOCK, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    if not a.check and a.wait is None:
        ap.error("give --check or --wait SECONDS")
    deadline = time.time() + (a.wait or 0.0)
    while True:
        st, info = state(a.path)
        if st == "free":
            print("no timed run")
            return 0
        if st == "stale":
            print(f"no timed run (stale lock ignored: pid {info.get('pid')} is not alive: {json.dumps(info, sort_keys=True)})")
            return 0
        if time.time() >= deadline:
            print(f"timed run in progress: {json.dumps(info, sort_keys=True)}")
            return 3
        time.sleep(min(5.0, max(0.0, deadline - time.time())))


if __name__ == "__main__":
    sys.exit(main())
