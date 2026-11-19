"""
Idea 52: the config (configs/cell_depth.json), the tables fcn_cell_depth_sweep writes, and the
arithmetic on them. Every cost here is read from the tool; this file only sums and compares.

Tables, per configuration (T x T x S cells) and tree source:

    cells   (views, cells, depths, 2)  cost of a cell at a depth, overhead excluded; lane 0 W_ray, 1 W_cull
    views   per view: overhead per workload, restarts, duplicates, union check
    whole   (views, depths, 2) the whole view on one tree, no cells and no overhead; and its node count

Net cost of a view = the sum over its cells of the cost at the cell's depth + the view's overhead.
Net gain = 100 * (1 - pooled net cost / pooled whole-view cost at the top of the ladder).
"""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "cell_depth.json"
SWEEP_TOOL = "fcn_cell_depth_sweep.exe"
TREE_TOOL = "x39_adaptive_tree.exe"
WORKLOADS = ("W_ray", "W_cull")
AXIS_FAMILY = 0

Row = List[float]


class TableMismatch(ValueError):
    """A table disagrees with what this flow asked the tool for."""


@dataclass(frozen=True)
class Config:
    levels: int
    names: Tuple[str, ...]
    quick_names: Tuple[str, ...]
    split_seed: int
    gate_min_net_gain_pct: float
    precheck_min_net_gain_pct: float


def config_name(tiles: int, slices: int, spacing: str, slice_range: str) -> str:
    return f"C_T{tiles}_S{slices}_{spacing}_{slice_range}"


def parse_name(name: str) -> Tuple[int, int, str, str]:
    match = re.fullmatch(r"C_T(\d+)_S(\d+)_(uniform|log)_(sphere|exact)", name)
    if not match:
        raise ValueError(f"bad configuration name {name!r}")
    return int(match[1]), int(match[2]), match[3], match[4]


def load_config(path: Path = CONFIG) -> Config:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    levels = int(raw["levels"])
    if not 1 <= levels <= 3:
        raise ValueError(f"{path}: levels {levels}: this flow's rollout and x39 labels hold 1 to 3 levels of heap nodes 0..6")
    names = tuple(config_name(t, s, sp, r) for t in raw["tiles"] for s in raw["slices"] for sp in raw["spacings"] for r in raw["slice_ranges"])
    quick = tuple(raw["quick_configs"])
    unknown = sorted(set(quick) - set(names))
    if unknown:
        raise ValueError(f"{path}: quick_configs {unknown} are not configurations of the full run")
    return Config(levels, names, quick, int(raw["split"]["seed"]), float(raw["gate_min_net_gain_pct"]),
                  float(raw["precheck_min_net_gain_pct"]))


def split_views(view_count: int, holdout: int, seed: int) -> Tuple[List[int], List[int]]:
    """(train, held-out) view indices: train_recursive_predictor.split_views, the control's split."""
    if view_count < 2:
        raise ValueError(f"{view_count} view(s): a train/held-out split needs at least 2")
    holdout = max(1, min(int(holdout), view_count - 1))
    order = np.random.default_rng(seed).permutation(view_count)
    return sorted(int(i) for i in order[holdout:]), sorted(int(i) for i in order[:holdout])


def cell_index(tile_x: int, tile_y: int, slice_: int, tiles: int, slices: int) -> int:
    """FrustumCellLayout::CellOf."""
    return (tile_y * tiles + tile_x) * slices + slice_


# -- tables --------------------------------------------------------------------------------

@dataclass
class CellTable:
    views: List[int]
    cost: np.ndarray            # (views, cells, depths, 2)
    overhead: np.ndarray        # (views, 2)
    restarts: np.ndarray        # (views, 2): ray, cull
    duplicates: np.ndarray      # (views,)
    union_missing: np.ndarray   # (views,)


@dataclass
class WholeTable:
    views: List[int]
    cost: np.ndarray    # (views, depths, 2)
    nodes: np.ndarray   # (views, depths)
    radius: np.ndarray  # (views,): the camera's distance, which names its depth shell


def _read_matrix(path: Path) -> Tuple[List[str], np.ndarray]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        return header, np.array([[float(x) for x in row] for row in reader], np.float64).reshape(-1, len(header))


