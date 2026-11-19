"""
Idea 124 (a level of detail per mesh part from what is visible): the gate sentence, its status line and its GateSpec; the
per-group levels (0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 not drawn); the greedy labels from the
tool's SSE table within the image budget; the per-group distance rule (levels 0 to 2 only); the learned, constant and
pruning arms; the network-must-decide guard; the hole share (reported only); the draw-time estimate; the class weights, the
PSNR floor and the level network (training and inference). Torch and onnxruntime are imported inside the functions only,
so this module imports with numpy alone.
Plan: .ignore/implementation/plan_occlusion_visible_part_lod.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC       the gate sentence (plan section 2, verbatim), its status line and its GateSpec
    LEVEL_KEPT, N_LEVELS, DROPPED   the kept fraction of each level; level 3 is the group not drawn
    labels_from_sse                 per view, the greedy group labels within the image budget (plan section 3)
    group_distances                 per view, the camera distance to each group's box (the leaf box of idea 100's tree)
    fit_distance_rule               the two-threshold rule (levels 0 to 2 only) that removes the most triangles while every
                                    training view stays within the budget
    distance_levels                 the rule's group levels for given thresholds
    learned_levels                  the network's per-group arg-max levels
    constant_levels                 the training mean level per group, the same on every view
    drawn_groups, pruned_levels     idea 100's kept groups (its walk and removable flags) and the pruning arms' levels
    arm_names                       the arms drawn for a list of seeds
    network_problems                the network-must-decide guard (plan section 2): the reasons the network decides nothing
    full_mesh_arm                   an arm that is the full mesh on every view (the score stage's guard)
    hole_shares                     the share of visible groups that an arm drops (level 3), pooled and worst view (reported)
    unearned_seeds                  the seeds where the pruning-plus-distance arm is at least as fast as the network
    estimate_hours                  the draw-time estimate, scaled from idea 102's measured cost (plan section 3, Cost)
    class_weights, image_budget, psnr_floor_rows, level_shares
    split_holdout, train_level_net, predict_levels  the level network (plan section 3; trained like idea 100's trainer)

The tree and the camera features are idea 100's node_core, loaded by path; the held-out split is idea 100's train_nodes.
Random draws happen in split_holdout only (repo rule 9), apart from torch's own seeding and initialisation inside
train_level_net, which idea 100's and idea 102's trainers also use (TODO(main session): confirm this reading of rule 9).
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
    """Idea 100's module, loaded under a private name (never copied). Their top levels import numpy only."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


TN = _load_by_path("idea100_train_nodes", _PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "train_nodes.py")
N100 = _load_by_path("idea100_node_core", _PLAYGROUND / "100_occlusion_node_pruning" / "scripts" / "node_core.py")

N_FEATURES = int(TN.N_FEATURES)  # the camera features of idea 100's camera_features (5)
N_LEVELS = 4                     # 0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 not drawn
DROPPED = 3
LEVEL_KEPT = (1.0, 0.5, 0.2, 0.0)  # the nominal kept fraction of each level (the config's level_kept)
PSNR_MIN_DB = 40.0
CLASS_WEIGHT_MAX = 20.0           # the class weights of the level network are clipped to [1, 20] (class_weights)
DEGENERATE_SHARE = 0.9            # the guard's share (plan section 2: more than 90 %)
UNITS_EXPECTED = 3

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Proposed on
# 2026-11-13; DECLARED by the owner on 2026-11-14 (multiple choice: confirm as written).
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's "
        "distance shells, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU draw time "
        "(N = 512 draws per timer query) of the mesh with the network's level per idea 79 group (0 full, 1 about 50 %, 2 "
        "about 20 % of the group's triangles, 3 dropped) / that with the per-group distance rule (level by the camera's "
        "distance to the group's box, thresholds fitted on the training views), < 1, and the upper end of its 95 % bootstrap "
        "CI over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, where a "
        "view whose image is below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm. "
        "Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the "
        "renderer is not the RTX 3080, or the network decides nothing (on any mesh and seed: one level for every group on "
        "more than 90 % of views, the same levels on every view, or levels equal to the distance rule's on more than 90 % of "
        "group-views). PSNR and holes per view are reported only.")
