"""
Idea 103 (ray tracing that skips the BVH subtrees the camera's rays will miss): the gate sentence, its note, its GateSpec,
the arm names, the per-group keep probabilities, the reference rule of a disabled BVH8 node and the tool's trace rows.
Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 100's node_core
does). No random draw happens in this module (repo rule 9: draws only in functions named split_*).
Plan: .ignore/implementation/plan_occlusion_ray_subtree_skip.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the gate sentence (plan section 2, verbatim, declared by the owner in round 50), its
                                   note and its GateSpec
    arm_names, skip_arm            the arms of one view: full, full_b and skip_seed<S> (one per seed)
    train_seed_of                  the seed a network record was trained with (idea 136's train_seed, else the key)
    group_probs                    per view, each idea 79 group's keep probability: that of the tree leaf holding it
    disabled_nodes                 reference rule of the tool's per-node bit (plan section 3): every group under the node
                                   has keep probability below tau
    timing_arguments               the tool's arguments after the mesh, exactly the flags nosp_x103_ray_skip.cpp accepts
    tool_header_problems           the tool's '#' header checked: power, order rule, warmup, repeats, rays, battery
    TRACE_COLUMNS, read_trace_rows the tool's PREFIX_trace.csv body rows, columns and types checked
    trace_problems                 one row per (view, arm) asked for, the ray count and the value ranges
    trace_series, hole_share       per-view values of one arm; the holes (rays whose closest hit changes), reported only
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Declared by the
# owner in round 50, before any run.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled single-thread time of tracing idea 79's "
        "64 x 64 primary rays of the view through the full mesh's BVH8_CPU (tinybvh, as idea 86) with the network's disabled "
        "nodes skipped / the same walk with no node skipped < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled "
        "A/A control (two copies of the tree) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, "
        "else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes. Rays whose closest hit "
        "changes are reported only (holes).")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(plan_occlusion_ray_subtree_skip.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same walk over the full mesh's BVH8_CPU with no node skipped, the same rays and the same timed rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (single-thread walk with the network's disabled nodes skipped) / (the same walk with no node "
          "skipped), with a percentile CI from resampling the shared cap direction ids jointly across the tier's meshes "
          "(idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, the same statistic) is read "
          "before the gate; the nodes visited, the rays whose closest hit changes (holes) and the network's inference time "
          "are reported, never gated")

ARM_FULL = "full"
ARM_FULL_B = "full_b"
TRACE_COLUMNS = ("view", "arm", "rays", "nodes_visited", "ns_median", "ns_min", "changed_hits", "removed_tris",
                 "blocks_off", "hits")
_POSITIVE_VALUES = ("ns_median", "ns_min")  # times: finite and above zero; the counts: finite and not negative


def skip_arm(seed: Any) -> str:
    return f"skip_seed{int(seed)}"


def train_seed_of(rec: Mapping[str, Any], seed: Any) -> int:
    """The seed idea 136 trained a network record with. Idea 136 keeps the original seed as the key (paths, seeds list)
    and records a retrained network's seed as train_seed (T100k_1, seed 1337: train seed 1340); a record without
    train_seed was trained with its key seed. Any split or tau recomputed from the seed must use this value."""
    return int(rec.get("train_seed", int(seed)))


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool times for every view: the two full walks (the A/A pair), then one skip arm per seed."""
    return [ARM_FULL, ARM_FULL_B, *(skip_arm(s) for s in seeds)]


def group_probs(node_keep: Any, tree: Any) -> np.ndarray:
    """(V, G) float32: each idea 79 group's keep probability: the smallest keep probability on the path from the root to the
    tree leaf that holds the group (idea 100's walk drops a whole subtree). `node_keep` is (V, N) over the tree's nodes (idea 100's network output, plan section 3); `tree` is idea 100's
    Tree (its left, right and group arrays are read; a leaf has left -1). ValueError for a shape mismatch, a leaf set that
    does not hold each group 0..G-1 once, or a probability outside [0, 1]."""
    kp = np.asarray(node_keep, np.float64)
    left = np.asarray(tree.left, np.int64)
    group = np.asarray(tree.group, np.int64)
    n = int(left.shape[0])
    if kp.ndim != 2 or kp.shape[1] != n:
        raise ValueError(f"node_keep must be (V, {n}), got {kp.shape}")
    leaves = np.flatnonzero(left < 0)
    groups = group[leaves]
    if not np.array_equal(np.sort(groups), np.arange(leaves.size)):
        raise ValueError("the tree's leaves do not hold each group 0..G-1 exactly once")
    # The smallest probability on the leaf's path from the root: idea 100's walk drops a whole subtree at a node below tau,
    # so a group is kept only when every node above it is (main session, round 50). Nodes are breadth-first, parents first.
    right = np.asarray(tree.right, np.int64)
    path = kp.copy()
    for k in range(n):
        for c in (left[k], right[k]):
            if c >= 0:
                path[:, c] = np.minimum(path[:, c], path[:, k])
    out = np.empty((kp.shape[0], leaves.size), np.float64)
    out[:, groups] = path[:, leaves]
    if not (np.isfinite(out).all() and ((out >= 0.0) & (out <= 1.0)).all()):
        raise ValueError("a group keep probability is not finite or not in [0, 1]")
    return out.astype(np.float32)


