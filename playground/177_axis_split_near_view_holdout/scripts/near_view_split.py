"""
Idea 177: the near-view split. Geometry only: this module reads unit view directions and nothing else
(no cost, no label, no dataset record). numpy only.

A view of the collection is shell * directions + direction, so a direction is trained or tested at every
distance together. The split is by direction:

  training    about `train_target` directions spread evenly over the sphere (farthest-point order, seeded
              start), minus the directions inside `hole_count` seeded discs of `hole_radius_deg` (the far holes)
  d           for every other direction: its angle to the nearest training direction
  band        the index of d among `band_edges_deg` (3, 6, 15 -> "0-3", "3-6", "6-15", "over 15")
  validation  a seeded `val_fraction` of the non-training directions with d under `val_max_deg`; never tested
  test        every other non-training direction

Random draws (the start, the hole centres, the validation and scoring draws) are in functions named split*
(repo rule 9): they pick which measured directions fall where, never a value.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np

TRAIN, VAL, TEST = 0, 1, 2
ROLE_NAMES = {TRAIN: "train", VAL: "val", TEST: "test"}


class SplitRefused(ValueError):
    """The split would not test what the idea claims (leak, thin data, a view used twice)."""


def band_names(edges_deg: Sequence[float]) -> List[str]:
    """3, 6, 15 -> ["0-3", "3-6", "6-15", "over 15"]."""
    edges = [float(e) for e in edges_deg]
    if not edges or any(b <= a for a, b in zip(edges, edges[1:])) or edges[0] <= 0.0:
        raise ValueError(f"band edges must be positive and increasing, got {list(edges_deg)}")
    names, low = [], 0.0
    for edge in edges:
        names.append(f"{low:g}-{edge:g}")
        low = edge
    return names + [f"over {edges[-1]:g}"]


def unit(directions: np.ndarray) -> np.ndarray:
    d = np.asarray(directions, np.float64)
    if d.ndim != 2 or d.shape[1] != 3 or not len(d):
        raise ValueError(f"directions must be (N, 3), got {d.shape}")
    norms = np.linalg.norm(d, axis=1, keepdims=True)
    if (norms <= 1e-12).any():
        raise ValueError("a direction has zero length")
    return d / norms


def read_dump_directions(path: Path, directions: int) -> np.ndarray:
    """(directions, 3) unit directions of a `nosp_datagen --dump-poses` file, from its first shell (camera
    position minus target). The other shells repeat the same directions; `shell_direction_error_deg` checks it."""
    rows = _dump_rows(path)
    if len(rows) < directions:
        raise ValueError(f"{path} has {len(rows)} poses, expected at least {directions}")
    return unit(rows[:directions])


def _dump_rows(path: Path) -> np.ndarray:
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    return np.array([[float(r[p]) - float(r[t]) for p, t in (("px", "tx"), ("py", "ty"), ("pz", "tz"))] for r in rows],
                    np.float64).reshape(-1, 3)


def read_dump_positions(path: Path) -> np.ndarray:
    """(poses, 3) camera positions of a pose dump, in pose order (to check a dataset holds exactly these poses)."""
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    return np.array([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64).reshape(-1, 3)


def shell_direction_error_deg(path: Path, directions: int) -> float:
    """The largest angle between a pose's direction and the same direction index in the first shell."""
    rows = _dump_rows(path)
    if len(rows) % directions:
        raise ValueError(f"{path} has {len(rows)} poses, not a multiple of {directions} directions")
    dirs = unit(rows).reshape(-1, directions, 3)
    cos = np.clip((dirs * dirs[:1]).sum(axis=2), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos.min())))


def nearest_angle_deg(directions: np.ndarray, reference: np.ndarray, chunk: int = 2048) -> np.ndarray:
    """Each direction's angle to its nearest reference direction, in degrees."""
    a, b = unit(directions), unit(reference)
    best = np.empty(len(a), np.float64)
    for start in range(0, len(a), chunk):
        best[start:start + chunk] = (a[start:start + chunk] @ b.T).max(axis=1)
    return np.degrees(np.arccos(np.clip(best, -1.0, 1.0)))


def nearest_index(directions: np.ndarray, reference: np.ndarray, chunk: int = 2048) -> np.ndarray:
    """The position in `reference` of each direction's nearest reference direction."""
    a, b = unit(directions), unit(reference)
    out = np.empty(len(a), np.int64)
    for start in range(0, len(a), chunk):
        out[start:start + chunk] = (a[start:start + chunk] @ b.T).argmax(axis=1)
    return out


def neighbour_spacing_deg(directions: np.ndarray) -> np.ndarray:
    """Each direction's angle to its nearest OTHER direction of the same set."""
    a = unit(directions)
    if len(a) < 2:
        raise ValueError("spacing needs at least two directions")
    dots = a @ a.T
    np.fill_diagonal(dots, -2.0)
    return np.degrees(np.arccos(np.clip(dots.max(axis=1), -1.0, 1.0)))


