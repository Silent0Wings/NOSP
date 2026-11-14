"""
Idea 110 (learned batching of tree nodes per camera region), second redesign: the gate sentence, its GateSpec, and the pure
rules. Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec).
Plan: .ignore/implementation/plan_learned_node_batching.md, sections 2, 3.1 to 3.3.

A cut is a boolean mask over the tree's nodes: the stop nodes. A stop node draws, for each material, EVERY group under it with
that material (hidden groups too: the wasted triangles of a coarse batch), one draw call per (stop node, material) that has a
visible group. Modelled cost of a draw = RHO (triangles of one draw call) + its triangles. Everything below follows from that.

    GATE, DECLARED, GATE_SPEC       the redesigned gate sentence (plan section 2), its note and GateSpec (one row per tier)
    split_materials                 synthetic, seeded material id per group (plan 3.1)
    parents, depths                 tree helpers (left, right: -1 for a leaf; ids breadth-first)
    tree_arrays                     per node: its member groups, the triangles per (node, material), leaves, parents, depths
    node_counts                     per pose, node and material: the visible groups under it (chunked)
    stop_cost                       per pose and node: the modelled cost of stopping there (sum over its visible materials)
    optimal_cut                     per pose: the cut the modelled cost picks (the training labels, plan 3.2)
    fixed_cut                       the constant cut of one depth (depth 0 = root; deep = leaves)
    walk_cut                        the learned cut: the topmost node with prob >= tau (leaves always stop)
    cut_stats                       per pose and cut: draw calls, drawn triangles, visible triangles, modelled cost
    cut_costs                       per pose and constant-cut mask: the modelled cost (the best fixed depth on training views)
    draw_stream                     per pose: the draws of a cut (node, material, member groups), int32 stream for the tool
    degenerate_reasons              why a learned network must end BLOCKED (owner round 51 item 3; re-audit S2-4)
    resident_gb                     the GPU memory of one view's uploaded arm meshes
    rows_complete                   problems with a timing file's (view, arm) rows
    direction_sums                  per direction, the sum of the per-view values over that direction's views
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED 2026-11-13,
# second redesign (coordinator's re-audit): tagged [ambigious] [need revision]; the owner reads it before the run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout) of those distance shells among 2, 4 and 8 on which, on the training views and before any training, "
        "the modelled cost of the optimal cut is below that of the root cut (the shells are recorded per mesh), taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled frame cost on the RTX 3080 of the learned "
        "cut's draws / the pooled frame cost of the best fixed depth's draws < 1, and the upper end of its 95 % bootstrap CI "
        "over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. A draw is one "
        "draw call of one tree node (or leaf) and one synthetic material, and it draws every group under that node with that "
        "material, hidden groups included. The learned cut is the topmost node of the walk on the network's per-node keep "
        "probabilities (threshold 0.5) from the camera position. The cost of a draw is fitted per mesh on a few training views: "
        "the measured pass time is fitted as a draws + b triangles, and a call costs a / b triangles. The best fixed depth is "
        "the one of d-1, d and d+1 (d the depth of least fitted cost on the training views) with the least measured frame cost "
        "on the calibration views. The frame cost of a view, per pass, is the larger of its CPU submission time and its GPU time "
        "(the bound of an overlapped frame). Per tier, a pooled A/A control (the best fixed depth's draws timed twice, from two "
        "separate uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier "
        "has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. If no "
        "shell qualifies on a mesh, the run ends INCOMPLETE, recorded BLOCKED: no shell where a cut beats the root. A learned "
        "network whose output is the same on every view, that keeps or drops every node on every view, or whose cut is one "
        "constant depth's cut on every view ends the run INCOMPLETE, recorded BLOCKED, never PASS. A PASS is recorded as "
        "unearned, not as a verdict, if the best fixed depth is depth 0, or if the depth-0 cut (measured) or the leaf cut "
        "(modelled) is at least as fast as the worst seed of the learned cut on a tier. Depth 0 and the leaf cut are reported "
        "ablations. Hole shares, image quality and correctness are reported only.")
DECLARED = ("REDESIGNED 2026-11-13, owner round 51 item 5, third redesign after the coordinator's second re-audit; [ambigious] "
            "[need revision]: not yet confirmed by the owner (plan_learned_node_batching.md section 2)")

UNITS_EXPECTED = 3
MATERIALS_DEFAULT = 4
CHUNK = 256         # poses per chunk in the per-pose tables (memory bound)
DEGENERATE_SPREAD = 1e-6

DRAW_COLUMNS: Tuple[str, ...] = ("view", "arm", "kept_triangles", "draw_calls", "median_ns", "min_ns", "cpu_ns_median")
ROOT_ARM = "depth0"   # ablation: the root cut, every material of the root (reported; timed)
LEAF_ARM = "leaves"   # ablation: one draw per visible group (reported; modelled only, too many draws to time)
FIXED_ARM = "fixed"   # the gated baseline: the best fixed depth of the training views
FIXED_B_ARM = "fixed_b"

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_fixed", "<", 1.0), Criterion("ci_upper_vs_fixed", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the best fixed depth per mesh (fitted cost on the training views, measured among d-1, d, d+1 on the calibration "
             "views), its draws timed in the same rounds on the same cap views of the qualifying shells; frame cost = "
             "max(CPU submission, GPU) per pass",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned cut) / (best fixed depth), with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (10000, seed 20261109); the tier's pooled A/A control (fixed_b / fixed) is read "
          "before the gate; the depth-0 ablation (measured), the leaf ablation (modelled), the draw calls, the wasted "
          "triangles, the network inference time and the hole shares are reported, never gated")


# -- tree ----------------------------------------------------------------------------------------------------------------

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


class Tree:
    """The tree arrays every rule needs, computed once per mesh: parents, depths, members per node, triangles per (node,
    material), and the leaf order. `material` is (G,) ints, `triangles` (G,) ints."""

    def __init__(self, left: Any, right: Any, group: Any, material: Any, triangles: Any):
        self.l, self.r, self.g = _arrays(left, right, group)
        self.n = int(self.l.size)
        self.par = parents(left, right)
        self.dep = depths(left, right)
        self.leaves = np.flatnonzero(self.l < 0)
        self.groups = int(self.leaves.size)
        self.mat = np.asarray(material, np.int64).reshape(-1)
        self.tris = np.asarray(triangles, np.int64).reshape(-1)
        if self.mat.shape[0] != self.groups or self.tris.shape[0] != self.groups:
            raise ValueError("material and triangles must hold one entry per group")
        if (self.mat < 0).any():
            raise ValueError("a material id is negative")
        self.m = int(self.mat.max()) + 1
        gl = self.g[self.leaves]
        # members: the groups under each node (sorted), built bottom-up
        members: List[np.ndarray] = [np.empty(0, np.int64)] * self.n
        for k in range(self.n - 1, -1, -1):
            members[k] = np.array([self.g[k]], np.int64) if self.l[k] < 0 else \
                np.sort(np.concatenate([members[int(self.l[k])], members[int(self.r[k])]]))
        self.members = members
        # triangles per (node, material)
        t = np.zeros((self.n, self.m), np.int64)
        t[self.leaves, self.mat[gl]] = self.tris[gl]
        for k in range(self.n - 1, -1, -1):
            if self.l[k] >= 0:
                t[k] = t[int(self.l[k])] + t[int(self.r[k])]
        self.T = t
        self.max_depth = int(self.dep.max())

    def counts(self, vis: np.ndarray) -> np.ndarray:
        """(V, N, M) int32: per pose, node and material, the visible groups under the node."""
        vis = np.asarray(vis, bool)
        if vis.ndim != 2 or vis.shape[1] != self.groups:
            raise ValueError(f"visible must be (V, {self.groups}), got {vis.shape}")
        c = np.zeros((vis.shape[0], self.n, self.m), np.int32)
        gl = self.g[self.leaves]
        c[:, self.leaves, self.mat[gl]] = vis[:, gl]
        for k in range(self.n - 1, -1, -1):
            if self.l[k] >= 0:
                c[:, k] = c[:, int(self.l[k])] + c[:, int(self.r[k])]
        return c


def _chunks(total: int):
    for a in range(0, total, CHUNK):
        yield slice(a, min(total, a + CHUNK))


def stop_cost(cnt: np.ndarray, tree: Tree, rho: float) -> np.ndarray:
    """(V, N) float: the modelled cost of stopping at each node: for each material with a visible group under the node, one
    draw of rho triangles plus the node's triangles of that material (hidden groups included)."""
    occ = cnt > 0
    return (occ * (float(rho) + tree.T[None, :, :])).sum(axis=2).astype(np.float64)


