"""Idea 213: the pure rules of the batch arm, of the mean-frame gate and of the flow's checks. The flow (run_flow.py) and the
unit tests call these.

Nothing here runs the tool, the GPU or a network, writes a file, or draws random numbers (the bootstrap is in run_flow.py,
in a function named split_bootstrap_medians).

  unpinned            names whose sha256 pin is empty (the run is INCOMPLETE while any pin is empty)
  selfcheck_passed    the tool's self-check line reads failures=0
  read_parity         the tool's parity CSV (comment lines skipped)
  parity_verdict      the parity rule: shared_batch is the same sequence as shared, one row for one row
  mean, median, p99   the statistics (the gate statistic is the mean; the median is reported)
  path_stat           raw timing rows to {size: {seed: {path: {arm: statistic}}}} (statistic: mean or median of the timed rows)
  path_pooled_means   per size, path and arm: the mean over the model seeds of the per-seed means
  pooled_values       the frame times of one arm at one size, over all paths and seeds
  faster_of_mean      the arm among `arms` with the lower pooled mean (the live baseline is picked this way)
  ratios_per_path     per path of one seed: arm over base (a list, paths sorted by name)
  worst_path_ratio    the largest per-path ratio of one seed (NaN when no path was compared)
  compare_paths       per size: the paths where the arm's mean is below its base's, the paths compared, the worst ratio
  aa_within           an A/A ratio within a maximum deviation (NaN fails)
  gate_metric_names   the gate's columns for a list of baselines (median and 95 % upper end of the ratio, per baseline)
  gate_rows           the gate rows from per-size ratios
  gate_passes         per baseline: the median and the upper end both below the limit
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import numpy as np

GATED_ARM = "shared_batch"   # the gated arm (the batch arm: the frame's misses in one batched dispatch, used the same frame)
BATCH_ARM = "shared_batch"
CACHE_ARM = "shared"         # idea 209's cache: the baseline of the batch arm
PARITY_ARMS = (CACHE_ARM, BATCH_ARM)
PARITY_HEADER = ("arm", "frame", "owner", "key", "eye_x", "eye_y", "eye_z", "fwd_x", "fwd_y", "fwd_z", "listed", "hash",
                 "check_hash")


def worst_of(values: Sequence[float]) -> float:
    """The largest of the per-seed values (the worst seed). NaN when there are none or any value is NaN."""
    vals = [float(v) for v in values]
    if not vals or any(v != v for v in vals):
        return float("nan")
    return max(vals)


def median(values: Sequence[float]) -> float:
    s = sorted(float(v) for v in values)
    n = len(s)
    if n == 0:
        return float("nan")
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def mean(values: Iterable[float]) -> float:
    vals = [float(v) for v in values]
    return float("nan") if not vals else float(sum(vals) / len(vals))


def p99(values: Iterable[float]) -> float:
    vals = [float(v) for v in values]
    return float("nan") if not vals else float(np.percentile(np.asarray(vals, np.float64), 99.0))


def unpinned(pins: Mapping[str, str]) -> List[str]:
    """The names whose pinned sha256 is empty. Any name here keeps the flow INCOMPLETE."""
    return [name for name, value in pins.items() if not value]


def selfcheck_passed(log_text: str, tag: str) -> bool:
    """True when the tool printed the line `<tag> failures=0` (the tool's self-check modes print one such line)."""
    return re.search(rf"^{re.escape(tag)} failures=0\s*$", log_text, re.M) is not None


# -- parity ------------------------------------------------------------------------------------------------------------

def read_parity(text: str) -> List[Dict[str, str]]:
    body = [line for line in text.splitlines() if line.strip() and not line.startswith("#")]
    return list(csv.DictReader(body))


def _eye(r: Mapping[str, str]) -> Tuple[float, float, float]:
    return (float(r["eye_x"]), float(r["eye_y"]), float(r["eye_z"]))


def _match_key(r: Mapping[str, str]) -> Tuple[int, int, Tuple[float, float, float], int, int]:
    return (int(r["owner"]), int(r["key"]), _eye(r), int(r["listed"]), int(r["hash"]))


def parity_verdict(rows: Sequence[Mapping[str, str]]) -> Tuple[str, List[str]]:
    """The batch parity rule (the tool's --parity-out rows). Returns (verdict, problems).

    (a) there are shared rows and shared_batch rows;
    (b) every shared_batch row matches a shared row with the same owner, key, eye and hash, one for one, and the two arms
        have the same number of rows (they are the same sequence by construction).
    FAIL when (b) is broken; INCOMPLETE without both arms' rows; otherwise PASS. Rows of other arms (tables_168, which the
    holes pass also runs) are not read here.
    """
    problems: List[str] = []
    shared = [r for r in rows if r["arm"] == CACHE_ARM]
    batch = [r for r in rows if r["arm"] == BATCH_ARM]
    if not shared or not batch:
        return "INCOMPLETE", ["the parity CSV has no shared rows or no shared_batch rows"]
    if len(batch) != len(shared):
        problems.append(f"shared_batch has {len(batch)} rows, shared has {len(shared)}")
    left = Counter(_match_key(r) for r in shared)
    for r in batch:
        k = _match_key(r)
        if left[k] > 0:
            left[k] -= 1
        else:
            problems.append(f"shared_batch frame {r['frame']} owner {r['owner']} key {r['key']} has no matching shared row")
    if problems:
        return "FAIL", problems[:12]
    return "PASS", []


# -- statistics of the timed rows ------------------------------------------------------------------------------------

def path_stat(rows: Iterable[Mapping[str, Any]], stat: str = "mean") -> Dict[str, Dict[str, Dict[str, Dict[str, float]]]]:
    """Raw timing rows (keys: size, seed, path, arm, frame_ns; the timed rows only) to
    {size: {seed: {path: {arm: statistic}}}}. stat is "mean" (the gate's statistic) or "median" (reported)."""
    if stat not in ("mean", "median"):
        raise ValueError(f"unknown statistic {stat!r}")
    fn = mean if stat == "mean" else median
    groups: Dict[Tuple[str, str, str, str], List[float]] = {}
    for r in rows:
        key = (str(r["size"]), str(r["seed"]), str(r["path"]), str(r["arm"]))
        groups.setdefault(key, []).append(float(r["frame_ns"]))
    out: Dict[str, Dict[str, Dict[str, Dict[str, float]]]] = {}
    for (size, seed, path, arm), vals in groups.items():
        out.setdefault(size, {}).setdefault(seed, {}).setdefault(path, {})[arm] = fn(vals)
    return out


def path_pooled_means(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Dict[str, Dict[str, float]]]:
    """{size: {path: {arm: mean}}}: the mean over the model seeds of each seed's mean frame time of the path."""
    acc: Dict[str, Dict[str, Dict[str, List[float]]]] = {}
    for size, by_seed in path_stat(rows, "mean").items():
        for by_path in by_seed.values():
            for path, arms in by_path.items():
                for arm, v in arms.items():
                    acc.setdefault(size, {}).setdefault(path, {}).setdefault(arm, []).append(v)
    return {s: {p: {a: mean(v) for a, v in arms.items()} for p, arms in paths.items()} for s, paths in acc.items()}


def pooled_values(rows: Iterable[Mapping[str, Any]], size: str, arm: str) -> List[float]:
    """The frame times of one arm at one scene size over all paths and seeds (the timed rows)."""
    return [float(r["frame_ns"]) for r in rows if str(r["size"]) == size and str(r["arm"]) == arm]


def faster_of_mean(pooled: Mapping[str, Sequence[float]], arms: Sequence[str]) -> str:
    """The arm among `arms` with the lowest pooled mean (an arm with no values is never chosen)."""
    return min(arms, key=lambda a: mean(pooled[a]) if pooled.get(a) else float("inf"))


def ratios_per_path(by_path: Mapping[str, Mapping[str, float]], arm: str, base: str) -> List[float]:
    """Per path of one model seed: arm over base (paths with both arms and a positive base only), paths in name order."""
    return [t[arm] / t[base] for _p, t in sorted(by_path.items())
            if arm in t and base is not None and base in t and t[base] > 0]


def worst_path_ratio(by_path: Mapping[str, Mapping[str, float]], arm: str, base: str) -> float:
    """The largest per-path ratio of one model seed (NaN when no path was compared)."""
    vals = ratios_per_path(by_path, arm, base)
    return float("nan") if not vals else float(max(vals))


def compare_paths(rows: Iterable[Mapping[str, Any]], arm: str, base_by_size: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """Per scene size: how many camera paths the arm's mean is strictly below its base's (base_by_size[size]), the paths
    compared, and the largest path ratio (arm over base, on the pooled path means; NaN when no path was compared)."""
    pm = path_pooled_means(rows)
    out: Dict[str, Dict[str, Any]] = {}
    for size, base in base_by_size.items():
        wins = 0
        paths = 0
        worst = None
        for _path, m in sorted(pm.get(size, {}).items()):
            if arm not in m or base not in m or m[base] <= 0:
                continue
            paths += 1
            if m[arm] < m[base]:
                wins += 1
            ratio = m[arm] / m[base]
            worst = ratio if worst is None else max(worst, ratio)
        out[size] = {"base": base, "wins": wins, "paths": paths,
                     "worst_ratio": float("nan") if worst is None else float(worst)}
    return out


def aa_within(ratio: float, max_dev: float) -> bool:
    """An A/A ratio (one arm against its twin) within max_dev of 1. NaN is never within."""
    return bool(ratio == ratio and abs(float(ratio) - 1.0) <= float(max_dev))


# -- gate --------------------------------------------------------------------------------------------------------------

def gate_metric_names(bases: Sequence[str]) -> List[str]:
    """Two columns per baseline: vs_<base>_med (median of the path ratios) and vs_<base>_hi (95 % upper end)."""
    out: List[str] = []
    for base in bases:
        out += [f"vs_{base}_med", f"vs_{base}_hi"]
    return out


def gate_rows(sizes: Sequence[str], ratio: Mapping[str, Mapping[str, Mapping[str, float]]], bases: Sequence[str]) -> List[Dict[str, Any]]:
    """One row per scene size. ratio[size][base] = {'median': .., 'ci_hi': ..}; a missing value is NaN, which fails."""
    rows: List[Dict[str, Any]] = []
    for size in sizes:
        row: Dict[str, Any] = {"unit": size}
        for base in bases:
            r = ratio.get(size, {}).get(base)
            row[f"vs_{base}_med"] = float(r["median"]) if r else float("nan")
            row[f"vs_{base}_hi"] = float(r["ci_hi"]) if r else float("nan")
        rows.append(row)
    return rows


def gate_passes(row: Mapping[str, Any], bases: Sequence[str], limit: float) -> Dict[str, bool]:
    """Per baseline: the median and the upper end both below the limit (NaN is never below it)."""
    return {base: bool(row[f"vs_{base}_med"] < limit and row[f"vs_{base}_hi"] < limit) for base in bases}
