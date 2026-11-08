"""
Idea 70: the owner's combo, on recorded cost vectors. No model, no tool, no file.

Two plane choosers see the same training views, keyed by unit direction from the mean shell-0 position plus
log radius:

    onion    the 5 nearest training views vote for their winning plane; the vote's plane and its agreement
             share and nearest distance are the signals
    k-means  64 clusters over the training keys, each keeping its lowest pooled-cost plane

A view takes the onion's plane when the vote is confident and its nearest training view is close (a hit),
and the k-means plane otherwise. The hit rule (agreement, distance) is chosen on a calibration slice of
training directions that the fit never sees. Held-out views are scored once, with the chosen rule.

Random draws live only in functions named split_* (PLAYGROUND_RULES.md rule 9); everything else is
deterministic given its inputs.
"""
from __future__ import annotations

from typing import Any, Dict, Sequence, Tuple

import numpy as np

CHUNK = 256  # rows per block in the distance matrices: bounds memory, not the result


# -- costs and keys ----------------------------------------------------------------------

def clean_costs(cost_vectors: np.ndarray, sah: np.ndarray) -> np.ndarray:
    """(N, P) float64 measured cost per view and plane. A non-finite entry scores as that view's SAH cost:
    a plane that was rejected on a view is charged the tree every view can fall back to."""
    costs = np.array(cost_vectors, dtype=np.float64, copy=True)
    sah = np.asarray(sah, dtype=np.float64)
    if not (np.isfinite(sah).all() and np.all(sah > 0.0)):
        raise ValueError("SAH cost must be finite and positive on every view")
    bad = ~np.isfinite(costs)
    costs[bad] = np.broadcast_to(sah[:, None], costs.shape)[bad]
    return costs