def fixed_cut(tree: Tree, depth: int) -> np.ndarray:
    """(N,) bool: the constant cut of one depth: the nodes at that depth and the leaves above it. Depth 0 is the root; a depth
    past the deepest leaf is the leaf cut. ValueError for a negative depth."""
    if int(depth) < 0:
        raise ValueError("depth must not be negative")
    d = int(depth)
    return (tree.dep == d) | ((tree.l < 0) & (tree.dep < d))


def optimal_cut(visible: Any, tree: Tree, rho: float) -> np.ndarray:
    """(V, N) bool, the training labels: per pose, the cut of least modelled cost. Bottom-up, a node stops (one draw per visible
    material of its subtree, all its triangles) or splits (its children's best); the topmost chosen stop nodes form the cut.
    A node with no visible group is never in the cut."""
    vis = np.asarray(visible, bool)
    out = np.zeros((vis.shape[0], tree.n), bool)
    for sl in _chunks(vis.shape[0]):
        cnt = tree.counts(vis[sl])
        sc = stop_cost(cnt, tree, rho)
        any_vis = cnt.sum(axis=2) > 0
        best = np.zeros(sc.shape, np.float64)
        chosen = np.zeros(sc.shape, bool)
        for k in range(tree.n - 1, -1, -1):
            if tree.l[k] < 0:
                best[:, k] = sc[:, k]
                chosen[:, k] = any_vis[:, k]
                continue
            split = best[:, int(tree.l[k])] + best[:, int(tree.r[k])]
            take = sc[:, k] <= split
            best[:, k] = np.where(take, sc[:, k], split)
            chosen[:, k] = take & any_vis[:, k]
        reach = np.zeros(sc.shape, bool)
        reach[:, 0] = True
        cut = np.zeros(sc.shape, bool)
        for k in range(tree.n):
            cut[:, k] = reach[:, k] & chosen[:, k]
            if tree.l[k] >= 0:
                nxt = reach[:, k] & ~chosen[:, k]
                reach[:, int(tree.l[k])] = nxt
                reach[:, int(tree.r[k])] = nxt
        out[sl] = cut
    return out


