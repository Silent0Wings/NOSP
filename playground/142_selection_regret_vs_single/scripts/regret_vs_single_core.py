"""
Idea 142: the pure logic. numpy only; no model, no tool, no file is read or written here.

Idea 46's selector picks one structure per view. This module adds what the owner's finding of 2026-11-16 asked for:

    best single        the structure with the lowest pooled cost over the TRAINING views (the proposed baseline)
    abstain rule       a view farther than a threshold angle from every training direction does not trust the network;
                       the threshold is a factor x the median spacing of the training directions (training views only)
    abstain targets    the best single of all training views, or of the training views nearest to the view
    baked table        the shipped policy evaluated once at every (direction cell x shell) centre: the O(1) runtime path
    readings           idea 46's gate rows, and the proposed gate as a reading that decides nothing

Nothing here draws a random number. A choice is scored by looking up the cost nosp_structsel measured (rule 9).
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

POLICIES: Tuple[str, ...] = ("network_only", "abstain_best_single", "abstain_local_single")
SOURCES: Tuple[str, ...] = ("network", "local_single", "best_single")  # the paths of the chain, in order
NO_ANSWER = -1


# -- baselines ------------------------------------------------------------------------------

def best_single(costs: np.ndarray, train_rows: np.ndarray) -> int:
    """The entrant measured on every training view with the lowest pooled cost there (a tie keeps the lower index).
    Reads training rows only, so a deployed policy may use it."""
    train = np.asarray(costs, np.float64)[np.asarray(train_rows, np.int64)]
    usable = np.all(np.isfinite(train) & (train > 0.0), axis=0)
    if not len(train) or not usable.any():
        raise ValueError("no entrant has a measured cost on every training view")
    pooled = np.where(usable, train.sum(axis=0, where=np.isfinite(train)), np.inf)
    return int(np.argmin(pooled))


# -- the abstain rule -----------------------------------------------------------------------

MERGE_TOL_DEG = 0.01  # real view directions are >= 5.6 deg apart (poses.csv min_nn_raw_deg)


def distinct_directions(directions: np.ndarray) -> np.ndarray:
    """(D, 3) the distinct unit directions (one direction is traced at several shells)."""
    d = np.asarray(directions, np.float64)
    if d.ndim != 2 or d.shape[1] != 3 or not len(d):
        raise ValueError("directions must be (N, 3) and not empty")
    # Merge by ANGLE, not by rounding: the copies of one direction at different shells differ by float noise
    # (~1e-6 deg), so 9-decimal rounding kept them apart and the abstain threshold came out 0.00 deg (bug found
    # 2026-11-17, every view abstained). A row is kept when no EARLIER row lies within MERGE_TOL_DEG of it.
    cos_tol = math.cos(math.radians(MERGE_TOL_DEG))
    keep = np.ones(len(d), bool)
    for start in range(0, len(d), 1024):
        block = d[start:start + 1024] @ d[:start + 1024].T                 # rows vs every row up to the block's end
        rows = np.arange(start, start + len(block))
        earlier = np.arange(block.shape[1])[None, :] < rows[:, None]
        keep[rows] = ~np.any((block > cos_tol) & earlier, axis=1)
    return d[keep]


def nearest_angle_deg(directions: np.ndarray, reference: np.ndarray) -> np.ndarray:
    """(N,) angle of each direction to its nearest reference direction, in degrees."""
    dots = np.asarray(directions, np.float64) @ np.asarray(reference, np.float64).T
    return np.degrees(np.arccos(np.clip(dots.max(axis=1), -1.0, 1.0)))


def abstain_threshold_deg(train_directions: np.ndarray, factor: float) -> float:
    """factor x the median nearest-neighbour angle between the distinct training directions. It is the training
    set's own spacing: no held-out view and no cost enters it."""
    if not (math.isfinite(factor) and factor > 0.0):
        raise ValueError(f"the angle factor must be positive, got {factor}")
    d = distinct_directions(train_directions)
    if len(d) < 2:
        raise ValueError("the spacing of fewer than two training directions is undefined")
    dots = d @ d.T
    np.fill_diagonal(dots, -np.inf)
    spacing = np.degrees(np.arccos(np.clip(dots.max(axis=1), -1.0, 1.0)))
    return float(factor) * float(np.median(spacing))


def abstain_mask(directions: np.ndarray, train_directions: np.ndarray, threshold_deg: float) -> np.ndarray:
    """(N,) True where the view is farther than the threshold from every training direction."""
    return nearest_angle_deg(directions, distinct_directions(train_directions)) > float(threshold_deg)


