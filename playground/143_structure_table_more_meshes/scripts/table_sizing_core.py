"""
Idea 143: a direction x distance-band table sized by the training data, on recorded per-view costs.
Pure numpy: no model, no tool, no file is read or written here, and no random number is drawn.

    clean_costs       (N, M) cost table, column 0 the default SAH; an unmeasured entry is charged the default SAH
    headroom          the per-view ceiling against the best single structure, measured before any table
    choose_size       the largest table (cells per side x distance bands) the training-view density supports
    fit_entries       one answer per key from its training views; a thin or empty key has NO_ANSWER
    fill_nearest      idea 65's rule (reported arm): an unanswered key takes the nearest answered cell of its band
    apply_entries     held-out views look their key up; NO_ANSWER takes the best single structure
    evaluate_unit     one mesh x split: the gated arm and the two reported arms
    gate_reading      the gate's per-unit limits and rows (owner proposal accepted, item 64): this decides
    original_reading  idea 65's criterion on the same units (reported, never the verdict)
    priced_inputs     the inputs of the counted (time) ratio, or None when a picked structure has no recorded price

The keying (idea 65's cube-map cell, a log-radius band) is idea 141's `decision_timing.py`, loaded by path: it is the
contract of the C++ lookup tool, so the table scored here is the table the tool times.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
DECISION_TIMING = _PLAYGROUND / "141_selection_calibrated_fallback" / "scripts" / "decision_timing.py"


def _load(name: str, path: Path) -> Any:
    """Import one file of another idea under a private module name (registered before it runs, loaded once)."""
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, str(path))
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    return module


D = _load("x143_idea141_decision_timing", DECISION_TIMING)
NO_ANSWER = int(D.NO_ANSWER)
FACES = int(D.FACES)
PATHS: Tuple[str, ...] = ("table", "best_single")  # the fallback chain, in order


# -- costs ----------------------------------------------------------------------------------

def clean_costs(member_costs: np.ndarray) -> Tuple[np.ndarray, int]:
    """((N, M) float64, entries charged). Column 0 is the default SAH and must be finite and positive on every view.
    Any other entry that is not finite and positive is charged that view's default SAH cost (idea 71's rule: a
    structure rejected on a view pays the tree every view can fall back to). The input is not changed."""
    costs = np.array(member_costs, dtype=np.float64, copy=True)
    if costs.ndim != 2 or costs.shape[1] < 2 or costs.shape[0] == 0:
        raise ValueError("costs must be (N, M) with the default SAH first and at least one other structure")
    sah = costs[:, 0]
    if not (np.isfinite(sah).all() and np.all(sah > 0.0)):
        raise ValueError("the default SAH cost must be finite and positive on every view")
    bad = ~(np.isfinite(costs) & (costs > 0.0))
    costs[bad] = np.broadcast_to(sah[:, None], costs.shape)[bad]
    return costs, int(bad.sum())


def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline); NaN unless every value is finite and the baseline total is positive."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    total = float(baseline.sum())
    if not (np.isfinite(cost).all() and np.isfinite(baseline).all()) or total <= 0.0:
        return float("nan")
    return float(cost.sum() / total)


def best_single(costs: np.ndarray, train_rows: np.ndarray) -> int:
    """The column with the lowest pooled cost over the training views; a tie keeps the lower column."""
    train = np.asarray(costs, np.float64)[np.asarray(train_rows, np.int64)]
    if not len(train) or not np.isfinite(train).all():
        raise ValueError("best single needs finite costs on at least one training view")
    return int(np.argmin(train.sum(axis=0)))


# -- headroom (before any table) ------------------------------------------------------------

def headroom(costs: np.ndarray, train_rows: np.ndarray, heldout_rows: np.ndarray, min_headroom: float) -> Dict[str, Any]:
    """The per-view ceiling (cheapest column per view) over the best single structure of the training views.
    `ceiling_train` decides `no_headroom` (no held-out cost is read for it): above 1 - min_headroom, even a perfect
    per-view pick on the views the table is fitted on cannot reach the gate. `ceiling_heldout` is reported only."""
    if not 0.0 <= min_headroom < 1.0:
        raise ValueError("min_headroom must be in [0, 1)")
    costs = np.asarray(costs, np.float64)
    train_rows, heldout_rows = np.asarray(train_rows, np.int64), np.asarray(heldout_rows, np.int64)
    single = best_single(costs, train_rows)
    train, held = costs[train_rows], costs[heldout_rows]
    ceiling_train = pooled_ratio(train.min(axis=1), train[:, single])
    return {"best_single": single,
            "ceiling_train": ceiling_train,
            "ceiling_heldout": pooled_ratio(held.min(axis=1), held[:, single]),
            "no_headroom": bool(not ceiling_train <= 1.0 - float(min_headroom)),
            "train_views": int(len(train_rows)), "heldout_views": int(len(heldout_rows))}


# -- the size, from the training density ----------------------------------------------------

def density(keys: np.ndarray, key_count: int) -> Dict[str, Any]:
    """Training views per key: the share of keys with none, and min / 10th percentile / median / max over the keys
    that have some."""
    counts = np.bincount(np.asarray(keys, np.int64), minlength=int(key_count))
    if len(counts) != key_count:
        raise ValueError("a key is outside the table")
    filled = counts[counts > 0]
    if not filled.size:
        raise ValueError("no training view")
    return {"keys": int(key_count), "empty_keys": int((counts == 0).sum()),
            "empty_share": float((counts == 0).mean()),
            "views_per_key_min": int(filled.min()), "views_per_key_p10": float(np.percentile(filled, 10.0)),
            "views_per_key_median": float(np.median(filled)), "views_per_key_max": int(filled.max())}


def choose_size(directions: np.ndarray, log_radii: np.ndarray, train_rows: np.ndarray, shell_log_radii: Sequence[float],
                per_sides: Sequence[int], band_counts: Sequence[int], *, min_views_per_key: int,
                max_empty_share: float) -> Dict[str, Any]:
    """The candidate (per_side, bands) with the most keys whose training density passes both limits: the 10th
    percentile of training views per non-empty key >= min_views_per_key, and the share of keys with no training view
    <= max_empty_share. A tie on the key count keeps fewer bands, then the smaller per_side. Reads positions only,
    never a cost. When no candidate passes, the smallest candidate is taken and `rule_met` is False."""
    if min_views_per_key < 1 or not 0.0 <= max_empty_share <= 1.0:
        raise ValueError("min_views_per_key must be >= 1 and max_empty_share in [0, 1]")
    train_rows = np.asarray(train_rows, np.int64)
    d = np.asarray(directions, np.float64)[train_rows]
    r = np.asarray(log_radii, np.float64)[train_rows]
    shells = np.unique(np.asarray(shell_log_radii, np.float64))
    candidates: List[Dict[str, Any]] = []
    for bands in sorted(set(int(b) for b in band_counts)):
        if bands < 1 or bands > len(shells):
            continue  # more bands than shells cannot be cut
        edges = D.band_edges(shells, bands)
        for per_side in sorted(set(int(p) for p in per_sides)):
            if per_side < 1:
                raise ValueError("per_side must be at least 1")
            key_count = FACES * per_side * per_side * bands
            stats = density(D.grid_keys(d, r, per_side, edges), key_count)
            stats.update({"per_side": per_side, "bands": bands,
                          "passes": bool(stats["views_per_key_p10"] >= min_views_per_key
                                         and stats["empty_share"] <= max_empty_share)})
            candidates.append(stats)
    if not candidates:
        raise ValueError("no table candidate: check per_sides and band_counts against the shell count")
    order = lambda c: (-c["keys"], c["bands"], c["per_side"])  # noqa: E731
    passing = sorted((c for c in candidates if c["passes"]), key=order)
    chosen = passing[0] if passing else sorted(candidates, key=lambda c: (c["keys"], c["bands"], c["per_side"]))[0]
    return {"per_side": chosen["per_side"], "bands": chosen["bands"], "rule_met": bool(passing),
            "edges": D.band_edges(shells, chosen["bands"]), "density": chosen, "candidates": candidates}


# -- the table ------------------------------------------------------------------------------

def fit_entries(costs: np.ndarray, keys: np.ndarray, train_rows: np.ndarray, key_count: int, min_views: int) -> np.ndarray:
    """(key_count,) int32. A key with at least `min_views` training views keeps the column with the lowest pooled
    training cost there (a tie keeps the lower column); any other key, empty ones included, is NO_ANSWER.
    `keys` is the key of every view; only the training rows are read."""
    if min_views < 1:
        raise ValueError("min_views must be at least 1")
    train_rows = np.asarray(train_rows, np.int64)
    train = np.asarray(costs, np.float64)[train_rows]
    train_keys = np.asarray(keys, np.int64)[train_rows]
    if train_keys.size and (train_keys.min() < 0 or train_keys.max() >= key_count):
        raise ValueError("a key is outside the table")
    entries = np.full(int(key_count), NO_ANSWER, np.int32)
    present, counts = np.unique(train_keys, return_counts=True)
    for key in present[counts >= min_views]:
        entries[key] = int(np.argmin(train[train_keys == key].sum(axis=0)))
    return entries


def fill_nearest(entries: np.ndarray, per_side: int, bands: int) -> np.ndarray:
    """Idea 65's fill, per distance band: an unanswered key takes the answer of the nearest answered cell of the same
    band (largest dot product of the cell centres; a tie keeps the lower cell). A band with no answer stays
    NO_ANSWER. Returns a new array."""
    entries = np.array(entries, dtype=np.int32, copy=True)
    cells = FACES * per_side * per_side
    if entries.shape != (cells * bands,):
        raise ValueError(f"{entries.shape} entries, expected {cells} cells x {bands} bands")
    centres = D.cell_centers(per_side)
    grid = entries.reshape(cells, bands)  # key = cell * bands + band
    for band in range(bands):
        column = grid[:, band]
        filled = np.nonzero(column >= 0)[0]
        empty = np.nonzero(column < 0)[0]
        if filled.size and empty.size:
            nearest = np.argmax(centres[empty] @ centres[filled].T, axis=1)
            column[empty] = column[filled[nearest]]
    return entries


def apply_entries(entries: np.ndarray, keys: np.ndarray, costs: np.ndarray, rows: np.ndarray,
                  single: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(cost of each row, the column each row picked, True where the table answered). NO_ANSWER takes `single`."""
    rows = np.asarray(rows, np.int64)
    found = np.asarray(entries, np.int64)[np.asarray(keys, np.int64)[rows]]
    hit = found >= 0
    picks = np.where(hit, found, int(single)).astype(np.int64)
    return np.asarray(costs, np.float64)[rows, picks], picks, hit


