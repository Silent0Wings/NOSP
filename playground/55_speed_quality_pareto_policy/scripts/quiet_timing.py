"""
Idea 55: the build times and the time per composite unit, kept only on a quiet machine (plan Section 6:
hardware-environment-preflight). Idea 51's approach.

They decide what fits a budget and how a counter becomes a time, so a number taken under load would
decide a verdict. This module runs tools/bench/preflight.py's own checks right before the measurement
and samples foreign load right after it. Either one failing makes the timing INVALID: the flow stops
with INCOMPLETE and keeps no number, so an invalid timing cannot become a PASS or a FAIL.
"""
from __future__ import annotations

import hashlib
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

_scripts = Path(__file__).resolve().parent
_playground = _scripts.parents[1]
_BENCH = _playground.parent / "tools" / "bench"
INVALID = "timing INVALID, no number kept"

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow imports
# through another idea's folder or into tools/bench. These reach this flow that way, so Params carries
# their sha256 and a change re-runs it.
PINNED: Tuple[str, ...] = ("playground/46_per_view_selection_regret_loss/scripts/selector_core.py",
                           "tools/training/nosp_struct_schema.py",
                           "tools/training/dataset_preprocessor.py",
                           "tools/training/onnx_provenance.py",
                           "tools/bench/preflight.py")


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in PINNED}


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
