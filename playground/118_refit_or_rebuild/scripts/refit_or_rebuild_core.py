"""
Idea 118 (a learned refit-or-rebuild decision per tree node in moving scenes): the gate sentence, its note and its GateSpec,
the refit and the SAH terms of a tree whose groups move, the per-frame tables and features, the small logistic network, the
threshold rule, the learned rebuild roots and the synthetic motion paths. Numbers in, numbers out; numpy only. The tree type
and its build are idea 100's (loaded by path, as idea 97 loads idea 96's flow); nothing else of another idea is imported.
Plan: .ignore/implementation/plan_refit_or_rebuild.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    SAH_FACTOR, BUDGET_REBUILT     the baseline's rebuild factor and the calibration budget (plan 3.3)
    refit_boxes, sah_per_node      bottom-up boxes of a tree over moving group boxes, and the SAH term of each node (plan 3.4)
    node_depths                    the depth of every node (plan 3.5)
    learned_rebuild_roots          the top-most inner nodes the network marks for a rebuild (plan 3.4)
    frame_tables                   per frame: refit and fresh SAH, the refit-ok labels and the five features (plan 3.5)
    fit_logistic, predict_keep     the small network: class-balanced logistic regression, plain gradient descent (plan 3.5)
    choose_refit_tau               the largest rebuild threshold whose calibration share of refit-ok nodes rebuilt is within
                                   the budget (plan 3.5)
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

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea "
        "96's 9 merged meshes, on 8 held-out deterministic moving-object motion paths per mesh (32 frames each: paths 16 to 23 "
        "of split_motion_paths, the 12 training and 4 calibration paths excluded), taking each mesh's worst of 3 seeds: the "
        "median over the tier's meshes of the pooled sum over paths and frames of the CPU time per frame of the learned "
        "refit-or-rebuild update (refit every node's box, then rebuild the subtrees below the network's top-most nodes whose "
        "refit-ok probability is below tau) / the same pooled sum of the baseline update (refit every frame, rebuild the whole "
        "tree when its SAH sum has grown past 1.2 times its value after the last rebuild) < 1, and the upper end of its 95 % "
        "bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, "
        "< 1. Both updates are timed single-thread by idea 118's tool (build-variants/x118). Per tier, a pooled A/A control "
        "(the baseline timed twice, baseline_b / baseline) must have a CI half-width of at most 0.5 % and a ratio within "
        "0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the GPU named by nvidia-smi is not the RTX "
        "3080, the verdict is INCOMPLETE, recorded BLOCKED. Tree quality (the SAH sum against a fresh rebuild) and the "
        "correctness checks are reported only.")
DECLARED = ("PROPOSED 2026-11-13, not yet confirmed by the owner (plan_refit_or_rebuild.md section 2)")

UNITS_EXPECTED = 3
SAH_FACTOR = 1.2  # the baseline rebuilds the whole tree when its SAH sum exceeds this factor times the value after the last rebuild
BUDGET_REBUILT = 0.05  # the share of refit-ok nodes the threshold may rebuild on the calibration paths

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the usual engine rule for moving trees, timed in the same rounds on the same motion paths: refit every box each "
             "frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned update CPU time) / (baseline update CPU time), with a percentile CI from resampling the "
          "held-out motion path ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control (baseline_b / baseline, the same statistic) is read before the gate; the SAH quality against a "
          "fresh rebuild, the rebuilt roots and nodes, and the network's inference time are reported, never gated")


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


def learned_rebuild_roots(keep_prob: Any, tau: float, tree: Tree) -> List[int]:
    """The rebuild roots of one frame (plan 3.4): the top-most inner nodes whose refit-ok probability is below tau. A node
    under a chosen root is never chosen again, and a leaf is never a root (a single-group subtree has nothing to re-split).
    The tool's ChooseRoots does the same walk in breadth-first order. ValueError when the probabilities do not cover N."""
    p = np.asarray(keep_prob, np.float64).reshape(-1)
    n = int(tree.left.shape[0])
    if p.shape[0] != n:
        raise ValueError(f"keep_prob has {p.shape[0]} values for {n} nodes")
    covered = np.zeros(n, bool)
    roots: List[int] = []
    for k in range(n):
        if covered[k]:
            if tree.left[k] >= 0:
                covered[int(tree.left[k])] = True
                covered[int(tree.right[k])] = True
            continue
        if tree.left[k] >= 0 and p[k] < float(tau):
            roots.append(k)
            covered[int(tree.left[k])] = True
            covered[int(tree.right[k])] = True
    return roots


