"""
Idea 93 (idea 92's GPU draw question, decided by one pooled statistic): the pure rules of the pooled gate and control.
Arrays in, numbers out; numpy only, no import of another idea. Plan: .ignore/implementation/plan_pooled_gpu_draw.md.

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row)
    direction_sums                per-view values summed into the shared sorted direction ids
    pooled_median_ci              median over meshes of each mesh's worst-seed ratio, with a joint whole-direction CI
    pooled_control                the A/A control, the same statistic over one arm pair, and whether it fails
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Mapping, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import RUN_UNIT, Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan).
GATE = ("for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells "
        "2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per "
        "timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the median over the meshes "
        "< 1, and the upper end of its 95 % bootstrap CI over whole directions, resampled jointly across the meshes, < 1, with "
        "two draws of one mesh never timed back to back. A pooled A/A control, the median over the same meshes of two "
        "separate uploads of the full mesh, must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it "
        "does not, if fewer than 35 meshes are drawn, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, "
        "recorded BLOCKED.")
DECLARED = ("Gate declared 2026-11-11 by the owner (round 43), before any code or run "
            "(plan_pooled_gpu_draw.md section 2)")

UNITS_EXPECTED = 35
POOLED_UNIT = "all gated meshes"  # the one row's name

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for the median over idea 89's 35 gated meshes",
    min_units=1,
    model_scored=True,
    baseline="the exact back-face kept mesh of the same entry, drawn in the same rounds on the same cap views, with the two "
             "draws of one mesh never back to back, each timer query holding N = 512 draws (idea 92's tool)",
    notes="one aggregate row: the median over the 35 meshes of each mesh's worst-seed pooled ratio net / back-face, with a "
          "percentile CI from resampling the 36 shared cap direction ids jointly across meshes (idea 56's draws, 10000, seed "
          "20261109); the pooled A/A control (full_b / full, the same statistic) is read before the gate; every per-mesh "
          "figure and idea 89's 4 meshes over its hole limit are reported, never gated")


def direction_sums(values: Sequence[float], directions: Sequence[int], ids: np.ndarray) -> np.ndarray:
    """(len(ids),) sums of `values` per direction id, in the order of the sorted `ids`. A view whose direction is not in
    `ids`, or a direction of `ids` with no view, is a ValueError: the joint resample needs one shared direction set."""
    vals = np.asarray(values, np.float64)
    dirs = np.asarray(directions, np.int64)
    if vals.shape != dirs.shape:
        raise ValueError(f"{vals.size} values, {dirs.size} directions")
    ids = np.asarray(ids, np.int64)
    position = np.searchsorted(ids, dirs)
    if (position >= ids.size).any() or (ids[np.minimum(position, ids.size - 1)] != dirs).any():
        raise ValueError("a view's direction is not one of the shared direction ids")
    if np.setdiff1d(ids, dirs).size:
        raise ValueError("a shared direction id has no view on this mesh")
    return np.bincount(position, vals, ids.size)


def _percentile_ci(resampled: np.ndarray, level: float) -> tuple:
    tail = 100.0 * (1.0 - float(level)) / 2.0
    lower, upper = np.percentile(resampled, [tail, 100.0 - tail])
    return float(lower), float(upper)


def pooled_median_ci(num: Mapping[str, Sequence[np.ndarray]], den: Mapping[str, np.ndarray], draws: np.ndarray,
                     level: float) -> Dict[str, Any]:
    """`num[mesh]` holds one per-direction sum array per seed, `den[mesh]` the baseline's per-direction sums, all over the
    same shared direction ids. Per mesh, the ratio of each seed is sum(num) / sum(den); the mesh's value is its worst
    (largest) seed. The statistic is the median over meshes. `draws` is (resamples, directions) positions into the
    direction ids, shared by every mesh, so each resample recomputes every mesh's worst seed and then the median.
    NaN everywhere when a sum is not finite or a baseline sum is not positive."""
    meshes = sorted(num)
    if not meshes or sorted(den) != meshes:
        raise ValueError(f"numerator meshes {meshes}, baseline meshes {sorted(den)}")
    draws = np.asarray(draws)
    nan = float("nan")
    worst = np.empty(len(meshes))
    worst_resampled = np.empty((draws.shape[0], len(meshes)))
    for j, mesh in enumerate(meshes):
        d = np.asarray(den[mesh], np.float64)
        seeds = [np.asarray(n, np.float64) for n in num[mesh]]
        if not seeds or any(n.shape != d.shape for n in seeds):
            raise ValueError(f"{mesh}: seeds and baseline cover different directions")
        if draws.ndim != 2 or draws.shape[1] != d.size:
            raise ValueError(f"the draws cover {draws.shape[-1] if draws.ndim else 0} directions, {mesh} has {d.size}")
        if not (np.isfinite(d).all() and all(np.isfinite(n).all() for n in seeds)) or d.sum() <= 0.0:
            return {"meshes": len(meshes), "median": nan, "ci_lower": nan, "ci_upper": nan, "half_width": nan,
                    "per_mesh": {}}
        worst[j] = max(float(n.sum() / d.sum()) for n in seeds)
        d_res = d[draws].sum(axis=1)
        worst_resampled[:, j] = np.max([n[draws].sum(axis=1) / d_res for n in seeds], axis=0)
    lower, upper = _percentile_ci(np.median(worst_resampled, axis=1), level)
    return {"meshes": len(meshes), "median": float(np.median(worst)), "ci_lower": lower, "ci_upper": upper,
            "half_width": 0.5 * (upper - lower), "per_mesh": {m: float(w) for m, w in zip(meshes, worst)}}


def pooled_control(full_b: Mapping[str, np.ndarray], full: Mapping[str, np.ndarray], draws: np.ndarray, level: float,
                   ratio_max: float, half_width_max: float) -> Dict[str, Any]:
    """The pooled A/A control: the median over meshes of sum(full_b) / sum(full), its joint CI, and `fails` when the
    median is further than `ratio_max` from 1, the half-width is above `half_width_max`, or either is not finite."""
    out = pooled_median_ci({m: [v] for m, v in full_b.items()}, full, draws, level)
    median, half = out["median"], out["half_width"]
    out["fails"] = bool(not (np.isfinite(median) and np.isfinite(half))
                        or abs(median - 1.0) > ratio_max or half > half_width_max)
    return out
