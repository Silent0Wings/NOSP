"""
Idea 188: the binary inputs of the C++ latency mode, the pick table, and the agreement checks.

All files are little-endian. Layouts (read by cpp/src/nosp_x188_pick.cpp, --latency):
  queries  u32 n, u32 f, f32 feat[n*f], i32 shell[n], i32 table_index[n]     (table_index = dir * 6 + shell)
           f32 raw_dir[n*3], f32 raw_logr[n]   (inputs of the native feature build)
  knn      u32 m, u32 planes, u32 k, u32 same_shell, f32 beta, f32 lam,
           f32 keys[m*4], i32 shell[m], f32 cbar[planes], f32 ratio[m*planes]
  mlp      u32 L, u32 dims[L+1], i32 plane_ids[dims[L]], then per layer f32 W[out*in], f32 b[out]
           (ReLU between hidden layers; a one-layer file is the linear model)
  table    u32 dirs, u32 shells, i32 pick[dirs*shells]                       (pick = plane id)
"""
from __future__ import annotations

import csv
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np


def _put(fh: Any, arr: Any, dtype: str) -> None:
    np.ascontiguousarray(arr, dtype=dtype).tofile(fh)


def write_queries(path: Any, feat: np.ndarray, shell: Sequence[int], table_index: Sequence[int],
                  raw_dir: np.ndarray, raw_logr: Sequence[float]) -> None:
    """raw_dir (n, 3) and raw_logr (n) feed the native feature build; feat is the stored feature matrix it must match."""
    feat = np.asarray(feat, np.float32)
    n, f = feat.shape
    if f not in (4, 9, 28):
        raise ValueError(f"the native feature build knows 4, 9 or 28 features, got {f}")
    with open(path, "wb") as fh:
        _put(fh, np.array([n, f]), "<u4")
        _put(fh, feat, "<f4")
        _put(fh, np.asarray(shell), "<i4")
        _put(fh, np.asarray(table_index), "<i4")
        _put(fh, np.asarray(raw_dir), "<f4")
        _put(fh, np.asarray(raw_logr), "<f4")


def write_knn(path: Any, keys4: np.ndarray, shell: Sequence[int], ratio: np.ndarray, cbar: np.ndarray, k: int,
              beta: float, lam: float, same_shell: bool) -> None:
    keys4 = np.asarray(keys4, np.float32)
    ratio = np.asarray(ratio, np.float32)
    m, planes = ratio.shape
    if keys4.shape != (m, 4):
        raise ValueError(f"keys must be (m, 4), got {keys4.shape}")
    with open(path, "wb") as fh:
        _put(fh, np.array([m, planes, int(k), int(bool(same_shell))]), "<u4")
        _put(fh, np.array([beta, lam]), "<f4")
        _put(fh, keys4, "<f4")
        _put(fh, np.asarray(shell), "<i4")
        _put(fh, np.asarray(cbar), "<f4")
        _put(fh, ratio, "<f4")


def write_mlp(path: Any, layers: Sequence[Tuple[np.ndarray, np.ndarray]], plane_ids: Sequence[int]) -> None:
    dims = [layers[0][0].shape[1]] + [w.shape[0] for w, _ in layers]
    if len(plane_ids) != dims[-1]:
        raise ValueError(f"{len(plane_ids)} plane ids for {dims[-1]} outputs")
    with open(path, "wb") as fh:
        _put(fh, np.array([len(layers)]), "<u4")
        _put(fh, np.array(dims), "<u4")
        _put(fh, np.asarray(plane_ids), "<i4")
        for w, b in layers:
            _put(fh, w, "<f4")
            _put(fh, b, "<f4")


def write_table(path: Any, pick_grid: np.ndarray) -> None:
    grid = np.asarray(pick_grid, np.int32)
    dirs, shells = grid.shape
    with open(path, "wb") as fh:
        _put(fh, np.array([dirs, shells]), "<u4")
        _put(fh, grid, "<i4")


def table_from_view_picks(pick_by_view: Sequence[int], dirs: int = 240, shells: int = 6) -> np.ndarray:
    """Views are shell-major (view = shell * dirs + dir). Returns (dirs, shells): row dir, column shell."""
    v = np.asarray(pick_by_view, np.int32)
    if v.size != dirs * shells:
        raise ValueError(f"{v.size} view picks for {dirs} x {shells} views")
    return v.reshape(shells, dirs).T.copy()


def read_picks_csv(path: Any) -> Dict[str, np.ndarray]:
    """arm,query,pick rows -> {arm: picks ordered by query}."""
    rows: Dict[str, List[Tuple[int, int]]] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.setdefault(r["arm"], []).append((int(r["query"]), int(r["pick"])))
    return {arm: np.array([p for _, p in sorted(v)], np.int64) for arm, v in rows.items()}


def read_latency_csv(path: Any) -> Dict[str, Dict[str, float]]:
    """arm,queries,samples,p50_us,p95_us,mean_us rows -> {arm: {...}}."""
    out: Dict[str, Dict[str, float]] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            out[r["arm"]] = {"queries": int(r["queries"]), "samples": int(r["samples"]),
                             "p50_us": float(r["p50_us"]), "p95_us": float(r["p95_us"]),
                             "mean_us": float(r["mean_us"])}
    return out


def agreement(native: Sequence[int], reference: Sequence[int]) -> float:
    """Share of queries where the native pick equals the reference pick."""
    a = np.asarray(native)
    b = np.asarray(reference)
    if a.shape != b.shape or a.size == 0:
        raise ValueError(f"shapes {a.shape} and {b.shape} do not compare")
    return float(np.mean(a == b))
