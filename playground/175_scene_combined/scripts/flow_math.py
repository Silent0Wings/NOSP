"""
Idea 175 (scene combined): the arithmetic of the flow, pure Python (no GPU, no random numbers).

Bootstrap: counter-based (sha256 of a key), so the same resamples come out on every run (as idea 171's flow_math).
Tested by tests/test_gate_math.py and tests/test_best_part.py.

Units: times are nanoseconds per frame unless a name says otherwise; ratios are arm / baseline.
Gate arms: comb_a, comb_b. Baselines: plain (frustum camera pass, all casters in the sun pass) and all_all (everything
in both passes). Best-part comparison: each combined arm against only_171, only_168, only_169.
"""
from __future__ import annotations

import copy
import hashlib
import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple


# -- bootstrap and order statistics -----------------------------------------------------------------------------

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
    """Median and its 95 % bootstrap range (2.5 and 97.5 percentiles of the resample medians)."""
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
    """Mean and its 95 % bootstrap range."""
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


# -- the gate ----------------------------------------------------------------------------------------------------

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


def arm_row(arm: str, by_size: Dict[str, Dict[str, Dict[str, Any]]], bases: Sequence[str]) -> Dict[str, Any]:
    """One gate row per combined arm. by_size[size][base] = seed_cells output of this arm against that base.
    The row carries the worst case over the sizes: the gate needs every size, so the worst size decides.
    Keys of the row: med_<base>, hi_<base> for each base (base names: plain, all_all)."""
    row: Dict[str, Any] = {"unit": arm, "sizes": sorted(by_size)}
    for base in bases:
        meds = [by_size[s][base]["worst_median"] for s in by_size if base in by_size[s]]
        his = [by_size[s][base]["worst_hi"] for s in by_size if base in by_size[s]]
        if not meds:
            raise ValueError(f"{arm}: no ratio against {base}")
        row[f"med_{base}"] = max(meds)
        row[f"hi_{base}"] = max(his)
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
    {"plain": [ratios], "all_all": [ratios]}."""
    rows = []
    for (s, name, arm), by_base in sorted(pooled.items()):
        m_pl = median(by_base["plain"])
        m_all = median(by_base["all_all"])
        rows.append({"size": s, "set": name, "arm": arm, "median_vs_plain": m_pl, "median_vs_all_all": m_all,
                     "beats_both": m_pl < 1.0 and m_all < 1.0, "pairs": len(by_base["plain"])})
    return rows


def conditional_summary(rows: Sequence[Dict[str, Any]], arms: Sequence[str]) -> List[Dict[str, Any]]:
    """Per arm: the cells (size, path set) where it beats both baselines and where it does not. A cell that is won
    everywhere is never worded with "only on". Each cell carries its camera turn when given."""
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


def best_part_rows(per_run: Dict[str, Dict[str, Dict[str, float]]], walk_keys: Sequence[str], comb: str,
                   single: str, sizes: Sequence[str], size_of: Dict[str, str], seeds_of: Dict[str, int],
                   bootstrap: Tuple[int, int]) -> List[Dict[str, Any]]:
    """Is the whole more than its best part? Per size: the combined arm's frame over one single winner's frame, one ratio
    per walk-through path and seed, then the median over the paths of each seed and the worst seed (same rule as the
    gate). Reported only. Returns one row per size: median, upper end, the number of pairs."""
    resamples, seed0 = bootstrap
    out: List[Dict[str, Any]] = []
    for s in sizes:
        per_seed: Dict[int, List[float]] = {}
        for k in walk_keys:
            if size_of.get(k) != s:
                continue
            row = per_run.get(k, {})
            if comb in row and single in row and row[single]["frame_ns"] > 0:
                per_seed.setdefault(seeds_of[k], []).append(row[comb]["frame_ns"] / row[single]["frame_ns"])
        if not per_seed:
            continue
        cells = seed_cells(per_seed, resamples, seed0, f"best|{comb}|{single}|{s}")
        out.append({"size": s, "comb": comb, "single": single, "median": cells["worst_median"],
                    "upper": cells["worst_hi"], "pairs": sum(len(v) for v in per_seed.values())})
    return out


def best_part_sentence(comb: str, single: str, size: str, median_ratio: float, upper: float) -> str:
    """One plain sentence per size: whether the combined arm is faster than its single winner, in percent."""
    if median_ratio < 1.0 and upper < 1.0:
        verdict = "faster than"
    elif median_ratio >= 1.0:
        verdict = "not faster than"
    else:
        verdict = "not clearly faster than"
    gain = 100.0 * abs(1.0 - median_ratio)
    return (f"At {size}, {comb} is {verdict} {single}: its frame is {gain:.1f} % "
            f"{'shorter' if median_ratio < 1.0 else 'longer'} (median; 95 % upper end {100.0 * upper:.1f} % of the "
            f"single winner's frame, worst seed).")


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
    "arms": [...], "rounds": int, "rounds_for": {} (optional), "fixed_s": float per run}. rates: {arm: {size: ns per
    frame}}. A missing or non-positive rate raises. Each run times every arm once per round (frames per sample)."""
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


