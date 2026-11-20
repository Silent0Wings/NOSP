"""
Idea 171 (scene visibility caches, fixed): the arithmetic of the flow, pure Python (no GPU, no random numbers).

Bootstrap: counter-based (sha256 of a key), so the same resamples come out on every run (as idea 166's flow_math).
Tested by tests/test_gate_math.py.

Units: times are nanoseconds per frame unless a name says otherwise; ratios are arm / baseline.
"""
from __future__ import annotations

import copy
import hashlib
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


def draw_indices(n: int, resamples: int, seed: int, stream: str) -> List[List[int]]:
    """resamples x n indices into n items, fixed by (seed, stream, resample, position)."""
    if n < 1:
        raise ValueError("no items to resample")
    out = []
    for r in range(resamples):
        row = []
        for i in range(n):
            raw = hashlib.sha256(f"{seed}:{stream}:{r}:{i}".encode("ascii")).digest()
            row.append(int.from_bytes(raw[:8], "big") % n)
        out.append(row)
    return out


def median(values: Sequence[float]) -> float:
    v = sorted(float(x) for x in values)
    if not v:
        raise ValueError("no values")
    n = len(v)
    return v[n // 2] if n % 2 else 0.5 * (v[n // 2 - 1] + v[n // 2])


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile, q in 0..100."""
    v = sorted(float(x) for x in values)
    if not v:
        raise ValueError("no values")
    k = min(len(v) - 1, max(0, int(math.ceil(q / 100.0 * len(v))) - 1))
    return v[k]


def median_with_range(values: Sequence[float], resamples: int, seed: int, stream: str) -> Tuple[float, float, float]:
    """Median of the values and its 95 % bootstrap range (2.5 and 97.5 percentiles of the resample medians)."""
    vals = [float(v) for v in values]
    if not vals:
        raise ValueError("no values")
    mid = median(vals)
    if len(vals) == 1:
        return mid, mid, mid
    meds = sorted(median([vals[i] for i in idx]) for idx in draw_indices(len(vals), resamples, seed, stream))
    lo = meds[int(0.025 * (len(meds) - 1))]
    hi = meds[int(math.ceil(0.975 * (len(meds) - 1)))]
    return mid, lo, hi


def mean_with_range(values: Sequence[float], resamples: int, seed: int, stream: str) -> Tuple[float, float, float]:
    """Mean of the values and its 95 % bootstrap range."""
    vals = [float(v) for v in values]
    if not vals:
        raise ValueError("no values")
    mean = sum(vals) / len(vals)
    if len(vals) == 1:
        return mean, mean, mean
    means = sorted(sum(vals[i] for i in idx) / len(idx) for idx in draw_indices(len(vals), resamples, seed, stream))
    lo = means[int(0.025 * (len(means) - 1))]
    hi = means[int(math.ceil(0.975 * (len(means) - 1)))]
    return mean, lo, hi


# -- the gate ---------------------------------------------------------------------------------------------------

def seed_cells(per_seed: Dict[int, Sequence[float]], resamples: int, seed: int, stream: str) -> Dict[str, Any]:
    """One ratio per path, for each seed: the median over paths and its bootstrap upper end, per seed; then the worst
    seed (largest median, largest upper end). An empty seed is an error (a missing run cannot pass)."""
    if not per_seed:
        raise ValueError("no seeds")
    rows = {}
    for s, vals in sorted(per_seed.items()):
        if not vals:
            raise ValueError(f"seed {s} has no path ratios")
        mid, lo, hi = median_with_range(vals, resamples, seed, f"{stream}|{s}")
        rows[str(s)] = {"median": mid, "lo": lo, "hi": hi, "paths": len(vals)}
    return {"per_seed": rows,
            "worst_median": max(r["median"] for r in rows.values()),
            "worst_hi": max(r["hi"] for r in rows.values())}


def arm_row(arm: str, by_size: Dict[str, Dict[str, Dict[str, Any]]]) -> Dict[str, Any]:
    """One gate row per cache arm. by_size[size][base] = the output of seed_cells for this arm against that base.
    The row carries the worst case over the sizes: the gate needs every size, so the worst size decides."""
    row: Dict[str, Any] = {"unit": arm, "sizes": sorted(by_size)}
    for base, key in (("draw_all", "draw_all"), ("obj_frustum", "obj_frustum")):
        meds = [by_size[s][base]["worst_median"] for s in by_size if base in by_size[s]]
        his = [by_size[s][base]["worst_hi"] for s in by_size if base in by_size[s]]
        if not meds:
            raise ValueError(f"{arm}: no ratio against {base}")
        row[f"med_{key}"] = max(meds)
        row[f"hi_{key}"] = max(his)
    row["sizes_measured"] = len(by_size)
    return row


def aa_check(ratios_by_size: Dict[str, Sequence[float]], resamples: int, seed: int, max_error: float,
             max_half: float) -> Dict[str, Any]:
    """The A/A control per size: the twin's frame time over its base's, one ratio per (path, seed). Error = |mean - 1|;
    half-width = half the 95 % bootstrap range of the mean. ok when both are within the limits."""
    out: Dict[str, Any] = {}
    for s, vals in sorted(ratios_by_size.items()):
        if not vals:
            raise ValueError(f"no A/A ratios at {s}")
        mean, lo, hi = mean_with_range(vals, resamples, seed, f"aa|{s}")
        err, half = abs(mean - 1.0), (hi - lo) / 2.0
        out[s] = {"ratio": mean, "aa_abs_error": err, "aa_halfwidth": half, "pairs": len(vals),
                  "ok": err <= max_error and half <= max_half}
    return out


def aa_status(aa: Dict[str, Dict[str, Any]], sizes: Sequence[str]) -> Optional[str]:
    """None when the control holds at every size; else the reason it does not (INCOMPLETE)."""
    missing = [s for s in sizes if s not in aa]
    if missing:
        return f"no A/A control at {missing}"
    bad = [s for s in sizes if not aa[s]["ok"]]
    if bad:
        return "A/A control outside its limits at " + ", ".join(
            f"{s} (error {aa[s]['aa_abs_error']:.5f}, half-width {aa[s]['aa_halfwidth']:.5f})" for s in bad)
    return None


def conditional_rows(pooled: Dict[Tuple[str, str, str], Dict[str, Sequence[float]]]) -> List[Dict[str, Any]]:
    """Conditional results (decide nothing): for each (size, path set, arm), the median ratio against each baseline
    over the set's paths and seeds. beats_both when both medians are below 1. Keys of pooled: (size, set, arm) ->
    {"draw_all": [ratios], "obj_frustum": [ratios]}."""
    rows = []
    for (s, name, arm), by_base in sorted(pooled.items()):
        m_all = median(by_base["draw_all"])
        m_fr = median(by_base["obj_frustum"])
        rows.append({"size": s, "set": name, "arm": arm, "median_vs_draw_all": m_all, "median_vs_obj_frustum": m_fr,
                     "beats_both": m_all < 1.0 and m_fr < 1.0, "pairs": len(by_base["draw_all"])})
    return rows


def conditional_summary(rows: Sequence[Dict[str, Any]], arms: Sequence[str]) -> List[Dict[str, Any]]:
    """Per arm: the cells (size, path set) where it beats both baselines and where it does not. The wording never says
    "only on" for an arm that wins in every cell it was measured in. Each cell carries its camera turn when given."""
    out = []
    for arm in arms:
        cells = [r for r in rows if r["arm"] == arm]
        wins = [r for r in cells if r["beats_both"]]
        lost = [r for r in cells if not r["beats_both"]]

        def label(r: Dict[str, Any]) -> str:
            turn = r.get("camera_turn_deg_per_frame")
            extra = f", camera turn {turn} deg per frame" if turn is not None else ""
            return f"{r['set']} at {r['size']}{extra}"

        if not cells:
            text = "not measured"
        elif not lost:
            text = "beats both baselines in every cell measured (" + "; ".join(label(r) for r in wins) + ")"
        elif not wins:
            text = "beats both baselines in no cell measured"
        else:
            text = ("beats both baselines on " + "; ".join(label(r) for r in wins) + "; does not beat both on "
                    + "; ".join(label(r) for r in lost))
        out.append({"arm": arm, "cells": len(cells), "wins": len(wins), "text": text,
                    "wins_every_cell": bool(cells) and not lost})
    return out


def share_removed(base_objects: float, arm_objects: float) -> float:
    if base_objects <= 0:
        raise ValueError("base draws no objects")
    return 1.0 - arm_objects / base_objects


# -- the path geometry ------------------------------------------------------------------------------------------

def mean_turn_deg(frames: Sequence[Sequence[float]]) -> float:
    """The mean angle (degrees) between the view directions of consecutive frames. Each frame is eye x y z, view x y z."""
    if len(frames) < 2:
        raise ValueError("a path needs at least two frames")
    total = 0.0
    prev = None
    for f in frames:
        v = [float(f[3]), float(f[4]), float(f[5])]
        n = math.sqrt(sum(x * x for x in v))
        if n <= 0:
            raise ValueError("a zero view direction")
        v = [x / n for x in v]
        if prev is not None:
            dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(prev, v))))
            total += math.degrees(math.acos(dot))
        prev = v
    return total / (len(frames) - 1)


# -- the full-run estimate ---------------------------------------------------------------------------------------

def estimate_minutes(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    """Full-run minutes. plan: {"sizes": {size: {"frames": int}}, "runs": [(size, set, path, seed), ...],
    "arms": [...], "rounds": int, "rounds_for": {} (optional), "fixed_s": float per run (process, scene load, the stats
    pass: measured in the quick run)}. rates: {arm: {size: ns per frame}}. A missing or non-positive rate raises."""
    per_size: Dict[str, float] = {s: 0.0 for s in plan["sizes"]}
    for size, _set, _path, _seed in plan["runs"]:
        frames = int(plan["sizes"][size]["frames"])
        rounds = int(plan.get("rounds_for", {}).get(size, plan["rounds"]))
        seconds = float(plan["fixed_s"])
        for arm in plan["arms"]:
            try:
                ns = float(rates[arm][size])
            except KeyError as exc:
                raise ValueError(f"no measured rate for {arm} at {size}") from exc
            if not ns > 0:
                raise ValueError(f"rate of {arm} at {size} is not positive")
            seconds += rounds * frames * ns * 1e-9
        per_size[size] += seconds / 60.0
    return {"minutes": sum(per_size.values()), "per_size": per_size}


ROUND_STEPS = (15, 12, 10)  # the repeats-first shrink: total rounds (warm-up included) tried after the plan's own


def shrink(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]], target_min: float) -> Tuple[Dict[str, Any], List[str]]:
    """The shrink order until the estimate is within target_min: (1) fewer rounds, every size (ROUND_STEPS); (2) paths:
    the in-place path, then the last slow path, then the last fast path (the walk-through mix is never cut); seeds are
    never cut. Returns the new plan and what was cut."""
    plan = copy.deepcopy(plan)
    notes: List[str] = []

    def over() -> bool:
        return estimate_minutes(plan, rates)["minutes"] > target_min

    if not over():
        return plan, notes
    for total in ROUND_STEPS:
        if total >= int(plan["rounds"]):
            continue
        plan["rounds"] = total
        notes.append(f"rounds (warm-up + timed) set to {total} at every size")
        if not over():
            return plan, notes
    for set_name, which in (("in_place", None), ("slow", "last"), ("fast", "last")):
        runs = [r for r in plan["runs"] if r[1] == set_name]
        if not runs:
            continue
        target = runs[0][2] if which is None else runs[-1][2]
        plan["runs"] = [r for r in plan["runs"] if not (r[1] == set_name and r[2] == target)]
        notes.append(f"dropped the {set_name} path {target} (every size)")
        if not over():
            return plan, notes
    return plan, notes


# -- the reported arms (tools/runq/reported_arms.py format) --------------------------------------------------------

def pick_gated(rows: Sequence[Dict[str, Any]], passes: Any, default: str) -> str:
    """The gated arm: the fastest cache arm that passes the declared gate (lowest worst median against obj_frustum,
    then name). When no cache arm passes, the default (v3). `passes` maps a gate row to True or False."""
    ok = [r for r in rows if passes(r)]
    if not ok:
        return default
    return min(ok, key=lambda r: (float(r["med_obj_frustum"]), str(r["unit"])))["unit"]


def reported_ratios(per_run: Dict[str, Dict[str, Dict[str, float]]], keys: Sequence[str], arm: str, gated: str,
                    sizes: Sequence[str], size_of: Dict[str, str]) -> Dict[str, float]:
    """Median over the given runs of arm / gated frame time, per size. Made only from the run's own measured frame
    times; a run missing either arm is skipped; a size with no run is absent (never invented)."""
    out: Dict[str, float] = {}
    for s in sizes:
        vals = []
        for k in keys:
            if size_of.get(k) != s:
                continue
            row = per_run.get(k, {})
            if arm in row and gated in row and row[gated]["frame_ns"] > 0:
                vals.append(row[arm]["frame_ns"] / row[gated]["frame_ns"])
        if vals:
            out[s] = median(vals)
    return out


def reported_arm_list(per_run: Dict[str, Dict[str, Dict[str, float]]], walk_keys: Sequence[str], arms: Sequence[str],
                      gated: str, sizes: Sequence[str], size_of: Dict[str, str], cache_arms: Sequence[str],
                      winners: Dict[str, str], twin: str) -> List[Dict[str, Any]]:
    """The arms of reported_arms.json: every arm but the gated one, as its ratio against the gated arm per size. The
    A/A twin is not a method; a cache arm names its idea's folder as its winner (a faster one blocks unless that folder is
    graduated); a baseline has no winner."""
    out: List[Dict[str, Any]] = []
    for arm in arms:
        if arm == gated:
            continue
        per_size = reported_ratios(per_run, walk_keys, arm, gated, sizes, size_of)
        if not per_size:
            continue
        is_twin = arm == twin
        out.append({"name": arm, "ratio_vs_gated": per_size, "real_method": not is_twin,
                    "winner": None if (is_twin or arm not in cache_arms) else winners[arm],
                    "note": ("A/A twin of the baseline: not a method" if is_twin else
                             "median over the walk-through mix's paths and seeds, per size; ratio of this arm to the gated arm")})
    return out


# -- the checks the tool prints ----------------------------------------------------------------------------------

MIXED_RE = re.compile(r"^MIXED_CHECK differing=(\d+) object_frames=(\d+) objects=(\d+) .*$", re.M)
PIXEL_RE = re.compile(r"^PIXEL_CHECK arm=(\w+) hidden_parts_pct=([\d.]+) hidden_pixels_pct=([\d.]+)\s*$", re.M)


def parse_mixed_check(text: str) -> Dict[str, int]:
    """The mixed-scene check's one summary line. ValueError unless exactly one line is printed."""
    found = MIXED_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one MIXED_CHECK line, found {len(found)}")
    differing, frames, objects = (int(x) for x in found[0])
    return {"differing": differing, "object_frames": frames, "objects": objects}


