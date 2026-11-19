"""
Idea 166: the arithmetic of the flow, pure Python (no GPU, no numpy random): the bootstrap, the ratios against
draw_all, the A/A control, the full-run estimate and its shrink order. Tested by tests/test_flow_math.py.

Bootstrap: counter-based (sha256 of a key), the same resamples on every run, as idea 163's draw_indices.
"""
from __future__ import annotations

import copy
import hashlib
import math
import re
from typing import Any, Dict, List, Sequence, Tuple


def draw_indices(n: int, resamples: int, seed: int, stream: str) -> List[List[int]]:
    """resamples x n indices into n items, fixed by (seed, stream, resample, position)."""
    if n < 1:
        raise ValueError("no items to resample")
    out = []
    for r in range(resamples):
        row = []
        for i in range(n):
            raw = hashlib.sha256(f"{seed}:{stream}:{r}:{i}".encode("ascii")).digest()
            row.append(int.from_bytes(raw[:8], "big") % n)
        out.append(row)
    return out


def mean_with_range(values: Sequence[float], resamples: int, seed: int, stream: str) -> Tuple[float, float, float]:
    """Mean of the values and its 95 % bootstrap range (2.5 and 97.5 percentiles of the resample means)."""
    vals = [float(v) for v in values]
    if not vals:
        raise ValueError("no values")
    mean = sum(vals) / len(vals)
    if len(vals) == 1:
        return mean, mean, mean
    means = []
    for idx in draw_indices(len(vals), resamples, seed, stream):
        means.append(sum(vals[i] for i in idx) / len(idx))
    means.sort()
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(math.ceil(0.975 * (len(means) - 1)))]
    return mean, lo, hi


def median(values: Sequence[float]) -> float:
    v = sorted(float(x) for x in values)
    if not v:
        raise ValueError("no values")
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def aa_control(ratios: Sequence[float], resamples: int, seed: int, stream: str) -> Dict[str, float]:
    """The A/A control: the twin's time over the first pyramid arm's time, one ratio per path. Error = |mean - 1|."""
    mean, lo, hi = mean_with_range(ratios, resamples, seed, stream)
    return {"ratio": mean, "lo": lo, "hi": hi, "aa_abs_error": abs(mean - 1.0), "aa_halfwidth": (hi - lo) / 2.0}


def share_removed(base_objects: float, arm_objects: float) -> float:
    """Share of the base's objects that the arm did not draw, as a fraction (0.25 = 25 %)."""
    if base_objects <= 0:
        raise ValueError("base draws no objects")
    return 1.0 - arm_objects / base_objects


def estimate_minutes(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    """Full-run minutes over every size, path set, path, seed and arm.

    plan: {"sizes": {size: {"frames": frames per sample}}, "runs": [(size, set, path, seed), ...],
           "arms": [...], "rounds": int (warm-up + timed rounds), "rounds_for": {size: rounds} (optional, after a shrink),
           "startup_s": float}
    rates: {arm: {size: ns per frame}}. Every (run, arm) is counted; a missing or non-positive rate raises ValueError.
    Returns the total minutes and the minutes per size."""
    per_size: Dict[str, float] = {s: 0.0 for s in plan["sizes"]}
    rounds_for = plan.get("rounds_for", {})
    for size, _set, _path, _seed in plan["runs"]:
        frames = int(plan["sizes"][size]["frames"])
        rounds = int(rounds_for.get(size, plan["rounds"]))
        seconds = float(plan["startup_s"])
        for arm in plan["arms"]:
            try:
                ns = float(rates[arm][size])
            except KeyError as exc:
                raise ValueError(f"no measured rate for {arm} at {size}") from exc
            if not ns > 0:
                raise ValueError(f"rate of {arm} at {size} is not positive")
            seconds += rounds * frames * ns * 1e-9
        per_size[size] += seconds / 60.0
    return {"minutes": sum(per_size.values()), "per_size": per_size}


def shrink(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]], limit_min: float) -> Tuple[Dict[str, Any], List[str]]:
    """The plan's shrink order, applied until the estimate is within the limit: S160 rounds (10, then 5), then S160
    paths (drop the in-place path, then the last slow and the last fast path), then S160 frames per sample (8 to 16).
    Seeds are never cut. Returns the new plan and the list of what was shrunk."""
    plan = copy.deepcopy(plan)
    notes: List[str] = []
    big = "S160"

    def over() -> bool:
        return estimate_minutes(plan, rates)["minutes"] > limit_min

    if not over() or big not in plan["sizes"]:
        return plan, notes
    for rounds in (10, 5):
        plan.setdefault("rounds_for", {})[big] = rounds
        notes.append(f"{big} rounds (warm-up + timed) set to {rounds}")
        if not over():
            return plan, notes
    drops = [("inplace", None), ("slow", "last"), ("fast", "last")]
    for set_name, which in drops:
        big_runs = [r for r in plan["runs"] if r[0] == big and r[1] == set_name]
        if not big_runs:
            continue
        target = big_runs[0][2] if which is None else big_runs[-1][2]
        plan["runs"] = [r for r in plan["runs"] if not (r[0] == big and r[1] == set_name and r[2] == target)]
        notes.append(f"{big}: dropped the {set_name} path {target}")
        if not over():
            return plan, notes
    frames = int(plan["sizes"][big]["frames"])
    if frames < 16:
        plan["sizes"][big]["frames"] = 16
        notes.append(f"{big} frames per sample set to 16 (from {frames})")
    return plan, notes


PYR_CHECK_RE = re.compile(
    r"^PYR_CHECK visible=(\d+) drawn=(\d+) dropped=(\d+) dropped_frames=(\d+) twin_diff=(\d+)\s*$", re.M)


def parse_pyr_check(text: str) -> Dict[str, int]:
    """The one machine-readable line of the tool's pyr_selfcheck:
    `PYR_CHECK visible=N drawn=N dropped=N dropped_frames=N twin_diff=N`. The human lines are not parsed.
    ValueError unless exactly one such line is present."""
    found = PYR_CHECK_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one PYR_CHECK line, found {len(found)}")
    v, d, dr, df, td = (int(x) for x in found[0])
    return {"visible": v, "drawn": d, "dropped": dr, "dropped_frames": df, "twin_diff": td}
