"""
Idea 109 (shadow-caster culling learned from the light view): the gate sentence, its note, its GateSpec, the synthetic
light poses, the light features, the threshold rule and the shadow-mask rows. Numbers in, numbers out; numpy only, no import
of another idea (the walk is passed in by the flow, as idea 100's walk_batch).
Plan: .ignore/implementation/plan_shadow_caster_culling.md sections 2, 3.2, 3.4 and 3.5.

    GATE, DECLARED, GATE_SPEC       the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_light_poses               the deterministic synthetic light poses (plan 3.2), one row per pose
    light_features                  the 5 network inputs per light pose (plan 3.4)
    choose_threshold                the largest tau whose walk drops at most `budget` of the visible groups (plan 3.4)
    shadow_mask_rows                the (views, G) uint8 rows the draw reads, 1 = drawn into the shadow map (plan 3.5)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim. PROPOSED: the owner confirms or changes it by multiple choice before any run.
# One string, split across literals only for line length.
GATE = ("for every size tier of idea 95 where a mesh applies (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the "
        "held-out light poses (split_light_poses, seed 20261114, distance shells 2, 4 and 8), taking each mesh's worst of 3 "
        "seeds: the median over the tier's meshes of the pooled sum over light poses of the GPU time of the shadow-map pass "
        "drawing the learned kept mesh (its kept tree nodes' groups, from the shadow-caster network at the light pose) / the "
        "same pass drawing the light-frustum culled mesh (every group's box tested exactly against the light's view frustum "
        "at the pose, the usual engine technique for shadow casters) < 1, and the upper end of its 95 % bootstrap CI over "
        "whole light directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, "
        "a pooled A/A control (two separate uploads of the full mesh, drawn in the same rounds) must have a CI half-width of "
        "at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer "
        "is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Shadow-map differences (light-visible groups "
        "dropped by the network) are reported only.")
DECLARED = ("Gate PROPOSED 2026-11-13 by the main session; not yet confirmed by the owner "
            "(plan_shadow_caster_culling.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_lightfrustum", "<", 1.0), Criterion("ci_upper_vs_lightfrustum", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="exact light-frustum culling of every group's box at the light pose (arm lightfrustum, drawn in the same "
             "rounds on the same light poses)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (shadow-caster network kept mesh) / (exact light-frustum kept mesh), with a percentile CI from "
          "resampling the shared light direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed "
          "20261109); the tier's pooled A/A control (full_b / full, the same statistic) is read before the gate; the walk's "
          "nodes tested, the ONNX inference time per light pose, the kept triangles and the hole shares are reported, never "
          "gated")


# -- synthetic light poses (plan 3.2) ----------------------------------------------------------------------------------

def _rotation(rng: np.random.Generator) -> np.ndarray:
    """A uniform random rotation (QR of a Gaussian matrix, sign fixed so the result is a proper rotation)."""
    q, r = np.linalg.qr(rng.normal(size=(3, 3)))
    q = q * np.sign(np.diag(r))
    if np.linalg.det(q) < 0:
        q[:, 0] = -q[:, 0]
    return q


def split_light_poses(rig_centre: Sequence[float], unit_radius: float, shells: Sequence[float], directions: int,
                      seed: int, split: str) -> List[Dict[str, Any]]:
    """Deterministic synthetic light poses: `directions` points on a golden-spiral sphere (no random draw), rotated once by a
    rotation from numpy's default_rng(seed); each direction at each shell (shell x unit_radius from the rig centre). Row order:
    shell-major, then direction. Every row: pose, split, shell, direction_id, x, y, z (the light position; the light aims at
    the rig centre). ValueError for fewer than one direction or a non-positive radius."""
    if directions < 1:
        raise ValueError("directions must be at least 1")
    if not unit_radius > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius}")
    centre = np.asarray(rig_centre, np.float64).reshape(3)
    golden = np.pi * (3.0 - np.sqrt(5.0))
    i = np.arange(directions, dtype=np.float64)
    z = 1.0 - 2.0 * (i + 0.5) / directions
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    dirs = np.stack([r * np.cos(golden * i), r * np.sin(golden * i), z], axis=1)
    dirs = dirs @ _rotation(np.random.default_rng(seed)).T
    rows: List[Dict[str, Any]] = []
    pose = 0
    for shell in shells:
        for k in range(directions):
            p = centre + float(shell) * float(unit_radius) * dirs[k]
            rows.append({"pose": pose, "split": split, "shell": float(shell), "direction_id": k,
                         "x": float(p[0]), "y": float(p[1]), "z": float(p[2])})
            pose += 1
    return rows


# -- network inputs and the threshold (plan 3.4) -------------------------------------------------------------------------

def light_features(light_xyz: Any, rig_centre: Sequence[float], unit_radius: float) -> np.ndarray:
    """(V, 5) float32: unit(light - rig) (3), log(|light - rig| / unit_radius), and 1.0 (bias). ValueError for a light at the
    rig centre, a non-finite position or a non-positive radius."""
    if not unit_radius > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius}")
    p = np.asarray(light_xyz, np.float64)
    if p.ndim != 2 or p.shape[1] != 3:
        raise ValueError(f"light positions must be (V, 3), got {p.shape}")
    if not np.isfinite(p).all():
        raise ValueError("a light position is not finite")
    d = p - np.asarray(rig_centre, np.float64).reshape(1, 3)
    norm = np.linalg.norm(d, axis=1)
    if (norm <= 0.0).any():
        raise ValueError("a light sits at the rig centre; its direction is undefined")
    out = np.empty((p.shape[0], 5), np.float32)
    out[:, :3] = d / norm[:, None]
    out[:, 3] = np.log(norm / float(unit_radius))
    out[:, 4] = 1.0
    return out


WalkFn = Callable[[Any, float, Any], Tuple[np.ndarray, np.ndarray]]


def hidden_share(kept: Any, visible: Any) -> float:
    """Pooled share of the visible groups that the walk dropped: dropped visible / all visible, over every light pose.
    0.0 when no group is visible anywhere."""
    vis = np.asarray(visible, bool)
    kept = np.asarray(kept, bool)
    if vis.shape != kept.shape:
        raise ValueError(f"kept {kept.shape} and visible {vis.shape} differ")
    total = int(np.count_nonzero(vis))
    if total == 0:
        return 0.0
    return float(np.count_nonzero(vis & ~kept)) / total


def choose_threshold(keep_prob: Any, visible: Any, tree: Any, budget: float, walk: WalkFn) -> float:
    """The largest tau whose walk drops at most `budget` of the visible groups (pooled, plan 3.4). The drop share never falls
    as tau rises, so a bisection over the sorted distinct probabilities (and 0.0) finds it. `walk(keep_prob, tau, tree)`
    returns (kept (V, G) bool, nodes_tested (V,)); it is idea 100's walk_batch, passed in. A tau of 0.0 keeps every node,
    so it is always feasible when the budget is at least 0; ValueError for a negative budget or a shape mismatch."""
    if budget < 0.0:
        raise ValueError(f"budget must be >= 0, got {budget}")
    kp = np.asarray(keep_prob, np.float64)
    if kp.ndim != 2:
        raise ValueError(f"keep_prob must be (V, N), got {kp.shape}")
    cands = np.unique(np.concatenate([[0.0], kp.ravel()]))
    lo, hi = 0, len(cands) - 1  # cands[lo] is always feasible (every node kept)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        kept, _ = walk(kp, float(cands[mid]), tree)
        if hidden_share(kept, visible) <= budget:
            lo = mid
        else:
            hi = mid - 1
    return float(cands[lo])


def shadow_mask_rows(kept: Any) -> np.ndarray:
    """(V, G) uint8, 1 = the group is drawn into the shadow map at that light pose. ValueError when not two-dimensional."""
    k = np.asarray(kept, bool)
    if k.ndim != 2:
        raise ValueError(f"kept must be (V, G), got {k.shape}")
    return k.astype(np.uint8)
