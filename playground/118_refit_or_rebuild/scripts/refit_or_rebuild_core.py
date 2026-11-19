"""
Idea 118 (a learned refit-or-rebuild decision per tree node in moving scenes): the gate sentence, its note and its GateSpec,
the refit and the SAH terms of a tree whose groups move, the labels (a subtree is refit-ok when refitting it is within the
factor of re-splitting it), the five features per candidate node, the small logistic network (bagged by seed), the threshold
rule, the learned rebuild roots, the network guard, and the synthetic motion paths. Numbers in, numbers out; numpy only. The
tree type and its build are idea 100's (loaded by path, as idea 97 loads idea 96's flow); nothing else of another idea is
imported.
Plan: .ignore/implementation/plan_refit_or_rebuild.md sections 2 and 3 (REDESIGNED 2026-11-13).

    GATE, DECLARED, GATE_SPEC      the redesigned gate sentence (plan section 2, verbatim), its tag and its GateSpec
    SAH_FACTOR, BUDGET_REBUILT     the baseline's rebuild factor and the calibration budget (plan 3.3)
    refit_boxes, sah_per_node      bottom-up boxes of a tree over moving group boxes, and the SAH term of each node (plan 3.4)
    node_depths, candidate_nodes   the depth of every node, and the inner nodes a rebuild root may be (depth at most the cap)
    subtree_members                the groups and the inner nodes under a node (static topology)
    resplit_sah                    the SAH sum of a subtree re-split from its own groups, as the tool's RebuildSubtree does
    learned_rebuild_roots          the top-most candidate nodes the network marks for a rebuild (plan 3.4)
    frame_tables                   per path: the five features and the refit-ok labels of the candidates (plan 3.5)
    train_logistic, predict_keep   the small network: class-balanced logistic regression on a seeded bootstrap of the rows
    choose_refit_tau               the largest rebuild threshold whose calibration share of refit-ok nodes rebuilt is within
                                   the budget (plan 3.5)
    network_guard, baseline_guard  the network-must-decide guard and the baseline-must-act guard, on the tool's rows (plan 3.8)
    split_motion_paths             the synthetic moving-object paths, seeded (plan 3.2)
    group_boxes_from_table         group boxes from idea 79's centroid and area (plan 3.2)
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
_SHARED = _PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# Idea 100's tree (node_core.py), loaded by path under a private name: the Tree type and build_tree are its own.
_NODE_CORE = _PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "node_core.py"
_spec = importlib.util.spec_from_file_location("idea100_node_core", _NODE_CORE)
assert _spec is not None and _spec.loader is not None
Q100 = importlib.util.module_from_spec(_spec)
sys.modules["idea100_node_core"] = Q100  # before exec: NamedTuple and dataclass lookups go by module name
_spec.loader.exec_module(Q100)
Tree = Q100.Tree
build_tree = Q100.build_tree

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED 2026-11-13
# (owner round 51 item 5): tagged [ambigious] [need revision] for the owner to read before a run.
GATE = ("for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea "
        "96's 9 merged meshes, on 8 held-out deterministic moving-object motion paths per mesh (32 frames each: paths 16 to 23 "
        "of split_motion_paths, the 12 training and 4 calibration paths excluded), taking each mesh's worst of 3 seeds: the "
        "median over the tier's meshes of the pooled sum over paths (each path's frames timed as one block) of the single-thread time of the learned refit-or-rebuild "
        "update (refit every node's box, compute each candidate node's refit-ok probability from the live tree, then rebuild "
        "the subtrees of the top-most candidate nodes, depth 4 or less, whose probability is below tau) / the same pooled sum "
        "of the baseline update (refit every frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value "
        "after the last rebuild) < 1, and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1, and the median over the tier's meshes of the learned "
        "update's pooled sum over paths and frames of the tree's SAH sum, divided by the baseline's, <= 1. Both updates are "
        "timed single-thread by idea 118's tool (build-variants/x118). Per tier, a pooled A/A control (the baseline timed "
        "twice, baseline_b / baseline) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does "
        "not, if a tier has fewer than 3 meshes, or if the GPU named by nvidia-smi is not the RTX 3080, the verdict is "
        "INCOMPLETE, recorded BLOCKED. The network must decide: on any mesh and seed where the learned arm never rebuilds, "
        "rebuilds the whole tree on every frame, gives the same refit-ok probability to every candidate node on every frame, "
        "or matches the baseline's rebuilds and SAH sum on every frame, or where the baseline never rebuilds, the verdict is "
        "INCOMPLETE, recorded BLOCKED (degenerate). The constant ablations (always refit, always rebuild, a rebuild of the whole "
        "tree every 8 frames) and the SAH sum against a fresh rebuild are reported only.")
DECLARED = ("REDESIGNED 2026-11-13, owner round 51 item 5; [ambigious] [need revision] (plan_refit_or_rebuild.md section 2)")

GROWTH_GRID = (1.05, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0, 2.5, 3.0)  # the no-model growth arm grid (training paths)

UNITS_EXPECTED = 3
SAH_FACTOR = 1.2  # the baseline rebuilds the whole tree when its SAH sum exceeds this factor times the value after the last rebuild
BUDGET_REBUILT = 0.05  # the share of refit-ok candidate nodes the threshold may rebuild on the calibration paths
MAX_ROOT_DEPTH = 4  # a rebuild root is an inner node at depth 4 or less (the top five levels; deeper nodes are never roots)
INTERVAL_FRAMES = 8  # the fixed-interval ablation rebuilds the whole tree after every 8th frame

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0),
              Criterion("median_quality_vs_baseline", "<=", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the usual engine rule for moving trees, timed in the same rounds on the same motion paths: refit every box each "
             "frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled time ratio (learned update time / baseline update time, a percentile CI from resampling the held-out "
          "motion path ids jointly across the tier's meshes, idea 56's draws, 10000, seed 20261109) and its worst-seed pooled "
          "SAH-sum ratio (learned / baseline, over paths and frames, a point ratio); the tier's pooled A/A control "
          "(baseline_b / baseline) is read before the gate; the network guard and the baseline guard are read before any "
          "verdict; the constant ablations and the SAH sum against a fresh rebuild are reported, never gated")


# -- the tree under moving boxes (plan 3.4) -----------------------------------------------------------------------------

def _leaves(tree: Tree) -> np.ndarray:
    return tree.left < 0


def refit_boxes(tree: Tree, group_min: Any, group_max: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(box_min (N, 3), box_max (N, 3)): a leaf takes its group's box, an inner node the union of its children. The topology
    is the tree's own; only the boxes move. Children have larger ids than their parent, so one reverse pass sees them first.
    ValueError when the group boxes do not cover the tree's leaves."""
    gmin = np.asarray(group_min, np.float64)
    gmax = np.asarray(group_max, np.float64)
    leaves = _leaves(tree)
    if gmin.shape != (int(leaves.sum()), 3) or gmax.shape != gmin.shape:
        raise ValueError(f"group boxes must be ({int(leaves.sum())}, 3), got {gmin.shape} and {gmax.shape}")
    n = int(tree.left.shape[0])
    bmin = np.empty((n, 3), np.float64)
    bmax = np.empty((n, 3), np.float64)
    for k in range(n - 1, -1, -1):
        if tree.left[k] < 0:
            g = int(tree.group[k])
            bmin[k] = gmin[g]
            bmax[k] = gmax[g]
        else:
            left, right = int(tree.left[k]), int(tree.right[k])
            bmin[k] = np.minimum(bmin[left], bmin[right])
            bmax[k] = np.maximum(bmax[left], bmax[right])
    return bmin, bmax