def local_single(directions: np.ndarray, shells: np.ndarray, train_directions: np.ndarray, train_shells: np.ndarray,
                 train_costs: np.ndarray, neighbours: int, fallback: int) -> np.ndarray:
    """(N,) per view: the entrant with the lowest pooled cost over its `neighbours` nearest training views of the
    same shell. An entrant not measured on one of them is out. `fallback` when the shell has no training view or no
    entrant is measured on all of them. One distance matrix per shell, no loop over views."""
    directions = np.asarray(directions, np.float64)
    shells = np.asarray(shells, np.int64)
    train_directions = np.asarray(train_directions, np.float64)
    train_shells = np.asarray(train_shells, np.int64)
    train_costs = np.asarray(train_costs, np.float64)
    if neighbours < 1:
        raise ValueError("neighbours must be at least 1")
    if not len(train_directions) == len(train_shells) == len(train_costs) or len(directions) != len(shells):
        raise ValueError("directions, shells and costs do not pair")
    out = np.full(len(directions), int(fallback), np.int64)
    for shell in np.unique(shells):
        view = np.nonzero(shells == shell)[0]
        train = np.nonzero(train_shells == shell)[0]
        if not len(train):
            continue
        m = min(int(neighbours), len(train))
        order = np.argsort(-(directions[view] @ train_directions[train].T), axis=1, kind="stable")[:, :m]
        near = train_costs[train][order]                                  # (V, m, E)
        pooled = np.where(np.all(np.isfinite(near) & (near > 0.0), axis=1), near.sum(axis=1), np.inf)
        pick = np.argmin(pooled, axis=1)
        ok = np.isfinite(pooled[np.arange(len(view)), pick])
        out[view[ok]] = pick[ok]
    return out


# -- the policy -----------------------------------------------------------------------------

