"""
Idea 179 (curved occlusion field on large meshes): the arithmetic of the flow, pure Python (no GPU, no random numbers).
The bootstrap, the cells and the A/A control are copied from idea 174's flow_math.py (the counter-based bootstrap of idea
166); the gate row per mesh, the early stops and the full-run estimate are this idea's.

Gate (option A, confirmed by the owner 2026-11-24): PASS when arm `field` is faster than the whole-mesh draw on at least
8 of the 12 large-mesh units. One unit = one large mesh: the worst of its seeds, the median over its held-out views below
1 and the 95 % bootstrap upper end below 1. Tested by tests/test_gate_math.py.

Units: times are nanoseconds per frame unless a name says otherwise; ratios are arm / baseline.
"""
from __future__ import annotations

import hashlib
import math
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
    """One ratio per held-out view, for each seed: the median over views and its bootstrap upper end, per seed; then the
    worst seed (largest median, largest upper end). An empty seed is an error (a missing run cannot pass)."""
    if not per_seed:
        raise ValueError("no seeds")
    rows = {}
    for s, vals in sorted(per_seed.items()):
        if not vals:
            raise ValueError(f"seed {s} has no view ratios")
        mid, lo, hi = median_with_range(vals, resamples, seed, f"{stream}|{s}")
        rows[str(s)] = {"median": mid, "lo": lo, "hi": hi, "views": len(vals)}
    return {"per_seed": rows,
            "worst_median": max(r["median"] for r in rows.values()),
            "worst_hi": max(r["hi"] for r in rows.values())}