ROUND_STEPS = (15, 12, 10)  # the rounds-first shrink: total rounds (warm-up included) tried after the plan's own


def shrink(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]], target_min: float) -> Tuple[Dict[str, Any], List[str]]:
    """The shrink order until the estimate is within target_min: (1) fewer rounds at every size; (2) paths: the in-place
    path, then the last slow path, then the last fast path (the walk-through mix is never cut); seeds are never cut."""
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


# -- the reported arms (tools/runq/reported_arms.py format) ------------------------------------------------------

def pick_gated(rows: Sequence[Dict[str, Any]], passes: Any, default: str) -> str:
    """The gated arm: the faster combined arm that passes the declared gate (lowest worst median against plain, then
    name). When no combined arm passes, the default (comb_a). `passes` maps a gate row to True or False."""
    ok = [r for r in rows if passes(r)]
    if not ok:
        return default
    return min(ok, key=lambda r: (float(r["med_plain"]), str(r["unit"])))["unit"]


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
                      gated: str, sizes: Sequence[str], size_of: Dict[str, str], winners: Dict[str, Optional[str]],
                      twin: str, baselines: Sequence[str]) -> List[Dict[str, Any]]:
    """The arms of reported_arms.json: every arm but the gated one, as its ratio against the gated arm per size.
    winner: the winning folder of a single winner (171, 168, 169: graduated, so a faster one does not block); None for
    the combined arms (idea 175's own methods: a faster one that is not gated blocks) and for the baselines. The A/A
    twin is not a method."""
    out: List[Dict[str, Any]] = []
    for arm in arms:
        if arm == gated:
            continue
        per_size = reported_ratios(per_run, walk_keys, arm, gated, sizes, size_of)
        if not per_size:
            continue
        is_twin = arm == twin
        out.append({"name": arm, "ratio_vs_gated": per_size, "real_method": not is_twin,
                    "winner": None if is_twin else winners.get(arm),
                    "note": ("A/A twin of plain: not a method" if is_twin else
                             ("baseline of the gate" if arm in baselines else
                              "median over the walk-through mix's paths and seeds, per size; ratio of this arm to the "
                              "gated arm"))})
    return out


# -- the checks the tool prints ----------------------------------------------------------------------------------

MIXED_RE = re.compile(r"^MIXED_CHECK differing=(\d+) object_frames=(\d+) objects=(\d+) .*$", re.M)
FRAME_MIXED_RE = re.compile(r"^FRAME_MIXED arm=(\w+) camera_differing=(\d+) casters_differing=(\d+) object_frames=(\d+)\s*$",
                            re.M)
FRAME_CHECK_RE = re.compile(
    r"^FRAME_CHECK arm=(\w+) sun_texels_differing_pct=([\d.]+) image_differing_pct=([\d.]+) "
    r"hidden_parts_pct=([\d.]+) hidden_pixels_pct=([\d.]+)\s*$", re.M)
INDEP_RE = re.compile(r"^INDEPENDENCE_CHECK differing=(\d+) offscreen_casters_drawn=(\d+) offscreen_casters_missing=(\d+) "
                      r"sun_map_differing_texels=(\d+) frames=(\d+)\s*$", re.M)
SHADING_RE = re.compile(r"^(?:\[\w+\] )?SHADING_CHECK frustum_vs_all_differing_pixels=(\d+) shadow_live_pixels=(\d+) "
                        r"sunmap_differing_texels=(\d+)\s*$", re.M)
