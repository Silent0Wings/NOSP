"""Idea 237 -- pure helpers for the fresh-view check of winner 232 (quality only).

Standard library and numpy only. Nothing here reads or writes a file, starts a render or touches the clock. The flow
in run_flow.py reads the CSV files and passes the rows in. Rows are dicts whose values may be CSV strings or numbers.
A higher ladder rung is a larger stop level, so a higher rung is a looser stop.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence

import numpy as np


def _i(value: Any) -> int:
    """Read a CSV or number cell as an int."""
    return int(float(value))


def _f(value: Any) -> float:
    """Read a CSV or number cell as a float; an empty or non-numeric cell is NaN."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return float("nan")


def _psnr_key(psnr: float) -> float:
    """Sort key for a PSNR value: NaN sorts first, so it counts as the worst."""
    return -math.inf if math.isnan(psnr) else psnr


def _arm_rows(rows: Iterable[Dict[str, Any]], arm: str) -> List[Dict[str, Any]]:
    """Rows of one arm, in their input order."""
    return [r for r in rows if str(r["arm"]) == arm]


def avoid_files(repo: Any, entries: Sequence[Dict[str, Any]], scene: str) -> List[Path]:
    """Avoid-list paths of one scene in config order: repo / views_root / scene / set.csv for every set of every entry."""
    base = Path(repo)
    out: List[Path] = []
    for entry in entries:
        for view_set in entry["view_sets"]:
            out.append(base / str(entry["views_root"]) / scene / (str(view_set) + ".csv"))
    return out


def replay_ids(parent_quality_rows: Sequence[Dict[str, Any]], parent_timed_rows: Sequence[Dict[str, Any]], arm: str,
               worst_n: int, first_n: int) -> List[int]:
    """Replay view ids: the worst_n lowest PSNR of the arm (ties by id), then the first first_n timed ids not yet taken."""
    ranked = sorted(_arm_rows(parent_quality_rows, arm),
                    key=lambda r: (_psnr_key(_f(r["psnr_vs_full"])), _i(r["view_id"])))
    chosen: List[int] = []
    for row in ranked[:int(worst_n)]:
        vid = _i(row["view_id"])
        if vid not in chosen:
            chosen.append(vid)
    added = 0
    for row in parent_timed_rows:
        if added >= int(first_n):
            break
        vid = _i(row["view_id"])
        if vid in chosen:
            continue
        chosen.append(vid)
        added += 1
    return chosen


def replay_problems(new_rows: Sequence[Dict[str, Any]], old_rows: Sequence[Dict[str, Any]], arms: Sequence[str],
                    tol_db: float) -> List[str]:
    """Texts for every difference between the replay rows and winner 232's rows of the same views and arms.

    old_rows must hold the parent rows of the replayed views only. A view missing from either side gives one text,
    a PSNR difference above tol_db (or NaN) gives one, and a hit or rung that differs gives one each.
    """
    wanted = set(arms)
    new = {(_i(r["view_id"]), str(r["arm"])): r for r in new_rows if str(r["arm"]) in wanted}
    old = {(_i(r["view_id"]), str(r["arm"])): r for r in old_rows if str(r["arm"]) in wanted}
    problems: List[str] = []
    for key in sorted(old):
        vid, arm = key
        if key not in new:
            problems.append(f"view {vid} arm {arm}: missing from the replay")
            continue
        n_row, o_row = new[key], old[key]
        diff = _f(n_row["psnr_vs_full"]) - _f(o_row["psnr_vs_full"])
        if not (abs(diff) <= float(tol_db)):
            problems.append(f"view {vid} arm {arm}: psnr_vs_full differs by {diff}")
        if _i(n_row["hit"]) != _i(o_row["hit"]):
            problems.append(f"view {vid} arm {arm}: hit differs")
        if _i(n_row["rung"]) != _i(o_row["rung"]):
            problems.append(f"view {vid} arm {arm}: rung differs")
    for key in sorted(new):
        if key not in old:
            problems.append(f"view {key[0]} arm {key[1]}: not in the parent record")
    return problems


def band_counts(view_rows: Sequence[Dict[str, Any]]) -> Dict[Any, int]:
    """Number of views per band value, keyed by the band cell as written."""
    counts: Dict[Any, int] = {}
    for row in view_rows:
        band = row["band"]
        counts[band] = counts.get(band, 0) + 1
    return counts


def floor_numbers(rows: Sequence[Dict[str, Any]], arm: str, level_db: float) -> Dict[str, Any]:
    """Views, views at the level or more, worst and median PSNR, room above the level, and the views under it.

    A NaN PSNR is never at the level, so it counts as under. Under-views are listed lowest first.
    """
    picked = _arm_rows(rows, arm)
    psnr = np.array([_f(r["psnr_vs_full"]) for r in picked], dtype=np.float64)
    at_level = int(np.count_nonzero(psnr >= float(level_db)))
    if psnr.size:
        worst = float(np.min(psnr))
        median = float(np.median(psnr))
    else:
        worst = float("nan")
        median = float("nan")
    under = []
    for row, value in zip(picked, psnr):
        if not (value >= float(level_db)):
            under.append({"view_id": _i(row["view_id"]), "psnr": float(value), "band": row["band"],
                          "hit": _i(row["hit"]), "rung": _i(row["rung"])})
    under.sort(key=lambda u: (_psnr_key(u["psnr"]), u["view_id"]))
    return {
        "views": len(picked),
        "at_level": at_level,
        "worst_db": worst,
        "median_db": median,
        "room_db": worst - float(level_db),
        "under": under,
    }


