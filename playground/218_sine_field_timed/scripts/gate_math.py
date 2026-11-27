"""
Idea 218: the gate's arithmetic (option A of the owner's picks, configs/gate.json). Pure Python and numpy. No GPU.

Timing rule (answer to plan open question 4, read in idea 179's tool and flow):
    * one round of one arm over one view's 64-frame path gives GPU, submit and decide times, each divided by the number
      of frames: MEANS per frame (cpp: RunTime writes gpu_ns / frames, submit_ns / frames, decide_ns / frames);
    * a round's frame time is max(GPU, submit) + decide (frame_ns);
    * the per-view value is the MEDIAN over the timed rounds (179's run_flow._per_view_frame).

Ratios and bootstrap:
    * per view, sine / field of the frame time, over the views both arms have;
    * per seed: the median of those ratios over the views, with a 95 % percentile bootstrap range (2000 resamples);
    * per statue: the worst seed's median (largest), the largest upper end over the seeds, and the smallest skipped-
      triangle difference over the seeds, in points.
The bootstrap draws its indices from a hash of (seed, stream, resample, index), so it is deterministic and uses no
random number generator (the same counter scheme as idea 183's gate_math.bootstrap_median).

Also here, all reported only: the time by part (time_parts, pass_ns), the profile lines of the tool, and the quick
run's projection (project_quick) that the owner's stop rule reads.
"""
from __future__ import annotations

import hashlib
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

UPPER_LIMIT = 1.015
PARTS = ("gpu_ns", "submit_ns", "decide_ns")


def frame_ns(gpu_mean_ns: float, submit_mean_ns: float, decide_mean_ns: float) -> float:
    """One round's frame time from the three per-frame means (idea 179's rule: max(GPU, submit) + decide)."""
    return max(float(gpu_mean_ns), float(submit_mean_ns)) + float(decide_mean_ns)


def per_view_median(round_frames: Dict[str, Dict[str, List[float]]]) -> Dict[str, Dict[str, float]]:
    """arm -> view -> median over the timed rounds. round_frames: arm -> view -> list of round frame times (ns)."""
    out: Dict[str, Dict[str, float]] = {}
    for arm, views in round_frames.items():
        out[arm] = {}
        for v, vals in views.items():
            if not vals:
                raise ValueError(f"arm {arm} view {v}: no timed rounds")
            out[arm][v] = float(np.median(np.asarray(vals, np.float64)))
    return out


def rows_to_frames(rows: Sequence[Dict[str, str]]) -> Dict[str, Dict[str, Dict[str, List[float]]]]:
    """The tool's timed rows (samples.csv) as part -> arm -> view -> values of the rounds; part 'frame' is frame_ns of
    the three means, and the three parts are kept for the time-by-part table."""
    out: Dict[str, Dict[str, Dict[str, List[float]]]] = {k: {} for k in ("frame",) + PARTS}
    for r in rows:
        g, s, d = float(r["gpu_ns"]), float(r["submit_ns"]), float(r["decide_ns"])
        vals = {"frame": frame_ns(g, s, d), "gpu_ns": g, "submit_ns": s, "decide_ns": d}
        for k, x in vals.items():
            out[k].setdefault(r["arm"], {}).setdefault(str(r["view"]), []).append(x)
    return out


def rounds_complete(rows: Sequence[Dict[str, str]], arms: Sequence[str], views: int, repeats: int) -> List[str]:
    """Arms whose timed rows are not exactly views x repeats (must be empty; idea 183's check)."""
    counts = {a: 0 for a in arms}
    for r in rows:
        if r["arm"] in counts:
            counts[r["arm"]] += 1
    return [a for a in arms if counts[a] != int(views) * int(repeats)]


def _view_key(v: Any) -> Tuple[int, Any]:
    try:
        return (0, int(v))
    except (TypeError, ValueError):
        return (1, str(v))