def walk_cut(batch_prob: Any, tau: float, tree: Tree) -> np.ndarray:
    """(V, N) bool: the learned cut. A node with prob >= tau is a stop node (leaves always are); the cut is the stop nodes with
    no stop ancestor. ValueError for a shape mismatch or a non-finite probability."""
    p = np.asarray(batch_prob, np.float64)
    if p.ndim != 2 or p.shape[1] != tree.n:
        raise ValueError(f"batch_prob must be (V, {tree.n}), got {p.shape}")
    if not np.isfinite(p).all():
        raise ValueError("a batch probability is not finite")
    stop = (p >= float(tau)) | (tree.l < 0)[None, :]
    below = np.zeros(p.shape, bool)  # a stop strictly above this node
    for k in range(tree.n):
        if tree.par[k] >= 0:
            pk = int(tree.par[k])
            below[:, k] = below[:, pk] | stop[:, pk]
    return stop & ~below


def cut_stats(visible: Any, tree: Tree, cut: Any, rho: float) -> Dict[str, np.ndarray]:
    """Per pose, for one cut (V, N): draw calls, drawn triangles (hidden included), visible triangles and the modelled cost."""
    vis = np.asarray(visible, bool)
    cut = np.asarray(cut, bool)
    if cut.shape != (vis.shape[0], tree.n):
        raise ValueError(f"cut must be ({vis.shape[0]}, {tree.n}), got {cut.shape}")
    draws, drawn, cost = [], [], []
    for sl in _chunks(vis.shape[0]):
        cnt = tree.counts(vis[sl])
        occ = (cnt > 0) & cut[sl][:, :, None]
        draws.append(occ.sum(axis=(1, 2)).astype(np.int64))
        drawn.append((occ * tree.T[None]).sum(axis=(1, 2)).astype(np.int64))
        cost.append((stop_cost(cnt, tree, rho) * cut[sl]).sum(axis=1))
    visible_tris = vis.astype(np.int64) @ tree.tris
    return {"draws": np.concatenate(draws), "drawn_tris": np.concatenate(drawn), "visible_tris": visible_tris,
            "cost": np.concatenate(cost)}


