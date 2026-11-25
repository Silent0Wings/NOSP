"""Time limits for idea 185's flow.

A subprocess is killed when it passes its limit (run_timed). An in-process stage cannot be stopped from
outside, so check_elapsed is applied after it returns and turns an overrun into an error (exit 1).
Both use the stage limits in configs/flow.json.
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path
from typing import Optional, Sequence

import flow_common as fc


class TimedOut(fc.StepFailed):
    """A stage or a command passed its time limit."""


def check_elapsed(stage: str, t0: float, limit_s: float) -> None:
    elapsed = time.time() - t0
    if elapsed > float(limit_s):
        raise TimedOut(f"stage {stage} took {elapsed:.0f} s, over its {float(limit_s):.0f} s limit")


def run_timed(cmd: Sequence[object], *, timeout_s: float, log: Optional[Path] = None,
              ok_codes: Sequence[int] = (0,)) -> subprocess.CompletedProcess:
    """Run a command with a hard limit. Exit codes not in ok_codes raise StepFailed; the caller reads the
    others (for example exit 3 = BLOCKED)."""
    args = [str(c) for c in cmd]
    fc._record_binary(args[0])  # ledger entry for C++ tools, as flow_common.run does
    print("$ " + " ".join(f'"{c}"' if " " in c else c for c in args), flush=True)
    if float(timeout_s) <= 0.0:
        raise TimedOut(f"no time left for {Path(args[0]).name}")
    t0 = time.time()
    try:
        proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=float(timeout_s))
    except subprocess.TimeoutExpired as exc:
        if log is not None:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(f"killed after {float(timeout_s):.0f} s\n", encoding="utf-8")
        raise TimedOut(f"killed after {float(timeout_s):.0f} s: {Path(args[0]).name}") from exc
    except OSError as exc:
        raise fc.StepFailed(f"cannot launch {args[0]}: {exc}") from exc
    out = (proc.stdout or "") + (proc.stderr or "")
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(out, encoding="utf-8")
    tail = "\n".join(out.strip().splitlines()[-15:])
    if tail:
        print(tail, flush=True)
    print(f"  -> exit {proc.returncode} ({time.time() - t0:.1f}s)", flush=True)
    if proc.returncode not in ok_codes:
        raise fc.StepFailed(f"command failed with exit {proc.returncode}: {' '.join(args)}")
    return proc
