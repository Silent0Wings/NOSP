"""
Idea 159 (a level of detail per mesh part, answered from a TABLE built ahead of time): the pure rules of the flow.
Numpy only. Plan: .ignore/implementation/plan_part_lod_table.md.

No network runs anywhere in this idea. The labels are fitted by the tool's error table (exact, on the GPU) and the table
is merged from them on the CPU. At run time the camera's row is looked up on the CPU (x159_table.hpp, timed) and the
row's levels go to the GPU as one word offset.

Parent: idea 154 (its margin labels, its distance rule and its gate form). Copied by AST from playground/154_part_lod_margin_gpu/scripts/margin_core.py
(the pure helpers only, the network parts left out): image_budget, labels_margin, group_distances, distance_levels,
fit_distance_rule, hole_shares, level_shares, psnr_floor_rows, best_case_findings, percentiles, mismatch_share,
extra_directions, scale_seconds, poses_csv_text, clock.

    GATE, DECLARED, GATE_SPEC       the gate sentence as DECLARED by the owner 2026-11-18 (item 138), its status line and its GateSpec
    TABLE_DIRECTIONS, TABLE_BANDS, TABLE_ROWS, TOP_CAP_Y   the table's shape and the top cap of the held-out views
    row_of_poses                    the table row of camera positions (the tool's CPU lookup, in numpy)
    band_edges                      the two distance edges of the bands, from the label poses
    seed_phase                      the label-pose seed: a turn of the sphere lattice, from the seed number
    sphere_label_poses              label poses over the whole sphere (top cap included), away from every held-out view
    merge_table                     per row the finest level of its label poses; the never-drop rule; empty rows filled
    index_text                      the index file the tool reads (x159_table.hpp, ParseIndex)
    frame_ns, sum_ns                the frame cost of a view (winner 145's rule, plus the lookup) and the sum (idea 147)
    quick_basis, planning_rows, NO_QUICK_RUN   the estimate of a full run from a completed quick run only
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

DROPPED = 3
LEVEL_KEPT = (1.0, 0.5, 0.2, 0.0)  # 0 full, 1 about 50 %, 2 about 20 % of the group's triangles, 3 not drawn
N_LEVELS = 4
PSNR_MIN_DB = 40.0                 # the gate's image floor (a view under it is charged the whole mesh's time)
MARGIN_DB = (43.0, 46.0)           # the labels are fitted inside this margin (idea 154, owner item 121)
TABLE_DIRECTIONS = 36              # the directions of the key (unit vectors from the rig centre, a fixed Fibonacci set)
TABLE_BANDS = 3                    # distance bands from two edges
TABLE_ROWS = TABLE_DIRECTIONS * TABLE_BANDS
NEVER_DROP_CAP = 2                 # a part any label pose sees is never level 3 (at most level 2 in every row)
TOP_CAP_Y = 0.72                   # held-out views sit at direction height y above 0.723 (pre-check, plan section 2.3)
UNITS_EXPECTED = 3
FLOOR_SHARE_MAX = 0.10             # the 40 dB floor holds on a tier when at most this share of its table views is under 40 dB

NOTE = ("DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): gate against the distance rule only, "
        "40 dB floor, whole mesh reported only")

GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out cap views "
        "at all of idea 95's distance shells, taking each mesh's worst of 3 seeds (the seed sets the phase of the label poses; "
        "there is no network): the median over the tier's meshes of the pooled sum over views of the frame time of the "
        "part-level table (per view the GPU time of the draw, or the CPU time of the draw without the lookup when that is "
        "longer, plus the CPU lookup of the camera's row; the row's levels drawn by one select pass and one indirect "
        "multi-draw) / that of the per-group distance rule drawn the same way on the GPU (level by the camera's distance to "
        "the group's centre, no lookup) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 "
        "resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, and the 40 dB picture-quality floor "
        "holds: at most 10 % of the tier's table views fall under 40 dB PSNR against the full-detail render (such a view "
        "counts at the whole mesh's time in the frame time above); the plain whole mesh is reported only, never gated. "
        + NOTE + ".")
DECLARED = NOTE

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_distance", "<", 1.0), Criterion("ci_upper_vs_distance", "<", 1.0),
              Criterion("floor_share", "<=", FLOOR_SHARE_MAX)),
    quantifier_phrase="for every size tier of idea 95",
    min_units=UNITS_EXPECTED,
    model_scored=False,
    baseline="the per-group distance rule drawn the same way on the GPU (no lookup); the whole mesh is reported only",
    notes="a table lookup and a select pass, not a trained model's prediction: model_scored stays False; one row per size "
          "tier: the median over the tier's meshes of each mesh's worst-seed pooled ratio (table frame time) / (distance "
          "rule frame time), with a percentile CI from resampling the shared cap direction ids jointly across the tier's "
          "meshes (idea 56's draws, 10000, seed 20261109); the 40 dB floor is a hard condition: the share of the tier's "
          "table views under 40 dB (worst seed) at most FLOOR_SHARE_MAX; the tier's pooled A/A control (full_b / full) is "
          "read first; the whole mesh ratio, the lowest PSNR, holes and the table's coverage are reported only")


def tier_row(unit: str, vs_distance: float, ci_upper: float, floor_share: float, floor_min_db: float,
             vs_full: float) -> Dict[str, Any]:
    """One gate row per tier. The first three values are gated (GATE_SPEC); the lowest PSNR and the whole mesh ratio
    are reported beside them and never decide."""
    return {"unit": str(unit), "median_ratio_vs_distance": float(vs_distance), "ci_upper_vs_distance": float(ci_upper),
            "floor_share": float(floor_share), "floor_min_psnr_db": float(floor_min_db),
            "median_ratio_vs_full": float(vs_full)}


# -- copied from idea 154 (margin_core.py, pure helpers) ------------------------------------------------

def image_budget(psnr_db: float, width: int, height: int) -> float:
    """The summed squared error over the RGB values of every pixel that gives exactly `psnr_db`:
    3 * W * H * 255^2 / 10^(psnr / 10). ValueError for a bad PSNR or size."""
    if not np.isfinite(psnr_db) or psnr_db < 0 or int(width) < 1 or int(height) < 1:
        raise ValueError(f"need a finite PSNR >= 0 and a size of at least 1, got {psnr_db!r}, {width!r}x{height!r}")
    return float(3 * int(width) * int(height) * 255.0 ** 2 / 10.0 ** (float(psnr_db) / 10.0))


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


def scale_seconds(seconds_ref: float, work_ref: float, work: float) -> float:
    """seconds_ref x work / work_ref: a stage's time scaled from a measured run by its amount of work. NaN when the
    reference has no work or no time (nothing was measured)."""
    if not (np.isfinite(seconds_ref) and np.isfinite(work_ref)) or work_ref <= 0 or seconds_ref <= 0:
        return float("nan")
    return float(seconds_ref) * float(work) / float(work_ref)


def clock() -> float:
    return time.perf_counter()


# -- the table (idea 159) ---------------------------------------------------------------------------------------------

NO_QUICK_RUN = ("NO COMPLETED QUICK RUN to scale the full estimate from: no full-run seconds are printed. "
                "Run run_all.bat --quick first (it times one real tier mesh and records its stage seconds).")


def fibonacci_directions() -> np.ndarray:
    """(TABLE_DIRECTIONS, 3) unit directions of the table's key: a fixed Fibonacci lattice over the whole sphere."""
    return extra_directions(TABLE_DIRECTIONS, phase=0.0)


