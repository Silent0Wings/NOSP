"""
Idea 92 (GPU draw time of view-culled kept meshes, batched per timer query): the pure rules that differ from idea 87's.
No binaries, no pipeline, no numpy. Plan: .ignore/implementation/plan_gpu_draw_batched.md.

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec
    UNITS_EXPECTED, AT_LEAST      35 gated meshes, at least 31 of them must pass
    draws_problem                 the tool's header line draws=N (plan section 5)

Idea 87's pure rules (gpu_core.py) are reused by path from run_flow.py; they are not copied here.
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (declared before any code or run; a single line of the plan).
GATE = ("for at least 31 of idea 89's 35 gated meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), "
        "taking the worst of 3 seeds: pooled median GPU time on the RTX 3080 of N repeated draws per timer query of the kept mesh of "
        "idea 89's network arm / pooled median GPU time of N repeated draws per timer query of the kept mesh of its exact back-face arm "
        "< 1, and the upper end of its 95 % bootstrap CI over whole directions < 1, with two draws of one mesh never timed back to back. "
        "N is fixed before the run so that the smallest mesh's full-mesh query lasts at least 1 ms. An A/A control of two separate "
        "uploads of the full mesh must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1 on every gated mesh; if it "
        "does not, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED.")
DECLARED = ("Gate declared 2026-11-11 by the owner (round 41), before any code or run "
            "(plan_gpu_draw_batched.md section 2)")

UNITS_EXPECTED = 35
AT_LEAST = 31

GATE_SPEC = GateSpec(
    quantifier="at_least", at_least=AT_LEAST, unit="meshes",
    criteria=(Criterion("ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for at least 31 of idea 89's 35 gated meshes",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact back-face kept mesh of the same entry (ratio_vs_backface), drawn in the same rounds on the same "
             "cap views, with the two draws of one mesh never back to back, each timer query holding N = 512 draws",
    notes="median GPU draw time per draw from the tool's GL_TIME_ELAPSED query (query time / N, N = 512) on the RTX 3080 "
          "(renderer and draws checked in the header); pooled ratio over whole-direction bootstrap CI; each criterion is the "
          "worst of the 3 seeds; gated views are the cap directions at shells 2, 4 and 8; masks are idea 89's trained "
          "network's (idea 79's recipe), with provenance; the A/A control (two uploads of the full mesh) must be narrow and "
          "unbiased on every gated mesh; the kept-triangle, upload and full-mesh figures are reported, never gated; no iGPU "
          "figure is measured by this build")


def draws_problem(header: Mapping[str, str], draws: int) -> Optional[str]:
    """None when the tool's header carries draws=<draws>; else what is wrong with it (missing, not an integer, other N)."""
    if "draws" not in header:
        return "header lacks draws"
    try:
        got = int(str(header["draws"]).strip())
    except ValueError:
        return f"draws {header['draws']!r} is not an integer"
    if got != int(draws):
        return f"draws {got}, expected {int(draws)}"
    return None


# -- GPU time against CPU submission time (reported, never gated; audit S1) --------------------------------------------

SUBMISSION_BOUND_MARGIN = 1.10  # GPU time within 10 % of the CPU submission time: the GPU was likely waiting


def cpu_path(draw_path: Path) -> Path:
    """The tool writes PREFIX_cpu.csv beside PREFIX_draw.csv."""
    text = str(draw_path)
    if not text.endswith("_draw.csv"):
        raise ValueError(f"{draw_path} is not a PREFIX_draw.csv path")
    return Path(text[: -len("_draw.csv")] + "_cpu.csv")


def _median(values: List[float]) -> float:
    vals = sorted(v for v in values if math.isfinite(v))
    if not vals:
        return math.nan
    n = len(vals)
    return vals[n // 2] if n % 2 else 0.5 * (vals[n // 2 - 1] + vals[n // 2])


def full_arm_medians(draw_path: Path, cpu_csv: Path) -> Tuple[float, float]:
    """(median over views of the full arm's GPU ns per draw, median over views of its CPU submission ns per draw).
    NaN when a file or the arm is missing: reported only."""
    gpu: List[float] = []
    cpu: List[float] = []
    try:
        with open(draw_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(line for line in f if not line.startswith("#")):
                if r["arm"] == "full":
                    gpu.append(float(r["median_ns"]))
        with open(cpu_csv, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["arm"] == "full":
                    cpu.append(float(r["cpu_ns"]))
    except (OSError, KeyError, ValueError):
        return math.nan, math.nan
    return _median(gpu), _median(cpu)


def submission_bound(gpu_ns: float, cpu_ns: float, margin: float = SUBMISSION_BOUND_MARGIN) -> bool:
    """True when the GPU time per draw is not clearly above the CPU's submission time per draw."""
    return math.isfinite(gpu_ns) and math.isfinite(cpu_ns) and cpu_ns > 0 and gpu_ns <= margin * cpu_ns
