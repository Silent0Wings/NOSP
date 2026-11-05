"""
Idea 51: the speedup, measured only on a quiet machine (plan Section 6: hardware-environment-preflight).

The speedup is half of the gate, so a number taken under load would decide a verdict. This module
runs tools/bench/preflight.py's own checks right before the measurement and samples foreign load
right after it. Either one failing makes the timing INVALID: the flow stops with INCOMPLETE and keeps
no number, so an invalid timing cannot become a PASS or a FAIL.

    build and trace of one candidate = (tool time with real planes - tool time with no planes) / views

nosp_pred_eval traces each view's SAH tree first, then the row's plane, on one thread. A row with no
plane (axis 3: the family refuses it) does the SAH part and stops. The difference is one candidate's
build and trace, with no constant in it: load time and the SAH work are in both runs.
"""
from __future__ import annotations

import os
import statistics
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

_BENCH = Path(__file__).resolve().parents[3] / "tools" / "bench"
PINNED = ("tools/bench/preflight.py",)  # outside import_scan's reach, so Params carries its sha256
INVALID = "timing INVALID, no number kept"
NO_PLANE_AXIS = 3  # AxisFamily::PlaneFromParams accepts 0, 1, 2


def _preflight():
    if str(_BENCH) not in sys.path:
        sys.path.insert(0, str(_BENCH))
    import preflight

    return preflight


@dataclass
class HardwareCheck:
    valid: bool
    reason: str = ""
    limit: float = 0.0
    record: Dict[str, Any] = field(default_factory=dict)


def hardware_check(bench: Optional[Any] = None) -> HardwareCheck:
    """The preflight, counting everything outside this process's tree as foreign. A WARN is no refusal:
    P2 warns on a hybrid laptop, and nothing timed here runs on a GPU. A preflight that can't run or
    can't read the load is a refusal."""
    bench = bench or _preflight()
    try:
        machines = bench.load_machines()
        facts = bench.collect(exclude_pids=[os.getpid()])
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        return HardwareCheck(False, f"the preflight could not run: {exc}")
    checks = bench.run_checks(facts, machines)
    failed = [f"{cid}: {detail}" for cid, status, detail in checks if status == "FAIL"]
    if not facts.get("load"):
        failed.append("P4 load: the foreign load could not be read")
    return HardwareCheck(not failed, "; ".join(failed), bench.load_limit(facts, machines),
                         {"facts": facts, "checks": [list(c) for c in checks]})


def load_after(check: HardwareCheck, bench: Optional[Any] = None) -> HardwareCheck:
    """One more load sample, since a job can start after the preflight passed."""
    bench = bench or _preflight()
    try:
        sample = bench.sample_load([os.getpid()])
    except (RuntimeError, OSError, ValueError) as exc:
        return HardwareCheck(False, f"the load after the timing could not be read: {exc}", check.limit)
    sample["label"] = "after the timing"
    cid, status, detail = bench.check_during([sample], check.limit)
    return HardwareCheck(status != "FAIL", "" if status != "FAIL" else f"{cid}: {detail}", check.limit,
                         {"check_after": [cid, status, detail]})


def build_and_trace_us(run_tool: Callable[[str], float], views: int, repeats: int) -> Dict[str, float]:
    """run_tool("planes" | "no_planes") runs the tool once and returns its wall seconds. The two kinds
    alternate so a slow drift falls on both. Medians; the result is in microseconds per candidate."""
    if views <= 0 or repeats <= 0:
        raise ValueError("needs at least one view and one repeat")
    planes, none = [], []
    for _ in range(int(repeats)):
        planes.append(run_tool("planes"))
        none.append(run_tool("no_planes"))
    plane_s, none_s = statistics.median(planes), statistics.median(none)
    return {"tool_s_planes": plane_s, "tool_s_no_planes": none_s, "per_candidate_us": (plane_s - none_s) / views * 1e6}


def median_call_us(call: Callable[[int], object], items: int, repeats: int) -> float:
    """Median wall time of call(i), cycling i over `items`, after one call to warm the session."""
    if items <= 0 or repeats <= 0:
        raise ValueError("needs at least one item and one repeat")
    call(0)
    times = []
    for i in range(int(repeats)):
        start = time.perf_counter()
        call(i % items)
        times.append(time.perf_counter() - start)
    return statistics.median(times) * 1e6


def speedup_of(build_us: float, score_us: float) -> Optional[float]:
    """None when the two tool runs did not resolve a candidate's cost: no number, not a small one."""
    return build_us / score_us if build_us > 0.0 and score_us > 0.0 else None


def sample_views(views: Sequence[int], degenerate: Sequence[int], count: int) -> List[int]:
    """Up to `count` views whose picked plane really got built, evenly spread over the given views."""
    refused = {int(d) for d in degenerate}
    usable = [int(v) for v in views if int(v) not in refused]
    if len(usable) <= count:
        return usable
    step = len(usable) / count
    return [usable[int(i * step)] for i in range(count)]
