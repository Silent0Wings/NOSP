"""Idea 182: the fair-timing rules, restated from idea 80 (playground/80_root_bvh_retime/scripts/retime_core.py and
idea 77's timing_core.py) for a GPU timer. Arrays and text in, numbers out; no binaries, no data.

Idea 80's rules kept: a shuffled frame order from one seeded stream, no tree timed twice in a row (across rounds too),
an A/A control of two separate copies of the default SAH tree, AC power at both ends, and a header that says so.
What differs: the clock is a GL_TIME_ELAPSED query around one dispatch (idea 80 timed a CPU loop), and a frame is one
(arm, layout, picture size).

Statistic (the plan's): the median of the timed rounds per view and arm (the tool writes it); a mesh's ratio is the
sum over its views of the arm's medians over the sum of the baseline's; the 95 % range is a bootstrap that resamples
whole directions (every view of a direction together).
"""
from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ORDER_RULE = ("shuffle: one mt19937 stream, redrawn each round until no two frames of one tree, layout and size are "
              "adjacent, across rounds too")
TIME_COLUMNS = ["view", "arm", "tree", "traced", "rejected", "layout", "width", "height", "median_ns", "min_ns", "p95_ns",
                "p99_ns", "submit_p50_ns", "submit_p95_ns", "submit_p99_ns", "finish_p50_ns", "finish_p95_ns",
                "finish_p99_ns", "stream_ns", "barrier_ns", "readback_ns"]
SAMPLE_COLUMNS = ["view", "arm", "layout", "width", "height", "round", "gpu_ns", "submit_ns", "finish_ns"]


def read_header(path: Path) -> Dict[str, str]:
    """The `# key=value` words of the tool's header comments, plus `renderer`, `order` and `timer` (whole lines)."""
    out: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        body = line[1:].strip()
        for whole in ("renderer", "order", "timer"):
            if body.startswith(whole + "="):
                out[whole] = body[len(whole) + 1:]
                break
        else:
            for word in body.split():
                if "=" in word:
                    key, _, value = word.partition("=")
                    out[key] = value
    return out


def header_problems(header: Mapping[str, str], order_seed: int, renderer_must_contain: str) -> List[str]:
    """What is wrong with a time file's header: not on AC at either end, another order rule or seed, a frame that
    followed the same tree, or another GPU."""
    problems: List[str] = []
    for key in ("power_start", "power_end"):
        if header.get(key) != "1":
            problems.append(f"{key}={header.get(key)!r}, expected 1 (AC power)")
    if header.get("order") != ORDER_RULE:
        problems.append(f"order rule {header.get('order')!r}, expected {ORDER_RULE!r}")
    if header.get("order_seed") != str(order_seed):
        problems.append(f"order_seed {header.get('order_seed')!r}, expected {order_seed}")
    if header.get("adjacent_same_tree") != "0":
        problems.append(f"adjacent_same_tree {header.get('adjacent_same_tree')!r}, expected 0")
    if renderer_must_contain not in header.get("renderer", ""):
        problems.append(f"renderer {header.get('renderer')!r}: the GPU must be the {renderer_must_contain}")
    return problems


def _rows(path: Path, columns: Sequence[str]) -> List[Dict[str, str]]:
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if list(reader.fieldnames or []) != list(columns):
        raise ValueError(f"{path}: columns {reader.fieldnames}, expected {list(columns)}")
    return list(reader)


def read_time(path: Path) -> List[Dict[str, Any]]:
    """The tool's PREFIX_time.csv: one row per (view, arm, layout, size)."""
    out = []
    for r in _rows(path, TIME_COLUMNS):
        row: Dict[str, Any] = {"view": int(r["view"]), "arm": r["arm"], "tree": r["tree"], "traced": r["traced"],
                               "rejected": int(r["rejected"]), "layout": r["layout"], "width": int(r["width"]),
                               "height": int(r["height"])}
        for k in TIME_COLUMNS[8:]:
            row[k] = float(r[k])
        out.append(row)
    return out


def read_samples(path: Path) -> List[Dict[str, Any]]:
    """The tool's PREFIX_samples.csv: one row per timed frame."""
    return [{"view": int(r["view"]), "arm": r["arm"], "layout": r["layout"], "width": int(r["width"]), "height": int(r["height"]),
             "round": int(r["round"]), "gpu_ns": float(r["gpu_ns"]), "submit_ns": float(r["submit_ns"]),
             "finish_ns": float(r["finish_ns"])} for r in _rows(path, SAMPLE_COLUMNS)]