def _farthest_points(dirs: np.ndarray, count: int, start: int) -> np.ndarray:
    """`count` direction ids in farthest-point order from `start`: each next one is the direction farthest from
    all chosen so far, so the chosen set is spread evenly. Deterministic (ties go to the lowest id)."""
    chosen = np.empty(count, np.int64)
    chosen[0] = start
    nearest_dot = dirs @ dirs[start]
    for k in range(1, count):
        nxt = int(np.argmin(nearest_dot))
        chosen[k] = nxt
        nearest_dot = np.maximum(nearest_dot, dirs @ dirs[nxt])
    return chosen


def split_near_view(directions: np.ndarray, *, train_target: int, hole_count: int, hole_radius_deg: float,
                    hole_min_separation_deg: float, band_edges_deg: Sequence[float], val_fraction: float,
                    val_max_deg: float, seed: int) -> Dict[str, Any]:
    """The split of one direction lattice. Returns arrays over direction ids:
    role (TRAIN / VAL / TEST), d_deg (0 for training), band (-1 for training), plus the hole centres and the
    training set's own spacing (median nearest-neighbour angle among training directions)."""
    dirs = unit(directions)
    n = len(dirs)
    if not 2 <= int(train_target) < n:
        raise ValueError(f"train_target {train_target} must be in 2..{n - 1}")
    if not 0.0 <= float(val_fraction) < 1.0:
        raise ValueError(f"val_fraction {val_fraction} must be in [0, 1)")
    names = band_names(band_edges_deg)
    rng = np.random.default_rng(int(seed))

    spread = _farthest_points(dirs, int(train_target), int(rng.integers(n)))

    # Hole centres: lattice directions in a seeded order, each at least the minimum separation from the others.
    centres: List[int] = []
    min_cos = np.cos(np.radians(float(hole_min_separation_deg)))
    for cand in rng.permutation(n):
        if len(centres) == int(hole_count):
            break
        if all(float(dirs[cand] @ dirs[c]) < min_cos for c in centres):
            centres.append(int(cand))
    if len(centres) < int(hole_count):
        raise SplitRefused(f"only {len(centres)} of {hole_count} holes fit {hole_min_separation_deg} degrees apart")

    in_hole = np.zeros(n, bool)
    if centres:
        in_hole = (dirs @ dirs[centres].T).max(axis=1) >= np.cos(np.radians(float(hole_radius_deg)))
    train_ids = np.sort(spread[~in_hole[spread]])
    if len(train_ids) < 2:
        raise SplitRefused("the holes removed every training direction")

    role = np.full(n, TEST, np.int8)
    role[train_ids] = TRAIN
    d_deg = np.zeros(n, np.float64)
    rest = np.flatnonzero(role != TRAIN)
    d_deg[rest] = nearest_angle_deg(dirs[rest], dirs[train_ids])
    band = np.full(n, -1, np.int16)
    band[rest] = np.searchsorted(np.asarray(band_edges_deg, np.float64), d_deg[rest], side="right")

    near_pool = rest[d_deg[rest] < float(val_max_deg)]
    n_val = int(round(float(val_fraction) * len(near_pool)))
    val_ids = np.sort(rng.choice(near_pool, size=n_val, replace=False)) if n_val else np.empty(0, np.int64)
    role[val_ids] = VAL

    return {"role": role, "d_deg": d_deg, "band": band, "band_names": names, "hole_centres": centres,
            "train_spacing_deg": float(np.median(neighbour_spacing_deg(dirs[train_ids]))),
            "lattice_spacing_deg": float(np.median(neighbour_spacing_deg(dirs))) if n <= 6000 else float("nan")}


def band_counts(split: Mapping[str, Any]) -> Dict[str, int]:
    """Test directions per band (validation directions are not test directions)."""
    role, band = np.asarray(split["role"]), np.asarray(split["band"])
    return {name: int(((role == TEST) & (band == i)).sum()) for i, name in enumerate(split["band_names"])}


def near_test_directions(split: Mapping[str, Any], near_max_deg: float) -> np.ndarray:
    """The gate's directions: test directions closer than `near_max_deg` to a training direction."""
    role, d = np.asarray(split["role"]), np.asarray(split["d_deg"])
    return np.flatnonzero((role == TEST) & (d < float(near_max_deg)))


def split_scored_directions(split: Mapping[str, Any], max_per_band: int, seed: int) -> Dict[str, np.ndarray]:
    """Per band, the test directions that are scored: all of them, or a seeded draw of `max_per_band`."""
    role, band = np.asarray(split["role"]), np.asarray(split["band"])
    rng = np.random.default_rng(int(seed))
    scored: Dict[str, np.ndarray] = {}
    for i, name in enumerate(split["band_names"]):
        ids = np.flatnonzero((role == TEST) & (band == i))
        if len(ids) > int(max_per_band):
            ids = np.sort(rng.choice(ids, size=int(max_per_band), replace=False))
        scored[name] = ids.astype(np.int64)
    return scored