def ratios(numerator: Dict[str, float], denominator: Dict[str, float]) -> List[float]:
    """Per view ratio over the views both have, in view order. A non-positive denominator is an error."""
    common = sorted(set(numerator) & set(denominator), key=_view_key)
    if not common:
        raise ValueError("no common views")
    out: List[float] = []
    for v in common:
        d = float(denominator[v])
        if not d > 0.0:
            raise ValueError(f"view {v}: a non-positive frame time ({d})")
        out.append(float(numerator[v]) / d)
    return out


def _index(seed: int, stream: str, r: int, i: int, n: int) -> int:
    h = hashlib.sha256(f"{seed}|{stream}|{r}|{i}".encode("ascii")).digest()
    return int.from_bytes(h[:8], "big") % n


def bootstrap_median(values: Sequence[float], resamples: int, seed: int, stream: str) -> Tuple[float, float, float]:
    """(median, 2.5 %, 97.5 %) of the median of values by a percentile bootstrap. Deterministic."""
    vals = [float(v) for v in values]
    n = len(vals)
    if n == 0:
        raise ValueError("no values")
    mid = float(np.median(vals))
    if n == 1:
        return mid, mid, mid
    arr = np.asarray(vals, np.float64)
    meds = []
    for r in range(int(resamples)):
        idx = [_index(seed, stream, r, i, n) for i in range(n)]
        meds.append(float(np.median(arr[idx])))
    lo, hi = np.percentile(np.asarray(meds), [2.5, 97.5])
    return mid, float(lo), float(hi)


def seed_cell(per_seed: Dict[str, Sequence[float]], resamples: int, seed: int, stream: str,
              expected_seeds: Optional[int] = None) -> Dict[str, Any]:
    """One statue's cell: per seed the median and bootstrap range of the ratios; the worst seed is the largest median;
    the upper end used by the gate is the largest upper end over the seeds. expected_seeds (full runs): the gate's
    seed count; another count is an error."""
    if not per_seed:
        raise ValueError("no seeds")
    if expected_seeds is not None and len(per_seed) != int(expected_seeds):
        raise ValueError(f"{stream}: {len(per_seed)} seed(s), the gate needs {expected_seeds}")
    seeds: Dict[str, Dict[str, float]] = {}
    for s, vals in per_seed.items():
        med, lo, hi = bootstrap_median(vals, resamples, seed, f"{stream}|{s}")
        seeds[str(s)] = {"median": med, "lo": lo, "hi": hi, "views": len(vals)}
    worst = max(seeds, key=lambda s: seeds[s]["median"])
    return {"seeds": seeds, "worst_seed": worst, "worst_median": seeds[worst]["median"],
            "upper_max": max(v["hi"] for v in seeds.values())}


def skipped_share(drawn_tris_per_frame: float, triangles: float) -> float:
    """Share of the mesh's triangles NOT drawn, per frame (triangles drawn over sampled frames, divided by the total)."""
    if not triangles > 0:
        raise ValueError("triangles must be positive")
    return 1.0 - float(drawn_tris_per_frame) / float(triangles)


def extra_skip_pp(sine_skip_by_seed: Dict[str, float], field_skip_by_seed: Dict[str, float]) -> Dict[str, Any]:
    """Skipped-triangle difference of the sine arm over the atlas, in points, per seed; the gate uses the smallest."""
    if set(sine_skip_by_seed) != set(field_skip_by_seed) or not sine_skip_by_seed:
        raise ValueError("the seeds of the two arms differ")
    diffs = {s: 100.0 * (float(sine_skip_by_seed[s]) - float(field_skip_by_seed[s])) for s in sine_skip_by_seed}
    worst = min(diffs, key=lambda s: diffs[s])
    return {"per_seed": diffs, "worst_seed": worst, "worst_pp": diffs[worst]}


def aa_ok(cell: Dict[str, Any], max_error: float, max_halfwidth: Optional[float]) -> bool:
    """An A/A control on medians (kept for the summary's second reading; the flow's control is idea 179's
    flow_math.aa_check on the mean, as winner 183 used): the median ratio within max_error of 1, and (when given) the
    bootstrap half-width at most max_halfwidth."""
    med = float(cell["worst_median"])
    if abs(med - 1.0) > float(max_error):
        return False
    if max_halfwidth is None:
        return True
    s = cell["seeds"][cell["worst_seed"]]
    half = 0.5 * (float(s["hi"]) - float(s["lo"]))
    return half <= float(max_halfwidth)


