"""
Idea 97 (the per-view pick cost): the gate sentence, its note, its GateSpec and the composite sums. Numbers in, numbers
out; numpy only, no import of another idea. Plan: .ignore/implementation/plan_occlusion_pick_cost.md section 2.

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    composite                     per-direction sums of GPU draw time plus CPU pick time, arm by arm
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Mapping, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan). One string, split
# across literals only for line length.
GATE = ("for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea "
        "96's 9 merged meshes with idea 95's masks, on idea 89's held-out far cap views (cap_holdout at distance shells 2, "
        "4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of "
        "(CPU time per view to find the entry from the camera pose and bind its kept mesh + the network kept mesh's GPU "
        "draw time) / the pooled sum of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over "
        "whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. The CPU part "
        "is timed single-thread by idea 97's tool (build-variants/x97); the GPU draw times are idea 96's. Per tier, a "
        "pooled A/A control (the same statistic for two separate uploads of the full mesh, each with its own pick time) "
        "must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer "
        "than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are "
        "reported only.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 49), before any code or run "
            "(plan_occlusion_pick_cost.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the full mesh's GPU draw time of the same views (idea 96's rows), with no pick time added",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's "
          "worst-seed pooled ratio (CPU pick + network GPU draw) / full GPU draw, with a percentile CI from resampling the "
          "shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control ((full_b GPU + pick) / (full GPU + pick)) is read before the gate; the back-face arm, the "
          "pick share and idea 89's hole shares are reported, never gated")


def composite(gpu: Mapping[str, np.ndarray], pick: Mapping[str, np.ndarray], arms: Sequence[str]) -> Dict[str, np.ndarray]:
    """arm -> per-direction sum of GPU draw ns plus CPU pick ns (both per view, summed over the direction's views). The two
    inputs must hold every arm over the same direction ids; a shape mismatch or a non-finite sum is a ValueError."""
    out: Dict[str, np.ndarray] = {}
    for arm in arms:
        g, p = np.asarray(gpu[arm], np.float64), np.asarray(pick[arm], np.float64)
        if g.shape != p.shape:
            raise ValueError(f"arm {arm}: GPU sums {g.shape} and pick sums {p.shape} differ")
        total = g + p
        if not np.isfinite(total).all():
            raise ValueError(f"arm {arm}: a summed time is not finite")
        out[arm] = total
    return out
