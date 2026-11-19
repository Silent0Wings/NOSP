"""
Idea 98 (the occlusion mesh on one real model): the gate sentence, its note and its GateSpec. No import of another idea.
Plan: .ignore/implementation/plan_occlusion_real_model.md section 2.

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row, the model)
"""
from __future__ import annotations

import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import RUN_UNIT, Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan). One string, split
# across literals only for line length.
GATE = ("for the one real model (a single Objaverse 1.0 object, CC0 or CC-BY, 200k to 300k triangles, closed share at least "
        "50 % by idea 79's topology, the first such in the order of seed 20261249, named with its sha256 in the plan), with "
        "idea 95's recipe (idea 85's datagen, idea 79's labels, training and masks, 3 seeds) and idea 96's draw, on idea "
        "89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking the worst of 3 seeds: GPU time on "
        "the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of idea 89's network arm / that of its "
        "exact back-face arm, summed over the views, < 1, and the upper end of its 95 % bootstrap CI over whole directions "
        "(10000 resamples, seed 20261109) < 1, with two draws of one mesh never timed back to back. Its A/A control (two "
        "separate uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1; if it does not, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded "
        "BLOCKED; if no model fits, BLOCKED. Holes are reported only, never a demotion.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 49), before any code or run "
            "(plan_occlusion_real_model.md section 2)")

UNITS_EXPECTED = 1

GATE_SPEC = GateSpec(
    quantifier="every", unit=RUN_UNIT,
    criteria=(Criterion("ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for the one real model",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact back-face kept mesh of the same entry, drawn in the same rounds on the same cap views, with the two "
             "draws of one mesh never back to back, each timer query holding N = 512 draws (idea 92's tool)",
    notes="one row: the worst-seed ratio sum(net) / sum(back-face) over the far cap views of the one real model, with a "
          "percentile CI from resampling whole cap directions (idea 92's per-mesh statistic, 10000, seed 20261109); its "
          "A/A control (full_b / full) is read before the gate; net / full, idea 89's hole share and the kept-triangle "
          "counts are reported, never gated")