ROW_KEYS = ("ratio_median", "ratio_upper", "whole_ratio_median", "whole_ratio_upper", "extra_skip_pp")


def statue_row(statue: str, sine_over_field: Dict[str, Any], sine_over_whole: Dict[str, Any],
               skip: Dict[str, Any]) -> Dict[str, Any]:
    """The gate row of one statue (the GateSpec's unit): ratio_median and ratio_upper of sine / field (worst seed's
    median, largest upper end), whole_ratio_median and whole_ratio_upper of sine / whole (the same reading), and
    extra_skip_pp (worst seed's difference, points)."""
    return {"unit": statue, "ratio_median": float(sine_over_field["worst_median"]),
            "ratio_upper": float(sine_over_field["upper_max"]),
            "whole_ratio_median": float(sine_over_whole["worst_median"]),
            "whole_ratio_upper": float(sine_over_whole["upper_max"]),
            "extra_skip_pp": float(skip["worst_pp"]), "worst_seed": sine_over_field["worst_seed"]}


def passes_option_a(row: Dict[str, Any]) -> bool:
    """The statue passes option A: sine / field and its upper end at most UPPER_LIMIT, sine / whole and its upper end
    below 1 (the plan's shared line), and more triangles skipped (worst seed). A second reading for the tests and the
    summary; the verdict itself comes from GateSpec.evaluate, and the flow stops if the two readings differ."""
    if not all(k in row and math.isfinite(float(row[k])) for k in ROW_KEYS):
        return False
    return (float(row["ratio_median"]) <= UPPER_LIMIT and float(row["ratio_upper"]) <= UPPER_LIMIT
            and float(row["whole_ratio_median"]) < 1.0 and float(row["whole_ratio_upper"]) < 1.0
            and float(row["extra_skip_pp"]) > 0.0)


# -- time by part (reported) --------------------------------------------------------------------------------------

def median_over_views(per_view: Dict[str, float]) -> float:
    if not per_view:
        raise ValueError("no views")
    return float(np.median(np.asarray(list(per_view.values()), np.float64)))


def pass_ns(gpu_nocache_ns: float, gpu_cached_ns: float, rescoring_rate: float) -> Optional[float]:
    """GPU time of one scoring pass, by difference. With a rescoring on every frame the GPU frame is draw + pass; with
    the zone cache it is draw + rate * pass. So pass = (nocache - cached) / (1 - rate). None when the rate is 1 or
    more (no cached frame to compare with). The two arms draw slightly different lists along a path (a cached list is
    up to 2 degrees stale), so this is a close reading, not an exact one."""
    rate = float(rescoring_rate)
    if not rate < 1.0:
        return None
    return (float(gpu_nocache_ns) - float(gpu_cached_ns)) / (1.0 - rate)


def time_parts(parts_per_view: Dict[str, Dict[str, Dict[str, float]]], arm: str) -> Dict[str, float]:
    """One arm's frame by part: the median over the views of GPU, submit and decide (ns per frame), their frame
    (max(GPU, submit) + decide of those medians) and the shares of the frame. When submit is above GPU the frame is
    bound by the host's submit; the shares say which part carries the frame."""
    g = median_over_views(parts_per_view["gpu_ns"][arm])
    s = median_over_views(parts_per_view["submit_ns"][arm])
    d = median_over_views(parts_per_view["decide_ns"][arm])
    frame = frame_ns(g, s, d)
    bound = "gpu" if g >= s else "submit"
    return {"gpu_ns": g, "submit_ns": s, "decide_ns": d, "frame_ns": frame, "bound_by": bound,
            "share_bound": (max(g, s) / frame) if frame > 0 else 0.0, "share_decide": (d / frame) if frame > 0 else 0.0}


