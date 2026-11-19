"""
Idea 65: the direction table, on measured per-view costs. No model, no tool, no file.

A table has one cell per cube-map patch of view directions. Each cell stores the entrant with the lowest
pooled cost over the training views in that cell. A view picks its structure by looking up its direction.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence, Tuple

import numpy as np

FACES = 6


def cell_index(directions: np.ndarray, per_side: int) -> np.ndarray:
    """(N,) cell of each unit direction, in 0 .. FACES * per_side^2 - 1. Face: the dominant axis and its sign."""
    d = np.asarray(directions, np.float64)
    axis = np.argmax(np.abs(d), axis=1)
    rows = np.arange(len(d))
    negative = (d[rows, axis] < 0.0).astype(np.int64)
    u_axis, v_axis = (axis + 1) % 3, (axis + 2) % 3
    dominant = np.abs(d[rows, axis])
    u = np.floor((d[rows, u_axis] / dominant + 1.0) * 0.5 * per_side).astype(np.int64).clip(0, per_side - 1)
    v = np.floor((d[rows, v_axis] / dominant + 1.0) * 0.5 * per_side).astype(np.int64).clip(0, per_side - 1)
    return (axis * 2 + negative) * per_side * per_side + u * per_side + v


def cell_centers(per_side: int) -> np.ndarray:
    """(FACES * per_side^2, 3) unit direction of each cell's centre, in cell_index order."""
    centers = np.zeros((FACES * per_side * per_side, 3), np.float64)
    step = 2.0 / per_side
    for face in range(FACES):
        axis, sign = face // 2, -1.0 if face % 2 else 1.0
        u_axis, v_axis = (axis + 1) % 3, (axis + 2) % 3
        for u in range(per_side):
            for v in range(per_side):
                point = np.zeros(3, np.float64)
                point[axis] = sign
                point[u_axis] = -1.0 + (u + 0.5) * step
                point[v_axis] = -1.0 + (v + 0.5) * step
                centers[face * per_side * per_side + u * per_side + v] = point / np.linalg.norm(point)
    return centers


@dataclass(frozen=True)
class Table:
    per_side: int
    entrant_of_cell: np.ndarray  # (cells,) int64 index into the entrants
    empty_cells: int             # cells with no training view, filled from the nearest cell that has one


def eligible_entrants(costs: np.ndarray, train_rows: np.ndarray) -> np.ndarray:
    """Indices of the entrants with a finite positive cost on every training view."""
    train = np.asarray(costs, np.float64)[train_rows]
    keep = np.nonzero(np.all(np.isfinite(train) & (train > 0.0), axis=0))[0]
    if keep.size == 0:
        raise ValueError("no entrant has a measured cost on every training view")
    return keep


def fit_table(costs: np.ndarray, directions: np.ndarray, train_rows: np.ndarray, per_side: int) -> Table:
    """Reads training rows only. A cell's entry is its lowest pooled cost; ties keep the lower entrant index."""
    allowed = eligible_entrants(costs, train_rows)
    cells = cell_index(np.asarray(directions)[train_rows], per_side)
    train = np.asarray(costs, np.float64)[train_rows]
    count = FACES * per_side * per_side
    entrant = np.full(count, -1, np.int64)
    for cell in np.unique(cells):
        pooled = train[cells == cell][:, allowed].sum(axis=0)
        entrant[cell] = allowed[int(np.argmin(pooled))]
    filled = np.nonzero(entrant >= 0)[0]
    empty = np.nonzero(entrant < 0)[0]
    if empty.size:
        centers = cell_centers(per_side)
        nearest = np.argmax(centers[empty] @ centers[filled].T, axis=1)
        entrant[empty] = entrant[filled[nearest]]
    return Table(per_side, entrant, int(empty.size))


def apply_table(table: Table, costs: np.ndarray, directions: np.ndarray, rows: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(cost of each row under the table, the entrant each row picked)."""
    picks = table.entrant_of_cell[cell_index(np.asarray(directions)[rows], table.per_side)]
    return np.asarray(costs, np.float64)[rows, picks], picks


def best_single(costs: np.ndarray, train_rows: np.ndarray) -> int:
    """The entrant with the lowest pooled cost over the training views."""
    allowed = eligible_entrants(costs, train_rows)
    pooled = np.asarray(costs, np.float64)[train_rows][:, allowed].sum(axis=0)
    return int(allowed[int(np.argmin(pooled))])


def oracle_costs(costs: np.ndarray, rows: np.ndarray, allowed: Sequence[int]) -> np.ndarray:
    """The cheapest allowed entrant per view: the ceiling of any per-view choice, on the views it is scored on."""
    return np.asarray(costs, np.float64)[rows][:, list(allowed)].min(axis=1)
