"""Idea 197, step 1 (the count): the pure numpy rules. Untimed. No network is trained here.

Plan: .ignore/implementation/plan_197_curved_surface_traversal_cutoff.md.

What lives here (numpy only; the flow in run_flow.py reads the files and calls these):
  * the camera basis and the tile rectangles of the tool's ray grid (the same convention as the C++ tool);
  * the projected test of each cell against each tile (which tiles a kept cell touches);
  * the per-tile depth limit of the cutoff arm (fixed before any run, see README and configs/count.json):
        limit(tile) = max over the kept cells touching the tile of ( |centroid - eye| + r * (1 + margin) )
    The distance from the eye to any point of a cell is at most |centroid - eye| + r, and a ray parameter is that
    distance along the unit ray, so the limit bounds every hit on a kept cell that the tile's rays can reach;
  * the oracle limit of a tile (the farthest hit depth of the tile, plus a tiny epsilon);
  * visible cells wrongly skipped under a limit;
  * the fold of the tool's CSV into per-view totals, the weighted tests, and the stop rule.

Conventions shared with nosp_x197_count.cpp:
  * ray k of a pixel: origin at the eye, unit direction; f = normalize(target - eye), r = normalize(cross(f, up)),
    u = cross(r, f); pixel (px, py) has centre ndc x = (px + 0.5) / N * 2 - 1 and ndc y = 1 - (py + 0.5) / N * 2 (row 0 top);
  * the vertical fov is min(fovy * S, 120) degrees, the image is square, N = res;
  * a tile (tx, ty) covers pixels [tx * N / T, (tx + 1) * N / T) by [ty * N / T, (ty + 1) * N / T);
  * the limit is a ray parameter (distance from the eye along the unit direction).
"""
from __future__ import annotations

import csv
import math
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

WEIGHT_BOX = 1.0          # weighted tests = 1.0 x box tests + 1.2 x triangle tests (the stop rule, declared)
WEIGHT_TRI = 1.2
STOP_THRESHOLD_PCT = 5.0  # saves at least 5 % of weighted tests
STOP_MESHES_NEEDED = 4    # on at least 4 of the 5 meshes
ORACLE_EPS = 1.0e-4       # the oracle limit is the farthest hit depth of the tile plus this
MAX_FOV_DEG = 120.0
CHUNK = 512               # cells per block in the tile test (memory bound)


# -- camera and tile geometry -------------------------------------------------------------------------------------------

