"""Idea 228 - pure rules of the untimed re-score of idea 209's recorded raw rows (standard library only; no file, no tool, no random).

Everything here is a plain function over numbers, rows and dictionaries, so the tests need no GPU and no file: the arm names, the
median, the per-path medians over the seed models, the per-path win counts of the shared arm against each baseline, the per-seed
median ratios (the numbers idea 209 recorded), the consistency rule against that record, the hole totals, and the run selection.
"""
from __future__ import annotations

import csv
import math
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

# Tool arm names (the `arm` column of a timing CSV) -> the names idea 209's summary uses. Same map as idea 209's flow.
ARM_OF_TOOL: Dict[str, str] = {
    "draw_all": "whole", "draw_all_b": "whole_b", "obj_frustum": "live_frustum", "obj_frustum_b": "live_b",
    "obj_frustum_pyr": "live_hiz", "shared": "shared", "per_copy": "per_copy", "shared_fixed2": "shared_fixed2",
    "shared_old_net": "shared_old_net", "tables_168": "tables_168",
}
GATED_ARM = "shared"
WIN_BASES: Tuple[str, ...] = ("whole", "live_frustum", "live_hiz", "per_copy", "tables_168")
RATIO_BASES: Tuple[str, ...] = ("whole", "live_frustum", "live_hiz", "per_copy", "tables_168")
HOLE_ARM_TABLES = "tables_168"
NOT_RECORDED = "not recorded"


# -- basics ----------------------------------------------------------------------------------------------------------------

def arm_name(tool_arm: str) -> str:
    """The summary's name of a tool arm; an arm the map does not know keeps its own name."""
    return ARM_OF_TOOL.get(tool_arm, tool_arm)


def median(values: Iterable[float]) -> float:
    """Median of the finite values (the middle one, or the mean of the two middle ones); nan when there are none."""
    s = sorted(float(v) for v in values if math.isfinite(float(v)))
    n = len(s)
    if n == 0:
        return float("nan")
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


# -- timing rows ---------------------------------------------------------------------------------------------------------------

def timed_rows(lines: Sequence[str]) -> List[Dict[str, str]]:
    """The timed rows of a timing CSV: comment lines (starting with #) are skipped, only phase == timed is kept."""
    body = [line for line in lines if not line.startswith("#")]
    return [r for r in csv.DictReader(body) if r["phase"] == "timed"]


def run_medians(rows: Sequence[Mapping[str, str]]) -> Dict[str, float]:
    """Per arm (summary name) of one run: the median frame time in nanoseconds over the timed rounds."""
    times: Dict[str, List[float]] = {}
    for r in rows:
        times.setdefault(arm_name(r["arm"]), []).append(float(r["frame_ns"]))
    return {a: median(v) for a, v in times.items()}


def selected_runs(runs: Mapping[str, Mapping[str, Any]], sizes: Sequence[str], limit: Optional[int]) -> List[Dict[str, Any]]:
    """The non-cold timing runs of the given sizes, sorted by size, path and seed. With a limit, only the first `limit` paths
    (sorted by name) of each size; a quick run uses this."""
    out = [dict(r) for r in runs.values() if not r.get("cold") and r.get("size") in sizes]
    if limit is not None:
        keep = {s: set(sorted({r["path"] for r in out if r["size"] == s})[: int(limit)]) for s in sizes}
        out = [r for r in out if r["path"] in keep.get(r["size"], set())]
    return sorted(out, key=lambda r: (str(r["size"]), str(r["path"]), int(r["seed"])))


def frame_table(entries: Sequence[Tuple[str, int, str, Mapping[str, float]]]) -> Dict[str, Dict[int, Dict[str, Dict[str, float]]]]:
    """(size, seed, path, arm medians) -> size -> seed -> path -> arm medians."""
    out: Dict[str, Dict[int, Dict[str, Dict[str, float]]]] = {}
    for size, seed, path, med in entries:
        slot = out.setdefault(size, {}).setdefault(int(seed), {})
        if path in slot:
            raise ValueError(f"two recorded runs for size {size}, seed {seed}, path {path}")
        slot[path] = dict(med)
    return out


# -- ratios and wins -----------------------------------------------------------------------------------------------------------

def seed_ratios(by_path: Mapping[str, Mapping[str, float]], base: str) -> List[float]:
    """Per path of one seed model: the shared arm's median frame time over the base's, where both exist."""
    vals = []
    for t in by_path.values():
        if GATED_ARM in t and base in t and t[base] != 0.0:
            vals.append(t[GATED_ARM] / t[base])
    return vals


