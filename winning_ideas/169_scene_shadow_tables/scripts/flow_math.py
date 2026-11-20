"""
Idea 169 (scene shadow tables): the arithmetic of the flow, pure Python (no GPU). The table arm t_sun is gated at every
scene size; the reported arms, the conditional wording, the sun directions and the full-run projection live here too.

Bootstrap: counter-based (sha256 of a key), so the same resamples come out on every run (as idea 168's flow_math).
Tested by tests/test_gate_math.py, tests/test_estimate.py, tests/test_sun_and_text.py.

Units: times are nanoseconds per frame unless a name says otherwise; ratios are arm / baseline.
"""
from __future__ import annotations

import copy
import csv
import hashlib
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# -- sun directions ---------------------------------------------------------------------------------------------
# The fixed sun of each scene seed is a config value (configs/scene_shadow_tables.json, sun_seed_dirs). The seeded rule of
# the plan (section 11: python random.Random(seed), azimuth uniform in [0, 360) first, then elevation uniform in
# [30, 70)) is recomputed in tests/test_text_and_suns.py and must give the same numbers.

def parse_sun(text: str) -> Tuple[float, float]:
    """AZ,EL in degrees from the config's string. ValueError unless the elevation is above 0 and below 90 (the tool's rule)."""
    parts = text.split(",")
    if len(parts) != 2:
        raise ValueError(f"sun {text!r} is not AZ,EL")
    az, el = float(parts[0]), float(parts[1])
    if not 0.0 <= az < 360.0:
        raise ValueError(f"sun azimuth {az} is outside [0, 360)")
    if not 0.0 < el < 90.0:
        raise ValueError(f"sun elevation {el} is outside (0, 90)")
    return az, el


# -- counts and medians -------------------------------------------------------------------------------------------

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
    """One ratio per timed round, for each sun (seed): the median over the rounds and its bootstrap upper end, per seed;
    then the worst seed (largest median, largest upper end). An empty seed is an error (a missing run cannot pass)."""
    if not per_seed:
        raise ValueError("no seeds")
    rows = {}
    for s, vals in sorted(per_seed.items()):
        if not vals:
            raise ValueError(f"seed {s} has no round ratios")
        mid, lo, hi = median_with_range(vals, resamples, seed, f"{stream}|{s}")
        rows[str(s)] = {"median": mid, "lo": lo, "hi": hi, "rounds": len(vals)}
    return {"per_seed": rows,
            "worst_median": max(r["median"] for r in rows.values()),
            "worst_hi": max(r["hi"] for r in rows.values())}