def mesh_gate_row(mesh: str, cell: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """One verdict unit of the gate: a large mesh. cell = seed_cells of the gated arm against the whole-mesh draw:
    the worst seed's median and its upper end. A mesh with no cell raises (a missing mesh cannot pass)."""
    if cell is None:
        raise ValueError(f"{mesh}: no ratio against the whole-mesh draw")
    return {"unit": mesh, "med_whole": float(cell["worst_median"]), "hi_whole": float(cell["worst_hi"])}


def aa_check(ratios_by_unit: Dict[str, Sequence[float]], resamples: int, seed: int, max_error: float,
             max_half: float) -> Dict[str, Any]:
    """The A/A control per mesh: the twin's frame time over its base's, one ratio per (view, seed). Error = |mean - 1|;
    half-width = half the 95 % bootstrap range of the mean. ok when both are within the limits."""
    out: Dict[str, Any] = {}
    for u, vals in sorted(ratios_by_unit.items()):
        if not vals:
            raise ValueError(f"no A/A ratios at {u}")
        mean, lo, hi = mean_with_range(vals, resamples, seed, f"aa|{u}")
        err, half = abs(mean - 1.0), (hi - lo) / 2.0
        out[u] = {"ratio": mean, "aa_abs_error": err, "aa_halfwidth": half, "pairs": len(vals),
                  "ok": err <= max_error and half <= max_half}
    return out


def aa_status(aa: Dict[str, Dict[str, Any]], units: Sequence[str]) -> Optional[str]:
    """None when the control holds on every mesh; else the reason it does not (INCOMPLETE)."""
    missing = [u for u in units if u not in aa]
    if missing:
        return f"no A/A control at {missing}"
    bad = [u for u in units if not aa[u]["ok"]]
    if bad:
        return "A/A control outside its limits at " + ", ".join(
            f"{u} (error {aa[u]['aa_abs_error']:.5f}, half-width {aa[u]['aa_halfwidth']:.5f})" for u in bad)
    return None


def frame_ns(gpu_ns: float, submit_ns: float, decide_ns: float) -> float:
    """Idea 145's rule, the same for every arm: the frame is max(GPU, submit) + decide."""
    return max(float(gpu_ns), float(submit_ns)) + float(decide_ns)


def field_vs_table_sentence(mesh: str, ratio: Optional[float]) -> str:
    """One plain sentence per tier mesh: the field against winner 145's table (reported, never gated)."""
    if ratio is None:
        return f"{mesh}: no table arm measured."
    if not ratio > 0:
        raise ValueError(f"{mesh}: the ratio must be positive")
    if ratio < 1.0:
        return f"{mesh}: the field is faster than the table by {100.0 * (1.0 - ratio):.1f} %."
    return f"{mesh}: the table is faster than the field by {100.0 * (1.0 - 1.0 / ratio):.1f} %."


def reported_rows(gated: str, arms: Sequence[str], ratio: Dict[str, Dict[str, float]], real: Dict[str, bool],
                  winners: Dict[str, Any], notes: Dict[str, str]) -> List[Dict[str, Any]]:
    """The reported arms of a run: the gated arm (ratio 1), then every other arm with its ratio against the gated arm
    per mesh. Blocking is decided by tools/runq/reported_arms.py from real_method, the ratios and the winner."""
    out: List[Dict[str, Any]] = []
    for arm in arms:
        if arm == gated:
            per = {u: 1.0 for u in ratio.get(gated, {})}
            if not per:
                raise ValueError(f"no units for the gated arm {gated}")
        else:
            per = {u: float(v) for u, v in ratio.get(arm, {}).items()}
        if not per:
            continue
        out.append({"name": arm, "ratio_vs_gated": per, "real_method": bool(real[arm]), "winner": winners.get(arm),
                    "note": notes.get(arm, "")})
    return out


# -- the early stops (plan: "What would make me stop early") ----------------------------------------------------

def stop_no_headroom(mesh_rows: Sequence[Dict[str, Any]], large: Sequence[str], min_meshes: int) -> Optional[str]:
    """Stop 1: the per-view curved fit does not beat the planar cut by the required points on enough large meshes."""
    have = {r["mesh"]: r for r in mesh_rows}
    missing = [m for m in large if m not in have]
    if missing:
        raise ValueError(f"no headroom row for {missing}")
    ok = [m for m in large if have[m]["has_headroom"]]
    if len(ok) >= int(min_meshes):
        return None
    return (f"no headroom: the per-view curved fit beats the planar cut by the required points on {len(ok)} of "
            f"{len(large)} large meshes (needs {int(min_meshes)})")


def stop_mask_does_the_job(mesh_rows: Sequence[Dict[str, Any]], large: Sequence[str]) -> Optional[str]:
    """Stop 2: on most large meshes the nearest-view stored mask skips as much as the curved fit at equal holes."""
    have = {r["mesh"]: r for r in mesh_rows}
    hit = [m for m in large if m in have and have[m]["mask_matches_curved"]]
    if 2 * len(hit) > len(large):
        return (f"the nearest-view stored mask skips as much as the curved fit at equal holes on {len(hit)} of "
                f"{len(large)} large meshes: a table already does this job")
    return None


def rescoring_ns(nocache_frame_ns: float, cached_frame_ns: float, hit_rate: float) -> float:
    """The cost of one rescoring, from two arms of the same model: uncached frame = draw + R, cached frame =
    draw + (1 - hit) R, so R = (uncached - cached) / hit. With a hit rate below 5 % the two arms are the same arm and
    the difference says nothing: the whole uncached frame is returned as an upper bound. Never negative."""
    if not 0.0 <= hit_rate <= 1.0:
        raise ValueError("the hit rate is a share between 0 and 1")
    if hit_rate < 0.05:
        return float(nocache_frame_ns)
    return max(0.0, (float(nocache_frame_ns) - float(cached_frame_ns)) / float(hit_rate))


def stop_cannot_win_on_time(probe_rows: Sequence[Dict[str, Any]], large: Sequence[str],
                            min_hit_rate: float) -> Optional[str]:
    """Stop 3: at the smallest D an uncached rescoring costs more than the whole-mesh draw on most large meshes AND the
    zone cache's hit rate is under the limit. probe_rows: {"mesh", "rescoring_ns", "whole_ns", "hit_rate"}."""
    have = {r["mesh"]: r for r in probe_rows}
    rows = [have[m] for m in large if m in have]
    if not rows:
        raise ValueError("no probe rows")
    costly = [r["mesh"] for r in rows if r["rescoring_ns"] > r["whole_ns"]]
    hit = median([r["hit_rate"] for r in rows])
    if 2 * len(costly) > len(rows) and hit < float(min_hit_rate):
        return (f"an uncached rescoring costs more than the whole-mesh draw on {len(costly)} of {len(rows)} large meshes "
                f"at the smallest D, and the zone cache hit rate is {100.0 * hit:.0f} % (under "
                f"{100.0 * float(min_hit_rate):.0f} %): it cannot win on time")
    return None


def stop_quick_slower(ratios: Dict[str, float], limit: float) -> Optional[str]:
    """Stop 4 (quick run): `field` slower than `whole` on every quick mesh by more than the limit (0.10 = 10 %)."""
    if not ratios:
        raise ValueError("no quick ratios")
    if all(r > 1.0 + float(limit) for r in ratios.values()):
        return ("quick run: field is slower than the whole-mesh draw on every quick mesh by more than "
                f"{100.0 * float(limit):.0f} % (" + ", ".join(f"{m} {100.0 * (r - 1.0):.1f} %" for m, r in sorted(ratios.items())) + ")")
    return None


# -- the full-run estimate --------------------------------------------------------------------------------------

FIT_KINDS = ("atlas", "one_set", "hyper")
LINES = tuple(f"{k}_step_s" for k in FIT_KINDS) + ("core_frame_ns", "extra_frame_ns")
# Each line is two rates: <line>_fixed and <line>_per_view_kunit (a fit's optimiser step) or _per_mtri (a timed frame).
LINE_SLOPE = {line: ("per_view_kunit" if line.endswith("_step_s") else "per_mtri") for line in LINES}
RATE_KEYS = ("label_s_per_view_mtri", "stats_s_per_view_arm", "fixed_s_per_tool_run") \
    + tuple(f"{line}_fixed" for line in LINES) + tuple(f"{line}_{LINE_SLOPE[line]}" for line in LINES)
# A line's two rates may each be 0 (through the origin, or flat), not both; the other rates must be positive.
RATE_MAY_BE_ZERO = RATE_KEYS[3:]


def fit_line(points: Sequence[Tuple[float, float]]) -> Tuple[float, float]:
    """y = a + b x through the measured points, least squares, with a >= 0 and b >= 0. One point, or points at one x,
    give the line through the origin (b = sum y / sum x). A negative slope becomes the flat line at the mean; a
    negative intercept becomes the line through the origin."""
    pts = [(float(x), float(y)) for x, y in points]
    if not pts or any(x <= 0 or y < 0 for x, y in pts):
        raise ValueError("fit_line needs points with x > 0 and y >= 0")
    n = len(pts)
    mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    origin = (0.0, sum(y for _, y in pts) / sum(x for x, _ in pts))
    if sxx <= 1.0e-18 * max(mx * mx, 1.0e-300):
        return origin
    slope = sum((x - mx) * (y - my) for x, y in pts) / sxx
    if slope < 0.0:
        return (my, 0.0)
    intercept = my - slope * mx
    if intercept < 0.0:
        return origin
    return (intercept, slope)


def arm_wall_ns(rounds_ms: float, passes: int, frames: int, arm_cost_ns: Dict[str, float]) -> Dict[str, float]:
    """The wall time of one timed frame of each arm of a timing run. The run's rounds took rounds_ms for `passes`
    passes (views x rounds, warm-up included) of every arm over `frames` frames; that wall time is shared between the
    arms in proportion to what each one is known to cost per frame (arm_cost_ns: its GPU or submit time plus every
    timed repeat of its host decisions). What no arm accounts for (glFinish, the query read) is spread the same way."""
    total = sum(float(v) for v in arm_cost_ns.values())
    if passes <= 0 or frames <= 0 or not arm_cost_ns or not total > 0:
        raise ValueError("arm_wall_ns needs passes, frames and positive arm costs")
    per_frame_all = float(rounds_ms) * 1.0e6 / (int(passes) * int(frames))
    return {a: per_frame_all * float(v) / total for a, v in arm_cost_ns.items()}


def estimate_minutes(plan: Dict[str, Any], rates: Dict[str, float]) -> Dict[str, Any]:
    """Full-run minutes from the quick run's measured rates.

    plan: {"meshes": {name: {"triangles", "units", "tier": bool, "large": bool}}, "seeds": n, "train_views",
           "held_views", "frames", "rounds" (warm-up + timed),
           "arms": {"core": arms timed on every seed, "core_tier": more of them on a tier mesh,
                    "extra": arms timed on the first seed only, "extra_tier": more of them on a tier mesh},
           "fits": {"sweep": extra atlases (the D sweep, first seed), "one_set": single-set fits per mesh,
                    "hyper": network fits per mesh},        (one atlas per seed is always fitted)
           "steps": {"atlas", "one_set", "hyper": optimiser steps of one fit}}
    rates: RATE_KEYS. Two kinds of cost are lines, not proportions. One optimiser step of a fit costs
           fixed + per_view_kunit x views x thousand units (a small fit is all fixed cost, a large one all slope).
           The wall time of one timed frame of one arm costs fixed + per_mtri x million triangles, measured apart for
           the every-seed arms (core) and the first-seed arms (extra): the fixed part is the clear, the passes and the
           timed host repeats.
    A missing rate, or a non-positive one where it must be positive, raises."""
    for key in RATE_KEYS:
        if key not in rates or float(rates[key]) < 0 or (key not in RATE_MAY_BE_ZERO and not float(rates[key]) > 0):
            raise ValueError(f"no measured rate {key}")
    for line in LINES:
        if not float(rates[f"{line}_fixed"]) + float(rates[f"{line}_{LINE_SLOPE[line]}"]) > 0:
            raise ValueError(f"no measured rate {line}")
    seeds = int(plan["seeds"])
    arms, fits, steps = plan["arms"], plan["fits"], plan["steps"]

    def fit_seconds(kind: str, n_views: int, kunit: float) -> float:
        return int(steps[kind]) * (float(rates[f"{kind}_step_s_fixed"])
                                   + float(rates[f"{kind}_step_s_per_view_kunit"]) * n_views * kunit)
    per_mesh: Dict[str, float] = {}
    parts = {"labels": 0.0, "training": 0.0, "timing": 0.0, "stats": 0.0, "tool_runs": 0.0}
    for name, m in plan["meshes"].items():
        mtri, kunit = float(m["triangles"]) / 1.0e6, float(m["units"]) / 1.0e3
        tier = bool(m.get("tier", False))
        views = int(plan["train_views"]) + int(plan["held_views"])
        labels = views * mtri * float(rates["label_s_per_view_mtri"])
        tv = int(plan["train_views"])
        train = fit_seconds("atlas", tv, kunit) * (seeds + int(fits["sweep"])) \
            + fit_seconds("one_set", tv, kunit) * int(fits["one_set"]) + fit_seconds("hyper", tv, kunit) * int(fits["hyper"]) \
            + fit_seconds("atlas", int(plan["held_views"]), kunit)   # the headroom stage's per-view fits
        core = int(arms["core"]) + (int(arms["core_tier"]) if tier else 0)
        extra = int(arms["extra"]) + (int(arms["extra_tier"]) if tier else 0)
        frame_core = float(rates["core_frame_ns_fixed"]) + float(rates["core_frame_ns_per_mtri"]) * mtri
        frame_extra = float(rates["extra_frame_ns_fixed"]) + float(rates["extra_frame_ns_per_mtri"]) * mtri
        timed_frames = int(plan["held_views"]) * int(plan["rounds"]) * int(plan["frames"])
        timing = timed_frames * (seeds * core * frame_core + extra * frame_extra) * 1.0e-9
        stats = int(plan["held_views"]) * (seeds * core + extra) * float(rates["stats_s_per_view_arm"])
        # Tool runs: info, labels (twice), pictures, the probe of a large mesh, one timing run per seed, one check per model.
        runs = 4 + (1 if m.get("large", True) else 0) + seeds + (seeds + int(fits["sweep"]) + int(fits["one_set"])
                                                               + int(fits["hyper"]))
        tool = runs * float(rates["fixed_s_per_tool_run"])
        for key, value in (("labels", labels), ("training", train), ("timing", timing), ("stats", stats), ("tool_runs", tool)):
            parts[key] += value / 60.0
        per_mesh[name] = (labels + train + timing + stats + tool) / 60.0
    return {"minutes": sum(per_mesh.values()), "per_mesh": per_mesh, "parts": parts}


def check_estimate(minutes: float, limit: float) -> None:
    """A full run over the limit is refused (ValueError); the flow turns it into INCOMPLETE. Exactly at the limit passes."""
    if not minutes > 0:
        raise ValueError(f"estimate {minutes} is not positive")
    if minutes > limit:
        raise ValueError(f"estimate {minutes:.1f} minutes is over the {limit:.0f} minute limit")
