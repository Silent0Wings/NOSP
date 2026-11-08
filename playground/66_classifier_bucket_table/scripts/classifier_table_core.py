"""
Idea 66: the classifier's picks, keyed by direction cell, on measured per-view costs. No model, no tool, no file.

A cell is one of idea 65's 96 cube-map patches of view directions (table_core.cell_index). Each cell keeps the
classifier pick with the largest total SAH cost over the training views of that cell that picked it. An empty
cell takes the nearest filled cell. A held-out view looks up its direction's cell and gets that cell's candidate.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

_IDEA = Path(__file__).resolve().parents[1]
_playground = _IDEA.parent
# Appended, not inserted: idea 65's folder holds a run_flow.py too, and only its table_core is wanted here.
_table_scripts = _playground / "65_structure_bucket_table" / "scripts"
if str(_table_scripts) not in sys.path:
    sys.path.append(str(_table_scripts))

import table_core as T  # noqa: E402


@dataclass(frozen=True)
class CellTable:
    per_side: int
    candidate_of_cell: np.ndarray  # (cells,) int64 candidate id, every cell filled
    empty_cells: int               # cells with no training view, filled from the nearest filled cell


def cell_of(directions: np.ndarray, per_side: int) -> np.ndarray:
    """(N,) direction cell of each unit direction, in 0 .. FACES * per_side^2 - 1."""
    return T.cell_index(np.asarray(directions, np.float64), per_side)


def fit_cell_candidates(train_cells: np.ndarray, train_picks: np.ndarray, train_sah: np.ndarray,
                        per_side: int) -> CellTable:
    """Reads training rows only. A cell's candidate is the pick with the largest summed SAH cost over the cell's
    training views that picked it. A tie keeps the lower candidate id (candidates are visited in ascending order)."""
    cells = np.asarray(train_cells, np.int64)
    picks = np.asarray(train_picks, np.int64)
    sah = np.asarray(train_sah, np.float64)
    if not (len(cells) == len(picks) == len(sah)) or not len(cells):
        raise ValueError(f"{len(cells)} cells, {len(picks)} picks, {len(sah)} SAH costs: nothing to fit")
    best = np.full(T.FACES * per_side * per_side, -1, np.int64)
    for cell in np.unique(cells):
        inside = cells == cell
        candidates = np.unique(picks[inside])
        totals = np.array([sah[inside & (picks == c)].sum() for c in candidates], np.float64)
        best[cell] = candidates[int(np.argmax(totals))]
    filled = np.flatnonzero(best >= 0)
    empty = np.flatnonzero(best < 0)
    if not filled.size:
        raise ValueError("no training view fills any cell")
    if empty.size:
        centers = T.cell_centers(per_side)
        nearest = np.argmax(centers[empty] @ centers[filled].T, axis=1)
        best[empty] = best[filled[nearest]]
    return CellTable(per_side, best, int(empty.size))


def apply_cell_candidates(table: CellTable, held_cells: np.ndarray) -> np.ndarray:
    """(N,) the candidate each held-out view gets from its cell."""
    return table.candidate_of_cell[np.asarray(held_cells, np.int64)]
