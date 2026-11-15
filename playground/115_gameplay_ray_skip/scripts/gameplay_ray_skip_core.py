"""
Idea 115 (gameplay raycasts that reuse idea 103's subtree skip): the gate sentence, its note, its GateSpec, the arm names,
the seeded gameplay targets, the removal rule of a group, the two reported ablations, the tool's header and trace checks
and the network-must-decide guard. Numbers in, numbers out; numpy only, no import of another idea (only the engine's
gate_spec, as idea 103's ray_core does). The random draw happens only in split_targets (repo rule 9).
Plan: .ignore/implementation/plan_gameplay_ray_skip.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim, declared by the owner in round 51), its note
                                  and its GateSpec
    SEGMENT_END, RAYS             the query segment stops at this fraction of its length; the queries per view (plan 3)
    arm_names, gameplay_arm       the gate arms of one view: full, full_b and gameplay_seed<S> (one per seed)
    ablation_arm, all_arm_names   the reported ablations: distance_seed<S> and constant_seed<S> (never gated)
    split_targets                 the seeded gameplay targets: RAYS group centroids drawn without replacement (rule 9)
    removed_groups                per group, 1 = remove when its keep probability is below tau (plan 3, the skip rule)
    distance_probs                ablation: per view, the groups nearest the camera kept, as many removed as the network removes
    constant_probs                ablation: the network's mean keep probability per group, the same on every view
    blocked                       reference answer of one segment: blocked when the closest hit lies before its end
    tool_header_problems          the tool's '#' header keys and values checked (power, order rule, warmup, repeats, queries)
    learned_arm_problems          the network-must-decide guard (owner, round 51): same on every view, keeps or drops
                                  everything, skips nothing, or keeps under 90 % of the full arm's blocked answers
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Mapping, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). The owner declared it
# in round 51 after the pre-run audit ("READY AFTER FIXES; keep the declared gate").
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
DECLARED = ("Gate declared 2026-11-13 by the owner (round 51, after the pre-run audit: READY AFTER FIXES, keep the declared "
            "gate; plan_gameplay_ray_skip.md section 2)")

UNITS_EXPECTED = 3
SEGMENT_END = 0.99  # the segment from the camera stops short of its target, so the target's own surface never blocks it
RAYS = 512          # gameplay queries per view (plan section 3)
TRACE_COLUMNS = ("view", "arm", "rays", "nodes_visited", "ns_median", "ns_min", "changed_hits", "removed_tris",
                 "blocks_off", "hits")
ABLATIONS = ("distance", "constant")
BLOCKED_SHARE_MIN = 0.9  # a skip arm keeps at least this share of the full arm's blocked answers (plan section 3)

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
          "read before the gate; the distance and constant ablations, the nodes visited and the line-of-sight answers that "
          "change (holes) are reported, never gated")

ARM_FULL = "full"
ARM_FULL_B = "full_b"


def gameplay_arm(seed: Any) -> str:
    return f"gameplay_seed{int(seed)}"


def ablation_arm(kind: str, seed: Any) -> str:
    if kind not in ABLATIONS:
        raise ValueError(f"unknown ablation {kind!r}")
    return f"{kind}_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The gate arms the tool times for every view: the two full walks (the A/A pair), then one gameplay arm per seed."""
    return [ARM_FULL, ARM_FULL_B, *(gameplay_arm(s) for s in seeds)]


def all_arm_names(seeds: Sequence[Any]) -> List[str]:
    """Every arm the tool times: the gate arms, then the two ablations for each seed (reported, never gated)."""
    return [*arm_names(seeds), *(ablation_arm(k, s) for s in seeds for k in ABLATIONS)]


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


def distance_probs(centroids: Any, cameras: Any, removed: Any, removable: Any = None) -> np.ndarray:
    """Ablation 'distance' (reported only): (V, G) float32 keep probabilities, 1 for a kept group and 0 for a removed one
    (the tool's tau for it is 0.5). On each view the removable groups farthest from the camera are removed, as many as the
    network removes on that view (`removed`, (V, G) of 0/1, the network's effective removal), so the two arms remove the
    same number of groups per view. `removable` (G,) bool: only those groups can be removed (idea 79's MarkGroupRemoval keeps
    the others); all are removable when None. ValueError for a shape mismatch or a non-finite centroid or camera."""
    c = np.asarray(centroids, np.float64)
    cam = np.asarray(cameras, np.float64)
    rm = np.asarray(removed, np.int64)
    if c.ndim != 2 or c.shape[1] != 3 or not np.isfinite(c).all():
        raise ValueError(f"centroids must be finite (G, 3), got {c.shape}")
    if cam.ndim != 2 or cam.shape[1] != 3 or not np.isfinite(cam).all():
        raise ValueError(f"cameras must be finite (V, 3), got {cam.shape}")
    if rm.ndim != 2 or rm.shape != (cam.shape[0], c.shape[0]):
        raise ValueError(f"removed must be (V, G) = {(cam.shape[0], c.shape[0])}, got {rm.shape}")
    ok = np.ones(c.shape[0], bool) if removable is None else np.asarray(removable, bool).reshape(-1)
    if ok.shape != (c.shape[0],):
        raise ValueError(f"removable must be (G,) = {(c.shape[0],)}, got {ok.shape}")
    out = np.ones(rm.shape, np.float32)
    for v in range(rm.shape[0]):
        n = int(rm[v].sum())
        if n == 0:
            continue
        if n > int(ok.sum()):
            raise ValueError(f"view {v} removes {n} groups but only {int(ok.sum())} are removable")
        d = np.linalg.norm(c - cam[v], axis=1)
        d = np.where(ok, d, -np.inf)  # the non-removable groups sort last and are never picked
        far = np.argsort(-d, kind="stable")[:n]  # the n farthest removable groups; ties by index
        out[v, far] = 0.0
    return out


