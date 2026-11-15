"""
Idea 128: idea 71's swap with idea 65's direction-cell keying in place of k-means on position.
No model, no tool, no file is written here. Random draws: none (the table is fitted by counting).

Idea 71 picks one prebuilt structure per k-means region of view positions. Here a view picks its structure by the
cube-map cell of its unit direction (idea 65's table_core): each cell keeps the column with the lowest pooled cost
over the training views in that cell. Columns are idea 71's: column 0 is the default SAH tree, then the seven
entrants. Idea 71's clean_table, direction_keep and idea 65's table_core are loaded by path, never copied.

    best single  the column with the lowest pooled cost over the training views (same as idea 71)
    table        cells fitted on the training views only; a held-out view takes its cell's column
    oracle       the cheapest column per held-out view: the ceiling of any per-view choice

Costs are counted, not timed.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
REPO = IDEA.parents[1]

_CORE_PATHS = {
    "idea71_swap_core": "playground/71_structure_kmeans_swap/scripts/swap_core.py",
    "idea65_table_core": "playground/65_structure_bucket_table/scripts/table_core.py",
}


def _load(name: str, rel: str):
    """Import a file of another idea under a private name (the way idea 126 loads idea 95's size_core)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


SWAP = _load("idea71_swap_core", _CORE_PATHS["idea71_swap_core"])   # clean_table, direction_keep
TABLE = _load("idea65_table_core", _CORE_PATHS["idea65_table_core"])  # cell_index, fit_table, apply_table, ...


def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline). NaN unless every value is finite and the baseline total is positive."""
    cost = np.asarray(cost, dtype=np.float64)
    baseline = np.asarray(baseline, dtype=np.float64)
    total = float(baseline.sum())
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all() and total > 0.0):
        return float("nan")
    return float(cost.sum() / total)


def cell_usage(table: Any, directions: np.ndarray, train_idx: np.ndarray, test_idx: np.ndarray) -> Dict[str, Any]:
    """How the cells were used: cells with training views, views per such cell, and held-out lookups that land in a
    cell with no training view (those take the nearest filled cell's column, by idea 65's fit)."""
    train_cells = TABLE.cell_index(np.asarray(directions)[train_idx], table.per_side)
    filled, counts = np.unique(train_cells, return_counts=True)
    held_cells = np.unique(TABLE.cell_index(np.asarray(directions)[test_idx], table.per_side))
    return {
        "cells_total": int(len(table.entrant_of_cell)),
        "cells_with_training_views": int(len(filled)),
        "empty_cells": int(table.empty_cells),
        "views_per_cell_min": int(counts.min()),
        "views_per_cell_median": float(np.median(counts)),
        "views_per_cell_max": int(counts.max()),
        "cells_used_by_heldout": int(len(held_cells)),
        "heldout_cells_unseen_in_training": int(len(np.setdiff1d(held_cells, filled))),
    }


def evaluate(costs: np.ndarray, directions: np.ndarray, direction_ids: np.ndarray, train: np.ndarray,
             test: np.ndarray, *, per_side: int) -> Dict[str, Any]:
    """Fit on the training rows only, score the held-out rows. `costs` is SWAP.clean_table()'s (N, 1 + E) table,
    column 0 the default SAH. `directions` is (N, 3) unit directions; `direction_ids` (N,) names each view's
    direction for the bootstrap (whole directions are resampled). `train` and `test` are boolean masks."""
    costs = np.asarray(costs, dtype=np.float64)
    directions = np.asarray(directions, dtype=np.float64)
    direction_ids = np.asarray(direction_ids, dtype=np.int64)
    train = np.asarray(train, dtype=bool)
    test = np.asarray(test, dtype=bool)
    if costs.ndim != 2 or costs.shape[1] < 2:
        raise ValueError("costs must be (N, 1 + E) with the SAH column first")
    if directions.shape != (costs.shape[0], 3) or direction_ids.shape != (costs.shape[0],):
        raise ValueError("directions must be (N, 3) and direction_ids (N,) with N the number of views")
    if not (np.isfinite(costs).all() and np.all(costs > 0.0)):
        raise ValueError("costs must be finite and positive: clean_table() first")
    if (train & test).any():
        raise ValueError("a view is both training and held-out")
    train_idx, test_idx = np.nonzero(train)[0], np.nonzero(test)[0]
    if len(train_idx) == 0 or len(test_idx) == 0:
        raise ValueError(f"empty part: training {len(train_idx)}, held-out {len(test_idx)}")

    single = TABLE.best_single(costs, train_idx)
    table = TABLE.fit_table(costs, directions, train_idx, per_side)
    table_cost, picks = TABLE.apply_table(table, costs, directions, test_idx)
    allowed = TABLE.eligible_entrants(costs, train_idx)
    oracle = TABLE.oracle_costs(costs, test_idx, allowed)

    ct = costs[test_idx]
    single_cost = ct[:, single]
    sah_cost = ct[:, 0]
    return {
        "train_views": int(len(train_idx)), "heldout_views": int(len(test_idx)),
        "single_column": int(single),
        "table_vs_single": pooled_ratio(table_cost, single_cost),
        "table_vs_sah": pooled_ratio(table_cost, sah_cost),
        "single_vs_sah": pooled_ratio(single_cost, sah_cost),
        "oracle_vs_single": pooled_ratio(oracle, single_cost),
        "oracle_vs_sah": pooled_ratio(oracle, sah_cost),
        "picks_by_column": np.bincount(picks, minlength=costs.shape[1]).astype(int).tolist(),
        **cell_usage(table, directions, train_idx, test_idx),
        "rows": {"table_cost": table_cost, "single_cost": single_cost, "picks": picks,
                 "single_column": single, "directions": direction_ids[test_idx]},
    }
