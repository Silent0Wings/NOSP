"""
Idea 88 (scene types against single objects, with one A/A control per type): the pure rules of the pooled control.
Arrays in, numbers out; numpy only, no import of another idea. Plan: .ignore/implementation/plan_scene_type_pooled_control.md.

The control of a type is the median of its meshes' A/A ratios, with a percentile bootstrap CI over those meshes. A type
fails when its median is further from 1 than ratio_max allows, or when its CI half-width is above half_width_max.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping, Sequence

import numpy as np


def type_control(aa_ratios: Sequence[float], draws: np.ndarray, level: float, ratio_max: float,
                 half_width_max: float) -> Dict[str, Any]:
    """Median, percentile CI and half-width of one type's A/A ratios. `draws` is (resamples, meshes) positions into
    `aa_ratios`, drawn elsewhere. NaN everywhere and fails=True when there are no values or one is not finite."""
    values = np.asarray(aa_ratios, np.float64)
    if values.size == 0 or not np.isfinite(values).all():
        nan = float("nan")
        return {"meshes": int(values.size), "median": nan, "ci_lower": nan, "ci_upper": nan, "half_width": nan, "fails": True}
    positions = np.asarray(draws)
    if positions.ndim != 2 or positions.shape[1] != values.size:
        raise ValueError(f"the draws cover {positions.shape[-1] if positions.ndim else 0} meshes, the type has {values.size}")
    medians = np.median(values[positions], axis=1)
    tail = 100.0 * (1.0 - float(level)) / 2.0
    lower, upper = np.percentile(medians, [tail, 100.0 - tail])
    median = float(np.median(values))
    half_width = (float(upper) - float(lower)) / 2.0
    fails = bool(abs(median - 1.0) > ratio_max or half_width > half_width_max)
    return {"meshes": int(values.size), "median": median, "ci_lower": float(lower), "ci_upper": float(upper),
            "half_width": half_width, "fails": fails}


def type_controls(scores: Mapping[str, Mapping[str, Any]], types: Sequence[str], draws_for: Callable[[int, int], np.ndarray],
                  level: float, ratio_max: float, half_width_max: float) -> List[Dict[str, Any]]:
    """One row per type that has meshes in `scores`, in `types` order. `draws_for(i, n)` gives the (resamples, n) draws
    of type i, the i-th of `types`, which has n meshes. A type with no mesh is left out, never counted as a pass."""
    rows: List[Dict[str, Any]] = []
    for i, scene_type in enumerate(types):
        values = [float(s["aa_ratio"]) for s in scores.values() if s["category"] == scene_type]
        if not values:
            continue
        rows.append({"type": scene_type, **type_control(values, draws_for(i, len(values)), level, ratio_max, half_width_max)})
    return rows


def failing_types(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """The types whose control fails, in row order."""
    return [str(r["type"]) for r in rows if r["fails"]]
