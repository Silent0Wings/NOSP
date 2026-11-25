"""Matched-quality baselines for idea 185 (numpy only; no network, no GPU).

Every baseline gets the same margin procedure as the model: the margin is the conformal quantile of
(oracle - raw prediction) over the CALIBRATION views, at the same level. The pose table reads TRAIN rows only.

  base_const     one cutoff per distance shell: the median oracle cutoff of the train views in that shell
  base_teleport  the oracle cutoff of the next view of the same split (view_id order, cyclic): never itself
  base_table     max oracle cutoff of the 3 nearest train directions in the same shell (cosine similarity)
"""
from __future__ import annotations

import time
from typing import Dict, Sequence

import numpy as np

from calibrate import apply_margin, conformal_margin

ARM_NAMES = ("base_const", "base_teleport", "base_table")
TABLE_NEIGHBOURS = 3


def shell_median(t: np.ndarray, shell: np.ndarray, train_idx: np.ndarray) -> Dict[int, float]:
    out: Dict[int, float] = {}
    for code in np.unique(shell):
        vals = t[train_idx][shell[train_idx] == code]
        if vals.size == 0:
            raise ValueError(f"no train view in shell {int(code)}")
        out[int(code)] = float(np.median(vals))
    return out


def const_pred(shell: np.ndarray, med: Dict[int, float], rows: np.ndarray) -> np.ndarray:
    return np.array([med[int(shell[i])] for i in rows], dtype=np.float64)


def teleport_pred(t: np.ndarray, split_rows: np.ndarray) -> np.ndarray:
    """split_rows sorted by view_id. Row k gets the oracle of row (k + 1) mod n: never the row itself."""
    n = split_rows.size
    if n < 2:
        raise ValueError("teleport needs at least two views in the split")
    partner = (np.arange(n) + 1) % n
    return t[split_rows[partner]]


def table_neighbours(unit: np.ndarray, shell: np.ndarray, train_idx: np.ndarray, query: np.ndarray,
                     k: int = TABLE_NEIGHBOURS) -> np.ndarray:
    """(len(query), k) train row positions: the k train directions of the same shell closest in angle."""
    out = []
    for q in query:
        cand = train_idx[shell[train_idx] == shell[q]]
        if cand.size < k:
            raise ValueError(f"fewer than {k} train views in shell {int(shell[q])}")
        sims = unit[cand] @ unit[q]
        top = cand[np.argsort(-sims, kind="stable")[:k]]
        out.append(top)
    return np.array(out, dtype=np.int64)


def table_pred(t: np.ndarray, unit: np.ndarray, shell: np.ndarray, train_idx: np.ndarray,
               query: np.ndarray, k: int = TABLE_NEIGHBOURS) -> np.ndarray:
    return t[table_neighbours(unit, shell, train_idx, query, k)].max(axis=1)


def build_arms(arrs: Dict[str, np.ndarray], level: float) -> Dict[str, Dict[str, object]]:
    """Raw and final predictions of the three baselines, with their margins (calibration rows only)."""
    t = np.asarray(arrs["t_scalar"], dtype=np.float64)
    shell = np.asarray(arrs["shell_code"])
    unit = np.asarray(arrs["unit_dir"], dtype=np.float64)
    tr = np.asarray(arrs["idx_train"], dtype=np.int64)
    cal = np.asarray(arrs["idx_calibration"], dtype=np.int64)
    te = np.asarray(arrs["idx_test"], dtype=np.int64)
    med = shell_median(t, shell, tr)
    raw = {
        "base_const": (const_pred(shell, med, cal), const_pred(shell, med, te)),
        "base_teleport": (teleport_pred(t, cal), teleport_pred(t, te)),
        "base_table": (table_pred(t, unit, shell, tr, cal), table_pred(t, unit, shell, tr, te)),
    }
    arms: Dict[str, Dict[str, object]] = {}
    for name in ARM_NAMES:
        rc, rt = raw[name]
        delta = conformal_margin(t[cal] - rc, level)
        arms[name] = {"margin": delta, "raw_cal": rc, "raw_test": rt,
                      "final_test": apply_margin(rt, delta)}
    return arms


def measure_table_latency(arrs: Dict[str, np.ndarray], query: np.ndarray, warmup: int = 50) -> Dict[str, object]:
    """Time of one pose lookup in the pose table (numpy, one query at a time). Reported only."""
    t = np.asarray(arrs["t_scalar"], dtype=np.float64)
    shell = np.asarray(arrs["shell_code"])
    unit = np.asarray(arrs["unit_dir"], dtype=np.float64)
    tr = np.asarray(arrs["idx_train"], dtype=np.int64)
    query = np.asarray(query, dtype=np.int64)
    for q in query[:max(0, int(warmup))]:
        table_pred(t, unit, shell, tr, np.array([q]))
    times = []
    for q in query:
        t0 = time.perf_counter_ns()
        table_pred(t, unit, shell, tr, np.array([q]))
        times.append(time.perf_counter_ns() - t0)
    us = np.asarray(times, dtype=np.float64) / 1000.0
    return {"poses": int(us.size), "p50_us": float(np.percentile(us, 50)), "p99_us": float(np.percentile(us, 99)),
            "mean_us": float(us.mean()), "backend": "numpy, one pose at a time, CPU", "network": False}