def sah_per_node(tree: Tree, box_min: Any, box_max: Any) -> np.ndarray:
    """(N,) float64: the surface area of each inner node's box, 0 for a leaf. The tree's SAH sum is the sum of this array."""
    ext = np.maximum(np.asarray(box_max, np.float64) - np.asarray(box_min, np.float64), 0.0)
    area = 2.0 * (ext[:, 0] * ext[:, 1] + ext[:, 1] * ext[:, 2] + ext[:, 2] * ext[:, 0])
    return np.where(_leaves(tree), 0.0, area)


def node_depths(tree: Tree) -> np.ndarray:
    """(N,) int64: the depth of every node, the root at 0."""
    n = int(tree.left.shape[0])
    depth = np.zeros(n, np.int64)
    for k in range(n):
        if tree.left[k] >= 0:
            depth[int(tree.left[k])] = depth[k] + 1
            depth[int(tree.right[k])] = depth[k] + 1
    return depth


def candidate_nodes(tree: Tree, max_depth: int = MAX_ROOT_DEPTH) -> np.ndarray:
    """(N,) bool: an inner node at depth max_depth or less. Only these are rebuild roots (the network decides for them); a leaf
    is never a root (a one-group subtree has nothing to re-split)."""
    return (~_leaves(tree)) & (node_depths(tree) <= int(max_depth))


