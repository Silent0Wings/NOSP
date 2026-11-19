"""
Idea 71: k-means picks one prebuilt structure per region of view directions, on recorded per-view costs.
No model, no tool, no file is read or written here.

The cost table has one column per structure: column 0 is the default SAH tree (the view's sahCost), then the
seven entrants of idea 65. Two choosers see the same training views, keyed by unit direction plus log radius:

    best single  the column with the lowest pooled cost over the training views
    k-means      64 clusters over the training keys; each cluster keeps the column with the lowest pooled
                 cost over its members (an empty cluster keeps the best single)

A held-out view goes to its nearest centre and pays that column's cost. Costs are counted, not timed.

Random draws live only in functions named split_* (PLAYGROUND_RULES.md rule 9); everything else is
deterministic given its inputs.
"""
from __future__ import annotations

from typing import Any, Dict, Tuple

import numpy as np

CHUNK = 256  # rows per block in the distance matrices: bounds memory, not the result


# -- costs, keys and the rows kept -------------------------------------------------------

def clean_table(entrant_costs: np.ndarray, sah: np.ndarray) -> np.ndarray:
    """(N, 1 + E) float64. Column 0 is the view's default SAH cost; the rest are the entrants' measured
    costs. A non-finite entrant entry scores as that view's SAH cost: a structure rejected on a view is
    charged the tree every view can fall back to. The inputs are not changed."""
    sah = np.asarray(sah, dtype=np.float64)
    if not (np.isfinite(sah).all() and np.all(sah > 0.0)):
        raise ValueError("SAH cost must be finite and positive on every view")
    costs = np.array(entrant_costs, dtype=np.float64, copy=True)
    if costs.ndim != 2 or costs.shape[0] != sah.shape[0]:
        raise ValueError(f"entrant costs {costs.shape} do not pair with {sah.shape[0]} SAH costs")
    bad = ~np.isfinite(costs)
    costs[bad] = np.broadcast_to(sah[:, None], costs.shape)[bad]
    return np.concatenate([sah[:, None], costs], axis=1)


