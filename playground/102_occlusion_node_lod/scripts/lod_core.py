"""
Idea 102 (a level of detail per tree node from the camera position): the gate sentence, its note and its GateSpec, the
distance-only rule, the cover walk over the tree, the PSNR floor of the timed rows, and the level network (training and
inference). Torch and onnxruntime are imported inside the functions only, so this module imports with numpy alone.
Plan: .ignore/implementation/plan_occlusion_node_lod.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC       the gate sentence (plan section 2, verbatim, declared by the owner in round 50), its
                                    note and its GateSpec
    cover_levels, choose_levels     per view, the group levels of the walk from the root: a node above level 0 covers its
                                    subtree at its level, a node at level 0 hands the walk to its children (plan section 3)
    node_levels                     per view and node, the arg-max level of the network's logits: the tool's --arm file
    tool_tree_lines                 the tree in the tool's --tree text form (node, parent, the groups of its subtree)
    image_budget                    the summed squared error that gives exactly the PSNR floor (plan section 3)
    node_group_matrix, node_costs   per node, the summed squared error of its subtree at levels 1 and 2 (the tool's table)
    labels_from_sse                 the greedy node labels from that table: the coarsest level per node within the budget
    node_distances, distance_levels the camera distance to each node's box and the two-threshold distance rule (plan 3)
    distance_node_levels            the same rule as each node's own level (V, N): the tool's --arm file of that arm
    fit_distance_rule               the distance rule that removes the most triangles while every training pose stays in
                                    the budget (plan section 3)
    full_mesh_arm                   the score stage's guard: an arm that is the full mesh on every view (plan section 3)
    class_weights                   inverse-frequency class weights of the labels, clipped to [1, 20] (plan section 3)
    psnr_floor_rows                 a view below 40 dB counts at the full mesh's time for that arm (plan section 2)
    split_holdout                   the held-out tenth of the training views (idea 100's split, loaded by path)
    train_level_net, predict_levels the level network: weighted cross-entropy per node and level, ONNX export, CPU inference

The tree is idea 100's node_core.Tree (left, right, group, box_min, box_max, triangles), used by its attributes only.
Random draws happen in split_holdout only (repo rule 9).
"""
from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
_SHARED = _PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402


