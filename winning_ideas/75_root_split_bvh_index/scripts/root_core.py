"""
Idea 75 (root split over bvh-index): the pure rules of the flow. Arrays in, numbers out; no binaries, no data.

Cost matrices follow the frozen interface of plan_enhance_top_ideas.md section 4: (views x 153), +inf where the plane
is rejected. The C++ tool writes NaN there; `joined_matrix` turns it into +inf. A rejected pick costs the plain
bvh-index tree on that view (this idea's rule), not the default SAH.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Dict, Mapping, Optional, Sequence

import numpy as np

PLANES = 153


# -- readers ----------------------------------------------------------------------------------

def read_costs_bin(path: Path, views: int, planes: int = PLANES) -> np.ndarray:
    """PREFIX_costs.bin -> (views, planes) float64, NaN where the tool rejected the plane."""
    raw = np.fromfile(str(path), dtype="<f8")
    if raw.size != views * planes:
        raise ValueError(f"{path}: {raw.size} doubles, expected {views} views x {planes} planes = {views * planes}")
    return raw.reshape(views, planes).astype(np.float64)


def read_plain_csv(path: Path, views: int) -> np.ndarray:
    """PREFIX_plain.csv (view,plain_composite) -> (views,) float64, views 0..n-1 in order."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    if len(rows) != views or [int(r["view"]) for r in rows] != list(range(views)):
        raise ValueError(f"{path}: expected {views} rows for views 0..{views - 1}, found {len(rows)}")
    return np.array([float(r["plain_composite"]) for r in rows], np.float64)


def read_planes_csv(path: Path) -> list:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def joined_matrix(costs: np.ndarray) -> np.ndarray:
    """NaN (rejected) -> +inf, the frozen cost-matrix convention."""
    m = np.asarray(costs, np.float64).copy()
    m[np.isnan(m)] = np.inf
    return m


def rejected_mask(costs: np.ndarray) -> np.ndarray:
    """(views, planes) True where the plane has no cost (NaN or +inf)."""
    return ~np.isfinite(np.asarray(costs, np.float64))


# -- parity -----------------------------------------------------------------------------------

def pooled(values: np.ndarray) -> float:
    """Mean over the views; NaN when empty or any view is not finite."""
    v = np.asarray(values, np.float64)
    return float(v.mean()) if v.size and np.all(np.isfinite(v)) else math.nan


def parity_error(plain: np.ndarray, panel: np.ndarray) -> float:
    """|pooled(plain) / pooled(panel) - 1|: this tool's plain bvh-index column against idea 72's. NaN if undefined."""
    a, b = pooled(plain), pooled(panel)
    if not (math.isfinite(a) and math.isfinite(b) and b > 0.0):
        return math.nan
    return abs(a / b - 1.0)


def parity_ok(error: float, tolerance: float) -> bool:
    """The parity rule: finite and within `tolerance`. A NaN error never passes."""
    return math.isfinite(error) and error <= tolerance


# -- picks and arms ---------------------------------------------------------------------------

def pick_cost(joined: np.ndarray, plain: np.ndarray, rows: np.ndarray, picks: Sequence[int]) -> np.ndarray:
    """Per-row cost of picking plane picks[i] on rows[i]. A rejected plane (no finite cost) costs the plain
    bvh-index tree on that view."""
    rows = np.asarray(rows, np.int64)
    p = np.asarray(picks, np.int64)
    if p.shape != rows.shape:
        raise ValueError(f"{p.size} picks for {rows.size} rows")
    if p.size and (p.min() < 0 or p.max() >= joined.shape[1]):
        raise ValueError(f"a pick is outside 0..{joined.shape[1] - 1}")
    chosen = joined[rows, p]
    return np.where(np.isfinite(chosen), chosen, np.asarray(plain, np.float64)[rows])


def static_best_root(joined: np.ndarray, plain: np.ndarray, fit_rows: np.ndarray) -> int:
    """The one plane with the lowest pooled cost over the fit rows (rejected cells cost plain). Ties: lowest index."""
    fit_rows = np.asarray(fit_rows, np.int64)
    sub = joined[fit_rows]
    filled = np.where(np.isfinite(sub), sub, np.asarray(plain, np.float64)[fit_rows][:, None])
    return int(np.argmin(filled.mean(axis=0)))


def oracle_cost(joined: np.ndarray, plain: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """Per-row lowest joined-tree cost; plain bvh-index on a row where every plane is rejected."""
    rows = np.asarray(rows, np.int64)
    best = joined[rows].min(axis=1)
    return np.where(np.isfinite(best), best, np.asarray(plain, np.float64)[rows])


def ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 and math.isfinite(num) and math.isfinite(den) else math.nan


def arm_report(joined: np.ndarray, plain: np.ndarray, sah: np.ndarray, rows: np.ndarray, gated_picks: Sequence[int],
               static_plane: int) -> Dict[str, Any]:
    """Pooled cost and ratios of the reported arms on `rows`: plain bvh-index, one best static root, the oracle over
    joined trees, and the gated per-view pick. Ratios to plain bvh-index and to the default SAH."""
    rows = np.asarray(rows, np.int64)
    arms = {
        "plain-bvh-index": np.asarray(plain, np.float64)[rows],
        "static-root": pick_cost(joined, plain, rows, [static_plane] * rows.size),
        "oracle-joined": oracle_cost(joined, plain, rows),
        "gated-knn": pick_cost(joined, plain, rows, gated_picks),
    }
    sah_pooled = pooled(np.asarray(sah, np.float64)[rows])
    base = pooled(arms["plain-bvh-index"])
    out: Dict[str, Any] = {"static_plane": int(static_plane), "pooled": {}, "ratio_vs_plain": {}, "ratio_vs_sah": {}}
    for name, cost in arms.items():
        v = pooled(cost)
        out["pooled"][name] = v
        out["ratio_vs_plain"][name] = ratio(v, base)
        out["ratio_vs_sah"][name] = ratio(v, sah_pooled)
    out["rejected_pick_fraction"] = float(np.mean(~np.isfinite(joined[rows, np.asarray(gated_picks, np.int64)]))) \
        if rows.size else math.nan
    return out


# -- run guards (as idea 72's) ----------------------------------------------------------------

def project_seconds(previous: Optional[Mapping[str, Any]], triangles: float) -> Optional[Dict[str, Any]]:
    """Seconds for a mesh, by linear scaling in triangles from the previous measured mesh (mesh, triangles,
    seconds). None without a previous mesh."""
    if previous is None or not previous.get("triangles") or previous["triangles"] <= 0:
        return None
    return {"total": float(previous["seconds"]) * float(triangles) / float(previous["triangles"]),
            "previous_mesh": previous["mesh"], "previous_triangles": previous["triangles"],
            "previous_seconds": round(float(previous["seconds"]), 1)}


def skip_record(mesh: str, triangles: float, projection: Mapping[str, Any], max_seconds: float) -> Dict[str, Any]:
    p = projection
    return {"mesh": mesh, "triangles": triangles, "projected_seconds": round(float(p["total"]), 1),
            "max_projected_seconds": max_seconds, "previous_mesh": p["previous_mesh"],
            "previous_triangles": p["previous_triangles"], "previous_seconds": p["previous_seconds"],
            "reason": f"projected {p['total']:.0f} s exceeds {max_seconds:g} s: {p['previous_seconds']} s for "
                      f"{p['previous_triangles']} triangles on {p['previous_mesh']}, scaled linearly in triangles"}