def row_of_poses(cameras: Any, rig: Any, dirs: Any, e1: float, e2: float) -> np.ndarray:
    """The table row of each camera (the same arithmetic as the tool's LookupRow): the nearest direction from the rig
    centre (largest dot product, the first on a tie), times the band of the distance (0: d <= e1, 1: d <= e2, 2: above).
    A camera at the rig centre takes direction 0 and band 0. (P,) int64."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    centre = np.asarray(rig, np.float64).reshape(3)
    unit_dirs = np.asarray(dirs, np.float64).reshape(-1, 3)
    v = cam - centre
    d = np.linalg.norm(v, axis=1)
    u = np.where(d[:, None] > 0.0, v / np.where(d > 0.0, d, 1.0)[:, None], 0.0)
    best = np.argmax(u @ unit_dirs.T, axis=1).astype(np.int64)
    band = np.where(d > float(e2), 2, np.where(d > float(e1), 1, 0)).astype(np.int64)
    return best * TABLE_BANDS + band


def band_edges(distances: Any) -> Tuple[float, float]:
    """The two distance edges of the bands: the one-third and two-third quantiles of the label poses' distances to the rig
    centre. ValueError when there are no distances or an edge is not positive."""
    d = np.asarray(distances, np.float64).reshape(-1)
    if d.size == 0 or not np.isfinite(d).all():
        raise ValueError("band edges need finite label-pose distances")
    e1, e2 = (float(v) for v in np.quantile(d, [1.0 / 3.0, 2.0 / 3.0]))
    if not e1 > 0.0:
        raise ValueError(f"the first band edge is {e1}; it must be positive")
    return e1, e2


def seed_phase(seed: Any) -> float:
    """The label-pose seed as a phase: a turn (radians) of the sphere lattice. Deterministic; no random draw."""
    frac = (float(seed) * 0.6180339887498949) % 1.0
    return 2.0 * np.pi * frac


def sphere_label_poses(rig: Any, cap_positions: Any, all_positions: Any, *, per_shell: int, guard_deg: float,
                       phase: float) -> Dict[str, Any]:
    """Label poses over the WHOLE sphere, the top cap included, for one mesh and one seed. The shells are the distinct
    camera distances of the given poses (train and held-out, as idea 154's). On every shell `per_shell` lattice directions
    (turned by the seed's phase and a little more per shell); a direction is kept only when it is at least `guard_deg`
    degrees from EVERY held-out (cap) direction, so the held-out views stay unseen. Returns {"positions" (M, 3), "shell"
    (M,), "shells", "kept_share", "min_cap_angle_deg", "top_cap_share" (share of the kept poses with y above TOP_CAP_Y)}.
    Deterministic; no random draw."""
    rig_c = np.asarray(rig, np.float64).reshape(3)
    cap = np.asarray(cap_positions, np.float64).reshape(-1, 3)
    allp = np.asarray(all_positions, np.float64).reshape(-1, 3)
    if cap.shape[0] == 0 or allp.shape[0] == 0 or int(per_shell) < 1 or not 0.0 <= float(guard_deg) < 90.0:
        raise ValueError("need held-out and given poses, per_shell >= 1 and a guard angle in [0, 90)")
    dist_all = np.linalg.norm(allp - rig_c, axis=1)
    if (dist_all <= 0).any():
        raise ValueError("a pose lies at the rig centre")
    dmax = float(dist_all.max())
    shells = np.unique(np.round(dist_all / dmax, 5)) * dmax
    cap_dist = np.linalg.norm(cap - rig_c, axis=1)
    if (cap_dist <= 0).any():
        raise ValueError("a held-out pose lies at the rig centre")
    cap_unit = (cap - rig_c) / cap_dist[:, None]
    cos_guard = np.cos(np.radians(float(guard_deg)))
    out_pos, out_shell = [], []
    tried = 0
    min_cap_cos = -1.0
    for k, radius in enumerate(shells):
        dirs = extra_directions(int(per_shell), phase=float(phase) + 0.5 * k)
        tried += dirs.shape[0]
        cap_cos = (dirs @ cap_unit.T).max(axis=1)
        keep = cap_cos <= cos_guard
        if keep.any():
            min_cap_cos = max(min_cap_cos, float(cap_cos[keep].max()))
        out_pos.append(rig_c[None, :] + dirs[keep] * float(radius))
        out_shell.append(np.full(int(keep.sum()), k, np.int64))
    positions = np.concatenate(out_pos) if out_pos else np.zeros((0, 3))
    top = (positions - rig_c)[:, 1] / np.maximum(np.linalg.norm(positions - rig_c, axis=1), 1e-12) > TOP_CAP_Y \
        if positions.shape[0] else np.zeros(0, bool)
    return {"positions": positions, "shell": np.concatenate(out_shell) if out_shell else np.zeros(0, np.int64),
            "shells": [float(s) for s in shells],
            "kept_share": float(positions.shape[0]) / tried if tried else 0.0,
            "min_cap_angle_deg": float(np.degrees(np.arccos(np.clip(min_cap_cos, -1.0, 1.0)))),
            "top_cap_share": float(top.mean()) if top.size else 0.0}


def merge_table(levels: Any, cameras: Any, rig: Any, dirs: Any, e1: float, e2: float, visible: Any) -> Dict[str, Any]:
    """The table from the label poses of one seed.
    levels   (P, G) uint8 label levels of the label poses (labels_margin's output, 0..3)
    cameras  (P, 3) camera positions of those poses
    visible  (G,) bool: the group is visible (cover > 0) in at least one label pose
    Per row: the FINEST level any of its label poses asks for (min over the row's poses). Then the never-drop rule: a
    visible group is at most NEVER_DROP_CAP in every row. A row no label pose falls in takes the nearest filled row
    (direction first, then band; counted). Returns {"table" (TABLE_ROWS, G) uint8, "poses_per_row", "filled", "empty_rows",
    "fallback_from" (per empty row: the filled row it copies), "never_drop_changed" (cells, the rows before the rule) ...}.
    ValueError when a visible group is dropped in the output (the rule must hold)."""
    lv = np.asarray(levels, np.uint8)
    if lv.ndim != 2 or lv.shape[0] == 0:
        raise ValueError(f"levels must be (P, G) with P >= 1, got {lv.shape}")
    if lv.max() > DROPPED:
        raise ValueError("a label level is above 3")
    vis = np.asarray(visible, bool).reshape(-1)
    if vis.size != lv.shape[1]:
        raise ValueError(f"visible has {vis.size} groups, the levels {lv.shape[1]}")
    rows_of = row_of_poses(cameras, rig, dirs, e1, e2)
    per_row = np.bincount(rows_of, minlength=TABLE_ROWS).astype(np.int64)
    filled = per_row > 0
    table = np.full((TABLE_ROWS, lv.shape[1]), DROPPED, np.uint8)
    for r in np.nonzero(filled)[0]:
        table[r] = lv[rows_of == r].min(axis=0)
    before = table.copy()
    capped = np.where(vis[None, :], np.minimum(table, NEVER_DROP_CAP), table).astype(np.uint8)
    never_changed = int(((before == DROPPED) & vis[None, :] & filled[:, None]).sum())
    table = capped
    fallback_from: Dict[int, int] = {}
    if not filled.any():
        raise ValueError("no label pose falls in any row")
    centres = np.asarray(dirs, np.float64).reshape(-1, 3)
    for r in np.nonzero(~filled)[0]:
        best, best_cost = -1, np.inf
        for s in np.nonzero(filled)[0]:
            cost = (1.0 - float(centres[r // TABLE_BANDS] @ centres[s // TABLE_BANDS])) + \
                0.5 * abs((r % TABLE_BANDS) - (s % TABLE_BANDS))
            if cost < best_cost:
                best, best_cost = int(s), cost
        table[r] = table[best]
        fallback_from[int(r)] = best
    if (table[:, vis] == DROPPED).any():
        raise ValueError("the table drops a visible group")
    return {"table": table, "poses_per_row": per_row, "filled": int(filled.sum()),
            "empty_rows": int((~filled).sum()), "fallback_from": fallback_from,
            "never_drop_changed": never_changed, "visible_groups": int(vis.sum())}


def full_mesh_arm(levels: Any) -> bool:
    """True when every view of an arm is the full mesh (every group at level 0): it makes no level choice (idea 154's)."""
    lv = np.asarray(levels)
    if lv.ndim != 2 or lv.shape[0] == 0:
        raise ValueError(f"group levels must be a non-empty (V, G) array, got {lv.shape}")
    return bool((lv == 0).all())


def index_text(dirs: Any, e1: float, e2: float, rows: int, groups: int) -> str:
    """The index the tool reads (x159_table.hpp, ParseIndex): one header per line, the directions, the edges."""
    d = np.asarray(dirs, np.float64).reshape(-1, 3)
    if d.shape[0] != TABLE_DIRECTIONS or int(rows) != TABLE_ROWS:
        raise ValueError(f"the index needs {TABLE_DIRECTIONS} directions and {TABLE_ROWS} rows")
    lines = ["table_index v1", f"rows {int(rows)}", f"groups {int(groups)}", f"dirs {TABLE_DIRECTIONS}"]
    lines += [f"{x:.12g} {y:.12g} {z:.12g}" for x, y, z in d]
    lines.append(f"edges {float(e1):.12g} {float(e2):.12g}")
    return "\n".join(lines) + "\n"


def frame_ns(median_ns: Any, cpu_ns: Any, lookup_raw_ns: Any, lookup_ns: Any) -> np.ndarray:
    """Per view and draw, winner 145's rule: max(GPU time, CPU time without the lookup) + the lookup (corrected for one
    clock pair). Rule and whole-mesh arms carry lookup 0. float64, ValueError on a shape mismatch or a negative input."""
    med = np.asarray(median_ns, np.float64)
    cpu = np.asarray(cpu_ns, np.float64)
    raw = np.asarray(lookup_raw_ns, np.float64)
    corr = np.asarray(lookup_ns, np.float64)
    if not (med.shape == cpu.shape == raw.shape == corr.shape):
        raise ValueError("frame_ns: the four inputs differ in shape")
    if (med < 0).any() or (cpu < 0).any() or (corr < 0).any():
        raise ValueError("frame_ns: a time is negative")
    cpu_without = np.maximum(cpu - raw, 0.0)
    return np.maximum(med, cpu_without) + corr


def sum_ns(median_ns: Any, cpu_ns: Any, lookup_raw_ns: Any, lookup_ns: Any) -> np.ndarray:
    """Per view and draw, the sum of the parts: GPU + CPU without the lookup + the lookup (reported, not gated)."""
    med = np.asarray(median_ns, np.float64)
    cpu_without = np.maximum(np.asarray(cpu_ns, np.float64) - np.asarray(lookup_raw_ns, np.float64), 0.0)
    return med + cpu_without + np.asarray(lookup_ns, np.float64)


def quick_basis(stages: Mapping[str, Any], names: Sequence[str]) -> Tuple[Dict[str, Dict[str, float]], Dict[str, float]]:
    """(work, seconds) of a finished quick run for the named estimated stages, from its state.json stages. ValueError when
    the quick run has not recorded them (then no full-run estimate is printed)."""
    missing = [n for n in names if "seconds" not in stages.get(n, {})]
    recorded = stages.get("estimate", {}).get("outputs", {}).get("estimate_work")
    if missing or not recorded or any(n not in recorded for n in names):
        raise ValueError(f"the quick run lacks the stages {missing or ['estimate (work)']}")
    # the estimate stage saves each stage's work as a plain number; the return value keeps the {"work": x} shape
    work = {n: {"work": float(recorded[n]["work"] if isinstance(recorded[n], Mapping) else recorded[n])} for n in names}
    seconds = {n: float(stages[n]["seconds"]) for n in names}
    if any((not np.isfinite(v)) or v < 0 for v in seconds.values()):
        raise ValueError("the quick run recorded a stage with no valid seconds")
    return work, seconds


def planning_rows(work: Mapping[str, Mapping[str, float]], seconds: Mapping[str, float]) -> List[Dict[str, Any]]:
    """Rows for the printed plan of a quick run: planned seconds (the quick sizes x the config's planning rates)."""
    return [{"stage": n, "work": float(work[n]["work"]), "seconds": float(seconds[n]),
             "basis": "planned from the quick sizes (planning rates; not measured yet)"} for n in seconds]