def read_whole(path: Path, views: Sequence[int], levels: int) -> WholeTable:
    header, data = _read_matrix(path)
    col = {c: i for i, c in enumerate(header)}
    depths = levels + 1
    if len(data) != len(views) * depths:
        raise TableMismatch(f"{path}: {len(data)} rows for {len(views)} views x {depths} depths")
    at = {int(v): i for i, v in enumerate(views)}
    cost = np.zeros((len(views), depths, 2))
    nodes = np.zeros((len(views), depths))
    radius = np.zeros(len(views))
    for row in data:
        i, d = at[int(row[col["view"]])], int(row[col["depth"]])
        cost[i, d] = row[col["ray_cost"]], row[col["cull_cost"]]
        nodes[i, d] = row[col["bvh_nodes"]]
        radius[i] = row[col["radius"]]
    return WholeTable(list(views), cost, nodes, radius)


def read_cells(directory: Path, name: str, views: Sequence[int], levels: int) -> CellTable:
    tiles, slices, _, _ = parse_name(name)
    cells = tiles * tiles * slices
    depths = levels + 1
    at = {int(v): i for i, v in enumerate(views)}
    header, data = _read_matrix(Path(directory) / f"{name}_cells.csv")
    col = {c: i for i, c in enumerate(header)}
    if len(data) != len(views) * cells * depths:
        raise TableMismatch(f"{name}: {len(data)} rows for {len(views)} views x {cells} cells x {depths} depths")
    cost = np.zeros((len(views), cells, depths, 2))
    idx = np.array([at[int(v)] for v in data[:, col["view"]]])
    cell, depth = data[:, col["cell"]].astype(int), data[:, col["depth"]].astype(int)
    cost[idx, cell, depth, 0] = data[:, col["ray_cost"]]
    cost[idx, cell, depth, 1] = data[:, col["cull_cost"]]
    header, data = _read_matrix(Path(directory) / f"{name}_views.csv")
    col = {c: i for i, c in enumerate(header)}
    if len(data) != len(views):
        raise TableMismatch(f"{name}: {len(data)} view rows for {len(views)} views")
    order = np.array([at[int(v)] for v in data[:, col["view"]]])
    overhead, restarts = np.zeros((len(views), 2)), np.zeros((len(views), 2))
    duplicates, missing = np.zeros(len(views)), np.zeros(len(views))
    overhead[order, 0], overhead[order, 1] = data[:, col["overhead_ray"]], data[:, col["overhead_cull"]]
    restarts[order, 0], restarts[order, 1] = data[:, col["ray_restarts"]], data[:, col["cull_restarts"]]
    duplicates[order] = data[:, col["duplicate_visible"]]
    missing[order] = data[:, col["union_missing"]]
    return CellTable(list(views), cost, overhead, restarts, duplicates, missing)


def subset(table: CellTable, views: Sequence[int]) -> CellTable:
    pick = [table.views.index(int(v)) for v in views]
    return CellTable(list(views), table.cost[pick], table.overhead[pick], table.restarts[pick], table.duplicates[pick], table.union_missing[pick])


def subset_whole(table: WholeTable, views: Sequence[int]) -> WholeTable:
    pick = [table.views.index(int(v)) for v in views]
    return WholeTable(list(views), table.cost[pick], table.nodes[pick], table.radius[pick])


# -- the oracle and the gains ------------------------------------------------------------------

def oracle_depths(cost: np.ndarray) -> np.ndarray:
    """(views, cells, depths) -> (views, cells): the cheapest depth, ties to the lowest."""
    return np.argmin(cost, axis=2)


def informative_cells(cost: np.ndarray) -> np.ndarray:
    """(views, cells, depths) -> bool: cells whose depth changes the cost. A cell no ray or object
    reaches costs the same at every depth and says nothing about the choice."""
    return cost.max(axis=2) > cost.min(axis=2)


def net_gain_pct(cost: float, baseline: float) -> float:
    if not baseline > 0.0:
        raise TableMismatch(f"a baseline cost of {baseline} cannot be compared with")
    return 100.0 * (1.0 - float(cost) / float(baseline))


@dataclass(frozen=True)
class PrecheckRow:
    """One (configuration, workload): measured, pooled over the views it was given."""
    config: str
    workload: str
    net_gain_pct: float     # oracle per-cell depth, overhead charged, against the whole view at the ladder's top
    gross_gain_pct: float   # the same without the overhead
    top_only_gain_pct: float  # every cell at the ladder's top, overhead charged: the price of the cells alone
    oracle_vs_sah_pct: float  # oracle per-cell depth, overhead charged, against the whole view on plain SAH
    whole_vs_sah_pct: float   # the baseline against plain SAH
    depth_share: Tuple[float, ...]  # oracle picks per depth, over cells where depth matters
    flagged: bool            # W_cull whose cell union misses objects of the full frustum: not ranked
    best_shell_gain_pct: float = float("nan")  # the same net gain on the best single camera distance: reported, never gated


