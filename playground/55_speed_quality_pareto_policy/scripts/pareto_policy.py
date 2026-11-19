"""
Idea 55: the per-view front, the budgeted pick, and what a pick is charged.

    frame time of entrant e on view v = trace_ms(e, v) + build_ms(e) / residency_frames

build_ms is spp_build_timer's median. trace_ms is the sidecar's composite times the measured time per
composite unit. An entrant fits a budget when build_ms / residency_frames <= budget_ms.

A policy sees a front whose trace_ms is predicted, since a deployed policy cannot trace a view with
every structure to see which to use. What it is charged is the measured time of what it picked: a
prediction only ever chooses (rule 9).

Dividing one axis by the residency keeps every dominance relation, so a view's front is the same at
every residency. score_cell() takes its fronts once and test_pareto_policy.py holds this fact.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence

import numpy as np


class NothingFits(ValueError):
    """No point of the front fits this budget at this residency."""


@dataclass(frozen=True)
class Point:
    entrant: int
    build_ms: float
    trace_ms: float


def pareto(points: Sequence[Point]) -> list[Point]:
    """The points no other point beats on both axes, ascending in build_ms and strictly descending in
    trace_ms. Of exact duplicates, which do not dominate each other, the lowest entrant stays."""
    front: list[Point] = []
    for point in sorted(points, key=lambda p: (p.build_ms, p.trace_ms, p.entrant)):
        if not front or point.trace_ms < front[-1].trace_ms:
            front.append(point)
    return front


def _frame_ms(point: Point, residency_frames: int) -> float:
    return point.trace_ms + point.build_ms / residency_frames


def pick(front: list[Point], budget_ms: float, residency_frames: int) -> Point:
    """The lowest frame time among the points that fit. A tie goes to the slower-to-trace, faster-to-build
    point, then the lowest entrant. Raises NothingFits rather than exceed the budget."""
    if residency_frames < 1:
        raise ValueError(f"residency_frames must be at least 1, not {residency_frames}")
    if not budget_ms > 0.0:
        raise ValueError(f"budget_ms must be positive, not {budget_ms}")
    fits = [p for p in front if p.build_ms / residency_frames <= budget_ms]
    if not fits:
        raise NothingFits(f"nothing on the front fits {budget_ms} ms at a residency of {residency_frames} frames")
    return min(fits, key=lambda p: (_frame_ms(p, residency_frames), p.build_ms, p.entrant))


def fronts_of(build_ms: np.ndarray, trace_ms: np.ndarray) -> list[list[Point]]:
    """One front per row of trace_ms (views, entrants)."""
    return [pareto([Point(e, float(build_ms[e]), float(row[e])) for e in range(len(build_ms))]) for row in trace_ms]


def one_point_share(build_ms: np.ndarray, trace_ms: np.ndarray, residency_frames: int) -> float:
    """The share of views whose front has one point, on the amortized axis the pre-check names."""
    amortized = np.asarray(build_ms, np.float64) / residency_frames
    return float(np.mean([len(front) == 1 for front in fronts_of(amortized, trace_ms)]))


def budget_ms_of(multiplier: float, train_trace_ms: np.ndarray) -> float:
    """multiplier x the mean frame trace of the structure that traces fastest on these training views."""
    return float(multiplier * train_trace_ms.mean(axis=0).min())


def score_cell(measured_ms: np.ndarray, predicted_fronts: Sequence[list[Point]], measured_fronts: Sequence[list[Point]],
               build_ms: np.ndarray, budget_ms: float, residency_frames: int, train_measured_ms: np.ndarray) -> Dict[str, Any]:
    """One budget x residency on one held-out fold. Means of measured frame times, or ratios of them.

    `policy` picks on its predicted front and is charged the measured time. The baseline is the single
    structure that fits with the lowest measured time on these held-out views, which only makes the
    baseline harder to beat. `front_oracle` picks on the measured front (reported, a bound on any policy),
    and `train_best` is the single structure a flow could know without the held-out views (reported).

    A cell where fewer than two structures fit has nothing to choose from: it is not scored."""
    amortized = np.asarray(build_ms, np.float64) / residency_frames
    fits = np.nonzero(amortized <= budget_ms)[0]
    cell: Dict[str, Any] = {"budget_ms": budget_ms, "residency_frames": residency_frames, "fits": fits.tolist(), "scored": bool(len(fits) >= 2)}
    if not cell["scored"]:
        return cell
    frame_ms = measured_ms + amortized
    rows = np.arange(len(frame_ms))
    choices = np.array([pick(front, budget_ms, residency_frames).entrant for front in predicted_fronts], np.int64)
    oracle = np.array([pick(front, budget_ms, residency_frames).entrant for front in measured_fronts], np.int64)
    best = int(fits[np.argmin(frame_ms[:, fits].mean(axis=0))])
    train_best = int(fits[np.argmin((train_measured_ms + amortized)[:, fits].mean(axis=0))])
    policy_ms = float(frame_ms[rows, choices].mean())
    best_ms = float(frame_ms[:, best].mean())
    cell.update(policy_ms=policy_ms, best_single_ms=best_ms, best_single=best, ratio_vs_best_single=policy_ms / best_ms,
                policy_trace_ms=float(measured_ms[rows, choices].mean()),
                front_oracle_ms=float(frame_ms[rows, oracle].mean()),
                train_best=train_best, train_best_ms=float(frame_ms[:, train_best].mean()),
                choice_share=(np.bincount(choices, minlength=len(build_ms)) / len(rows)).tolist(),
                choices=choices.tolist())
    return cell


def gate_rows(cells: Sequence[Mapping[str, Any]], multipliers: Sequence[float]) -> list[Dict[str, Any]]:
    """One row per budget: the worst ratio over its scored cells, each cell one residency x split x seed.
    A budget with no scored cell, or with a NaN, has no ratio and fails its criterion."""
    rows = []
    for multiplier in multipliers:
        ratios = [c["ratio_vs_best_single"] for c in cells if c["multiplier"] == multiplier and c["scored"]]
        worst = math.nan if not ratios or any(math.isnan(r) for r in ratios) else max(ratios)
        rows.append({"unit": unit_name(multiplier), "ratio_vs_best_single": worst, "scored_cells": len(ratios),
                     "unscored_cells": sum(c["multiplier"] == multiplier and not c["scored"] for c in cells)})
    return rows


def worst_by_residency(cells: Sequence[Mapping[str, Any]], multiplier: float, residency_frames: int) -> float:
    """The worst scored ratio of one budget at one residency, NaN when none is scored. Reported: it shows which residency set a budget's row."""
    ratios = [c["ratio_vs_best_single"] for c in cells if c["multiplier"] == multiplier and c["residency_frames"] == residency_frames and c["scored"]]
    return max(ratios) if ratios else math.nan