def subtree_members(tree: Tree, root: int) -> Tuple[np.ndarray, np.ndarray]:
    """(groups, inner): the leaves' group indices and the inner node ids under `root` (root included when inner)."""
    groups: List[int] = []
    inner: List[int] = []
    stack = [int(root)]
    while stack:
        k = stack.pop()
        if tree.left[k] < 0:
            groups.append(int(tree.group[k]))
        else:
            inner.append(k)
            stack.append(int(tree.left[k]))
            stack.append(int(tree.right[k]))
    return np.asarray(sorted(groups), np.int64), np.asarray(sorted(inner), np.int64)


def resplit_sah(ids: Any, centres: Any, group_min: Any, group_max: Any) -> float:
    """The SAH sum of the inner nodes of a subtree re-split from its own groups `ids` (a rebuild's subtree, the tool's rule):
    the longest axis of the centroid box (the lowest axis on a tie), the sort key (coordinate, group index), the first half
    to the left child. Boxes are the union of the groups' boxes. The sum is over the re-split inner nodes only."""
    ids = np.asarray(ids, np.int64).reshape(-1)
    if ids.size <= 1:
        return 0.0
    c = centres[ids]
    axis = int(np.argmax(c.max(axis=0) - c.min(axis=0)))
    order = np.lexsort((ids, c[:, axis]))
    sorted_ids = ids[order]
    ext = np.maximum(group_max[ids].max(axis=0) - group_min[ids].min(axis=0), 0.0)
    own = 2.0 * (ext[0] * ext[1] + ext[1] * ext[2] + ext[2] * ext[0])
    half = sorted_ids.size // 2
    return float(own + resplit_sah(sorted_ids[:half], centres, group_min, group_max)
                 + resplit_sah(sorted_ids[half:], centres, group_min, group_max))


def learned_rebuild_roots(keep_prob: Any, tau: float, tree: Tree, max_depth: int = MAX_ROOT_DEPTH) -> List[int]:
    """The rebuild roots of one frame (plan 3.4): the top-most candidate nodes (inner, depth at most max_depth) whose
    refit-ok probability is below tau. A node under a chosen root is never chosen again. The tool's ChooseRoots does the same
    walk in breadth-first order. ValueError when the probabilities do not cover N."""
    p = np.asarray(keep_prob, np.float64).reshape(-1)
    n = int(tree.left.shape[0])
    if p.shape[0] != n:
        raise ValueError(f"keep_prob has {p.shape[0]} values for {n} nodes")
    cand = candidate_nodes(tree, max_depth)
    covered = np.zeros(n, bool)
    roots: List[int] = []
    for k in range(n):
        if covered[k]:
            if tree.left[k] >= 0:
                covered[int(tree.left[k])] = True
                covered[int(tree.right[k])] = True
            continue
        if cand[k] and p[k] < float(tau):
            roots.append(k)
            covered[int(tree.left[k])] = True
            covered[int(tree.right[k])] = True
    return roots


# -- the no-model growth arm (idea 118 backlog: a per-node surface-area growth threshold, reported only) ------------------

def candidate_parents(tree: Tree, max_depth: int = MAX_ROOT_DEPTH) -> Tuple[np.ndarray, np.ndarray]:
    """(cand, parent): the candidate node ids in ascending order (candidate_nodes) and, for each, the index in cand of its
    parent (-1 for the root). A candidate's parent is always a candidate: it is inner and one level shallower."""
    cand = np.flatnonzero(candidate_nodes(tree, max_depth))
    index = {int(k): i for i, k in enumerate(cand)}
    n = int(tree.left.shape[0])
    parent_node = np.full(n, -1, np.int64)
    for k in range(n):
        if tree.left[k] >= 0:
            parent_node[int(tree.left[k])] = k
            parent_node[int(tree.right[k])] = k
    parent = np.array([index.get(int(parent_node[int(k)]), -1) for k in cand], np.int64)
    return cand, parent


