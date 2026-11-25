"""
Idea 177: run a command with a time limit and a stall check. Standard library only.

`flow_common.run` has neither, and a flow that waits for ever on a hung tool tells nobody. Every command this
idea's flow starts goes through `run_watched`:

  * timeout_s   wall-clock limit (about twice the step's estimate); the process tree is stopped when it passes
  * stall_s     the longest silence allowed: no new output line AND no change (size or time) of any `watch` file

Output lines are written to the log as they arrive (so a watcher outside can read progress) and the last ones
are echoed. A stop for either reason raises RunStopped; a wrong exit code raises RunFailed. The caller turns
both into the flow's ERROR verdict.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple


class RunFailed(RuntimeError):
    """The command ended with an exit code that is not accepted."""


class RunStopped(RunFailed):
    """The command was stopped: it passed its time limit, or it stalled."""


class Result:
    def __init__(self, returncode: int, output: str, seconds: float):
        self.returncode, self.stdout, self.seconds = returncode, output, seconds


def _signature(paths: Sequence[Path]) -> Tuple:
    sig = []
    for p in paths:
        try:
            st = os.stat(p)
            sig.append((st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append(None)
    return tuple(sig)


def stop_tree(proc: "subprocess.Popen") -> None:
    """Stop the process and its children (taskkill /T on Windows; kill elsewhere)."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
    else:
        proc.kill()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()


def run_watched(cmd: Sequence, *, log: Path, timeout_s: float, stall_s: float, cwd: Optional[Path] = None,
                ok_codes: Sequence[int] = (0,), watch: Sequence[Path] = (), env: Optional[Dict[str, str]] = None,
                poll_s: float = 0.5, echo_tail: int = 15, quiet: bool = False, live: bool = False,
                heartbeat_s: float = 60.0) -> Result:
    """Run `cmd`; return its exit code, combined output and seconds. See the module text for the two limits.
    live: echo every output line as it arrives (a trainer's epoch lines). heartbeat_s: while the command runs,
    print one line this often with the seconds since its last sign of life, so that a watcher of the flow's own
    output sees progress (and a stall) during a long quiet tool."""
    if not (timeout_s > 0 and stall_s > 0):
        raise ValueError(f"timeout_s and stall_s must be positive, got {timeout_s} and {stall_s}")
    args = [str(c) for c in cmd]
    log = Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    if not quiet:
        print("$ " + " ".join(f'"{c}"' if " " in c else c for c in args)
              + f"   [limit {timeout_s:.0f} s, stall {stall_s:.0f} s]", flush=True)
    start = time.monotonic()
    try:
        proc = subprocess.Popen(args, cwd=str(cwd) if cwd else None, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", env=env)
    except OSError as exc:
        raise RunFailed(f"cannot launch {args[0]}: {exc}") from exc

    lines: List[str] = []
    state = {"last": time.monotonic()}

    def pump() -> None:
        with open(log, "w", encoding="utf-8") as sink:
            for line in proc.stdout:  # type: ignore[union-attr]
                lines.append(line)
                sink.write(line)
                sink.flush()
                state["last"] = time.monotonic()
                if live and not quiet:
                    print(line.rstrip("\n"), flush=True)

    reader = threading.Thread(target=pump, daemon=True)
    reader.start()
    seen = _signature(watch)
    why = ""
    beat = start
    while proc.poll() is None:
        time.sleep(poll_s)
        now = time.monotonic()
        sig = _signature(watch)
        if sig != seen:
            seen, state["last"] = sig, now
        if not quiet and heartbeat_s > 0 and now - beat >= heartbeat_s:
            beat = now
            print(f"  ... running {now - start:.0f} s, last sign of life {now - state['last']:.0f} s ago", flush=True)
        if now - start > timeout_s:
            why = f"passed its time limit of {timeout_s:.0f} s"
        elif now - state["last"] > stall_s:
            why = f"stalled: no output line and no file change for {stall_s:.0f} s"
        if why:
            stop_tree(proc)
            break
    reader.join(timeout=30)
    seconds = time.monotonic() - start
    output = "".join(lines)
    if not quiet:
        tail = "" if live else "\n".join(output.strip().splitlines()[-echo_tail:])
        if tail:
            print(tail, flush=True)
        print(f"  -> exit {proc.returncode} ({seconds:.1f}s)", flush=True)
    if why:
        with open(log, "a", encoding="utf-8") as sink:
            sink.write(f"\n[watched_run] STOPPED: {why}\n")
        raise RunStopped(f"stopped after {seconds:.0f} s ({why}): {' '.join(args)}")
    if proc.returncode not in tuple(ok_codes):
        raise RunFailed(f"command failed with exit {proc.returncode}: {' '.join(args)}")
    return Result(int(proc.returncode), output, seconds)


def main(argv: Sequence[str]) -> int:
    """python watched_run.py <timeout_s> <stall_s> <log file> <command...>
    The owner-run wrapper of a whole flow run: the command's own exit code is returned (0 PASS, 4 FAIL, 3, 1);
    124 when the run was stopped by the time limit or the stall check."""
    if len(argv) < 4:
        print(main.__doc__, file=sys.stderr)
        return 2
    try:
        got = run_watched(argv[3:], log=Path(argv[2]), timeout_s=float(argv[0]), stall_s=float(argv[1]),
                          ok_codes=tuple(range(256)), live=True, heartbeat_s=0,
                          env={**os.environ, "PYTHONUNBUFFERED": "1"})
    except RunStopped as exc:
        print(f"STOPPED: {exc}", file=sys.stderr, flush=True)
        return 124
    except RunFailed as exc:
        print(f"FAILED: {exc}", file=sys.stderr, flush=True)
        return 1
    return got.returncode


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
