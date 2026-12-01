"""
Idea 210: the stored-view table lookup of idea 76 (knn_core.fit_predict) in native code.

write_table prepares the table ONCE, the way fit_predict prepares it on every call (unit directions, log radius, shell
ids, cost / SAH ratios of the stored rows, the pooled constant of each plane), and writes one little-endian file.
run_tool calls cpp/lookup_timer.cpp's tool on it: the tool answers each query view on its own and times the lookup.
The preparation is the store's build cost (reported, not in the per-view number); the per-view number is the lookup.

File layout: int64 x6 (stored rows, query rows, planes, k, same_shell, repeats), float64 x2 (beta, lam), then
stored directions (N x 3 f64), stored log radius (N f64), stored shell ids (N i64), ratios (N x P f64), finite flags
(N x P u8), constants (P f64, +inf with no evidence), query directions (Q x 3 f64), query log radius (Q f64), query
shell ids (Q i64).
"""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, Sequence, Union

import numpy as np

SAME_SHELL = "same_shell"   # idea 76's string value of beta
SAME_SHELL_BETA = 1.0       # idea 76: the log-radius weight under same_shell


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float64)
    n = np.linalg.norm(v, axis=1, keepdims=True)
    if not np.all(n > 0.0):
        raise ValueError("a key direction has zero length")
    return v / n


def table_arrays(data: Any, fit_rows: Sequence[int], query_rows: Sequence[int], cost_matrix: np.ndarray,
                 k: int, beta: Union[float, str], lam: float) -> Dict[str, Any]:
    """The arrays of the file, computed with the same formulas as idea 76's fit_predict and _neighbours."""
    fit_rows = np.asarray(fit_rows, np.int64).reshape(-1)
    query_rows = np.asarray(query_rows, np.int64).reshape(-1)
    if len(fit_rows) == 0 or len(query_rows) == 0:
        raise ValueError("need stored rows and query rows")
    if int(k) < 1:
        raise ValueError("k must be at least 1")
    cost = np.asarray(cost_matrix, np.float64)
    sah = np.asarray(data.sah, np.float64)
    fit_cost, fit_sah = cost[fit_rows], sah[fit_rows]
    if not (np.isfinite(fit_sah).all() and np.all(fit_sah > 0.0)):
        raise ValueError("SAH must be finite and positive on every stored row")
    finite = np.isfinite(fit_cost)
    ratio = np.where(finite, fit_cost / fit_sah[:, None], 0.0)
    num = np.where(finite, fit_cost, 0.0).sum(axis=0)
    den = np.where(finite, fit_sah[:, None], 0.0).sum(axis=0)
    has = den > 0.0
    const = np.where(has, num / np.where(has, den, 1.0), np.inf)
    if not np.isfinite(const).any():
        raise ValueError("no plane has a finite cost on any stored row")
    same = isinstance(beta, str)
    if same and beta != SAME_SHELL:
        raise ValueError(f"beta string must be {SAME_SHELL!r}")
    key_dir = np.asarray(data.key_direction)
    key_log = np.asarray(data.key_log_radius, np.float64)
    shell = np.asarray(data.shell_id).astype(np.int64)
    return {"n": len(fit_rows), "q": len(query_rows), "planes": cost.shape[1], "k": int(k), "same_shell": int(same),
            "beta": SAME_SHELL_BETA if same else float(beta), "lam": float(lam),
            "fd": _unit(key_dir[fit_rows]), "fl": key_log[fit_rows], "shell_f": shell[fit_rows],
            "ratio": ratio, "finite": finite.astype(np.uint8), "const": const,
            "qd": _unit(key_dir[query_rows]), "ql": key_log[query_rows], "shell_q": shell[query_rows]}


def write_table(path: Path, arrays: Dict[str, Any], repeats: int) -> int:
    """Write the file; returns its size in bytes."""
    a = arrays
    with open(path, "wb") as fh:
        fh.write(np.asarray([a["n"], a["q"], a["planes"], a["k"], a["same_shell"], int(repeats)], "<i8").tobytes())
        fh.write(np.asarray([a["beta"], a["lam"]], "<f8").tobytes())
        for name, kind in (("fd", "<f8"), ("fl", "<f8"), ("shell_f", "<i8"), ("ratio", "<f8"), ("finite", "u1"),
                           ("const", "<f8"), ("qd", "<f8"), ("ql", "<f8"), ("shell_q", "<i8")):
            fh.write(np.ascontiguousarray(a[name], kind).tobytes())
    return int(Path(path).stat().st_size)


def parse_result(text: str) -> Dict[str, Any]:
    """The tool's output file: picks and nanoseconds per view."""
    out: Dict[str, Any] = {}
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "picks":
            out["picks"] = np.asarray([int(p) for p in parts[1:]], np.int64)
        elif parts[0] in ("median_ns_per_view", "min_ns_per_view"):
            out[parts[0]] = float(parts[1])
        elif parts[0] == "repeats":
            out["repeats"] = int(parts[1])
    for key in ("picks", "median_ns_per_view", "min_ns_per_view", "repeats"):
        if key not in out:
            raise ValueError(f"the lookup tool's output has no line {key}")
    return out


def run_tool(exe: Path, table: Path, result: Path, timeout_s: float) -> Dict[str, Any]:
    """Run the native lookup on one table file (CPU, one thread) and read its result."""
    done = subprocess.run([str(exe), str(table), str(result)], stdin=subprocess.DEVNULL, capture_output=True, text=True,
                          timeout=timeout_s)
    if done.returncode != 0:
        raise RuntimeError(f"{Path(exe).name} exit {done.returncode}: {done.stderr.strip()[:300]}")
    return parse_result(Path(result).read_text(encoding="utf-8"))
