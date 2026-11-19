"""
Idea 68: the onion cache, as pure functions. No model, no tool, no file.

A cache holds each training view's depth-2 tree, keyed by where the camera is: the unit direction from
the mesh centre and the log of the camera distance. A held-out view takes its 5 nearest cached keys.
It is a HIT when the nearest key is within d_max and the 5 cached trees all have the same root axis;
then it uses the nearest tree. Otherwise it is a MISS and uses the model's own tree for that view.

Everything here is arithmetic on keys, distances and tree labels. The costs come from nosp_pred_eval,
called by run_flow.py. This module draws no random numbers (rule 9); the cell-cluster bootstrap is imported.
"""
from __future__ import annotations

import math
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np

NEIGHBOURS = 5          # plan: the 5 nearest cached keys
CALIBRATION_FRACTION = 0.15  # plan: 15 % of the training directions calibrate d_max
QUANTILES = 10          # plan: d_max is searched over 10 quantiles of the calibration distances
NO_ROOT = -1            # a cached tree with no root split has no root axis
NO_CI = (float("nan"), float("nan"), float("nan"))


# -- keys -------------------------------------------------------------------------------

def view_keys(unit_dirs: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """(N, 4): the unit direction from the mesh centre, then the log of the camera distance.
    No weight between the two parts: the key is the raw concatenation, which the README states."""
    d = np.asarray(unit_dirs, np.float64)
    r = np.asarray(radii, np.float64).reshape(-1)
    if d.ndim != 2 or d.shape[1] != 3 or len(d) != len(r):
        raise ValueError(f"unit directions {d.shape} and radii {r.shape} do not match")
    if not (np.all(np.isfinite(d)) and np.all(np.isfinite(r)) and np.all(r > 0.0)):
        raise ValueError("a key needs finite directions and positive radii")
    return np.concatenate([d, np.log(r)[:, None]], axis=1)


def root_axis_of(splits: Sequence[Tuple[int, int]]) -> int:
    """The axis of the split at heap node 0, or NO_ROOT. `splits` is (node, axis) pairs."""
    for node, axis in splits:
        if int(node) == 0:
            return int(axis)
    return NO_ROOT


# -- folds ------------------------------------------------------------------------------

def calibration_split(keys: np.ndarray, train_views: Sequence[int],
                      fraction: float = CALIBRATION_FRACTION) -> Tuple[np.ndarray, np.ndarray]:
    """(cache views, calibration views) of the training views. The calibration views are spread evenly
    over the training views ordered by their key (direction, then distance): every ranked view whose
    slot crosses a multiple of 1/fraction. No random draw. Returns floor(fraction * n) calibration views."""
    views = np.asarray(train_views, np.int64)
    if not 0.0 < fraction < 1.0:
        raise ValueError(f"fraction {fraction}: strictly between 0 and 1")
    n = len(views)
    chosen = int(math.floor(fraction * n))
    if chosen < 1 or n - chosen < NEIGHBOURS:
        raise ValueError(f"{n} training views cannot give a calibration slice and {NEIGHBOURS} cached keys")
    key = np.asarray(keys, np.float64)[views]
    order = np.lexsort((key[:, 3], key[:, 2], key[:, 1], key[:, 0]))
    ranked = views[order]
    take = np.array([math.floor((r + 1) * fraction) > math.floor(r * fraction) for r in range(n)], bool)
    calibration = np.sort(ranked[take])
    cache = np.sort(ranked[~take])
    if len(calibration) != chosen:
        raise ValueError("the calibration slice came out the wrong size")  # guards the arithmetic above
    return cache, calibration


# -- lookup -----------------------------------------------------------------------------

def nearest_keys(cache_keys: np.ndarray, query_keys: np.ndarray, k: int = NEIGHBOURS) -> Tuple[np.ndarray, np.ndarray]:
    """((Q, k) cache row of each query's k nearest keys, nearest first; (Q, k) their distances).
    Ties go to the lower cache row."""
    cache = np.asarray(cache_keys, np.float64)
    query = np.asarray(query_keys, np.float64)
    if len(cache) < k:
        raise ValueError(f"{len(cache)} cached keys cannot give {k} neighbours")
    diff = query[:, None, :] - cache[None, :, :]
    dist = np.sqrt((diff * diff).sum(axis=2))
    order = np.argsort(dist, axis=1, kind="stable")[:, :k]
    return order, np.take_along_axis(dist, order, axis=1)


def lookup(cache_keys: np.ndarray, cache_root_axes: Sequence[int], query_keys: np.ndarray,
           d_max: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(hit, source, nearest distance) per query. A hit: the nearest distance is at most d_max and the
    5 neighbours' trees all have the same root axis, not NO_ROOT. `source` is the cache row whose tree
    is used on a hit (the nearest), and -1 on a miss."""
    axes = np.asarray(cache_root_axes, np.int64)
    rows, dist = nearest_keys(cache_keys, query_keys)
    around = axes[rows]
    same = np.all(around == around[:, :1], axis=1) & (around[:, 0] != NO_ROOT)
    hit = same & (dist[:, 0] <= float(d_max))
    source = np.where(hit, rows[:, 0], -1).astype(np.int64)
    return hit, source, dist[:, 0]


def pick_trees(hit: np.ndarray, source: np.ndarray, cache_trees: Sequence[Any],
               model_trees: Sequence[Any]) -> List[Any]:
    """The tree each query uses: the cached tree of its source on a hit, the model's own on a miss."""
    return [cache_trees[int(s)] if bool(h) else m for h, s, m in zip(hit, source, model_trees)]


def quantile_candidates(distances: np.ndarray, count: int = QUANTILES) -> np.ndarray:
    """The `count` quantiles at k / count, k = 1 .. count, of the calibration views' nearest distances.
    Ascending, so a tie in cost keeps the smaller d_max."""
    values = np.asarray(distances, np.float64).reshape(-1)
    if not len(values) or not np.all(np.isfinite(values)):
        raise ValueError("no finite calibration distance to take quantiles of")
    return np.quantile(values, [k / float(count) for k in range(1, count + 1)])


def choose_d_max(candidates: Sequence[float], pooled_costs: Sequence[float]) -> Tuple[int, float]:
    """(index, d_max) of the candidate with the lowest pooled merged cost on the calibration views.
    A tie keeps the lower index. Costs that are not finite never win."""
    if len(candidates) != len(pooled_costs) or not len(candidates):
        raise ValueError("one pooled cost per candidate d_max, and at least one candidate")
    costs = [float(c) if math.isfinite(float(c)) else math.inf for c in pooled_costs]
    best = int(np.argmin(np.asarray(costs, np.float64)))
    if not math.isfinite(costs[best]):
        raise ValueError("no candidate d_max has a finite pooled cost")
    return best, float(candidates[best])


# The cell-cluster bootstrap (split_cell_draws, cell_cluster_ci) is imported from idea 67's tree_table.py
# by run_flow.py; nothing of it is copied here.
