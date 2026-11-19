"""Idea 160 (owner split decision 2026-11-18): the gate of the onion-cache twin. It judges V2 ALONE: the network with the
onion cache on the GPU (idea 149's tool, arm `v2`). Pure rules on numbers: no GPU, no files, nothing runs at import.

    GATE, DECLARED, GATE_SPEC     the declared gate (V2 per tier, against the live culls AND the whole mesh)
    GATED, UNITS_EXPECTED         the judged variant and the tiers a full run must measure
    rows_for_gate(units)          one row per tier from the score stage's pooled statistics (V2 only)
    gated_result(units)           the GateSpec verdict of those rows
    faster_than_gated(units)      per tier, the reported variants whose median ratio against live is below V2's
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateResult, GateSpec  # type: ignore # noqa: E402

GATED = "v2"
REPORTED: tuple = ("v1", "v3", "v4")
UNITS_EXPECTED = 3

GATE = ("DECLARED under the standard gate (wave brief, 2026-11-18) and the owner's split decision of 2026-11-18: the "
        "verdict is on V2 ALONE, the network with the onion cache on the GPU (inside a stored answer's validity zone the last "
        "visible list is reused with no work; the network runs only when the camera leaves the zone). The verdict, for every "
        "size tier (T100k, T250k, T500k), on idea 96's 9 merged meshes and the held-out far cap views ideas 125 and 145 use, "
        "each view walked as a camera path (cold pass then warm pass), taking each mesh's worst of 3 seeds: the median over "
        "the tier's meshes of the pooled sum over views of V2's whole frame time (decision + draw, GPU timer query, every cost "
        "inside the query: network passes, cache test, list writes and the draw) is below the three live GPU culls (frustum, "
        "back-face cone and depth pyramid per part, one indirect multi-draw, the pyramid of the frame) AND below the plain "
        "whole-mesh draw, and the upper end of the 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109, "
        "resampled jointly across the tier's meshes) is below 1 against each of the two baselines. Per tier, a pooled A/A "
        "control (the live baseline run twice) must be within the limits (ratio within 0.25 % of 1, CI half-width at most "
        "0.5 %), else INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Holes (visible parts V2 did not draw) "
        "are reported only, never pass or fail. V1, V3, V4 are reported beside it; a reported variant faster than V2 on a "
        "tier is named in the summary as not a clean pass.")
DECLARED = ("Gate declared 2026-11-18 under the standard-gate authorisation and the owner's split decision: V2 alone, "
            "per tier, against the live culls and the whole mesh (plan_gpu_visibility_onion_cache.md)")

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_live", "<", 1.0), Criterion("ci_upper_vs_live", "<", 1.0),
              Criterion("median_ratio_vs_whole", "<", 1.0), Criterion("ci_upper_vs_whole", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=False,  # a cache idea: its numbers are timed frames, not a model's own predictions (rule of idea 147)
    baseline="the three live GPU culls (the live arm, run twice for the A/A control) AND the plain whole-mesh draw, on the "
             "same camera paths, timed in the same rounds; the judged variant is V2 in every tier",
    notes="one row per size tier: V2's worst-seed pooled median and CI upper end against live and against the whole mesh; "
          "V1, V3, V4 and holes are reported, not gated")


def rows_for_gate(units: Mapping[str, Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """One row per tier: V2's median and CI upper end against the live baseline and the whole mesh (the score stage's
    `units`: {tier: {"vs_live": {variant: {median, ci_upper}}, "vs_whole": {...}}})."""
    rows = []
    for unit, u in units.items():
        g, w = u["vs_live"][GATED], u["vs_whole"][GATED]
        rows.append({"unit": unit, "gated_variant": GATED,
                     "median_ratio_vs_live": g["median"], "ci_upper_vs_live": g["ci_upper"],
                     "median_ratio_vs_whole": w["median"], "ci_upper_vs_whole": w["ci_upper"]})
    return rows


def gated_result(units: Mapping[str, Mapping[str, Any]]) -> GateResult:
    """The verdict: GATE_SPEC on V2's rows. A missing tier or a non-finite number fails the gate (never a PASS)."""
    return GATE_SPEC.evaluate(rows_for_gate(units), expected=UNITS_EXPECTED)


def faster_than_gated(units: Mapping[str, Mapping[str, Any]]) -> Dict[str, List[str]]:
    """Per tier, the reported variants whose worst-seed median ratio against live is below V2's. Empty lists mean V2 is
    the fastest of the four in that tier."""
    out: Dict[str, List[str]] = {}
    for unit, u in units.items():
        base = float(u["vs_live"][GATED]["median"])
        out[unit] = [v for v in REPORTED if float(u["vs_live"][v]["median"]) < base]
    return out
