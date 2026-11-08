"""
Idea 69: the onion cache over the classifier's picks, on measured costs. No model, no tool, no file.

The cache holds the classifier's pick for each training view, keyed by that view's pose encoding (training-only
normalisation). A held-out view looks at its k nearest cached views of OTHER directions. It is a hit when all k
carry the same pick and the k-th distance is at most d_max; it then takes that pick. Otherwise it is a miss and
the classifier's own pick is used.

d_max is fitted on an inner cap of training directions (the top fraction by y), with the cache built from the
rest. The chosen value is the largest distance among the inner-cap candidates whose paired direction-bootstrap
upper bound of stored-pick cost / classifier-pick cost, over the inner-cap hits, is at most the limit.

Costs and ratios reuse idea 56's classifier_core, so every ratio is resampled over whole directions with the same
draws as the arms it is compared with. A rejected plane (non-finite cost) scores as the view's SAH cost.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np

import classifier_core as K

CHUNK = 512  # query rows per block, to bound the distance matrix


@dataclass(frozen=True)
class Neighbours:
    kth: np.ndarray    # (Q,) distance to the k-th nearest cached view of another direction; inf when there are fewer
    agree: np.ndarray  # (Q,) True when all k of those cached views carry the same pick and kth is finite
    pick: np.ndarray   # (Q,) the nearest cached view's pick


def sq_distances(queries: np.ndarray, cache: np.ndarray) -> np.ndarray:
    """(Q, C) squared Euclidean distances by expansion, never below zero."""
    q = np.asarray(queries, np.float64)
    c = np.asarray(cache, np.float64)
    d = (q * q).sum(axis=1)[:, None] + (c * c).sum(axis=1)[None, :] - 2.0 * (q @ c.T)
    return np.maximum(d, 0.0)


def neighbours(query_enc: np.ndarray, query_dirs: np.ndarray, cache_enc: np.ndarray, cache_dirs: np.ndarray,
               cache_picks: np.ndarray, k: int) -> Neighbours:
    """The k nearest cached views whose direction differs from the query's, by pose encoding (stable ties)."""
    if int(k) < 1:
        raise ValueError(f"k must be at least 1, got {k}")
    cache_enc = np.asarray(cache_enc, np.float64)
    if len(cache_enc) < int(k):
        raise ValueError(f"a cache of {len(cache_enc)} views cannot give {k} neighbours")
    query_enc = np.asarray(query_enc, np.float64)
    query_dirs = np.asarray(query_dirs, np.int64)
    cache_dirs = np.asarray(cache_dirs, np.int64)
    cache_picks = np.asarray(cache_picks, np.int64)
    kth, agree, pick = [], [], []
    for start in range(0, len(query_enc), CHUNK):
        stop = start + CHUNK
        d = np.sqrt(sq_distances(query_enc[start:stop], cache_enc))
        d[query_dirs[start:stop][:, None] == cache_dirs[None, :]] = np.inf
        order = np.argsort(d, axis=1, kind="stable")[:, :int(k)]
        dist = np.take_along_axis(d, order, axis=1)
        picks = cache_picks[order]
        last = dist[:, int(k) - 1]
        kth.append(last)
        agree.append(np.all(picks == picks[:, :1], axis=1) & np.isfinite(last))
        pick.append(picks[:, 0])
    if not kth:
        return Neighbours(np.zeros(0, np.float64), np.zeros(0, bool), np.zeros(0, np.int64))
    return Neighbours(np.concatenate(kth), np.concatenate(agree), np.concatenate(pick).astype(np.int64))


def hits(nb: Neighbours, d_max: Optional[float]) -> np.ndarray:
    """True where the view is a hit. No d_max (nothing qualified) means no hits at all."""
    if d_max is None:
        return np.zeros(len(nb.kth), bool)
    return nb.agree & (nb.kth <= float(d_max))


def merged_picks(nb: Neighbours, d_max: Optional[float], classifier_picks: np.ndarray) -> np.ndarray:
    """The hit's cached pick where hit, the classifier's pick on a miss."""
    return np.where(hits(nb, d_max), nb.pick, np.asarray(classifier_picks, np.int64)).astype(np.int64)


def scored_cost(costs: np.ndarray, sah: np.ndarray, picks: np.ndarray, views: np.ndarray) -> np.ndarray:
    """costVector of each view under its pick. A non-finite entry (a rejected plane) scores as that view's SAH cost."""
    views = np.asarray(views, np.int64)
    cost = np.asarray(costs, np.float64)[views, np.asarray(picks, np.int64)]
    return np.where(np.isfinite(cost), cost, np.asarray(sah, np.float64)[views])


def inner_cap_directions(dirs: np.ndarray, height: np.ndarray, fraction: float) -> np.ndarray:
    """The top round(fraction * n) training directions by height (at least one), as sorted direction ids.
    `dirs` and `height` are aligned per training view; a direction's height is taken from its first view."""
    ids, first = np.unique(np.asarray(dirs, np.int64), return_index=True)
    level = np.asarray(height, np.float64)[first]
    count = max(1, int(round(float(fraction) * len(ids))))
    order = np.lexsort((ids, -level))  # highest first; equal heights keep the smaller id first
    return np.sort(ids[order[:count]])


def fit_d_max(nb: Neighbours, stored: np.ndarray, classifier: np.ndarray, directions: np.ndarray,
              draws: np.ndarray, level: float, limit: float) -> Optional[float]:
    """The largest distance among the inner-cap candidates whose hits pass the bound.

    The hit set changes only at the distances of unanimous views, so those are the candidates. A candidate d
    keeps the views with agree and kth <= d. Their stored-pick and classifier-pick costs are paired per direction,
    the other views count as zero, and the bootstrap upper bound (`draws` over the inner directions) must be <= limit.
    None when no candidate qualifies, which means no hits."""
    usable = nb.agree & np.isfinite(nb.kth)
    best: Optional[float] = None
    for d in np.unique(nb.kth[usable]):
        hit = usable & (nb.kth <= d)
        with np.errstate(divide="ignore", invalid="ignore"):
            _, _, upper = K.ratio_ci(np.where(hit, stored, 0.0), np.where(hit, classifier, 0.0), directions, draws, level)
        if np.isfinite(upper) and upper <= float(limit):
            best = float(d)
    return best
