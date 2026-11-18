"""
Idea 154 (a level of detail per mesh part; margin labels; the network on the GPU): the fix-and-re-run variant of idea 124.
The pure rules of the flow. Torch is imported inside the functions only, so this module imports with numpy alone.
Plan: .ignore/implementation/plan_part_lod_margin_gpu.md.

    GATE, DECLARED, GATE_SPEC     the gate sentence as PROPOSED (plan section 2), its status line and its GateSpec
    camera_features               the 5 camera features, float32, as the tool's shader computes them
    image_budget                  the summed squared error of one view at a PSNR
    labels_margin                 the greedy labels inside a margin budget; a group visible from the pose is never dropped
    group_distances, distance_levels, fit_distance_rule   the per-group distance rule (levels 0 to 2), as idea 124's
    level_rule                    the level from 4 logits: the finer level when unsure (tau, tau_drop), as the shader's
    predicted_sse, calibrate      the thresholds fitted on held-out poses so few views fall under the floor
    constant_levels, network_problems, full_mesh_arm, hole_shares, level_shares, psnr_floor_rows   idea 124's rules
    best_case_findings            the reasons the best case itself leaves no room (the flow's first measurement)
    extra_directions, extra_poses, poses_csv_text   more training poses, never near a held-out direction
    split_poses                   fit / early-stop / calibration poses (the only random draw besides torch's seeding)
    class_weights, train_level_net, predict_logits, predict_logits_cpu   the level network: training and build-time
                                  inference on the GPU (playground/_shared/gpu_train.py), a numpy path for the check
    pack_weights, unpack_weights  the tool's weight file
    percentiles, mismatch_share, network_rows, scale_seconds   the reported figures and the estimate

Where a network runs. Training: GPU. Build-time inference (calibration poses, the predicted levels of the held-out views):
GPU, large batches, checked against predict_logits_cpu on a sample. Run time (the timed path): the tool's compute shaders
on the GPU; the levels stay on the GPU as indirect draw commands. No ONNX Runtime anywhere.
"""
from __future__ import annotations

import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
_SHARED = _PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

N_FEATURES = 5
N_LEVELS = 4                       # 0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 not drawn
DROPPED = 3
LEVEL_KEPT = (1.0, 0.5, 0.2, 0.0)
PSNR_MIN_DB = 40.0                 # the gate's image floor
MARGIN_DB = (43.0, 46.0)           # the labels and the calibration are fitted inside this margin (owner, item 121)
CLASS_WEIGHT_MAX = 20.0
DEGENERATE_SHARE = 0.9
NEVER_DROP = 2.0                   # a tau_drop above 1: the network never drops a group
UNITS_EXPECTED = 3

GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out cap views at all of idea 95's "
        "distance shells, taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled GPU frame time "
        "(N = 512 frames per timer query; a frame is the level network evaluated on the GPU by compute passes, its level per "
        "idea 79 group (0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 dropped) written to indirect draw "
        "commands on the GPU, and the indirect multi-draw) / that of the per-group distance rule evaluated and drawn the same "
        "way on the GPU (level by the camera's distance to the group's centre, thresholds fitted on the training views), "
        "< 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled "
        "jointly across the tier's meshes, < 1, and the same median against the whole mesh in one draw call, < 1, where a "
        "view whose image is below 40 dB PSNR against the full-detail render counts at the whole mesh's time for that arm. "
        "Per tier, a pooled A/A control (two uploads of the full mesh) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the "
        "renderer is not the RTX 3080, the network decides nothing (on any mesh and seed: one level for every group on "
        "more than 90 % of views, the same levels on every view, or levels equal to the distance rule's on more than 90 % of "
        "group-views), or the levels chosen on the GPU at run time differ from the build-time evaluation on more than 0.1 % "
        "of group-views. The best case (the margin labels themselves, drawn on the same views) is measured first: if on any "
        "tier it is not faster than the distance rule, or more than 10 % of its views are below 40 dB, the flow stops with "
        "FAIL. PSNR, holes and the time per decision (p50 / p95 / p99) are reported only.")
DECLARED = ("Gate PROPOSED 2026-11-18, NOT declared (plan_part_lod_margin_gpu.md section 2); the owner confirms it before a "
            "full run")

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_distance", "<", 1.0), Criterion("ci_upper_vs_distance", "<", 1.0),
              Criterion("median_ratio_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the per-group distance rule, evaluated on the GPU by the same select pass and drawn by the same indirect "
             "multi-draw (thresholds fitted on idea 95's training views at the 40 dB budget, as idea 124's); and the whole "
             "mesh in one draw call",
    notes="one row per size tier: the median over the tier's 3 merged meshes of each mesh's worst-seed pooled ratio "
          "(network frame: GPU inference + level select + indirect draw) / (distance-rule frame: select + indirect draw), "
          "each view below 40 dB PSNR counted at the whole mesh's time for that arm, with a percentile CI from resampling "
          "the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the same "
          "median against the whole mesh in one draw call; the tier's pooled A/A control is read before the gate; the "
          "best-case arm, the constant map, the holes, the PSNR and the time per decision are reported, never gated")


# -- features, budget -------------------------------------------------------------------------------------------------

