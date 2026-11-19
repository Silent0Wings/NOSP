"""
Idea 73: the direction-distance table, pure functions on measured costs. No binary, no model, no file but the data.

A table has one entry per key. A key is a cube-map cell of the unit direction (6 faces x 4 x 4 = 96 cells, idea 65's
cell_index) combined with a band of the view's shell:

    mode "cell_band"   key = cell x 3 bands: shell 0, shell 1, shells 2-5          (the gated table, 288 keys)
    mode "cell"        key = cell                                                     (direction-only, idea 57's form)
    mode "cell_shell"  key = cell x 6 shells                                          (the six-band table, 576 keys)

Pooled costs substitute the default SAH tree for a rejected (+inf) cell on each row, exactly as scored_cost does, so
a candidate rejected on some views is charged SAH there and is not masked out. A candidate rejected on every row of
the set is left out. Each key's entry is the candidate with the lowest pooled cost over the FIT rows in that key.
An empty key (no fit row, or every candidate left out) is filled by one of two rules, chosen on the inner cap:

    "nearest"   the filled key of the same band whose cube cell centre is nearest (largest dot product; ties keep
                the smaller key index), or
    "constant"  the best single candidate of the fit rows.

choose_fill scores both on the inner cap (fit table only, the cap is never read) and keeps the lower pooled cost; a
tie keeps "nearest". The table is then refitted on all training rows with that rule. A picked candidate that is
rejected on a cap view scores as the view's default SAH tree (row_costs), as idea 69's cache does.

Cell indexing is idea 65's table_core.cell_index, loaded by path (its name would clash with this module), and its
file's sha256 is checked by run_flow before use.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np

PLAYGROUND = Path(__file__).resolve().parents[2]
CELL_SOURCE = PLAYGROUND / "65_structure_bucket_table" / "scripts" / "table_core.py"
# sha256 of CELL_SOURCE, recorded by hand from `sha256sum`. Empty means not recorded: run_flow then ends INCOMPLETE.
CELL_SOURCE_PIN = "6306269539ce0491d8fadb0e6b747bf62f1acd8c7a9112b100377e9cbaa21f92"

PER_SIDE = 4
FACES = 6
CELLS = FACES * PER_SIDE * PER_SIDE
SHELLS = 6
BAND_OF_SHELL = np.array([0, 1, 2, 2, 2, 2], np.int64)  # shell 0 | shell 1 | shells 2-5
BANDS = 3
MODES: Dict[str, int] = {"cell_band": BANDS, "cell": 1, "cell_shell": SHELLS}
FILLS = ("nearest", "constant")

_cell_module = None


def cell_source_problem() -> Optional[str]:
    """None when CELL_SOURCE matches CELL_SOURCE_PIN; otherwise the reason (run_flow ends INCOMPLETE on it)."""
    if not CELL_SOURCE.is_file():
        return f"{CELL_SOURCE} is missing"
    digest = hashlib.sha256(CELL_SOURCE.read_bytes()).hexdigest()
    if not CELL_SOURCE_PIN:
        return f"{CELL_SOURCE.name} sha256 {digest} is not recorded in CELL_SOURCE_PIN yet"
    if digest != CELL_SOURCE_PIN:
        return f"{CELL_SOURCE.name} sha256 {digest}, pinned {CELL_SOURCE_PIN}"
    return None


def _cells():
    """Idea 65's module, loaded by path under its own name, so this module's name stays free."""
    global _cell_module
    if _cell_module is None:
        spec = importlib.util.spec_from_file_location("idea65_table_core", CELL_SOURCE)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {CELL_SOURCE}")
        module = importlib.util.module_from_spec(spec)
        # Register before executing: dataclasses look the defining module up in sys.modules while the body runs.
        sys.modules[spec.name] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(spec.name, None)
            raise
        _cell_module = module
    return _cell_module


def cube_cell(directions: np.ndarray) -> np.ndarray:
    """(N,) cube cell of each unit direction, 0 .. 95 (idea 65's cell_index with per_side 4)."""
    return np.asarray(_cells().cell_index(np.asarray(directions, np.float64), PER_SIDE), np.int64)


def cell_centres() -> np.ndarray:
    """(96, 3) unit direction of each cell's centre, in cell order."""
    return np.asarray(_cells().cell_centers(PER_SIDE), np.float64)


def key_of(directions: np.ndarray, shell_ids: np.ndarray, mode: str) -> np.ndarray:
    """(N,) key of each view under `mode`: key = cell * bands + band, with bands from the mode."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; expected one of {tuple(MODES)}")
    cells = cube_cell(directions)
    shells = np.asarray(shell_ids, np.int64)
    if mode == "cell_band":
        band = BAND_OF_SHELL[shells]
    elif mode == "cell_shell":
        band = shells
    else:
        band = np.zeros(len(shells), np.int64)
    return cells * MODES[mode] + band


def key_count(mode: str) -> int:
    return CELLS * MODES[mode]


def key_cell_and_band(mode: str) -> Tuple[np.ndarray, np.ndarray]:
    """For every key of `mode`: its cube cell and its band."""
    keys = np.arange(key_count(mode), dtype=np.int64)
    return keys // MODES[mode], keys % MODES[mode]


# -- costs -------------------------------------------------------------------------------------------

def row_costs(cost: np.ndarray, sah: np.ndarray, rows: np.ndarray, picks: np.ndarray) -> np.ndarray:
    """Per-row cost of a pick; a rejected (non-finite) entry scores as that row's SAH tree."""
    rows = np.asarray(rows, np.int64)
    got = np.asarray(cost, np.float64)[rows, np.asarray(picks, np.int64)]
    return np.where(np.isfinite(got), got, np.asarray(sah, np.float64)[rows])


def _with_sah(cost: np.ndarray, sah: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """(rows, candidates) costs of `rows` with the SAH tree substituted for every rejected cell."""
    rows = np.asarray(rows, np.int64)
    block = np.asarray(cost, np.float64)[rows]
    return np.where(np.isfinite(block), block, np.asarray(sah, np.float64)[rows][:, None])


def best_constant(cost: np.ndarray, rows: np.ndarray, sah: np.ndarray) -> Optional[int]:
    """The candidate with the lowest pooled cost over `rows`, a rejected cell costing SAH on its row.

    A candidate rejected on every row of `rows` is left out. None when no candidate is left."""
    rows = np.asarray(rows, np.int64)
    pooled = _with_sah(cost, sah, rows).sum(axis=0)
    usable = np.isfinite(np.asarray(cost, np.float64)[rows]).any(axis=0)
    if not usable.any():
        return None
    return int(np.argmin(np.where(usable, pooled, np.inf)))


def oracle_costs(cost: np.ndarray, sah: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """The cheapest finite candidate per row (SAH where every candidate is rejected): the ceiling of a per-view choice."""
    rows = np.asarray(rows, np.int64)
    block = np.asarray(cost, np.float64)[rows]
    best = np.where(np.isfinite(block), block, np.inf).min(axis=1)
    return np.where(np.isfinite(best), best, np.asarray(sah, np.float64)[rows])


# -- fit and fill ------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Table:
    mode: str
    entry: np.ndarray       # (keys,) candidate index for every key (-1 never remains after a fit)
    filled: np.ndarray      # (keys,) True where the key had no fit row and was filled
    fill: str               # "nearest" or "constant": the rule that filled the empty keys
    constant: Optional[int]  # the best single candidate of the fit rows (the "constant" fill)


def fit_table(cost: np.ndarray, sah: np.ndarray, keys: np.ndarray, rows: np.ndarray, mode: str, fill: str,
              constant: Optional[int] = None) -> Table:
    """Table from FIT rows only. `keys` is the key of every view (key_of); `rows` are the fit rows.

    Reads cost[rows], sah[rows] and keys[rows] only. Raises when no candidate is usable at all."""
    if fill not in FILLS:
        raise ValueError(f"fill must be one of {FILLS}, got {fill!r}")
    rows = np.asarray(rows, np.int64)
    keys = np.asarray(keys, np.int64)
    cost = np.asarray(cost, np.float64)
    count = key_count(mode)
    entry = np.full(count, -1, np.int64)
    if constant is None:
        constant = best_constant(cost, rows, sah)
    if constant is None:
        raise ValueError("no candidate is usable over the fit rows (every candidate is rejected on every row)")
    row_key = keys[rows]
    order = np.argsort(row_key, kind="stable")
    sorted_keys, sorted_rows = row_key[order], rows[order]
    for key in np.unique(sorted_keys):
        members = sorted_rows[sorted_keys == key]
        pooled = _with_sah(cost, sah, members).sum(axis=0)
        usable = np.isfinite(cost[members]).any(axis=0)
        if usable.any():
            entry[key] = int(np.argmin(np.where(usable, pooled, np.inf)))
    filled = entry < 0
    if fill == "constant":
        entry[filled] = constant
    else:
        entry = _nearest_fill(entry, mode, constant)
    return Table(mode, entry, filled, fill, int(constant))


def _nearest_fill(entry: np.ndarray, mode: str, constant: int) -> np.ndarray:
    """Each empty key takes the entry of the nearest filled cell in its own band; with no filled cell in the band,
    the best constant. Nearest = largest dot product of cell centres; ties keep the smaller key index."""
    out = entry.copy()
    cell, band = key_cell_and_band(mode)
    centres = cell_centres()
    filled_keys = np.nonzero(entry >= 0)[0]
    for key in np.nonzero(entry < 0)[0]:
        same = filled_keys[band[filled_keys] == band[key]]
        if same.size == 0:
            out[key] = constant
            continue
        similarity = centres[cell[same]] @ centres[cell[key]]
        best = same[int(np.argmax(similarity))]
        out[key] = entry[best]
    return out


def choose_fill(cost: np.ndarray, sah: np.ndarray, keys: np.ndarray, fit_rows: np.ndarray,
                inner_rows: np.ndarray, mode: str) -> Tuple[str, Dict[str, float]]:
    """The fill rule with the lower pooled cost on the INNER CAP, from a table fitted on fit_rows.

    Returns (rule, {"nearest": pooled, "constant": pooled}). Ties keep "nearest". Only fit_rows build the tables and
    only inner_rows are scored; no cap view is read here."""
    constant = best_constant(cost, fit_rows, sah)
    if constant is None:
        raise ValueError("no candidate is usable over the fit rows (every candidate is rejected on every row)")
    pooled: Dict[str, float] = {}
    for rule in FILLS:
        table = fit_table(cost, sah, keys, fit_rows, mode, rule, constant)
        picks = table.entry[np.asarray(keys, np.int64)[inner_rows]]
        pooled[rule] = float(row_costs(cost, sah, inner_rows, picks).sum())
    rule = "constant" if pooled["constant"] < pooled["nearest"] else "nearest"
    return rule, pooled


def picks_for(table: Table, keys: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """The candidate each row picks from the table."""
    return table.entry[np.asarray(keys, np.int64)[np.asarray(rows, np.int64)]]


def table_stats(table: Table) -> Dict[str, object]:
    """Size and variety of a table: keys, filled keys, distinct trees (distinct candidate indices in the entries)."""
    return {"keys": int(table.entry.size), "filled_keys": int(table.filled.sum()),
            "distinct_trees": int(np.unique(table.entry[table.entry >= 0]).size), "fill": table.fill,
            "constant": table.constant}


def fit_full(cost: np.ndarray, sah: np.ndarray, keys: np.ndarray, fit_rows: np.ndarray, inner_rows: np.ndarray,
             mode: str, all_train_rows: np.ndarray) -> Tuple[Table, str, Dict[str, float]]:
    """The two-stage fit of the recipe: choose the fill on the inner cap, then refit on all training rows.

    `fit_rows` = training rows outside the inner cap; `inner_rows` = inner cap; `all_train_rows` = fit plus inner."""
    rule, pooled = choose_fill(cost, sah, keys, fit_rows, inner_rows, mode)
    table = fit_table(cost, sah, keys, all_train_rows, mode, rule)
    return table, rule, pooled


def assert_no_cap(rows: Sequence[int], cap_rows: Sequence[int]) -> None:
    """Raises if any row of `rows` is a cap row (a guard for the flow and the tests)."""
    if set(int(r) for r in rows) & set(int(r) for r in cap_rows):
        raise ValueError("a cap view was given to a fit")
