"""
Idea 94 (idea 91's BVH8_CPU question, decided by one pooled statistic): the gate sentence and its one-row GateSpec.
The statistic itself is idea 93's pooled_core.py, loaded by path from run_flow.py. Plan:
.ignore/implementation/plan_pooled_culled_wide_tree.md.
"""
from __future__ import annotations

import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import RUN_UNIT, Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan).
GATE = ("for the median over idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells "
        "2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median traversal time of a tinybvh BVH8_CPU over idea 89's "
        "network-arm kept triangles of each view's entry / that of a BVH8_CPU over the full mesh, the median over the meshes "
        "< 1, and the upper end of its 95 % whole-direction bootstrap CI (10000 resamples, seed 20261109), resampled jointly "
        "across the meshes, < 1, with every arm traced from its own tree object and two arms of one tree never timed back to "
        "back. A pooled A/A control (the median over the meshes of full8_b / full8, the same statistic) must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, or if fewer than 35 meshes are timed, "
        "the verdict is INCOMPLETE, recorded BLOCKED.")
DECLARED = ("Gate declared 2026-11-12 by the owner (round 44, in the goal), before any code or run "
            "(plan_pooled_culled_wide_tree.md section 2)")

UNITS_EXPECTED = 35
POOLED_UNIT = "all gated meshes"  # the one row's name

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("median_ratio_vs_full8", "<", 1.0), Criterion("ci_upper_vs_full8", "<", 1.0)),
    quantifier_phrase="for the median over idea 89's 35 gated meshes",
    min_units=1,
    model_scored=True,
    baseline="one tinybvh BVH8_CPU over the full mesh (full8), traced in the same rounds on the same cap views and rays, "
             "never back to back with another arm of its tree (idea 91's tool)",
    notes="one aggregate row: the median over the 35 meshes of each mesh's worst-seed pooled ratio net8 / full8, with a "
          "percentile CI from resampling the 36 shared cap direction ids jointly across meshes (idea 56's draws, 10000, seed "
          "20261109), computed by idea 93's pooled_core; the pooled A/A control (full8_b / full8, the same statistic) is read "
          "before the gate; every per-mesh figure and idea 89's hole shares are reported, never gated")
