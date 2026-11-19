"""
Idea 56: the arithmetic of the gate, on measured per-view costs. No model, no tool, no file but a pose dump.

A view is shell * directions + direction (OrbitRig), so one direction appears once per shell. Views of
one direction are not independent samples, so the bootstrap resamples whole directions, and every arm
is resampled with the same draws so that a ratio stays paired.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

Ci = Tuple[float, float, float]  # (pooled ratio, CI low, CI high)
NO_CI: Ci = (float("nan"), float("nan"), float("nan"))


def direction_ids(views: np.ndarray, directions: int) -> np.ndarray:
    return np.asarray(views, np.int64) % int(directions)


def shell_ids(views: np.ndarray, directions: int) -> np.ndarray:
    return np.asarray(views, np.int64) // int(directions)


def shared_directions(train_rows: np.ndarray, heldout_rows: np.ndarray, directions: int) -> List[int]:
    """Directions on both sides of a split. Non-empty means the held-out views are not unseen directions."""
    return sorted(int(d) for d in set(direction_ids(train_rows, directions)) & set(direction_ids(heldout_rows, directions)))


def read_dump_directions(path: Path, directions: int) -> np.ndarray:
    """(directions, 3) unit directions of a nosp_datagen --dump-poses file, from its first shell."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    if len(rows) < directions:
        raise ValueError(f"{path} has {len(rows)} poses, expected at least {directions}")
    rel = np.array([[float(r[p]) - float(r[t]) for p, t in (("px", "tx"), ("py", "ty"), ("pz", "tz"))] for r in rows[:directions]])
    return rel / np.linalg.norm(rel, axis=1, keepdims=True)


def nearest_angles_deg(directions: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """Each direction's angle to its nearest reference direction."""
    return np.degrees(np.arccos(np.clip((np.asarray(directions) @ np.asarray(reference).T).max(axis=1), -1.0, 1.0)))


def split_bootstrap_draws(clusters: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, clusters) direction positions, drawn with replacement. Rule 9 keeps random draws in
    functions named split*: these pick which measured directions a resample holds, never a cost."""
    if clusters < 1 or resamples < 1:
        raise ValueError(f"cannot bootstrap {clusters} directions {resamples} times")
    return np.random.default_rng(seed).integers(0, clusters, size=(resamples, clusters))


def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline). NaN, which no criterion accepts, unless every value is finite."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all()) or baseline.sum() <= 0.0:
        return float("nan")
    return float(cost.sum() / baseline.sum())


def ratio_ci(cost: np.ndarray, baseline: np.ndarray, directions: np.ndarray, draws: np.ndarray, level: float) -> Ci:
    """The pooled ratio and its percentile bootstrap CI over whole directions."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    if not len(cost) == len(baseline) == len(directions):
        raise ValueError(f"{len(cost)} costs, {len(baseline)} baselines, {len(directions)} directions")
    point = pooled_ratio(cost, baseline)
    if not np.isfinite(point):
        return NO_CI
    ids, position = np.unique(directions, return_inverse=True)
    if draws.shape[1] != len(ids):
        raise ValueError(f"draws cover {draws.shape[1]} directions, the views have {len(ids)}")
    summed_cost = np.bincount(position, cost, len(ids))
    summed_baseline = np.bincount(position, baseline, len(ids))
    resampled = summed_cost[draws].sum(axis=1) / summed_baseline[draws].sum(axis=1)
    tail = 100.0 * (1.0 - level) / 2.0
    return point, float(np.percentile(resampled, tail)), float(np.percentile(resampled, 100.0 - tail))


def _column(views: Mapping[str, Mapping[str, float]], order: Sequence[int], key: str) -> np.ndarray:
    return np.array([float(views[str(v)][key]) for v in order], np.float64)


def measure_split(arms: Mapping[str, Mapping], split: str, seeds: Sequence[Any], directions: int, *,
                  resamples: int, seed: int, level: float) -> Dict[str, Any]:
    """Every ratio of one split, from the measured rows in arms.json. Nothing here chooses anything."""
    order = sorted(int(v) for v in arms[f"{split}_constant"]["views"])
    views = np.array(order, np.int64)
    dirs, shells = direction_ids(views, directions), shell_ids(views, directions)
    constant_views, oracle_views = arms[f"{split}_constant"]["views"], arms[f"{split}_oracle"]["views"]
    constant, oracle = _column(constant_views, order, "cost"), _column(oracle_views, order, "cost")
    sah = _column(constant_views, order, "sah")
    draws = split_bootstrap_draws(len(np.unique(dirs)), resamples, seed)
    labels = sorted(int(s) for s in np.unique(shells))
    measured: Dict[str, Any] = {"views": len(order), "directions": draws.shape[1], "shells": labels,
                                "constant_vs_sah": ratio_ci(constant, sah, dirs, draws, level),
                                "oracle_vs_sah": ratio_ci(oracle, sah, dirs, draws, level),
                                "sah_share_per_shell": [float(sah[shells == s].sum() / sah.sum()) for s in labels],
                                "constant_vs_sah_per_shell": [pooled_ratio(constant[shells == s], sah[shells == s]) for s in labels],
                                "seeds": {}}
    for one in seeds:
        rows = arms[f"{split}_seed{one}_classifier"]["views"]
        cost = _column(rows, order, "cost")
        measured["seeds"][str(one)] = {"vs_sah": ratio_ci(cost, sah, dirs, draws, level),
                                       "vs_constant": ratio_ci(cost, constant, dirs, draws, level),
                                       "per_shell": [pooled_ratio(cost[shells == s], sah[shells == s]) for s in labels],
                                       "rejected_picks": int(sum(float(rows[str(v)]["degenerate"]) > 0 for v in order))}
    return measured


def gate_rows(measured: Mapping[str, Any], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """One row per seed, from the gate split alone."""
    rows = []
    for one in seeds:
        point, _, upper = measured["seeds"][str(one)]["vs_sah"]
        constant_upper = measured["seeds"][str(one)]["vs_constant"][2]
        rows.append({"unit": str(one), "ratio_vs_sah": point, "ratio_vs_sah_ci_upper": upper,
                     "ratio_vs_constant_ci_upper": constant_upper})
    return rows