def view_keys(eye: np.ndarray, shell_zero: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(keys (N, 4), radii (N,)). The target is the mean of the shell-0 eye positions; a key is the unit
    direction from that target to the eye, then the log radius."""
    eye = np.asarray(eye, dtype=np.float64)
    shell_zero = np.asarray(shell_zero, dtype=bool)
    if not shell_zero.any():
        raise ValueError("no view on shell 0, so there is no target to key the views by")
    offset = eye - eye[shell_zero].mean(axis=0)
    radii = np.linalg.norm(offset, axis=1)
    if not np.all(radii > 0.0):
        raise ValueError("a view sits on the target")
    keys = np.concatenate([offset / radii[:, None], np.log(radii)[:, None]], axis=1)
    return keys, radii


def quantile_levels(count: int) -> np.ndarray:
    """count evenly spaced quantile levels ending at 1.0: 1/count, ..., 1."""
    if count < 1:
        raise ValueError("at least one quantile level is needed")
    return np.arange(1, count + 1, dtype=np.float64) / count


# -- neighbours, onion vote, k-means ------------------------------------------------------

def nearest(query: np.ndarray, anchors: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    """(index, distance), each (N, k): the k nearest anchors of each query, nearest first (ties by index)."""
    query = np.asarray(query, dtype=np.float64)
    anchors = np.asarray(anchors, dtype=np.float64)
    if len(anchors) < k:
        raise ValueError(f"{len(anchors)} anchors cannot give {k} neighbours")
    idx = np.zeros((len(query), k), dtype=np.int64)
    dist = np.zeros((len(query), k), dtype=np.float64)
    for start in range(0, len(query), CHUNK):
        block = query[start:start + CHUNK]
        d2 = ((block[:, None, :] - anchors[None, :, :]) ** 2).sum(axis=2)
        order = np.argsort(d2, axis=1, kind="stable")[:, :k]
        idx[start:start + CHUNK] = order
        dist[start:start + CHUNK] = np.sqrt(np.take_along_axis(d2, order, axis=1))
    return idx, dist


def onion_signals(query: np.ndarray, anchors: np.ndarray, anchor_winners: np.ndarray,
                  k: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(plane, agreement share, nearest distance) per query. The plane is the most-voted winner among the k
    nearest anchors; a tie goes to the plane of the nearest voter."""
    idx, dist = nearest(query, anchors, k)
    plane = np.zeros(len(idx), dtype=np.int64)
    agreement = np.zeros(len(idx), dtype=np.float64)
    for row in range(len(idx)):
        voters = np.asarray(anchor_winners)[idx[row]]
        values, counts = np.unique(voters, return_counts=True)
        top = values[counts == counts.max()]
        plane[row] = int(next(v for v in voters if v in top))
        agreement[row] = counts.max() / len(voters)
    return plane, agreement, dist[:, 0]


def assign(x: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """(N,) index of the nearest centre of each row."""
    x = np.asarray(x, dtype=np.float64)
    out = np.zeros(len(x), dtype=np.int64)
    for start in range(0, len(x), CHUNK):
        block = x[start:start + CHUNK]
        d2 = ((block[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        out[start:start + CHUNK] = d2.argmin(axis=1)
    return out


def kmeans(x: np.ndarray, centres0: np.ndarray, iters: int) -> Tuple[np.ndarray, np.ndarray]:
    """Lloyd's algorithm from the given starting centres for `iters` rounds. An empty cluster keeps its
    centre. Returns (centres, assignment of each row to the final centres)."""
    x = np.asarray(x, dtype=np.float64)
    centres = np.array(centres0, dtype=np.float64, copy=True)
    for _ in range(int(iters)):
        labels = assign(x, centres)
        for j in range(len(centres)):
            member = labels == j
            if member.any():
                centres[j] = x[member].mean(axis=0)
    return centres, assign(x, centres)


def cluster_planes(costs: np.ndarray, labels: np.ndarray, k: int, fallback: int) -> np.ndarray:
    """(k,) each cluster's plane: the lowest pooled cost over its member views (ties to the lower index).
    A cluster with no member takes the fallback plane."""
    costs = np.asarray(costs, dtype=np.float64)
    planes = np.full(k, int(fallback), dtype=np.int64)
    for j in range(k):
        member = labels == j
        if member.any():
            planes[j] = int(np.argmin(costs[member].sum(axis=0)))
    return planes


# -- scoring and the hit rule -------------------------------------------------------------

def chosen_costs(costs: np.ndarray, picks: np.ndarray) -> np.ndarray:
    """(N,) cost of each row under its own pick."""
    return np.asarray(costs, dtype=np.float64)[np.arange(len(picks)), np.asarray(picks, dtype=np.int64)]


def pooled_ratio(cost: np.ndarray, sah: np.ndarray) -> float:
    """sum(cost) / sum(sah). NaN unless every cost is finite and the SAH total is positive."""
    cost = np.asarray(cost, dtype=np.float64)
    sah = np.asarray(sah, dtype=np.float64)
    total = float(sah.sum())
    if not (np.isfinite(cost).all() and total > 0.0):
        return float("nan")
    return float(cost.sum() / total)


def hit_mask(agreement: np.ndarray, distance: np.ndarray, agree_min: float, dist_max: float) -> np.ndarray:
    """A hit: the vote is at least agree_min and the nearest training view is at most dist_max away."""
    return (np.asarray(agreement) >= agree_min) & (np.asarray(distance) <= dist_max)


def choose_hit_rule(agreement: np.ndarray, distance: np.ndarray, onion_pick: np.ndarray, kmeans_pick: np.ndarray,
                    costs: np.ndarray, sah: np.ndarray, agreements: Sequence[float],
                    levels: np.ndarray) -> Tuple[float, float, float]:
    """(agreement, distance, pooled ratio) of the rule with the lowest pooled ratio on the calibration views.
    The distances tried are the given quantile levels of the calibration distances. Ties keep the first rule
    tried (agreements in the order given, then distances ascending)."""
    thresholds = np.quantile(np.asarray(distance, dtype=np.float64), levels)
    best = None
    for agree_min in agreements:
        for dist_max in thresholds:
            picks = np.where(hit_mask(agreement, distance, agree_min, dist_max), onion_pick, kmeans_pick)
            ratio = pooled_ratio(chosen_costs(costs, picks), sah)
            if best is None or ratio < best[2]:
                best = (float(agree_min), float(dist_max), ratio)
    if best is None:
        raise ValueError("no hit rule to try")
    return best


# -- random draws (rule 9: only in split_* functions) -------------------------------------

def split_calibration_directions(directions: np.ndarray, fraction: float, seed: int) -> np.ndarray:
    """The calibration directions: round(fraction * count) of the training directions (at least one), drawn
    without replacement with the given seed. Refuses a draw that would leave no direction to fit."""
    unique = np.unique(np.asarray(directions, dtype=np.int64))
    if not 0.0 < float(fraction) < 1.0:
        raise ValueError(f"calibration fraction {fraction} is not in (0, 1)")
    count = max(1, int(round(float(fraction) * len(unique))))
    if count >= len(unique):
        raise ValueError(f"calibration would take all {len(unique)} training directions")
    rng = np.random.default_rng(int(seed))
    return np.sort(rng.choice(unique, size=count, replace=False))


def split_kmeans_centres(x: np.ndarray, k: int, seed: int) -> np.ndarray:
    """Starting centres: k distinct training rows drawn with the given seed."""
    x = np.asarray(x, dtype=np.float64)
    if k < 1 or k > len(x):
        raise ValueError(f"cannot start {k} clusters from {len(x)} training views")
    rng = np.random.default_rng(int(seed))
    return x[rng.choice(len(x), size=int(k), replace=False)].copy()


# -- one split, one seed --------------------------------------------------------------------

def evaluate(keys: np.ndarray, costs: np.ndarray, sah: np.ndarray, directions: np.ndarray, train: np.ndarray,
             test: np.ndarray, seed: int, *, k: int, iters: int, fraction: float, neighbours: int,
             agreements: Sequence[float], quantile_count: int) -> Dict[str, Any]:
    """Fit on the training views, choose the hit rule on the calibration slice, score the held-out views.
    `train` and `test` are boolean masks; held-out views never enter a fit or the rule choice."""
    keys = np.asarray(keys, dtype=np.float64)
    costs = np.asarray(costs, dtype=np.float64)
    sah = np.asarray(sah, dtype=np.float64)
    directions = np.asarray(directions, dtype=np.int64)
    train = np.asarray(train, dtype=bool)
    test = np.asarray(test, dtype=bool)
    if (train & test).any():
        raise ValueError("a view is both training and held-out")

    cal_dirs = split_calibration_directions(directions[train], fraction, seed)
    in_cal = train & np.isin(directions, cal_dirs)
    fit = train & ~in_cal
    fit_idx, cal_idx, test_idx = np.nonzero(fit)[0], np.nonzero(in_cal)[0], np.nonzero(test)[0]
    if min(len(fit_idx), len(cal_idx), len(test_idx)) == 0:
        raise ValueError(f"empty part: fit {len(fit_idx)}, calibration {len(cal_idx)}, held-out {len(test_idx)}")

    anchors = keys[fit_idx]
    winners = costs[fit_idx].argmin(axis=1).astype(np.int64)
    single = int(np.argmin(costs[fit_idx].sum(axis=0)))
    centres0 = split_kmeans_centres(anchors, k, seed)
    centres, labels = kmeans(anchors, centres0, iters)
    planes = cluster_planes(costs[fit_idx], labels, k, single)

    def signals(rows: np.ndarray):
        onion, agree, dist = onion_signals(keys[rows], anchors, winners, neighbours)
        return onion, agree, dist, planes[assign(keys[rows], centres)]

    onion_c, agree_c, dist_c, km_c = signals(cal_idx)
    agree_min, dist_max, cal_ratio = choose_hit_rule(agree_c, dist_c, onion_c, km_c, costs[cal_idx], sah[cal_idx],
                                                     agreements, quantile_levels(quantile_count))
    onion_t, agree_t, dist_t, km_t = signals(test_idx)
    hit = hit_mask(agree_t, dist_t, agree_min, dist_max)
    combo_t = np.where(hit, onion_t, km_t)

    ct, st = costs[test_idx], sah[test_idx]
    combo_cost = chosen_costs(ct, combo_t)
    return {
        "fit_views": int(len(fit_idx)), "calibration_views": int(len(cal_idx)),
        "calibration_directions": int(len(cal_dirs)), "heldout_views": int(len(test_idx)),
        "agreement": agree_min, "distance": dist_max, "calibration_ratio": cal_ratio,
        "single_plane": single, "hit_rate": float(hit.mean()),
        "combo": pooled_ratio(combo_cost, st),
        "onion": pooled_ratio(chosen_costs(ct, onion_t), st),
        "kmeans": pooled_ratio(chosen_costs(ct, km_t), st),
        "single": pooled_ratio(ct[:, single], st),
        "oracle": pooled_ratio(ct.min(axis=1), st),
        "rows": {"combo_cost": combo_cost, "sah": st, "directions": directions[test_idx]},
    }
