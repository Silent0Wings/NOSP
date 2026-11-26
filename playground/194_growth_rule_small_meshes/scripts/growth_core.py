"""
Idea 194 (the growth rule on small meshes, no network; from idea 184's run): pure helpers. Numbers in, numbers out; numpy
only, no binary, no GPU. The gate sentence and its GateSpec, the one tau chooser of the calibration (the largest speed-up
whose pooled SAH ratio is at most the quality limit), the fresh-mesh checks (triangle range, member list not identical to
idea 184's), the A/A control check and the gate row.
Plan: .ignore/implementation/plan_194_growth_rule_small_meshes.md (sections 2 to 4), the owner's speed gate with a 2 % quality
limit (decision 285, 2026-11-25).

    GATE, DECLARED, GATE_SPEC        the gate sentence (plan section 3), its tag and its GateSpec
    QUALITY_LIMIT, TRI_LO, TRI_HI    1.02 (pooled SAH ratio limit), the fresh-mesh triangle range
    choose_tau_194                   THE calibration chooser: fastest pooled tau whose pooled SAH ratio is at most the limit
    fresh_mesh_problems              the triangle range and the member-list identity check of one fresh mesh
    control_problems                 the A/A control limits of one mesh (ratio and CI half-width)
    gate_row                         the one gate row ("test set") from the pooled numbers and the per-mesh SAH ratios
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

UNIT = "test set"
QUALITY_LIMIT = 1.02
TRI_LO = 80000
TRI_HI = 130000
PHRASE = "on the test set (every unit of it)"

FRESH_SENTENCE = ("The fresh meshes are new groupings drawn from the same pool of members as idea 184's meshes (idea 89's "
                  "closed meshes), not new source models.")
MEMBER_SENTENCE = ("A member can be in a test mesh and in a calibration mesh, because the calibration meshes are idea 184's "
                   "groupings and the test meshes are new ones from the same pool.")

GATE = (
    "On small meshes only (about 80k to 130k triangles): " + PHRASE + ", the median over the test meshes of the pooled "
    "(sum over the test paths) single-thread update time of the growth rule (refit every box, rebuild only the subtrees of "
    "the top five levels whose box area has grown past one tau times its area at their last rebuild, with tau chosen once on "
    "the calibration meshes and paths 12 to 15 as the largest speed-up whose pooled SAH ratio is at most 1.02) divided by the "
    "same pooled sum of the engine rule (refit every box, rebuild the whole tree when its SAH sum has grown past 1.2 times its "
    "value after the last rebuild) is below 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 "
    "resamples, seed 20261109), resampled jointly across the test meshes, is below 1; and the median over the test meshes of "
    "the pooled SAH sum of the growth rule divided by the engine rule's is at most 1.02 (the quality limit: a stated loss of at "
    "most 2 %). The test paths are ids 32 to 63 of a 64-path generator with the construction of idea 184's (ids 0 to 31 are "
    "idea 184's). " + FRESH_SENTENCE + " " + MEMBER_SENTENCE + " Each test mesh is drawn with idea 95's member rule and new seeds, and kept only if its "
    "triangle count is 80000 to 130000 and its member list differs from idea 184's three T100k meshes. All timed by idea 184's "
    "tool (build-variants/x184) on the CPU, five arms and 60 timed rounds per mesh. Per test mesh, the A/A control (the engine "
    "rule timed twice) must have a ratio within 1.5 % of 1 and a CI half-width of at most 1.5 %; if not, if a test mesh is "
    "degenerate, if fewer than 4 test meshes are kept, if the power plan is not Turbo, or if a pin is empty, the verdict is "
    "INCOMPLETE. No network is used, so no inference is timed. Reported, never gated: the T250k and T500k meshes of idea 184 on "
    "the same paths, the always-refit and interval ablations, the per-mesh spread, the rebuilds per frame and the time by part."
)

SCOPE = ("Scope: small meshes only (about 80k to 130k triangles). The quality loss is stated beside the gain: the growth rule "
         "may give a tree up to 2 % worse in SAH sum than the engine rule, and the gate allows exactly that much. "
         + MEMBER_SENTENCE)

DECLARED = ("GROWTH RULE ON SMALL MESHES (idea 194, plan_194 sections 2 to 4), speed gate with a 2 % quality limit (owner's "
            "choice, decision 285, 2026-11-25); no network, so no inference; the claim is for small meshes only")

GATE_SPEC = GateSpec(
    quantifier="every", unit=UNIT,
    criteria=(Criterion("median_time_ratio", "<", 1.0), Criterion("ci_upper_time_ratio", "<", 1.0),
              Criterion("median_sah_ratio", "<=", QUALITY_LIMIT)),
    quantifier_phrase=PHRASE,
    min_units=1,
    baseline="the engine rule (refit each frame, rebuild the whole tree past 1.2 times the SAH sum), timed in the same rounds "
             "on the same motion paths",
    model_scored=False,
    notes="one row for the test set: the median over the test meshes of the pooled time ratio of the growth rule against the "
          "engine rule, its CI upper end, and the median over the test meshes of the pooled SAH-sum ratio; the controls and "
          "the guards are read before any verdict; the reported tiers and arms are never gated",
)


def choose_tau_194(grid: Sequence[float], time_ratio: Sequence[float], sah_ratio: Sequence[float],
                   limit: float = QUALITY_LIMIT) -> Optional[int]:
    """THE calibration chooser: among the grid values whose pooled SAH ratio on the calibration meshes and paths is at most
    `limit`, the one with the lowest pooled time ratio (the smaller tau on a tie). Returns its index, or None when no value
    qualifies (the flow then ends INCOMPLETE). ValueError for mismatched or empty inputs."""
    g = list(grid)
    t = np.asarray(time_ratio, np.float64).reshape(-1)
    q = np.asarray(sah_ratio, np.float64).reshape(-1)
    if not (len(g) == t.size == q.size) or not g:
        raise ValueError("grid, time ratios and SAH ratios must cover the same non-empty set")
    best: Optional[int] = None
    for i in range(len(g)):
        if not (np.isfinite(t[i]) and np.isfinite(q[i])) or q[i] > float(limit):
            continue
        if best is None or t[i] < t[best] or (t[i] == t[best] and g[i] < g[best]):
            best = i
    return best


def fresh_mesh_problems(triangles: int, members: Sequence[str], banned: Sequence[Sequence[str]]) -> List[str]:
    """Why a fresh mesh is dropped (empty when it is kept): its triangle count outside 80000 to 130000, or its member list
    (as a sorted multiset) identical to one of the banned lists (idea 184's three T100k member lists)."""
    out: List[str] = []
    tri = int(triangles)
    if not TRI_LO <= tri <= TRI_HI:
        out.append(f"{tri} triangles, outside {TRI_LO} to {TRI_HI}")
    key = sorted(str(m) for m in members)
    for other in banned:
        if sorted(str(m) for m in other) == key:
            out.append("member list identical to one of idea 184's T100k meshes")
            break
    return out


def control_problems(name: str, ctrl: Mapping[str, Any], ratio_max: float, half_max: float) -> List[str]:
    """The A/A control limits: the ratio within ratio_max of 1 and the CI half-width at most half_max (both as fractions).
    Empty when both hold."""
    med = float(ctrl["median"])
    hw = float(ctrl["half_width"])
    out: List[str] = []
    if not np.isfinite(med) or abs(med - 1.0) > float(ratio_max):
        out.append(f"{name}: ratio {med:.4f}, limit 1 +/- {float(ratio_max):g}")
    if not np.isfinite(hw) or hw > float(half_max):
        out.append(f"{name}: CI half-width {hw:.4f}, limit {float(half_max):g}")
    return out


def gate_row(median_time: float, ci_upper_time: float, sah_ratios: Sequence[float]) -> Dict[str, Any]:
    """The one gate row of the test set. ValueError when no SAH ratio is given."""
    sah = [float(v) for v in sah_ratios]
    if not sah:
        raise ValueError("no test meshes for the gate row")
    return {"unit": UNIT, "median_time_ratio": float(median_time), "ci_upper_time_ratio": float(ci_upper_time),
            "median_sah_ratio": float(np.median(sah))}


def obj_bounds(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(lo, hi) of the vertex positions of an .obj file, streamed line by line (only the 'v' lines are read, nothing big is
    held). ValueError for a file with no vertex or a vertex line with fewer than three coordinates."""
    lo = np.full(3, np.inf)
    hi = np.full(3, -np.inf)
    count = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.startswith("v "):
                continue
            p = line.split()
            if len(p) < 4:
                raise ValueError(f"{path}: a vertex needs three coordinates")
            v = np.array([float(p[1]), float(p[2]), float(p[3])])
            np.minimum(lo, v, out=lo)
            np.maximum(hi, v, out=hi)
            count += 1
    if count == 0:
        raise ValueError(f"{path} has no vertex lines")
    return lo, hi


def prepare_info(path: Path) -> Dict[str, List[float]]:
    """The two inputs of idea 79's prepare mode that the groups do not depend on: the rig centre (the box's centre) and three
    positive shell distances (1.5, 2.5 and 4 times the box's half-diagonal). ValueError for a box with no extent."""
    lo, hi = obj_bounds(path)
    half = 0.5 * float(np.linalg.norm(hi - lo))
    if not (np.isfinite(half) and half > 0.0):
        raise ValueError(f"{path}: the box has no extent")
    centre = 0.5 * (lo + hi)
    return {"rig_centre": [float(v) for v in centre], "distances": [1.5 * half, 2.5 * half, 4.0 * half]}
