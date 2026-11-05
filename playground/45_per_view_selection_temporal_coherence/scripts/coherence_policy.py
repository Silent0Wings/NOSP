"""
Idea 45: turning per-frame selector output into a schedule, and scoring the schedule.

    hysteresis(scores, margin)        online: the selector's logits only, frame by frame
    viterbi(costs, switch_penalty)    offline bound: every measured cost, past and future
    switches(schedule)                how many consecutive frames differ

Hysteresis is what could run in a renderer: it never reads a cost. Viterbi reads every measured
cost of the whole run, so no real policy can beat it at that penalty. Schedules restart at each run
boundary, and costs are always looked up in what nosp_structsel measured (rule 9).
"""
from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

_scripts = Path(__file__).resolve().parent
_playground = _scripts.parents[1]
if str(_scripts) not in sys.path:
    sys.path.insert(0, str(_scripts))
# Appended, not inserted: that folder holds a run_flow.py too, and this idea's own must win.
_idea_46 = _playground / "46_per_view_selection_regret_loss" / "scripts"
if str(_idea_46) not in sys.path:
    sys.path.append(str(_idea_46))

import selector_core as C  # noqa: E402,F401  (puts _shared and tools/training on sys.path)

# The flow hash covers only this idea's scripts/ and _shared/*.py, and import_scan does not follow
# imports through another idea's folder. These reach this flow that way, so Params carries their
# sha256 and a change re-runs it (plan Stage 1, Item 4). path_poses.py reproduces the two engine
# files, so a source edit there must re-run this flow even before anything is rebuilt.
PINNED: Tuple[str, ...] = ("playground/46_per_view_selection_regret_loss/scripts/selector_core.py",
                           "playground/46_per_view_selection_regret_loss/scripts/train_selector.py",
                           "tools/training/nosp_struct_schema.py",
                           "tools/training/dataset_preprocessor.py",
                           "tools/training/onnx_provenance.py",
                           "src/spatial/PathPerturber.cpp",
                           "include/nosp/spatial/PathPerturber.hpp")


def pinned_sha256() -> Dict[str, str]:
    root = _playground.parent
    return {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in PINNED}


# -- schedules --------------------------------------------------------------------------

def switches(schedule: np.ndarray) -> int:
    """Frames whose structure differs from the frame before. The first frame is no switch."""
    schedule = np.asarray(schedule)
    return int(np.count_nonzero(schedule[1:] != schedule[:-1]))


def hysteresis(scores: np.ndarray, margin: float) -> np.ndarray:
    """Online. Start on frame 0's best; leave the current structure only when a frame's best score
    beats the current one's by more than `margin`, and then take that best. No later frame is read.
    With margin 0 this is the per-frame argmax, except that an exact tie keeps the current one."""
    scores = np.asarray(scores, np.float64)
    if scores.ndim != 2 or len(scores) == 0 or scores.shape[1] == 0 or not np.all(np.isfinite(scores)):
        raise ValueError(f"hysteresis needs a non-empty finite (frames, entrants) array, got shape {scores.shape}")
    if not (margin >= 0.0 and math.isfinite(margin)):
        raise ValueError(f"hysteresis margin must be finite and >= 0, got {margin}")
    best = np.argmax(scores, axis=1)
    out = np.empty(len(scores), np.int64)
    current = int(best[0])
    for t, row in enumerate(scores):
        if row[best[t]] - row[current] > margin:
            current = int(best[t])
        out[t] = current
    return out


def viterbi(costs: np.ndarray, switch_penalty: float) -> np.ndarray:
    """Offline. The schedule with the lowest sum of cost + switch_penalty * switches, by dynamic
    programming. An entrant with no measured cost on a frame is +inf there, so it is never taken; a
    frame with no measured entrant at all raises. Ties: the lowest entrant at the end, then staying;
    at penalty 0 every frame is its own lowest-index argmin."""
    costs = np.asarray(costs, np.float64)
    if costs.ndim != 2 or len(costs) == 0 or costs.shape[1] == 0 or np.any(np.isnan(costs)):
        raise ValueError(f"viterbi needs a non-empty (frames, entrants) array without NaN, got shape {costs.shape}")
    if not np.all(np.isfinite(costs).any(axis=1)):
        raise ValueError("viterbi: a frame has no entrant with a measured cost")
    if not (switch_penalty >= 0.0 and math.isfinite(switch_penalty)):
        raise ValueError(f"viterbi penalty must be finite and >= 0, got {switch_penalty}")
    frames, entrants = costs.shape
    every = np.arange(entrants)
    came = np.empty((frames, entrants), np.int64)
    total = costs[0].copy()
    for t in range(1, frames):
        best = int(np.argmin(total))
        moved = total[best] + switch_penalty
        stay = total <= moved if switch_penalty > 0.0 else every == best
        came[t] = np.where(stay, every, best)
        total = costs[t] + np.where(stay, total, moved)
    out = np.empty(frames, np.int64)
    out[-1] = int(np.argmin(total))
    for t in range(frames - 1, 0, -1):
        out[t - 1] = came[t, out[t]]
    return out