def _group_numbers(values: List[float]) -> Dict[str, Any]:
    """Views, worst and median PSNR of one group of views (NaN when the group is empty)."""
    if not values:
        return {"views": 0, "worst_db": float("nan"), "median_db": float("nan")}
    arr = np.array(values, dtype=np.float64)
    return {"views": len(values), "worst_db": float(np.min(arr)), "median_db": float(np.median(arr))}


def split_by_hit(rows: Sequence[Dict[str, Any]], arm: str) -> Dict[str, Any]:
    """Numbers of the cache hits (hit == 1) and the cache misses of one arm, and the hit share."""
    picked = _arm_rows(rows, arm)
    hits: List[float] = []
    misses: List[float] = []
    for row in picked:
        target = hits if _i(row["hit"]) == 1 else misses
        target.append(_f(row["psnr_vs_full"]))
    share = (len(hits) / float(len(picked))) if picked else float("nan")
    return {"hit": _group_numbers(hits), "miss": _group_numbers(misses), "hit_share": share}


def rung_numbers(rows: Sequence[Dict[str, Any]], arm: str, const_rung: int, rungs: Iterable[int]) -> Dict[str, Any]:
    """Rung histogram of one arm (every rung in rungs is listed, zero when unused) and counts looser, equal, tighter
    than the constant's rung. A higher rung is a looser stop."""
    picked = _arm_rows(rows, arm)
    counts: Dict[int, int] = {int(k): 0 for k in rungs}
    for row in picked:
        key = _i(row["rung"])
        counts[key] = counts.get(key, 0) + 1
    histogram = {k: counts[k] for k in sorted(counts)}
    const = int(const_rung)
    rung_values = [_i(r["rung"]) for r in picked]
    return {
        "histogram": histogram,
        "distinct": sum(1 for c in histogram.values() if c > 0),
        "looser": sum(1 for v in rung_values if v > const),
        "equal": sum(1 for v in rung_values if v == const),
        "tighter": sum(1 for v in rung_values if v < const),
    }


def const_under_arm_holds(rows: Sequence[Dict[str, Any]], arm: str, const_arm: str, level_db: float) -> int:
    """Views where the arm is at the level or more while the constant is under it (NaN counts as under)."""
    arm_psnr = {_i(r["view_id"]): _f(r["psnr_vs_full"]) for r in _arm_rows(rows, arm)}
    const_psnr = {_i(r["view_id"]): _f(r["psnr_vs_full"]) for r in _arm_rows(rows, const_arm)}
    count = 0
    for vid, value in arm_psnr.items():
        if vid not in const_psnr:
            continue
        if value >= float(level_db) and not (const_psnr[vid] >= float(level_db)):
            count += 1
    return count


def picture_ids(rows: Sequence[Dict[str, Any]], arm: str, const_arm: str, level_db: float,
                max_failed: int) -> Dict[str, Any]:
    """Picture ids: the arm's views under the level (lowest first, at most max_failed), its worst view, its median
    view (the lower middle one when the count is even) and the worst view of the constant."""
    arm_sorted = sorted(((_i(r["view_id"]), _f(r["psnr_vs_full"])) for r in _arm_rows(rows, arm)),
                        key=lambda t: (_psnr_key(t[1]), t[0]))
    const_sorted = sorted(((_i(r["view_id"]), _f(r["psnr_vs_full"])) for r in _arm_rows(rows, const_arm)),
                          key=lambda t: (_psnr_key(t[1]), t[0]))
    under = [vid for vid, value in arm_sorted if not (value >= float(level_db))][:int(max_failed)]
    worst = arm_sorted[0][0] if arm_sorted else None
    median = arm_sorted[(len(arm_sorted) - 1) // 2][0] if arm_sorted else None
    const_worst = const_sorted[0][0] if const_sorted else None
    return {"under": under, "worst": worst, "median": median, "const_worst": const_worst}


def gate_row(scene: str, numbers: Dict[str, Any], min_share: float) -> Dict[str, Any]:
    """One gate row per scene: the share of views at the level, and 1 when that share reaches min_share, else 0."""
    views = int(numbers["views"])
    at_level = int(numbers["at_level"])
    share = (at_level / float(views)) if views else 0.0
    all_views = 1 if (views > 0 and share >= float(min_share)) else 0
    return {"unit": scene, "share_at_level": share, "all_views_at_level": all_views,
            "worst_db": numbers["worst_db"]}