def growth_rebuild_roots(sa_now: Any, sa_ref: Any, tau: float, cand_parent: Any) -> Tuple[List[int], np.ndarray]:
    """The growth rule of one frame, no model: a candidate is marked when its box area now is above tau times its reference
    (its area at its last rebuild). The roots are the top-most marked candidates, walked the way ChooseRoots walks them
    (ascending candidate order, a candidate under a chosen root is skipped). Returns (roots as candidate indexes, covered
    (C,) bool: a root or under one, the nodes whose reference is reset after the rebuild). ValueError for mismatched shapes."""
    now = np.asarray(sa_now, np.float64).reshape(-1)
    ref = np.asarray(sa_ref, np.float64).reshape(-1)
    parent = np.asarray(cand_parent, np.int64).reshape(-1)
    if not (now.shape == ref.shape == parent.shape):
        raise ValueError(f"areas {now.shape}, references {ref.shape} and parents {parent.shape} must cover the same candidates")
    grown = now > float(tau) * ref
    covered = np.zeros(now.size, bool)
    roots: List[int] = []
    for c in range(now.size):
        p = int(parent[c])
        if p >= 0 and covered[p]:
            covered[c] = True
            continue
        if grown[c]:
            roots.append(c)
            covered[c] = True
    return roots, covered


def growth_path_sums(tree0: Tree, boxes: Any, grid: Any, max_depth: int = MAX_ROOT_DEPTH) -> Dict[str, Any]:
    """One path's training-frame cost of the growth rule for each threshold of `grid`, and of the baseline rule (plan 3.3), as
    sums over the path's frames. A proxy, not a timing: the time is the node count touched per frame (every node refit, plus
    the inner nodes re-split by the rebuilt roots, or the whole tree for the baseline); the quality is the tree's SAH sum with
    each rebuilt root's subtree re-split from its own groups in its frame. The topology is tree0's (the same stated limit as
    the labels). A candidate's reference is its box area at its last rebuild, as the tool keeps it. Resplits are cached per
    frame. Returns {"time": (T,), "sah": (T,), "rebuilt_nodes": (T,), "baseline_time", "baseline_sah",
    "baseline_rebuilt_nodes"}. ValueError for a bad grid or box array."""
    b = np.asarray(boxes, np.float64)
    values = np.asarray(grid, np.float64).reshape(-1)
    if b.ndim != 3 or b.shape[2] != 6:
        raise ValueError(f"boxes must be (F, G, 6), got {b.shape}")
    if values.size == 0 or not (values > 0.0).all():
        raise ValueError("the growth grid must hold positive thresholds")
    frames, groups = int(b.shape[0]), int(b.shape[1])
    n = int(tree0.left.shape[0])
    leaves = _leaves(tree0)
    if int(leaves.sum()) != groups:
        raise ValueError(f"{groups} group boxes for {int(leaves.sum())} leaves")
    cand, parent = candidate_parents(tree0, max_depth)
    members = [subtree_members(tree0, int(k)) for k in cand]
    inner_count = np.array([len(m[1]) for m in members], np.int64)
    c_count = int(cand.size)
    sa_c = np.zeros((frames, c_count), np.float64)
    sub_refit = np.zeros((frames, c_count), np.float64)
    total = np.zeros(frames, np.float64)
    for f in range(frames):
        rmin, rmax = refit_boxes(tree0, b[f, :, :3], b[f, :, 3:])
        sa = sah_per_node(tree0, rmin, rmax)
        total[f] = float(sa.sum())
        sa_c[f] = sa[cand]
        sub_refit[f] = [float(sa[members[c][1]].sum()) for c in range(c_count)]
    cache: Dict[Tuple[int, int], float] = {}
    all_groups = np.arange(groups, dtype=np.int64)
    inner_total = int(np.count_nonzero(~leaves))

    def resplit(f: int, c: int) -> float:
        # c == -1: the whole tree (the baseline's rebuild); otherwise candidate c's own groups.
        key = (f, c)
        if key not in cache:
            cen = 0.5 * (b[f, :, :3] + b[f, :, 3:])
            ids = all_groups if c < 0 else members[c][0]
            cache[key] = resplit_sah(ids, cen, b[f, :, :3], b[f, :, 3:])
        return cache[key]

    out_time = np.zeros(values.size, np.float64)
    out_sah = np.zeros(values.size, np.float64)
    out_nodes = np.zeros(values.size, np.float64)
    for t, tau in enumerate(values):
        ref = sa_c[0].copy()
        for f in range(frames):
            roots, covered = growth_rebuild_roots(sa_c[f], ref, float(tau), parent)
            frame_sah = float(total[f])
            nodes = 0
            for r in roots:
                frame_sah += resplit(f, r) - float(sub_refit[f, r])
                nodes += int(inner_count[r])
            ref[covered] = sa_c[f][covered]
            out_time[t] += n + nodes
            out_sah[t] += frame_sah
            out_nodes[t] += nodes
    base_ref = float(total[0])
    base_time = base_sah = base_nodes = 0.0
    for f in range(frames):
        nodes = 0
        frame_sah = float(total[f])
        if total[f] > SAH_FACTOR * base_ref:
            frame_sah = resplit(f, -1)
            nodes = inner_total
            base_ref = float(total[f])
        base_time += n + nodes
        base_sah += frame_sah
        base_nodes += nodes
    return {"time": out_time, "sah": out_sah, "rebuilt_nodes": out_nodes, "baseline_time": base_time,
            "baseline_sah": base_sah, "baseline_rebuilt_nodes": base_nodes}