def views_of(direction_ids: np.ndarray, directions: int, shells: int) -> np.ndarray:
    """Every view (shell * directions + direction) of the given directions, sorted."""
    ids = np.asarray(direction_ids, np.int64)
    return np.sort((np.arange(int(shells), dtype=np.int64)[:, None] * int(directions) + ids[None, :]).ravel())


def refusals(split: Mapping[str, Any], scored: Mapping[str, np.ndarray], *, directions: int, shells: int,
             near_bands: Sequence[str], min_near_directions: int, min_band_directions: int,
             required_bands: Sequence[str]) -> List[str]:
    """Why this split must not be trained on (empty = fine):
      * a training direction among the validation, test or scored directions (a leak);
      * a view used twice (in two roles, or twice among the scored views);
      * fewer than `min_near_directions` test directions in the near bands together (the gate's data is thin);
      * a band listed in `required_bands` with fewer than `min_band_directions` test directions.
    Bands outside `required_bands` are reported with their counts and never refuse (see the README: with a
    lattice about 3.2 degrees apart no direction is closer than about 3.1 degrees to a training one)."""
    role, band = np.asarray(split["role"]), np.asarray(split["band"])
    names = list(split["band_names"])
    out: List[str] = []
    unknown = [b for b in list(near_bands) + list(required_bands) if b not in names]
    if unknown:
        return [f"unknown band(s) {unknown}; the bands are {names}"]
    if len(role) != int(directions):
        return [f"the split covers {len(role)} directions, the collection has {directions}"]
    train = set(np.flatnonzero(role == TRAIN).tolist())
    val = set(np.flatnonzero(role == VAL).tolist())
    test = set(np.flatnonzero(role == TEST).tolist())
    if train & val or train & test or val & test or len(train) + len(val) + len(test) != len(role):
        out.append("a direction has two roles")
    if (band[list(train)] != -1).any() or (band[list(val | test)] < 0).any():
        out.append("a training direction carries a band, or a held-out direction carries none")
    all_scored: List[int] = []
    for name, ids in scored.items():
        ids = [int(i) for i in np.asarray(ids).tolist()]
        leaked = sorted(set(ids) & train)
        if leaked:
            out.append(f"band {name}: {len(leaked)} scored direction(s) are training directions, e.g. {leaked[:5]}")
        if set(ids) & val:
            out.append(f"band {name}: a validation direction is scored")
        if any(names[int(band[i])] != name for i in ids if band[i] >= 0):
            out.append(f"band {name}: a scored direction belongs to another band")
        all_scored += ids
    if len(all_scored) != len(set(all_scored)):
        out.append("a direction is scored twice")
    views = np.concatenate([views_of(np.fromiter(s, np.int64, len(s)), directions, shells) for s in (train, val, test)])
    if len(np.unique(views)) != len(views) or len(views) != int(directions) * int(shells):
        out.append("a view is used twice, or a view has no role")
    counts = band_counts(split)
    near_total = sum(counts[b] for b in near_bands)
    if near_total < int(min_near_directions):
        out.append(f"thin data: {near_total} near test directions (bands {list(near_bands)}), fewer than "
                   f"{min_near_directions}")
    for b in required_bands:
        if counts[b] < int(min_band_directions):
            out.append(f"thin data: band {b} has {counts[b]} test directions, fewer than {min_band_directions}")
    return out


def to_json(split: Mapping[str, Any], scored: Mapping[str, np.ndarray], *, directions: int, shells: int) -> Dict[str, Any]:
    """The split as plain lists (split.json): direction ids per role, d per direction, band per direction, the
    scored directions per band, and the training / validation view ids the trainer reads."""
    role = np.asarray(split["role"])
    ids = {name: np.flatnonzero(role == code) for code, name in ROLE_NAMES.items()}
    return {"directions": int(directions), "shells": int(shells), "band_names": list(split["band_names"]),
            "hole_centres": [int(c) for c in split["hole_centres"]],
            "train_spacing_deg": float(split["train_spacing_deg"]),
            "lattice_spacing_deg": float(split["lattice_spacing_deg"]),
            "train_directions": ids["train"].tolist(), "val_directions": ids["val"].tolist(),
            "test_directions": ids["test"].tolist(),
            "d_deg": [round(float(x), 5) for x in np.asarray(split["d_deg"])],
            "band": [int(b) for b in np.asarray(split["band"])],
            "scored_directions": {name: np.asarray(v, np.int64).tolist() for name, v in scored.items()},
            "train_views": views_of(ids["train"], directions, shells).tolist(),
            "val_views": views_of(ids["val"], directions, shells).tolist()}