def disabled_nodes(group_prob: Any, node_groups: Sequence[Any], tau: float) -> np.ndarray:
    """(N,) bool, the reference rule of the tool's per-node bit: node k is disabled when every group under it has keep
    probability below tau. `node_groups[k]` lists the group indices under BVH node k (the groups of its triangles). A node
    with no group, a group index outside the probabilities or a non-finite tau is a ValueError."""
    p = np.asarray(group_prob, np.float64).reshape(-1)
    t = float(tau)
    if not np.isfinite(t):
        raise ValueError(f"tau must be finite, got {tau!r}")
    out = np.zeros(len(node_groups), bool)
    for k, groups in enumerate(node_groups):
        g = np.asarray(groups, np.int64).reshape(-1)
        if g.size == 0:
            raise ValueError(f"node {k} has no group under it")
        if int(g.min()) < 0 or int(g.max()) >= p.size:
            raise ValueError(f"node {k} names a group outside 0..{p.size - 1}")
        out[k] = bool((p[g] < t).all())
    return out


TOOL_HEADER_KEYS = ("power_start", "power_end", "allow_battery", "order_seed", "warmup", "repeats", "rays_per_side")


def timing_arguments(*, max_group: int, poses: Any, view_rows: Any, out: Any, rays: int, fovy: float, warmup: int,
                     repeats: int, order_seed: int, skip_arms: Sequence[Any], allow_battery: bool) -> List[str]:
    """The tool's arguments after the mesh (nosp_x103_ray_skip.cpp, SetArg and ValidateArgs): every flag it requires, then one
    '--probs NAME=PATH' and one '--tau NAME=X' per skip arm, given as (name, path, tau). No target, shell, direction, margin,
    width, height or arm flag: the tool has none of them. `rays` is the side of the grid (16..128), not a pixel count."""
    args = ["--max-group", str(int(max_group)), "--poses", str(poses), "--view-rows", str(view_rows),
            "--rays", str(int(rays)), "--fovy", f"{float(fovy):.17g}", "--warmup", str(int(warmup)),
            "--repeats", str(int(repeats)), "--order-seed", str(int(order_seed)), "--out", str(out)]
    for name, path, tau in skip_arms:
        args += ["--probs", f"{name}={path}", "--tau", f"{name}={float(tau):.17g}"]
    if allow_battery:
        args.append("--allow-battery")
    return args


def tool_header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, rays_side: int,
                         allow_battery: bool) -> List[str]:
    """Every problem with the tool's '#' header keys (the keys the tool writes; it has no renderer, vendor or
    adjacent_same_mesh line). Empty when the header is as asked. The renderer check is G.renderer_problem, in the flow."""
    missing = [k for k in TOOL_HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("rays_per_side", rays_side)):
        if str(header[key]).strip() != str(int(want)):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if str(header["allow_battery"]).strip() != ("1" if allow_battery else "0"):
        problems.append(f"allow_battery {header['allow_battery']!r}, expected {'1' if allow_battery else '0'}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if str(header[key]).strip() != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def _int(text: Any, where: str) -> int:
    try:
        return int(str(text).strip())
    except ValueError as exc:
        raise ValueError(f"{where}: {text!r} is not an integer") from exc


def _float(text: Any, where: str) -> float:
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"{where}: {text!r} is not a number") from exc


