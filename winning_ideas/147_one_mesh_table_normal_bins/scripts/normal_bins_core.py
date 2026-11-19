"""
Idea 147 (owner request 2026-11-17): idea 121 fixed. Idea 145's table draw (idea 132's bucket answer per view, one resident
buffer, merged ranges) plus normal-bin ranges: inside each kept group the bins whose whole normal cone faces away from the
camera are not sent to the GPU. Gated against the whole mesh drawn with the GPU's hardware back-face culling.
The gate sentence, its GateSpec, the arm names, the frame cost and the mask conversion. Numbers in, numbers out; numpy only
(and the shared gate_spec). Plan: .ignore/implementation/plan_one_mesh_table_normal_bins.md sections 1-3.

    GATE, DECLARED, GATE_SPEC   the gate (plan section 2) and its GateSpec, one row per size tier
    DRAW_COLUMNS                the tool's draw.csv layout (plan section 3)
    table_arm, bins_arm         the arm names of one seed; CPU_BACKFACE_ARM is idea 121's exact CPU back-face arm
    arm_names, arm_tokens       every arm of a run, and the tool's --arm values
    keep_from_remove            idea 132's viewmask (1 = remove the group) -> the tool's mask (1 = draw the group)
    frame_cost                  per view max(GPU, CPU) ns per draw + the decision time + the per-view preparation time
    pct_faster                  a ratio as "x % faster / slower" for the reports
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and idea 145's views (idea "
        "96's held-out far cap views), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled "
        "sum over views of the frame cost of table_bins (idea 132's bucket table answer for the view, as idea 145 reads it, "
        "and inside every kept group only the normal bins that are not wholly back-facing for the camera, drawn as merged "
        "ranges of one resident index buffer with one multi-draw; the bin tests and the range building run every frame "
        "inside the timed region; plus idea 132's recorded lookup time) / the same sum for the whole mesh drawn with one "
        "call and the GPU's hardware back-face culling < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Every arm uses the "
        "GPU's hardware back-face culling; the frame cost of a view is max(GPU time, CPU time on the render thread) per "
        "draw, every draw starting with a depth clear, plus the recorded lookup time. Per tier, a pooled A/A control (the "
        "whole mesh drawn from two uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else "
        "INCOMPLETE; also INCOMPLETE if the renderer is not the RTX 3080. Reported only, never gated: table_bins against "
        "idea 145's table arm, idea 121's exact CPU back-face arm with its CPU build and upload time counted, the "
        "triangles sent, and the table's holes (holes are not a pass/fail criterion).")
DECLARED = ("Gate declared 2026-11-17 by the main session from the owner's order for a fixed variant of idea 121 (the fair "
            "baseline is the whole mesh with the GPU's hardware back-face culling; every cost counted; holes reported, "
            "never gated), before any run (plan_one_mesh_table_normal_bins.md section 2)")

UNITS_EXPECTED = 3

# The gated arm is a table lookup plus a geometric test, not a trained model's prediction: model_scored stays False
# (check_verdict_is_legitimate asks a model-scored gate for recorded predictions with a model sha256).
GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=False,
    baseline="the whole mesh, one draw call, the GPU's hardware back-face culling, on the same views, timed in the same "
             "rounds (the A/A pair's first upload)",
    notes="one row per size tier: the median over the tier's 3 merged meshes of each mesh's worst-seed pooled ratio "
          "(table_bins frame cost) / (whole-mesh frame cost), with a percentile CI from resampling the shared cap "
          "direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control (full_b / full) is read before the gate; the gated arm is a table, not a model; table_bins / table, "
          "idea 121's CPU back-face arm, triangles sent and holes are reported")

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b")
CPU_BACKFACE_ARM = "cpu_backface"  # idea 121's baseline: the whole mesh, back faces removed exactly on the CPU per view
DRAW_COLUMNS: Tuple[str, ...] = ("view", "entry", "arm", "kept_triangles", "median_ns", "min_ns", "ranges", "cpu_ns",
                                 "queries", "visible_groups", "prep_ns")
BINS_ALLOWED: Tuple[int, ...] = (1, 6, 8)


def table_arm(seed: Any) -> str:
    """Idea 145's arm: the table's groups, whole."""
    return f"table_seed{int(seed)}"


def bins_arm(seed: Any) -> str:
    """This idea's arm: the table's groups, normal bins tested per frame."""
    return f"table_bins_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """Every arm of one run, in the draw.csv sense (the tool adds full and full_b itself)."""
    return [*ARMS_FIXED, *[table_arm(s) for s in seeds], *[bins_arm(s) for s in seeds], CPU_BACKFACE_ARM]


def arm_tokens(seeds: Sequence[Any], mask_paths: Mapping[str, Any]) -> List[str]:
    """The tool's --arm values: per seed the table arm and the bins arm on the SAME mask file (`mask_paths[str(seed)]`),
    then idea 121's CPU back-face arm. KeyError when a seed has no mask."""
    out: List[str] = []
    for s in seeds:
        out.append(f"{table_arm(s)}=mask:{mask_paths[str(int(s))]}")
    for s in seeds:
        out.append(f"{bins_arm(s)}=bins:{mask_paths[str(int(s))]}")
    out.append(f"{CPU_BACKFACE_ARM}=backface_point")
    return out


def keep_from_remove(remove: Any, views: int, groups: int) -> np.ndarray:
    """(views, groups) uint8, 1 = draw the group, from a viewmask of idea 132 (1 = remove the group).
    ValueError when the size is not views x groups or a byte is not 0 or 1."""
    r = np.asarray(remove, np.uint8).reshape(-1)
    if r.size != int(views) * int(groups):
        raise ValueError(f"viewmask has {r.size} bytes, expected {views} x {groups}")
    if np.setdiff1d(np.unique(r), np.asarray([0, 1], np.uint8)).size:
        raise ValueError("viewmask bytes must be 0 or 1")
    return (1 - r).astype(np.uint8).reshape(int(views), int(groups))


def frame_cost(gpu_ns: Any, cpu_ns: Any, decision_ns: float = 0.0, prep_ns: Any = 0.0, arm: str = "") -> np.ndarray:
    """Per view: max(GPU ns, CPU ns) per draw (the slower side bounds a pipelined frame) + the decision ns per frame
    (the table lookup) + the per-view preparation ns (idea 121's CPU back-face build and index upload; 0 for the other
    arms). float64. ValueError on a shape mismatch, a negative or non-finite decision or preparation time, or a frame
    cost that is not finite and positive."""
    g = np.asarray(gpu_ns, np.float64)
    c = np.asarray(cpu_ns, np.float64)
    if g.shape != c.shape:
        raise ValueError(f"arm {arm!r}: GPU {g.shape} and CPU {c.shape} differ")
    d = float(decision_ns)
    if not np.isfinite(d) or d < 0.0:
        raise ValueError(f"arm {arm!r}: decision time {decision_ns!r} is not finite and >= 0")
    prep = np.asarray(prep_ns, np.float64)
    if prep.ndim and prep.shape != g.shape:
        raise ValueError(f"arm {arm!r}: preparation {prep.shape} and GPU {g.shape} differ")
    if not (np.isfinite(prep).all() and (prep >= 0.0).all()):
        raise ValueError(f"arm {arm!r}: a preparation time is not finite and >= 0")
    total = np.maximum(g, c) + d + prep
    if not (np.isfinite(total).all() and (total > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a frame cost is not finite and positive")
    return total


def pct_faster(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"
