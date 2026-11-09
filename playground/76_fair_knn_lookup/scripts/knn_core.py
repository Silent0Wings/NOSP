"""
Idea 76: a fair cost-averaged kNN lookup over counted plane costs. No model, no tree, no file.

A query view takes the plane with the lowest value after averaging its nearest fit views. Each neighbour
contributes its cost / SAH vector with an inverse-distance weight; the average is shrunk by `lam` towards the
pooled fit-row constant of each plane; the argmin wins, ties to the lowest plane id.

Frozen interface (plan_enhance_top_ideas.md section 4; imported by idea 75):
    fit_predict(data, fit_rows, query_rows, cost_matrix, k, beta, lam) -> picks for query_rows
    tune(data, cost_matrix, grid) -> {k, beta, lam, ...}, chosen on the inner cap of the training rows

Also here, for the reported arms: winner_vote (idea 70's form), constant_pick, oracle_picks.

Rules this module keeps:
  * fit_predict reads the costs of FIT rows only. No query row's cost is ever read.
  * A rejected cell is +inf in cost_matrix. It is left out of every average it is not finite in, and a plane
    with no finite evidence is never picked. Scoring a rejected pick as SAH is the caller's job (bar_core).
  * No random draws here. Everything is deterministic given its inputs.

Key: the unit direction (chord distance) plus beta * log radius as an extra coordinate. beta="same_shell"
restricts neighbours to the query's shell_id, and uses beta = 1 for the log-radius coordinate.
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np

_BAR_SCRIPTS = Path(__file__).resolve().parents[2] / "73_direction_distance_table" / "scripts"
if str(_BAR_SCRIPTS) not in sys.path:
    sys.path.append(str(_BAR_SCRIPTS))
from bar_core import inner_cap_rows  # noqa: E402  (frozen interface, plan section 4)

CHUNK = 128            # query rows per block: bounds memory, not the result
EPS = 1e-9             # added to every distance before inverting it
SAME_SHELL = "same_shell"
SAME_SHELL_BETA = 1.0  # log-radius weight used by beta="same_shell" (the shell is fixed, so this is a tie-break)
VOTE_BETA = 1.0        # idea 70's key: unit direction plus log radius, Euclidean, no shell restriction
VOTE_NEIGHBOURS = 5    # idea 70's vote size

Beta = Union[float, str]


# -- keys and neighbours ----------------------------------------------------------------------

def _check_beta(beta: Beta) -> Beta:
    if isinstance(beta, str):
        if beta != SAME_SHELL:
            raise ValueError(f"beta string must be {SAME_SHELL!r}, got {beta!r}")
        return beta
    value = float(beta)
    if not np.isfinite(value) or value < 0.0:
        raise ValueError(f"beta must be a finite value >= 0 or {SAME_SHELL!r}, got {beta!r}")
    return value


def _unit(vectors: np.ndarray) -> np.ndarray:
    vectors = np.asarray(vectors, dtype=np.float64)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.all(norms > 0.0):
        raise ValueError("a key direction has zero length")
    return vectors / norms


def _neighbours(data: Any, fit_rows: np.ndarray, query_rows: np.ndarray, k: int,
                beta: Beta) -> Tuple[np.ndarray, np.ndarray]:
    """(position into fit_rows, distance), each (queries, min(k, fit rows)), nearest first, ties by position.
    A neighbour outside the query's shell under same_shell has distance inf and so weight 0."""
    beta = _check_beta(beta)
    qd = _unit(np.asarray(data.key_direction)[query_rows])
    fd = _unit(np.asarray(data.key_direction)[fit_rows])
    ql = np.asarray(data.key_log_radius, dtype=np.float64)[query_rows]
    fl = np.asarray(data.key_log_radius, dtype=np.float64)[fit_rows]
    if beta == SAME_SHELL:
        weight = SAME_SHELL_BETA
        shell_q = np.asarray(data.shell_id)[query_rows]
        shell_f = np.asarray(data.shell_id)[fit_rows]
    else:
        weight = float(beta)
        shell_q = shell_f = None
    kk = min(int(k), len(fit_rows))
    idx = np.zeros((len(query_rows), kk), dtype=np.int64)
    dist = np.zeros((len(query_rows), kk), dtype=np.float64)
    for start in range(0, len(query_rows), CHUNK):
        sl = slice(start, start + CHUNK)
        d2 = ((qd[sl, None, :] - fd[None, :, :]) ** 2).sum(axis=2)
        d2 = d2 + (weight * weight) * (ql[sl, None] - fl[None, :]) ** 2
        if shell_q is not None:
            d2 = np.where(shell_q[sl, None] == shell_f[None, :], d2, np.inf)
        order = np.argsort(d2, axis=1, kind="stable")[:, :kk]
        idx[sl] = order
        dist[sl] = np.sqrt(np.take_along_axis(d2, order, axis=1))
    return idx, dist