def choose_growth_tau(grid: Any, time: Any, sah: Any, baseline_time: float, baseline_sah: float) -> Dict[str, Any]:
    """The growth threshold of the no-model arm, chosen on the training paths only: among the grid values whose pooled SAH sum
    is at most the baseline's (the gate's quality criterion), the one with the lowest pooled time ratio to the baseline (the
    gate's time criterion; the smaller threshold on a tie). When no value keeps the quality, the lowest SAH ratio. Returns the
    tau, its index, and every value's time ratio, SAH ratio and eligibility. ValueError for a non-positive baseline or shapes."""
    values = np.asarray(grid, np.float64).reshape(-1)
    t = np.asarray(time, np.float64).reshape(-1)
    q = np.asarray(sah, np.float64).reshape(-1)
    if not (values.shape == t.shape == q.shape) or values.size == 0:
        raise ValueError("grid, time and sah must cover the same non-empty thresholds")
    if float(baseline_time) <= 0.0 or float(baseline_sah) <= 0.0:
        raise ValueError("the baseline time and SAH sum must be positive")
    time_ratio = t / float(baseline_time)
    sah_ratio = q / float(baseline_sah)
    eligible = sah_ratio <= 1.0
    if eligible.any():
        idx = int(np.flatnonzero(eligible)[int(np.argmin(time_ratio[eligible]))])
    else:
        idx = int(np.argmin(sah_ratio))
    return {"tau": float(values[idx]), "index": idx, "time_ratio": time_ratio, "sah_ratio": sah_ratio,
            "eligible": eligible}


# -- the labels, the features and the tables of one path (plan 3.5) -----------------------------------------------------

FEATURES = ("log(1 + triangles under the node / mean triangles per group)", "depth / max depth",
            "log growth of the node's SAH since frame 0", "the centre's move since the previous frame over the frame-0 "
            "diagonal", "log(1 + frame)")


