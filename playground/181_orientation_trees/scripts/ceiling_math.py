"""Idea 181, step 1: the arithmetic of the ceiling check. Pure functions over the rows the tool wrote
(<mesh>_views.csv, <mesh>_regions.csv); no file is read here, nothing is measured here.

Counted tests are box tests + triangle tests of one frame's camera rays. A ratio is a tree's count over the
baseline's count on the same view; a gain in % is (1 - ratio) * 100. Counted tests are not time.
"""
from __future__ import annotations

import statistics
from typing import Dict, Iterable, Mapping, Sequence

BASELINES = ("b1_bins8", "b1_bins32", "b2")
NODE_BYTES = 32
ID_BYTES = 4


def total(row: Mapping) -> int:
    return int(row["box"]) + int(row["tri"])


def select(rows: Iterable[Mapping], n: int, arm: str, order: str) -> Dict[int, Mapping]:
    """The rows of one arm, by view index."""
    out: Dict[int, Mapping] = {}
    for r in rows:
        if int(r["n"]) == n and r["arm"] == arm and r["order"] == order:
            view = int(r["view"])
            if view in out:
                raise ValueError(f"two rows for view {view}, n {n}, arm {arm}, order {order}")
            out[view] = r
    return out


def pick_baseline(rows: Sequence[Mapping]) -> str:
    """The better of B1 (its better bin count) and B2: the lowest counted tests summed over the views."""
    sums = {}
    for name in BASELINES:
        sel = select(rows, 0, name, "nearest")
        if not sel:
            raise ValueError(f"no rows for baseline {name}")
        sums[name] = sum(total(r) for r in sel.values())
    return min(BASELINES, key=lambda name: (sums[name], name))