def seed_median_ratios(frame_size: Mapping[int, Mapping[str, Mapping[str, float]]], base: str) -> Dict[str, float]:
    """Per seed model: the median over paths of the shared-over-base ratio, keyed by the seed as a string (as the record keys it)."""
    out: Dict[str, float] = {}
    for seed, by_path in frame_size.items():
        vals = seed_ratios(by_path, base)
        if vals:
            out[str(seed)] = median(vals)
    return out


def path_medians(frame_size: Mapping[int, Mapping[str, Mapping[str, float]]], arm: str) -> Dict[str, float]:
    """Per path: the median over the seed models of that path's per-seed median frame time of an arm (idea 209's table)."""
    per_path: Dict[str, List[float]] = {}
    for by_path in frame_size.values():
        for p, t in by_path.items():
            if arm in t:
                per_path.setdefault(p, []).append(t[arm])
    # A path counts only when every seed model has it and every value is a number: a missing seed or a NaN is
    # never turned into a win or a loss (main session's guard, 2026-11-29).
    n = len(frame_size)
    return {p: median(v) for p, v in per_path.items() if len(v) == n and all(x == x for x in v)}


def wins(frame_size: Mapping[int, Mapping[str, Mapping[str, float]]], base: str) -> Dict[str, Any]:
    """Paths where the shared arm's per-path median frame time is below the base's, out of the paths both have.
    Returns won, total, and the paths it did not win (sorted)."""
    shared = path_medians(frame_size, GATED_ARM)
    other = path_medians(frame_size, base)
    both = sorted(p for p in shared if p in other)
    won = [p for p in both if shared[p] < other[p]]
    lost = [p for p in both if not shared[p] < other[p]]
    return {"won": len(won), "total": len(both), "lost": lost}


# -- record and consistency ---------------------------------------------------------------------------------------------------

def recorded_seed_medians(record_size: Mapping[str, Any], base: str) -> Dict[str, float]:
    """Idea 209's recorded per-seed median ratio of the shared arm over a base (ratio[size][base].per_seed[seed].median)."""
    node = record_size.get(base) if isinstance(record_size, Mapping) else None
    if not node:
        return {}
    return {str(seed): float(v["median"]) for seed, v in node["per_seed"].items()}


def consistency_rows(size: str, base: str, recorded: Mapping[str, float], replayed: Mapping[str, float],
                     tol: float) -> List[Dict[str, Any]]:
    """One row per seed model: the re-scored median ratio against the recorded one. A seed missing on either side, or a number
    that is not finite, is a mismatch (infinite difference). A difference of exactly tol or less passes."""
    rows: List[Dict[str, Any]] = []
    for seed in sorted(set(recorded) | set(replayed)):
        rec = recorded.get(seed)
        rep = replayed.get(seed)
        if rec is None or rep is None or not (math.isfinite(rec) and math.isfinite(rep)):
            diff = float("inf")
        else:
            diff = abs(rep - rec)
        rows.append({"size": size, "base": base, "seed": seed, "recorded": rec, "replayed": rep, "diff": diff,
                     "ok": bool(diff <= tol + 1e-12)})
    return rows


def largest_difference(rows: Sequence[Mapping[str, Any]]) -> float:
    """The largest difference over the rows (nan when there are none)."""
    return max((float(r["diff"]) for r in rows), default=float("nan"))


# -- holes ------------------------------------------------------------------------------------------------------------------------

def hole_totals(lines: Sequence[str]) -> Dict[str, Dict[str, float]]:
    """Per arm of a parity holes CSV: the visible and hidden screen pixels summed over the distance bands."""
    out: Dict[str, Dict[str, float]] = {}
    body = [line for line in lines if line.strip()]
    for r in csv.DictReader(body):
        acc = out.setdefault(r["arm"], {"visible_px": 0.0, "hidden_px": 0.0})
        acc["visible_px"] += float(r["visible_px"])
        acc["hidden_px"] += float(r["hidden_px"])
    return out


def hole_share(acc: Mapping[str, float]) -> float:
    """Hidden screen pixels over visible ones; nan when nothing is visible."""
    vis = float(acc["visible_px"])
    return float(acc["hidden_px"]) / vis if vis > 0 else float("nan")


# -- limits and pins --------------------------------------------------------------------------------------------------------------

def stage_limit_problems(limits: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Every stage's timeout is exactly twice its estimate (estimate in minutes, timeout in seconds)."""
    out: List[str] = []
    for name, v in limits.items():
        if float(v["estimate_min"]) <= 0 or float(v["timeout_s"]) != 2.0 * 60.0 * float(v["estimate_min"]):
            out.append(f"{name}: timeout_s {v['timeout_s']} is not twice the estimate of {v['estimate_min']} min")
    return out


def empty_pins(pins: Mapping[str, str]) -> List[str]:
    """The keys whose sha256 is still empty."""
    return sorted(k for k, v in pins.items() if not str(v).strip())