def frame_tables(tree0: Tree, boxes: Any, max_depth: int = MAX_ROOT_DEPTH, labels: bool = True,
                 fresh: bool = False) -> Dict[str, np.ndarray]:
    """One path. `boxes` (F, G, 6) float64: the group boxes of each frame (min xyz, max xyz); tree0 is the tree built on frame
    0 (idea 100's build_tree). For each candidate node k (inner, depth at most max_depth; `candidates` lists them):
      features (F, C, 5): the five FEATURES of plan 3.5, computed on tree0's own topology and triangle sums;
      good (F, C) bool: refit-ok, when the subtree of k refit to the frame's boxes (sa_refit summed over its inner nodes) is
      within SAH_FACTOR of the same groups re-split from their own boxes (resplit_sah). Only when labels is True.
    sa_refit_total (F,): the SAH sum of tree0 refit to each frame. sa_fresh_total (F,): the SAH sum of a fresh build on each
    frame's centroids (its own topology), computed only when fresh is True (reported, never gated)."""
    b = np.asarray(boxes, np.float64)
    if b.ndim != 3 or b.shape[2] != 6:
        raise ValueError(f"boxes must be (F, G, 6), got {b.shape}")
    frames, groups = int(b.shape[0]), int(b.shape[1])
    leaves = _leaves(tree0)
    if int(leaves.sum()) != groups:
        raise ValueError(f"{groups} group boxes for {int(leaves.sum())} leaves")
    tri_group = np.zeros(groups, np.int64)
    tri_group[tree0.group[leaves]] = tree0.triangles[leaves]
    mean_tri = max(float(tri_group.mean()), 1.0)
    depth = node_depths(tree0).astype(np.float64)
    max_d = max(float(depth.max()), 1.0)
    cand = np.flatnonzero((~leaves) & (depth <= float(max_depth)))
    c = int(cand.size)
    tri_ratio = np.log1p(tree0.triangles.astype(np.float64)[cand] / mean_tri)
    depth_norm = depth[cand] / max_d
    members = {int(k): subtree_members(tree0, int(k)) for k in cand}
    rmin0, rmax0 = refit_boxes(tree0, b[0, :, :3], b[0, :, 3:])
    sa0 = sah_per_node(tree0, rmin0, rmax0)
    diag = np.linalg.norm(rmax0 - rmin0, axis=1) + 1e-6
    prev_centre = 0.5 * (rmin0 + rmax0)
    feats = np.zeros((frames, c, 5), np.float64)
    good = np.zeros((frames, c), bool)
    sa_refit_total = np.zeros(frames, np.float64)
    sa_fresh_total = np.zeros(frames, np.float64)
    for f in range(frames):
        gmin, gmax = b[f, :, :3], b[f, :, 3:]
        rmin, rmax = refit_boxes(tree0, gmin, gmax)
        sa = sah_per_node(tree0, rmin, rmax)
        sa_refit_total[f] = float(sa.sum())
        centre = 0.5 * (rmin + rmax)
        move = np.linalg.norm(centre - prev_centre, axis=1) / diag
        prev_centre = centre
        growth = np.log((sa[cand] + 1e-6) / (sa0[cand] + 1e-6))
        feats[f] = np.column_stack([tri_ratio, depth_norm, growth, move[cand], np.full(c, np.log1p(f))])
        if labels:
            cen = 0.5 * (gmin + gmax)
            for ci, k in enumerate(cand):
                groups_k, inner_k = members[int(k)]
                refit_sub = float(sa[inner_k].sum())
                resplit_sub = resplit_sah(groups_k, cen, gmin, gmax)
                good[f, ci] = refit_sub <= SAH_FACTOR * resplit_sub
        if fresh:
            fresh_tree = build_tree(0.5 * (gmin + gmax), tri_group)
            fmin, fmax = refit_boxes(fresh_tree, gmin, gmax)
            sa_fresh_total[f] = float(sah_per_node(fresh_tree, fmin, fmax).sum())
    return {"candidates": cand, "features": feats, "good": good, "sa_refit_total": sa_refit_total,
            "sa_fresh_total": sa_fresh_total}


# -- the network (plan 3.5) ---------------------------------------------------------------------------------------------

def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def train_logistic(features: Any, good: Any, seed: int, steps: int = 500, rate: float = 0.1,
                   l2: float = 1e-4) -> np.ndarray:
    """Class-balanced logistic regression by plain gradient descent from zero weights, on a bootstrap resample of the rows
    drawn with np.random.default_rng(seed): the seed names the network (three seeds, three networks). `features` (M, D),
    `good` (M,) bool; returns the (D + 1,) weights, the last one the bias. ValueError when the labels hold one class only,
    or when the resample does."""
    x = np.asarray(features, np.float64)
    y0 = np.asarray(good, bool).astype(np.float64).reshape(-1)
    if x.ndim != 2 or x.shape[0] != y0.shape[0]:
        raise ValueError(f"features {x.shape} and labels {y0.shape} must cover the same rows")
    rng = np.random.default_rng(int(seed))
    idx = rng.integers(0, x.shape[0], x.shape[0])
    x = x[idx]
    y = y0[idx]
    pos = float(y.mean())
    if not (0.0 < pos < 1.0):
        raise ValueError("the labels need both classes")
    design = np.column_stack([x, np.ones(x.shape[0])])
    row_w = np.where(y > 0.5, 0.5 / pos, 0.5 / (1.0 - pos))
    w = np.zeros(design.shape[1], np.float64)
    for _ in range(int(steps)):
        grad = design.T @ (row_w * (_sigmoid(design @ w) - y)) / float(x.shape[0]) + float(l2) * w
        w = w - float(rate) * grad
    return w