def percentile(values: Sequence[float], q: float) -> float:
    """Linear interpolation between order statistics, q in [0, 1]."""
    if not values:
        raise ValueError("no values")
    s = sorted(values)
    pos = q * (len(s) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def spread(values: Sequence[float]) -> Dict[str, float]:
    return {"median": statistics.median(values), "min": min(values), "max": max(values),
            "p05": percentile(values, 0.05), "p95": percentile(values, 0.95)}


def ratio_stats(arm: Mapping[int, Mapping], base: Mapping[int, Mapping]) -> Dict:
    """Per-view ratios arm / baseline, for the total, the box tests and the triangle tests; the same views on both sides."""
    if set(arm) != set(base):
        raise ValueError("the arm and the baseline do not cover the same views")
    views = sorted(arm)
    out: Dict = {"views": len(views)}
    for key, value in (("total", total), ("box", lambda r: int(r["box"])), ("tri", lambda r: int(r["tri"]))):
        out[key] = spread([value(arm[v]) / value(base[v]) for v in views])
    out["total_in_box"] = spread([(int(arm[v]["box_in"]) + int(arm[v]["tri_in"])) /
                                  (int(base[v]["box_in"]) + int(base[v]["tri_in"])) for v in views])
    return out


def per_ray(arm: Mapping[int, Mapping]) -> Dict:
    """Counted tests per camera ray of the frame: median and range over the views."""
    views = sorted(arm)
    return {"box": spread([int(arm[v]["box"]) / int(arm[v]["rays"]) for v in views]),
            "tri": spread([int(arm[v]["tri"]) / int(arm[v]["rays"]) for v in views])}


def gain_pct(ratio: float) -> float:
    return (1.0 - ratio) * 100.0


def wrong_pixels(arm: Mapping[int, Mapping]) -> Dict:
    """Pixels that differ from the full tree's picture: share of the mesh's pixels, pooled and for the worst view."""
    wrong = sum(int(r["wrong"]) for r in arm.values())
    covered = sum(int(r["covered"]) for r in arm.values())
    worst_view, worst_share, views_with = -1, 0.0, 0
    for v in sorted(arm):
        r = arm[v]
        share = int(r["wrong"]) / max(1, int(r["covered"]))
        views_with += int(int(r["wrong"]) > 0)
        if share > worst_share:
            worst_view, worst_share = v, share
    return {"wrong": wrong, "covered": covered, "share_pct": 100.0 * wrong / max(1, covered),
            "worst_view": worst_view, "worst_view_share_pct": 100.0 * worst_share, "views_with_wrong": views_with,
            "views": len(arm)}


def missing_triangles(arm: Mapping[int, Mapping]) -> Dict:
    """Triangles a held-out view shows (its rays hit them in the full tree) that the region's tree does not hold."""
    missing = sum(int(r["missing_tris"]) for r in arm.values())
    visible = sum(int(r["visible_tris"]) for r in arm.values())
    worst = max(arm.values(), key=lambda r: (int(r["missing_tris"]), -int(r["view"])))
    return {"missing": missing, "visible": visible, "share_pct": 100.0 * missing / max(1, visible),
            "views_with_missing": sum(int(int(r["missing_tris"]) > 0) for r in arm.values()), "views": len(arm),
            "worst_view": int(worst["view"]), "worst_view_missing": int(worst["missing_tris"])}


def wrong_by_border(arm: Mapping[int, Mapping], band_deg: float) -> Dict:
    """Wrong pixels of the views closer than band_deg to a region border, and of the other views."""
    out = {}
    for key, keep in (("near_border", lambda r: float(r["border_deg"]) < band_deg),
                      ("inside", lambda r: float(r["border_deg"]) >= band_deg)):
        sel = [r for r in arm.values() if keep(r)]
        wrong = sum(int(r["wrong"]) for r in sel)
        covered = sum(int(r["covered"]) for r in sel)
        out[key] = {"views": len(sel), "wrong": wrong, "covered": covered, "share_pct": 100.0 * wrong / max(1, covered)}
    return out


def memory(region_rows: Iterable[Mapping], n: int, arm: str) -> Dict:
    """Nodes and id entries of the n trees of one arm; bytes at 32 per node and 4 per id (the triangles are shared)."""
    sel = [r for r in region_rows if int(r["n"]) == n and r["arm"] == arm]
    if not sel:
        raise ValueError(f"no region rows for n {n}, arm {arm}")
    nodes = [int(r["nodes"]) for r in sel]
    ids = [int(r["ids"]) for r in sel]
    return {"trees": len(sel), "nodes_total": sum(nodes), "nodes_per_tree_mean": statistics.mean(nodes),
            "nodes_per_tree_min": min(nodes), "nodes_per_tree_max": max(nodes), "ids_total": sum(ids),
            "cut_entries_total": sum(int(r["cut_entries"]) for r in sel),
            "depth_max": max(int(r["depth"]) for r in sel),
            "bytes": sum(nodes) * NODE_BYTES + sum(ids) * ID_BYTES,
            "build_ms_total": sum(float(r["build_ms"]) for r in sel),
            "build_ms_per_tree_mean": statistics.mean(float(r["build_ms"]) for r in sel)}


def seen_stats(region_rows: Iterable[Mapping], n: int, triangles: int) -> Dict:
    """The seen set per region (the rows of one arm, so each region counts once)."""
    sel = [r for r in region_rows if int(r["n"]) == n and r["arm"] == "ot"]
    if not sel:
        raise ValueError(f"no region rows for n {n}")
    kept = [int(r["kept"]) for r in sel]
    return {"regions": len(sel),
            "kept_share_pct": spread([100.0 * k / triangles for k in kept]),
            "seen_share_mean_pct": 100.0 * statistics.mean(int(r["seen"]) for r in sel) / triangles,
            "ring_added_mean": statistics.mean(int(r["ring_added"]) for r in sel),
            "near_far_differ_pct": spread([100.0 * float(r["dist_diff_share"]) for r in sel])}


def ceiling_pct(arms: Mapping[str, Mapping]) -> float:
    """The counted ceiling of one n: the better of the two child orders of the full method (median gain in %)."""
    return max(gain_pct(arms["ot/stored"]["total"]["median"]), gain_pct(arms["ot/nearest"]["total"]["median"]))


def early_stop(ceilings_pct: Mapping[str, float], threshold_pct: float) -> bool:
    """The plan's stop: the ceiling is under the threshold on EVERY mesh of the check."""
    if not ceilings_pct:
        raise ValueError("no mesh")
    return all(c < threshold_pct for c in ceilings_pct.values())


def smallest_n_within(per_n_gain: Mapping[int, float], tolerance_pct: float = 1.0) -> int:
    """The plan's rule for n, on counts: the smallest n whose gain is within `tolerance_pct` points of the best."""
    best = max(per_n_gain.values())
    return min(n for n, g in per_n_gain.items() if g >= best - tolerance_pct)