# -- the lookup -------------------------------------------------------------------------------

def fit_predict(data: Any, fit_rows: Sequence[int], query_rows: Sequence[int], cost_matrix: np.ndarray,
                k: int, beta: Beta, lam: float) -> np.ndarray:
    """Picks (int plane id) for query_rows, from the fit rows only.

    value(q, c) = (sum_j w_j r_jc + lam * cbar_c) / (sum_j w_j + lam), over the k nearest fit rows j with a finite
    cost on plane c; r_jc = cost_jc / sah_j; w_j = 1 / (distance_j + EPS); cbar_c = pooled fit-row constant of c
    (sum of finite costs / sum of their SAH). Picks the argmin over planes with evidence; ties to the lowest id.
    A query with no plane with evidence takes the best constant."""
    beta = _check_beta(beta)
    if int(k) < 1:
        raise ValueError("k must be at least 1")
    lam = float(lam)
    if not np.isfinite(lam) or lam < 0.0:
        raise ValueError("lam must be a finite value >= 0")
    fit_rows = np.asarray(fit_rows, dtype=np.int64).reshape(-1)
    query_rows = np.asarray(query_rows, dtype=np.int64).reshape(-1)
    if len(fit_rows) == 0 or len(query_rows) == 0:
        raise ValueError(f"need fit and query rows, got {len(fit_rows)} and {len(query_rows)}")

    cost = np.asarray(cost_matrix, dtype=np.float64)
    sah = np.asarray(data.sah, dtype=np.float64)
    fit_cost = cost[fit_rows]                      # the only costs read: fit rows
    fit_sah = sah[fit_rows]
    if not (np.isfinite(fit_sah).all() and np.all(fit_sah > 0.0)):
        raise ValueError("SAH must be finite and positive on every fit row")
    finite = np.isfinite(fit_cost)
    ratio = np.where(finite, fit_cost / fit_sah[:, None], 0.0)

    pooled_num = np.where(finite, fit_cost, 0.0).sum(axis=0)
    pooled_den = np.where(finite, fit_sah[:, None], 0.0).sum(axis=0)
    has_evidence = pooled_den > 0.0
    const = np.where(has_evidence, pooled_num / np.where(has_evidence, pooled_den, 1.0), np.inf)
    if not np.isfinite(const).any():
        raise ValueError("no plane has a finite cost on any fit row")
    const_finite = np.isfinite(const)
    const_safe = np.where(const_finite, const, 0.0)

    idx, dist = _neighbours(data, fit_rows, query_rows, k, beta)
    weight = np.where(np.isfinite(dist), 1.0 / (dist + EPS), 0.0)

    picks = np.zeros(len(query_rows), dtype=np.int64)
    for start in range(0, len(query_rows), CHUNK):
        sl = slice(start, start + CHUNK)
        nb = idx[sl]
        fin = finite[nb]                                     # (B, kk, planes)
        w3 = np.where(fin, weight[sl][:, :, None], 0.0)
        wsum = w3.sum(axis=1)
        wv = (w3 * ratio[nb]).sum(axis=1)
        if lam > 0.0:
            eligible = (wsum > 0.0) | const_finite[None, :]
            num = wv + lam * const_safe[None, :]
            den = wsum + lam
        else:
            eligible = wsum > 0.0
            num = wv
            den = wsum
        value = np.where(eligible, num / np.where(eligible, den, 1.0), np.inf)
        block = value.argmin(axis=1).astype(np.int64)
        empty = ~np.isfinite(value).any(axis=1)
        block[empty] = int(np.argmin(const))
        picks[sl] = block
    return picks


def _pooled(cost: np.ndarray, sah: np.ndarray, rows: np.ndarray, picks: np.ndarray) -> float:
    """Pooled cost of picks over rows; a rejected pick (+inf) scores as the SAH tree."""
    chosen = cost[rows, picks]
    chosen = np.where(np.isfinite(chosen), chosen, sah[rows])
    return float(chosen.sum() / sah[rows].sum())