# -- the tables and features of one path (plan 3.5) ---------------------------------------------------------------------

def frame_tables(tree0: Tree, boxes: Any) -> Dict[str, np.ndarray]:
    """One path. `boxes` (F, G, 6) float64: the group boxes of each frame (min xyz, max xyz); tree0 is the tree built on frame
    0 (idea 100's build_tree, group triangle counts in its node sums). Per frame: the SAH term of each node of tree0 with its
    refit boxes (sa_refit) and of a fresh build on that frame's centroids (sa_fresh; a fresh build has the same topology,
    checked), good = refit SAH <= SAH_FACTOR * fresh SAH on inner nodes (leaves are never good-counted), and five features
    per node: log(1 + triangles / mean leaf triangles), depth / max depth, log growth of the node's SAH since frame 0, the
    centre's move since the previous frame over the frame-0 diagonal, and log(1 + frame). Returns float64/bool arrays."""
    b = np.asarray(boxes, np.float64)
    if b.ndim != 3 or b.shape[2] != 6:
        raise ValueError(f"boxes must be (F, G, 6), got {b.shape}")
    frames, groups = int(b.shape[0]), int(b.shape[1])
    leaves = _leaves(tree0)
    n = int(tree0.left.shape[0])
    if int(leaves.sum()) != groups:
        raise ValueError(f"{groups} group boxes for {int(leaves.sum())} leaves")
    tri_group = np.zeros(groups, np.int64)
    tri_group[tree0.group[leaves]] = tree0.triangles[leaves]
    mean_tri = max(float(tri_group.mean()), 1.0)
    depth = node_depths(tree0).astype(np.float64)
    max_depth = max(float(depth.max()), 1.0)
    tri_ratio = np.log1p(tree0.triangles.astype(np.float64) / mean_tri)
    rmin0, rmax0 = refit_boxes(tree0, b[0, :, :3], b[0, :, 3:])
    sa0 = sah_per_node(tree0, rmin0, rmax0)
    diag = np.linalg.norm(rmax0 - rmin0, axis=1) + 1e-6
    prev_centre = 0.5 * (rmin0 + rmax0)
    sa_refit = np.zeros((frames, n), np.float64)
    sa_fresh = np.zeros((frames, n), np.float64)
    good = np.zeros((frames, n), bool)
    feats = np.zeros((frames, n, 5), np.float64)
    for f in range(frames):
        gmin, gmax = b[f, :, :3], b[f, :, 3:]
        rmin, rmax = refit_boxes(tree0, gmin, gmax)
        sa_refit[f] = sah_per_node(tree0, rmin, rmax)
        fresh = build_tree(0.5 * (gmin + gmax), tri_group)
        if not (np.array_equal(fresh.left, tree0.left) and np.array_equal(fresh.right, tree0.right)):
            raise ValueError("a fresh build changed the topology; the rebuild must keep the node shape")
        fmin, fmax = refit_boxes(fresh, gmin, gmax)
        sa_fresh[f] = sah_per_node(fresh, fmin, fmax)
        good[f] = (sa_refit[f] <= SAH_FACTOR * sa_fresh[f]) & ~leaves
        centre = 0.5 * (rmin + rmax)
        move = np.linalg.norm(centre - prev_centre, axis=1) / diag
        prev_centre = centre
        growth = np.log((sa_refit[f] + 1e-6) / (sa0 + 1e-6))
        feats[f] = np.column_stack([tri_ratio, depth / max_depth, growth, move, np.full(n, np.log1p(f))])
    return {"sa_refit": sa_refit, "sa_fresh": sa_fresh, "good": good, "features": feats, "inner": ~leaves}


# -- the network (plan 3.5) ---------------------------------------------------------------------------------------------

def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def fit_logistic(features: Any, good: Any, steps: int = 500, rate: float = 0.1, l2: float = 1e-4) -> np.ndarray:
    """Class-balanced logistic regression by plain gradient descent from zero weights (deterministic, no random draw).
    `features` (M, D), `good` (M,) bool; returns the (D + 1,) weights, the last one the bias. ValueError when the labels
    hold one class only."""
    x = np.asarray(features, np.float64)
    y = np.asarray(good, bool).astype(np.float64).reshape(-1)
    if x.ndim != 2 or x.shape[0] != y.shape[0]:
        raise ValueError(f"features {x.shape} and labels {y.shape} must cover the same rows")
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
    """The refit-ok probability of each row of `features` (M, D), from fit_logistic's weights (D + 1,)."""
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