def read_trace_rows(body: Sequence[str]) -> List[Dict[str, Any]]:
    """The body lines of PREFIX_trace.csv (the '#' header lines are removed by the caller): typed rows. The columns must be
    TRACE_COLUMNS in this order; ValueError otherwise, and for a value that does not parse."""
    reader = csv.DictReader(list(body))
    if tuple(reader.fieldnames or ()) != TRACE_COLUMNS:
        raise ValueError(f"trace columns {list(reader.fieldnames or [])} are not {list(TRACE_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        where = f"trace row view {r.get('view')!r} arm {r.get('arm')!r}"
        rows.append({"view": _int(r["view"], where), "arm": r["arm"], "rays": _int(r["rays"], where),
                     "nodes_visited": _int(r["nodes_visited"], where), "ns_median": _float(r["ns_median"], where),
                     "ns_min": _float(r["ns_min"], where), "changed_hits": _int(r["changed_hits"], where),
                     "removed_tris": _int(r["removed_tris"], where), "blocks_off": _int(r["blocks_off"], where),
                     "hits": _int(r["hits"], where)})
    return rows


def trace_problems(rows: Sequence[Dict[str, Any]], views: Sequence[int], arms: Sequence[str], rays: int) -> List[str]:
    """Every problem with the tool's rows, as text (empty when the rows are as asked): exactly one row for every (view, arm)
    asked for and no other, `rays` rays per row, times finite with ns_min no larger than ns_median, at least one node
    visited per ray, and changed_hits between 0 and the ray count."""
    want = {(int(v), str(a)) for v in views for a in arms}
    seen: Dict[tuple, Dict[str, Any]] = {}
    problems: List[str] = []
    for r in rows:
        key = (int(r["view"]), str(r["arm"]))
        if key in seen:
            problems.append(f"view {key[0]} arm {key[1]} is repeated")
        seen[key] = r
    extra = sorted(set(seen) - want)
    missing = sorted(want - set(seen))
    if extra:
        problems.append(f"rows that were not asked for: {extra[:5]}")
    if missing:
        problems.append(f"missing rows: {missing[:5]}")
    for key in sorted(set(seen) & want):
        r = seen[key]
        where = f"view {key[0]} arm {key[1]}"
        if int(r["rays"]) != int(rays):
            problems.append(f"{where}: {r['rays']} rays, expected {rays}")
        med, lo = float(r["ns_median"]), float(r["ns_min"])
        if not (np.isfinite(med) and med > 0.0 and np.isfinite(lo) and 0.0 < lo <= med):
            problems.append(f"{where}: times ns_median {med!r} and ns_min {lo!r} are not finite, positive and ordered")
        if int(r["nodes_visited"]) < 1 and int(r["blocks_off"]) == 0:
            problems.append(f"{where}: {r['nodes_visited']} nodes visited, at least 1 expected")
        if not 0 <= int(r["changed_hits"]) <= int(rays):
            problems.append(f"{where}: {r['changed_hits']} changed hits, outside 0..{rays}")
    return problems


def trace_series(rows: Sequence[Dict[str, Any]], arm: str, views: Sequence[int], value: str = "ns_median") -> np.ndarray:
    """float64 `value` of one arm on each requested view, in the order of `views`. ValueError on a missing, an extra or a
    repeated view, or a value that is not finite (and above zero for the times, not negative for the counts)."""
    wanted = [int(v) for v in views]
    if len(set(wanted)) != len(wanted):
        raise ValueError(f"arm {arm!r}: a view is asked for twice")
    seen: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        if r["arm"] != arm:
            continue
        v = int(r["view"])
        if v in seen:
            raise ValueError(f"arm {arm!r} repeats view {v}")
        seen[v] = r
    extra = sorted(set(seen) - set(wanted))
    if extra:
        raise ValueError(f"arm {arm!r} has views that were not asked for: {extra[:8]}")
    missing = [v for v in wanted if v not in seen]
    if missing:
        raise ValueError(f"arm {arm!r} is missing views {missing[:8]}")
    out = np.array([float(seen[v][value]) for v in wanted], np.float64)
    good = np.isfinite(out) & ((out > 0.0) if value in _POSITIVE_VALUES else (out >= 0.0))
    if not good.all():
        raise ValueError(f"arm {arm!r} has a {value} that is not finite and in range")
    return out


def hole_share(rows: Sequence[Dict[str, Any]], arm: str, views: Sequence[int]) -> float:
    """Rays whose closest hit changes, over all rays of the arm's views (plan section 2: holes are reported only). ValueError
    when the views hold no ray."""
    changed = trace_series(rows, arm, views, "changed_hits")
    rays = trace_series(rows, arm, views, "rays")
    total = float(rays.sum())
    if total <= 0.0:
        raise ValueError(f"arm {arm!r} has no ray on the given views")
    return float(changed.sum()) / total
