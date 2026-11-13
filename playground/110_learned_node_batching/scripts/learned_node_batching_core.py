"""
Idea 110 (learned batching of tree nodes per camera region): the gate sentence, its note, its GateSpec, and the pure batching
rules. Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 97's pick_core).
Plan: .ignore/implementation/plan_learned_node_batching.md, sections 2, 3.1 and 3.2.

    GATE, DECLARED, GATE_SPEC   the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    split_materials             synthetic, seeded material id per group: a batch never mixes materials (plan 3.1)
    parents, depths             tree helpers over idea 100's arrays (left, right: -1 for a leaf; ids breadth-first)
    ancestors_at_depth          per group, the node at the fixed depth (the fixed-depth baseline, plan 3.2)
    visible_counts              per pose and node, the visible groups under the node
    cut_labels                  per pose and node, the training target: the highest node holding at most max_batch groups
    learned_cover               per pose and group, the stop node the learned walk draws the group under (plan 3.2)
    batch_ids                   per pose and group, the dense draw batch id per (cover node, material), -1 when hidden
    draw_calls                  per pose, the number of draw batches
    rows_complete               problems with a timing file's (view, arm) rows: a missing or repeated pair
    direction_sums              per direction, the sum of the per-view times over that direction's views
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Iterable, List, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's "
        "meshes of the pooled GPU time on the RTX 3080 of the visible groups drawn in the batches of the learned cut (one draw "
        "call per batch; the batches are the stop nodes of the walk on the network's per-node batch probabilities from the "
        "camera position, split by synthetic material) / the pooled GPU time of the same visible groups drawn in fixed-depth "
        "batches (one draw call per tree node at depth 6 and material) < 1, and the upper end of its 95 % bootstrap CI over "
        "whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a "
        "pooled A/A control (the fixed-depth batches timed twice, from two separate uploads) must have a CI half-width of at "
        "most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is "
        "not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness are reported only.")
DECLARED = "PROPOSED 2026-11-13, not yet confirmed by the owner (plan_learned_node_batching.md section 2)"

UNITS_EXPECTED = 3
MATERIALS_DEFAULT = 4
MAX_BATCH_DEFAULT = 64

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_fixed", "<", 1.0), Criterion("ci_upper_vs_fixed", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same visible groups drawn in fixed-depth batches (one draw per tree node at depth 6 and material), timed "
             "in the same rounds on the same cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned-cut batches) / (fixed-depth batches), with a percentile CI from resampling the shared cap "
          "direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control (fixed_b / fixed, the same statistic) is read before the gate; the draw calls, the ONNX inference time per "
          "view and the image quality are reported, never gated")


# -- synthetic content (plan 3.1) ---------------------------------------------------------------------------------------

def split_materials(groups: int, count: int, seed: int) -> np.ndarray:
    """(G,) int64: a material id in 0..count-1 per group, drawn from numpy's default_rng(seed). Deterministic; ValueError
    for no group or no material."""
    if int(groups) < 1 or int(count) < 1:
        raise ValueError(f"groups and count must be at least 1, got {groups} and {count}")
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(count), size=int(groups), dtype=np.int64)


# -- tree helpers (plan 3.2) --------------------------------------------------------------------------------------------

def _arrays(left: Any, right: Any, group: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    l = np.asarray(left, np.int64).reshape(-1)
    r = np.asarray(right, np.int64).reshape(-1)
    g = np.asarray(group, np.int64).reshape(-1)
    if l.size == 0 or l.shape != r.shape or l.shape != g.shape:
        raise ValueError("left, right and group must be non-empty arrays of one length")
    leaves = np.flatnonzero(l < 0)
    if not np.array_equal(np.sort(g[leaves]), np.arange(leaves.size)):
        raise ValueError("the leaves' group indices must be 0..G-1, each once")
    return l, r, g


def parents(left: Any, right: Any) -> np.ndarray:
    """(N,) int64: the parent of each node, -1 for the root. ValueError when a child id is not larger than its parent's id
    (the ids must be breadth-first) or a node has two parents."""
    l = np.asarray(left, np.int64).reshape(-1)
    r = np.asarray(right, np.int64).reshape(-1)
    if l.size == 0 or l.shape != r.shape:
        raise ValueError("left and right must be non-empty and of one length")
    n = int(l.size)
    par = np.full(n, -1, np.int64)
    for k in np.flatnonzero(l >= 0):
        for c in (int(l[k]), int(r[k])):
            if not (int(k) < c < n) or par[c] != -1:
                raise ValueError(f"node {int(k)} has an invalid child {c}")
            par[c] = int(k)
    return par


def depths(left: Any, right: Any) -> np.ndarray:
    """(N,) int64: the depth of each node, the root at 0."""
    par = parents(left, right)
    dep = np.zeros(par.size, np.int64)
    for k in range(1, par.size):
        if par[k] < 0:
            raise ValueError(f"node {k} has no parent but is not the root")
        dep[k] = dep[par[k]] + 1
    return dep


def ancestors_at_depth(left: Any, right: Any, group: Any, depth: int) -> np.ndarray:
    """(G,) int64: per group, the node on its root path at `depth`, or the leaf itself when the leaf is shallower. This is the
    fixed-depth baseline's node of each group. ValueError for a negative depth."""
    if int(depth) < 0:
        raise ValueError("depth must not be negative")
    l, r, g = _arrays(left, right, group)
    par = parents(left, right)
    dep = depths(left, right)
    leaves = np.flatnonzero(l < 0)
    out = np.full(leaves.size, -1, np.int64)
    for leaf in leaves:
        node = int(leaf)
        while dep[node] > int(depth) and par[node] >= 0:
            node = int(par[node])
        out[int(g[leaf])] = node
    return out