def parse_pixel_check(text: str, arms: Sequence[str]) -> Dict[str, Dict[str, float]]:
    """The drawn-pixel check: one PIXEL_CHECK line per arm. ValueError unless each named arm appears exactly once."""
    found = PIXEL_RE.findall(text)
    out: Dict[str, Dict[str, float]] = {}
    for arm, hp, hx in found:
        if arm in out:
            raise ValueError(f"PIXEL_CHECK for {arm} printed twice")
        out[arm] = {"hidden_parts_pct": float(hp), "hidden_pixels_pct": float(hx)}
    missing = [a for a in arms if a not in out]
    if missing:
        raise ValueError(f"no PIXEL_CHECK line for {missing}")
    return out


def limit_status(minutes: float, target: float, limit: float) -> str:
    """'ok' within the target, 'warn' over the target but within the limit, 'refuse' over the limit (the run waits)."""
    if minutes > limit:
        return "refuse"
    if minutes > target:
        return "warn"
    return "ok"


# -- parsers of the tool's text output ---------------------------------------------------------------------------

SCENE_MS_RE = re.compile(r"^SCENE_MS setup=([\d.]+) rounds=([\d.]+) stats=([\d.]+)\s*$", re.M)


def parse_scene_ms(text: str) -> Dict[str, float]:
    """The tool's one timing line: setup, timed rounds and stats pass, in milliseconds. ValueError unless exactly one."""
    found = SCENE_MS_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one SCENE_MS line, found {len(found)}")
    s, r, t = (float(x) for x in found[0])
    return {"setup_ms": s, "rounds_ms": r, "stats_ms": t}
