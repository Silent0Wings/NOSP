"""
Idea 67: the model-tree table, pure functions. No model, no tool, no file. Idea 68 imports this module.

A table holds one depth-2 tree per direction cell (idea 65's 96 cube-map cells). A cell's tree is the
candidate with the lowest pooled cost over the training views of that cell. A held-out view copies the
tree of its cell. A cell with no candidate takes the tree of the nearest cell that has one.

The bootstrap resamples whole direction cells, so the views of one cell are not treated as independent.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class Ci:
    ratio: float   # the pooled ratio on all the views
    low: float     # lower end of the percentile bootstrap interval
    high: float    # upper end


def split_cell_draws(n_cells: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, n_cells) cell positions drawn with replacement, reproducible from `seed`. Rule 9 keeps
    random draws in functions named split_*: these choose which measured cells a resample holds, never a cost."""
    if int(n_cells) < 1 or int(resamples) < 1:
        raise ValueError(f"cannot bootstrap {n_cells} cells {resamples} times")
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_cells), size=(int(resamples), int(n_cells)))


def pooled_ratio(cost: Sequence[float], sah: Sequence[float]) -> float:
    """sum(cost) / sum(sah) over the same views."""
    cost = np.asarray(cost, np.float64)
    sah = np.asarray(sah, np.float64)
    if cost.shape != sah.shape or cost.size == 0:
        raise ValueError(f"{cost.size} costs and {sah.size} SAH costs: the ratio needs the same non-empty views")
    total = float(sah.sum())
    if not total > 0.0:
        raise ValueError("the SAH costs sum to zero or less")
    return float(cost.sum()) / total


def cell_cluster_ci(cost: Sequence[float], sah: Sequence[float], cells: Sequence[int], draws: np.ndarray,
                    level: float) -> Ci:
    """The pooled ratio and its percentile bootstrap CI, resampling whole direction cells. `draws` holds
    positions 0 .. K-1 of the K distinct cells in `cells` (split_cell_draws(K, ...)). Each resample keeps a
    cell's views together: its cost and its SAH cost are counted as many times as it was drawn."""
    cost = np.asarray(cost, np.float64)
    sah = np.asarray(sah, np.float64)
    cells = np.asarray(cells, np.int64)
    if cost.ndim != 1 or cost.size == 0 or not (cost.shape == sah.shape == cells.shape):
        raise ValueError("cost, sah and cells must be one-dimensional and the same non-empty length")
    if not (np.all(np.isfinite(cost)) and np.all(np.isfinite(sah))):
        raise ValueError("non-finite cost: nothing to bootstrap")
    if not 0.0 < float(level) < 1.0:
        raise ValueError(f"level {level} is not a probability strictly between 0 and 1")
    ids, position = np.unique(cells, return_inverse=True)
    draws = np.asarray(draws, np.int64)
    if draws.ndim != 2 or draws.shape[1] != len(ids):
        raise ValueError(f"draws cover {draws.shape[1] if draws.ndim == 2 else '?'} cells, the views have {len(ids)}")
    if draws.size and (draws.min() < 0 or draws.max() >= len(ids)):
        raise ValueError("a draw names a cell position outside the cells")
    cost_sum = np.bincount(position, weights=cost, minlength=len(ids))
    sah_sum = np.bincount(position, weights=sah, minlength=len(ids))
    counts = np.zeros((draws.shape[0], len(ids)), np.float64)
    np.add.at(counts, (np.repeat(np.arange(draws.shape[0]), draws.shape[1]), draws.ravel()), 1.0)
    numer = counts @ cost_sum
    denom = counts @ sah_sum
    if not np.all(denom > 0.0):
        raise ValueError("a resample has no SAH cost")
    ratios = numer / denom
    tail = (1.0 - float(level)) / 2.0
    return Ci(pooled_ratio(cost, sah), float(np.quantile(ratios, tail)), float(np.quantile(ratios, 1.0 - tail)))


def best_index(pooled: Sequence[float]) -> int:
    """The index of the lowest pooled cost; a tie keeps the lower index. Refuses an empty or non-finite list."""
    values = np.asarray(pooled, np.float64)
    if values.size == 0 or not np.all(np.isfinite(values)):
        raise ValueError("no finite pooled cost to choose from")
    return int(np.argmin(values))


def nearest_source(centers: np.ndarray, filled: Sequence[bool]) -> np.ndarray:
    """(cells,) the cell each cell takes its candidate from: itself when it is filled, else the filled cell
    whose centre is nearest (a tie keeps the lower index). `centers` are unit directions, one per cell."""
    centers = np.asarray(centers, np.float64)
    filled = np.asarray(filled, bool)
    if centers.shape[0] != filled.shape[0]:
        raise ValueError(f"{centers.shape[0]} centres for {filled.shape[0]} cells")
    if not filled.any():
        raise ValueError("no cell has a candidate tree: nothing to fill the table with")
    source = np.arange(centers.shape[0])
    idx = np.nonzero(filled)[0]
    empty = np.nonzero(~filled)[0]
    if empty.size:
        nearest = np.argmax(centers[empty] @ centers[idx].T, axis=1)
        source[empty] = idx[nearest]
    return source
