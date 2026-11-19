"""
Idea 145 (owner request 2026-11-17): idea 132's bucket table (a precomputed strip of hidden groups) against live GPU
occlusion culling, both with hardware back-face culling, whole frame. The gate sentence, its GateSpec, the arm names, the
frame cost and the mask conversion. Numbers in, numbers out; numpy only (and the shared gate_spec).
Plan: .ignore/implementation/plan_table_vs_live_occlusion.md sections 1-3.

    GATE, DECLARED, GATE_SPEC   the gate (plan section 2) and its GateSpec, one row per size tier
    DRAW_COLUMNS                the tool's draw.csv layout (plan section 3)
    table_arm, net_arm          the arm names of one seed
    keep_from_remove            idea 100 / 132 viewmask (1 = remove the group) -> the tool's mask (1 = draw the group)
    frame_cost                  per view max(GPU, CPU) ns per draw, plus a decision time per frame
    pct_faster                  a ratio as "x % faster / slower" for the reports
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes and its held-out far cap "
        "views, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the "
        "frame cost of idea 132's bucket table (its any-view-keeps group mask for the view, drawn as merged ranges of one "
        "resident buffer with one multi-draw, plus idea 132's recorded lookup time) / the same sum for live GPU occlusion "
        "culling (a depth pre-pass of the previous view's visible groups, one GL_ANY_SAMPLES_PASSED box query per group, or "
        "per cluster of 16 consecutive groups, front to back, each drawn under conditional rendering, no CPU read-back; "
        "per mesh the faster of the two by pooled sum) < 1, and the upper end of its 95 % "
        "bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, "
        "< 1. Both arms use the GPU's hardware back-face culling; the frame cost of a view is max(GPU time, CPU time) per "
        "draw, every draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two "
        "uploads) must be within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if "
        "the renderer is not the RTX 3080. Holes (visible groups the table removes), the share of groups drawn, the whole "
        "mesh with back-face culling only and idea 100's every-frame network are reported only.")
DECLARED = ("Gate declared 2026-11-17 by the main session from the owner's goal (\"network optimised strip of back faces "
            "and occluded parts vs on-the-fly occlusion culling and back-face culling = win\") and the owner's two "
            "multiple-choice answers (live baseline: GPU occlusion queries as idea 101; back faces: hardware culling on "
            "both sides), before any run (plan_table_vs_live_occlusion.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_live", "<", 1.0), Criterion("ci_upper_vs_live", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="live GPU occlusion culling (depth pre-pass, one box query per group, conditional rendering) with hardware "
             "back-face culling, whole frame, on the same views, timed in the same rounds",
    notes="one row per size tier: the median over the tier's 3 merged meshes of each mesh's worst-seed pooled ratio "
          "(table frame cost) / (live frame cost), with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control "
          "(full_b / full) is read before the gate; holes, groups drawn, the whole mesh and the network are reported")

LIVE = "live"
LIVE_ARMS: Tuple[str, ...] = ("live", "live16")  # one query per group; one per 16 consecutive groups
LIVE_TOKENS: Tuple[str, ...] = ("live=live", "live16=live:16")
ARMS_FIXED: Tuple[str, ...] = ("full", "full_b")
DRAW_COLUMNS: Tuple[str, ...] = ("view", "entry", "arm", "kept_triangles", "median_ns", "min_ns", "ranges", "cpu_ns",
                                 "queries", "visible_groups")


def table_arm(seed: Any) -> str:
    return f"table_seed{int(seed)}"


def net_arm(seed: Any) -> str:
    return f"net_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> list:
    """Every arm of one run, in the draw.csv sense (the tool adds full and full_b itself)."""
    return [*ARMS_FIXED, *LIVE_ARMS, *[table_arm(s) for s in seeds], *[net_arm(s) for s in seeds]]


def keep_from_remove(remove: Any, views: int, groups: int) -> np.ndarray:
    """(views, groups) uint8, 1 = draw the group, from a viewmask of idea 100 / idea 132 (1 = remove the group).
    ValueError when the size is not views x groups or a byte is not 0 or 1."""
    r = np.asarray(remove, np.uint8).reshape(-1)
    if r.size != int(views) * int(groups):
        raise ValueError(f"viewmask has {r.size} bytes, expected {views} x {groups}")
    if np.setdiff1d(np.unique(r), np.asarray([0, 1], np.uint8)).size:
        raise ValueError("viewmask bytes must be 0 or 1")
    return (1 - r).astype(np.uint8).reshape(int(views), int(groups))


def faster_live(sums: Any) -> str:
    """The live arm with the smaller total frame cost on a mesh ({arm: per-direction sums}); ties take the first of
    LIVE_ARMS. The gate's baseline per mesh: the stronger live culler (declared before the run)."""
    best, best_total = "", float("inf")
    for arm in LIVE_ARMS:
        total = float(np.sum(sums[arm]))
        if total < best_total:
            best, best_total = arm, total
    if not best:
        raise ValueError("no live arm has a finite total")
    return best


def frame_cost(gpu_ns: Any, cpu_ns: Any, decision_ns: float = 0.0, arm: str = "") -> np.ndarray:
    """Per view: max(GPU ns, CPU ns) per draw (the slower side bounds a pipelined frame) + the decision ns per frame.
    float64. ValueError on a shape mismatch, a negative decision time, or a value that is not finite and positive."""
    g = np.asarray(gpu_ns, np.float64)
    c = np.asarray(cpu_ns, np.float64)
    if g.shape != c.shape:
        raise ValueError(f"arm {arm!r}: GPU {g.shape} and CPU {c.shape} differ")
    d = float(decision_ns)
    if not np.isfinite(d) or d < 0.0:
        raise ValueError(f"arm {arm!r}: decision time {decision_ns!r} is not finite and >= 0")
    total = np.maximum(g, c) + d
    if not (np.isfinite(total).all() and (total > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a frame cost is not finite and positive")
    return total


def pct_faster(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"
