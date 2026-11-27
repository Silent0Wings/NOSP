"""Idea 211: the pure rules of the batch arms and of the flow's checks. The flow (run_flow.py) and the unit tests call these.

Nothing here runs the tool, the GPU or a network, writes a file, or draws random numbers (the bootstrap is in run_flow.py,
in a function named split_bootstrap_medians).

  unpinned            names whose sha256 pin is empty (the run is INCOMPLETE while any pin is empty)
  selfcheck_passed    the tool's self-check line reads failures=0
  read_parity         the tool's parity CSV (comment lines skipped)
  parity_verdict      the parity rule: shared_async rechecks agree, shared_batch is the same sequence as shared
  path_medians        per scene size, camera path and arm: the median frame time (median over rounds, then over model seeds)
  compare_paths       per scene size: the paths where an arm is faster than its base, and the worst path ratio
  p99                 99th percentile of a list of frame times
  faster_of           the arm with the lower pooled median (the live baseline is picked this way, as idea 209 did)
  gate_metric_names   the gate's columns for a list of baselines (median and 95 % upper end of the ratio, per baseline)
  gate_rows           the gate rows from per-size ratios
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, Sequence, Tuple

import numpy as np

GATED_ARM = "shared_batch"   # the gated arm (the batch arm, same frame, no read-back)
ASYNC_ARM = "shared_async"   # reported: fence and polling
BATCH_ARM = "shared_batch"
CACHE_ARM = "shared"
PARITY_ARMS = (CACHE_ARM, BATCH_ARM, ASYNC_ARM)
PARITY_HEADER = ("arm", "frame", "owner", "key", "eye_x", "eye_y", "eye_z", "fwd_x", "fwd_y", "fwd_z", "listed", "hash",
                 "check_hash")


def median(values: Sequence[float]) -> float:
    s = sorted(float(v) for v in values)
    n = len(s)
    if n == 0:
        return float("nan")
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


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


def _match_key(r: Mapping[str, str]) -> Tuple[int, int, Tuple[float, float, float], int]:
    return (int(r["owner"]), int(r["key"]), _eye(r), int(r["hash"]))


def parity_verdict(rows: Sequence[Mapping[str, str]]) -> Tuple[str, List[str]]:
    """The parity rule of idea 211 (the tool's --parity-out rows). Returns (verdict, problems).

    (a) every shared_async row that was rechecked (check_hash other than -1) has check_hash equal to its hash;
    (b) every shared_batch row matches a shared row with the same owner, key, eye and hash, one for one, and the two
        arms have the same number of rows (they are the same sequence by construction);
    (c) at least one shared_async row was rechecked; otherwise the verdict is INCOMPLETE, not PASS.
    FAIL when (a) or (b) is broken. Any other verdict is PASS.
    """
    problems: List[str] = []
    shared = [r for r in rows if r["arm"] == CACHE_ARM]
    sync = [r for r in rows if r["arm"] == BATCH_ARM]
    async_rows = [r for r in rows if r["arm"] == ASYNC_ARM]
    checked = 0
    for r in async_rows:
        c = int(r["check_hash"])
        if c == -1:
            continue
        checked += 1
        if c != int(r["hash"]):
            problems.append(f"shared_async frame {r['frame']} owner {r['owner']} key {r['key']}: "
                            f"recheck {c} differs from hash {r['hash']}")
    if len(sync) != len(shared):
        problems.append(f"shared_batch has {len(sync)} rows, shared has {len(shared)}")
    left = Counter(_match_key(r) for r in shared)
    for r in sync:
        k = _match_key(r)
        if left[k] > 0:
            left[k] -= 1
        else:
            problems.append(f"shared_batch frame {r['frame']} owner {r['owner']} key {r['key']} has no matching shared row")
    if problems:
        return "FAIL", problems[:12]
    if checked == 0:
        return "INCOMPLETE", ["no shared_async row was rechecked (check_hash is -1 on every row)"]
    return "PASS", []


# -- per-path timing ---------------------------------------------------------------------------------------------------

def path_medians(rows: Iterable[Mapping[str, Any]]) -> Dict[str, Dict[str, Dict[str, float]]]:
    """Raw timing rows (keys: size, seed, path, arm, frame_ns) to {size: {path: {arm: ns}}}: the median over the rounds of
    each model seed, then the median over the seeds."""
    per_seed: Dict[Tuple[str, str, str, str], List[float]] = {}
    for r in rows:
        key = (str(r["size"]), str(r["seed"]), str(r["path"]), str(r["arm"]))
        per_seed.setdefault(key, []).append(float(r["frame_ns"]))
    over_seeds: Dict[Tuple[str, str, str], List[float]] = {}
    for (size, _seed, path, arm), vals in per_seed.items():
        over_seeds.setdefault((size, path, arm), []).append(median(vals))
    out: Dict[str, Dict[str, Dict[str, float]]] = {}
    for (size, path, arm), vals in over_seeds.items():
        out.setdefault(size, {}).setdefault(path, {})[arm] = median(vals)
    return out


def compare_paths(rows: Iterable[Mapping[str, Any]], arm: str, base_by_size: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """Per scene size: how many camera paths the arm is strictly faster than its base (base_by_size[size]), the paths
    compared, and the largest path ratio (arm over base; NaN when no path was compared)."""
    meds = path_medians(rows)
    out: Dict[str, Dict[str, Any]] = {}
    for size, base in base_by_size.items():
        wins = 0
        paths = 0
        worst = None
        for _path, m in sorted(meds.get(size, {}).items()):
            if arm not in m or base not in m:
                continue
            paths += 1
            if m[arm] < m[base]:
                wins += 1
            ratio = m[arm] / m[base]
            worst = ratio if worst is None else max(worst, ratio)
        out[size] = {"base": base, "wins": wins, "paths": paths,
                     "worst_ratio": float("nan") if worst is None else float(worst)}
    return out


def faster_of(pooled: Mapping[str, Sequence[float]], arms: Sequence[str]) -> str:
    """The arm among `arms` with the lowest median of its pooled values (an arm with no values is never chosen)."""
    return min(arms, key=lambda a: median(pooled[a]) if pooled.get(a) else float("inf"))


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