def precheck_rows(name: str, table: CellTable, whole: WholeTable) -> List[PrecheckRow]:
    if table.views != whole.views:
        raise TableMismatch(f"{name}: the cells and the whole-view table cover other views")
    rows = []
    top = whole.cost.shape[1] - 1
    for lane, workload in enumerate(WORKLOADS):
        cost = table.cost[:, :, :, lane]
        picks = oracle_depths(cost)
        best = float(cost.min(axis=2).sum())
        over = float(table.overhead[:, lane].sum())
        baseline = float(whole.cost[:, top, lane].sum())
        sah = float(whole.cost[:, 0, lane].sum())
        useful = informative_cells(cost)
        counts = np.bincount(picks[useful], minlength=cost.shape[2]).astype(float)
        share = tuple(float(c) for c in counts / max(counts.sum(), 1.0))
        view_net = cost.min(axis=2).sum(axis=1) + table.overhead[:, lane]
        shells = [net_gain_pct(float(view_net[whole.radius == r].sum()), float(whole.cost[whole.radius == r, top, lane].sum()))
                  for r in np.unique(whole.radius)]
        rows.append(PrecheckRow(
            name, workload,
            net_gain_pct(best + over, baseline),
            net_gain_pct(best, baseline),
            net_gain_pct(float(cost[:, :, top].sum()) + over, baseline),
            net_gain_pct(best + over, sah),
            net_gain_pct(baseline, sah),
            share,
            lane == 1 and bool(table.union_missing.sum() > 0),
            max(shells)))
    return rows


def ranked(rows: Sequence[PrecheckRow]) -> List[PrecheckRow]:
    return [r for r in rows if not r.flagged]


def clears(rows: Sequence[PrecheckRow], minimum: float) -> List[PrecheckRow]:
    return [r for r in ranked(rows) if r.net_gain_pct >= minimum]


def pick_configuration(rows: Sequence[PrecheckRow], minimum: float) -> PrecheckRow:
    """The configuration the model stage uses, from rows measured on training views only. The ray
    workload is the model stage's; the plan lets culling in only where the pre-check clears it
    and the ray workload does not. Ties go to the first row. With nothing clearing (a quick run
    goes on regardless), the best ray row."""
    rank = ranked(rows)
    if not rank:
        raise TableMismatch("no ranked pre-check row")
    rays = [r for r in rank if r.workload == "W_ray"]
    culls = [r for r in rank if r.workload == "W_cull"]
    for pool in ([r for r in rays if r.net_gain_pct >= minimum], [r for r in culls if r.net_gain_pct >= minimum], rays, culls):
        if pool:
            return max(pool, key=lambda r: r.net_gain_pct)
    raise TableMismatch("no ranked pre-check row")


def format_row(r: PrecheckRow) -> str:
    share = " / ".join(f"{100.0 * s:.0f}" for s in r.depth_share)
    return (f"| {r.config} | {r.workload} | {r.net_gain_pct:.3f} | {r.best_shell_gain_pct:.3f} | {r.gross_gain_pct:.3f} | {r.top_only_gain_pct:.3f} | "
            f"{r.oracle_vs_sah_pct:.3f} | {r.whole_vs_sah_pct:.3f} | {share} | {'union mismatch' if r.flagged else ''} |")


# -- tree rows and picks --------------------------------------------------------------------

def read_tree_rows(path: Path) -> List[Row]:
    """The rows of a predictions CSV v1, tree mode."""
    rows: List[Row] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            parts = line.split(",")
            rows.append([int(parts[0]), int(parts[1]), int(parts[2]), *[float(x) for x in parts[3:]]])
    return rows


def write_picks(path: Path, views: Sequence[int], picks: np.ndarray, header: Mapping[str, str]) -> int:
    """view,cell,depth, one row per cell, under a fingerprint header. Returns the row count."""
    lines = [f"# {k}={v}" for k, v in header.items()]
    for i, view in enumerate(views):
        lines += [f"{int(view)},{cell},{int(depth)}" for cell, depth in enumerate(picks[i])]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return sum(len(p) for p in picks)


def read_score(path: Path) -> Dict[int, Dict[str, float]]:
    with open(path, newline="", encoding="utf-8") as f:
        return {int(r.pop("view")): {k: float(v) for k, v in r.items()} for r in csv.DictReader(f)}


def pooled(score: Mapping[int, Mapping[str, float]], key: str, views: Optional[Sequence[int]] = None) -> float:
    return float(sum(score[int(v)][key] for v in (score if views is None else views)))