def _unit(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n <= 0.0:
        raise ValueError("zero-length camera vector")
    return v / n


def fov_deg(fovy: float, scale: float) -> float:
    """The vertical field of view of a view set: fovy x S, capped at 120 degrees (the wide set is S = 2)."""
    return min(float(fovy) * float(scale), MAX_FOV_DEG)


def tan_half(fovy: float, scale: float) -> float:
    return math.tan(math.radians(fov_deg(fovy, scale)) / 2.0)


def camera_basis(eye: Sequence[float], target: Sequence[float], up: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """f, r, u of the tool's camera (f toward the target, r = f x up, u = r x f)."""
    f = _unit(np.asarray(target, np.float64) - np.asarray(eye, np.float64))
    r = _unit(np.cross(f, _unit(np.asarray(up, np.float64))))
    u = np.cross(r, f)
    return f, r, u


def tile_rects(tiles: int, res: int) -> Dict[str, np.ndarray]:
    """The ndc rectangle of every tile, arrays (T, T) indexed [ty, tx]: x0 <= x <= x1 and ylo <= y <= yhi (row 0 is the top)."""
    if res % tiles != 0:
        raise ValueError(f"res {res} is not a multiple of the tiles {tiles}")
    ts = res / float(tiles)
    j = np.arange(tiles, dtype=np.float64)
    x0 = np.broadcast_to((2.0 * j * ts / res - 1.0)[None, :], (tiles, tiles)).copy()
    x1 = np.broadcast_to((2.0 * (j + 1.0) * ts / res - 1.0)[None, :], (tiles, tiles)).copy()
    yhi = np.broadcast_to((1.0 - 2.0 * j * ts / res)[:, None], (tiles, tiles)).copy()
    ylo = np.broadcast_to((1.0 - 2.0 * (j + 1.0) * ts / res)[:, None], (tiles, tiles)).copy()
    return {"x0": x0, "x1": x1, "ylo": ylo, "yhi": yhi}


def project_cells(eye: Sequence[float], target: Sequence[float], up: Sequence[float], fovy: float, scale: float,
                  centroids: np.ndarray, radii: np.ndarray) -> Dict[str, np.ndarray]:
    """Per cell, for one view: dist = |centroid - eye| (the straight distance), r, the depth z of the centroid, the ndc
    centre (cx, cy) and a conservative ndc half-size rad of its projected sphere.
    Flags: behind = the whole sphere is behind the eye plane (z + r <= 0: it touches no tile); near = the eye is inside
    the sphere's depth band (z - r <= 0 < z + r: it touches every tile).

    Bound used for rad: a point q of the sphere (|q - c| <= r) has ndc x = X / (Z tanh) with X = a + qx, Z = z + qz, where
    a, z are the lateral and depth coordinates of c. Then |x_q - x_c| <= r (z + L) / (z (z - r) tanh) with L = |(a, b)|."""
    f, r_, u = camera_basis(eye, target, up)
    d = np.asarray(centroids, np.float64) - np.asarray(eye, np.float64)[None, :]
    rr = np.asarray(radii, np.float64)
    z = d @ f
    a = d @ r_
    b = d @ u
    tanh = tan_half(fovy, scale)
    lat = np.hypot(a, b)
    behind = (z + rr) <= 0.0
    near = ((z - rr) <= 1.0e-9) & ~behind
    zs = np.where(near | behind, 1.0, z)
    cx = a / (zs * tanh)
    cy = b / (zs * tanh)
    zmr = np.where(near | behind, 1.0, z - rr)
    rad = rr * (zs + lat) / (zs * zmr * tanh)
    dist = np.linalg.norm(d, axis=1)
    return {"dist": dist, "r": rr, "z": z, "cx": cx, "cy": cy, "rad": rad, "near": near, "behind": behind}


def touch_mask(proj: Dict[str, np.ndarray], kept: np.ndarray, tiles: int, res: int) -> Tuple[np.ndarray, np.ndarray]:
    """Which tiles each kept cell touches, computed ONCE per view and tile count and reused for every margin.
    Returns (idx, inside): idx = the kept cells that are not wholly behind the eye, inside = bool (len(idx), T, T)."""
    rect = tile_rects(tiles, res)
    keep = np.asarray(kept, bool) & ~proj["behind"]
    idx = np.flatnonzero(keep)
    inside = np.zeros((idx.size, tiles, tiles), dtype=bool)
    cx, cy, rad, near = proj["cx"][idx], proj["cy"][idx], proj["rad"][idx], proj["near"][idx]
    for s in range(0, idx.size, CHUNK):
        sl = slice(s, s + CHUNK)
        ccx = cx[sl][:, None, None]
        ccy = cy[sl][:, None, None]
        rr = rad[sl][:, None, None]
        hit = ((ccx >= rect["x0"][None] - rr) & (ccx <= rect["x1"][None] + rr)
               & (ccy >= rect["ylo"][None] - rr) & (ccy <= rect["yhi"][None] + rr))
        hit |= near[sl][:, None, None]
        inside[sl] = hit
    return idx, inside


def tile_limits_from(touch: Tuple[np.ndarray, np.ndarray], proj: Dict[str, np.ndarray], margin: float,
                     tiles: int) -> np.ndarray:
    """The cutoff arm's limit per tile, float32 (T, T) [ty, tx], from a touch mask: the largest candidate
    |centroid - eye| + r * (1 + margin) of the kept cells touching the tile. A tile touched by no kept cell gets 0."""
    idx, inside = touch
    best = np.full((tiles, tiles), -np.inf)
    if idx.size:
        cand = proj["dist"][idx] + proj["r"][idx] * (1.0 + float(margin))
        for s in range(0, idx.size, CHUNK):
            sl = slice(s, s + CHUNK)
            vals = np.where(inside[sl], cand[sl][:, None, None], -np.inf)
            best = np.maximum(best, vals.max(axis=0))
    limit = np.where(np.isfinite(best) & (best > 0.0), best, 0.0)
    return limit.astype(np.float32)


def tile_limits(proj: Dict[str, np.ndarray], kept: np.ndarray, margin: float, tiles: int, res: int) -> np.ndarray:
    """One view, one margin: the touch mask and the limits (the flow reuses the mask across margins instead)."""
    return tile_limits_from(touch_mask(proj, kept, tiles, res), proj, margin, tiles)


def kept_mask(f: np.ndarray, tau: float, outside_shells: np.ndarray | None = None) -> np.ndarray:
    """The cells a view keeps: f >= tau (183's cut: drawn <=> f >= tau; hidden <=> f < tau). (V, U) bool.
    outside_shells (V,) bool: views outside the trained shells keep every cell (as idea 179's run time does)."""
    k = np.asarray(f, np.float64) >= float(tau)
    if outside_shells is not None:
        k[np.asarray(outside_shells, bool)] = True
    return k


def hidden_tri_share(kept: np.ndarray, tri_count: np.ndarray) -> np.ndarray:
    """Per view: triangles of the hidden cells / all triangles (183's tri_share, the same definition)."""
    tri = np.asarray(tri_count, np.float64)
    total = float(tri.sum())
    return np.asarray([float(tri[~row].sum() / total) for row in np.asarray(kept, bool)], np.float64)


# -- the oracle limit and the visible cells ---------------------------------------------------------------------------

def oracle_limits(depth: np.ndarray, tiles: int) -> np.ndarray:
    """The oracle per tile, float32 (T, T): the farthest true hit depth of the tile's rays plus ORACLE_EPS; a tile with no
    hit gets 0 (its rays are not traced). depth is the (N, N) grid of one view (row 0 top), -1 for a miss."""
    d = np.asarray(depth, np.float64)
    n = d.shape[0]
    if d.shape != (n, n) or n % tiles != 0:
        raise ValueError(f"depth grid {d.shape} does not hold whole tiles of {tiles}")
    ts = n // tiles
    blocks = d.reshape(tiles, ts, tiles, ts).transpose(0, 2, 1, 3).reshape(tiles, tiles, ts * ts)
    masked = np.where(blocks >= 0.0, blocks, -np.inf)
    mx = masked.max(axis=2)
    out = np.where(np.isfinite(mx), mx + ORACLE_EPS, 0.0)
    return out.astype(np.float32)


def expand_limits(limit: np.ndarray, n: int) -> np.ndarray:
    """A (T, T) tile limit expanded to the (N, N) pixel grid."""
    t = limit.shape[0]
    ts = n // t
    return np.repeat(np.repeat(limit, ts, axis=0), ts, axis=1)


def visible_cells(hitcell: np.ndarray, depth: np.ndarray, limit: np.ndarray) -> Tuple[int, int]:
    """(visible, lost) for one view: a visible cell is a cell that the unlimited trace hits; it is lost when every ray that
    hits it is cut by the limit of its tile (its hit depth is beyond the limit). Returns counts."""
    hc = np.asarray(hitcell)
    d = np.asarray(depth, np.float64)
    hit = hc >= 0
    if not hit.any():
        return 0, 0
    lim = expand_limits(np.asarray(limit, np.float64), hc.shape[0])
    lost_ray = hit & (d > lim)
    cells = hc[hit].astype(np.int64)
    uniq, inv = np.unique(cells, return_inverse=True)
    n_rays = np.bincount(inv, minlength=uniq.size)
    n_lost = np.bincount(inv, weights=lost_ray[hit].astype(np.float64), minlength=uniq.size)
    return int(uniq.size), int(np.sum(n_lost == n_rays))


# -- the count's CSV, folded ---------------------------------------------------------------------------------------------

def read_count_csv(path: str) -> List[Dict[str, Any]]:
    """The tool's rows, typed: view, arm, ray_kind, rays, box_tests, tri_tests, hits_lost, hits_changed."""
    rows: List[Dict[str, Any]] = []
    with open(path, newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            rows.append({"view": int(raw["view"]), "arm": raw["arm"], "ray_kind": raw["ray_kind"],
                         "rays": int(raw["rays"]), "box": int(raw["box_tests"]), "tri": int(raw["tri_tests"]),
                         "lost": int(raw["hits_lost"]), "changed": int(raw["hits_changed"])})
    return rows


def per_view(rows: List[Dict[str, Any]], arm: str, views: int) -> Dict[str, np.ndarray]:
    """Per view totals of one arm label, split by the unlimited ray kind: arrays of length `views`."""
    out = {k: np.zeros(views) for k in ("rays", "box", "tri", "lost", "changed",
                                        "hit_rays", "hit_box", "hit_tri", "miss_rays", "miss_box", "miss_tri")}
    for r in rows:
        if r["arm"] != arm:
            continue
        v = r["view"]
        out["rays"][v] += r["rays"]
        out["box"][v] += r["box"]
        out["tri"][v] += r["tri"]
        out["lost"][v] += r["lost"]
        out["changed"][v] += r["changed"]
        pre = "hit" if r["ray_kind"] == "hit" else "miss"
        out[pre + "_rays"][v] += r["rays"]
        out[pre + "_box"][v] += r["box"]
        out[pre + "_tri"][v] += r["tri"]
    return out


def weighted(box: np.ndarray, tri: np.ndarray) -> np.ndarray:
    return WEIGHT_BOX * np.asarray(box, np.float64) + WEIGHT_TRI * np.asarray(tri, np.float64)


def saving_percent(base: Dict[str, np.ndarray], arm: Dict[str, np.ndarray]) -> np.ndarray:
    """Per view: 100 x (1 - weighted tests of the arm / weighted tests of none); NaN where the baseline is zero."""
    wb = weighted(base["box"], base["tri"])
    wa = weighted(arm["box"], arm["tri"])
    with np.errstate(divide="ignore", invalid="ignore"):
        s = 100.0 * (1.0 - wa / wb)
    return np.where(wb > 0, s, np.nan)


def median_pct(values: np.ndarray) -> float:
    v = np.asarray(values, np.float64)
    v = v[np.isfinite(v)]
    return float(np.median(v)) if v.size else float("nan")


# -- the stop rule -----------------------------------------------------------------------------------------------------

def mesh_cutoff_saving(per_seed_medians: Sequence[float]) -> float:
    """A mesh's cutoff saving for the rule: the LOWEST of its model seeds' medians over views (every seed must reach it)."""
    vals = [v for v in per_seed_medians if np.isfinite(v)]
    if len(vals) != len(per_seed_medians) or not vals:
        return float("nan")
    return float(min(vals))


def count_passing(table: Dict[str, float], threshold: float = STOP_THRESHOLD_PCT) -> int:
    return sum(1 for v in table.values() if np.isfinite(v) and v >= threshold)


def oracle_reason(oracle: Dict[str, Dict[str, float]], threshold: float = STOP_THRESHOLD_PCT,
                  needed: int = STOP_MESHES_NEEDED) -> Tuple[bool, str]:
    """Step 1 of the stop rule: True when the oracle saves at least `threshold` on at least `needed` meshes in one view set."""
    ok_sets = [vs for vs in oracle if count_passing(oracle[vs], threshold) >= needed]
    if ok_sets:
        return True, f"the oracle saves at least {threshold:g} % on at least {needed} meshes in {', '.join(ok_sets)}"
    best = max((count_passing(oracle[vs], threshold) for vs in oracle), default=0)
    return False, (f"NO GO: the oracle saves at least {threshold:g} % on {best} of the meshes at best (needs {needed}); "
                   "a per-tile depth limit cannot save enough work")


def best_view_set(cutoff: Dict[str, Dict[str, float]], threshold: float = STOP_THRESHOLD_PCT) -> str:
    """The view set with the most meshes whose cutoff saving reaches the threshold (ties: the first listed)."""
    return max(cutoff, key=lambda vs: count_passing(cutoff[vs], threshold))


# -- the control arm (added 2026-11-27: reported beside the rule, never part of it) -------------------------------------

CONTROL_POINTS = 5.0  # the learned surface must add at least this many points over the control


def control_kept(views: int, cells: int) -> np.ndarray:
    """The control arm's kept mask: every cell of the mesh is kept, i.e. NO learned surface. (views, cells) bool of ones."""
    return np.ones((int(views), int(cells)), dtype=bool)


def pooled_split(bases: Sequence[Dict[str, np.ndarray]], arms: Sequence[Dict[str, np.ndarray]]) -> Dict[str, float]:
    """Saved weighted tests of one arm against none, pooled over meshes (lists of per-view dicts), split by ray kind.
    miss_share_pct: the share of the saved weighted tests that come from rays that miss the mesh (NaN when nothing is saved).
    hit_saving_pct: the saving on rays that hit, in percent of their weighted tests of none (NaN when there are none)."""
    def total(dicts: Sequence[Dict[str, np.ndarray]], kind: str) -> float:
        return float(sum(np.sum(weighted(d[kind + "_box"], d[kind + "_tri"])) for d in dicts))

    hit_b, hit_a = total(bases, "hit"), total(arms, "hit")
    miss_b, miss_a = total(bases, "miss"), total(arms, "miss")
    saved_hit, saved_miss = hit_b - hit_a, miss_b - miss_a
    saved = saved_hit + saved_miss
    return {"saved_total": saved, "saved_hit": saved_hit, "saved_miss": saved_miss,
            "miss_share_pct": 100.0 * saved_miss / saved if saved > 0 else float("nan"),
            "hit_saving_pct": 100.0 * saved_hit / hit_b if hit_b > 0 else float("nan")}


def split_sentence(view_set: str, seed: str, meshes: int, cutoff: Dict[str, float], oracle: Dict[str, float]) -> str:
    """The sentence under the verdict line: where the saved weighted tests come from (pooled_split entries)."""
    def pct(v: float) -> str:
        return "n/a" if not np.isfinite(v) else f"{v:.1f} %"
    return (f"For view set {view_set} (pooled over {meshes} meshes, cutoff at seed {seed}): "
            f"{pct(cutoff['miss_share_pct'])} of the cutoff's saved weighted tests come from rays that miss the mesh, "
            f"and rays that hit save {pct(cutoff['hit_saving_pct'])}; for the oracle, {pct(oracle['miss_share_pct'])} "
            f"come from misses and rays that hit save {pct(oracle['hit_saving_pct'])}.")


def control_readout(diffs: Dict[str, Dict[str, float]], points: float = CONTROL_POINTS,
                    needed: int = STOP_MESHES_NEEDED) -> str:
    """The one read-out line. diffs: {view_set: {mesh: cutoff saving minus control saving, in points}}."""
    held = diffs.get("held", {})
    wide = diffs.get("wide", {})
    n = sum(1 for v in held.values() if np.isfinite(v) and v >= points)
    m = sum(1 for v in wide.values() if np.isfinite(v) and v >= points)
    head = (f"the learned surface adds at least {points:g} points over the control on {n} of {len(held)} meshes (held) "
            f"and {m} of {len(wide)} (wide)")
    if n < needed and m < needed:
        tail = "the learned surface adds nothing clear over a plain tile mask for ray traversal"
    else:
        sets = [name for name, cnt in (("held", n), ("wide", m)) if cnt >= needed]
        tail = "the learned surface adds a clear saving over the control on " + " and ".join(sets)
    return f"{head}; {tail}."


# -- shadow rays (added 2026-11-27 on the owner's word; the count rule is unchanged, the primary rows are untouched) ------
# The shadow CSV rows: view, light, arm, rays, in_shadow, box, tri, declared, false, missed (see the C++ header).

SHADOW_BASE = "any_hit_no_limit"
SHADOW_BEST = "best_possible_from_light"
SHADOW_CONTROL = "control_all_cells_from_light"
SHADOW_LEARNED_PREFIX = "surface_from_light_"   # one arm per model seed (point lights only); the directional kind has none
LIGHT_KIND_DIRECTIONAL = "directional"
LIGHT_KIND_POINT = "point_at_eye"
SHADOW_KEYS = ("rays", "in_shadow", "box", "tri", "declared", "false", "missed", "backfacing")


def read_shadow_csv(path: str) -> List[Dict[str, Any]]:
    """The shadow rows, typed (light_kind and light_view are the columns added on the second round)."""
    rows: List[Dict[str, Any]] = []
    with open(path, newline="", encoding="utf-8") as fh:
        for raw in csv.DictReader(fh):
            rows.append({"view": int(raw["view"]), "light": int(raw["light"]), "arm": raw["arm"],
                         "rays": int(raw["rays"]), "in_shadow": int(raw["in_shadow"]), "box": int(raw["box_tests"]),
                         "tri": int(raw["tri_tests"]), "declared": int(raw["declared_shadow"]),
                         "false": int(raw["false_shadow"]), "missed": int(raw["missed_shadow"]),
                         "light_kind": raw["light_kind"], "light_view": int(raw["light_view"]),
                         "backfacing": int(raw["backfacing"])})
    return rows


def shadow_arm_names(rows: List[Dict[str, Any]], kind: str) -> List[str]:
    """The arm labels of one light kind, in the order the CSV lists them."""
    seen: List[str] = []
    for r in rows:
        if r["light_kind"] == kind and r["arm"] not in seen:
            seen.append(r["arm"])
    return seen


def shadow_per_view(rows: List[Dict[str, Any]], arm: str, views: int, light: int | None = None,
                    kind: str | None = None) -> Dict[str, np.ndarray]:
    """Per view totals of one shadow arm, summed over the lights (or over one light when `light` is given, or over the
    lights of one light kind when `kind` is given)."""
    out = {k: np.zeros(views) for k in SHADOW_KEYS}
    for r in rows:
        if r["arm"] != arm or (light is not None and r["light"] != light):
            continue
        if kind is not None and r["light_kind"] != kind:
            continue
        for k in SHADOW_KEYS:
            out[k][r["view"]] += r[k]
    return out


def shadow_wrong_answers(d: Dict[str, np.ndarray]) -> Dict[str, float]:
    """Wrong answers of one arm against the exact any-hit result (back-facing points are not in d). Counts, and shares
    (NaN where the base is zero): false_of_lit_pct = false shadows as a share of the LIT rays (exactly lit);
    false_of_declared_pct = false shadows as a share of the DECLARED rays. A saving that comes with false shadows is not
    free: these two shares are printed beside every saving."""
    rays = float(np.sum(d["rays"]))
    in_shadow = float(np.sum(d["in_shadow"]))
    lit = rays - in_shadow
    declared = float(np.sum(d["declared"]))
    false = float(np.sum(d["false"]))
    missed = float(np.sum(d["missed"]))
    return {
        "rays": rays,
        "false_shadow": false,
        "missed_shadow": missed,
        "false_of_lit_pct": 100.0 * false / lit if lit > 0 else float("nan"),
        "false_of_declared_pct": 100.0 * false / declared if declared > 0 else float("nan"),
    }


def shadow_backfacing_share_pct(d: Dict[str, np.ndarray]) -> float:
    """Back-facing hit points as a share of all hit points of the lights (the base arm's rays plus back-facing ones)."""
    back = float(np.sum(d["backfacing"]))
    total = float(np.sum(d["rays"])) + back
    return 100.0 * back / total if total > 0 else float("nan")


def shadow_verdict(best: Dict[str, float], learned: Dict[str, float] | None, threshold: float = STOP_THRESHOLD_PCT,
                   needed: int = STOP_MESHES_NEEDED) -> Tuple[str, str]:
    """The shadow count rule (its own line; the primary verdict is unchanged). GO only when the best possible limit and then
    the learned arm each save at least `threshold` on at least `needed` meshes. learned=None: the learned arm is blocked."""
    nb = count_passing(best, threshold)
    if nb < needed:
        return "NO GO", (f"NO GO: the best possible limit from the light saves at least {threshold:g} % on {nb} of "
                         f"{len(best)} meshes (needs {needed})")
    if learned is None:
        return "BLOCKED", (f"learned arm BLOCKED: no eye for a directional light; the best possible saving (a ceiling) "
                           f"reaches at least {threshold:g} % on {nb} of {len(best)} meshes, so no GO is possible")
    nl = count_passing(learned, threshold)
    if nl < needed:
        return "NO GO", (f"NO GO: the learned arm from the light saves at least {threshold:g} % on {nl} of "
                         f"{len(learned)} meshes (needs {needed})")
    return "GO", (f"GO: the best possible limit saves at least {threshold:g} % on {nb} of {len(best)} meshes and the "
                  f"learned arm on {nl} (needs {needed} each)")


def shadow_learned_minus_control(learned: Dict[str, float] | None, control: Dict[str, float],
                                 points: float = CONTROL_POINTS, needed: int = STOP_MESHES_NEEDED) -> str:
    """The read-out line: the learned arm minus the control arm in points, per mesh. learned=None: blocked."""
    if learned is None:
        return "learned arm BLOCKED: no eye for a directional light, so no learned-minus-control line"
    diffs = {m: learned[m] - control[m] for m in control
             if m in learned and np.isfinite(learned[m]) and np.isfinite(control[m])}
    n = sum(1 for v in diffs.values() if v >= points)
    word = "adds a clear saving" if n >= needed else "adds nothing clear"
    return (f"the point control declares nothing (it equals the baseline), so learned minus control equals the learned "
            f"saving: the learned surface from the light adds at least {points:g} points over the control on {n} of "
            f"{len(control)} meshes: {word}")


def shadow_savings_line(best: Dict[str, float], control: Dict[str, float]) -> str:
    """Best possible minus control, in points, per mesh (median saving over views): the room a learned arm could use."""
    parts = []
    for m in control:
        if np.isfinite(best.get(m, float("nan"))) and np.isfinite(control[m]):
            parts.append(f"{m} {best[m] - control[m]:.1f}")
    return "best possible minus control, points: " + (", ".join(parts) if parts else "n/a")