def by_arm(rows: Sequence[Mapping[str, Any]], views: Sequence[int], arms: Sequence[str], layout: str, size: Tuple[int, int],
           key: str = "median_ns") -> Dict[str, np.ndarray]:
    """arm -> `key` per view (the order of `views`) for one layout and picture size. ValueError unless every view has
    every arm exactly once."""
    table: Dict[Tuple[int, str], float] = {}
    for r in rows:
        if r["layout"] != layout or (int(r["width"]), int(r["height"])) != tuple(size):
            continue
        k = (int(r["view"]), str(r["arm"]))
        if k in table:
            raise ValueError(f"view {k[0]} arm {k[1]} appears twice for {layout} at {size}")
        table[k] = float(r[key])
    out: Dict[str, np.ndarray] = {}
    for arm in arms:
        try:
            out[arm] = np.array([table[(int(v), arm)] for v in views], np.float64)
        except KeyError as exc:
            raise ValueError(f"view {exc.args[0][0]} has no row for arm {arm} ({layout}, {size})") from exc
    return out


def pooled_ratio(num: np.ndarray, den: np.ndarray) -> float:
    """sum(num) / sum(den); NaN unless both are finite and the denominator is positive."""
    n, d = float(np.sum(num)), float(np.sum(den))
    return n / d if math.isfinite(n) and math.isfinite(d) and d > 0.0 else math.nan


def split_bootstrap_draws(clusters: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, clusters) cluster indices drawn with replacement. Random draws live in functions named split*
    (PLAYGROUND_RULES.md rule 9): they choose which measured directions a resample holds, never a time."""
    return np.random.default_rng(seed).integers(0, clusters, size=(resamples, clusters))


def ratio_ci(num: np.ndarray, den: np.ndarray, groups: Sequence[int], resamples: int, seed: int) -> Dict[str, float]:
    """The pooled ratio with its 95 % bootstrap range over whole groups (a direction's views stay together)."""
    num, den = np.asarray(num, np.float64), np.asarray(den, np.float64)
    if num.shape != den.shape or num.size == 0 or len(groups) != num.size:
        raise ValueError("ratio_ci needs one group per view and equal-length arrays")
    ids = sorted({int(g) for g in groups})
    index = {g: i for i, g in enumerate(ids)}
    which = np.array([index[int(g)] for g in groups])
    gn = np.bincount(which, weights=num, minlength=len(ids))
    gd = np.bincount(which, weights=den, minlength=len(ids))
    draws = split_bootstrap_draws(len(ids), resamples, seed)
    boots = gn[draws].sum(axis=1) / gd[draws].sum(axis=1)
    return {"ratio": pooled_ratio(num, den), "lower": float(np.quantile(boots, 0.025)), "upper": float(np.quantile(boots, 0.975)),
            "groups": len(ids), "views": int(num.size)}


def aa_check(first: np.ndarray, second: np.ndarray, groups: Sequence[int], resamples: int, seed: int, ratio_max: float,
             half_width_max: float) -> Dict[str, Any]:
    """The A/A control: the second copy of the default SAH tree over the first. Clean when the ratio is within
    `ratio_max` of 1 and the range's half-width is at most `half_width_max`."""
    ci = ratio_ci(second, first, groups, resamples, seed)
    half = 0.5 * (ci["upper"] - ci["lower"])
    err = abs(ci["ratio"] - 1.0)
    ok = math.isfinite(err) and math.isfinite(half) and err <= ratio_max and half <= half_width_max
    return {**ci, "abs_error": err, "half_width": half, "ok": bool(ok)}


def aa_problem(name: str, aa: Mapping[str, Any], ratio_max: float, half_width_max: float) -> Optional[str]:
    """None when the control is clean; else the reason, naming the mesh."""
    if aa["ok"]:
        return None
    return (f"{name}: the A/A control is {aa['ratio']:.5f} (limit 1 +- {ratio_max:.4f}) with a half-width of "
            f"{100.0 * aa['half_width']:.3f} % (limit {100.0 * half_width_max:.2f} %)")


def quantiles_us(values_ns: Sequence[float]) -> Dict[str, Optional[float]]:
    """p50, p95 and p99 in microseconds of nanosecond samples; None for no samples or unmeasured (-1) ones."""
    v = np.asarray([x for x in values_ns if x is not None and float(x) >= 0.0], np.float64)
    if v.size == 0:
        return {"p50": None, "p95": None, "p99": None, "n": 0}
    return {"p50": float(np.quantile(v, 0.5)) / 1e3, "p95": float(np.quantile(v, 0.95)) / 1e3,
            "p99": float(np.quantile(v, 0.99)) / 1e3, "n": int(v.size)}