def path_shares(hit: np.ndarray) -> Dict[str, float]:
    """The share of the views served by each path of the chain (table, then best single)."""
    return D.path_shares(["table" if h else "best_single" for h in np.asarray(hit, bool)], PATHS)


# -- one mesh x split -----------------------------------------------------------------------

def _arm(entries: np.ndarray, keys: np.ndarray, costs: np.ndarray, heldout: np.ndarray, single: int) -> Dict[str, Any]:
    cost, picks, hit = apply_entries(entries, keys, costs, heldout, single)
    single_cost = np.asarray(costs, np.float64)[heldout, single]
    return {"ratio_vs_best_single": pooled_ratio(cost, single_cost), "shares": path_shares(hit),
            "picks_by_column": np.bincount(picks, minlength=costs.shape[1]).astype(int).tolist(),
            "answered_keys": int((np.asarray(entries) >= 0).sum()),
            "rows": {"cost": cost, "picks": picks, "hit": hit}}


def evaluate_unit(costs: np.ndarray, directions: np.ndarray, log_radii: np.ndarray, train_rows: np.ndarray,
                  heldout_rows: np.ndarray, shell_log_radii: Sequence[float], *, per_sides: Sequence[int],
                  band_counts: Sequence[int], min_views_per_key: int, max_empty_share: float, fixed_per_side: int,
                  min_headroom: float) -> Dict[str, Any]:
    """One mesh x split, fitted on the training rows only and scored on the held-out rows.

        sized     gated: the density-sized table; thin and empty keys take the best single structure
        nearest   reported: the same size, every non-empty key answers, empty keys filled by idea 65's rule
        fixed     reported: idea 65's table (fixed_per_side per side, one band, nearest fill)
    """
    costs = np.asarray(costs, np.float64)
    train_rows, heldout_rows = np.asarray(train_rows, np.int64), np.asarray(heldout_rows, np.int64)
    if not len(train_rows) or not len(heldout_rows) or np.intersect1d(train_rows, heldout_rows).size:
        raise ValueError("training and held-out rows must both be non-empty and disjoint")
    if not (np.isfinite(costs).all() and np.all(costs > 0.0)):
        raise ValueError("costs must be finite and positive: clean_costs() first")
    room = headroom(costs, train_rows, heldout_rows, min_headroom)
    single = int(room["best_single"])
    size = choose_size(directions, log_radii, train_rows, shell_log_radii, per_sides, band_counts,
                       min_views_per_key=min_views_per_key, max_empty_share=max_empty_share)
    per_side, bands, edges = size["per_side"], size["bands"], size["edges"]
    key_count = FACES * per_side * per_side * bands
    keys = D.grid_keys(directions, log_radii, per_side, edges)
    sized_entries = fit_entries(costs, keys, train_rows, key_count, min_views_per_key)
    nearest_entries = fill_nearest(fit_entries(costs, keys, train_rows, key_count, 1), per_side, bands)
    fixed_edges = D.band_edges(shell_log_radii, 1)
    fixed_keys = D.grid_keys(directions, log_radii, fixed_per_side, fixed_edges)
    fixed_count = FACES * fixed_per_side * fixed_per_side
    fixed_entries = fill_nearest(fit_entries(costs, fixed_keys, train_rows, fixed_count, 1), fixed_per_side, 1)
    held = costs[heldout_rows]
    sized = _arm(sized_entries, keys, costs, heldout_rows, single)
    return {"headroom": room, "best_single": single,
            "size": {k: v for k, v in size.items() if k != "edges"}, "edges": np.asarray(edges, np.float32),
            "entries": sized_entries,
            "sized": sized,
            "nearest": _arm(nearest_entries, keys, costs, heldout_rows, single),
            "fixed": _arm(fixed_entries, fixed_keys, costs, heldout_rows, single),
            "single_cost": held[:, single],
            "table_vs_default_sah": pooled_ratio(sized["rows"]["cost"], held[:, 0]),
            "single_vs_default_sah": pooled_ratio(held[:, single], held[:, 0])}