def cut_costs(visible: Any, tree: Tree, masks: Any, rho: float) -> np.ndarray:
    """(V, K) float: per pose, the modelled cost of each constant cut mask (K, N). Used to choose the best fixed depth."""
    vis = np.asarray(visible, bool)
    mk = np.asarray(masks, np.float64)
    if mk.ndim != 2 or mk.shape[1] != tree.n:
        raise ValueError(f"masks must be (K, {tree.n})")
    out = np.zeros((vis.shape[0], mk.shape[0]), np.float64)
    for sl in _chunks(vis.shape[0]):
        out[sl] = stop_cost(tree.counts(vis[sl]), tree, rho) @ mk.T
    return out


def best_fixed_depth(visible: Any, tree: Tree, rho: float, depth_max: int) -> Tuple[int, np.ndarray]:
    """The depth in 0..depth_max whose constant cut has the least total modelled cost over the given (training) poses, and the
    per-depth totals. A tie takes the shallower depth."""
    depth_list = list(range(0, int(depth_max) + 1))
    masks = np.stack([fixed_cut(tree, d) for d in depth_list])
    totals = cut_costs(visible, tree, masks, rho).sum(axis=0)
    return int(depth_list[int(np.argmin(totals))]), totals


def draw_stream(visible: Any, tree: Tree, cut: Any) -> np.ndarray:
    """int32 stream for the tool, one view after another: ndraws, then for each draw its count and its member groups. A draw is
    one (stop node, material) with a visible group under it, and it lists every group of that material under the node."""
    vis = np.asarray(visible, bool)
    cut = np.asarray(cut, bool)
    out: List[np.ndarray] = []
    for sl in _chunks(vis.shape[0]):
        cnt = tree.counts(vis[sl])
        occ = cnt > 0
        for i in range(cnt.shape[0]):
            draws: List[np.ndarray] = []
            for k in np.flatnonzero(cut[sl][i]):
                for m in np.flatnonzero(occ[i, k]):
                    mem = tree.members[int(k)]
                    draws.append(mem[tree.mat[mem] == m])
            out.append(np.array([len(draws)], np.int32))
            for mem in draws:
                out.append(np.array([mem.size], np.int32))
                out.append(mem.astype(np.int32))
    return np.concatenate(out) if out else np.zeros(0, np.int32)


def split_materials(groups: int, count: int, seed: int) -> np.ndarray:
    """(G,) int64: a material id in 0..count-1 per group, drawn from numpy's default_rng(seed). Deterministic; ValueError for
    no group or no material."""
    if int(groups) < 1 or int(count) < 1:
        raise ValueError(f"groups and count must be at least 1, got {groups} and {count}")
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(count), size=int(groups), dtype=np.int64)


# -- the guard (owner round 51 item 3; re-audit S2-4) ----------------------------------------------------------------------