def _load_by_path(name: str, path: Path) -> ModuleType:
    """Idea 100's train_nodes.py, loaded under a private name (never copied). Its top level imports numpy only."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


TN = _load_by_path("idea100_train_nodes", _PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "train_nodes.py")

N_FEATURES = int(TN.N_FEATURES)  # the camera features of idea 100's camera_features (5)
N_LEVELS = 3                     # level 0 full, 1 about 50 %, 2 about 20 % of the group's triangles
PSNR_MIN_DB = 40.0
CLASS_WEIGHT_MAX = 20.0          # the class weights of the level network are clipped to [1, 20] (class_weights)

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Declared by the
# owner in round 50.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views, taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time (N = 512 draws per timer "
        "query) of the mesh with the network's level per node / that with the distance-only level rule fitted on the "
        "training views, < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1, where a view whose image is below 40 dB PSNR against "
        "the full-detail render counts at the full mesh's time for that arm. Per tier, a pooled A/A control (two uploads of "
        "the full mesh) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded "
        "BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. PSNR per view is "
        "reported.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(plan_occlusion_node_lod.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_distance", "<", 1.0), Criterion("ci_upper_vs_distance", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the distance-only level rule fitted on the training views, drawn in the same rounds on the same cap views "
             "(the full mesh's GPU draw time is the reported full arm, not the gate's denominator)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned level per node) / (distance-only level rule), each view below 40 dB PSNR counted at the "
          "full mesh's time for that arm, with a percentile CI from resampling the shared cap direction ids jointly across "
          "the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, the "
          "same statistic) is read before the gate; the full arm's ratio, the per-view PSNR and the hole shares are "
          "reported, never gated")


# -- the walk over the tree -------------------------------------------------------------------------------------------

def _cover(own: Any, tree: Any) -> Tuple[np.ndarray, np.ndarray]:
    """own (V, N): each node's own level, 0 to 2. The walk starts at the root. A visited node whose own level is above 0,
    or that is a leaf, covers its whole subtree at its own level; a visited node at level 0 passes the walk to its two
    children. Returns (group_levels (V, G) uint8 over the leaves' group indices, nodes_visited (V,) int64)."""
    lv = np.asarray(own, np.int64)
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    if lv.ndim != 2 or lv.shape[1] != left.shape[0]:
        raise ValueError(f"own levels must be (V, {left.shape[0]}), got {lv.shape}")
    if lv.size and (lv.min() < 0 or lv.max() >= N_LEVELS):
        raise ValueError("a node's level is outside 0..2")
    v, n = lv.shape
    active = np.zeros((v, n), bool)  # the walk reaches the node
    owner = np.full((v, n), -1, np.int64)  # the node whose own level this node takes, -1 while none
    active[:, 0] = True
    visited = np.zeros(v, np.int64)
    for k in range(n):  # parents before children (breadth-first ids)
        act = active[:, k]
        visited += act
        leaf = bool(left[k] < 0)
        stop = act & ((lv[:, k] > 0) | leaf)
        owner[stop, k] = k
        if not leaf:
            descend = act & ~stop
            for c in (int(left[k]), int(right[k])):
                active[:, c] |= descend
                owner[:, c] = np.where(stop, k, owner[:, k])
    out = np.zeros((v, int(np.count_nonzero(group >= 0))), np.uint8)
    rows = np.arange(v)
    for k in np.flatnonzero(left < 0):
        who = owner[:, k]
        if (who < 0).any():
            raise ValueError(f"leaf {int(k)} is not covered by the walk")
        out[:, int(group[k])] = lv[rows, who]
    return out, visited


def choose_levels(logits: Any, tree: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Per view the group levels of the network's logits (V, N, 3): each node takes its arg-max level, then the walk of
    _cover. Returns (group_levels (V, G) uint8, nodes_visited (V,) int64). ValueError for a shape that is not (V, N, 3)."""
    lg = np.asarray(logits, np.float64)
    if lg.ndim != 3 or lg.shape[2] != N_LEVELS or lg.shape[1] != np.asarray(tree.left).shape[0]:
        raise ValueError(f"logits must be (V, {np.asarray(tree.left).shape[0]}, {N_LEVELS}), got {lg.shape}")
    return _cover(np.argmax(lg, axis=2), tree)


def node_levels(logits: Any) -> np.ndarray:
    """Per view and node the arg-max level of the network's logits (V, N, 3): (V, N) uint8, the tool's --arm levels file of
    the learned arm. The tool's walk (ResolveGroupLevels: the shallowest node above level 0 that lists a group) gives the
    same group levels as choose_levels. ValueError for a shape that is not (V, N, 3) with V, N >= 1."""
    lg = np.asarray(logits, np.float64)
    if lg.ndim != 3 or lg.shape[2] != N_LEVELS or lg.shape[0] == 0 or lg.shape[1] == 0:
        raise ValueError(f"logits must be (V, N, {N_LEVELS}) with V and N at least 1, got {lg.shape}")
    return np.ascontiguousarray(np.argmax(lg, axis=2).astype(np.uint8))


def tool_tree_lines(tree: Any) -> List[str]:
    """The tree in the tool's --tree text form (nosp_x102_node_lod.cpp, "Tree file"): one line per node in index order,
    `PARENT G,G,...`, the groups of the node's whole subtree. Node 0 is the root (parent -1) and lists every group. ValueError
    when a child does not come after its parent, a leaf has no group, or the leaf groups are not 0..G-1."""
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    n = int(left.shape[0])
    parent = np.full(n, -1, np.int64)
    for k in range(n):
        if left[k] < 0:
            continue
        for c in (int(left[k]), int(right[k])):
            if c <= k or c >= n:
                raise ValueError(f"node {k} has child {c}; a child must come after its parent")
            parent[c] = k
    subtree: List[set] = [set() for _ in range(n)]
    for k in range(n - 1, -1, -1):  # children come after their parents, so the children are done first
        if left[k] < 0:
            if group[k] < 0:
                raise ValueError(f"leaf {k} has no group")
            subtree[k] = {int(group[k])}
        else:
            subtree[k] = subtree[int(left[k])] | subtree[int(right[k])]
    leaves = sorted(subtree[0])
    if leaves != list(range(len(leaves))):
        raise ValueError("the leaf groups are not 0..G-1 in order")
    return [f"{int(parent[k])} {','.join(str(g) for g in sorted(subtree[k]))}" for k in range(n)]


# -- the image budget and the greedy labels (plan section 3; the tool's SSE table) -----------------------------------------

def image_budget(psnr_min: float, width: int, height: int) -> float:
    """The summed squared error, over the RGB values of every pixel (0..255 each), that gives exactly `psnr_min` dB:
    B = 3 * W * H * 255^2 / 10^(psnr_min / 10). ValueError for a PSNR that is not finite or is negative, or a size below 1."""
    if not np.isfinite(psnr_min) or psnr_min < 0 or int(width) < 1 or int(height) < 1:
        raise ValueError(f"need a finite PSNR >= 0 and a size of at least 1, got {psnr_min!r}, {width!r}x{height!r}")
    return float(3 * int(width) * int(height) * 255.0 ** 2 / 10.0 ** (float(psnr_min) / 10.0))


def node_group_matrix(tree: Any) -> np.ndarray:
    """(N, G) bool: group g lies under node n (a leaf lies under its own group). Children come after their parents, so the
    rows are filled from the last node to the first. ValueError when a leaf has no group."""
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    if (group[left < 0] < 0).any():
        raise ValueError("a leaf has no group")
    m = np.zeros((left.shape[0], int(np.count_nonzero(left < 0))), bool)
    for k in range(left.shape[0] - 1, -1, -1):
        if left[k] < 0:
            m[k, int(group[k])] = True
        else:
            m[k] = m[int(left[k])] | m[int(right[k])]
    return m


def node_costs(sse: Any, tree: Any) -> np.ndarray:
    """(V, N, 2) float64: the summed squared error of each node's subtree at level 1 and at level 2, from the tool's table
    sse (V, G, 2), [v][g][L-1] (plan section 3). ValueError on a shape other than (V, G, 2) with G the tree's groups, or on
    an error that is negative or not finite."""
    tab = np.asarray(sse, np.float64)
    n_groups = int(np.count_nonzero(np.asarray(tree.left) < 0))
    if tab.ndim != 3 or tab.shape[2] != 2 or tab.shape[1] != n_groups:
        raise ValueError(f"sse must be (V, {n_groups}, 2), got {tab.shape}")
    if not np.isfinite(tab).all() or (tab < 0).any():
        raise ValueError("sse holds an error that is negative or not finite")
    # Bottom-up subtree sums (re-audit S1): children come after their parents, so the last node is summed first;
    # O(V N) and no (N, G) matrix product.
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    group = np.asarray(tree.group, np.int64)
    out = np.empty((tab.shape[0], left.shape[0], 2), np.float64)
    for k in range(left.shape[0] - 1, -1, -1):
        out[:, k] = tab[:, int(group[k])] if left[k] < 0 else out[:, int(left[k])] + out[:, int(right[k])]
    return out


def labels_from_sse(sse: Any, tree: Any, budget: float) -> np.ndarray:
    """(V, N) uint8 node levels of the greedy labels (plan section 3). Per view, the walk runs from the root in node order
    (breadth-first ids): a visited node takes level 2, else level 1, when its subtree's summed squared error at that level
    fits the view's remaining budget (the subtree is then decided); otherwise the walk descends, and a leaf that does not
    fit stays at level 0. The summed cost of the chosen nodes never exceeds `budget`. ValueError on a bad table or budget."""
    if not np.isfinite(budget) or budget < 0:
        raise ValueError(f"budget must be finite and >= 0, got {budget!r}")
    cost = node_costs(sse, tree)
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    v, n = cost.shape[:2]
    remaining = np.full(v, float(budget))
    active = np.zeros((v, n), bool)  # the walk reaches the node
    active[:, 0] = True
    out = np.zeros((v, n), np.uint8)
    for k in range(n):
        act = active[:, k]
        c1, c2 = cost[:, k, 0], cost[:, k, 1]
        take2 = act & (c2 <= remaining)
        take1 = act & ~take2 & (c1 <= remaining)
        out[take2, k] = 2
        out[take1, k] = 1
        remaining = remaining - np.where(take2, c2, 0.0) - np.where(take1, c1, 0.0)
        if left[k] >= 0:
            descend = act & ~take2 & ~take1
            active[:, int(left[k])] = descend
            active[:, int(right[k])] = descend
    return np.ascontiguousarray(out)


# -- the distance-only rule (plan section 3) ---------------------------------------------------------------------------

def node_distances(cameras: Any, tree: Any) -> np.ndarray:
    """(V, N) float64: the distance from each camera position to each node's box (0 inside). The boxes are idea 100's
    box_min and box_max, the bounds of the group centroids under the node."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    lo = np.asarray(tree.box_min, np.float64).reshape(-1, 3)
    hi = np.asarray(tree.box_max, np.float64).reshape(-1, 3)
    gap = np.maximum(lo[None, :, :] - cam[:, None, :], 0.0) + np.maximum(cam[:, None, :] - hi[None, :, :], 0.0)
    return np.linalg.norm(gap, axis=2)


def distance_node_levels(cameras: Any, tree: Any, thresholds: Sequence[float]) -> np.ndarray:
    """Per view the own level of each node under the distance-only rule: 2 beyond t2, 1 beyond t1 (t1 up to t2), else 0.
    Returns (V, N) uint8, the tool's --arm levels file of this arm (the tool's walk covers the groups). ValueError when
    t2 is below t1."""
    t1, t2 = float(thresholds[0]), float(thresholds[1])
    if not (np.isfinite(t1) and np.isfinite(t2)) or t2 < t1:
        raise ValueError(f"thresholds must be finite with t1 <= t2, got {t1!r}, {t2!r}")
    dist = node_distances(cameras, tree)
    return np.ascontiguousarray(np.where(dist > t2, 2, np.where(dist > t1, 1, 0)).astype(np.uint8))


def distance_levels(cameras: Any, tree: Any, thresholds: Sequence[float]) -> np.ndarray:
    """Per view the group levels of the distance-only rule: distance_node_levels, then the walk of _cover. Returns (V, G)
    uint8. ValueError when t2 is below t1."""
    return _cover(distance_node_levels(cameras, tree, thresholds), tree)[0]


def _stop_mask(own: Any, tree: Any) -> np.ndarray:
    """(V, N) bool: the nodes where the walk of _cover stops, a visited node above level 0 or a visited leaf. The same walk
    as _cover, vectorised by depth (a node is visited when its parent is visited and at level 0)."""
    lv = np.asarray(own, np.int64)
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    n = left.shape[0]
    depth = np.zeros(n, np.int64)
    for k in range(n):
        if left[k] >= 0:
            depth[int(left[k])] = depth[int(right[k])] = depth[k] + 1
    visited = np.zeros(lv.shape, bool)
    visited[:, 0] = True
    for d in range(int(depth.max()) + 1):
        inner = np.flatnonzero((depth == d) & (left >= 0))
        if inner.size:
            down = visited[:, inner] & (lv[:, inner] == 0)
            visited[:, left[inner]] = down
            visited[:, right[inner]] = down
    return visited & ((lv > 0) | (left < 0)[None, :])


def fit_distance_rule(train_views: Dict[str, Any], tree: Any, budget: float, kept: Sequence[float] = (1.0, 0.5, 0.2),
                      grid: int = 64) -> Dict[str, Any]:
    """The distance-only rule that removes the most triangles over the training poses (plan section 3). `train_views` holds
    "distance" (V, N), the node distances of the training cameras (node_distances), and "sse" (V, G, 2), the tool's table.
    The candidates are the pairs t1 <= t2 on `grid` quantiles of the node distances (the largest distance included). A pair
    counts when EVERY training pose's summed node cost stays within `budget` (image_budget). Removed triangles use the
    nominal kept fraction of each level (`kept`, the config's level_targets). The pair of the largest distance keeps every
    node at level 0, so a feasible pair always exists. Returns {"t1", "t2", "removed_triangles", "feasible_pairs"}.
    ValueError on shapes, a non-finite distance or budget, or a `kept` list that is not three fractions."""
    dist = np.asarray(train_views["distance"], np.float64)
    if dist.ndim != 2 or dist.shape[0] == 0 or not np.isfinite(dist).all():
        raise ValueError(f"distance must be a finite (V, N) array, got {dist.shape}")
    cost = node_costs(train_views["sse"], tree)
    if cost.shape[:2] != dist.shape:
        raise ValueError(f"sse gives {cost.shape[:2]} (poses, nodes), distance gives {dist.shape}")
    if not np.isfinite(budget) or budget < 0:
        raise ValueError(f"budget must be finite and >= 0, got {budget!r}")
    kept_f = np.asarray(kept, np.float64)
    if kept_f.shape != (N_LEVELS,):
        raise ValueError(f"kept must hold {N_LEVELS} fractions, got {kept_f.shape}")
    tri = np.asarray(tree.triangles, np.float64)
    cands = np.unique(np.quantile(dist, np.linspace(0.0, 1.0, int(grid))))
    best: Any = None  # (t1, t2, removed triangles) of the best feasible pair so far
    feasible = 0
    def evaluate(t1: float, t2: float) -> Any:
        own = np.where(dist > t2, 2, np.where(dist > t1, 1, 0))
        stop = _stop_mask(own, tree)
        pick = np.take_along_axis(cost, np.maximum(own - 1, 0)[:, :, None], axis=2)[:, :, 0]
        spent = np.where(stop & (own > 0), pick, 0.0).sum(axis=1)
        if (spent > budget).any():
            return None
        return float(np.where(stop, tri[None, :] * (1.0 - kept_f[own]), 0.0).sum())

    # For a fixed t2, a lower t1 only coarsens more nodes, so feasibility falls as t1 falls: the smallest feasible t1 is
    # found by binary search over the candidates up to t2 (re-audit S2: 64 x 6 evaluations, not 64 x 64 / 2).
    for j, t2 in enumerate(cands):
        if evaluate(float(t2), float(t2)) is None:
            continue
        lo, hi = 0, j  # cands[hi] is feasible as t1; find the smallest feasible index
        while lo < hi:
            mid = (lo + hi) // 2
            if evaluate(float(cands[mid]), float(t2)) is not None:
                hi = mid
            else:
                lo = mid + 1
        removed = evaluate(float(cands[lo]), float(t2))
        feasible += j - lo + 1
        if removed is not None and (best is None or removed > best[2]):
            best = (float(cands[lo]), float(t2), removed)
    if best is None:  # cannot happen: the pair of the largest distance keeps every node at level 0
        raise ValueError("no feasible pair of thresholds")
    return {"t1": best[0], "t2": best[1], "removed_triangles": best[2], "feasible_pairs": feasible}


def full_mesh_arm(own: Any) -> bool:
    """True when every view of an arm's node levels (V, N) is the full mesh, every node at level 0. The score stage's guard
    (plan section 3): such an arm makes no level choice, so the verdict is INCOMPLETE (BLOCKED), never a PASS."""
    lv = np.asarray(own)
    if lv.ndim != 2 or lv.shape[0] == 0:
        raise ValueError(f"node levels must be a non-empty (V, N) array, got {lv.shape}")
    return bool((lv == 0).all())


def effective_levels(own: Any, tree: Any) -> np.ndarray:
    """(V, N) uint8: each node's effective level, its own level when above 0, else its parent's effective level (0 at the
    root), as the tool's EffectiveNodeLevels. The training target (re-audit S1): a node under a coarse ancestor is labelled
    with that ancestor's level, not 0, so 0 means 'full detail here' only; the walk draws the same mesh either way."""
    lv = np.asarray(own, np.uint8)
    left = np.asarray(tree.left, np.int64)
    right = np.asarray(tree.right, np.int64)
    out = lv.copy()
    for k in range(left.shape[0]):  # parents first (breadth-first ids)
        if left[k] >= 0:
            for c in (int(left[k]), int(right[k])):
                out[:, c] = np.where(out[:, c] > 0, out[:, c], out[:, k])
    return out


def same_group_levels(a: Any, b: Any, tree: Any) -> np.ndarray:
    """(V,) bool: the two arms' node levels (V, N) resolve to the same group levels on the view (a tie by construction;
    re-audit S1, reported only)."""
    ga, _ = _cover(a, tree)
    gb, _ = _cover(b, tree)
    return (ga == gb).all(axis=1)


def class_weights(levels: Any) -> np.ndarray:
    """(3,) float64 class weights of the level labels (plan section 3): the count of the most common level over each level's
    count (inverse frequency), clipped to [1, CLASS_WEIGHT_MAX]. A level that never occurs gets the largest weight."""
    lab = np.asarray(levels, np.int64).reshape(-1)
    if lab.size == 0 or lab.min() < 0 or lab.max() >= N_LEVELS:
        raise ValueError("the labels must be a non-empty set of levels 0..2")
    counts = np.bincount(lab, minlength=N_LEVELS).astype(np.float64)
    w = np.where(counts > 0, counts.max() / np.maximum(counts, 1.0), CLASS_WEIGHT_MAX)
    return np.clip(w, 1.0, CLASS_WEIGHT_MAX)


# -- PSNR floor (plan section 2) -----------------------------------------------------------------------------------------

def psnr_floor_rows(rows: Sequence[Dict[str, Any]], arms: Sequence[str], full_arm: str,
                    min_db: float = PSNR_MIN_DB) -> Tuple[List[Dict[str, Any]], int]:
    """Copies of the timed rows in which every listed arm's view below `min_db` (or with a NaN PSNR) takes the full arm's
    median_ns of the same view; the PSNR is kept as measured. Returns (new rows, number of views floored). Rows carry view,
    arm, median_ns and psnr_db. ValueError when a floored view has no full-arm row."""
    full = {int(r["view"]): float(r["median_ns"]) for r in rows if r["arm"] == full_arm}
    wanted = set(arms)
    out: List[Dict[str, Any]] = []
    count = 0
    for r in rows:
        new = dict(r)
        if r["arm"] in wanted and not (float(r["psnr_db"]) >= float(min_db)):  # NaN fails the test too
            view = int(r["view"])
            if view not in full:
                raise ValueError(f"view {view} has no {full_arm!r} row to take the full mesh's time from")
            new["median_ns"] = full[view]
            count += 1
        out.append(new)
    return out, count


# -- the level network (plan section 3; trained like idea 100's trainer) ---------------------------------------------

def split_holdout(n_rows: int, seed: int, fraction: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), both sorted: idea 100's split (train_nodes.split_holdout). The only random draw of this
    module, made inside idea 100's function."""
    return TN.split_holdout(n_rows, seed, fraction)


def train_level_net(features: Any, levels: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Trains on the fit rows of split_holdout(P, seed, cfg["val_fraction"]) and stops early on the held-out rows.

    features (P, 5) float32 (idea 100's camera_features), levels (P, N) uint8 in 0..2 (the tool's labels). cfg keys: hidden
    (list of widths), learning_rate, max_steps, patience, val_fraction, threads. The network outputs (N, 3) logits per
    pose and is trained with cross-entropy over the levels of every node, weighted by class_weights of the fit labels (the
    label balance, plan section 3), full batch, Adam. The state with the lowest
    held-out loss is kept and exported to out_dir/level_net_seed{seed}.onnx (input "camera" (batch, 5), output
    "level_logits" (batch, N, 3)). Returns the trainer's record: onnx, parameters, first_loss, final_loss, best_step,
    steps_run, val_loss, fit_rows, held_rows, threads, torch_version, class_weights, label_shares."""
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(levels, np.int64)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"levels must be (P, N) with P = {x_np.shape[0]}, got {y_np.shape}")
    if y_np.min() < 0 or y_np.max() >= N_LEVELS:
        raise ValueError("a level label is outside 0..2")
    fit, held = split_holdout(x_np.shape[0], seed, float(cfg["val_fraction"]))
    weights = class_weights(y_np[fit])

    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.set_num_threads(int(cfg["threads"]))
    weight_t = torch.tensor(weights, dtype=torch.float32)
    torch.manual_seed(int(seed))
    n_nodes = int(y_np.shape[1])
    layers: list = []
    prev = N_FEATURES
    for width in cfg["hidden"]:
        layers += [nn.Linear(prev, int(width)), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, n_nodes * N_LEVELS))
    net = nn.Sequential(*layers)
    parameters = int(sum(int(p.numel()) for p in net.parameters()))

    class ExportWrapper(nn.Module):
        def __init__(self, inner: nn.Module) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, h):  # type: ignore[no-untyped-def]
            return self.inner(h).reshape(-1, n_nodes, N_LEVELS)

    x_fit, x_held = torch.from_numpy(x_np[fit]), torch.from_numpy(x_np[held])
    y_fit_t = torch.from_numpy(y_np[fit])
    y_held_t = torch.from_numpy(y_np[held])

    def loss_of(x_batch, y_batch):  # type: ignore[no-untyped-def]
        logits = net(x_batch).reshape(-1, N_LEVELS)
        return F.cross_entropy(logits, y_batch.reshape(-1), weight=weight_t)

    optimizer = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    max_steps, patience = int(cfg["max_steps"]), int(cfg["patience"])
    best_state = None
    best_loss = float("inf")
    best_step = 0
    stale = 0
    losses: list = []
    steps_run = 0
    for step in range(1, max_steps + 1):
        net.train()
        loss = loss_of(x_fit, y_fit_t)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))
        steps_run = step
        net.eval()
        with torch.no_grad():
            val = float(loss_of(x_held, y_held_t).item())
        if val < best_loss:
            best_loss, best_step, stale = val, step, 0
            best_state = copy.deepcopy(net.state_dict())
        else:
            stale += 1
            if stale >= patience:
                break

    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    onnx_path = out_path / f"level_net_seed{int(seed)}.onnx"
    wrapper = ExportWrapper(net)
    wrapper.eval()
    torch.onnx.export(wrapper, (torch.zeros(2, N_FEATURES),), str(onnx_path), input_names=["camera"],
                      output_names=["level_logits"], dynamic_axes={"camera": {0: "batch"}, "level_logits": {0: "batch"}},
                      opset_version=17, dynamo=False)
    return {"onnx": str(onnx_path), "parameters": parameters, "first_loss": losses[0], "final_loss": losses[-1],
            "best_step": int(best_step), "steps_run": int(steps_run), "val_loss": float(best_loss),
            "fit_rows": int(fit.size), "held_rows": int(held.size), "threads": int(torch.get_num_threads()),
            "torch_version": str(torch.__version__), "class_weights": [float(w) for w in weights],
            "label_shares": [float((y_np[fit] == k).mean()) for k in range(N_LEVELS)]}


_SESSIONS: Dict[str, Any] = {}


def _session(onnx_path: Any) -> Any:
    """One inference session per file, built on first use, so a timed call holds no session setup."""
    key = str(onnx_path)
    if key not in _SESSIONS:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        _SESSIONS[key] = ort.InferenceSession(key, options, providers=["CPUExecutionProvider"])
    return _SESSIONS[key]


def predict_levels(onnx_path: Any, features: Any) -> np.ndarray:
    """float32 (V, N, 3) level logits from the exported graph, CPU provider, one thread, in input order."""
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    out = _session(onnx_path).run(["level_logits"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1, N_LEVELS)
