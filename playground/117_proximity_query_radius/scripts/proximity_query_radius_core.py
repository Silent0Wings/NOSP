"""
Idea 117 (a learned search radius per cell for nearby-object queries): the gate sentence, its note, its GateSpec, the grid
geometry, the synthetic query paths, the labels' fraction and the pinball loss. Numbers in, numbers out; numpy only, no import
of another idea (only the engine's gate_spec, as idea 97's pick_core does). Plan: .ignore/implementation/
plan_proximity_query_radius.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    grid_dims, cell_centres        the uniform grid's shape and cell centres, flat order (ix * ny + iy) * nz + iz (plan 3.2)
    cell_counts, local_counts      objects per cell, and the sum over each cell's 3 x 3 x 3 neighbourhood (network input)
    cell_features                  the 5 network inputs per cell (plan 3.3)
    radius_from_fraction           the learned radius of a cell from the network's fraction of the query radius (plan 3.3)
    constant_fraction              the report-only constant ablation's fraction (plan 3.5)
    distance_rule_fraction         the report-only distance-rule ablation's fraction (plan 3.5)
    quantile_fraction              the report-only per-cell empirical-quantile ablation's fraction (train labels only)
    unearned                       the rule that records a PASS as unearned when an ablation matches or beats the arm
    network_guard, FRAC_TOL        the reasons a learned output decides nothing (plan 2, guards) and its fraction tolerance
    pinball                        the quantile loss the network is trained with (plan 3.3)
    split_query_paths              the synthetic query paths, per split and seed (plan 3.1)
    read_table, path_values        the CSV readers the flow uses: header comments, rows, one value per path and arm
    arm_names, learned_name        the arm names of the timing (plan 3.4), ABLATIONS the three report-only arms
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). Kept by the owner
# (round 51, item 1) after the pre-run audit; the guards of plan section 2 are not part of it.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on a deterministic set of query "
        "paths over each mesh's bounding box (split test, 64 paths of 200 steps), taking each mesh's worst of 3 seeds: the "
        "median over the tier's meshes of the pooled sum over query paths of the median CPU time of the learned radius query "
        "(each query scans the cells whose box lies within the learned radius of its own cell, then tests their objects) / "
        "the median CPU time of the same grid's exact radius query (every cell whose box lies within the radius) < 1, and "
        "the upper end of its 95 % bootstrap CI over whole query paths (10000 resamples, seed 20261109), resampled jointly "
        "across the tier's meshes, < 1. The CPU time is timed single-thread by idea 117's tool (build-variants/x117), 20 "
        "timed rounds after 5 warm-up rounds, in an arm order drawn per round. Per tier, a pooled A/A control (the exact "
        "radius query timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does "
        "not, if a tier has fewer than 3 meshes, or if the processor is not the laptop's CPU named in the config, the "
        "verdict is INCOMPLETE, recorded BLOCKED. Cells scanned, objects tested and the neighbours the learned radius misses "
        "are reported only.")
DECLARED = ("DECLARED 2026-11-13 by the owner (round 51, item 1), kept after the pre-run audit "
            "(plan_proximity_query_radius.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same uniform grid's exact radius query (every cell whose box lies within the radius, the usual engine "
             "scan), timed in the same rounds on the same query paths",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned radius query CPU time) / (exact radius query CPU time), with a percentile CI from "
          "resampling the query paths jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control (baseline_b / baseline, the same statistic) is read before the gate; the cells scanned, the "
          "objects tested and the neighbours the learned radius misses are reported, never gated")

SPLIT_SALT = {"train": 0, "test": 1}


def grid_dims(lo: Any, hi: Any, cell: float) -> Tuple[int, int, int]:
    """Cells per axis for the box [lo, hi] at cell size `cell`, at least 1 per axis (the tool computes the same)."""
    if not cell > 0.0:
        raise ValueError(f"cell size must be positive, got {cell}")
    span = np.floor((np.asarray(hi, np.float64) - np.asarray(lo, np.float64)) / cell).astype(np.int64) + 1
    dims = np.maximum(1, span)
    return int(dims[0]), int(dims[1]), int(dims[2])


def cell_centres(lo: Any, cell: float, dims: Sequence[int]) -> np.ndarray:
    """(cells, 3) centres in the flat order of the tool: index (ix * ny + iy) * nz + iz."""
    nx, ny, nz = (int(d) for d in dims)
    ix, iy, iz = np.meshgrid(np.arange(nx), np.arange(ny), np.arange(nz), indexing="ij")
    index = np.stack([ix.ravel(), iy.ravel(), iz.ravel()], axis=1).astype(np.float64)
    return np.asarray(lo, np.float64) + (index + 0.5) * float(cell)


def cell_counts(vertices: Any, lo: Any, cell: float, dims: Sequence[int]) -> np.ndarray:
    """Objects per cell (flat, the tool's order). A coordinate outside the box counts in the nearest cell."""
    v = np.asarray(vertices, np.float64).reshape(-1, 3)
    index = np.floor((v - np.asarray(lo, np.float64)) / float(cell)).astype(np.int64)
    index = np.clip(index, 0, np.asarray(dims, np.int64) - 1)
    flat = np.ravel_multi_index((index[:, 0], index[:, 1], index[:, 2]), tuple(int(d) for d in dims))
    return np.bincount(flat, minlength=int(np.prod(dims))).astype(np.float64)


def local_counts(counts: Any, dims: Sequence[int]) -> np.ndarray:
    """Sum of the counts over each cell's 3 x 3 x 3 neighbourhood (cells outside the grid add nothing), flat order."""
    nx, ny, nz = (int(d) for d in dims)
    c = np.asarray(counts, np.float64).reshape(nx, ny, nz)
    pad = np.pad(c, 1)
    out = np.zeros_like(c)
    for dx in range(3):
        for dy in range(3):
            for dz in range(3):
                out += pad[dx:dx + nx, dy:dy + ny, dz:dz + nz]
    return out.ravel()


def cell_features(centres: Any, lo: Any, hi: Any, local: Any) -> np.ndarray:
    """The 5 network inputs per cell: the centre's position in the box (3, in [0, 1]), log(1 + local objects), bias 1."""
    lo_a, hi_a = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
    extent = np.where(hi_a - lo_a > 0.0, hi_a - lo_a, 1.0)
    unit = np.clip((np.asarray(centres, np.float64) - lo_a) / extent, 0.0, 1.0)
    return np.column_stack([unit, np.log1p(np.asarray(local, np.float64)), np.ones(len(unit))])


def radius_from_fraction(fraction: Any, radius: float) -> np.ndarray:
    """The learned search radius of a cell: the network's fraction of the query radius, clipped to [0, radius]."""
    return np.clip(np.asarray(fraction, np.float64), 0.0, 1.0) * float(radius)


def constant_fraction(need: Any, budget: float) -> float:
    """The constant ablation's fraction: the 1 - budget quantile of all train needs (the best constant for the pinball loss)."""
    need_a = np.asarray(need, np.float64)
    if need_a.size == 0:
        raise ValueError("no train labels, so no constant")
    return float(np.quantile(need_a, 1.0 - float(budget)))


def quantile_fraction(cells: Any, need: Any, cells_total: int, budget: float, fallback: float) -> np.ndarray:
    """The per-cell empirical-quantile ablation (no network): each cell's fraction is the 1 - budget quantile of the needs of
    that cell's TRAIN labels, the same target the network is trained to (pinball at tau = 1 - budget). A cell with no train
    label gets `fallback` (the constant fraction). Flat order over all `cells_total` cells, as the network's table. The
    caller passes the train split's labels only; nothing from the test paths is read here."""
    cells_a = np.asarray(cells, np.int64).ravel()
    need_a = np.asarray(need, np.float64).ravel()
    if need_a.size == 0:
        raise ValueError("no train labels, so no quantile table")
    if cells_a.size != need_a.size:
        raise ValueError(f"{cells_a.size} cells but {need_a.size} needs")
    if int(cells_a.min()) < 0 or int(cells_a.max()) >= int(cells_total):
        raise ValueError("a label's cell is outside the grid")
    tau = 1.0 - float(budget)
    out = np.full(int(cells_total), float(fallback), np.float64)
    order = np.argsort(cells_a, kind="stable")
    sorted_cells, sorted_need = cells_a[order], need_a[order]
    starts = np.flatnonzero(np.r_[True, sorted_cells[1:] != sorted_cells[:-1]])
    ends = np.r_[starts[1:], sorted_cells.size]
    for s, e in zip(starts, ends):
        out[sorted_cells[s]] = float(np.quantile(sorted_need[s:e], tau))
    return out


def unearned(gate_median: float, ablation_median: float, found_ablation: float, found_worst: float) -> bool:
    """A PASS is recorded unearned when an ablation is at least as fast (its median CPU ratio no larger than the arm's) and
    finds at least as much of the oracle's objects (worst seed of the arm)."""
    return bool(ablation_median <= gate_median and found_ablation >= found_worst)


def _dilate(mask: np.ndarray) -> np.ndarray:
    """Cells with an occupied cell in their 3 x 3 x 3 neighbourhood (zero padding at the grid's edge)."""
    nx, ny, nz = mask.shape
    pad = np.pad(mask, 1)
    out = np.zeros_like(mask)
    for dx in range(3):
        for dy in range(3):
            for dz in range(3):
                out |= pad[dx:dx + nx, dy:dy + ny, dz:dz + nz]
    return out


def distance_rule_fraction(counts: Any, dims: Sequence[int], cell: float, radius: float) -> np.ndarray:
    """The distance-rule ablation (no network, no training) [ambigious] [need revision]: a cell's reach is the full radius
    (fraction 1) when its Chebyshev gap to the nearest occupied cell, times the cell size, is at most R + cell, and 0 (no
    search beyond its own cell) otherwise. Occupied cells have gap 0, so they reach R. Flat order, as the tool."""
    nx, ny, nz = (int(d) for d in dims)
    occupied = np.asarray(counts, np.float64).reshape(nx, ny, nz) > 0
    frac = np.zeros((nx, ny, nz), np.float64)
    frac[occupied] = 1.0
    reached = occupied.copy()
    steps = int(np.floor((float(radius) + float(cell)) / float(cell) + 1e-12))
    for k in range(1, steps + 1):
        grown = _dilate(reached)
        new = grown & ~reached
        if k * float(cell) <= float(radius) + float(cell):
            frac[new] = 1.0
        reached = grown
    return frac.ravel()


# A fraction this small is zero for the search: far below the cell size (0.5 R), no neighbour box comes into reach.
FRAC_TOL = 1e-3


def network_guard(reach_mean: Any, reach_min: Any, reach_max: Any, cells_learned: Any, cells_baseline: Any,
                  queries: Any, frac_tol: float = FRAC_TOL, tol: float = 1e-9) -> List[str]:
    """Why a learned output decides nothing, per mesh and seed, from its per-view columns (one value per query path).
    An empty list means the network decided something. Reasons: the same on every view; keeps everything (every query's
    reach is the full radius, within frac_tol); drops everything (every reach is 0, within frac_tol); scans one cell per
    query (the cells scanned equal the queries on every path: only the query's own cell); changes nothing beyond the
    baseline (the cells scanned equal the exact query's on every path)."""
    mean = np.asarray(reach_mean, np.float64)
    lo = np.asarray(reach_min, np.float64)
    hi = np.asarray(reach_max, np.float64)
    learned = np.asarray(cells_learned, np.float64)
    reasons: List[str] = []
    if mean.size and float(np.ptp(mean)) <= tol:
        reasons.append("the same on every view")
    if lo.size and bool(np.all(lo >= 1.0 - frac_tol)):
        reasons.append("keeps everything")
    if hi.size and bool(np.all(hi <= frac_tol)):
        reasons.append("drops everything")
    if learned.size and np.array_equal(learned, np.asarray(queries, np.float64)):
        reasons.append("scans one cell per query")
    if np.array_equal(learned, np.asarray(cells_baseline, np.float64)):
        reasons.append("changes nothing beyond the baseline")
    return reasons


def pinball(y: Any, f: Any, tau: float) -> np.ndarray:
    """Quantile (pinball) loss per sample; tau = 1 - budget makes f a cover for all but `budget` of the samples."""
    err = np.asarray(y, np.float64) - np.asarray(f, np.float64)
    return np.maximum(tau * err, (tau - 1.0) * err)


def box_distance(p: Any, lo: Any, hi: Any) -> np.ndarray:
    """Distance from points p (..., 3) to boxes [lo, hi], zero inside. The tool's cell test uses the same formula."""
    gap = np.maximum(0.0, np.maximum(np.asarray(lo, np.float64) - p, np.asarray(p, np.float64) - np.asarray(hi, np.float64)))
    return np.linalg.norm(gap, axis=-1)


def split_query_paths(split: str, seed: int, lo: Any, hi: Any, paths: int, steps: int, step_len: float) -> np.ndarray:
    """Synthetic query positions (paths, steps, 3): random walks of `steps` steps of length `step_len`, started uniformly
    in the box [lo, hi] and clipped to it. The split picks its own random stream, so train and test never share a path."""
    if split not in SPLIT_SALT:
        raise ValueError(f"unknown split {split!r}")
    rng = np.random.default_rng([int(seed), SPLIT_SALT[split]])
    lo_a, hi_a = np.asarray(lo, np.float64), np.asarray(hi, np.float64)
    start = lo_a + rng.random((int(paths), 3)) * (hi_a - lo_a)
    step = rng.normal(size=(int(paths), int(steps), 3))
    step *= float(step_len) / np.maximum(np.linalg.norm(step, axis=2, keepdims=True), 1e-12)
    walk = start[:, None, :] + np.cumsum(step, axis=1)
    return np.clip(walk, lo_a, hi_a)


def read_table(path: Any) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """A tool CSV: '# key,value' comment lines into a dict (the first comma splits), then the rows as dicts."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            key, _, value = line[1:].strip().partition(",")
            header[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return header, list(csv.DictReader(body))


def header_floats(header: Dict[str, str], key: str) -> np.ndarray:
    return np.asarray([float(v) for v in header[key].split(",")], np.float64)


def header_ints(header: Dict[str, str], key: str) -> Tuple[int, ...]:
    return tuple(int(v) for v in header[key].split(","))


def path_values(rows: Sequence[Dict[str, str]], arm: str, column: str, paths: int) -> np.ndarray:
    """One value per query path for one arm; a missing, duplicate or out-of-range path is a ValueError."""
    out = np.full(int(paths), np.nan)
    seen = set()
    for r in rows:
        if r["arm"] != arm:
            continue
        p = int(r["path"])
        if p in seen or not 0 <= p < paths:
            raise ValueError(f"arm {arm}: path {p} repeated or outside 0..{paths - 1}")
        seen.add(p)
        out[p] = float(r[column])
    if len(seen) != paths:
        raise ValueError(f"arm {arm}: {len(seen)} paths, expected {paths}")
    return out


def learned_name(seed: int) -> str:
    return f"learned_seed{int(seed)}"


ABLATIONS = ("ablation_constant", "ablation_distance", "ablation_quantile")


def arm_names(seeds: Sequence[int]) -> List[str]:
    """The timing arms: the exact radius query twice (the A/A pair), one learned arm per training seed, then the three
    report-only ablations (a constant radius fraction, the distance rule, and the per-cell train quantile table)."""
    return ["baseline", "baseline_b", *[learned_name(s) for s in seeds], *ABLATIONS]