def size_row(size: str, cells: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """One gate row per scene size (one verdict unit). cells[base] = seed_cells output of the table arm against base.
    Criteria names: med_<base>, hi_<base>, both below 1 for both bases."""
    missing = [b for b in ("shadow_all", "grp_frustum_tuned") if b not in cells]
    if missing:
        raise ValueError(f"{size}: no ratio against {missing}")
    row: Dict[str, Any] = {"unit": size, "seeds": len(cells["shadow_all"]["per_seed"])}
    for base in ("shadow_all", "grp_frustum_tuned"):
        row[f"med_{base}"] = cells[base]["worst_median"]
        row[f"hi_{base}"] = cells[base]["worst_hi"]
    return row


def aa_check(ratios_by_size: Dict[str, Sequence[float]], resamples: int, seed: int, max_error: float,
             max_half: float) -> Dict[str, Any]:
    """The A/A control per size: the twin's frame time over its base's, one ratio per timed round (all suns of the size).
    Error = |mean - 1|; half-width = half the 95 % bootstrap range of the mean. ok when both are within the limits."""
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


# -- conditional results (moving sun; decide nothing) -------------------------------------------------------------

def conditional_rows(pooled: Dict[Tuple[str, str, str], Dict[str, Sequence[float]]]) -> List[Dict[str, Any]]:
    """For each (size, sun set, arm): the median ratio against each baseline over the set's rounds and suns.
    beats_both when both medians are below 1. Keys of pooled: (size, set, arm) -> {"shadow_all": [...],
    "grp_frustum_tuned": [...]} (one ratio per timed round)."""
    rows = []
    for (s, name, arm), by_base in sorted(pooled.items()):
        m_all = median(by_base["shadow_all"])
        m_grp = median(by_base["grp_frustum_tuned"])
        rows.append({"size": s, "set": name, "arm": arm, "median_vs_shadow_all": m_all,
                     "median_vs_grp_frustum_tuned": m_grp, "beats_both": m_all < 1.0 and m_grp < 1.0,
                     "rounds": len(by_base["shadow_all"])})
    return rows


def cell_wording(row: Dict[str, Any], motion_label: str) -> str:
    """One conditional row in words. Decides nothing: it says where the arm beats both baselines and where it does not."""
    where = f"the {motion_label} sun at {row['size']}"
    if row["beats_both"]:
        return f"beats both baselines on {where}"
    return f"does not beat both baselines on {where}"


def conditional_summary(rows: Sequence[Dict[str, Any]]) -> str:
    """The one-line result of an arm over its conditional cells. Says 'every' when it wins every cell; never 'only'."""
    n = len(rows)
    if n == 0:
        return "no conditional cells measured"
    wins = sum(1 for r in rows if r["beats_both"])
    if wins == n:
        return f"beats both baselines in every moving-sun cell measured ({n} of {n} cells)"
    if wins == 0:
        return f"beats both baselines in none of the {n} moving-sun cells"
    return f"beats both baselines in {wins} of {n} moving-sun cells (see the table)"


# -- the timing rows of the tool ----------------------------------------------------------------------------------

def rounds_seconds(rows: Sequence[Dict[str, str]], frames: int) -> float:
    """Seconds spent in the timed rounds of one run (warm-up included): frame_ns x frames summed over every row. The fixed
    cost of a run (process, scene load, stats pass) is the wall time minus this."""
    total = 0.0
    for r in rows:
        total += float(r["frame_ns"]) * int(frames)
    return total * 1e-9


# -- the full-run estimate ---------------------------------------------------------------------------------------

def estimate_minutes(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]]) -> Dict[str, Any]:
    """Full-run minutes. plan: {"sizes": {size: {"frames": int}}, "runs": [(size, set, path, seed), ...],
    "arms": [...], "rounds": int, "fixed_s": float per run (process, scene load, the stats pass: measured in the quick run)}.
    rates: {arm: {size: ns per frame}}. A missing or non-positive rate raises."""
    per_size: Dict[str, float] = {s: 0.0 for s in plan["sizes"]}
    for size, _set, _path, _seed in plan["runs"]:
        frames = int(plan["sizes"][size]["frames"])
        rounds = int(plan["rounds"])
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


ROUND_STEPS = (15, 12, 10)  # rounds (warm-up included) tried, in this order, when the estimate is over the target


def shrink(plan: Dict[str, Any], rates: Dict[str, Dict[str, float]], target_min: float) -> Tuple[Dict[str, Any], List[str]]:
    """The shrink order until the estimate is within target_min: (1) fewer rounds, every size; (2) the moving-sun sets,
    the faster-moving one first (the fixed sun, the gated set, is never cut); seeds and sizes are never cut."""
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
    for set_name in ("moving_1p0", "moving_0p1"):
        if not any(r[1] == set_name for r in plan["runs"]):
            continue
        plan["runs"] = [r for r in plan["runs"] if r[1] != set_name]
        notes.append(f"dropped the conditional set {set_name} (every size, every seed)")
        if not over():
            return plan, notes
    return plan, notes


def check_estimate(minutes: float, limit: float) -> None:
    """A full run over the limit is refused (ValueError); the flow turns it into INCOMPLETE. Exactly at the limit passes."""
    if not minutes > 0:
        raise ValueError(f"estimate {minutes} is not positive")
    if minutes > limit:
        raise ValueError(f"estimate {minutes:.1f} minutes is over the {limit:.0f} minute limit")


# -- the tool's text output ------------------------------------------------------------------------------------------