def policy_picks(policy: str, net_choices: np.ndarray, abstain: np.ndarray, single: int,
                 local: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(entrant of each view, the path that served it). network_only never abstains."""
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}; expected one of {POLICIES}")
    net = np.asarray(net_choices, np.int64)
    abstain = np.asarray(abstain, bool)
    local = np.asarray(local, np.int64)
    if not len(net) == len(abstain) == len(local):
        raise ValueError("network choices, abstain mask and local picks do not pair")
    if policy == "network_only":
        return net.copy(), np.full(len(net), "network", dtype=object)
    if policy == "abstain_best_single":
        return np.where(abstain, int(single), net), np.where(abstain, "best_single", "network").astype(object)
    return np.where(abstain, local, net), np.where(abstain, "local_single", "network").astype(object)


def shares(sources: Sequence[str]) -> Dict[str, float]:
    """The share of the views served by each path, in SOURCES order."""
    sources = list(sources)
    unknown = sorted(set(sources) - set(SOURCES))
    if unknown:
        raise ValueError(f"unknown path {unknown}")
    n = len(sources)
    return {name: (sources.count(name) / n if n else 0.0) for name in SOURCES}


# -- scoring --------------------------------------------------------------------------------

def pooled(values: np.ndarray) -> float:
    """Mean over the rows, NaN if any row has no measured cost."""
    values = np.asarray(values, np.float64)
    return float(values.mean()) if values.size and np.all(np.isfinite(values)) else math.nan


def ratio(num: float, den: float) -> float:
    return num / den if den > 0.0 else math.nan  # a NaN in either stays NaN


def score(picks: np.ndarray, costs: np.ndarray, single: int, global_best_costs: np.ndarray) -> Dict[str, Any]:
    """The policy's picks on the scored views, each looked up in the measured table. `costs` is (N, E) for exactly
    those views. Both baselines are reported: the global best of the whole sidecar (idea 46's gate) and the best
    single of the training views (the gate's baseline, item 64)."""
    costs = np.asarray(costs, np.float64)
    picks = np.asarray(picks, np.int64)
    if costs.ndim != 2 or len(picks) != len(costs) or len(global_best_costs) != len(costs):
        raise ValueError("picks, costs and the global-best costs do not pair")
    chosen = costs[np.arange(len(picks)), picks]
    single_cost = costs[:, int(single)]
    oracle = costs.min(axis=1)
    cost = pooled(chosen)
    return {"views": int(len(picks)), "chosen_costs": chosen, "single_costs": single_cost,
            "pooled_cost": cost, "pooled_best_single": pooled(single_cost), "pooled_oracle": pooled(oracle),
            "pooled_global_best": pooled(global_best_costs),
            "ratio_vs_global_best": ratio(cost, pooled(global_best_costs)),
            "ratio_vs_best_single": ratio(cost, pooled(single_cost)),
            "oracle_vs_best_single": ratio(pooled(oracle), pooled(single_cost)),
            "oracle_vs_global_best": ratio(pooled(oracle), pooled(global_best_costs)),
            "best_single_vs_global_best": ratio(pooled(single_cost), pooled(global_best_costs)),
            "unmeasured_choices": int((~np.isfinite(chosen)).sum()),
            "picked_away_from_single": float(np.mean(picks != int(single)))}


# -- the baked table ------------------------------------------------------------------------

def baked_entries(picks: np.ndarray, sources: Sequence[str]) -> np.ndarray:
    """(K,) int32 table entries from the shipped policy at every key centre: its pick, or NO_ANSWER where the policy
    fell to the best single (the lookup then serves the fallback, so the table never stores a second copy of it)."""
    picks = np.asarray(picks, np.int64)
    sources = np.asarray(list(sources), dtype=object)
    if len(picks) != len(sources):
        raise ValueError("picks and sources do not pair")
    if np.any(picks < 0):
        raise ValueError("a pick is negative")
    return np.where(sources == "best_single", NO_ANSWER, picks).astype(np.int32)


def table_usage(entries: np.ndarray, hit: np.ndarray) -> Dict[str, float]:
    """How much of the table holds an answer, and the share of the scored views a stored answer served."""
    entries = np.asarray(entries)
    hit = np.asarray(hit, bool)
    return {"keys": int(entries.size), "keys_with_answer": int((entries >= 0).sum()),
            "share_table": float(hit.mean()) if hit.size else 0.0,
            "share_best_single": float((~hit).mean()) if hit.size else 0.0}


# -- the gate rows and the original-gate reading ----------------------------------------------

def gate_rows(results: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]], splits: Sequence[str],
              seeds: Sequence[Any], bounds: Mapping[str, float], *, net_arm: str = "regret",
              other_arm: str = "ce") -> List[Dict[str, Any]]:
    """The deciding rows (owner_decisions item 64, 2026-11-16), one per seed x split: results[split][seed][arm] is the
    shipped policy's score for that network. The criterion is shipped policy / best single of the training views <=
    the split's limit. The limit differs per split, so the row carries `excess_vs_best_single_limit` = ratio - limit,
    which the GateSpec compares with 0. A NaN ratio gives a NaN excess, which no criterion accepts. Regret vs CE is a
    reported column."""
    rows = []
    for split in splits:
        if split not in bounds:
            raise ValueError(f"the gate has no limit for split {split!r}")
        limit = float(bounds[split])
        for seed in seeds:
            unit = results[split][str(seed)]
            value = float(unit[net_arm]["ratio_vs_best_single"])
            rows.append({"unit": f"{split}/{seed}", "split": split, "ratio_vs_best_single": value, "bound": limit,
                         "excess_vs_best_single_limit": value - limit if math.isfinite(value) else math.nan,
                         "ok": bool(math.isfinite(value) and value <= limit),
                         "oracle_vs_best_single": float(unit[net_arm]["oracle_vs_best_single"]),
                         "regret_vs_ce": ratio(float(unit[net_arm]["pooled_cost"]), float(unit[other_arm]["pooled_cost"]))})
    return rows


def original_reading(results: Mapping[str, Mapping[str, Mapping[str, Mapping[str, Any]]]], splits: Sequence[str],
                     seeds: Sequence[Any], limits: Mapping[str, float], *, net_arm: str = "regret",
                     other_arm: str = "ce") -> Dict[str, Any]:
    """Idea 46's original gate, as a reading: per seed x split, regret arm / global best <= max_ratio_vs_global_best
    and regret arm / CE arm <= max_ratio_vs_ce. Both arms run under the same policy, so the loss is the only
    difference. It decides nothing (the owner's gate decides, item 64); a NaN fails."""
    max_global, max_ce = float(limits["max_ratio_vs_global_best"]), float(limits["max_ratio_vs_ce"])
    rows = []
    for split in splits:
        for seed in seeds:
            unit = results[split][str(seed)]
            vs_global = float(unit[net_arm]["ratio_vs_global_best"])
            vs_ce = ratio(float(unit[net_arm]["pooled_cost"]), float(unit[other_arm]["pooled_cost"]))
            rows.append({"unit": f"{split}/{seed}", "ratio_vs_global_best": vs_global, "ratio_vs_ce": vs_ce,
                         "ok": bool(math.isfinite(vs_global) and math.isfinite(vs_ce) and vs_global <= max_global
                                    and vs_ce <= max_ce)})
    passed = sum(1 for r in rows if r["ok"])
    return {"rows": rows, "passed": passed, "total": len(rows),
            "would_be": "PASS" if rows and passed == len(rows) else "FAIL"}
