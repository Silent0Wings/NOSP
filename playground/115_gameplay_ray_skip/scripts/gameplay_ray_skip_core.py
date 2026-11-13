"""
Idea 115 (gameplay raycasts that reuse idea 103's subtree skip): the gate sentence, its note, its GateSpec, the arm names,
the seeded gameplay targets and the removal rule of a group. Numbers in, numbers out; numpy only, no import of another
idea (only the engine's gate_spec, as idea 103's ray_core does). The random draw happens only in split_targets (repo rule 9).
Plan: .ignore/implementation/plan_gameplay_ray_skip.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC     the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    SEGMENT_END, RAYS             the query segment stops at this fraction of its length; the queries per view (plan 3)
    arm_names, gameplay_arm       the arms of one view: full, full_b and gameplay_seed<S> (one per seed)
    split_targets                 the seeded gameplay targets: RAYS group centroids drawn without replacement (rule 9)
    removed_groups                per group, 1 = remove when its keep probability is below tau (plan 3, the skip rule)
    blocked                       reference answer of one segment: blocked when the closest hit lies before its end
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's "
        "meshes of the pooled single-thread time of 512 gameplay line-of-sight queries per view (a segment from the view's "
        "camera to each of 512 seeded targets on the mesh, stopped at 99 % of its length, closest hit through idea 103's "
        "BVH8_CPU walk) with idea 103's network's disabled nodes skipped / the same walk with no node skipped (the usual "
        "closest-hit BVH walk over the full mesh) < 1, and the upper end of its 95 % bootstrap CI over whole directions "
        "(10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control "
        "(two copies of the tree, each walked with no node skipped) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Line-of-sight "
        "answers that change (blocked becomes clear or the reverse) are reported only.")
DECLARED = ("PROPOSED 2026-11-13, not yet confirmed by the owner (plan_gameplay_ray_skip.md section 2)")

UNITS_EXPECTED = 3
SEGMENT_END = 0.99  # the segment from the camera stops short of its target, so the target's own surface never blocks it
RAYS = 512          # gameplay queries per view (plan section 3)

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the usual closest-hit BVH walk over the full mesh with no node skipped (the same code path as the learned arm, "
             "the same queries and the same timed rounds)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (single-thread line-of-sight walk with idea 103's network's disabled nodes skipped) / (the same walk "
          "with no node skipped), with a percentile CI from resampling the shared cap direction ids jointly across the tier's "
          "meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, the same statistic) is "
          "read before the gate; the nodes visited and the line-of-sight answers that change (holes) are reported, never gated")

ARM_FULL = "full"
ARM_FULL_B = "full_b"


def gameplay_arm(seed: Any) -> str:
    return f"gameplay_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool times for every view: the two full walks (the A/A pair), then one gameplay arm per seed."""
    return [ARM_FULL, ARM_FULL_B, *(gameplay_arm(s) for s in seeds)]


def split_targets(centroids: Any, count: int, seed: int) -> np.ndarray:
    """(count, 3) float32: the gameplay targets, `count` of the group centroids (G, 3) drawn without replacement by a
    generator seeded with `seed`, in draw order. Deterministic for a seed and a centroid list. ValueError for a count that
    is below 1 or above G, or a centroid array that is not (G, 3) and finite."""
    c = np.asarray(centroids, np.float64)
    if c.ndim != 2 or c.shape[1] != 3 or c.shape[0] == 0:
        raise ValueError(f"centroids must be a non-empty (G, 3) array, got {c.shape}")
    if not np.isfinite(c).all():
        raise ValueError("a centroid is not finite")
    n = int(count)
    if n < 1 or n > c.shape[0]:
        raise ValueError(f"count {count} is outside 1..{c.shape[0]}")
    rng = np.random.default_rng(int(seed))
    pick = rng.choice(c.shape[0], size=n, replace=False)
    return c[pick].astype(np.float32)


def removed_groups(group_prob: Any, tau: float) -> np.ndarray:
    """(G,) uint8: 1 where the group's keep probability is below tau (the group is removed), 0 where it is kept. The tool
    applies it through idea 79's removal (MarkGroupRemoval, which keeps non-removable groups) and idea 103's skip bytes.
    ValueError for a non-finite tau, or probabilities that are not finite or outside [0, 1]."""
    p = np.asarray(group_prob, np.float64).reshape(-1)
    t = float(tau)
    if not np.isfinite(t):
        raise ValueError(f"tau must be finite, got {tau!r}")
    if not (np.isfinite(p).all() and ((p >= 0.0) & (p <= 1.0)).all()):
        raise ValueError("a group keep probability is not finite or not in [0, 1]")
    return (p < t).astype(np.uint8)


def blocked(closest_t: Any, prim: Any, no_hit: int) -> np.ndarray:
    """(R,) bool: the reference answer of each segment. Blocked when a triangle was hit (prim != no_hit) at a distance t
    below 1, the segment's own end. `closest_t` and `prim` are the tool's per-segment outputs of one pass."""
    t = np.asarray(closest_t, np.float64).reshape(-1)
    p = np.asarray(prim, np.int64).reshape(-1)
    if t.shape != p.shape:
        raise ValueError(f"closest_t {t.shape} and prim {p.shape} must match")
    return (p != int(no_hit)) & (t < 1.0)