def unit_name(multiplier: float) -> str:
    return f"budget {multiplier:g}x trace"


# -- the timer's record ---------------------------------------------------------------

@dataclass(frozen=True)
class TimedEntrants:
    """In the cost table's entrant order."""
    build_ms: np.ndarray          # medians
    build_min_ms: np.ndarray
    build_max_ms: np.ndarray
    ms_per_unit: np.ndarray       # each entrant's median trace wall time / its composite over the same views
    ms_per_unit_gate: float       # the median of ms_per_unit


def read_timer(path: Path, entrants: Sequence[str], costs: np.ndarray, *, rays_per_view: int, max_rel_error: float) -> TimedEntrants:
    """spp_build_timer's JSON, held against the cost table it must agree with: its entrant set, its ray
    count, and its counted composites on the views it timed. Raises ValueError on any disagreement,
    and on a time that did not resolve: no number stands in for one."""
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = {row["name"]: row for row in record["entrants"]}
    if set(rows) != set(entrants):
        raise ValueError(f"the timer's entrants {sorted(rows)} are not the sidecar's {sorted(entrants)}")
    if int(record["rays_per_view"]) != rays_per_view:
        raise ValueError(f"the timer traced {record['rays_per_view']} rays per view, the sidecar {rays_per_view}")
    views = np.asarray(record["views"], np.int64)
    build, low, high, factor = [], [], [], []
    for e, name in enumerate(entrants):
        row = rows[name]
        counted = np.asarray(row["composite_per_view"], np.float64)
        sidecar = costs[views, e]
        worst = float(np.max(np.abs(counted - sidecar) / sidecar))
        if not worst <= max_rel_error:
            raise ValueError(f"{name}: the timer's composite differs from the sidecar's by {worst:.2e}: "
                             "it did not time the structure or the rays the sidecar measured")
        trace_ms = float(row["trace_ms_median"])
        if not (float(row["build_ms_median"]) > 0.0 and trace_ms > 0.0 and counted.sum() > 0.0):
            raise ValueError(f"{name}: a time did not resolve (build {row['build_ms_median']} ms, trace {trace_ms} ms)")
        build.append(float(row["build_ms_median"]))
        low.append(min(row["build_ms"]))
        high.append(max(row["build_ms"]))
        factor.append(trace_ms / float(counted.sum()))
    per_unit = np.asarray(factor, np.float64)
    return TimedEntrants(np.asarray(build, np.float64), np.asarray(low, np.float64), np.asarray(high, np.float64), per_unit,
                         float(np.median(per_unit)))