def predict_keep(weights: Any, features: Any) -> np.ndarray:
    """The refit-ok probability of each row of `features` (M, D), from train_logistic's weights (D + 1,)."""
    x = np.asarray(features, np.float64)
    w = np.asarray(weights, np.float64).reshape(-1)
    if x.ndim != 2 or x.shape[1] + 1 != w.shape[0]:
        raise ValueError(f"features {x.shape} do not match weights {w.shape}")
    return _sigmoid(np.column_stack([x, np.ones(x.shape[0])]) @ w)


def choose_refit_tau(probs: Any, good: Any, budget: float) -> float:
    """The largest tau whose rule rebuilds at most `budget` of the refit-ok nodes over the calibration rows: the share is
    sum(good & (prob < tau)) / sum(good), which only grows with tau, so the rule is a search over the candidates 0, every
    distinct probability and a value above 1 (which rebuilds every node), a binary search keeps the largest candidate within
    the budget. Candidate 0 always qualifies. With no good node the largest candidate is returned. ValueError for a negative
    budget or mismatched shapes."""
    p = np.asarray(probs, np.float64)
    ok = np.asarray(good, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if p.ndim != 2 or p.shape != ok.shape:
        raise ValueError(f"probs {p.shape} and good {ok.shape} must cover the same rows and nodes")
    total = int(ok.sum())
    candidates = np.unique(np.concatenate([[0.0], p.reshape(-1), [1.0 + 1e-9]]))

    def share(tau: float) -> float:
        if total == 0:
            return 0.0
        return float((ok & (p < tau)).sum()) / float(total)

    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if share(float(candidates[mid])) <= float(budget):
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


# -- the guards (plan 3.8) ----------------------------------------------------------------------------------------------

def network_guard(learned: Dict[str, Any], baseline: Dict[str, Any], nodes: int) -> List[str]:
    """Why the learned arm of one mesh and seed made no decision (empty when it did). `learned` holds (held paths, frames)
    arrays: rebuilt_roots, rebuilt_nodes, sah_sum, refit_min, refit_max (the live refit-ok probabilities of the candidate
    nodes, min and max over them). `baseline` holds rebuilt_nodes and sah_sum of the baseline arm on the same rows. Reasons:
    never rebuilds; rebuilds the whole tree on every frame (drops everything); the same probability on every candidate on
    every frame (same output on every view); matches the baseline's rebuilds and SAH sum on every frame (changes nothing
    beyond the baseline)."""
    reasons: List[str] = []
    roots = np.asarray(learned["rebuilt_roots"], np.int64)
    nodes_rebuilt = np.asarray(learned["rebuilt_nodes"], np.int64)
    if int(roots.sum()) == 0:
        reasons.append("the learned arm never rebuilds (keeps everything)")
    if nodes_rebuilt.size and bool((nodes_rebuilt == int(nodes)).all()):
        reasons.append("the learned arm rebuilds the whole tree on every frame (drops everything)")
    lo = np.asarray(learned["refit_min"], np.float64)
    hi = np.asarray(learned["refit_max"], np.float64)
    if lo.size and bool((hi == lo).all()):
        reasons.append("the learned arm gives the same refit-ok probability to every candidate on every frame")
    same_nodes = np.array_equal(nodes_rebuilt, np.asarray(baseline["rebuilt_nodes"], np.int64))
    same_sah = bool(np.allclose(np.asarray(learned["sah_sum"], np.float64), np.asarray(baseline["sah_sum"], np.float64),
                                rtol=1e-9, atol=0.0))
    if same_nodes and same_sah and nodes_rebuilt.size:
        reasons.append("the learned arm changes nothing beyond the baseline (same rebuilds and SAH sum on every frame)")
    return reasons


def unearned_pass(learned_time: float, learned_quality: float, ablations: Dict[str, Dict[str, float]]) -> List[str]:
    """The constant ablations that already reach the learned arm's result: at least as fast (their time ratio to the baseline
    at most the learned arm's) with an SAH-sum ratio at most the learned arm's. Each value is {"time": ..., "quality": ...}.
    A PASS with such an ablation is marked unearned (tagged, the verdict itself is unchanged). NaN never qualifies."""
    out: List[str] = []
    for name, v in ablations.items():
        t, q = float(v["time"]), float(v["quality"])
        if np.isfinite(t) and np.isfinite(q) and t <= float(learned_time) and q <= float(learned_quality):
            out.append(name)
    return out


def baseline_guard(baseline_roots: Any) -> List[str]:
    """Why the baseline did not act on one mesh (empty when it did): it never rebuilt on the held-out frames."""
    roots = np.asarray(baseline_roots, np.int64)
    if roots.size and int(roots.sum()) == 0:
        return ["the baseline never rebuilds on the held-out frames, so the comparison measures two refits"]
    return []


# -- inputs (plan 3.2) --------------------------------------------------------------------------------------------------

def group_boxes_from_table(centre: Any, area: Any) -> np.ndarray:
    """(G, 6) float64 group boxes from idea 79's centroid and area: a cube of side sqrt(area) centred on the centroid. The
    groups.csv table has no triangle boxes; this is the stated stand-in (plan limits). ValueError for a non-positive area."""
    c = np.asarray(centre, np.float64).reshape(-1, 3)
    a = np.asarray(area, np.float64).reshape(-1)
    if c.shape[0] != a.shape[0]:
        raise ValueError(f"{c.shape[0]} centroids and {a.shape[0]} areas")
    if not (np.isfinite(a).all() and (a > 0.0).all()):
        raise ValueError("a group area is not positive")
    half = 0.5 * np.sqrt(a)[:, None]
    return np.column_stack([c - half, c + half])


def split_motion_paths(boxes0: Any, paths: int, frames: int, seed: int, slab_share: float = 0.25, turn: float = 0.3,
                       shift: float = 0.05) -> np.ndarray:
    """(paths, frames, G, 6) float64: a seeded moving-object scene. Path p (rng seed + p) takes a slab of groups along a random
    axis (slab_share of the groups, by centroid order), turns it about a random axis by turn * sin(2 pi f / frames) radians
    about the slab's centre and moves it by shift * scene size along a random direction, both sine-shaped and zero at frame 0
    (so frame 0 is the input boxes). A moving group's box is the axis-aligned bound of its rotated corners; the others stay.
    ValueError for a bad share or count."""
    b = np.asarray(boxes0, np.float64).reshape(-1, 6)
    groups = int(b.shape[0])
    if paths < 1 or frames < 1 or groups < 1 or not (0.0 < slab_share <= 1.0):
        raise ValueError("paths, frames and groups must be positive and slab_share in (0, 1]")
    cen = 0.5 * (b[:, :3] + b[:, 3:])
    extent = float((b[:, 3:].max(axis=0) - b[:, :3].min(axis=0)).max())
    count = max(1, int(round(slab_share * groups)))
    out = np.empty((paths, frames, groups, 6), np.float64)
    for p in range(paths):
        rng = np.random.default_rng(seed + p)
        axis = int(rng.integers(3))
        order = np.argsort(cen[:, axis], kind="stable")
        start = int(rng.integers(0, groups - count + 1))
        moving = np.zeros(groups, bool)
        moving[order[start:start + count]] = True
        pivot = cen[moving].mean(axis=0)
        turn_axis = rng.normal(size=3)
        turn_axis /= np.linalg.norm(turn_axis)
        move_dir = rng.normal(size=3)
        move_dir /= np.linalg.norm(move_dir)
        phase = float(rng.uniform(0.0, 2.0 * np.pi))
        lo, hi = b[moving, :3], b[moving, 3:]
        corners = np.stack([np.stack([(hi if (k >> a) & 1 else lo)[:, a] for a in range(3)], axis=-1)
                            for k in range(8)], axis=1)  # (M, 8, 3)
        kx = np.array([[0.0, -turn_axis[2], turn_axis[1]], [turn_axis[2], 0.0, -turn_axis[0]],
                       [-turn_axis[1], turn_axis[0], 0.0]])
        for f in range(frames):
            s = np.sin(2.0 * np.pi * f / frames)
            theta = turn * s
            rot = np.eye(3) + np.sin(theta) * kx + (1.0 - np.cos(theta)) * (kx @ kx)
            offset = shift * extent * (np.sin(2.0 * np.pi * f / frames + phase) - np.sin(phase)) * move_dir
            moved = (corners - pivot) @ rot.T + pivot + offset
            frame = b.copy()
            frame[moving, :3] = moved.min(axis=1)
            frame[moving, 3:] = moved.max(axis=1)
            out[p, f] = frame
    return out