def camera_features(cameras: Any, rig_centre: Any, unit_radius: float) -> np.ndarray:
    """(V, 5) float32: the unit direction of (camera - rig), log(|camera - rig| / unit_radius), 1. Computed in float32
    like the tool's shader (x154_net.hpp). ValueError for a non-positive unit radius or a camera at the rig centre."""
    cam = np.asarray(cameras, np.float32).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float32).reshape(3)
    radius = np.float32(unit_radius)
    if not (np.isfinite(radius) and radius > 0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    delta = cam - rig
    dist = np.sqrt((delta * delta).sum(axis=1, dtype=np.float32), dtype=np.float32)
    if (dist <= 0).any():
        raise ValueError("a camera lies at the rig centre, which has no direction")
    out = np.empty((cam.shape[0], N_FEATURES), np.float32)
    out[:, :3] = delta / dist[:, None]
    out[:, 3] = np.log(dist / radius, dtype=np.float32)
    out[:, 4] = 1.0
    return out


def image_budget(psnr_db: float, width: int, height: int) -> float:
    """The summed squared error over the RGB values of every pixel that gives exactly `psnr_db`:
    3 * W * H * 255^2 / 10^(psnr / 10). ValueError for a bad PSNR or size."""
    if not np.isfinite(psnr_db) or psnr_db < 0 or int(width) < 1 or int(height) < 1:
        raise ValueError(f"need a finite PSNR >= 0 and a size of at least 1, got {psnr_db!r}, {width!r}x{height!r}")
    return float(3 * int(width) * int(height) * 255.0 ** 2 / 10.0 ** (float(psnr_db) / 10.0))


def margin_problem(label_db: float, calib_db: float) -> str:
    """'' when both PSNR settings sit inside the 43-46 dB margin and the labels are not looser than the calibration."""
    lo, hi = MARGIN_DB
    if not (lo <= float(label_db) <= hi and lo <= float(calib_db) <= hi):
        return f"label_psnr_db {label_db} and calib_psnr_db {calib_db} must both be inside {lo:g}-{hi:g} dB"
    if float(calib_db) > float(label_db):
        return f"calib_psnr_db {calib_db} is above label_psnr_db {label_db}: the labels themselves would fail it"
    return ""


def _kept_fractions(kept: Any) -> np.ndarray:
    k = np.asarray(kept, np.float64)
    if k.shape != (N_LEVELS,) or not np.isfinite(k).all() or k[0] != 1.0 or k[-1] != 0.0 or (np.diff(k) > 0).any():
        raise ValueError(f"kept must be {N_LEVELS} fractions falling from 1.0 to 0.0, got {k.tolist()}")
    return k


def _sse_table(sse: Any) -> np.ndarray:
    tab = np.asarray(sse)
    if tab.ndim != 3 or tab.shape[2] != N_LEVELS - 1:
        raise ValueError(f"sse must be (V, G, {N_LEVELS - 1}), got {tab.shape}")
    return tab


# -- labels (fix 1: a margin, and a visible group is never dropped) ---------------------------------------------------

def labels_margin(sse: Any, cover: Any, triangles: Any, budget: float, kept: Any = LEVEL_KEPT) -> np.ndarray:
    """(V, G) uint8 labels. Per view: a group with no pixel in the full-detail image (cover 0: not visible from the pose)
    takes level 3, which costs nothing. A visible group is NEVER dropped; its candidates are levels 1 and 2, ranked by the
    triangles saved per unit of added squared error, highest first (a candidate that adds no error ranks first; ties go
    to the coarser level, then the lower group). Walking the ranking, a candidate is taken when its group is undecided and
    its error fits the view's remaining budget. A group never taken stays at level 0. `budget` is the margin budget
    (image_budget at 43-46 dB), so the labels leave room under the 40 dB floor. ValueError on shapes or a bad table."""
    tab = _sse_table(sse)
    cov = np.asarray(cover)
    tri = np.asarray(triangles, np.float64).reshape(-1)
    v, g, _ = tab.shape
    if cov.shape != (v, g):
        raise ValueError(f"cover must be {(v, g)}, got {cov.shape}")
    if tri.shape != (g,) or (tri < 0).any():
        raise ValueError(f"triangles must be {g} non-negative counts, got {tri.shape}")
    if not np.isfinite(budget) or budget < 0:
        raise ValueError(f"budget must be finite and >= 0, got {budget!r}")
    kf = _kept_fractions(kept)
    saved = np.stack([tri * (1.0 - kf[1]), tri * (1.0 - kf[2])], axis=1)  # (G, 2)
    out = np.zeros((v, g), np.uint8)
    for i in range(v):
        visible = cov[i] > 0
        out[i, ~visible] = DROPPED
        groups = np.flatnonzero(visible)
        if groups.size == 0:
            continue
        cost = np.asarray(tab[i, groups, :2], np.float64)  # (n, 2): levels 1, 2
        if not np.isfinite(cost).all() or (cost < 0).any():
            raise ValueError("sse holds an error that is negative or not finite")
        cand_g = np.repeat(np.arange(groups.size), 2)
        cand_l = np.tile(np.array([1, 2]), groups.size)
        c_flat = cost.reshape(-1)
        s_flat = saved[groups].reshape(-1)
        usable = (s_flat > 0) & (c_flat <= budget)
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = np.where(c_flat > 0, s_flat / np.where(c_flat > 0, c_flat, 1.0), np.inf)
        ratio = np.where(usable, ratio, -1.0)
        order = np.lexsort((cand_g, -cand_l, -ratio))
        order = order[ratio[order] >= 0]
        if order.size == 0:
            continue
        c_sorted = c_flat[order]
        cheapest_left = np.minimum.accumulate(c_sorted[::-1])[::-1]  # the cheapest candidate from position k on
        remaining = float(budget)
        decided = np.zeros(groups.size, bool)
        row = np.zeros(groups.size, np.uint8)
        for k in range(order.size):
            if cheapest_left[k] > remaining:
                break
            j = int(cand_g[order[k]])
            if decided[j] or c_sorted[k] > remaining:
                continue
            remaining -= float(c_sorted[k])
            decided[j] = True
            row[j] = cand_l[order[k]]
        out[i, groups] = row
    return np.ascontiguousarray(out)


# -- the distance rule (the baseline; idea 124's fit) -------------------------------------------------------------------

def group_distances(cameras: Any, centres: Any) -> np.ndarray:
    """(V, G) float32: the distance from each camera position to each group's centre (idea 79's centroid; its groups.csv
    has no extents, so the box of idea 124 was the centroid too). float32, like the tool's shader."""
    cam = np.asarray(cameras, np.float32).reshape(-1, 3)
    cen = np.asarray(centres, np.float32).reshape(-1, 3)
    d = cam[:, None, :] - cen[None, :, :]
    return np.sqrt((d * d).sum(axis=2, dtype=np.float32), dtype=np.float32)


def _rule_levels(dist: np.ndarray, t1: float, t2: float) -> np.ndarray:
    return np.where(dist > np.float32(t2), 2, np.where(dist > np.float32(t1), 1, 0)).astype(np.int64)


def distance_levels(distance: Any, thresholds: Sequence[float]) -> np.ndarray:
    """(V, G) uint8 levels of the rule: 2 beyond t2, 1 beyond t1, else 0; never level 3. ValueError unless t1 <= t2."""
    t1, t2 = float(thresholds[0]), float(thresholds[1])
    if not (np.isfinite(t1) and np.isfinite(t2)) or t2 < t1:
        raise ValueError(f"thresholds must be finite with t1 <= t2, got {t1!r}, {t2!r}")
    dist = np.asarray(distance, np.float32)
    if dist.ndim != 2:
        raise ValueError(f"distance must be (V, G), got {dist.shape}")
    return np.ascontiguousarray(_rule_levels(dist, t1, t2).astype(np.uint8))


def fit_distance_rule(distance: Any, sse: Any, triangles: Any, budget: float, kept: Any = LEVEL_KEPT,
                      grid: int = 64) -> Dict[str, Any]:
    """The pair t1 <= t2 on `grid` quantiles of the training distances that removes the most triangles while every
    training view stays within `budget` (idea 124's fit: for a fixed t2 the smallest feasible t1 by binary search). The
    pair of the largest distance keeps every group at level 0, so a feasible pair always exists. The thresholds are
    returned as float32 values, the numbers the tool's shader compares with."""
    dist = np.asarray(distance, np.float32)
    tab = _sse_table(sse)
    if dist.ndim != 2 or dist.shape[0] == 0 or not np.isfinite(dist).all() or tab.shape[:2] != dist.shape:
        raise ValueError(f"distance {dist.shape} must be a finite non-empty (V, G) array matching sse {tab.shape[:2]}")
    tri = np.asarray(triangles, np.float64).reshape(-1)
    if tri.shape != (dist.shape[1],):
        raise ValueError(f"triangles must be {dist.shape[1]} counts, got {tri.shape}")
    if not np.isfinite(budget) or budget < 0:
        raise ValueError(f"budget must be finite and >= 0, got {budget!r}")
    kf = _kept_fractions(kept)
    cost2 = np.asarray(tab[:, :, :2], np.float64)

    def evaluate(t1: float, t2: float) -> Any:
        own = _rule_levels(dist, t1, t2)
        pick = np.take_along_axis(cost2, np.maximum(own - 1, 0)[:, :, None], axis=2)[:, :, 0]
        if (np.where(own > 0, pick, 0.0).sum(axis=1) > budget).any():
            return None
        return float(np.where(own > 0, tri[None, :] * (1.0 - kf[own]), 0.0).sum())

    cands = np.unique(np.quantile(dist, np.linspace(0.0, 1.0, int(grid))).astype(np.float32))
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
    if best is None:
        raise ValueError("no feasible pair of thresholds")
    return {"t1": best[0], "t2": best[1], "removed_triangles": best[2], "feasible_pairs": int(feasible)}


# -- the level rule (fix 1: the finer level when unsure) and its calibration -------------------------------------------

def level_rule(logits: Any, tau: float, tau_drop: float) -> np.ndarray:
    """(V, G) uint8 levels from (V, G, 4) logits, the rule of the tool's select shader, in float32: with p the softmax,
    level 3 when p3 >= tau_drop; else 2 when p2 + p3 >= tau; else 1 when p1 + p2 + p3 >= tau; else 0. tau 0.5 is the
    median level; a larger tau moves unsure groups to the finer level; a tau_drop above 1 never drops."""
    lg = np.asarray(logits, np.float32)
    if lg.ndim != 3 or lg.shape[2] != N_LEVELS:
        raise ValueError(f"logits must be (V, G, {N_LEVELS}), got {lg.shape}")
    if not (0.0 < float(tau) <= 1.0) or not float(tau_drop) > 0.0:
        raise ValueError(f"tau must be in (0, 1] and tau_drop positive, got {tau!r}, {tau_drop!r}")
    e = np.exp(lg - lg.max(axis=2, keepdims=True), dtype=np.float32)
    s = e.sum(axis=2, dtype=np.float32)
    t, td = np.float32(tau), np.float32(tau_drop)
    drop = e[:, :, 3] >= td * s
    two = (e[:, :, 2] + e[:, :, 3]) >= t * s
    one = (e[:, :, 1] + e[:, :, 2] + e[:, :, 3]) >= t * s
    return np.ascontiguousarray(np.where(drop, 3, np.where(two, 2, np.where(one, 1, 0))).astype(np.uint8))


def predicted_sse(levels: Any, sse: Any) -> np.ndarray:
    """(V,) float64: the summed added squared error of each view's levels, from the tool's table (level 0 adds none)."""
    lv = np.asarray(levels, np.int64)
    tab = _sse_table(sse)
    if lv.shape != tab.shape[:2]:
        raise ValueError(f"levels {lv.shape} and sse {tab.shape[:2]} must agree")
    pick = np.take_along_axis(tab, np.maximum(lv - 1, 0)[:, :, None], axis=2)[:, :, 0]
    return np.where(lv > 0, pick, 0).sum(axis=1, dtype=np.float64)


def calibrate(logits: Any, sse: Any, cover: Any, budget: float, *, taus: Sequence[float], tau_drops: Sequence[float],
              floored_target: float, visible_drop_target: float) -> Dict[str, Any]:
    """The thresholds of level_rule, fitted on held-out calibration poses (never the fit rows).
    Step 1, tau_drop: the smallest value of `tau_drops` at which the share of visible group-views the network drops is at
    most `visible_drop_target`; NEVER_DROP when none reaches it (the network then never drops a group).
    Step 2, tau: the smallest value of `taus` at which the share of calibration views whose predicted error (the tool's
    table) is above `budget` is at most `floored_target`; the largest tau when none reaches it (met_target False).
    `budget` is the calibration budget, inside the margin, so the choice is safer than the 40 dB floor itself.
    Returns {"tau", "tau_drop", "met_target", "floored_share", "visible_drop_share", "curve"}."""
    lg = np.asarray(logits, np.float32)
    tab = _sse_table(sse)
    vis = np.asarray(cover) > 0
    if lg.shape[:2] != tab.shape[:2] or vis.shape != tab.shape[:2] or lg.shape[0] == 0:
        raise ValueError(f"logits {lg.shape}, sse {tab.shape} and cover {vis.shape} must share a non-empty (V, G)")
    tau_list = sorted(float(t) for t in taus)
    drop_list = sorted(float(t) for t in tau_drops)
    if not tau_list or not drop_list:
        raise ValueError("taus and tau_drops must not be empty")
    visible_total = int(vis.sum())

    def drop_share(td: float) -> float:
        lv = level_rule(lg, tau_list[-1], td)
        return float(((lv == DROPPED) & vis).sum()) / visible_total if visible_total else 0.0

    tau_drop, share_drop = NEVER_DROP, 0.0
    for td in drop_list:
        share = drop_share(td)
        if share <= float(visible_drop_target):
            tau_drop, share_drop = td, share
            break
    curve: List[Dict[str, float]] = []
    chosen: Any = None
    for t in tau_list:
        lv = level_rule(lg, t, tau_drop)
        floored = float((predicted_sse(lv, tab) > float(budget)).mean())
        curve.append({"tau": t, "floored_share": floored})
        if chosen is None and floored <= float(floored_target):
            chosen = (t, floored)
    met = chosen is not None
    if chosen is None:
        chosen = (tau_list[-1], curve[-1]["floored_share"])
    return {"tau": chosen[0], "tau_drop": tau_drop, "met_target": bool(met), "floored_share": chosen[1],
            "visible_drop_share": share_drop, "curve": curve}


# -- arms, guards and reported figures (idea 124's rules) ----------------------------------------------------------------

def constant_levels(train_levels: Any, views: int) -> np.ndarray:
    """(views, G) uint8: the training mean level of each group, rounded DOWN to the finer level, the same on every view."""
    lab = np.asarray(train_levels, np.float64)
    if lab.ndim != 2 or lab.shape[0] == 0 or int(views) < 1:
        raise ValueError(f"need a non-empty (P, G) label array and at least 1 view, got {lab.shape}, {views}")
    row = np.clip(np.floor(lab.mean(axis=0)), 0, N_LEVELS - 1).astype(np.uint8)
    return np.ascontiguousarray(np.tile(row, (int(views), 1)))


def arm_names(seeds: Sequence[int]) -> List[str]:
    """The arms of the final draw besides full and full_b: the distance rule, the network per seed, the constant map."""
    return ["distance", *[f"learned_seed{int(s)}" for s in seeds], "constant"]


def network_problems(learned: Any, distance: Any, share: float = DEGENERATE_SHARE) -> List[str]:
    """The network-must-decide guard: the reasons the learned levels (V, G) decide nothing; empty when they do."""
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
    """True when every view of an arm is the full mesh (every group at level 0): it makes no level choice."""
    lv = np.asarray(levels)
    if lv.ndim != 2 or lv.shape[0] == 0:
        raise ValueError(f"group levels must be a non-empty (V, G) array, got {lv.shape}")
    return bool((lv == 0).all())


def hole_shares(visible: Any, levels: Any) -> Dict[str, float]:
    """Holes (reported only, never pass / fail): the visible groups an arm drops, pooled and on the worst view."""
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
    lv = np.asarray(levels)
    return [float((lv == k).mean()) for k in range(N_LEVELS)]


def psnr_floor_rows(rows: Sequence[Mapping[str, Any]], arms: Sequence[str], full_arm: str,
                    min_db: float = PSNR_MIN_DB) -> Tuple[List[Dict[str, Any]], int]:
    """Copies of the timed rows in which every listed arm's view below `min_db` (or with a NaN PSNR) takes the full arm's
    median_ns of the same view. Returns (rows, views floored). ValueError when a floored view has no full-arm row."""
    full = {int(r["view"]): float(r["median_ns"]) for r in rows if r["arm"] == full_arm}
    wanted = set(arms)
    out: List[Dict[str, Any]] = []
    count = 0
    for r in rows:
        new = dict(r)
        if r["arm"] in wanted and not (float(r["psnr_db"]) >= float(min_db)):
            view = int(r["view"])
            if view not in full:
                raise ValueError(f"view {view} has no {full_arm!r} row to take the full mesh's time from")
            new["median_ns"] = full[view]
            count += 1
        out.append(new)
    return out, count


def best_case_findings(ratio_vs_distance: Mapping[str, float], floored_share: Mapping[str, float],
                       floored_max: float) -> List[str]:
    """The reasons the best case leaves no room, per tier: the margin labels drawn on the held-out views are not faster
    than the distance rule (ratio >= 1, floored views counted at the whole mesh's time), or more than `floored_max` of
    their views are below the 40 dB floor. Empty when every tier has room. A non-finite ratio is a finding too."""
    out: List[str] = []
    for tier in sorted(ratio_vs_distance):
        r = float(ratio_vs_distance[tier])
        share = float(floored_share[tier])
        if not np.isfinite(r) or r >= 1.0:
            out.append(f"{tier}: the best case is not faster than the distance rule (ratio {r:.4f})")
        if share > float(floored_max):
            out.append(f"{tier}: {100.0 * share:.1f} % of the best case's views are below the 40 dB floor "
                       f"(limit {100.0 * float(floored_max):.0f} %)")
    return out


def unearned(learned_over_constant: float) -> bool:
    """True when the constant map is at least as fast as the network (ratio >= 1): a PASS is then marked unearned."""
    v = float(learned_over_constant)
    return bool(np.isfinite(v) and v >= 1.0)


def percentiles(values: Any) -> Dict[str, float]:
    """p50 / p95 / p99 of the positive finite values; NaN when there is none."""
    v = np.asarray(values, np.float64).reshape(-1)
    v = v[np.isfinite(v) & (v > 0)]
    if v.size == 0:
        return {"p50": float("nan"), "p95": float("nan"), "p99": float("nan"), "count": 0}
    p = np.percentile(v, [50, 95, 99])
    return {"p50": float(p[0]), "p95": float(p[1]), "p99": float(p[2]), "count": int(v.size)}


def mismatch_share(a: Any, b: Any) -> float:
    """The share of group-views where two (V, G) level arrays differ. ValueError on shapes."""
    x, y = np.asarray(a), np.asarray(b)
    if x.shape != y.shape or x.size == 0:
        raise ValueError(f"level arrays must share a non-empty shape, got {x.shape}, {y.shape}")
    return float((x != y).mean())


# -- more training poses (fix 1) -------------------------------------------------------------------------------------------

def extra_directions(count: int, phase: float = 0.0) -> np.ndarray:
    """(count, 3) unit directions on a Fibonacci lattice, turned by `phase` radians about z. Deterministic."""
    n = int(count)
    if n < 1:
        raise ValueError("count must be at least 1")
    i = np.arange(n, dtype=np.float64)
    z = 1.0 - (2.0 * i + 1.0) / n
    r = np.sqrt(np.maximum(1.0 - z * z, 0.0))
    phi = i * (np.pi * (3.0 - np.sqrt(5.0))) + float(phase)
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def extra_poses(positions: Any, rig_centre: Any, train_rows: Any, cap_rows: Any, *, per_shell: int,
                guard_deg: float) -> Dict[str, Any]:
    """More training camera positions for one mesh, never near a held-out view. The shells are the distinct camera
    distances of the given poses. On every shell, `per_shell` lattice directions (a different turn per shell); a
    direction is kept only when (a) the nearest direction among all given poses belongs to a training pose and (b) it is
    at least `guard_deg` degrees from every held-out (cap) direction. Returns {"positions" (M, 3) float64, "radius" (M,),
    "shell" (M,), "kept_share", "min_cap_angle_deg", "shells"}. Deterministic; no random draw."""
    pos = np.asarray(positions, np.float64).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    train = np.asarray(train_rows, np.int64).reshape(-1)
    cap = np.asarray(cap_rows, np.int64).reshape(-1)
    if train.size == 0 or cap.size == 0 or int(per_shell) < 1 or not 0.0 <= float(guard_deg) < 90.0:
        raise ValueError("need training rows, cap rows, per_shell >= 1 and a guard angle in [0, 90)")
    if np.intersect1d(train, cap).size:
        raise ValueError("a pose is both a training row and a cap row")
    used = np.concatenate([train, cap])
    delta = pos[used] - rig
    dist = np.linalg.norm(delta, axis=1)
    if (dist <= 0).any():
        raise ValueError("a pose lies at the rig centre")
    unit = delta / dist[:, None]
    is_cap = np.concatenate([np.zeros(train.size, bool), np.ones(cap.size, bool)])
    shells = np.unique(np.round(dist / dist.max(), 5)) * dist.max()
    cos_guard = np.cos(np.radians(float(guard_deg)))
    out_pos, out_r, out_shell = [], [], []
    tried = 0
    min_cap_cos = -1.0
    for k, radius in enumerate(shells):
        dirs = extra_directions(int(per_shell), phase=0.5 * k)
        tried += dirs.shape[0]
        cosines = dirs @ unit.T                               # (per_shell, poses)
        nearest_is_cap = is_cap[np.argmax(cosines, axis=1)]
        cap_cos = cosines[:, is_cap].max(axis=1)
        keep = (~nearest_is_cap) & (cap_cos <= cos_guard)
        if keep.any():
            min_cap_cos = max(min_cap_cos, float(cap_cos[keep].max()))
        out_pos.append(rig[None, :] + dirs[keep] * float(radius))
        out_r.append(np.full(int(keep.sum()), float(radius)))
        out_shell.append(np.full(int(keep.sum()), k, np.int64))
    positions_out = np.concatenate(out_pos) if out_pos else np.zeros((0, 3))
    return {"positions": positions_out, "radius": np.concatenate(out_r), "shell": np.concatenate(out_shell),
            "kept_share": float(positions_out.shape[0]) / tried if tried else 0.0,
            "min_cap_angle_deg": float(np.degrees(np.arccos(np.clip(min_cap_cos, -1.0, 1.0)))),
            "shells": [float(s) for s in shells]}


def poses_csv_text(positions: Any, target: Any, fovy: float, comment: str) -> str:
    """The text of a poses.csv the engine's ReadPosesCsv accepts: one row per camera position looking at `target`, up
    (0, 1, 0) as the measured poses, the given field of view."""
    pos = np.asarray(positions, np.float64).reshape(-1, 3)
    tgt = np.asarray(target, np.float64).reshape(3)
    lines = [f"# {comment}", "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"]
    for i, p in enumerate(pos):
        d = p - tgt
        radius = float(np.linalg.norm(d))
        azimuth = float(np.degrees(np.arctan2(d[2], d[0])) % 360.0)
        elevation = float(np.degrees(np.arcsin(np.clip(d[1] / radius, -1.0, 1.0)))) if radius > 0 else 0.0
        lines.append(",".join([str(i), *(f"{float(x):.9g}" for x in (*p, *tgt, 0.0, 1.0, 0.0, float(fovy), azimuth,
                                                                   elevation, radius))]))
    return "\n".join(lines) + "\n"


def split_poses(n_rows: int, seed: int, val_fraction: float, cal_fraction: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(fit, held, calibration) rows, each sorted: from one permutation of np.random.default_rng(seed), the first
    max(1, round(val x n)) rows stop the training early, the next max(1, round(cal x n)) calibrate the thresholds, the
    rest are fitted. The three sets are disjoint. ValueError when fewer than 2 rows are left to fit."""
    n = int(n_rows)
    k_val = max(1, int(round(float(val_fraction) * n)))
    k_cal = max(1, int(round(float(cal_fraction) * n)))
    if n - k_val - k_cal < 2:
        raise ValueError(f"{n} rows leave fewer than 2 to fit after {k_val} held and {k_cal} calibration rows")
    perm = np.random.default_rng(int(seed)).permutation(n)
    held = np.sort(perm[:k_val]).astype(np.int64)
    cal = np.sort(perm[k_val:k_val + k_cal]).astype(np.int64)
    fit = np.sort(perm[k_val + k_cal:]).astype(np.int64)
    return fit, held, cal


# -- the level network: GPU training, GPU build-time inference, the tool's weight file --------------------------------

def class_weights(levels: Any) -> np.ndarray:
    """(4,) inverse-frequency class weights of the labels, clipped to [1, CLASS_WEIGHT_MAX]."""
    lab = np.asarray(levels, np.int64).reshape(-1)
    if lab.size == 0 or lab.min() < 0 or lab.max() >= N_LEVELS:
        raise ValueError(f"the labels must be a non-empty set of levels 0..{N_LEVELS - 1}")
    counts = np.bincount(lab, minlength=N_LEVELS).astype(np.float64)
    w = np.where(counts > 0, counts.max() / np.maximum(counts, 1.0), CLASS_WEIGHT_MAX)
    return np.clip(w, 1.0, CLASS_WEIGHT_MAX)


def train_level_net(features: Any, levels: Any, fit: Any, held: Any, *, seed: int, cfg: Mapping[str, Any]) -> Dict[str, Any]:
    """Trains the level network on the GPU (gpu_train.resolve_device: CUDA, or a loud error; CPU only with
    NOSP_ALLOW_CPU_TRAIN=1). features (P, 5) float32, levels (P, G) uint8. Full-batch Adam on the `fit` rows,
    cross-entropy over the 4 levels of every group weighted by class_weights; the held-out loss is read every
    cfg["eval_every"] steps and the best state is kept; stops after cfg["patience"] steps without improvement.
    cfg keys: hidden, learning_rate, max_steps, patience, eval_every. Returns {"layers": [(W, b), ...] float32 numpy,
    and the record: first_loss, final_loss, val_loss, best_step, steps_run, parameters, fit_rows, held_rows, seconds,
    device, device_name, torch_build, class_weights, network_rows}."""
    import gpu_train as GT  # type: ignore
    import torch
    from torch.nn import functional as F

    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(levels, np.uint8)
    fit_rows = np.asarray(fit, np.int64)
    held_rows = np.asarray(held, np.int64)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0]:
        raise ValueError(f"features {x_np.shape} must be (P, {N_FEATURES}) and levels {y_np.shape} (P, G)")
    if fit_rows.size < 2 or held_rows.size < 1 or y_np.max() >= N_LEVELS:
        raise ValueError("need at least 2 fit rows, 1 held row and labels 0..3")
    n_groups = int(y_np.shape[1])
    weights = class_weights(y_np[fit_rows])
    rec = GT.resolve_device()
    device = torch.device(rec["device"])
    eval_every = max(1, int(cfg["eval_every"]))
    with GT.numeric_mode(rec["device"]):
        GT.train_seed_everything(int(seed))
        net = GT.build_mlp(N_FEATURES, [int(w) for w in cfg["hidden"]], n_groups * N_LEVELS).to(device)
        weight_t = torch.tensor(weights, dtype=torch.float32, device=device)
        x_fit = torch.from_numpy(x_np[fit_rows]).to(device)
        y_fit = torch.from_numpy(y_np[fit_rows].astype(np.int64)).to(device).reshape(-1)
        x_held = torch.from_numpy(x_np[held_rows]).to(device)
        y_held = torch.from_numpy(y_np[held_rows].astype(np.int64)).to(device).reshape(-1)

        def loss_of(x_batch, y_flat):  # type: ignore[no-untyped-def]
            return F.cross_entropy(net(x_batch).reshape(-1, N_LEVELS), y_flat, weight=weight_t)

        optimizer = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
        t0 = GT.synced_clock(rec["device"])
        best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        best_loss, best_step, first_loss, last_loss, steps_run = float("inf"), 0, float("nan"), float("nan"), 0
        for step in range(1, int(cfg["max_steps"]) + 1):
            net.train()
            loss = loss_of(x_fit, y_fit)
            optimizer.zero_grad(set_to_none=True)
            loss.backward()
            optimizer.step()
            steps_run = step
            if step == 1:
                first_loss = float(loss.item())
            if step % eval_every == 0 or step == int(cfg["max_steps"]):
                net.eval()
                with torch.no_grad():
                    val = float(loss_of(x_held, y_held).item())
                last_loss = float(loss.item())
                if val < best_loss:
                    best_loss, best_step = val, step
                    best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
                elif step - best_step >= int(cfg["patience"]):
                    break
        seconds = GT.synced_clock(rec["device"]) - t0
        net.load_state_dict(best_state)
        linears = [m for m in net if hasattr(m, "weight")]
        layers = [(m.weight.detach().cpu().numpy().astype(np.float32), m.bias.detach().cpu().numpy().astype(np.float32))
                  for m in linears]
    return {"layers": layers, "first_loss": first_loss, "final_loss": last_loss, "val_loss": float(best_loss),
            "best_step": int(best_step), "steps_run": int(steps_run),
            "parameters": int(sum(w.size + b.size for w, b in layers)), "fit_rows": int(fit_rows.size),
            "held_rows": int(held_rows.size), "seconds": float(seconds), "device": rec["device"],
            "device_name": rec["device_name"], "torch_build": rec["torch_build"], "cpu_fallback": bool(rec["cpu_fallback"]),
            "class_weights": [float(w) for w in weights],
            "network_rows": int(fit_rows.size) * int(steps_run)}


def predict_logits(layers: Sequence[Tuple[np.ndarray, np.ndarray]], features: Any, *, batch: int = 4096) -> Dict[str, Any]:
    """Build-time inference on the GPU in large batches: {"logits" (V, G, 4) float32, "seconds", "device",
    "device_name", "network_rows"}. The device comes from gpu_train.resolve_device (CUDA, or a loud error)."""
    import gpu_train as GT  # type: ignore
    import torch

    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    rec = GT.resolve_device()
    device = torch.device(rec["device"])
    out: List[np.ndarray] = []
    with GT.numeric_mode(rec["device"]), torch.no_grad():
        tensors = [(torch.from_numpy(np.asarray(w, np.float32)).to(device), torch.from_numpy(np.asarray(b, np.float32)).to(device))
                   for w, b in layers]
        t0 = GT.synced_clock(rec["device"])
        for start in range(0, x.shape[0], int(batch)):
            h = torch.from_numpy(x[start:start + int(batch)]).to(device)
            for k, (w, b) in enumerate(tensors):
                h = torch.addmm(b, h, w.t())
                if k + 1 < len(tensors):
                    h = torch.relu(h)
            out.append(h.cpu().numpy())
        seconds = GT.synced_clock(rec["device"]) - t0
    logits = np.concatenate(out).reshape(x.shape[0], -1, N_LEVELS)
    return {"logits": logits, "seconds": float(seconds), "device": rec["device"], "device_name": rec["device_name"],
            "network_rows": int(x.shape[0])}


def predict_logits_cpu(layers: Sequence[Tuple[np.ndarray, np.ndarray]], features: Any) -> np.ndarray:
    """(V, G, 4) float32 logits by plain numpy: the CPU path the GPU answers are checked against on a sample. Cheap, not
    live, used on the CPU only."""
    h = np.asarray(features, np.float32)
    for k, (w, b) in enumerate(layers):
        h = h @ np.asarray(w, np.float32).T + np.asarray(b, np.float32)
        if k + 1 < len(layers):
            h = np.maximum(h, 0.0)
    return h.reshape(h.shape[0], -1, N_LEVELS).astype(np.float32)


def pack_weights(layers: Sequence[Tuple[np.ndarray, np.ndarray]]) -> bytes:
    """The tool's weight file (x154_net.hpp): uint32 L, L pairs uint32 (in, out), then per layer W (out x in, row-major)
    and b (out), float32 little-endian. ValueError when the sizes do not chain from the 5 features or end in 4 x G."""
    if not 2 <= len(layers) <= 16:
        raise ValueError(f"the network must have 2 to 16 layers, got {len(layers)}")
    head = [struct.pack("<I", len(layers))]
    body: List[bytes] = []
    prev = N_FEATURES
    for w, b in layers:
        w32 = np.ascontiguousarray(w, "<f4")
        b32 = np.ascontiguousarray(b, "<f4")
        if w32.ndim != 2 or w32.shape[1] != prev or b32.shape != (w32.shape[0],):
            raise ValueError(f"a layer of shape {w32.shape} / {b32.shape} does not chain from {prev} inputs")
        if not (np.isfinite(w32).all() and np.isfinite(b32).all()):
            raise ValueError("a weight is not finite")
        head.append(struct.pack("<II", w32.shape[1], w32.shape[0]))
        body += [w32.tobytes(), b32.tobytes()]
        prev = int(w32.shape[0])
    if prev % N_LEVELS != 0:
        raise ValueError("the last layer's out is not 4 x groups")
    return b"".join(head + body)


def unpack_weights(data: bytes) -> List[Tuple[np.ndarray, np.ndarray]]:
    """The inverse of pack_weights. ValueError on a size mismatch."""
    (count,) = struct.unpack_from("<I", data, 0)
    if not 2 <= count <= 16:
        raise ValueError(f"layer count {count} is not 2 to 16")
    sizes = [struct.unpack_from("<II", data, 4 + 8 * k) for k in range(count)]
    at = 4 + 8 * count
    layers: List[Tuple[np.ndarray, np.ndarray]] = []
    for n_in, n_out in sizes:
        need = 4 * (n_in * n_out + n_out)
        if at + need > len(data):
            raise ValueError("the weight file is cut short")
        w = np.frombuffer(data, "<f4", n_in * n_out, at).reshape(n_out, n_in).copy()
        b = np.frombuffer(data, "<f4", n_out, at + 4 * n_in * n_out).copy()
        layers.append((w, b))
        at += need
    if at != len(data):
        raise ValueError("the weight file has bytes after its last layer")
    return layers


# -- the estimate (network rows and seconds per stage) ------------------------------------------------------------------

def network_rows(*, fit_poses: int, steps: int, calib_poses: int, cap_views: int, meshes: int, seeds: int, draws: int,
                 rounds: int) -> Dict[str, int]:
    """Network rows (one row = one camera position through the network) per stage, summed over meshes and seeds.
    train: fit poses x steps (an upper bound: early stopping may end sooner); calibrate: calibration poses + cap views;
    draw: cap views x frames per query x timed and warm-up rounds x 2 (the network arm and its decision-only unit), all
    on the GPU by the tool's compute passes."""
    per = int(meshes) * int(seeds)
    return {"train": int(fit_poses) * int(steps) * per, "calibrate": (int(calib_poses) + int(cap_views)) * per,
            "draw": int(cap_views) * int(draws) * int(rounds) * 2 * per}


def scale_seconds(seconds_ref: float, work_ref: float, work: float) -> float:
    """seconds_ref x work / work_ref: a stage's time scaled from a measured run by its amount of work. NaN when the
    reference has no work or no time (nothing was measured)."""
    if not (np.isfinite(seconds_ref) and np.isfinite(work_ref)) or work_ref <= 0 or seconds_ref <= 0:
        return float("nan")
    return float(seconds_ref) * float(work) / float(work_ref)


NO_QUICK_RUN = ("NO COMPLETED QUICK RUN to scale the full estimate from: no full-run seconds are printed. "
                "Run run_all.bat --quick first (it times one real tier mesh and records its stage seconds).")


def quick_basis(stages: Mapping[str, Any], names: Sequence[str]) -> Tuple[Dict[str, Dict[str, float]], Dict[str, float]]:
    """(work, seconds) of a finished quick run for the named estimated stages, from its state.json stages. Each stage must
    have recorded its seconds (finite, not negative) and the estimate stage its work. The train work is the rows its
    training really ran when it recorded them. ValueError when the quick run has not got them: no full-run estimate."""
    missing = [n for n in names if "seconds" not in stages.get(n, {})]
    recorded = stages.get("estimate", {}).get("outputs", {}).get("estimate_work")
    if missing or not recorded or any(n not in recorded for n in names):
        raise ValueError(f"the quick run lacks the stages {missing or ['estimate (work)']}")
    work = {n: dict(recorded[n]) for n in names}
    rows = stages.get("train", {}).get("outputs", {}).get("train_network_rows")
    if rows:
        work["train"]["work"] = float(rows)
    seconds = {n: float(stages[n]["seconds"]) for n in names}
    if any((not np.isfinite(v)) or v < 0 for v in seconds.values()):
        raise ValueError("the quick run recorded a stage with no valid seconds")
    return work, seconds


def planning_rows(work: Mapping[str, Mapping[str, float]], seconds: Mapping[str, float],
                  devices: Mapping[str, str]) -> List[Dict[str, Any]]:
    """Rows for the printed plan of a quick run: planned seconds (the quick sizes x the config's planning rates)."""
    return [{"stage": n, "network_rows": float(work[n]["network_rows"]), "device": devices.get(n, "n/a"),
             "seconds": float(seconds[n]), "basis": "planned from the quick sizes (planning rates; not measured yet)"}
            for n in seconds]


def training_problems(models: Sequence[Mapping[str, Any]], min_steps: int) -> List[str]:
    """Why a trained network is not trained: still at its initial weights (no improving step) or stopped too early."""
    out: List[str] = []
    for m in models:
        if int(m["best_step"]) <= 0:
            out.append(f"seed {m['seed']}: the network is still at its initial weights (no improving step)")
        if int(m["steps_run"]) < min_steps:
            out.append(f"seed {m['seed']}: {m['steps_run']} optimiser steps, fewer than {min_steps}")
    return out


def clock() -> float:
    return time.perf_counter()