def constant_probs(probs: Any) -> np.ndarray:
    """Ablation 'constant' (reported only): the network's keep probability averaged over the views, per group, the same
    row on every view, (V, G) float32. The tool applies the network's tau to it. ValueError for a non-2-D or non-finite
    input, or a value outside [0, 1]."""
    p = np.asarray(probs, np.float64)
    if p.ndim != 2 or p.shape[0] == 0 or not np.isfinite(p).all() or ((p < 0.0) | (p > 1.0)).any():
        raise ValueError("probs must be a finite (V, G) array in [0, 1]")
    mean = p.mean(axis=0)
    return np.tile(mean.astype(np.float32), (p.shape[0], 1))


def blocked(closest_t: Any, prim: Any, no_hit: int) -> np.ndarray:
    """(R,) bool: the reference answer of each segment. Blocked when a triangle was hit (prim != no_hit) at a distance t
    below 1, the segment's own end. `closest_t` and `prim` are the tool's per-segment outputs of one pass."""
    t = np.asarray(closest_t, np.float64).reshape(-1)
    p = np.asarray(prim, np.int64).reshape(-1)
    if t.shape != p.shape:
        raise ValueError(f"closest_t {t.shape} and prim {p.shape} must match")
    return (p != int(no_hit)) & (t < 1.0)


TOOL_HEADER_KEYS = ("power_start", "power_end", "allow_battery", "order_seed", "warmup", "repeats", "queries",
                    "passes_per_sample", "adjacent_same_arm", "walk_mismatches")


def tool_header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, queries: int,
                         passes: int, allow_battery: bool) -> List[str]:
    """Every problem with the tool's '#' header (the keys nosp_x115_gameplay_ray_skip.cpp writes). Empty when as asked: the
    order rule kept (adjacent_same_arm 0), the walk agrees with tinybvh's own Intersect (the count is checked by the flow
    against its tolerance), and the power was AC (unless --allow-battery)."""
    missing = [k for k in TOOL_HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("queries", queries),
                      ("passes_per_sample", passes)):
        if str(header[key]).strip() != str(int(want)):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if str(header["allow_battery"]).strip() != ("1" if allow_battery else "0"):
        problems.append(f"allow_battery {header['allow_battery']!r}, expected {'1' if allow_battery else '0'}")
    if str(header["adjacent_same_arm"]).strip() != "0":
        problems.append(f"adjacent_same_arm {header['adjacent_same_arm']!r}: the order rule was broken")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if str(header[key]).strip() != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def removal_problems(removed: Any) -> List[str]:
    """The part of the network-must-decide guard that needs only the network's output (checked before any timing,
    pre-build checklist item 7): the same removal on every view, every group removed, or no group removed."""
    rm = np.asarray(removed, np.int64)
    if rm.ndim != 2 or rm.shape[0] == 0 or rm.shape[1] == 0:
        raise ValueError(f"removed must be a non-empty (V, G) array, got {rm.shape}")
    problems: List[str] = []
    if rm.shape[0] > 1 and bool((rm == rm[0]).all()):
        problems.append("the same removal on every view (the network's output does not depend on the view)")
    if bool(rm.all()):
        problems.append("drops every group on every view")
    elif not bool(rm.any()):
        problems.append("keeps every group on every view (removes nothing)")
    return problems


def learned_arm_problems(removed: Any, blocks_off: Any, hits_skip: Any, hits_full: Any) -> List[str]:
    """The network-must-decide guard (owner, round 51, item 3), for one learned arm on one mesh and seed. Every problem as
    text; empty when the network made a real choice. `removed` is (V, G) 0/1 (the groups the arm removes on each view);
    `blocks_off`, `hits_skip` and `hits_full` are (V,) counts (tree blocks skipped, blocked queries of the skip arm and of
    the full arm). Problems: the same removal on every view; every group removed or every group kept on every view; no
    subtree skipped on any view (nothing changes beyond the baseline); the full arm blocks no query at all (nothing to keep);
    the skip arm keeps under 90 % of the full arm's blocked answers (fast for a wrong reason)."""
    rm = np.asarray(removed, np.int64)
    if rm.ndim != 2 or rm.shape[0] == 0 or rm.shape[1] == 0:
        raise ValueError(f"removed must be a non-empty (V, G) array, got {rm.shape}")
    problems: List[str] = []
    if rm.shape[0] > 1 and bool((rm == rm[0]).all()):
        problems.append("the same removal on every view (the network's output does not depend on the view)")
    if bool(rm.all()):
        problems.append("drops every group on every view")
    elif not bool(rm.any()):
        problems.append("keeps every group on every view (removes nothing)")
    if int(np.asarray(blocks_off, np.int64).sum()) == 0:
        problems.append("skips no subtree on any view (changes nothing beyond the baseline)")
    full = int(np.asarray(hits_full, np.int64).sum())
    skip = int(np.asarray(hits_skip, np.int64).sum())
    if full == 0:
        problems.append("the full arm blocks no query on any view (nothing to keep)")
    elif skip < BLOCKED_SHARE_MIN * full:
        problems.append(f"keeps {skip / full:.3f} of the full arm's blocked answers (< {BLOCKED_SHARE_MIN})")
    return problems