DECLARED = ("Gate DECLARED 2026-11-14 by the owner (plan_occlusion_visible_part_lod.md section 2; proposed 2026-11-13)")

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_distance", "<", 1.0), Criterion("ci_upper_vs_distance", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the per-group distance rule (level by the camera's distance to the group's box, thresholds fitted on the "
             "training views); the full mesh's GPU draw time is the reported full arm, not the gate's denominator",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned level per group) / (per-group distance rule), each view below 40 dB PSNR counted at the "
          "full mesh's time for that arm, with a percentile CI from resampling the shared cap direction ids jointly across "
          "the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / full, the "
          "same statistic) is read before the gate; the pruning arms, the constant map, the holes and the PSNR per view are "
          "reported, never gated")


# -- the levels of the groups (plan section 3) -------------------------------------------------------------------------------

def _kept_fractions(kept: Any) -> np.ndarray:
    """(4,) float64 kept fractions: level 0 keeps everything, the fractions do not rise with the level, level 3 keeps nothing.
    ValueError otherwise."""
    k = np.asarray(kept, np.float64)
    if k.shape != (N_LEVELS,) or not np.isfinite(k).all() or k[0] != 1.0 or k[-1] != 0.0:
        raise ValueError(f"kept must be {N_LEVELS} fractions from 1.0 down to 0.0, got {k.tolist()}")
    if (np.diff(k) > 0).any() or (k < 0).any() or (k > 1).any():
        raise ValueError(f"kept fractions must not rise with the level, got {k.tolist()}")
    return k


def _sse_table(sse: Any) -> np.ndarray:
    """(V, G, 3) float64: the added squared error of each group at levels 1, 2 and 3 (the tool's table, [v][g][L-1]). ValueError
    on another shape or an error that is negative or not finite."""
    tab = np.asarray(sse, np.float64)
    if tab.ndim != 3 or tab.shape[2] != N_LEVELS - 1:
        raise ValueError(f"sse must be (V, G, {N_LEVELS - 1}), got {tab.shape}")
    if not np.isfinite(tab).all() or (tab < 0).any():
        raise ValueError("sse holds an error that is negative or not finite")
    return tab


def _budget_check(budget: float) -> float:
    if not np.isfinite(budget) or budget < 0:
        raise ValueError(f"budget must be finite and >= 0, got {budget!r}")
    return float(budget)


def labels_from_sse(sse: Any, triangles: Any, budget: float, kept: Any = LEVEL_KEPT) -> np.ndarray:
    """(V, G) uint8 group levels of the greedy labels (plan section 3). Per view, every (group, level) candidate at levels 1 to
    3 is ranked by the triangles it saves per unit of added squared error, highest first (a candidate that adds no error
    ranks first; ties go to the coarser level, then the lower group index). Walking the ranking, a candidate is taken when
    its group is still undecided and its added error fits the view's remaining budget; the group then keeps that level.
    A group that is never taken stays at level 0. So a group whose error is zero at every level (hidden) takes level 3, and
    the summed added error of the taken candidates never exceeds `budget`. ValueError on bad shapes, a bad table or budget."""
    tab = _sse_table(sse)
    tri = np.asarray(triangles, np.float64).reshape(-1)
    v, g, _ = tab.shape
    if tri.shape != (g,) or (tri < 0).any():
        raise ValueError(f"triangles must be {g} non-negative counts, got {tri.shape}")
    budget = _budget_check(budget)
    kf = _kept_fractions(kept)
    saved = tri[:, None] * (1.0 - kf[None, 1:])          # (G, 3): triangles a group saves at levels 1, 2, 3
    cand_g = np.repeat(np.arange(g), N_LEVELS - 1)
    cand_l = np.tile(np.arange(1, N_LEVELS), g)            # 1, 2, 3 for each group
    s_flat = saved[cand_g, cand_l - 1]
    usable = s_flat > 0
    out = np.zeros((v, g), np.uint8)
    for i in range(v):
        c_flat = tab[i][cand_g, cand_l - 1]
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(c_flat > 0, s_flat / np.where(c_flat > 0, c_flat, 1.0), np.inf)
        ratio = np.where(usable, ratio, -1.0)
        order = np.lexsort((cand_g, -cand_l, -ratio))  # primary: ratio high first; then coarser level; then group
        remaining = budget
        decided = np.zeros(g, bool)
        for k in order:
            if ratio[k] < 0:  # the unusable candidates sort last
                break
            gi = int(cand_g[k])
            if decided[gi] or c_flat[k] > remaining:
                continue
            remaining -= float(c_flat[k])
            decided[gi] = True
            out[i, gi] = cand_l[k]
    return np.ascontiguousarray(out)


