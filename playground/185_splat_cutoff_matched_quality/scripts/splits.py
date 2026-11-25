"""Direction-grouped splits for idea 185.

The 1536 rows of the 33 dataset are 512 directions x 3 distance shells. A direction and its three distance
twins must stay in the same split, or a held-out view has a twin in train (33's leak). Groups are made from
view_id modulo views_per_shell (view_id = shell * views_per_shell + direction); the twins' directions are checked
by tolerance.

Splits: train, selection (picks tau, epoch, seed), calibration (sets only the margin), test (read once).
Test, calibration and selection take whole directions; train takes the rest. Assignment is a seeded
permutation of the directions.
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np

import features as FT

SPLITS = ("train", "selection", "calibration", "test")
ASSIGN_ORDER = ("test", "calibration", "selection")
GRID_CELLS = 64
ROUND_DECIMALS = 5


def load_table(path: Path) -> Dict[str, np.ndarray]:
    """splat_dataset.csv (33's output, read only) as arrays in row order."""
    with Path(path).open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        header = reader.fieldnames or []
        grid_names = [f"t_grid_{i:02d}" for i in range(GRID_CELLS)]
        need = ["view_id", "shell", "pos_x", "pos_y", "pos_z", "tgt_x", "tgt_y", "tgt_z",
                "up_x", "up_y", "up_z", "t_scalar"] + grid_names
        missing = [c for c in need if c not in header]
        if missing:
            raise ValueError(f"{Path(path).name}: missing columns {missing[:6]}")
        rows = list(reader)
    if not rows:
        raise ValueError("dataset has no rows")
    view_id = np.array([int(r["view_id"]) for r in rows], dtype=np.int64)
    if np.unique(view_id).size != view_id.size:
        raise ValueError("view_id is not unique")

    def cols(names):
        return np.array([[float(r[c]) for c in names] for r in rows], dtype=np.float64)

    table = {
        "view_id": view_id,
        "shell": np.array([r["shell"] for r in rows]),
        "pos": cols(["pos_x", "pos_y", "pos_z"]),
        "tgt": cols(["tgt_x", "tgt_y", "tgt_z"]),
        "up": cols(["up_x", "up_y", "up_z"]),
        "t_scalar": cols(["t_scalar"])[:, 0],
        "t_grid": cols(grid_names),
    }
    for key in ("pos", "tgt", "up", "t_scalar", "t_grid"):
        if not np.all(np.isfinite(table[key])):
            raise ValueError(f"{key} has non-finite values")
    for key in ("t_scalar", "t_grid"):
        if float(table[key].min()) < 0.0 or float(table[key].max()) > 1.0:
            raise ValueError(f"{key} must lie in [0, 1]")
    return table


def direction_groups(view_id: np.ndarray, views_per_shell: int) -> Tuple[np.ndarray, int]:
    """Group id per row: view_id % views_per_shell. The dataset numbers view_id = shell * views_per_shell + direction,
    so the three distance twins of a direction share a group."""
    n = int(views_per_shell)
    if n < 1:
        raise ValueError("views_per_shell must be at least 1")
    return np.asarray(view_id, dtype=np.int64) % n, n


def check_twins(groups: np.ndarray, n_groups: int, n_shells: int, pos: np.ndarray, tgt: np.ndarray,
                tol: float = 1e-5) -> None:
    """Every direction must have one row per distance shell, and the twins' unit directions must agree within tol
    (they differ by about 7e-8 in the 33 dataset, so the check is by tolerance, not by bit equality)."""
    counts = np.bincount(groups, minlength=n_groups)
    bad = np.flatnonzero(counts != n_shells)
    if bad.size:
        raise ValueError(f"{bad.size} direction(s) do not have {n_shells} twins")
    u, _ = FT.unit_direction(pos, tgt)
    for g in range(n_groups):
        rows = np.flatnonzero(groups == g)
        dev = float(np.max(np.linalg.norm(u[rows] - u[rows[0]], axis=1)))
        if dev > tol:
            raise ValueError(f"direction {g}: twin unit vectors differ by {dev:.2e} (> {tol:g})")


def resolve_sizes(n_groups: int, requested: Optional[Dict[str, int]]) -> Dict[str, int]:
    """Directions per split. None (quick runs) takes a quarter of the directions for each held-out split."""
    if requested is None:
        k = max(1, n_groups // 4)
        sizes = {name: k for name in ASSIGN_ORDER}
    else:
        sizes = {name: int(requested[name]) for name in ASSIGN_ORDER}
    if any(v < 1 for v in sizes.values()):
        raise ValueError(f"every split needs at least one direction, got {sizes}")
    if sum(sizes.values()) >= n_groups:
        raise ValueError(f"{n_groups} directions cannot hold {sizes} and a train split")
    return sizes


def split_assign_groups(n_groups: int, sizes: Dict[str, int], seed: int) -> np.ndarray:
    """Split name per direction group: a seeded permutation, then test, calibration, selection, train."""
    rng = np.random.default_rng(int(seed))
    order = rng.permutation(n_groups)
    name_of = np.empty(n_groups, dtype=object)
    start = 0
    for name in ASSIGN_ORDER:
        for g in order[start:start + sizes[name]]:
            name_of[g] = name
        start += sizes[name]
    for g in order[start:]:
        name_of[g] = "train"
    return name_of


def sorted_rows(rows: np.ndarray, view_id: np.ndarray) -> np.ndarray:
    """Row positions sorted by view_id (every split is held in this order)."""
    rows = np.asarray(rows, dtype=np.int64)
    return rows[np.argsort(view_id[rows], kind="stable")]


def cap_flags(pos: np.ndarray, tgt: np.ndarray, half_angle_deg: float) -> np.ndarray:
    """True for views in the polar cap (camera direction y above cos(half angle)). Reported as a stratum."""
    u, _ = FT.unit_direction(pos, tgt)
    return u[:, 1] > math.cos(math.radians(float(half_angle_deg)))