# -- the gate (owner proposal accepted, item 64) and idea 65's original reading -------------

def gate_reading(units: Sequence[Mapping[str, Any]], *, gain_max_ratio: float, harm_max_ratio: float,
                     do_no_harm_splits: Sequence[str]) -> Dict[str, Any]:
    """Each unit is {"unit", "split", "ratio_vs_best_single", "no_headroom"}. A unit with headroom on a split with
    seen directions must reach gain_max_ratio. A `no_headroom` unit, and every unit of a split listed in
    `do_no_harm_splits` (no training view in the held-out region, so the fallback serves it), must only do no harm:
    ratio <= harm_max_ratio. A NaN ratio never passes. Each row carries `excess_vs_limit` = ratio - the unit's
    limit (NaN stays NaN): the gate's one criterion is excess_vs_limit <= 0."""
    rows = []
    for unit in units:
        ratio = float(unit["ratio_vs_best_single"])
        harm = bool(unit["no_headroom"]) or unit["split"] in tuple(do_no_harm_splits)
        bound = float(harm_max_ratio if harm else gain_max_ratio)
        rows.append({"unit": unit["unit"], "kind": "do_no_harm" if harm else "gain", "bound": bound,
                     "ratio_vs_best_single": ratio,
                     "excess_vs_limit": ratio - bound if np.isfinite(ratio) else float("nan"),
                     "passes": bool(np.isfinite(ratio) and ratio <= bound)})
    passed = sum(1 for r in rows if r["passes"])
    return {"rows": rows, "passed": passed, "total": len(rows),
            "reading": "PASS" if rows and passed == len(rows) else "FAIL"}