BIAS_RE = re.compile(r"^BIAS_CHECK set=(\w+) bias=([\d.]+) acne_pct=([\d.]+) peter_pct=([\d.]+)\s*$", re.M)
FRAME_MS_RE = re.compile(r"^FRAME_MS setup=([\d.]+) rounds=([\d.]+) stats=([\d.]+)\s*$", re.M)


def parse_mixed_check(text: str) -> Dict[str, int]:
    """The scene mixed-scene check's one summary line. ValueError unless exactly one line is printed."""
    found = MIXED_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one MIXED_CHECK line, found {len(found)}")
    differing, frames, objects = (int(x) for x in found[0])
    return {"differing": differing, "object_frames": frames, "objects": objects}


def parse_frame_mixed(text: str, arms: Sequence[str]) -> Dict[str, Dict[str, int]]:
    """FRAME_MIXED: one line per named arm. ValueError unless each arm appears exactly once."""
    out: Dict[str, Dict[str, int]] = {}
    for arm, cam, sun, objs in FRAME_MIXED_RE.findall(text):
        if arm in out:
            raise ValueError(f"FRAME_MIXED for {arm} printed twice")
        out[arm] = {"camera_differing": int(cam), "casters_differing": int(sun), "object_frames": int(objs)}
    missing = [a for a in arms if a not in out]
    if missing:
        raise ValueError(f"no FRAME_MIXED line for {missing}")
    return out


def parse_frame_checks(text: str, arms: Sequence[str]) -> Dict[str, Dict[str, float]]:
    """FRAME_CHECK: one line per arm (sun texels %, image %, hidden parts %, hidden pixels %). ValueError if missing."""
    out: Dict[str, Dict[str, float]] = {}
    for arm, st, im, hp, hx in FRAME_CHECK_RE.findall(text):
        if arm in out:
            raise ValueError(f"FRAME_CHECK for {arm} printed twice")
        out[arm] = {"sun_texels_differing_pct": float(st), "image_differing_pct": float(im),
                    "hidden_parts_pct": float(hp), "hidden_pixels_pct": float(hx)}
    missing = [a for a in arms if a not in out]
    if missing:
        raise ValueError(f"no FRAME_CHECK line for {missing}")
    return out


def parse_independence(text: str) -> Dict[str, int]:
    found = INDEP_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one INDEPENDENCE_CHECK line, found {len(found)}")
    d, drawn, missing, mp, frames = (int(x) for x in found[0])
    return {"differing": d, "offscreen_casters_drawn": drawn, "offscreen_casters_missing": missing,
            "sun_map_differing_texels": mp, "frames": frames}


def parse_shading(text: str) -> Dict[str, int]:
    found = SHADING_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one SHADING_CHECK line, found {len(found)}")
    fd, live, sm = (int(x) for x in found[0])
    return {"frustum_vs_all_differing_pixels": fd, "shadow_live_pixels": live, "sunmap_differing_texels": sm}


def parse_bias(text: str) -> List[Dict[str, Any]]:
    return [{"set": s, "bias": float(b), "acne_pct": float(a), "peter_pct": float(p)} for s, b, a, p in BIAS_RE.findall(text)]


def parse_frame_ms(text: str) -> Dict[str, float]:
    """The frame tool's one timing line: setup, timed rounds and stats pass, in milliseconds."""
    found = FRAME_MS_RE.findall(text)
    if len(found) != 1:
        raise ValueError(f"expected one FRAME_MS line, found {len(found)}")
    s, r, t = (float(x) for x in found[0])
    return {"setup_ms": s, "rounds_ms": r, "stats_ms": t}


def kv_line(text: str, tag: str) -> Dict[str, str]:
    """The key=value fields of the first line that starts with the tag (after an optional prefix)."""
    for line in text.splitlines():
        if tag in line:
            out: Dict[str, str] = {}
            for tok in line.split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    out[k] = v
            return out
    raise ValueError(f"no {tag} line")


def limit_status(minutes: float, target: float, limit: float) -> str:
    """'ok' within the target, 'warn' over the target but within the limit, 'refuse' over the limit (the run waits)."""
    if minutes > limit:
        return "refuse"
    if minutes > target:
        return "warn"
    return "ok"
