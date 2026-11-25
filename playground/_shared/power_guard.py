"""
playground/_shared/power_guard.py: refuses a timed flow unless the Windows power plan reads "Turbo".

Use: a new timed flow calls require_turbo() as its first line, before any stage starts, so a wrong
laptop mode costs seconds instead of a whole run. The check applies to quick and full runs alike,
because the quick run's time estimate is also read in that mode. Run this file directly to print the
current check as JSON (exit 0 when ok, 3 otherwise). Standard library only.

The owner can accept another plan name for one shell by setting NOSP_ALLOW_POWER_PLAN to that name.
This override is meant for the owner only; the result reports when it was used.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from typing import Any, Callable, Dict, Mapping, Optional

REQUIRED_PLAN = "Turbo"
ENV_ALLOW = "NOSP_ALLOW_POWER_PLAN"
_NAME_AT_END = re.compile(r"\(([^)]*)\)\s*$")


class PowerPlanError(RuntimeError):
    """Raised by require_turbo when the power plan is not the accepted one."""


def parse_plan(text: str) -> Optional[str]:
    """Return the plan name in the last pair of parentheses, e.g. 'Turbo' from powercfg output."""
    if not text or not text.strip():
        return None
    match = _NAME_AT_END.search(text.strip())
    if match is None:
        return None
    return match.group(1).strip()


def read_plan(run: Optional[Callable[[], str]] = None, timeout_s: float = 10.0) -> Optional[str]:
    """Read the active power plan name. Never raises; None when it cannot be read."""
    try:
        if run is not None:
            text = run()
        else:
            if os.name != "nt":
                return None
            proc = subprocess.run(
                ["powercfg", "/getactivescheme"], capture_output=True, text=True, timeout=timeout_s
            )
            if proc.returncode != 0:
                return None
            text = proc.stdout
        return parse_plan(text or "")
    except Exception:
        return None


def check(
    mode: str = "full",
    plan: Optional[str] = None,
    env: Optional[Mapping[str, str]] = None,
    run: Optional[Callable[[], str]] = None,
) -> Dict[str, Any]:
    """Decide whether a timed run may start. Never raises."""
    try:
        environ = os.environ if env is None else env
        current = plan if plan is not None else read_plan(run)
        current = current.strip() if isinstance(current, str) else None
        allowed = (environ.get(ENV_ALLOW) or "").strip()
        override = bool(allowed)
        required = allowed if override else REQUIRED_PLAN

        if current is None:
            ok = False
            message = "The power plan could not be read, so nothing was timed."
        elif current.lower() == required.lower():
            ok = True
            message = f"The power plan reads '{current}', timed runs may start."
        else:
            ok = False
            message = (
                f"The power plan reads '{current}', timed runs need '{required}'; "
                "switch the laptop mode and start again; nothing was timed."
            )
        return {
            "ok": ok,
            "plan": current,
            "required": required,
            "mode": mode,
            "override": override,
            "message": message,
        }
    except Exception:
        return {
            "ok": False,
            "plan": None,
            "required": REQUIRED_PLAN,
            "mode": mode,
            "override": False,
            "message": "The power plan could not be read, so nothing was timed.",
        }


def require_turbo(mode: str = "full", **kwargs: Any) -> Dict[str, Any]:
    """Raise PowerPlanError unless check() passes; otherwise return its dict.

    A new timed flow calls this as its first line, before any stage, so a wrong mode costs seconds.
    It applies to quick and full runs alike, because the quick run's time estimate is also read in
    that mode.
    """
    result = check(mode, **kwargs)
    if not result["ok"]:
        raise PowerPlanError(result["message"])
    return result


if __name__ == "__main__":
    report = check()
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["ok"] else 3)
