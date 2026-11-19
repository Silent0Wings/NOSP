"""
Idea 96 (idea 95's size tiers with every merged mesh drawn): the gate sentence, its note and its GateSpec. No import of
another idea; numbers in, numbers out. Plan: .ignore/implementation/plan_occlusion_size_tiers_all_meshes.md section 2.

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    UNITS_EXPECTED                the three size tiers of idea 95
"""
from __future__ import annotations

import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan). One string, split
# across literals only for line length.
GATE = ("for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on all 3 "
        "of idea 95's merged meshes per tier with idea 95's trained masks, on idea 89's held-out far cap views (cap_holdout "
        "at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = "
        "512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its exact back-face arm, the "
        "median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 "
        "resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never timed "
        "back to back. Per tier, a pooled A/A control (the median over the tier's meshes of two separate uploads of the full "
        "mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has "
        "fewer than 3 drawn meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. "
        "Every merged mesh with a closed share of at least 50 % is drawn; idea 89's back-face hole demotion is not applied, "
        "hole shares are reported only.")
DECLARED = ("Gate declared 2026-11-13 by the owner (round 48, multiple choice), before any code or run "
            "(plan_occlusion_size_tiers_all_meshes.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact back-face kept mesh of the same entry, drawn in the same rounds on the same cap views, with the two "
             "draws of one mesh never back to back, each timer query holding N = 512 draws (idea 92's tool)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's "
          "worst-seed pooled ratio net / back-face, with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b "
          "/ full, the same statistic) is read before the gate; idea 89's hole shares are reported, never a demotion")