def _spans(offsets: Sequence[int], frames: int) -> List[Tuple[int, int]]:
    bounds = [int(x) for x in offsets]
    if len(bounds) < 2 or bounds[0] != 0 or bounds[-1] != frames or any(b <= a for a, b in zip(bounds, bounds[1:])):
        raise ValueError(f"run offsets {bounds[:4]}... do not partition {frames} frames")
    return list(zip(bounds, bounds[1:]))


def hysteresis_runs(scores: np.ndarray, margin: float, offsets: Sequence[int]) -> np.ndarray:
    return np.concatenate([hysteresis(scores[a:b], margin) for a, b in _spans(offsets, len(scores))])


def viterbi_runs(costs: np.ndarray, switch_penalty: float, offsets: Sequence[int]) -> np.ndarray:
    return np.concatenate([viterbi(costs[a:b], switch_penalty) for a, b in _spans(offsets, len(costs))])


def run_switches(schedule: np.ndarray, offsets: Sequence[int]) -> int:
    """Switches inside each run. The step from one run's last frame to the next's first is no switch."""
    return sum(switches(schedule[a:b]) for a, b in _spans(offsets, len(schedule)))


# -- scoring ----------------------------------------------------------------------------

def chosen_costs(costs: np.ndarray, schedule: np.ndarray) -> np.ndarray:
    return costs[np.arange(len(schedule)), schedule]


def pooled(values: np.ndarray) -> float:
    """Mean over the frames, NaN if any frame has no measured cost: no GateSpec criterion accepts NaN."""
    return float(values.mean()) if values.size and np.all(np.isfinite(values)) else math.nan


def ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 else math.nan  # a NaN in either stays NaN


def per_frame_objective(cost: float, switch_count: int, frames: int, switch_penalty: float) -> float:
    """Mean cost per frame plus the declared switch penalty, per frame."""
    return cost + switch_penalty * switch_count / frames


def bound_violations(costs: np.ndarray, offsets: Sequence[int], bound: np.ndarray, schedule: np.ndarray, switch_penalty: float) -> List[int]:
    """Runs on which `schedule` beats the Viterbi `bound` at this penalty. There must be none: a hit
    means the bound is not one, and the sweep table cannot be read."""
    bad = []
    for r, (a, b) in enumerate(_spans(offsets, len(costs))):
        best = chosen_costs(costs[a:b], bound[a:b]).sum() + switch_penalty * switches(bound[a:b])
        got = chosen_costs(costs[a:b], schedule[a:b]).sum() + switch_penalty * switches(schedule[a:b])
        if got < best * (1.0 - 1e-9):
            bad.append(r)
    return bad


def tune_margin(margins: Sequence[float], tuning: Sequence[Tuple[np.ndarray, np.ndarray, Sequence[int]]], max_cost_ratio: float) -> Tuple[int, List[Dict[str, float]]]:
    """Reads only the (logits, measured costs, run offsets) of the tuning paths. Among margins whose
    pooled cost ratio against margin 0 stays within `max_cost_ratio` on every tuning path, the one
    with the fewest switches; the first of a tie, so the smallest of an ascending grid. Margin 0 is
    the raw selector and is always eligible, so a tuned margin always exists."""
    if not len(margins) or float(margins[0]) != 0.0 or any(b <= a for a, b in zip(margins, margins[1:])):
        raise ValueError("the margin grid must ascend from 0")
    if not tuning:
        raise ValueError("no tuning path")
    raw_costs = [pooled(chosen_costs(costs, hysteresis_runs(logits, 0.0, offsets))) for logits, costs, offsets in tuning]
    report: List[Dict[str, float]] = []
    best, fewest = 0, None
    for i, margin in enumerate(margins):
        total, worst = 0, 0.0
        for (logits, costs, offsets), base in zip(tuning, raw_costs):
            schedule = hysteresis_runs(logits, float(margin), offsets)
            total += run_switches(schedule, offsets)
            value = ratio(pooled(chosen_costs(costs, schedule)), base)
            worst = math.nan if math.isnan(value) or math.isnan(worst) else max(worst, value)
        eligible = i == 0 or worst <= max_cost_ratio
        report.append({"margin": float(margin), "switches": total, "worst_cost_ratio": worst, "eligible": bool(eligible)})
        if eligible and (fewest is None or total < fewest):
            best, fewest = i, total
    return best, report