def degenerate_reasons(prob: Any, tau: float, learned_cut: Any, fixed_cut_mask: Any,
                       constant_masks: Dict[int, Any]) -> List[str]:
    """Why the learned network made no decision on one mesh and seed. Empty when it decided something. The output is the same
    on every view; it keeps every node or drops every node on every view; its cut equals the best fixed depth's cut on every
    view; or its cut equals one constant depth's cut on every view."""
    p = np.asarray(prob, np.float64)
    if p.ndim != 2 or p.shape[0] < 1:
        raise ValueError(f"prob must be (V, N) with at least one view, got {p.shape}")
    reasons: List[str] = []
    if p.shape[0] > 1 and float(np.ptp(p, axis=0).max()) <= DEGENERATE_SPREAD:
        reasons.append("the output is the same on every view")
    if (p >= float(tau)).all():
        reasons.append("it keeps every node on every view (the root cut)")
    if (p < float(tau)).all():
        reasons.append("it drops every node on every view (the leaf cut)")
    cut = np.asarray(learned_cut, bool)
    V = cut.shape[0]
    if np.array_equal(cut, np.broadcast_to(np.asarray(fixed_cut_mask, bool), cut.shape)):
        reasons.append("its cut is the best fixed depth's cut on every view")
    for d, mask in sorted(constant_masks.items()):
        if np.array_equal(cut, np.broadcast_to(np.asarray(mask, bool), (V, cut.shape[1]))):
            reasons.append(f"its cut is the constant depth-{int(d)} cut on every view")
            break
    return reasons


def resident_gb(triangles: int, arms: int, bytes_per_triangle: int) -> float:
    """GPU memory, in GB, of the uploaded arm meshes of one view: one upload per arm, every draw's triangles."""
    return float(int(arms) * int(triangles) * int(bytes_per_triangle)) / float(1024 ** 3)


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


def net_arm(seed: Any) -> str:
    """The arm name of the learned cut of one training seed."""
    return f"learned_seed{int(seed)}"


# -- calibration and shells (third redesign) -----------------------------------------------------------------------------

def fit_cost(draws: Any, tris: Any, time_ns: Any) -> Tuple[float, float, float]:
    """Least squares of time = a * draws + b * triangles (no intercept) over the (view, depth) rows of a calibration. Returns
    (a, b, R^2). ValueError for fewer than three rows or a non-finite row."""
    x = np.column_stack([np.asarray(draws, np.float64).reshape(-1), np.asarray(tris, np.float64).reshape(-1)])
    y = np.asarray(time_ns, np.float64).reshape(-1)
    if x.shape[0] < 3 or y.size != x.shape[0]:
        raise ValueError("a fit needs at least three rows of one length")
    if not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError("a calibration row is not finite")
    coef = np.linalg.lstsq(x, y, rcond=None)[0]
    res = float(((y - x @ coef) ** 2).sum())
    tot = float(((y - y.mean()) ** 2).sum())
    return float(coef[0]), float(coef[1]), (1.0 - res / tot) if tot > 0 else 0.0


def shell_index(positions: Any, rig_centre: Any, distances: Any) -> np.ndarray:
    """(V,) int: per pose, the distance shell (index into `distances`) whose radius is nearest to the camera's distance from the
    rig centre."""
    pos = np.asarray(positions, np.float64).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    d = np.asarray(distances, np.float64).reshape(-1)
    r = np.linalg.norm(pos - rig, axis=1)
    return np.argmin(np.abs(r[:, None] - d[None, :]), axis=1).astype(np.int64)


def shell_totals(visible: Any, tree: Tree, shells: Any, far: Sequence[int], rho: float) -> Dict[int, Dict[str, Any]]:
    """Per far shell: the number of training views, their total fitted cost of the root cut and of the optimal cut, and whether
    the optimal cut is cheaper (qualifies). A shell with no view does not qualify."""
    vis = np.asarray(visible, bool)
    sh = np.asarray(shells, np.int64).reshape(-1)
    root = fixed_cut(tree, 0)
    out: Dict[int, Dict[str, Any]] = {}
    for s in far:
        m = sh == int(s)
        n = int(m.sum())
        if n == 0:
            out[int(s)] = {"views": 0, "root": 0.0, "oracle": 0.0, "qualifies": False}
            continue
        root_cost = float(cut_stats(vis[m], tree, np.broadcast_to(root, (n, tree.n)), rho)["cost"].sum())
        oracle_cost = float(cut_stats(vis[m], tree, optimal_cut(vis[m], tree, rho), rho)["cost"].sum())
        out[int(s)] = {"views": n, "root": root_cost, "oracle": oracle_cost, "qualifies": bool(oracle_cost < root_cost)}
    return out