def kv(line: str) -> Dict[str, str]:
    """The key=value fields of a tool line (the first token is the line's tag)."""
    out: Dict[str, str] = {}
    for tok in line.split()[1:]:
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def shadow_check_ok(line: str) -> Tuple[str, float]:
    """(arm, differing texel percent) of one SHADOW_CHECK line."""
    f = kv(line)
    return f["arm"], float(f["differing_texels_pct"])


def projected_minutes(rates_frame_ns: Dict[str, float], triangles: Dict[str, int], sizes: Sequence[str],
                      frames: Dict[str, int], rounds: int, fixed_s: float, arms: Sequence[str], runs_by_set: Dict[str, List[str]],
                      seeds: Sequence[int], s10_triangles: int) -> Dict[str, Any]:
    """The full-run projection from the quick run's rates at S10, scaled by each size's triangle total. Every size used
    must have a triangle count (no KeyError for a size the quick run did not build)."""
    missing = [s for s in sizes if s not in triangles]
    if missing:
        raise ValueError(f"no triangle count for {missing}")
    if s10_triangles <= 0:
        raise ValueError("the S10 triangle count must be positive")
    rates = {arm: {s: float(rates_frame_ns[arm]) * float(triangles[s]) / float(s10_triangles) for s in sizes}
             for arm in arms if arm in rates_frame_ns}
    runs = [[s, name, p, seed] for s in sizes for name, paths in runs_by_set.items() for p in paths for seed in seeds]
    plan = {"sizes": {s: {"frames": int(frames[s])} for s in sizes}, "runs": runs, "arms": list(arms),
            "rounds": int(rounds), "fixed_s": float(fixed_s)}
    est = estimate_minutes(plan, rates)
    return {"minutes_unshrunk": round(est["minutes"], 1),
            "per_size_minutes": {k: round(v, 1) for k, v in est["per_size"].items()}, "runs": len(runs)}


# Idea 166's recorded triangle totals of the three scene sizes (also in the layouts; the flow checks the match).
TRIANGLES_RECORDED = {"S10": 2258561, "S40": 9174383, "S160": 38146919}


def triangles_for(sizes_built: Dict[str, Any], recorded: Dict[str, int] = TRIANGLES_RECORDED) -> Dict[str, int]:
    """Triangle totals per size: the recorded ones, replaced by the counts of the sizes this run built (from the layout)."""
    out = {s: int(v) for s, v in recorded.items()}
    for s, v in sizes_built.items():
        out[s] = int(v["triangles"]) if isinstance(v, dict) else int(v)
    return out


def read_rows(path_text: str) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """Meta ('# key=value') and the CSV rows of one tool file (the stats file's kernel line is not a row)."""
    meta: Dict[str, str] = {}
    body: List[str] = []
    for line in path_text.splitlines():
        if line.startswith("#"):
            if "=" in line:
                k, v = line[1:].split("=", 1)
                meta[k.strip()] = v.strip()
        elif line.strip() and not line.startswith("kernel_"):
            body.append(line)
    return meta, list(csv.DictReader(body))


def reported_rows(gated: str, arms: Sequence[str], ratio: Dict[str, Dict[str, float]], real: Dict[str, bool],
                  winners: Dict[str, Any], notes: Dict[str, str]) -> List[Dict[str, Any]]:
    """The reported arms of a run: the gated arm (ratio 1), then every other arm with its ratio against the gated arm per
    size. ratio[arm][size] is a positive number (median over the timed rounds). Blocking is decided by
    tools/runq/reported_arms.py from real_method, the ratios and the winner (null here: no winner is named)."""
    out: List[Dict[str, Any]] = []
    for arm in arms:
        if arm == gated:
            per = {s: 1.0 for s in ratio.get(gated, {})}
            if not per:
                raise ValueError(f"no sizes for the gated arm {gated}")
        else:
            per = {s: float(v) for s, v in ratio.get(arm, {}).items()}
        if not per:
            continue
        out.append({"name": arm, "ratio_vs_gated": per, "real_method": bool(real[arm]), "winner": winners.get(arm),
                    "note": notes.get(arm, "")})
    return out