def visible_counts(visible: Any, left: Any, right: Any, group: Any) -> np.ndarray:
    """(V, N) int64: per pose and node, the number of visible groups under the node. `visible` is (V, G) bool."""
    l, r, g = _arrays(left, right, group)
    vis = np.asarray(visible, bool)
    if vis.ndim != 2 or vis.shape[1] != int(np.count_nonzero(l < 0)):
        raise ValueError(f"visible must be (V, {int(np.count_nonzero(l < 0))}), got {vis.shape}")
    cnt = np.zeros((vis.shape[0], l.size), np.int64)
    for k in range(l.size - 1, -1, -1):  # children have larger ids: one reverse pass
        if l[k] < 0:
            cnt[:, k] = vis[:, int(g[k])]
        else:
            cnt[:, k] = cnt[:, int(l[k])] + cnt[:, int(r[k])]
    return cnt


def cut_labels(visible: Any, left: Any, right: Any, group: Any, max_batch: int) -> np.ndarray:
    """(V, N) bool, the training target: node k is a cut node when it holds 1 to max_batch visible groups and its parent holds
    more (the root's parent counts as more). The cut nodes cover each visible group exactly once. ValueError for max_batch < 1."""
    if int(max_batch) < 1:
        raise ValueError("max_batch must be at least 1")
    cnt = visible_counts(visible, left, right, group)
    par = parents(left, right)
    limit = int(max_batch)
    parent_cnt = np.where((par >= 0)[None, :], cnt[:, np.maximum(par, 0)], limit + 1)
    return (cnt >= 1) & (cnt <= limit) & (parent_cnt > limit)


def learned_cover(batch_prob: Any, tau: float, left: Any, right: Any, group: Any) -> np.ndarray:
    """(V, G) int64: per pose and group, the stop node the walk draws the group under. The walk starts at the root: a node with
    batch_prob >= tau stops it and covers its subtree; a leaf always stops. The topmost stop on a group's root path wins.
    batch_prob is (V, N) float. ValueError for a shape mismatch or a non-finite probability."""
    p = np.asarray(batch_prob, np.float64)
    l, r, g = _arrays(left, right, group)
    n = int(l.size)
    if p.ndim != 2 or p.shape[1] != n:
        raise ValueError(f"batch_prob must be (V, {n}), got {p.shape}")
    if not np.isfinite(p).all():
        raise ValueError("a batch probability is not finite")
    par = parents(left, right)
    leaf = l < 0
    stop = (p >= float(tau)) | leaf[None, :]
    anc = np.full(p.shape, -1, np.int64)
    for k in range(n):
        base = anc[:, par[k]] if par[k] >= 0 else np.full(p.shape[0], -1, np.int64)
        anc[:, k] = np.where(base >= 0, base, np.where(stop[:, k], k, -1))
    leaves = np.flatnonzero(leaf)
    cover = np.full((p.shape[0], leaves.size), -1, np.int64)
    cover[:, g[leaves]] = anc[:, leaves]
    if (cover < 0).any():
        raise ValueError("a group has no stop node")
    return cover