def _inner_of(data: Any, rows: Sequence[int]) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, inner-cap rows) inside `rows`: bar_core.inner_cap_rows on a copy of `data` whose train_rows is
    `rows`, so there is one inner-cap rule for both paths. The caller's data is not changed."""
    view = copy.copy(data)
    view.train_rows = np.asarray(rows, dtype=np.int64)
    return inner_cap_rows(view)


def tune(data: Any, cost_matrix: np.ndarray, grid: Mapping[str, Sequence[Any]],
         rows: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """Choose {k, beta, lam} on an inner cap: fit on the inner-cap fit rows, score the inner cap by pooled cost.
    By default the inner cap is bar_core's (inside the cap-split training rows); with `rows`, it is taken inside
    those rows (interleaved reporting). Ties go to the smallest pooled cost, then smallest k, then smallest lam,
    then the earlier beta in the grid. No held-out row is read."""
    cost = np.asarray(cost_matrix, dtype=np.float64)
    sah = np.asarray(data.sah, dtype=np.float64)
    if rows is None:
        fit, inner = inner_cap_rows(data)
    else:
        fit, inner = _inner_of(data, np.asarray(rows, dtype=np.int64))
    fit = np.asarray(fit, dtype=np.int64)
    inner = np.asarray(inner, dtype=np.int64)
    table: List[Dict[str, Any]] = []
    for beta_index, beta in enumerate(grid["beta"]):
        for k in sorted(int(v) for v in grid["k"]):
            for lam in sorted(float(v) for v in grid["lam"]):
                picks = fit_predict(data, fit, inner, cost, k, beta, lam)
                table.append({"k": k, "beta": beta, "lam": lam, "beta_index": beta_index,
                              "inner_pooled": _pooled(cost, sah, inner, picks)})
    best = min(table, key=lambda r: (r["inner_pooled"], r["k"], r["lam"], r["beta_index"]))
    return {"k": best["k"], "beta": best["beta"], "lam": best["lam"], "inner_pooled": best["inner_pooled"],
            "grid_size": len(table), "table": table}


# -- reported comparators ---------------------------------------------------------------------

def winner_vote(data: Any, fit_rows: Sequence[int], query_rows: Sequence[int], cost_matrix: np.ndarray,
                k: int = VOTE_NEIGHBOURS) -> np.ndarray:
    """Idea 70's form: each fit row's winner is its lowest clean cost (rejected cells score as SAH); the k nearest
    fit rows vote; the most-voted winner wins, a tie going to the plane of the nearest voter."""
    cost = np.asarray(cost_matrix, dtype=np.float64)
    sah = np.asarray(data.sah, dtype=np.float64)
    fit_rows = np.asarray(fit_rows, dtype=np.int64).reshape(-1)
    query_rows = np.asarray(query_rows, dtype=np.int64).reshape(-1)
    fit_cost = cost[fit_rows]
    clean = np.where(np.isfinite(fit_cost), fit_cost, sah[fit_rows][:, None])
    winners = clean.argmin(axis=1).astype(np.int64)
    idx, _ = _neighbours(data, fit_rows, query_rows, k, VOTE_BETA)
    picks = np.zeros(len(query_rows), dtype=np.int64)
    for row in range(len(query_rows)):
        voters = winners[idx[row]]
        values, counts = np.unique(voters, return_counts=True)
        top = values[counts == counts.max()]
        picks[row] = int(next(v for v in voters if v in top))
    return picks


def constant_pick(data: Any, cost_matrix: np.ndarray, rows: Sequence[int]) -> int:
    """The best constant plane on rows: lowest pooled scored cost (rejected = SAH), ties to the lowest id."""
    cost = np.asarray(cost_matrix, dtype=np.float64)
    sah = np.asarray(data.sah, dtype=np.float64)
    rows = np.asarray(rows, dtype=np.int64).reshape(-1)
    block = cost[rows]
    chosen = np.where(np.isfinite(block), block, sah[rows][:, None])
    return int(np.argmin(chosen.sum(axis=0) / sah[rows].sum()))


def oracle_picks(cost_matrix: np.ndarray, rows: Sequence[int]) -> np.ndarray:
    """The cheapest finite plane of each row. A row with no finite plane gives plane 0, which scores as SAH."""
    block = np.asarray(cost_matrix, dtype=np.float64)[np.asarray(rows, dtype=np.int64)]
    return np.where(np.isfinite(block), block, np.inf).argmin(axis=1).astype(np.int64)
