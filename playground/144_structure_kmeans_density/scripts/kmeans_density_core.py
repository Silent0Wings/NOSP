"""
Idea 144: idea 71's k-means structure swap, sized by the training density, with an abstain rule and an O(1) lookup.
Pure numpy on recorded per-view costs. No model, no tool, no file is read or written here.

    density      training views per cluster and per direction cell: reported before any pick is scored
    headroom     per-view ceiling / best single: a mesh with nothing to win is marked, never failed silently
    k            the largest candidate whose fit leaves every cluster at least `min_views` training views
    fit          exact Hamerly k-means: the clustering of Lloyd's algorithm, with most distances skipped
    abstain      a key farther from its nearest centre than factor x that cluster's radius takes the best single
    table        a direction-cell x distance-band table of the picks: the per-view decision is one lookup

Idea 71's functions (clean_table, view_keys, best_single, assign, Lloyd's kmeans, cluster_structures, the seeded
starting centres, the pooled ratio) are loaded by path from its `swap_core.py`; the grid table is idea 141's
`decision_timing.py`, also by path. Random draws stay in idea 71's `split_kmeans_centres` (rule 9).
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path) -> Any:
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


D = _load("x144_idea141_decision_timing",
          _PLAYGROUND / "141_selection_calibrated_fallback" / "scripts" / "decision_timing.py")
SWAP = _load("x144_idea71_swap_core", _PLAYGROUND / "71_structure_kmeans_swap" / "scripts" / "swap_core.py")

PATHS: Tuple[str, ...] = ("cluster", "single")  # the fallback chain: the cluster's structure, else the best single
REGION_PER_SIDE = 4                             # 96 direction cells (idea 65's), for the per-region density report
BOUND_SLACK = 1e-9                              # relative slack on the bound test, against rounding in the bounds


# -- exact Hamerly k-means ------------------------------------------------------------------

def _sq_dist(x: np.ndarray, centres: np.ndarray) -> np.ndarray:
    """(N, k) squared distances, the formula of idea 71's `assign` (so an argmin over them is its argmin)."""
    out = np.empty((len(x), len(centres)), np.float64)
    for start in range(0, len(x), SWAP.CHUNK):
        block = x[start:start + SWAP.CHUNK]
        out[start:start + SWAP.CHUNK] = ((block[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
    return out


def _two_nearest(d2: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(label, distance to it, distance to the second nearest centre; inf with one centre)."""
    labels = d2.argmin(axis=1)
    rows = np.arange(len(d2))
    upper = np.sqrt(d2[rows, labels])
    if d2.shape[1] == 1:
        return labels, upper, np.full(len(d2), np.inf)
    rest = d2.copy()
    rest[rows, labels] = np.inf
    return labels, upper, np.sqrt(rest.min(axis=1))


def hamerly_kmeans(x: np.ndarray, centres0: np.ndarray, iters: int) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Lloyd's clustering from the given starting centres for `iters` rounds, by Hamerly's bounds: one upper bound
    (distance to the assigned centre) and one lower bound (distance to the second nearest) per point, and half the
    distance from each centre to its nearest other centre. A point whose upper bound is under either keeps its
    cluster with no distance computed. An empty cluster keeps its centre. Returns (centres, the nearest final centre
    of each row, stats), as idea 71's `kmeans` does; stats counts the point-centre distances computed and skipped."""
    x = np.asarray(x, np.float64)
    centres = np.array(centres0, np.float64, copy=True)
    n, k = len(x), len(centres)
    if n == 0 or k == 0 or x.ndim != 2 or centres.ndim != 2 or x.shape[1] != centres.shape[1]:
        raise ValueError("k-means needs (N, d) points and (k, d) starting centres, neither empty")
    labels, upper, lower = _two_nearest(_sq_dist(x, centres))
    computed = n * k
    steps = 1
    for _ in range(int(iters)):
        moved = np.zeros(k, np.float64)
        for j in range(k):
            member = labels == j
            if member.any():
                new = x[member].mean(axis=0)  # the same mean as Lloyd's, so the centres are bit-identical
                moved[j] = float(np.sqrt(((new - centres[j]) ** 2).sum()))
                centres[j] = new
        # Every centre moved by at most `moved`, so the shifted bounds are still bounds.
        upper = upper + moved[labels]
        if k > 1:
            order = np.argsort(moved)
            largest, second = moved[order[-1]], moved[order[-2]]
            lower = lower - np.where(labels == order[-1], second, largest)
            cc = np.sqrt(_sq_dist(centres, centres))
            cc[np.arange(k), np.arange(k)] = np.inf
            half = 0.5 * cc.min(axis=1)
            bound = np.maximum(half[labels], lower)
        else:
            bound = np.full(n, np.inf)
        need = np.nonzero(upper >= bound * (1.0 - BOUND_SLACK))[0]
        if need.size:
            upper[need] = np.sqrt(((x[need] - centres[labels[need]]) ** 2).sum(axis=1))  # tighten the upper bound
            computed += int(need.size)
            need = need[upper[need] >= bound[need] * (1.0 - BOUND_SLACK)]
        if need.size:
            labels[need], upper[need], lower[need] = _two_nearest(_sq_dist(x[need], centres))
            computed += int(need.size) * k
        steps += 1
    possible = n * k * steps
    return centres, labels.astype(np.int64), {"assign_steps": steps, "distances_possible": int(possible),
                                               "distances_computed": int(min(computed, possible)),
                                               "skipped_share": float(max(0.0, 1.0 - computed / possible))}


def fit_from_seed(x: np.ndarray, k: int, seed: int, iters: int) -> Dict[str, Any]:
    """One fit: idea 71's seeded starting centres (its split_kmeans_centres), then Hamerly."""
    centres, labels, stats = hamerly_kmeans(x, SWAP.split_kmeans_centres(x, k, seed), iters)
    return {"k": int(k), "centres": centres, "labels": labels, "stats": stats}


# -- density --------------------------------------------------------------------------------

def cluster_density(labels: np.ndarray, k: int) -> Dict[str, Any]:
    """Training views per cluster: min, median, mean and max over the non-empty clusters, and the empty count."""
    sizes = np.bincount(np.asarray(labels, np.int64), minlength=int(k))
    filled = sizes[sizes > 0]
    if filled.size == 0:
        raise ValueError("no cluster has a member")
    return {"k": int(k), "empty_clusters": int((sizes == 0).sum()), "views_min": int(filled.min()),
            "views_median": float(np.median(filled)), "views_mean": float(filled.mean()),
            "views_max": int(filled.max()), "sizes": sizes.astype(int).tolist()}


def region_density(directions: np.ndarray, train: np.ndarray, test: np.ndarray,
                   per_side: int = REGION_PER_SIDE) -> Dict[str, Any]:
    """Training and held-out views per direction cell (idea 65's cube-map cells), and the held-out views that sit
    in a cell with no training view (the unseen region)."""
    cells = D.cell_index(np.asarray(directions, np.float64), per_side)
    count = D.FACES * per_side * per_side
    train_n = np.bincount(cells[np.asarray(train, bool)], minlength=count)
    test_n = np.bincount(cells[np.asarray(test, bool)], minlength=count)
    seen = train_n[train_n > 0]
    unseen = int(test_n[train_n == 0].sum())
    return {"cells_total": int(count), "cells_with_training_views": int((train_n > 0).sum()),
            "train_views_per_cell_min": int(seen.min()) if seen.size else 0,
            "train_views_per_cell_median": float(np.median(seen)) if seen.size else 0.0,
            "train_views_per_cell_max": int(seen.max()) if seen.size else 0,
            "heldout_cells": int((test_n > 0).sum()),
            "heldout_views": int(test_n.sum()), "heldout_views_in_cells_without_training": unseen,
            "heldout_share_in_cells_without_training": float(unseen / test_n.sum()) if test_n.sum() else 0.0,
            "train_per_cell": train_n.astype(int).tolist(), "heldout_per_cell": test_n.astype(int).tolist()}


def unseen_cell_mask(directions: np.ndarray, train: np.ndarray, rows: np.ndarray,
                     per_side: int = REGION_PER_SIDE) -> np.ndarray:
    """(len(rows),) True where the row's direction cell holds no training view."""
    cells = D.cell_index(np.asarray(directions, np.float64), per_side)
    train_n = np.bincount(cells[np.asarray(train, bool)], minlength=D.FACES * per_side * per_side)
    return train_n[cells[np.asarray(rows, np.int64)]] == 0


# -- headroom -------------------------------------------------------------------------------

def headroom(costs: np.ndarray, rows: np.ndarray, single: int, min_headroom: float) -> Dict[str, Any]:
    """Per-view ceiling / best single on `rows`: the most any per-view pick can win there. `no_headroom` is true
    when 1 - that ratio is under `min_headroom` (or the ratio is not finite)."""
    part = np.asarray(costs, np.float64)[np.asarray(rows, np.int64)]
    ratio = SWAP.pooled_ratio(part.min(axis=1), part[:, int(single)])
    room = 1.0 - ratio if np.isfinite(ratio) else float("nan")
    return {"views": int(len(part)), "ceiling_vs_single": ratio, "headroom": room,
            "no_headroom": bool(not np.isfinite(room) or room < float(min_headroom))}


# -- k from the training density ------------------------------------------------------------

def choose_k(x: np.ndarray, candidates: Sequence[int], seed: int, iters: int, min_views: int) -> Dict[str, Any]:
    """The largest candidate k whose fit on the training keys has no empty cluster and at least `min_views` views in
    every cluster. Reads keys only, never a cost. When no candidate meets it, `density_met` is False and the fit is
    None: the policy then answers the best single everywhere."""
    x = np.asarray(x, np.float64)
    ordered = sorted({int(k) for k in candidates})
    if not ordered or ordered[0] < 1:
        raise ValueError("k candidates must be positive")
    tried: List[Dict[str, Any]] = []
    chosen: Optional[Dict[str, Any]] = None
    for k in ordered:
        if k > len(x):
            tried.append({"k": k, "fits": False, "reason": f"only {len(x)} training views"})
            continue
        fit = fit_from_seed(x, k, seed, iters)
        dens = cluster_density(fit["labels"], k)
        ok = dens["empty_clusters"] == 0 and dens["views_min"] >= int(min_views)
        tried.append({"k": k, "fits": bool(ok), "views_min": dens["views_min"], "empty_clusters": dens["empty_clusters"],
                      "skipped_share": fit["stats"]["skipped_share"]})
        if ok:
            chosen = fit
    return {"density_met": chosen is not None, "k": None if chosen is None else int(chosen["k"]), "fit": chosen,
            "tried": tried, "min_views": int(min_views)}


# -- the abstain rule, the exact pick and the table ---------------------------------------------

def cluster_radii(x: np.ndarray, centres: np.ndarray, labels: np.ndarray) -> np.ndarray:
    """(k,) each cluster's radius: the largest distance from its centre to one of its training members (0 when it
    has none, so an empty cluster serves only a key that sits exactly on its centre)."""
    x = np.asarray(x, np.float64)
    centres = np.asarray(centres, np.float64)
    labels = np.asarray(labels, np.int64)
    dist = np.sqrt(((x - centres[labels]) ** 2).sum(axis=1))
    radii = np.zeros(len(centres), np.float64)
    np.maximum.at(radii, labels, dist)
    return radii


def exact_pick(keys: np.ndarray, centres: np.ndarray, columns: np.ndarray, radii: np.ndarray, factor: float,
               single: int) -> Tuple[np.ndarray, np.ndarray]:
    """(column of each key, True where a cluster served it). The nearest centre serves a key when the key is within
    factor x that cluster's radius of it; any other key abstains and takes the best single. One vectorised call."""
    keys = np.asarray(keys, np.float64)
    centres = np.asarray(centres, np.float64)
    if factor < 0.0:
        raise ValueError("the abstain factor is negative")
    nearest = SWAP.assign(keys, centres)
    dist = np.sqrt(((keys - centres[nearest]) ** 2).sum(axis=1))
    served = dist <= float(factor) * np.asarray(radii, np.float64)[nearest]
    return np.where(served, np.asarray(columns, np.int64)[nearest], int(single)).astype(np.int64), served


def shell_log_radii(radii: np.ndarray, shells: np.ndarray) -> np.ndarray:
    """(S,) mean log radius of each shell, ascending: one value per shell however the radii round."""
    radii = np.asarray(radii, np.float64)
    shells = np.asarray(shells, np.int64)
    out = np.sort(np.array([np.log(radii[shells == s]).mean() for s in np.unique(shells)], np.float64))
    if np.any(np.diff(out) <= 0.0):
        raise ValueError("two shells have the same mean log radius")
    return out


def build_table(centres: Optional[np.ndarray], columns: Optional[np.ndarray], radii: Optional[np.ndarray],
                factor: float, per_side: int, shell_logs: Sequence[float]) -> Any:
    """The direction-to-cluster table: one entry per direction cell x distance band (one band per shell). An entry
    is the structure column of the cluster that serves the key's centre, or NO_ANSWER where the abstain rule fires
    there. With no fit (the density was not met) every entry is NO_ANSWER."""
    edges = D.band_edges(shell_logs, len(np.unique(np.asarray(shell_logs, np.float64))))
    count = D.FACES * int(per_side) * int(per_side) * (len(edges) + 1)
    if centres is None:
        return D.GridTable(int(per_side), edges, np.full(count, D.NO_ANSWER, np.int32))
    dirs, logs = D.key_centres(int(per_side), edges, shell_logs)
    pick, served = exact_pick(np.concatenate([dirs, logs[:, None]], axis=1), centres, columns, radii, factor, 0)
    table = D.GridTable(int(per_side), edges, np.where(served, pick, D.NO_ANSWER).astype(np.int32))
    D.check_table(table)
    return table


def table_pick(table: Any, keys: np.ndarray, single: int) -> Tuple[np.ndarray, np.ndarray]:
    """(column of each key, True where the table held an answer): the shipped per-view decision, one lookup."""
    keys = np.asarray(keys, np.float64)
    return D.lookup(table, keys[:, :3], keys[:, 3], int(single))


# -- one split, one seed --------------------------------------------------------------------

def _arm(ct: np.ndarray, pick: np.ndarray, served: np.ndarray, single: int, unseen: np.ndarray) -> Dict[str, Any]:
    cost = ct[np.arange(len(ct)), pick]
    shares = D.path_shares(["cluster" if s else "single" for s in served], PATHS)
    return {"vs_single": SWAP.pooled_ratio(cost, ct[:, single]), "vs_sah": SWAP.pooled_ratio(cost, ct[:, 0]),
            "shares": shares,
            "abstain_share_in_unseen_cells": float((~served[unseen]).mean()) if unseen.any() else float("nan"),
            "abstain_share_in_seen_cells": float((~served[~unseen]).mean()) if (~unseen).any() else float("nan"),
            "picks_by_column": np.bincount(pick, minlength=ct.shape[1]).astype(int).tolist(),
            "cost": cost, "pick": pick}


def evaluate(keys: np.ndarray, costs: np.ndarray, direction_ids: np.ndarray, shells: np.ndarray, train: np.ndarray,
             test: np.ndarray, seed: int, *, candidates: Sequence[int], iters: int, min_views: int,
             abstain_factor: float, per_side: int, k_reference: int) -> Dict[str, Any]:
    """Fit on the training rows only, score the held-out rows. `keys` is idea 71's (N, 4) view_keys, `costs` its
    clean_table (column 0 the default SAH). Three arms on the same held-out views:

        table     the shipped policy (gated): the table lookup, the best single where it holds no answer
        exact     the nearest centre per view with the same abstain rule (reported: the table's quantisation cost)
        kmeans71  idea 71's arm: `k_reference` clusters, no abstain (reported)

    The per-view rows (costs, picks) are under "rows", the fitted parts under "model"; the rest is plain numbers."""
    keys = np.asarray(keys, np.float64)
    costs = np.asarray(costs, np.float64)
    train = np.asarray(train, bool)
    test = np.asarray(test, bool)
    if costs.ndim != 2 or costs.shape[1] < 2 or not (np.isfinite(costs).all() and np.all(costs > 0.0)):
        raise ValueError("costs must be (N, 1 + E), finite and positive: clean_table() first")
    if (train & test).any():
        raise ValueError("a view is both training and held-out")
    train_idx, test_idx = np.nonzero(train)[0], np.nonzero(test)[0]
    if len(train_idx) == 0 or len(test_idx) == 0:
        raise ValueError(f"empty part: training {len(train_idx)}, held-out {len(test_idx)}")

    single = SWAP.best_single(costs, train_idx)
    x = keys[train_idx]
    chosen = choose_k(x, candidates, seed, iters, min_views)
    logs = shell_log_radii(np.exp(keys[:, 3]), shells)
    fit = chosen["fit"]
    if fit is None:
        centres = columns = radii = None
        table = build_table(None, None, None, abstain_factor, per_side, logs)
        exact, exact_served = np.full(len(test_idx), single, np.int64), np.zeros(len(test_idx), bool)
    else:
        centres = fit["centres"]
        columns = SWAP.cluster_structures(costs[train_idx], fit["labels"], fit["k"], single)
        radii = cluster_radii(x, centres, fit["labels"])
        table = build_table(centres, columns, radii, abstain_factor, per_side, logs)
        exact, exact_served = exact_pick(keys[test_idx], centres, columns, radii, abstain_factor, single)
    picked, served = table_pick(table, keys[test_idx], single)

    ct = costs[test_idx]
    unseen = unseen_cell_mask(keys[:, :3], train, test_idx)
    arms = {"table": _arm(ct, picked, served, single, unseen),
            "exact": _arm(ct, exact, exact_served, single, unseen)}
    reference: Optional[Dict[str, Any]] = None
    if int(k_reference) <= len(x):
        ref = fit_from_seed(x, int(k_reference), seed, iters)
        ref_columns = SWAP.cluster_structures(costs[train_idx], ref["labels"], ref["k"], single)
        ref_pick = ref_columns[SWAP.assign(keys[test_idx], ref["centres"])]
        arms["kmeans71"] = _arm(ct, ref_pick, np.ones(len(test_idx), bool), single, unseen)
        reference = {"density": cluster_density(ref["labels"], ref["k"]), "skipped_share": ref["stats"]["skipped_share"]}

    rows = {"heldout": test_idx, "directions": np.asarray(direction_ids, np.int64)[test_idx],
            "single_cost": ct[:, single], "single_column": int(single)}
    for name, arm in arms.items():
        rows[f"{name}_cost"] = arm.pop("cost")
        rows[f"{name}_pick"] = arm.pop("pick")
    entries = np.asarray(table.entries)
    return {
        "train_views": int(len(train_idx)), "heldout_views": int(len(test_idx)), "single_column": int(single),
        "k": chosen["k"], "density_met": bool(chosen["density_met"]), "k_tried": chosen["tried"],
        "density": None if fit is None else cluster_density(fit["labels"], fit["k"]),
        "hamerly": None if fit is None else fit["stats"],
        "reference": reference,
        "table_keys": int(entries.size), "table_keys_answered": int((entries >= 0).sum()),
        "table_exact_agreement": float((picked == exact).mean()),
        "ceiling_vs_single": SWAP.pooled_ratio(ct.min(axis=1), ct[:, single]),
        "single_vs_sah": SWAP.pooled_ratio(ct[:, single], ct[:, 0]),
        "heldout_views_in_unseen_cells": int(unseen.sum()),
        "arms": arms, "rows": rows,
        "model": {"table": table, "centres": centres, "columns": columns, "radii": radii},
    }


# -- gate rows ------------------------------------------------------------------------------

def worst_of(values: Sequence[float]) -> float:
    """The largest value, or NaN when any value is NaN (no criterion accepts NaN)."""
    vals = [float(v) for v in values]
    if not vals or any(not np.isfinite(v) for v in vals):
        return float("nan")
    return max(vals)


def original_row(mesh: str, per_seed: Sequence[Mapping[str, float]]) -> Dict[str, Any]:
    """Idea 71's row (the original gate, reported only since owner_decisions item 64): the worst seed, for the ratio
    and for the upper bound of its CI."""
    return {"unit": mesh, "ratio_vs_best_single": worst_of([s["ratio"] for s in per_seed]),
            "ratio_vs_best_single_ci_upper": worst_of([s["ci_high"] for s in per_seed])}


def gate_reading(mesh: str, seen: Mapping[str, float], unseen: Mapping[str, float], no_headroom: bool,
                 harm_bound: float = 1.0) -> Dict[str, Any]:
    """The deciding gate's row of one mesh (the owner's accepted proposal, owner_decisions item 64). `seen` and
    `unseen` are worst-seed rows (ratio, ci_high) on the seen split (interleaved) and the unseen one (cap_holdout).

        with headroom     seen ratio < 1 and its CI upper < 1, and unseen ratio <= harm_bound (do no harm)
        without headroom  seen ratio <= harm_bound and unseen ratio <= harm_bound (do no harm; nothing to win)

    The limits differ per mesh, so the row carries three 0/1 metrics the GateSpec reads with fixed thresholds:
    `seen_ok`, `seen_ci_ok` (1 on a no-headroom mesh, where no CI is asked) and `unseen_ok`. A NaN is never ok."""
    def ok(value: float, strict: bool) -> bool:
        return bool(np.isfinite(value) and (value < 1.0 if strict else value <= harm_bound))
    unseen_ok = ok(float(unseen["ratio"]), False)
    if no_headroom:
        seen_ok, seen_ci_ok = ok(float(seen["ratio"]), False), True
        rule = "do no harm (no headroom)"
    else:
        seen_ok, seen_ci_ok = ok(float(seen["ratio"]), True), ok(float(seen["ci_high"]), True)
        rule = "win on seen directions, do no harm on unseen"
    passed = seen_ok and seen_ci_ok and unseen_ok
    return {"unit": mesh, "rule": rule, "no_headroom": bool(no_headroom), "passes": bool(passed),
            "seen_ok": bool(seen_ok), "seen_ci_ok": bool(seen_ci_ok), "unseen_ok": bool(unseen_ok),
            "seen_ratio": float(seen["ratio"]), "seen_ci_high": float(seen["ci_high"]),
            "unseen_ratio": float(unseen["ratio"])}
