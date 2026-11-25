"""Idea 182: the decision rules. Numbers in, words out; no files, no GPU.

The gate (option A, confirmed by the owner 2026-11-25) is "measurement only": there is no pass or fail for a winner.
A full run is VALID when the picture checks pass, every timed tree reproduced its winner's recorded cost, and the A/A
control is clean on every timed mesh; else it is INCOMPLETE. The verdict table (holds / shrinks / gone / reverses /
not feasible per winner) is the result, never a criterion.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Optional, Sequence

LABELS = ("holds", "shrinks", "gone", "reverses", "not feasible")


def verdict_label(lower: float, upper: float, ratio: float, recorded: Optional[float]) -> str:
    """The plan's words for one winner's GPU ratio (the winner's tree over its baseline; below 1 = faster):
    reverses  the range's lower end is above 1
    gone      the range contains 1
    shrinks   the upper end is below 1, but the gain is under half the recorded one
    holds     the upper end is below 1 (and the gain is at least half the recorded one, when one was recorded)"""
    if not all(math.isfinite(v) for v in (lower, upper, ratio)):
        return "not feasible"
    if lower > 1.0:
        return "reverses"
    if not upper < 1.0:
        return "gone"
    if recorded is not None and math.isfinite(recorded) and recorded < 1.0 and (1.0 - ratio) < 0.5 * (1.0 - recorded):
        return "shrinks"
    return "holds"


def count_labels(labels: Sequence[str]) -> Dict[str, int]:
    return {name: sum(1 for x in labels if x == name) for name in LABELS}


def validity(picture_bad_rows: int, baseline_parity_failures: Sequence[str], aa_problems: Sequence[str],
             header_problems: Sequence[str], timed_units: int) -> Dict[str, Any]:
    """VALID or INCOMPLETE with the reasons. Arms that did not reproduce their record are not timed and do not make
    a run INCOMPLETE; a baseline (the default SAH tree) that did not reproduce its record does."""
    reasons: List[str] = []
    if picture_bad_rows > 0:
        reasons.append(f"{picture_bad_rows} picture check rows differ from the CPU tracer")
    reasons += [f"baseline not reproduced: {u}" for u in baseline_parity_failures]
    reasons += list(aa_problems)
    reasons += list(header_problems)
    if timed_units <= 0:
        reasons.append("nothing was timed")
    return {"valid": not reasons, "reasons": reasons}


def estimate_minutes(timed_frames: float, sec_per_frame: float, tree_triangles: float, sec_per_tree_triangle: float,
                     fixed_s: float) -> float:
    """Full-run minutes from the quick run's two rates: seconds per timed frame (timing commands, everything they do)
    and seconds per (tree x triangle) of CPU tree building and checking."""
    return (timed_frames * sec_per_frame + tree_triangles * sec_per_tree_triangle + fixed_s) / 60.0


def command_timeout_s(projected_s: float, floor_s: float, factor: float = 2.0) -> float:
    """A command's time limit: about twice its projection, never under the floor."""
    return max(float(floor_s), float(factor) * float(projected_s))


def cooldown_due(heavy_s: float, heavy_limit_s: float) -> bool:
    """The owner's rule: after about 2 hours of heavy GPU work, idle before the next heavy job."""
    return heavy_s >= heavy_limit_s


def cooldown_done(waited_s: float, gpu_temp_c: Optional[float], idle_s: float, skip_below_c: float) -> bool:
    """The idle time is over after `idle_s` (50 minutes), or at once when the GPU reads below `skip_below_c` (47 C).
    An unreadable temperature never cuts the wait short."""
    if gpu_temp_c is not None and math.isfinite(gpu_temp_c) and gpu_temp_c < skip_below_c:
        return True
    return waited_s >= idle_s


def per_megaray_us(frame_us: Optional[float], width: int, height: int) -> Optional[float]:
    return None if frame_us is None else frame_us / (width * height) * 1e6


def switch_us(single_p50_us: Optional[float], stream_p50_us: Optional[float]) -> Optional[float]:
    """What a frame costs after a tree switch beyond a frame that follows the same tree: the single-dispatch median
    minus the back-to-back median. It also holds the start-up of an idle GPU, so it is an upper bound on the switch."""
    if single_p50_us is None or stream_p50_us is None:
        return None
    return single_p50_us - stream_p50_us


def gate_row(unit: str, aa: Mapping[str, Any], picture_bad_rows: int, baseline_parity_bad: int) -> Dict[str, Any]:
    """One GateSpec row per timed mesh: the timing's usability, never a verdict on a tree."""
    return {"unit": unit, "aa_abs_error": float(aa["abs_error"]), "aa_half_width": float(aa["half_width"]),
            "picture_bad_rows": int(picture_bad_rows), "baseline_parity_bad": int(baseline_parity_bad)}
