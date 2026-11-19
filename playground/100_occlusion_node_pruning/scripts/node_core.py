"""
Idea 100 (a network that switches off tree nodes from the camera position): the gate sentence, its note, its GateSpec, the
spatial tree over idea 79's groups, the node labels, the walk, the threshold rule, the camera features and the removal rows.
Numbers in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_occlusion_node_pruning.md sections 2, 3.1, 3.3 (threshold), 3.4.

    GATE, DECLARED, GATE_SPEC      the gate sentence (plan section 2, verbatim), its note and its GateSpec
    Tree, build_tree               the binary tree over the groups (plan 3.1), nodes in breadth-first order
    node_labels                    a node is visible on a pose when any group under it is (plan 3.1)
    walk, walk_batch               the walk from the root with the threshold tau (plan 3.4)
    choose_tau                     the largest tau whose walk drops at most `budget` of the visible groups (plan 3.3)
    camera_features                the 5 network inputs per pose (plan 3.3)
    viewmask_rows                  the (views, G) uint8 removal rows the draw reads (plan 3.4)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, NamedTuple, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Declared by the owner in round 50.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on "
        "the RTX 3080 of N = 512 repeated draws per timer query of the kept mesh of the node-pruning network (its kept tree "
        "nodes' groups, then exact back-face culling at the view's camera position) / that of exact back-face culling at the "
        "camera position alone, the median over the tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one "
        "mesh never timed back to back. Per tier, a pooled A/A control (two separate uploads of the full mesh) must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if "
        "the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Holes are reported only.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(plan_occlusion_node_pruning.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="exact back-face culling at the camera position alone (idea 92's tool, arm backface_point), drawn in the same "
             "rounds on the same cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (node-pruning network kept mesh) / (exact back-face kept mesh at the camera position), with a "
          "percentile CI from resampling the shared cap direction ids jointly across the tier's meshes (idea 56's draws, "
          "10000, seed 20261109); the tier's pooled A/A control (full_b / full, the same statistic) is read before the gate; "
          "the walk's nodes tested, the ONNX inference time per view, the kept triangles and the hole shares are reported, "
          "never gated")


# -- the tree (plan 3.1) ----------------------------------------------------------------------------------------------

class Tree(NamedTuple):
    """Arrays over the N nodes, breadth-first (a node's children have larger ids than the node). `left` and `right` are -1
    for a leaf; `group` is the group index of a leaf and -1 for an inner node. `box_min` and `box_max` bound the group
    centroids under the node (idea 79's groups.csv has no boxes); `triangles` is the sum over the groups under the node."""
    left: np.ndarray       # (N,) int64
    right: np.ndarray      # (N,) int64
    group: np.ndarray      # (N,) int64
    box_min: np.ndarray    # (N, 3) float64
    box_max: np.ndarray    # (N, 3) float64
    triangles: np.ndarray  # (N,) int64


def build_tree(centroids: Any, triangles: Any) -> Tree:
    """Top-down median split of the group centroids along the longest axis of their box, until one group per leaf. Ties
    are broken by group index (the sort key is (coordinate, group index)); the left half takes the lower keys. Deterministic:
    no random draw. ValueError for no group, a shape mismatch or a non-finite centroid."""
    c = np.asarray(centroids, np.float64)
    tri = np.asarray(triangles, np.int64).reshape(-1)
    if c.ndim != 2 or c.shape[1] != 3 or c.shape[0] == 0:
        raise ValueError(f"centroids must be a non-empty (G, 3) array, got {c.shape}")
    if tri.shape[0] != c.shape[0]:
        raise ValueError(f"{c.shape[0]} centroids and {tri.shape[0]} triangle counts")
    if not np.isfinite(c).all():
        raise ValueError("a group centroid is not finite")
    left: List[int] = []
    right: List[int] = []
    group: List[int] = []
    bmin: List[np.ndarray] = []
    bmax: List[np.ndarray] = []
    tsum: List[int] = []
    members: List[np.ndarray] = [np.arange(c.shape[0], dtype=np.int64)]
    i = 0
    while i < len(members):  # FIFO: the node ids are breadth-first
        m = members[i]
        pts = c[m]
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        bmin.append(lo)
        bmax.append(hi)
        tsum.append(int(tri[m].sum()))
        if m.size == 1:
            left.append(-1)
            right.append(-1)
            group.append(int(m[0]))
        else:
            axis = int(np.argmax(hi - lo))  # ties: the lowest axis
            order = np.lexsort((m, pts[:, axis]))  # primary: the coordinate; ties: the group index
            half = m.size // 2
            first, second = m[order[:half]], m[order[half:]]
            left.append(len(members))
            members.append(first)
            right.append(len(members))
            members.append(second)
            group.append(-1)
        i += 1
    return Tree(left=np.asarray(left, np.int64), right=np.asarray(right, np.int64), group=np.asarray(group, np.int64),
                box_min=np.asarray(bmin, np.float64).reshape(-1, 3), box_max=np.asarray(bmax, np.float64).reshape(-1, 3),
                triangles=np.asarray(tsum, np.int64))


def _leaf_count(tree: Tree) -> int:
    return int(np.count_nonzero(tree.group >= 0))


def node_labels(group_visible: Any, tree: Tree) -> np.ndarray:
    """(V, N) bool: a node is visible on a pose when any group under it is. `group_visible` is (V, G) bool over the leaves'
    group indices. Children have larger ids than their parent, so one reverse pass sees every child first."""
    gv = np.asarray(group_visible, bool)
    if gv.ndim != 2 or gv.shape[1] != _leaf_count(tree):
        raise ValueError(f"group_visible must be (V, {_leaf_count(tree)}), got {gv.shape}")
    n = int(tree.left.shape[0])
    lab = np.zeros((gv.shape[0], n), bool)
    for k in range(n - 1, -1, -1):
        if tree.left[k] < 0:
            lab[:, k] = gv[:, int(tree.group[k])]
        else:
            lab[:, k] = lab[:, int(tree.left[k])] | lab[:, int(tree.right[k])]
    return lab


def walk_batch(keep_prob: Any, tau: float, tree: Tree) -> Tuple[np.ndarray, np.ndarray]:
    """The walk for many poses at once. keep_prob (V, N). A tested node with keep_prob < tau drops its whole subtree; a
    tested node with keep_prob >= tau tests its children; a tested leaf with keep_prob >= tau keeps its group.
    Returns (kept (V, G) bool over the leaves' group indices, nodes_tested (V,) int: the nodes whose keep_prob was read)."""
    kp = np.asarray(keep_prob, np.float64)
    n = int(tree.left.shape[0])
    if kp.ndim != 2 or kp.shape[1] != n:
        raise ValueError(f"keep_prob must be (V, {n}), got {kp.shape}")
    v = kp.shape[0]
    tested = np.zeros((v, n), bool)
    tested[:, 0] = True
    kept = np.zeros((v, _leaf_count(tree)), bool)
    for k in range(n):  # parents before children (breadth-first ids)
        t = tested[:, k]
        if not t.any():
            continue
        ok = t & (kp[:, k] >= float(tau))
        if tree.left[k] < 0:
            kept[:, int(tree.group[k])] = ok
        else:
            tested[:, int(tree.left[k])] |= ok
            tested[:, int(tree.right[k])] |= ok
    return kept, tested.sum(axis=1).astype(np.int64)


def walk(keep_prob: Any, tau: float, tree: Tree) -> Tuple[np.ndarray, int]:
    """One pose: (kept_groups (G,) bool, nodes_tested int). See walk_batch. tau 0 keeps every group (no probability is
    below 0); a tau above every probability keeps none."""
    kp = np.asarray(keep_prob, np.float64).reshape(1, -1)
    kept, tested = walk_batch(kp, tau, tree)
    return kept[0], int(tested[0])


def choose_tau(probs: Any, labels_groups: Any, tree: Tree, budget: float, removable: Any = None) -> float:
    """The largest tau whose walk drops at most `budget` of the visible groups over the calibration poses.

    probs (V, N) are the calibration poses' keep probabilities, labels_groups (V, G) bool their visible groups. The drop
    share is sum(visible & not kept) / sum(visible) over all poses, which only grows with tau (a dropped node stays
    dropped for a larger tau), so the rule is a search: the candidates are 0 and every distinct probability, sorted
    ascending, and a binary search keeps the largest candidate whose share is at most `budget`. Candidate 0 always
    qualifies (no probability is below 0). With no visible group in the calibration set the share is 0 and the largest
    candidate is returned. `removable` (G,) bool, when given, limits the count to removable groups: a non-removable
    group is drawn whatever the walk says, so it cannot make a hole. ValueError for a negative budget or mismatched
    shapes."""
    p = np.asarray(probs, np.float64)
    vis = np.asarray(labels_groups, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if p.ndim != 2 or vis.ndim != 2 or p.shape[0] != vis.shape[0]:
        raise ValueError(f"probs {p.shape} and labels_groups {vis.shape} must cover the same poses")
    if p.shape[1] != tree.left.shape[0] or vis.shape[1] != _leaf_count(tree):
        raise ValueError("probs and labels_groups must match the tree's nodes and groups")
    if removable is not None:
        vis = vis & np.asarray(removable, bool).reshape(1, -1)
    total = int(vis.sum())
    candidates = np.unique(np.concatenate([[0.0], p.reshape(-1)]))

    def share(tau: float) -> float:
        if total == 0:
            return 0.0
        kept, _ = walk_batch(p, tau, tree)
        return float((vis & ~kept).sum()) / float(total)

    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if share(float(candidates[mid])) <= float(budget):
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


# -- inputs and outputs -----------------------------------------------------------------------------------------------

def camera_features(cameras: Any, rig_centre: Any, unit_radius: float) -> np.ndarray:
    """(V, 5) float32 per camera position: the unit direction of (camera - rig) (3), log(|camera - rig| / unit_radius) (1),
    and 1.0 (bias). ValueError for a camera at the rig centre (no direction) or a non-positive unit radius."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    radius = float(unit_radius)
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    d = cam - rig
    r = np.linalg.norm(d, axis=1)
    if (r <= 0.0).any():
        raise ValueError("a camera lies at the rig centre, which has no direction")
    unit = d / r[:, None]
    out = np.column_stack([unit, np.log(r / radius), np.ones(cam.shape[0])])
    return out.astype(np.float32)


def viewmask_rows(path: Any, kept_groups: Any, removable: Any) -> Path:
    """Writes the removal rows of the draw: uint8 (views, G), row-major, 1 = remove the group. A group is removed when the
    walk did not keep it and it is removable (idea 79's flag; a non-removable group is never removed). Row k is view row k
    of the --view-rows file. Returns the path."""
    kept = np.asarray(kept_groups, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if kept.ndim != 2 or kept.shape[1] != rem.shape[0]:
        raise ValueError(f"kept_groups {kept.shape} and removable {rem.shape} must agree on the groups")
    remove = (~kept & rem[None, :]).astype(np.uint8)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(remove).tofile(out)
    return out
