"""
Idea 82 - does idea 80's timing result hold under other arm-order seeds and ray densities?
Plan: .ignore/implementation/plan_root_bvh_timing_sweep.md.

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list]
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
for _p in (_playground / "_shared", _playground / "81_root_bvh_time_wider" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import sweep_core as S  # noqa: E402
from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
from pipeline import Params, Pipeline  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "sweep.json").read_text(encoding="utf-8"))
UNITS = list(CFG["units"])

# Plan section 2, copied verbatim.
GATE = ("for every configuration in the 20 configurations (bunny, dragon_res4, dragon_res3, crytek_sponza, "
        "each under three other arm-order seeds at 64 rays per side and under one seed at 32 and at 128 rays "
        "per side), on the held-out unseen directions (cap_holdout): pooled median traversal time of idea "
        "75's per-view pick / pooled median traversal time of the default SAH tree < 1, the upper end of its "
        "95 % bootstrap CI over whole directions < 1, and the same two conditions against plain bvh-index. An "
        "A/A control of two separate copies of the default SAH tree must have a CI half-width of at most 0.5 "
        "% and a ratio within 0.25 % of 1 in every configuration; if it does not, the verdict is INCOMPLETE, "
        "recorded BLOCKED.")

ROW_KEYS = ("ratio_vs_sah", "ci_upper_vs_sah", "ratio_vs_plain", "ci_upper_vs_plain")
GATE_SPEC = GateSpec(
    quantifier="every", unit="configuration",
    criteria=(Criterion("ratio_vs_sah", "<", 1.0), Criterion("ci_upper_vs_sah", "<", 1.0),
              Criterion("ratio_vs_plain", "<", 1.0), Criterion("ci_upper_vs_plain", "<", 1.0)),
    quantifier_phrase="for every configuration in the 20 configurations",
    min_units=20,
    model_scored=False,
    baseline="default SAH tree and plain bvh-index, timed on the same cap views and rays in the same rounds",
    notes="idea 80's recipe under other arm-order seeds and ray densities; the A/A control is checked before the gate")
DECLARED = "Gate declared before any code or run (plan_root_bvh_timing_sweep.md section 2)"

PARAMS = Params(
    common=dict(config=CFG),
    full=dict(units=UNITS, repeats=int(CFG["repeats"]), expected_units=len(UNITS)),
    # Quick: one unit, 5 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(units=list(CFG["quick_units"]), repeats=int(CFG["quick_repeats"]), expected_units=len(CFG["quick_units"])),
)

PIPE = Pipeline(
    IDEA,
    gate=GATE,
    params=PARAMS,
    stages=[S.build_stage(CFG), S.picks_stage(CFG), S.time_stage(CFG), S.score_stage(CFG, GATE_SPEC.criteria),
            S.summary_stage(IDEA.name, GATE, GATE_SPEC, DECLARED, ROW_KEYS,
                            lambda ctx, result, **kw: ctx.decide_gate(result, **kw))],
    gate_spec=GATE_SPEC,
)

if __name__ == "__main__":
    PIPE.main()