def parse_profile(lines: Sequence[str]) -> List[Dict[str, Any]]:
    """The PROFILE lines of the tool's --mode profile: name=... gpu_us=... gpu_minus_draw_us=... (as idea 183 reads them)."""
    out: List[Dict[str, Any]] = []
    for ln in lines:
        if not ln.startswith("PROFILE "):
            continue
        row: Dict[str, Any] = {}
        for tok in ln.split()[1:]:
            if "=" not in tok:
                continue
            k, v = tok.split("=", 1)
            if k == "name":
                row["name"] = v
            else:
                try:
                    row[k] = float(v)
                except ValueError:
                    pass
        if "name" in row:
            out.append(row)
    return out


# -- the quick run's projection (the owner's stop rule reads it) --------------------------------------------------

def project_quick(measured: Dict[str, Dict[str, float]], others: Dict[str, Dict[str, float]], limit: float) -> Dict[str, Any]:
    """Per statue, the projected sine / field frame-time ratio, and whether the sine pass loses on most statues.

    measured: statue -> the quick run's own numbers: ratio (median sine / field), field_ns, whole_ns (frame medians),
        units, triangles, rescoring_rate (sine arm, rescorings per frame), sine_pass_ns and field_pass_ns (one scoring
        pass on the GPU, pass_ns), field_skip (the atlas's skipped share in the timed frames).
    others: statue -> units, triangles, extra_skip (the expected extra skipped share of the sine arm, a fraction):
        statues the quick run did not time, projected by a straight-line model from the measured rates:
            per-unit extra pass time  p = mean over measured of (sine_pass_ns - field_pass_ns) / units
            rescoring rate            r = mean over measured
            draw time per triangle    w = mean over measured of whole_ns / triangles
            field over whole          q = mean over measured of field_ns / whole_ns
            value of a skipped triangle  v = mean over measured of (whole_ns - field_ns) / (field_skip * triangles)
            ratio = (field + r * p * units - v * extra_skip * triangles) / field,  field = q * w * triangles
        A rough reading (plus or minus a third at best): it only says which way a statue leans.
    A statue loses when its ratio is above the limit. 'Most' is more than half of all the statues given."""
    if not measured:
        raise ValueError("no measured statue")
    out: Dict[str, Dict[str, Any]] = {}
    for name, m in measured.items():
        out[name] = {"ratio": float(m["ratio"]), "basis": "measured in this quick run"}
    if others:
        usable = [m for m in measured.values()
                  if m.get("sine_pass_ns") is not None and m.get("field_pass_ns") is not None]
        if not usable:
            raise ValueError("the projection needs the pass times of the measured statues (the nocache arms)")
        p = float(np.mean([(m["sine_pass_ns"] - m["field_pass_ns"]) / m["units"] for m in usable]))
        r = float(np.mean([m["rescoring_rate"] for m in measured.values()]))
        w = float(np.mean([m["whole_ns"] / m["triangles"] for m in measured.values()]))
        q = float(np.mean([m["field_ns"] / m["whole_ns"] for m in measured.values()]))
        vals = [(m["whole_ns"] - m["field_ns"]) / (m["field_skip"] * m["triangles"])
                for m in measured.values() if m["field_skip"] > 0]
        v = float(np.mean(vals)) if vals else 0.0
        for name, o in others.items():
            field = q * w * float(o["triangles"])
            more_pass = r * p * float(o["units"])
            less_draw = v * float(o["extra_skip"]) * float(o["triangles"])
            out[name] = {"ratio": (field + more_pass - less_draw) / field if field > 0 else float("nan"),
                         "basis": "projected from the measured rates (straight-line model, rough)",
                         "field_ns": field, "extra_pass_ns_per_frame": more_pass, "saved_draw_ns_per_frame": less_draw}
    losers = [k for k, x in out.items() if not (float(x["ratio"]) <= float(limit))]
    n = len(out)
    return {"statues": out, "losers": losers, "loses_on_most": bool(n > 0 and len(losers) * 2 > n),
            "limit": float(limit), "measured": sorted(measured), "projected": sorted(others)}