def original_reading(units: Sequence[Mapping[str, Any]], max_ratio: float) -> Dict[str, Any]:
    """Idea 65's criterion on the same units: every unit ratio <= max_ratio. Reported beside the verdict, never
    deciding. A NaN ratio never passes."""
    rows = []
    for unit in units:
        ratio = float(unit["ratio_vs_best_single"])
        rows.append({"unit": unit["unit"], "ratio_vs_best_single": ratio,
                     "passes": bool(np.isfinite(ratio) and ratio <= float(max_ratio))})
    passed = sum(1 for r in rows if r["passes"])
    return {"rows": rows, "passed": passed, "total": len(rows),
            "reading": "PASS" if rows and passed == len(rows) else "FAIL"}


# -- the counted (time) ratio's inputs ------------------------------------------------------

def priced_inputs(picks: np.ndarray, single: int, prices: Sequence[Optional[float]]) -> Optional[Tuple[np.ndarray, np.ndarray, int]]:
    """(price per used column, picks renumbered to those columns, the best single renumbered), for
    decision_timing.counted_ratio. `prices[c]` is column c's recorded ms per composite unit, or None when none is
    recorded. Returns None when a column the table or the baseline uses has no recorded price: nothing is priced
    from a guess."""
    picks = np.asarray(picks, np.int64)
    used = sorted(set(int(p) for p in picks) | {int(single)})
    for column in used:
        value = prices[column]
        if value is None or not np.isfinite(float(value)) or float(value) <= 0.0:
            return None
    position = {column: i for i, column in enumerate(used)}
    compact = np.array([position[int(p)] for p in picks], np.int64)
    return np.array([float(prices[c]) for c in used], np.float64), compact, position[int(single)]