def view_keys(directions: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """(N, 4): the unit direction from the target to the eye, then the log radius."""
    directions = np.asarray(directions, dtype=np.float64)
    radii = np.asarray(radii, dtype=np.float64)
    if directions.ndim != 2 or directions.shape[1] != 3 or len(directions) != len(radii):
        raise ValueError("directions must be (N, 3) and pair with N radii")
    if not np.all(radii > 0.0):
        raise ValueError("a view sits on its target: its radius is not positive")
    return np.concatenate([directions, np.log(radii)[:, None]], axis=1)


def direction_keep(total: int, per_shell: int, stride: int) -> np.ndarray:
    """Row indices kept when every `stride`-th direction of each shell is kept. View i is shell * per_shell
    + direction, so a direction keeps its position in every shell. stride 1 keeps every row."""
    if stride < 1:
        raise ValueError(f"stride must be at least 1, got {stride}")
    if per_shell < 1 or total % per_shell:
        raise ValueError(f"{total} views do not split into shells of {per_shell} directions")
    view = np.arange(int(total), dtype=np.int64)
    return np.nonzero((view % per_shell) % stride == 0)[0]


# -- pooled ratio ---------------------------------------------------------------------------

def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline). NaN unless every value is finite and the baseline total is positive."""
    cost = np.asarray(cost, dtype=np.float64)
    baseline = np.asarray(baseline, dtype=np.float64)
    total = float(baseline.sum())
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all() and total > 0.0):
        return float("nan")
    return float(cost.sum() / total)


# -- best single, nearest centres, k-means -----------------------------------------------

def best_single(costs: np.ndarray, train_rows: np.ndarray) -> int:
    """The column with the lowest pooled cost over the training rows; a tie keeps the lower column."""
    costs = np.asarray(costs, dtype=np.float64)
    train = costs[np.asarray(train_rows, dtype=np.int64)]
    if not np.isfinite(train).all():
        raise ValueError("best single needs finite costs on every training view: clean_table first")
    return int(np.argmin(train.sum(axis=0)))


def assign(x: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """(N,) index of the nearest centre of each row."""
    x = np.asarray(x, dtype=np.float64)
    centres = np.asarray(centres, dtype=np.float64)
    out = np.zeros(len(x), dtype=np.int64)
    for start in range(0, len(x), CHUNK):
        block = x[start:start + CHUNK]
        d2 = ((block[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
        out[start:start + CHUNK] = d2.argmin(axis=1)
    return out


def kmeans(x: np.ndarray, centres0: np.ndarray, iters: int) -> Tuple[np.ndarray, np.ndarray]:
    """Lloyd's algorithm from the given starting centres for `iters` rounds. An empty cluster keeps its
    centre. Returns (centres, the nearest final centre of each row)."""
    x = np.asarray(x, dtype=np.float64)
    centres = np.array(centres0, dtype=np.float64, copy=True)
    for _ in range(int(iters)):
        labels = assign(x, centres)
        for j in range(len(centres)):
            member = labels == j
            if member.any():
                centres[j] = x[member].mean(axis=0)
    return centres, assign(x, centres)


def cluster_structures(costs: np.ndarray, labels: np.ndarray, k: int, fallback: int) -> np.ndarray:
    """(k,) each cluster's column: the lowest pooled cost over its member rows (a tie keeps the lower column).
    A cluster with no member takes the fallback column (the best single)."""
    costs = np.asarray(costs, dtype=np.float64)
    labels = np.asarray(labels, dtype=np.int64)
    columns = np.full(int(k), int(fallback), dtype=np.int64)
    for j in range(int(k)):
        member = labels == j
        if member.any():
            columns[j] = int(np.argmin(costs[member].sum(axis=0)))
    return columns


# -- random draws (rule 9: only in split_* functions) ------------------------------------

def split_kmeans_centres(x: np.ndarray, k: int, seed: int) -> np.ndarray:
    """Starting centres: k distinct training rows drawn with the given seed."""
    x = np.asarray(x, dtype=np.float64)
    if k < 1 or k > len(x):
        raise ValueError(f"cannot start {k} clusters from {len(x)} training views")
    rng = np.random.default_rng(int(seed))
    return x[rng.choice(len(x), size=int(k), replace=False)].copy()


# -- time pricing (reported, not gated) ----------------------------------------------------

def time_priced_ratio(km_cost: np.ndarray, picks: np.ndarray, single_cost: np.ndarray, single_column: int,
                      price: np.ndarray) -> float:
    """k-means / best single with each view's counted cost priced at its column's time per unit.
    `price` is (1 + E,), in the same column order as the cost table."""
    price = np.asarray(price, dtype=np.float64)
    if price.ndim != 1 or not (np.isfinite(price).all() and np.all(price > 0.0)):
        raise ValueError("time per unit must be finite and positive for every column")
    picks = np.asarray(picks, dtype=np.int64)
    num = float((np.asarray(km_cost, dtype=np.float64) * price[picks]).sum())
    den = float((np.asarray(single_cost, dtype=np.float64) * price[int(single_column)]).sum())
    if den <= 0.0:
        return float("nan")
    return num / den


# -- one split, one seed --------------------------------------------------------------------

def evaluate(keys: np.ndarray, costs: np.ndarray, directions: np.ndarray, train: np.ndarray, test: np.ndarray,
             seed: int, *, k: int, iters: int) -> Dict[str, Any]:
    """Fit on the training rows only, score the held-out rows. `costs` is clean_table()'s (N, 1 + E) table,
    column 0 the default SAH. `train` and `test` are boolean masks; held-out rows never enter a fit."""
    keys = np.asarray(keys, dtype=np.float64)
    costs = np.asarray(costs, dtype=np.float64)
    directions = np.asarray(directions, dtype=np.int64)
    train = np.asarray(train, dtype=bool)
    test = np.asarray(test, dtype=bool)
    if costs.ndim != 2 or costs.shape[1] < 2:
        raise ValueError("costs must be (N, 1 + E) with the SAH column first")
    if not (np.isfinite(costs).all() and np.all(costs > 0.0)):
        raise ValueError("costs must be finite and positive: clean_table() first")
    if (train & test).any():
        raise ValueError("a view is both training and held-out")
    train_idx, test_idx = np.nonzero(train)[0], np.nonzero(test)[0]
    if len(train_idx) == 0 or len(test_idx) == 0:
        raise ValueError(f"empty part: training {len(train_idx)}, held-out {len(test_idx)}")

    single = best_single(costs, train_idx)
    x = keys[train_idx]
    centres0 = split_kmeans_centres(x, k, seed)
    centres, labels = kmeans(x, centres0, iters)
    columns = cluster_structures(costs[train_idx], labels, k, single)

    pick = columns[assign(keys[test_idx], centres)]
    ct = costs[test_idx]
    rows_n = np.arange(len(test_idx))
    km_cost = ct[rows_n, pick]
    single_cost = ct[:, single]
    sah_cost = ct[:, 0]
    ceiling = ct.min(axis=1)
    return {
        "train_views": int(len(train_idx)), "heldout_views": int(len(test_idx)),
        "single_column": int(single), "empty_clusters": int(k - len(np.unique(labels))),
        "kmeans_vs_single": pooled_ratio(km_cost, single_cost),
        "kmeans_vs_sah": pooled_ratio(km_cost, sah_cost),
        "single_vs_sah": pooled_ratio(single_cost, sah_cost),
        "ceiling_vs_single": pooled_ratio(ceiling, single_cost),
        "ceiling_vs_sah": pooled_ratio(ceiling, sah_cost),
        "picks_by_column": np.bincount(pick, minlength=costs.shape[1]).astype(int).tolist(),
        "rows": {"kmeans_cost": km_cost, "single_cost": single_cost, "picks": pick,
                 "single_column": single, "directions": directions[test_idx]},
    }
