"""
Idea 85 (does idea 75's gain depend on the scene type?): the pure rules of the flow. Arrays in, numbers out; no
binaries, no data, no import of another idea. Plan: .ignore/implementation/plan_root_bvh_scene_type.md.

A mesh is new when idea 78 did not use it. The statistic of a category is the median of its meshes' time ratios divided
by the median over the single-object meshes; below 1 means the category gains more.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Set, Tuple

import numpy as np


def select_new_meshes(manifest: Sequence[Mapping[str, Any]], used_names: Set[str], used_uids: Set[str],
                      categories: Sequence[str], per_category: int,
                      mesh_dir: str) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, int]]:
    """(name -> {category, path, sha256, triangles, uid}, category -> how many it is short). Per category, the first
    `per_category` new meshes by uid. A mesh is old by file name or by uid, so an object filed under another type stays
    old. The fetcher's manifest order plays no part."""
    table: Dict[str, Dict[str, Any]] = {}
    short: Dict[str, int] = {}
    for category in categories:
        new = sorted((e for e in manifest if e["category"] == category and Path(e["file"]).stem not in used_names
                      and e["uid"] not in used_uids), key=lambda e: e["uid"])
        for e in new[:per_category]:
            name = Path(e["file"]).stem
            table[name] = {"category": category, "path": f"{mesh_dir}/{e['file']}", "sha256": e["obj_sha256"],
                           "triangles": int(e["triangles"]), "uid": e["uid"], "source": "85"}
        if len(new) < per_category:
            short[category] = per_category - len(new)
    return table, short


def cheapest_per_category(table: Mapping[str, Mapping[str, Any]], categories: Sequence[str]) -> List[str]:
    """The mesh with the fewest triangles of each category that has one; ties by name."""
    out: List[str] = []
    for category in categories:
        names = [n for n, e in table.items() if e["category"] == category]
        if names:
            out.append(min(names, key=lambda n: (table[n]["triangles"], n)))
    return out


def median_ratio_statistic(category_values: Sequence[float], single_values: Sequence[float],
                           category_draws: np.ndarray, single_draws: np.ndarray, level: float) -> Dict[str, float]:
    """median(category) / median(single objects), and its percentile bootstrap CI. `*_draws` are (resamples, meshes)
    positions into the matching values, drawn elsewhere. NaN, which no criterion accepts, unless every value is finite."""
    cat, single = np.asarray(category_values, np.float64), np.asarray(single_values, np.float64)
    if cat.size == 0 or single.size == 0 or not (np.isfinite(cat).all() and np.isfinite(single).all()):
        nan = float("nan")
        return {"median_category": nan, "median_singles": nan, "ratio": nan, "ci_lower": nan, "ci_upper": nan}
    if category_draws.shape[0] != single_draws.shape[0]:
        raise ValueError(f"{category_draws.shape[0]} category resamples, {single_draws.shape[0]} single-object resamples")
    if category_draws.shape[1] != cat.size or single_draws.shape[1] != single.size:
        raise ValueError("the draws do not cover the values")
    resampled = np.median(cat[category_draws], axis=1) / np.median(single[single_draws], axis=1)
    tail = 100.0 * (1.0 - float(level)) / 2.0
    lower, upper = np.percentile(resampled, [tail, 100.0 - tail])
    median_cat, median_single = float(np.median(cat)), float(np.median(single))
    return {"median_category": median_cat, "median_singles": median_single, "ratio": median_cat / median_single,
            "ci_lower": float(lower), "ci_upper": float(upper)}
