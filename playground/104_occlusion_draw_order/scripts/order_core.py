"""
Idea 104 (a learned draw order for early depth rejection): the gate sentence, its note, its GateSpec and the pure order
rules. Numbers and trees in, group orders out; numpy only, no import of another idea (only the engine's gate_spec, as idea
97's pick_core does). The tree is idea 100's node_core.Tree, passed in by run_flow.py (its fields are read by name here).
Plan: .ignore/implementation/plan_occlusion_draw_order.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the gate sentence (plan section 2, verbatim, redesigned by the owner in round 51 item 5:
                                   the depth buffer is cleared before each draw), its note and its GateSpec
    FRONT, FRONT_B, learned_arm    the arm names of the draw (front_to_back, its A/A twin, learned_seed<S>)
    nearest_box_distance           distance from the camera to the nearest point of each tree node's box
    order_groups                   the learned order: children by descending score, groups in leaf order
    front_to_back                  the baseline order: children by ascending nearest-point distance, the same walk
    regression_targets             the network's target per node and view: log1p of the visible pixels
    check_order                    a per-view order must be a permutation of the groups (ValueError otherwise)
    degenerate_problems            the network-must-decide guard of one mesh and seed (owner round 51 item 3, 90 % rule)
    mean_rank_distance             reported: mean rank displacement of the learned order from front-to-back
    constant_order                 reported ablation: the constant network output, one order for every view
    leaf_node_of_group             the --node-of-group map of the tool: the leaf node holding each group
    subtree_pixel_sums             per node, the pixels of the groups under it (the tool sums per leaf only)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Redesigned by the owner
# in round 51 item 5 (the depth buffer is cleared before each draw, in every arm); tagged for the owner to read.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU time (N = 512 draws per timer query, "
        "the depth buffer cleared before each draw in every arm) of drawing all of the mesh's groups in the network's node "
        "order / in front-to-back order of the node boxes' nearest points, with a fragment shader of fixed cost (64 dependent "
        "arithmetic steps per pixel, so rejected pixels matter), < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A "
        "control (front-to-back drawn from two uploads) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % "
        "of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the "
        "RTX 3080. Overdraw is reported.")
DECLARED = ("Gate redesigned 2026-11-13 by the owner (round 51, item 5: the depth buffer cleared before each draw) "
            "[ambigious] [need revision] (plan_occlusion_draw_order.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_front_to_back", "<", 1.0), Criterion("ci_upper_vs_front_to_back", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same groups drawn in front-to-back order of the node boxes' nearest points (idea 92's draw, no network)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (GPU draw in the network's node order) / (GPU draw in front-to-back order), with a percentile CI "
          "from resampling the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed "
          "20261109); the tier's pooled A/A control (front_to_back_b / front_to_back, the same statistic) is read before "
          "the gate; the depth buffer is cleared before each of the N draws in every arm, so the clear is timed equally in "
          "all arms; the overdraw per arm and idea 89's hole shares are reported, never gated")

FRONT = "front_to_back"
FRONT_B = "front_to_back_b"
CONSTANT = "constant"  # reported ablation: the network replaced by a constant output (never gated)


def learned_arm(seed: Any) -> str:
    """The draw arm of the network trained with this seed (learned_seed1337, ...)."""
    return f"learned_seed{int(seed)}"


# -- the order rules (plan section 3) ---------------------------------------------------------------------------------

def nearest_box_distance(box_min: Any, box_max: Any, camera: Any) -> np.ndarray:
    """(N,) float64: the distance from the camera to the nearest point of each node's box (zero inside the box). box_min
    and box_max are (N, 3) and equal in shape; camera is a (3,) position. ValueError for a shape mismatch or a value that
    is not finite."""
    lo = np.asarray(box_min, np.float64)
    hi = np.asarray(box_max, np.float64)
    cam = np.asarray(camera, np.float64).reshape(-1)
    if lo.ndim != 2 or lo.shape[1] != 3 or lo.shape != hi.shape:
        raise ValueError(f"box_min and box_max must be equal (N, 3) arrays, got {lo.shape} and {hi.shape}")
    if cam.shape != (3,):
        raise ValueError(f"camera must be a (3,) position, got {cam.shape}")
    if not (np.isfinite(lo).all() and np.isfinite(hi).all() and np.isfinite(cam).all()):
        raise ValueError("a box bound or the camera position is not finite")
    nearest = np.clip(cam[None, :], lo, hi)
    return np.linalg.norm(nearest - cam[None, :], axis=1)


def _leaf_order(tree: Any, key: np.ndarray) -> np.ndarray:
    """The groups in leaf order of a depth-first walk from the root: at each inner node the child with the lower key goes
    first. A tie keeps the left child first, as node_core.build_tree numbers the left child lower. key is (N,) per node."""
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    out: List[int] = []
    stack = [0]
    while stack:
        k = stack.pop()
        if left[k] < 0:
            out.append(int(group[k]))
            continue
        lk, rk = int(left[k]), int(right[k])
        first, second = (lk, rk) if key[lk] <= key[rk] else (rk, lk)
        stack.append(second)  # popped last, so the first child is walked first
        stack.append(first)
    return np.asarray(out, np.int64)


def order_groups(scores: Any, tree: Any) -> np.ndarray:
    """The learned order of one view: the network's score per tree node (N,), children by descending score, groups in leaf
    order (plan section 3). Returns the G group indices. ValueError for a score count that is not the node count or a score
    that is not finite."""
    s = np.asarray(scores, np.float64).reshape(-1)
    nodes = int(np.asarray(tree.left).shape[0])
    if s.shape[0] != nodes:
        raise ValueError(f"{s.shape[0]} scores for {nodes} tree nodes")
    if not np.isfinite(s).all():
        raise ValueError("a node score is not finite")
    return _leaf_order(tree, -s)


def front_to_back(tree: Any, camera: Any) -> np.ndarray:
    """The baseline order of one view: children by ascending distance from the camera to the node box's nearest point, the
    same walk as order_groups (plan section 3). Returns the G group indices."""
    return _leaf_order(tree, nearest_box_distance(tree.box_min, tree.box_max, camera))


DEGENERATE_SHARE = 0.9  # owner re-audit item 4: more than this share of views sharing one order is degenerate


def _views_sharing_one(lo: np.ndarray) -> float:
    """The share of views (rows) that equal the most common row of lo."""
    counts: dict = {}
    for row in map(tuple, lo.tolist()):
        counts[row] = counts.get(row, 0) + 1
    return max(counts.values()) / float(lo.shape[0])


def degenerate_problems(learned: Any, front: Any, limit: float = DEGENERATE_SHARE) -> List[str]:
    """The network-must-decide guard of one mesh and seed (owner round 51 item 3, re-audit item 4): the reasons the learned
    order decides nothing, [] when it decides. learned and front are (views, G) per-view group orders; rows are compared
    whole. Named: more than `limit` (90 %) of the views share one learned order (the constant output), or more than `limit`
    of the views equal front_to_back (it changes nothing beyond the baseline). Keeping or dropping groups does not apply: an
    order draws every group. ValueError for a shape mismatch."""
    lo = np.asarray(learned, np.int64)
    fr = np.asarray(front, np.int64)
    if lo.ndim != 2 or lo.shape != fr.shape or lo.shape[0] == 0:
        raise ValueError(f"learned and front must be equal (views, G) arrays, got {lo.shape} and {fr.shape}")
    problems: List[str] = []
    shared = _views_sharing_one(lo)
    if shared > limit:
        problems.append(f"{100.0 * shared:.1f} % of views share one learned order (limit {100.0 * limit:.0f} %): the "
                        "network's output is the same on almost every view")
    same = float(np.mean((lo == fr).all(axis=1)))
    if same > limit:
        problems.append(f"{100.0 * same:.1f} % of views have the learned order equal to front-to-back (limit "
                        f"{100.0 * limit:.0f} %): it changes nothing beyond the baseline")
    return problems


def mean_rank_distance(learned: Any, front: Any) -> float:
    """Reported, never gated (re-audit item 4): the mean over views and groups of |rank in the learned order - rank in
    front-to-back|, in group positions. 0 when the orders agree everywhere. ValueError for a shape mismatch."""
    lo = np.asarray(learned, np.int64)
    fr = np.asarray(front, np.int64)
    if lo.ndim != 2 or lo.shape != fr.shape or lo.shape[0] == 0:
        raise ValueError(f"learned and front must be equal (views, G) arrays, got {lo.shape} and {fr.shape}")
    rank_l = np.argsort(lo, axis=1)
    rank_f = np.argsort(fr, axis=1)
    return float(np.mean(np.abs(rank_l - rank_f)))


def constant_order(tree: Any, views: int) -> np.ndarray:
    """The reported constant arm (re-audit item 3): order_groups(zeros, tree), the leaf order, the same for every view (what a
    network with a constant output gives). (views, G) int64, one row repeated."""
    row = order_groups(np.zeros(int(np.asarray(tree.left).shape[0])), tree)
    return np.tile(check_order(row, row.shape[0]), (int(views), 1))


def regression_targets(pixels: Any) -> np.ndarray:
    """float32 targets of the network (MSE): log1p of the visible pixel count per node and view (plan section 3). ValueError
    for a count that is negative or not finite."""
    p = np.asarray(pixels, np.float64)
    if not np.isfinite(p).all() or (p < 0.0).any():
        raise ValueError("pixel counts must be finite and not negative")
    return np.log1p(p).astype(np.float32)


def check_order(order: Any, groups: int) -> np.ndarray:
    """The order as int64 (G,) when it lists every group 0..G-1 exactly once, else ValueError."""
    o = np.asarray(order, np.int64).reshape(-1)
    if o.shape[0] != int(groups) or not np.array_equal(np.sort(o), np.arange(int(groups), dtype=np.int64)):
        raise ValueError(f"order is not a permutation of the {groups} groups")
    return o


# -- the labels of the node network (plan section 3, labels) ---------------------------------------------------------

def leaf_node_of_group(tree: Any, groups: int) -> np.ndarray:
    """(G,) int32: the leaf node that holds each group, the --node-of-group map the tool reads (int32, one per group). A
    leaf is a node with no left child. ValueError unless the leaves hold each group 0..G-1 exactly once."""
    left = np.asarray(tree.left, np.int64)
    group = np.asarray(tree.group, np.int64)
    leaves = np.flatnonzero(left < 0)
    held = group[leaves]
    if held.shape[0] != int(groups) or not np.array_equal(np.sort(held), np.arange(int(groups), dtype=np.int64)):
        raise ValueError(f"the leaves hold {held.shape[0]} groups, expected each of the {groups} groups once")
    out = np.full(int(groups), -1, np.int32)
    out[held] = leaves.astype(np.int32)
    return out


def subtree_pixel_sums(group_pixels: Any, tree: Any) -> np.ndarray:
    """(rows, N) float32: per tree node, the pixels of the groups in its subtree (a leaf: its own group; an inner node: the
    sum of its two children). group_pixels is (rows, G). ValueError for a shape that is not (rows, leaves)."""
    g = np.asarray(group_pixels, np.float64)
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    leaves = int(np.count_nonzero(left < 0))
    if g.ndim != 2 or g.shape[1] != leaves:
        raise ValueError(f"group pixels must be (rows, {leaves}), got {g.shape}")
    walk: List[int] = []
    stack = [0]
    while stack:  # parents before children in walk, so reversed(walk) visits children first
        k = stack.pop()
        walk.append(k)
        if left[k] >= 0:
            stack.append(int(left[k]))
            stack.append(int(right[k]))
    out = np.zeros((g.shape[0], left.shape[0]), np.float64)
    for k in reversed(walk):
        if left[k] < 0:
            out[:, k] = g[:, int(group[k])]
        else:
            out[:, k] = out[:, int(left[k])] + out[:, int(right[k])]
    return out.astype(np.float32)