def batch_ids(visible: Any, cover: Any, material: Any) -> np.ndarray:
    """(V, G) int32: per pose, the dense draw batch id of each visible group, one id per distinct (cover node, material) pair
    in sorted key order; -1 for a hidden group. ValueError for shape mismatches, a negative material or a visible group
    without a cover node."""
    vis = np.asarray(visible, bool)
    cov = np.asarray(cover, np.int64)
    mat = np.asarray(material, np.int64).reshape(-1)
    if vis.ndim != 2 or vis.shape != cov.shape or mat.shape[0] != vis.shape[1]:
        raise ValueError(f"visible {vis.shape}, cover {cov.shape} and material {mat.shape} must agree")
    if (mat < 0).any():
        raise ValueError("a material id is negative")
    m = int(mat.max()) + 1 if mat.size else 1
    out = np.full(vis.shape, -1, np.int32)
    for v in range(vis.shape[0]):
        idx = np.flatnonzero(vis[v])
        if idx.size == 0:
            continue
        if (cov[v, idx] < 0).any():
            raise ValueError(f"pose {v}: a visible group has no batch node")
        key = cov[v, idx] * m + mat[idx]
        _, inv = np.unique(key, return_inverse=True)
        out[v, idx] = np.asarray(inv, np.int64).reshape(-1).astype(np.int32)
    return out


def draw_calls(ids: Any) -> np.ndarray:
    """(V,) int64: per pose, the number of distinct batch ids, i.e. the draw calls of that pose."""
    a = np.asarray(ids, np.int64)
    if a.ndim != 2:
        raise ValueError(f"ids must be (V, G), got {a.shape}")
    return np.array([np.unique(row[row >= 0]).size for row in a], np.int64)


# -- checks and sums ----------------------------------------------------------------------------------------------------

def rows_complete(keys: Iterable[Tuple[int, str]], views: Sequence[int], arms: Sequence[str]) -> List[str]:
    """Problems with a timing file's (view, arm) rows: a pair that is missing or repeated. An empty list is complete. Only the
    first ten problems are returned."""
    seen: dict = {}
    for k in keys:
        seen[(int(k[0]), str(k[1]))] = seen.get((int(k[0]), str(k[1])), 0) + 1
    problems: List[str] = []
    for v in views:
        for a in arms:
            c = seen.get((int(v), a), 0)
            if c != 1:
                problems.append(f"view {int(v)} arm {a}: {c} rows")
    return problems[:10]


def direction_sums(per_view: Any, directions: Any, direction_ids: Any) -> np.ndarray:
    """(D,) float64: the sum of the per-view values over each direction's views, aligned with direction_ids (sorted, unique).
    ValueError for a shape mismatch, unsorted ids, a view whose direction is not listed or a non-finite value."""
    x = np.asarray(per_view, np.float64).reshape(-1)
    d = np.asarray(directions, np.int64).reshape(-1)
    ids = np.asarray(direction_ids, np.int64).reshape(-1)
    if x.shape != d.shape:
        raise ValueError(f"per-view values {x.shape} and directions {d.shape} differ")
    if ids.size == 0 or (np.diff(ids) <= 0).any():
        raise ValueError("direction ids must be non-empty, sorted and unique")
    if not np.isfinite(x).all():
        raise ValueError("a per-view value is not finite")
    idx = np.searchsorted(ids, d)
    if (idx >= ids.size).any() or not np.array_equal(ids[np.minimum(idx, ids.size - 1)], d):
        raise ValueError("a view's direction is not in direction_ids")
    return np.bincount(idx, weights=x, minlength=ids.size).astype(np.float64)