def group_distances(cameras: Any, tree: Any) -> np.ndarray:
    """(V, G) float64: the distance from each camera position to each group's box. The box of a group is its leaf box in idea
    100's tree (idea 79's groups.csv has no extents, so the box is the group's centroid). ValueError when the leaves do not
    list the groups 0..G-1 once each."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    left = np.asarray(tree.left, np.int64)
    group = np.asarray(tree.group, np.int64)
    leaves = np.flatnonzero(left < 0)
    gi = group[leaves]
    if not np.array_equal(np.sort(gi), np.arange(gi.size)):
        raise ValueError("the leaves do not list the groups 0..G-1 once each")
    lo = np.asarray(tree.box_min, np.float64)[leaves]
    hi = np.asarray(tree.box_max, np.float64)[leaves]
    gap = np.maximum(lo[None, :, :] - cam[:, None, :], 0.0) + np.maximum(cam[:, None, :] - hi[None, :, :], 0.0)
    leaf_dist = np.linalg.norm(gap, axis=2)
    out = np.empty_like(leaf_dist)
    out[:, gi] = leaf_dist
    return out


def _rule_levels(dist: np.ndarray, t1: float, t2: float) -> np.ndarray:
    return np.where(dist > t2, 2, np.where(dist > t1, 1, 0)).astype(np.int64)


def distance_levels(distance: Any, thresholds: Sequence[float]) -> np.ndarray:
    """(V, G) uint8 group levels of the per-group distance rule: 2 beyond t2, 1 beyond t1 (t1 up to t2), else 0. It never draws
    level 3. ValueError when the thresholds are not finite or t2 is below t1."""
    t1, t2 = float(thresholds[0]), float(thresholds[1])
    if not (np.isfinite(t1) and np.isfinite(t2)) or t2 < t1:
        raise ValueError(f"thresholds must be finite with t1 <= t2, got {t1!r}, {t2!r}")
    dist = np.asarray(distance, np.float64)
    if dist.ndim != 2:
        raise ValueError(f"distance must be (V, G), got {dist.shape}")
    return np.ascontiguousarray(_rule_levels(dist, t1, t2).astype(np.uint8))


def fit_distance_rule(distance: Any, sse: Any, triangles: Any, budget: float, kept: Any = LEVEL_KEPT,
                      grid: int = 64) -> Dict[str, Any]:
    """The per-group distance rule that removes the most triangles while every training view stays within the budget (plan
    section 3). `distance` (V, G) holds the training cameras' group distances (group_distances), `sse` (V, G, 3) the tool's
    table. Candidates are the pairs t1 <= t2 on `grid` quantiles of the distances (the largest included). For a fixed t2 a
    lower t1 only coarsens more groups, so the smallest feasible t1 is found by binary search. The rule uses levels 0 to 2
    only, so it never drops a group. Removed triangles use the nominal kept fraction of the level. The pair of the largest
    distance keeps every group at level 0, so a feasible pair always exists. Returns {"t1", "t2", "removed_triangles",
    "feasible_pairs"}. ValueError on shapes, a non-finite distance or budget, or bad kept fractions."""
    dist = np.asarray(distance, np.float64)
    if dist.ndim != 2 or dist.shape[0] == 0 or not np.isfinite(dist).all():
        raise ValueError(f"distance must be a finite non-empty (V, G) array, got {dist.shape}")
    tab = _sse_table(sse)
    if tab.shape[:2] != dist.shape:
        raise ValueError(f"sse gives {tab.shape[:2]} (views, groups), distance gives {dist.shape}")
    tri = np.asarray(triangles, np.float64).reshape(-1)
    if tri.shape != (dist.shape[1],):
        raise ValueError(f"triangles must be {dist.shape[1]} counts, got {tri.shape}")
    budget = _budget_check(budget)
    kf = _kept_fractions(kept)
    cost2 = tab[:, :, :2]  # added error at levels 1 and 2

    def evaluate(t1: float, t2: float) -> Any:
        own = _rule_levels(dist, t1, t2)
        pick = np.take_along_axis(cost2, np.maximum(own - 1, 0)[:, :, None], axis=2)[:, :, 0]
        spent = np.where(own > 0, pick, 0.0).sum(axis=1)
        if (spent > budget).any():
            return None
        return float(np.where(own > 0, tri[None, :] * (1.0 - kf[own]), 0.0).sum())

    cands = np.unique(np.quantile(dist, np.linspace(0.0, 1.0, int(grid))))
    best: Any = None
    feasible = 0
    for j, t2 in enumerate(cands):
        if evaluate(float(t2), float(t2)) is None:
            continue
        lo, hi = 0, j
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
    if best is None:  # cannot happen: the pair of the largest distance keeps every group at level 0
        raise ValueError("no feasible pair of thresholds")
    return {"t1": best[0], "t2": best[1], "removed_triangles": best[2], "feasible_pairs": int(feasible)}


def learned_levels(logits: Any) -> np.ndarray:
    """(V, G) uint8 group levels of the network: the arg-max of its (V, G, 4) logits. ValueError for another shape."""
    lg = np.asarray(logits, np.float64)
    if lg.ndim != 3 or lg.shape[2] != N_LEVELS or lg.shape[0] == 0 or lg.shape[1] == 0:
        raise ValueError(f"logits must be (V, G, {N_LEVELS}) with V and G at least 1, got {lg.shape}")
    return np.ascontiguousarray(np.argmax(lg, axis=2).astype(np.uint8))


def constant_levels(train_levels: Any, views: int) -> np.ndarray:
    """(views, G) uint8: the training mean level of each group, rounded to the nearest level, the same on every view."""
    lab = np.asarray(train_levels, np.float64)
    if lab.ndim != 2 or lab.shape[0] == 0:
        raise ValueError(f"train_levels must be a non-empty (P, G) array, got {lab.shape}")
    if int(views) < 1:
        raise ValueError("views must be at least 1")
    row = np.clip(np.rint(lab.mean(axis=0)), 0, N_LEVELS - 1).astype(np.uint8)
    return np.ascontiguousarray(np.tile(row, (int(views), 1)))


def drawn_groups(kept: Any, removable: Any) -> np.ndarray:
    """(V, G) bool: idea 100's drawn groups, its walk's kept groups or the groups it may not remove (its viewmask_rows rule)."""
    kp = np.asarray(kept, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if kp.ndim != 2 or kp.shape[1] != rem.shape[0]:
        raise ValueError(f"kept {kp.shape} and removable {rem.shape} must agree on the groups")
    return kp | ~rem[None, :]


def pruned_levels(drawn: Any, levels: Any) -> np.ndarray:
    """(V, G) uint8: the group's level where it is drawn (`drawn`, from drawn_groups), level 3 where idea 100 drops it. Pass
    zeros as `levels` for the pruning arm alone (its kept groups at level 0). ValueError on shapes."""
    d = np.asarray(drawn, bool)
    lv = np.asarray(levels, np.uint8)
    if d.shape != lv.shape or d.ndim != 2:
        raise ValueError(f"drawn {d.shape} and levels {lv.shape} must be the same (V, G) shape")
    return np.ascontiguousarray(np.where(d, lv, DROPPED).astype(np.uint8))


def train_seed_of(record: Dict[str, Any], seed: int) -> int:
    """The seed idea 100's (idea 136's) network at original seed `seed` was trained with: the record's train_seed when it
    has one, else `seed`. Only T100k_1 at seed 1337 differs (train seed 1340). Use it for any split or tau recomputed from
    the seed; the paths and the seed key stay the original `seed`."""
    return int(record.get("train_seed", seed))


def arm_names(seeds: Sequence[int]) -> List[str]:
    """The arms drawn by the tool's --mode draw, besides the two fixed arms full and full_b: the distance rule, the learned
    arm per seed and the constant map. The pruning arms are not drawn (owner, 2026-11-14, second cut: every shell doubles
    idea 102's views, so 9 arms would take about 7.2 h; 7 timed arms, about 5.6 h)."""
    return ["distance", *[f"learned_seed{int(s)}" for s in seeds], "constant"]


# -- the guards and the reported figures ---------------------------------------------------------------------------------

def network_problems(learned: Any, distance: Any, share: float = DEGENERATE_SHARE) -> List[str]:
    """The network-must-decide guard (plan section 2): the reasons the learned levels (V, G) decide nothing, empty when they
    decide something. Reasons: one level for every group on more than `share` of the views; the same levels on every view
    (two or more views); levels equal to the distance rule's (V, G) on more than `share` of the group-views. The guard runs
    before the draw, and any reason makes the verdict INCOMPLETE (BLOCKED). ValueError on shapes."""
    lv = np.asarray(learned, np.uint8)
    dist = np.asarray(distance, np.uint8)
    if lv.ndim != 2 or lv.shape[0] == 0 or lv.shape != dist.shape:
        raise ValueError(f"learned and distance must be the same non-empty (V, G) shape, got {lv.shape}, {dist.shape}")
    problems: List[str] = []
    one_level = np.all(lv == lv[:, :1], axis=1)
    if float(one_level.mean()) > share:
        problems.append(f"one level for every group on {100.0 * float(one_level.mean()):.0f} % of views")
    if lv.shape[0] >= 2 and bool((lv == lv[:1]).all()):
        problems.append("the same levels on every view")
    same = float((lv == dist).mean())
    if same > share:
        problems.append(f"levels equal to the distance rule's on {100.0 * same:.0f} % of group-views")
    return problems


def full_mesh_arm(levels: Any) -> bool:
    """True when every view of an arm's group levels (V, G) is the full mesh, every group at level 0. The score stage's guard
    (plan section 3): such an arm makes no level choice, so the verdict is INCOMPLETE (BLOCKED), never a PASS."""
    lv = np.asarray(levels)
    if lv.ndim != 2 or lv.shape[0] == 0:
        raise ValueError(f"group levels must be a non-empty (V, G) array, got {lv.shape}")
    return bool((lv == 0).all())


def hole_shares(visible: Any, levels: Any) -> Dict[str, float]:
    """Holes (reported only): the visible groups an arm drops (level 3), as a pooled share over the views and as the worst
    view's share. `visible` (V, G) bool from the tool's cover counts of the full mesh. ValueError on shapes."""
    vis = np.asarray(visible, bool)
    lv = np.asarray(levels)
    if vis.ndim != 2 or vis.shape != lv.shape:
        raise ValueError(f"visible and levels must be the same (V, G) shape, got {vis.shape}, {lv.shape}")
    dropped = vis & (lv == DROPPED)
    per_view_visible = vis.sum(axis=1)
    total = int(per_view_visible.sum())
    per_view = np.where(per_view_visible > 0, dropped.sum(axis=1) / np.maximum(per_view_visible, 1), 0.0)
    return {"pooled": float(dropped.sum()) / total if total else 0.0, "worst_view": float(per_view.max())}


def level_shares(levels: Any) -> List[float]:
    """The share of each level (0 to 3) over every group-view of an array of levels."""
    lv = np.asarray(levels)
    return [float((lv == k).mean()) for k in range(N_LEVELS)]


def unearned_seeds(pruned_distance_over_learned: Dict[str, float]) -> List[str]:
    """The seeds whose pooled median of (pruning plus distance, first seed only) over that seed's learned arm is at most 1;
    any seed listed means the arm is at least as fast as the worst learned seed. That arm is at least as fast
    as the network, so a PASS is marked unearned (owner round 51, item 8, as quoted in plan section 2). The verdict is kept."""
    return sorted(s for s, r in pruned_distance_over_learned.items() if np.isfinite(r) and r <= 1.0)


def estimate_hours(views: int, arms: int, views_ref: int, arms_ref: int, hours_ref: float) -> float:
    """The draw time in hours, scaled from a measured run: hours_ref x (views x arms) / (views_ref x arms_ref). The reference
    is idea 102's measured draw (its plan's 2.4 h, its view count and its arm count), so the estimate has no invented rate.
    ValueError when a count is below 1."""
    if min(int(views), int(arms), int(views_ref), int(arms_ref)) < 1 or not np.isfinite(hours_ref):
        raise ValueError("counts must be at least 1 and the reference hours finite")
    return float(hours_ref) * (int(views) * int(arms)) / (int(views_ref) * int(arms_ref))


# -- class weights, PSNR floor (plan section 2) and the level network (plan section 3) ------------------------------------

def class_weights(levels: Any) -> np.ndarray:
    """(4,) float64 class weights of the group labels: the count of the most common level over each level's count (inverse
    frequency), clipped to [1, CLASS_WEIGHT_MAX]. A level that never occurs gets the largest weight. ValueError on labels
    outside 0..3."""
    lab = np.asarray(levels, np.int64).reshape(-1)
    if lab.size == 0 or lab.min() < 0 or lab.max() >= N_LEVELS:
        raise ValueError(f"the labels must be a non-empty set of levels 0..{N_LEVELS - 1}")
    counts = np.bincount(lab, minlength=N_LEVELS).astype(np.float64)
    w = np.where(counts > 0, counts.max() / np.maximum(counts, 1.0), CLASS_WEIGHT_MAX)
    return np.clip(w, 1.0, CLASS_WEIGHT_MAX)


def image_budget(psnr_min: float, width: int, height: int) -> float:
    """The summed squared error, over the RGB values of every pixel (0..255 each), that gives exactly `psnr_min` dB:
    B = 3 * W * H * 255^2 / 10^(psnr_min / 10). ValueError for a PSNR that is not finite or is negative, or a size below 1."""
    if not np.isfinite(psnr_min) or psnr_min < 0 or int(width) < 1 or int(height) < 1:
        raise ValueError(f"need a finite PSNR >= 0 and a size of at least 1, got {psnr_min!r}, {width!r}x{height!r}")
    return float(3 * int(width) * int(height) * 255.0 ** 2 / 10.0 ** (float(psnr_min) / 10.0))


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


def split_holdout(n_rows: int, seed: int, fraction: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), both sorted: idea 100's split (train_nodes.split_holdout). The only random draw of this
    module, made inside idea 100's function."""
    return TN.split_holdout(n_rows, seed, fraction)


def train_level_net(features: Any, levels: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Trains on the fit rows of split_holdout(P, seed, cfg["val_fraction"]) and stops early on the held-out rows.

    features (P, 5) float32 (idea 100's camera_features), levels (P, G) uint8 in 0..3 (the labels of labels_from_sse). cfg
    keys: hidden (list of widths), learning_rate, max_steps, patience, val_fraction, threads. The network outputs (G, 4)
    logits per view and is trained with cross-entropy over the levels of every group, weighted by class_weights of the fit
    labels (plan section 3), full batch, Adam. The state with the lowest held-out loss is kept and exported to
    out_dir/level_net_seed{seed}.onnx (input "camera" (batch, 5), output "level_logits" (batch, G, 4)). Returns the trainer's
    record: onnx, parameters, first_loss, final_loss, best_step, steps_run, val_loss, fit_rows, held_rows, threads,
    torch_version, class_weights, label_shares."""
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(levels, np.int64)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"levels must be (P, G) with P = {x_np.shape[0]}, got {y_np.shape}")
    if y_np.min() < 0 or y_np.max() >= N_LEVELS:
        raise ValueError(f"a level label is outside 0..{N_LEVELS - 1}")
    fit, held = split_holdout(x_np.shape[0], seed, float(cfg["val_fraction"]))
    weights = class_weights(y_np[fit])

    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.set_num_threads(int(cfg["threads"]))
    weight_t = torch.tensor(weights, dtype=torch.float32)
    torch.manual_seed(int(seed))
    n_groups = int(y_np.shape[1])
    layers: list = []
    prev = N_FEATURES
    for width in cfg["hidden"]:
        layers += [nn.Linear(prev, int(width)), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, n_groups * N_LEVELS))
    net = nn.Sequential(*layers)
    parameters = int(sum(int(p.numel()) for p in net.parameters()))

    class ExportWrapper(nn.Module):
        def __init__(self, inner: nn.Module) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, h):  # type: ignore[no-untyped-def]
            return self.inner(h).reshape(-1, n_groups, N_LEVELS)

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
    """float32 (V, G, 4) level logits from the exported graph, CPU provider, one thread, in input order."""
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    out = _session(onnx_path).run(["level_logits"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1, N_LEVELS)


def unearned_worst_seed(learned_over_pruned_distance: float) -> bool:
    """Audit 1 S1-3: True when the pooled median of the learned arms (worst seed per mesh) over an ablation (the constant map
    after the owner's second cut) is at least 1, so it is at least as fast as the network and a PASS is marked unearned
    (verdict kept, owner round 51 item 8)."""
    v = float(learned_over_pruned_distance)
    return bool(np.isfinite(v) and v >= 1.0)
