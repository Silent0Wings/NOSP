"""
Idea 105 (predictive loading of tree nodes for scenes larger than GPU memory): the gate sentence, its note, its GateSpec, the
node bytes, the cache simulation with two policies, the prefetch targets and features, and the upload schedule rows.
Numbers in, numbers out; numpy only, no import of another idea. Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md
sections 2 and 3. Random draws: only split_random_scores, the random control arm's seeded scores (repo rule 9; the camera paths are drawn
by idea 99's split_camera_paths).

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    node_bytes                    bytes of each tree node: a leaf's group triangles times bytes per triangle, 0 for an inner node
    select_prefetch               the highest-probability candidate nodes that fit the per-frame prefetch bytes (plan 3.3)
    simulate                      the GPU cache over the frames: load on demand with least-recently-used eviction, or that plus
                                  the learned prefetch (plan 3.3); deterministic
    prefetch_targets              per frame and node: needed within the next `horizon` frames of the same path (training label)
    prefetch_features             the network inputs per frame: idea 100's 5 camera features plus the camera velocity (3)
    schedule_rows                 the upload schedule of one policy: one row per upload, a 0-byte marker row per frame without one
    frame_need_bytes              the bytes each frame needs (its needed nodes' bytes); the budget must hold every frame
    leaf_columns, leaf_to_full    the network's outputs cover the leaves only (inner nodes cost 0 bytes, are always resident
                                  and are never prefetched); the leaf columns are scattered back to the full node axis
    network_guard                 the network-must-decide guard (owner round 51, items 3 and 8): reasons the learned arm made no choice
    prefetch_hit_rate             share of the prefetched nodes that are needed within the horizon (reported, never gated)
    distance_probs, constant_probs the two ablation arms that replace the network (reported, never gated)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Declared by the owner
# in round 50, redesigned in round 51 item 7 (50 % budget).
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes under a GPU budget of 50 % of each mesh's bytes, on 8 "
        "camera paths per mesh of 240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: "
        "the median over the tier's meshes of the pooled sum over frames of the measured upload time on the critical path "
        "(nodes a frame needs that are not resident) with the network's prefetch (at most 5 % of the budget prefetched per "
        "frame) / with load on demand and least-recently-used eviction < 1, and the upper end of its 95 % bootstrap CI over "
        "whole paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled "
        "A/A control (the load-on-demand schedule replayed twice) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the "
        "renderer is not the RTX 3080. A frame's needed nodes are idea 100's tree nodes over its ray-visible groups.")
DECLARED = ("Gate redesigned 2026-11-13 by the owner (round 51, item 7; the budget 25 % to 50 %), before any run "
            "(plan_occlusion_streaming_prefetch.md section 2, [ambigious] [need revision])")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="load on demand with least-recently-used eviction, the same frames, the same budget and the same timed tool, "
             "critical-path upload time only",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned prefetch critical-path upload time) / (load on demand critical-path upload time), with a "
          "percentile CI from resampling the 8 camera path ids jointly across the tier's meshes (idea 56's draws, 10000, seed "
          "20261109); the tier's pooled A/A control (load on demand replayed twice, the same statistic) is read before the gate; "
          "the prefetch bytes, the hit rate and the frames' needed bytes are reported, never gated")

N_FEATURES = 8  # idea 100's 5 camera features, then the camera velocity over the last frames (3 values)
POLICIES = ("lru_demand", "learned_prefetch")


def node_bytes(group: Any, triangles: Any, bytes_per_triangle: int) -> np.ndarray:
    """(N,) int64: a leaf's bytes are its group's triangles times bytes_per_triangle; an inner node holds no data of its own
    and costs 0 bytes (the walk and the labels read it, the upload does not). `group` is -1 for an inner node (idea 100's
    Tree arrays). ValueError on mismatched shapes, a negative triangle count or a non-positive bytes per triangle.
    An inner node costs 0 because the leaf groups are the uploaded units; charging an inner node its subtree would make the
    root need the whole mesh, above the budget."""
    g = np.asarray(group, np.int64).reshape(-1)
    tri = np.asarray(triangles, np.int64).reshape(-1)
    if g.shape != tri.shape:
        raise ValueError(f"{g.shape[0]} group entries and {tri.shape[0]} triangle counts")
    if int(bytes_per_triangle) <= 0 or (tri < 0).any():
        raise ValueError("bytes per triangle must be positive and the triangle counts not negative")
    return np.where(g >= 0, tri * int(bytes_per_triangle), 0).astype(np.int64)


def select_prefetch(probs: Any, candidate: Any, size: Any, prefetch_bytes: int) -> List[int]:
    """The candidate nodes with the highest probability (ties by node index, lower first) whose bytes fit in
    `prefetch_bytes` together; a node that does not fit the bytes left is skipped and the next one is tried."""
    p = np.asarray(probs, np.float64).reshape(-1)
    nb = np.asarray(size, np.int64).reshape(-1)
    cand = np.flatnonzero(np.asarray(candidate, bool).reshape(-1))
    order = cand[np.argsort(-p[cand], kind="stable")]
    chosen: List[int] = []
    used = 0
    for n in order:
        b = int(nb[n])
        if used + b <= int(prefetch_bytes):
            chosen.append(int(n))
            used += b
    return chosen


def simulate(needed: Any, probs: Optional[Any], size: Any, budget_bytes: int, prefetch_bytes: int,
             policy: str) -> Dict[str, Any]:
    """Replays the frames through a GPU cache of `budget_bytes`. needed (F, N) bool: the nodes each frame needs (idea 100's
    node_labels over the frame's ray-visible groups). size (N,) bytes per node (node_bytes); zero-byte nodes are always
    resident and never evicted. Per frame: every needed node that is not resident is a critical load (its bytes count on the
    critical path); needed nodes are then marked as used; under "learned_prefetch" the non-resident nodes with the highest
    probs[frame] are loaded up to `prefetch_bytes` (never evicting a node the frame needs; a prefetched node counts as used
    now, so the least recently used nodes go first). Eviction takes the least recently used loaded node that the frame does
    not need, ties by lower node index. "lru_demand" uses no probs (None is accepted).
    Returns {"critical", "prefetched", "resident"} (F,) int64 bytes per frame, and "events": a list of (frame, kind, node,
    bytes) with kind "critical" or "prefetch", in the order they happen. ValueError when a frame needs more bytes than the
    budget, the policy is unknown, or the shapes disagree; deterministic."""
    need = np.asarray(needed, bool)
    if need.ndim != 2 or need.shape[0] == 0:
        raise ValueError(f"needed must be a non-empty (F, N) array, got {need.shape}")
    frames, n_nodes = need.shape
    nb = np.asarray(size, np.int64).reshape(-1)
    if nb.shape[0] != n_nodes or (nb < 0).any():
        raise ValueError(f"size must hold {n_nodes} non-negative node sizes, got {nb.shape[0]}")
    budget, pf = int(budget_bytes), int(prefetch_bytes)
    if budget <= 0 or pf < 0:
        raise ValueError("the budget must be positive and the prefetch bytes not negative")
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}, expected one of {POLICIES}")
    p: Optional[np.ndarray] = None
    if policy == "learned_prefetch":
        if probs is None:
            raise ValueError("learned_prefetch needs the keep probabilities")
        p = np.asarray(probs, np.float64)
        if p.shape != need.shape or not np.isfinite(p).all():
            raise ValueError(f"probs must be finite and of shape {need.shape}, got {p.shape}")

    cached = nb > 0
    loaded = np.zeros(n_nodes, bool)
    last = np.full(n_nodes, -1, np.int64)
    used = 0
    critical = np.zeros(frames, np.int64)
    prefetched = np.zeros(frames, np.int64)
    resident = np.zeros(frames, np.int64)
    events: List[Tuple[int, str, int, int]] = []

    def make_room(size_needed: int, protect: np.ndarray) -> None:
        nonlocal used
        while used + size_needed > budget:
            victims = np.flatnonzero(loaded & ~protect)
            if victims.size == 0:
                raise ValueError(f"no node is left to evict for {size_needed} bytes in a budget of {budget}")
            v = int(victims[np.argmin(last[victims])])
            loaded[v] = False
            used -= int(nb[v])

    for f in range(frames):
        now = need[f] & cached
        frame_bytes = int(nb[need[f]].sum())
        if frame_bytes > budget:
            raise ValueError(f"frame {f} needs {frame_bytes} bytes, above the budget of {budget}")
        for n in np.flatnonzero(now & ~loaded):
            make_room(int(nb[n]), now)
            loaded[n] = True
            used += int(nb[n])
            critical[f] += int(nb[n])
            events.append((f, "critical", int(n), int(nb[n])))
        last[now] = f
        if p is not None and pf > 0:
            protected = int(nb[loaded & now].sum())  # what this frame needs and holds: never evicted for a prefetch
            for n in select_prefetch(p[f], cached & ~loaded, nb, pf):
                if protected + int(nb[n]) > budget:
                    continue  # no room without evicting a node this frame needs: the prefetch is skipped, not an error
                make_room(int(nb[n]), now)
                loaded[n] = True
                used += int(nb[n])
                last[n] = f
                prefetched[f] += int(nb[n])
                events.append((f, "prefetch", int(n), int(nb[n])))
        resident[f] = int(nb[loaded].sum())
    return {"critical": critical, "prefetched": prefetched, "resident": resident, "events": events}


def prefetch_targets(needed: Any, path_ids: Any, horizon: int) -> np.ndarray:
    """(F, N) bool: node k is a training target at frame f when it is needed at one of the frames f+1 .. f+horizon of the same
    path (a frame's own need does not count). Rows of one path must be consecutive and in frame order. ValueError on a
    shape mismatch or horizon below 1."""
    need = np.asarray(needed, bool)
    pids = np.asarray(path_ids, np.int64).reshape(-1)
    if need.ndim != 2 or need.shape[0] != pids.size:
        raise ValueError(f"needed {need.shape} and path ids {pids.shape} must cover the same frames")
    if int(horizon) < 1:
        raise ValueError("horizon must be at least 1 frame")
    y = np.zeros(need.shape, bool)
    for h in range(1, min(int(horizon), need.shape[0] - 1) + 1):
        same = pids[h:] == pids[:-h]
        y[:-h] |= need[h:] & same[:, None]
    return y


def prefetch_features(cam_features: Any, cameras: Any, path_ids: Any, unit_radius: float, lookback: int = 4) -> np.ndarray:
    """(F, 8) float32: idea 100's 5 camera features per frame (camera_features) and the camera velocity over the last
    `lookback` frames of the same path, (camera - camera `lookback` frames earlier) / (steps x unit_radius), 3 values. The
    first frame of a path has velocity 0; a shorter history uses the path's first frame. Rows of one path must be consecutive
    and in frame order. ValueError on shape mismatches, a non-positive radius or lookback below 1."""
    cf = np.asarray(cam_features, np.float64)
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    pids = np.asarray(path_ids, np.int64).reshape(-1)
    radius = float(unit_radius)
    if cf.ndim != 2 or cf.shape[1] != 5 or cf.shape[0] != cam.shape[0] or cam.shape[0] != pids.size:
        raise ValueError(f"camera features {cf.shape}, cameras {cam.shape} and path ids {pids.shape} must cover the same frames")
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    if int(lookback) < 1:
        raise ValueError("lookback must be at least 1 frame")
    vel = np.zeros((pids.size, 3), np.float64)
    for pid in np.unique(pids):
        idx = np.flatnonzero(pids == pid)
        if not np.array_equal(idx, np.arange(idx[0], idx[0] + idx.size)):
            raise ValueError(f"path {int(pid)} is not one run of consecutive rows")
        for k in range(1, idx.size):
            back = max(k - int(lookback), 0)
            vel[idx[k]] = (cam[idx[k]] - cam[idx[back]]) / ((k - back) * radius)
    return np.column_stack([cf, vel]).astype(np.float32)


def schedule_rows(policy: str, events: Sequence[Tuple[int, str, int, int]], path_ids: Any) -> List[Dict[str, Any]]:
    """The upload schedule of one policy, one dict per upload: frame (the global frame row), path, policy, kind ("critical" or
    "prefetch") and bytes, frames in order, the critical uploads of a frame before its prefetch uploads. A frame with no
    critical upload gets one 0-byte critical row, so every frame has a boundary for the tool's per-frame wait."""
    pids = np.asarray(path_ids, np.int64).reshape(-1)
    by_frame: List[List[Tuple[str, int]]] = [[] for _ in range(pids.size)]
    for f, kind, _node, nbytes in events:
        by_frame[int(f)].append((str(kind), int(nbytes)))
    rows: List[Dict[str, Any]] = []
    for f in range(pids.size):
        crit = [b for k, b in by_frame[f] if k == "critical"] or [0]
        pre = [b for k, b in by_frame[f] if k == "prefetch"]
        for kind, sizes in (("critical", crit), ("prefetch", pre)):
            for b in sizes:
                rows.append({"frame": f, "path": int(pids[f]), "policy": policy, "kind": kind, "bytes": int(b)})
    return rows


def leaf_columns(size: Any) -> np.ndarray:
    """(L,) int64: the nodes with bytes (the leaves). Only these can be uploaded, so only these get network outputs."""
    return np.flatnonzero(np.asarray(size, np.int64).reshape(-1) > 0).astype(np.int64)


def leaf_to_full(values_leaf: Any, leaf_cols: Any, n_nodes: int, fill: float = 0.0) -> np.ndarray:
    """(F, N) float32: the leaf columns of `values_leaf` (F, L) at their node indices, `fill` elsewhere. ValueError on a
    shape mismatch."""
    v = np.asarray(values_leaf, np.float32)
    cols = np.asarray(leaf_cols, np.int64).reshape(-1)
    if v.ndim != 2 or v.shape[1] != cols.size:
        raise ValueError(f"values must be (F, {cols.size}), got {v.shape}")
    out = np.full((v.shape[0], int(n_nodes)), fill, np.float32)
    out[:, cols] = v
    return out


def frame_need_bytes(needed: Any, size: Any) -> np.ndarray:
    """(F,) int64: the bytes of the nodes each frame needs (before any residency). The budget must hold every frame."""
    need = np.asarray(needed, bool)
    nb = np.asarray(size, np.int64).reshape(-1)
    if need.ndim != 2 or need.shape[1] != nb.size:
        raise ValueError(f"needed {need.shape} and node sizes {nb.shape} must cover the same nodes")
    return (need.astype(np.int64) * nb[None, :]).sum(axis=1)


VIEW_SHARE_MIN = 0.10  # owner round 51, item 8: the top prefetch set must differ on at least this share of views


def _top_set(p_row: np.ndarray, size_leaf: np.ndarray, prefetch_bytes: int) -> frozenset:
    """The leaves the prefetch takes on one view: the highest probabilities whose bytes fit the prefetch bytes (plan 3.3)."""
    return frozenset(select_prefetch(p_row, np.ones(p_row.size, bool), size_leaf, prefetch_bytes))


def network_guard(probs_leaf: Any, learned_prefetched: Any, learned_critical: Any, lru_critical: Any, size_leaf: Any,
                  prefetch_bytes: int) -> List[str]:
    """Owner round 51, item 3 (rule as refined by items 8): the reasons (empty = the network made a choice) the learned arm made
    no choice on one mesh and seed. probs_leaf (F, L) the keep probabilities of the leaves on the gated frames; size_leaf (L,)
    the bytes of each leaf; prefetch_bytes the per-frame prefetch bytes; learned_prefetched and learned_critical (F,) bytes per
    frame of the learned arm; lru_critical (F,) bytes per frame of load on demand. Reasons: the output is the same on every
    view; the top prefetch set (the leaves the prefetch takes) is the same on every view, that is it differs on fewer than
    VIEW_SHARE_MIN of the views from the first view's; the arm prefetches nothing; its critical bytes equal load on demand's."""
    p = np.asarray(probs_leaf, np.float64)
    reasons: List[str] = []
    if p.ndim != 2 or p.size == 0:
        raise ValueError(f"probs must be a non-empty (F, L) array, got {p.shape}")
    if p.shape[0] >= 2 and float(np.ptp(p, axis=0).max()) <= 1e-6:
        reasons.append("the output is the same on every view")
    if p.shape[0] >= 2 and int(prefetch_bytes) > 0:
        size = np.asarray(size_leaf, np.int64).reshape(-1)
        first = _top_set(p[0], size, int(prefetch_bytes))
        differ = sum(1 for f in range(1, p.shape[0]) if _top_set(p[f], size, int(prefetch_bytes)) != first)
        share = differ / p.shape[0]
        if share < VIEW_SHARE_MIN:
            reasons.append(f"prefetches the same leaves on every view (the top prefetch set differs on {100.0 * share:.1f} % "
                           f"of views, below {100.0 * VIEW_SHARE_MIN:.0f} %)")
    if int(np.sum(np.asarray(learned_prefetched, np.int64))) == 0:
        reasons.append("prefetches nothing")
    if np.array_equal(np.asarray(learned_critical, np.int64), np.asarray(lru_critical, np.int64)):
        reasons.append("changes nothing beyond the baseline (critical bytes equal load on demand on every frame)")
    return reasons


def prefetch_hit_rate(events: Sequence[Tuple[int, str, int, int]], targets: Any) -> Tuple[int, float]:
    """(prefetched uploads, share of them that were needed within the horizon). `targets` (F, N) bool from prefetch_targets.
    The share is NaN when nothing was prefetched. Reported, never gated."""
    y = np.asarray(targets, bool)
    hits = 0
    count = 0
    for f, kind, node, _nbytes in events:
        if kind != "prefetch":
            continue
        count += 1
        hits += int(y[int(f), int(node)])
    return count, (hits / count if count else float("nan"))


def distance_probs(cameras: Any, box_min: Any, box_max: Any, unit_radius: float, chunk: int = 64) -> np.ndarray:
    """(F, N) float32 ablation arm, no network: a node's keep probability is 1 / (1 + d / unit_radius), where d is the distance
    from the camera to the node's box (0 inside it). Chunked over frames to bound memory. ValueError on shape mismatches."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    lo = np.asarray(box_min, np.float64).reshape(-1, 3)
    hi = np.asarray(box_max, np.float64).reshape(-1, 3)
    radius = float(unit_radius)
    if lo.shape != hi.shape or not (np.isfinite(radius) and radius > 0.0):
        raise ValueError("box_min and box_max must match and the unit radius must be positive")
    out = np.empty((cam.shape[0], lo.shape[0]), np.float32)
    for s in range(0, cam.shape[0], int(chunk)):
        c = cam[s:s + int(chunk)][:, None, :]
        gap = np.maximum(np.maximum(lo[None] - c, 0.0), c - hi[None])
        d = np.sqrt((gap * gap).sum(axis=2))
        out[s:s + int(chunk)] = (1.0 / (1.0 + d / radius)).astype(np.float32)
    return out


def constant_probs(base_rate_leaf: Any, frames: int) -> np.ndarray:
    """(frames, L) float32 ablation arm: the training base rate of each leaf, the same on every view."""
    base = np.asarray(base_rate_leaf, np.float32).reshape(1, -1)
    return np.repeat(base, int(frames), axis=0)


def split_random_scores(seed: int, frames: int, leaves: int) -> np.ndarray:
    """(frames, leaves) float32 scores for the random prefetch control arm: a seeded draw (rule 9: random numbers only in
    split_ functions with a fixed seed). The arm's prefetch choices come from these scores; its time is measured like
    every other arm's, never generated."""
    return np.random.default_rng(int(seed)).random((int(frames), int(leaves)), dtype=np.float32)

