"""Idea 178: the arithmetic of the re-check. Pure functions, no file writes, no tool calls.

Every input is a number a tool wrote (nosp_x178_swap_cost's CSV files, nosp_swap_scheduler's gate1.json and
label_summary.json). This module converts units (cost units <-> ms), pools the held-out runs, puts a 95 % range on
a pooled gain and applies the owner's decision rule (configs/gate.yaml, confirmed 2026-11-24).
"""
from __future__ import annotations

import csv
import hashlib
import math
import struct
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

HELD_OUT = "R2Test"          # the perturbed held-out runs: the only runs a gain is read from
NOMINAL = "R1NominalTrain"
MAX_TREES = 5

CLOSE, OPEN, AT_REST = "CLOSE", "OPEN_STAGE_2", "AT_REST"
DECISION_CODE = {CLOSE: 0, AT_REST: 1, OPEN: 2}


# -- reading the tools' files --------------------------------------------------------------------

def read_csv(path: Path) -> List[Dict[str, str]]:
    with Path(path).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def need_columns(rows: Sequence[Mapping[str, str]], columns: Iterable[str], what: str) -> None:
    if not rows:
        raise ValueError(f"{what}: no rows")
    missing = [c for c in columns if c not in rows[0]]
    if missing:
        raise ValueError(f"{what}: columns {missing} missing; header = {list(rows[0])}")


def number(text: Any) -> float:
    """A CSV cell as a float; the tool writes 'nan' for a value it could not measure."""
    return float(text)


def median(values: Sequence[float]) -> float:
    """Linear-interpolated median, the rule nosp_swap_scheduler uses for its lambda unit."""
    return quantile(values, 0.5)


def quantile(values: Sequence[float], q: float) -> float:
    v = sorted(values)
    if not v:
        return math.nan
    pos = min(max(q, 0.0), 1.0) * (len(v) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(v) - 1)
    t = pos - lo
    return v[lo] * (1.0 - t) + v[hi] * t


# -- ray work: cost units <-> ms -------------------------------------------------------------------

def fit_ms_per_cost_unit(ray_rows: Sequence[Mapping[str, str]]) -> Dict[str, float]:
    """One number 'ms per cost unit' for a mesh, from ray_work.csv (one row per tree and segment).

    Least squares through the origin over every (tree, segment): ms = a * cost. The fit error is the larger of
    (a) the summed absolute error over the summed ms, and (b) the worst tree's error on its whole-path total.
    Over the limit (10 %) the conversion is not one number, and gains in cost units do not stand for ms."""
    need_columns(ray_rows, ("tree", "segment", "cost_units", "median_ms"), "ray_work.csv")
    cost = [number(r["cost_units"]) for r in ray_rows]
    ms = [number(r["median_ms"]) for r in ray_rows]
    sxx = sum(c * c for c in cost)
    sum_ms = sum(ms)
    if not (sxx > 0.0 and sum_ms > 0.0) or any(not math.isfinite(x) for x in cost + ms):
        raise ValueError("ray_work.csv: the cost units or the ms are not positive finite numbers")
    a = sum(c * m for c, m in zip(cost, ms)) / sxx
    mean_abs = 100.0 * sum(abs(m - a * c) for c, m in zip(cost, ms)) / sum_ms
    per_tree: Dict[str, List[float]] = {}
    for r, c, m in zip(ray_rows, cost, ms):
        t = per_tree.setdefault(r["tree"], [0.0, 0.0])
        t[0] += c
        t[1] += m
    worst_tree = max(100.0 * abs(m - a * c) / m for c, m in per_tree.values())
    return {"ms_per_cost_unit": a, "cost_units_per_ms": 1.0 / a,
            "fit_mean_abs_error_pct": mean_abs, "fit_worst_tree_error_pct": worst_tree,
            "fit_error_pct": max(mean_abs, worst_tree), "rows": float(len(ray_rows))}


def _fit_errors(ray_rows: Sequence[Mapping[str, str]], ms: Sequence[float], predicted: Sequence[float]
                ) -> Tuple[float, float]:
    """(summed absolute error over the summed ms, the worst tree's error on its whole-path total), in percent:
    the two errors of fit_ms_per_cost_unit, for any prediction."""
    mean_abs = 100.0 * sum(abs(m - p) for m, p in zip(ms, predicted)) / sum(ms)
    per_tree: Dict[str, List[float]] = {}
    for r, m, p in zip(ray_rows, ms, predicted):
        t = per_tree.setdefault(r["tree"], [0.0, 0.0])
        t[0] += m
        t[1] += p
    return mean_abs, max(100.0 * abs(m - p) / m for m, p in per_tree.values())


def fit_diagnostics(ray_rows: Sequence[Mapping[str, str]]) -> Dict[str, float]:
    """Reported beside the one-number fit, never used to convert and never part of the decision rule.

    Why: the quick run of 2026-11-25 (dragon_res4) had a one-term fit error of 13.5 % with repeats 1.2 % apart,
    so the error is the model's, not noise. These numbers say where it comes from.

    1. A second fit with a constant per frame: ms = a * cost + b * frames (least squares). Its two errors are the
       same two as the one-term fit's. On that run the error fell (13.5 -> 7.8 %) but b came out NEGATIVE: the
       misfit is not a fixed cost per ray; expensive segments cost more ms per cost unit than cheap ones.
    2. The whole-path tree against the schedulable trees: ms per cost unit of each, and the gap in percent. The
       whole-path tree is the baseline of every gain, so a gap here biases every gain read in cost units.
    3. The transfer check, on the nominal path: the free-swap schedule that cost units choose (the cheapest
       schedulable tree of every segment), its gain over the whole-path tree in cost units and the gain of the SAME
       schedule in traced ms. `cost_gain_overstates_ms_gain_pct` is how much larger the first is, in percent of
       the second; `ms_saved_converted_over_traced` is the ms the one-term rate says that schedule saves over the
       ms it saves. 1.0 means cost units stand for ms where it matters (differences between trees)."""
    need_columns(ray_rows, ("tree", "role", "segment", "frames", "cost_units", "median_ms"), "ray_work.csv")
    cost = [number(r["cost_units"]) for r in ray_rows]
    ms = [number(r["median_ms"]) for r in ray_rows]
    frames = [number(r["frames"]) for r in ray_rows]
    out: Dict[str, float] = {}

    # 1. cost + a constant per frame (2 x 2 normal equations; a flat cost column has no second term to find)
    scc = sum(c * c for c in cost)
    scf = sum(c * f for c, f in zip(cost, frames))
    sff = sum(f * f for f in frames)
    scm = sum(c * m for c, m in zip(cost, ms))
    sfm = sum(f * m for f, m in zip(frames, ms))
    det = scc * sff - scf * scf
    if scc > 0.0 and sff > 0.0 and det > 1e-9 * scc * sff:
        a = (scm * sff - sfm * scf) / det
        b = (sfm * scc - scm * scf) / det
        mean_abs, worst = _fit_errors(ray_rows, ms, [a * c + b * f for c, f in zip(cost, frames)])
        out.update(affine_ms_per_cost_unit=a, affine_ms_per_frame=b,
                   affine_constant_share_of_ms_pct=100.0 * b * sum(frames) / sum(ms),
                   affine_fit_mean_abs_error_pct=mean_abs, affine_fit_worst_tree_error_pct=worst,
                   affine_fit_error_pct=max(mean_abs, worst))
    else:
        out.update(affine_ms_per_cost_unit=math.nan, affine_ms_per_frame=math.nan,
                   affine_constant_share_of_ms_pct=math.nan, affine_fit_mean_abs_error_pct=math.nan,
                   affine_fit_worst_tree_error_pct=math.nan, affine_fit_error_pct=math.nan)

    # 2. the whole-path tree against the schedulable trees
    sums = {"whole_path": [0.0, 0.0], "schedulable": [0.0, 0.0]}
    for r, c, m in zip(ray_rows, cost, ms):
        s = sums["whole_path" if r["role"] == "whole_path" else "schedulable"]
        s[0] += c
        s[1] += m
    (wc, wm), (sc, sm) = sums["whole_path"], sums["schedulable"]
    if wc > 0.0 and sc > 0.0 and sm > 0.0:
        out.update(whole_path_ms_per_cost_unit=wm / wc, schedulable_ms_per_cost_unit=sm / sc,
                   whole_path_rate_gap_pct=100.0 * ((wm / wc) / (sm / sc) - 1.0))

    # 3. does a gain in cost units stand for the same gain in ms?
    whole: Dict[str, Tuple[float, float]] = {}
    pick: Dict[str, Tuple[float, float]] = {}
    for r, c, m in zip(ray_rows, cost, ms):
        if r["role"] == "whole_path":
            whole[r["segment"]] = (c, m)
        elif r["segment"] not in pick or c < pick[r["segment"]][0]:
            pick[r["segment"]] = (c, m)
    if whole and set(whole) == set(pick):
        whole_cost, whole_ms = (sum(v[i] for v in whole.values()) for i in (0, 1))
        pick_cost, pick_ms = (sum(v[i] for v in pick.values()) for i in (0, 1))
        cost_gain = 100.0 * (1.0 - pick_cost / whole_cost)
        ms_gain = 100.0 * (1.0 - pick_ms / whole_ms)
        one_term = scm / scc
        saved_ms = whole_ms - pick_ms
        out.update(nominal_free_gain_cost_units_pct=cost_gain, nominal_free_gain_traced_ms_pct=ms_gain,
                   cost_gain_overstates_ms_gain_pct=(100.0 * (cost_gain / ms_gain - 1.0) if ms_gain > 0.0 else math.nan),
                   ms_saved_converted_over_traced=(one_term * (whole_cost - pick_cost) / saved_ms
                                                   if saved_ms > 0.0 else math.nan))
    return out


def repeat_spread_pct(rep_rows: Sequence[Mapping[str, str]]) -> float:
    """How much the repeats of the whole-path trace disagree: per tree, (90th - 10th percentile) / median of
    the path total, in percent; the worst tree counts. Over the limit the machine was not quiet."""
    need_columns(rep_rows, ("tree", "rep", "total_ms"), "ray_work_reps.csv")
    per_tree: Dict[str, List[float]] = {}
    for r in rep_rows:
        per_tree.setdefault(r["tree"], []).append(number(r["total_ms"]))
    worst = 0.0
    for totals in per_tree.values():
        mid = median(totals)
        if not mid > 0.0:
            raise ValueError("ray_work_reps.csv: a path total is not positive")
        worst = max(worst, 100.0 * (quantile(totals, 0.9) - quantile(totals, 0.1)) / mid)
    return worst


def traced_free_swap_bound_pct(ray_rows: Sequence[Mapping[str, str]]) -> float:
    """Upper limit in traced ms on the nominal path: the best schedulable tree of every segment (free, instant
    swaps) against the whole-path tree. A direct ms number, independent of the cost-unit conversion."""
    need_columns(ray_rows, ("tree", "role", "segment", "median_ms"), "ray_work.csv")
    best: Dict[str, float] = {}
    whole: Dict[str, float] = {}
    for r in ray_rows:
        ms = number(r["median_ms"])
        if r["role"] == "whole_path":
            whole[r["segment"]] = ms
        else:
            best[r["segment"]] = min(ms, best.get(r["segment"], math.inf))
    if not whole or set(whole) != set(best):
        raise ValueError("ray_work.csv: the whole-path tree and the schedulable trees cover different segments")
    return 100.0 * (1.0 - sum(best.values()) / sum(whole.values()))


def lambda_multiplier(cost_units_per_ms: float, lambda_unit_cost_per_ms: float) -> float:
    """The value for `nosp_swap_scheduler label --lambda`. The tool prices one ms of load at
    multiplier x lambda_unit cost units (lambda_unit from its label_summary.json); the measured price of one ms
    is the cost units the machine traces in one ms."""
    if not (cost_units_per_ms > 0.0 and lambda_unit_cost_per_ms > 0.0):
        raise ValueError("the measured rate and the tool's lambda unit must both be positive")
    return cost_units_per_ms / lambda_unit_cost_per_ms


def load_medians(load_rows: Sequence[Mapping[str, str]]) -> List[float]:
    """median_ms per tree (tree order) of a load_times CSV."""
    need_columns(load_rows, ("tree", "role", "median_ms"), "load times")
    rows = sorted(load_rows, key=lambda r: int(r["tree"]))
    if [int(r["tree"]) for r in rows] != list(range(len(rows))):
        raise ValueError("load times: the trees are not 0..K, each once")
    return [number(r["median_ms"]) for r in rows]


# -- the oracle's per-run numbers (nosp_x178_swap_cost dump) ----------------------------------------

DUMP_COLUMNS = ("dataset", "lambda", "regime", "seed", "oracle_J", "best_single_J", "whole_path_J",
                "oracle_ray_cost", "oracle_swaps", "oracle_swap_load_ms")


def held_out(dump_rows: Sequence[Mapping[str, str]], dataset: str) -> List[Dict[str, float]]:
    """The held-out runs of one dataset as numbers. Seeds must be distinct."""
    need_columns(dump_rows, DUMP_COLUMNS, "dump")
    out = []
    for r in dump_rows:
        if r["dataset"] != dataset or r["regime"] != HELD_OUT:
            continue
        row = {"seed": float(r["seed"]), "lambda": number(r["lambda"]), "oracle": number(r["oracle_J"]),
               "best_single": number(r["best_single_J"]), "whole": number(r["whole_path_J"]),
               "ray": number(r["oracle_ray_cost"]), "swaps": number(r["oracle_swaps"]),
               "swap_ms": number(r["oracle_swap_load_ms"])}
        for j in range(MAX_TREES):
            row[f"to_{j}"] = number(r.get(f"swaps_to_{j}", 0) or 0)
        row["frames"] = number(r.get("frames") or "nan")   # reported only (the cost breakdown's per-frame column)
        out.append(row)
    if len({r["seed"] for r in out}) != len(out):
        raise ValueError(f"dump: repeated held-out seeds in {dataset}")
    return out


# -- fairness check: the whole-path tree as one more candidate (reported only) ---------------------
#
# The tool's bucket holds K schedulable trees and, as entry K, the whole-path tree, which is "never scheduled"
# (include/nosp/spatial/SwapBucket.hpp). So the oracle picks among the K trees only and its schedule can cost MORE
# than the whole-path tree. The label dataset keeps every tree's cost on every segment of every run, the whole-path
# tree included (row K), so the limit with that tree allowed is plain arithmetic on the same numbers.

REGIME_NAMES = ("R1NominalTrain", "R1HalfFrameTest", "R2Train", "R2Val", "R2Test")
_PROVENANCE_BYTES = 144


def read_segment_costs(path: Path) -> List[Dict[str, Any]]:
    """Per run of a `.nospsws` label dataset (layout: include/nosp/spatial/SwapDataset.hpp, version 1): the regime,
    the seed and the (K + 1) x N cost of every tree on every segment; the last row is the whole-path tree."""
    blob = Path(path).read_bytes()
    if blob[:8] != b"NOSPSWS\0":
        raise ValueError(f"{path}: not a .nospsws dataset")
    version, _layout, k, n, h, f_in, run_count, _ = struct.unpack_from("<8I", blob, 8)
    if version != 1:
        raise ValueError(f"{path}: dataset version {version}, this reader knows version 1")
    at = 40 + 8 * (2 + k) + _PROVENANCE_BYTES
    row_bytes = n * k * (4 * f_in + 4 + 4 * (h + 1) * k)
    runs: List[Dict[str, Any]] = []
    for _ in range(run_count):
        regime, seed, frames, _ = struct.unpack_from("<4I", blob, at)
        if regime >= len(REGIME_NAMES):
            raise ValueError(f"{path}: unknown regime {regime}")
        at += 16 + 5 * 8 + 4 * 4 + 4 * n
        flat = struct.unpack_from(f"<{(k + 1) * n}d", blob, at)
        at += 8 * (k + 1) * n + 8 * (k + 1) * frames + row_bytes
        runs.append({"regime": REGIME_NAMES[regime], "seed": int(seed),
                     "costs": [list(flat[j * n:(j + 1) * n]) for j in range(k + 1)]})
    if at + 4 != len(blob):
        raise ValueError(f"{path}: the runs end at byte {at}, the file has {len(blob)} (4 are the checksum)")
    return runs


def whole_as_candidate(runs: Sequence[Mapping[str, Any]], regime: str = HELD_OUT) -> Dict[str, float]:
    """The most a free swap can gain against the whole-path tree, pooled over one regime's runs, (a) among the
    schedulable trees alone and (b) with the whole-path tree allowed as one more candidate. Both take the cheapest
    tree of every segment (no load frames, no staging slot), so each is an upper limit of the oracle's gain on its
    own set of trees; (b) can never be negative. Also: the share of the segments on which the whole-path tree is
    the cheapest of all (ties go to the whole-path tree: a swap that gains nothing is no swap)."""
    picked = [r for r in runs if r["regime"] == regime]
    whole = alone = with_whole = 0.0
    segments = whole_wins = 0
    for r in picked:
        *trees, base = r["costs"]
        if not trees or any(len(row) != len(base) for row in trees):
            raise ValueError("segment costs: every tree needs one cost per segment, and one schedulable tree")
        for s, w in enumerate(base):
            best = min(row[s] for row in trees)
            whole += w
            alone += best
            with_whole += min(best, w)
            segments += 1
            whole_wins += 1 if w <= best else 0
    if not picked or not whole > 0.0:
        return {"runs": float(len(picked)), "schedulable_only_limit_pct": math.nan,
                "with_whole_path_limit_pct": math.nan, "whole_path_cheapest_segments_pct": math.nan}
    return {"runs": float(len(picked)),
            "schedulable_only_limit_pct": 100.0 * (1.0 - alone / whole),
            "with_whole_path_limit_pct": 100.0 * (1.0 - with_whole / whole),
            "whole_path_cheapest_segments_pct": 100.0 * whole_wins / segments}


def pooled_gain_pct(runs: Sequence[Mapping[str, float]], baseline: str) -> float:
    """100 x (1 - sum of the oracle's cost / sum of the baseline's cost): the tool's own pooled gain."""
    den = sum(r[baseline] for r in runs)
    if not runs or not den > 0.0:
        return math.nan
    return 100.0 * (1.0 - sum(r["oracle"] for r in runs) / den)


def draw_index(seed: int, draw: int, slot: int, n: int) -> int:
    """Which held-out run fills `slot` of resample `draw`: a fixed function of the seed (sha256), so the same
    runs are drawn again on every machine and for both baselines."""
    raw = hashlib.sha256(f"{seed}:{draw}:{slot}".encode("ascii")).digest()
    return int.from_bytes(raw[:8], "big") % n


def bootstrap_low_high(runs: Sequence[Mapping[str, float]], baseline: str, *, resamples: int, seed: int
                       ) -> Tuple[float, float]:
    """95 % range of the pooled gain: the held-out runs are drawn again with replacement `resamples` times;
    the 2.5th and 97.5th percentiles of the pooled gain are the ends. The draws are a fixed function of the seed."""
    n = len(runs)
    if n < 2:
        return math.nan, math.nan
    oracle = [r["oracle"] for r in runs]
    base = [r[baseline] for r in runs]
    gains = []
    for draw in range(resamples):
        num = den = 0.0
        for slot in range(n):
            i = draw_index(seed, draw, slot, n)
            num += oracle[i]
            den += base[i]
        gains.append(100.0 * (1.0 - num / den))
    return quantile(gains, 0.025), quantile(gains, 0.975)


def swap_ms_with(runs: Sequence[Mapping[str, float]], per_tree_ms: Sequence[float]) -> float:
    """Total swap ms of the same schedules if a swap to tree j cost per_tree_ms[j] (cold, or warm + GPU upload)."""
    return sum(r[f"to_{j}"] * per_tree_ms[j] for r in runs for j in range(min(MAX_TREES, len(per_tree_ms))))


def cell_row(unit: str, *, free_runs: Sequence[Mapping[str, float]],
             measured_runs: Optional[Sequence[Mapping[str, float]]], cost_units_per_ms: float,
             resamples: int, seed: int) -> Dict[str, Any]:
    """One cell's line of the decision table.

    free_* : lambda 0, the upper limit. measured_* : swaps priced at the measured cost (None when the cell's
    free-swap gain is under the close line: a priced gain can only be smaller, so it is not run).
    The 95 % range's low end is the lower of the two baselines' low ends. The ms saved are counted against the
    cheaper of the two baselines, per path (mean over the held-out runs)."""
    row: Dict[str, Any] = {"unit": unit, "held_out_runs": len(free_runs)}
    row["free_gain_vs_whole_pct"] = pooled_gain_pct(free_runs, "whole")
    row["free_gain_vs_best_single_pct"] = pooled_gain_pct(free_runs, "best_single")
    row["free_swaps_per_path"] = (sum(r["swaps"] for r in free_runs) / len(free_runs)) if free_runs else math.nan
    row["measured_run"] = measured_runs is not None
    if measured_runs is None:
        return row
    if len(measured_runs) != len(free_runs):
        raise ValueError(f"{unit}: the free and the priced datasets hold different held-out runs")
    n = len(measured_runs)
    row["measured_gain_vs_whole_pct"] = pooled_gain_pct(measured_runs, "whole")
    row["measured_gain_vs_best_single_pct"] = pooled_gain_pct(measured_runs, "best_single")
    lo_w, hi_w = bootstrap_low_high(measured_runs, "whole", resamples=resamples, seed=seed)
    lo_b, hi_b = bootstrap_low_high(measured_runs, "best_single", resamples=resamples, seed=seed)
    row["measured_gain_vs_whole_low95_pct"], row["measured_gain_vs_whole_high95_pct"] = lo_w, hi_w
    row["measured_gain_vs_best_single_low95_pct"], row["measured_gain_vs_best_single_high95_pct"] = lo_b, hi_b
    row["measured_gain_low95_pct"] = min(lo_w, lo_b)
    baseline_cost = min(sum(r["whole"] for r in measured_runs), sum(r["best_single"] for r in measured_runs))
    saved_cost = baseline_cost - sum(r["ray"] for r in measured_runs)
    row["ms_saved_per_path"] = saved_cost / cost_units_per_ms / n
    row["swap_ms_per_path"] = sum(r["swap_ms"] for r in measured_runs) / n
    row["ms_saved_minus_swap_ms"] = row["ms_saved_per_path"] - row["swap_ms_per_path"]
    row["measured_swaps_per_path"] = sum(r["swaps"] for r in measured_runs) / n
    return row


# -- cost breakdown: where the ms go (reported only, never part of the rule) -------------------------

def _mean(values: Sequence[float]) -> float:
    return sum(values) / len(values) if values else math.nan


def _zero_if_missing(v: float) -> float:
    """A part that was not measured (nan) adds nothing to a total; its own column still says 'not measured'."""
    return v if math.isfinite(v) else 0.0


def priced_gain_pct(runs: Sequence[Mapping[str, float]], per_tree_ms: Sequence[float], cost_units_per_ms: float,
                    baseline: str) -> float:
    """Pooled gain of the SAME schedules when a swap to tree j costs per_tree_ms[j] on the frame, priced like the
    oracle prices it (one ms of swap = the cost units the machine traces in one ms). With the warm loads of the
    priced dataset this is the measured gain again; with zeros it is the schedule's ray-work gain alone."""
    den = sum(r[baseline] for r in runs)
    if not runs or not den > 0.0:
        return math.nan
    cost = sum(r["ray"] for r in runs) + cost_units_per_ms * swap_ms_with(runs, per_tree_ms)
    return 100.0 * (1.0 - cost / den)


def cost_breakdown(*, free_runs: Sequence[Mapping[str, float]],
                   measured_runs: Optional[Sequence[Mapping[str, float]]], cost_units_per_ms: float,
                   segments: int, warm_ms: Sequence[float], cold_ms: Sequence[float], gpu_ms: Sequence[float]
                   ) -> Dict[str, Any]:
    """One cell's cost table: ms per path (mean over the held-out runs), per segment and per frame.

    Ray work is the dump's cost units over the mesh's one rate (converted ms, not traced ms). A swap is the
    measured median per tree (warm load, cold load, GPU upload; tree order, schedulable trees) times the swaps of
    the schedule in use: the oracle at the measured swap cost when it was run, else the oracle at free swaps.
    The shares are of 'ray work + warm load + GPU upload', the path with every swap paid on the frame.
    The most a free, perfectly predicted swap can save is the cheaper baseline's ray work minus the free-swap
    oracle's ray work (negative = no schedule of these trees beats that baseline, even at no swap cost)."""
    if not free_runs or not cost_units_per_ms > 0.0 or segments < 1:
        raise ValueError("cost breakdown: needs held-out runs, a positive rate and at least one segment")
    runs = measured_runs if measured_runs is not None else free_runs
    n = len(runs)
    ms = lambda key, rs: _mean([r[key] for r in rs]) / cost_units_per_ms  # noqa: E731
    out: Dict[str, Any] = {"schedule": "priced" if measured_runs is not None else "free",
                           "segments": int(segments), "held_out_runs": n,
                           "frames_per_path": _mean([r.get("frames", math.nan) for r in runs])}
    out["ray_ms_whole_path_tree"] = ms("whole", free_runs)
    out["ray_ms_best_single_tree"] = ms("best_single", free_runs)
    out["ray_ms_free_schedule"] = ms("ray", free_runs)
    out["ray_ms_priced_schedule"] = ms("ray", measured_runs) if measured_runs is not None else math.nan
    ray = out["ray_ms"] = ms("ray", runs)
    out["swaps_per_path"] = _mean([r["swaps"] for r in runs])
    warm = out["load_warm_ms"] = swap_ms_with(runs, warm_ms) / n
    out["load_cold_ms"] = swap_ms_with(runs, cold_ms) / n
    gpu = out["gpu_upload_ms"] = swap_ms_with(runs, gpu_ms) / n
    swap = _zero_if_missing(warm) + _zero_if_missing(gpu)
    total = out["total_ms"] = ray + swap
    out["swap_ms"] = swap
    out["ray_share_pct"] = 100.0 * ray / total
    out["load_share_pct"] = 100.0 * _zero_if_missing(warm) / total
    out["gpu_upload_share_pct"] = 100.0 * _zero_if_missing(gpu) / total
    out["swap_share_pct"] = 100.0 * swap / total
    out["ray_ms_per_segment"] = ray / segments
    out["swap_ms_per_segment"] = swap / segments
    frames = out["frames_per_path"]
    out["ray_ms_per_frame"] = ray / frames if math.isfinite(frames) and frames > 0.0 else math.nan
    out["ms_per_swap"] = swap / out["swaps_per_path"] if out["swaps_per_path"] > 0.0 else math.nan
    whole, single = out["ray_ms_whole_path_tree"], out["ray_ms_best_single_tree"]
    out["baseline"] = "whole_path_tree" if whole <= single else "best_single_tree"
    base = out["baseline_ray_ms"] = min(whole, single)
    out["free_swap_saving_ms"] = base - out["ray_ms_free_schedule"]
    out["free_swap_saving_pct"] = 100.0 * out["free_swap_saving_ms"] / base if base > 0.0 else math.nan
    out["free_swap_saving_vs_whole_ms"] = whole - out["ray_ms_free_schedule"]
    out["free_swap_saving_vs_best_single_ms"] = single - out["ray_ms_free_schedule"]
    out["largest_cost"] = max((("ray traversal", ray), ("tree load", _zero_if_missing(warm)),
                               ("GPU upload", _zero_if_missing(gpu))), key=lambda kv: kv[1])[0]
    return out


def background_projection(*, free_runs: Sequence[Mapping[str, float]],
                          measured_runs: Optional[Sequence[Mapping[str, float]]], cost_units_per_ms: float,
                          warm_ms: Sequence[float], gpu_ms: Sequence[float]) -> Dict[str, Any]:
    """A PROJECTION from measured parts, not a measurement: the gain if the next tree were loaded on a background
    thread ahead of time, so only the activation is paid on the frame.

    Per baseline ('whole', 'best_single'), four cases, in % of the baseline's pooled cost:
      load_on_frame            the measured case: the warm load is paid on the frame (nan when not run)
      load_and_upload_on_frame the same schedules with warm load + GPU upload on the frame (a GPU traversal today)
      upload_on_frame          load in the background, the GPU upload stays on the frame. The schedules at hand
                               (free and priced) are re-priced with the upload alone and the better one is taken:
                               a LOW estimate, the oracle solved at that price could only do as well or better
      activation_free          everything prepared ahead, the activation (a pointer swap, a buffer bind) costs
                               nothing: this is the free-swap oracle, so it is also the upper limit of every case
    Not in the projection: a wrong prediction, a load that is not ready in time, the background thread's own
    CPU time and the memory of a second tree. The activation itself was not timed; it is taken as 0 ms."""
    schedules = [("free", free_runs)] + ([("priced", measured_runs)] if measured_runs is not None else [])
    n = len(free_runs)
    zeros = [0.0] * MAX_TREES
    both = [w + g for w, g in zip(warm_ms, gpu_ms)]
    out: Dict[str, Any] = {"projection": True, "activation_ms_assumed": 0.0}
    for baseline in ("whole", "best_single"):
        best = max(schedules, key=lambda kv: priced_gain_pct(kv[1], gpu_ms, cost_units_per_ms, baseline))
        out[baseline] = {
            "load_on_frame_pct": (priced_gain_pct(measured_runs, warm_ms, cost_units_per_ms, baseline)
                                  if measured_runs is not None else math.nan),
            "load_and_upload_on_frame_pct": (priced_gain_pct(measured_runs, both, cost_units_per_ms, baseline)
                                             if measured_runs is not None else math.nan),
            "upload_on_frame_pct": priced_gain_pct(best[1], gpu_ms, cost_units_per_ms, baseline),
            "upload_on_frame_schedule": best[0],
            "activation_free_pct": priced_gain_pct(free_runs, zeros, cost_units_per_ms, baseline)}
    out["on_frame_swap_ms"] = {
        "load_on_frame": swap_ms_with(measured_runs, warm_ms) / n if measured_runs is not None else math.nan,
        "load_and_upload_on_frame": swap_ms_with(measured_runs, both) / n if measured_runs is not None else math.nan,
        "upload_on_frame": swap_ms_with(dict(schedules)[out["whole"]["upload_on_frame_schedule"]], gpu_ms) / n,
        "activation_free": 0.0}
    out["background_load_ms"] = swap_ms_with(free_runs, warm_ms) / n   # moved off the frame, still spent
    return out


def traced_breakdown(ray_rows: Sequence[Mapping[str, str]], *, box_weight: float = math.nan,
                     tri_weight: float = math.nan) -> Dict[str, Any]:
    """The whole-path tree on the nominal path in TRACED ms (ray_work.csv): per path, per segment, per frame, the
    slowest segment, and the best schedulable tree of every segment beside it.

    With the tool's box_tests / tri_tests columns (records made before 2026-11-25 do not have them) and the cost
    weights from measure.json: the two counts, the share of the cost units that box tests make, and an ESTIMATE
    of the ms each kind takes from a two-term least-squares fit over every tree and segment
    (ms = a * box tests + b * triangle tests). The estimate is nan when the fit gives a negative term."""
    need_columns(ray_rows, ("tree", "role", "segment", "frames", "cost_units", "median_ms"), "ray_work.csv")
    whole = [r for r in ray_rows if r["role"] == "whole_path"]
    if not whole:
        raise ValueError("ray_work.csv: no whole-path tree")
    seg_ms = [number(r["median_ms"]) for r in whole]
    total = sum(seg_ms)
    frames = sum(number(r["frames"]) for r in whole)
    slowest = max(range(len(whole)), key=lambda i: seg_ms[i])
    best: Dict[str, float] = {}
    for r in ray_rows:
        if r["role"] != "whole_path":
            best[r["segment"]] = min(number(r["median_ms"]), best.get(r["segment"], math.inf))
    out: Dict[str, Any] = {
        "segments": len(whole), "frames": frames, "whole_path_tree_ms": total,
        "ms_per_segment": total / len(whole), "ms_per_frame": total / frames if frames > 0.0 else math.nan,
        "slowest_segment": int(whole[slowest]["segment"]), "slowest_segment_ms": seg_ms[slowest],
        "slowest_segment_share_pct": 100.0 * seg_ms[slowest] / total if total > 0.0 else math.nan,
        "best_tree_per_segment_ms": sum(best.values()) if best else math.nan,
        "counts_recorded": "box_tests" in ray_rows[0] and "tri_tests" in ray_rows[0]}
    if not out["counts_recorded"]:
        return out
    box = [number(r["box_tests"]) for r in ray_rows]
    tri = [number(r["tri_tests"]) for r in ray_rows]
    ms = [number(r["median_ms"]) for r in ray_rows]
    wbox = sum(number(r["box_tests"]) for r in whole)
    wtri = sum(number(r["tri_tests"]) for r in whole)
    out.update(box_tests=wbox, tri_tests=wtri)
    if math.isfinite(box_weight) and math.isfinite(tri_weight):
        for r, b, t in zip(ray_rows, box, tri):
            cost = number(r["cost_units"])
            if abs(box_weight * b + tri_weight * t - cost) > 1e-6 * max(cost, 1.0):
                raise ValueError("ray_work.csv: the box and triangle tests do not add up to the cost units")
        units = box_weight * wbox + tri_weight * wtri
        out["box_share_of_cost_units_pct"] = 100.0 * box_weight * wbox / units if units > 0.0 else math.nan
    sbb = sum(b * b for b in box)
    sbt = sum(b * t for b, t in zip(box, tri))
    stt = sum(t * t for t in tri)
    sbm = sum(b * m for b, m in zip(box, ms))
    stm = sum(t * m for t, m in zip(tri, ms))
    det = sbb * stt - sbt * sbt
    a = b2 = math.nan
    if sbb > 0.0 and stt > 0.0 and det > 1e-9 * sbb * stt:
        a = (sbm * stt - stm * sbt) / det
        b2 = (stm * sbb - sbm * sbt) / det
    if math.isfinite(a) and a > 0.0 and b2 > 0.0:
        est_box, est_tri = a * wbox, b2 * wtri
        out.update(ns_per_box_test=1e6 * a, ns_per_tri_test=1e6 * b2,
                   box_ms_estimate=est_box, tri_ms_estimate=est_tri,
                   box_share_of_ms_estimate_pct=100.0 * est_box / (est_box + est_tri),
                   two_term_fit_error_pct=_fit_errors(ray_rows, ms, [a * b + b2 * t for b, t in zip(box, tri)])[0])
    else:
        out.update(ns_per_box_test=math.nan, ns_per_tri_test=math.nan, box_ms_estimate=math.nan,
                   tri_ms_estimate=math.nan, box_share_of_ms_estimate_pct=math.nan, two_term_fit_error_pct=math.nan)
    return out


def cost_sentence(breakdowns: Mapping[str, Mapping[str, Any]]) -> str:
    """The one plain sentence under the cost table: the largest cost and the largest possible saving, over the
    cells of the table (`breakdowns`: cell id -> cost_breakdown)."""
    if not breakdowns:
        return "No cell was measured, so there is no cost to break down."
    top_cell, top = max(breakdowns.items(), key=lambda kv: kv[1]["ray_share_pct"])
    low = min(b["ray_share_pct"] for b in breakdowns.values())
    swap_cell, swap = max(breakdowns.items(), key=lambda kv: kv[1]["swap_share_pct"])
    if low >= 50.0:
        span = f"{low:.1f} %" if len(breakdowns) == 1 else f"{low:.1f} to {top['ray_share_pct']:.1f} %"
        first = (f"The largest cost is ray traversal: {span} of a path's ms (swapping, with the load and the GPU "
                 f"upload paid on the frame, is at most {swap['swap_share_pct']:.1f} %, {swap['swap_ms']:.2f} ms "
                 f"per path, on {swap_cell})")
    else:
        first = (f"The largest cost is swapping on {swap_cell}: {swap['swap_share_pct']:.1f} % of the path's ms "
                 f"({swap['swap_ms']:.2f} ms per path) against {swap['ray_share_pct']:.1f} % for ray traversal")
    cell, best = max(breakdowns.items(), key=lambda kv: kv[1]["free_swap_saving_pct"])
    base = "the whole-path tree" if best["baseline"] == "whole_path_tree" else "the best single tree"
    if best["free_swap_saving_ms"] > 0.0:
        second = (f"the most a free, perfectly predicted swap could save is {best['free_swap_saving_ms']:.2f} ms per "
                  f"path ({best['free_swap_saving_pct']:.1f} % of {base}'s ray work), on {cell}")
    else:
        second = (f"a free, perfectly predicted swap could save nothing: even at no swap cost the best schedule "
                  f"traces {-best['free_swap_saving_ms']:.2f} ms more per path ({-best['free_swap_saving_pct']:.1f} %) "
                  f"than {base}, on {cell}, the best cell")
    return f"{first}; {second}."


# -- the owner's rule ----------------------------------------------------------------------------

def opens(row: Mapping[str, Any], rule: Mapping[str, float]) -> bool:
    """Does this cell open stage 2? Every part of the rule must hold on the same cell."""
    def at_least(key: str, limit: float) -> bool:
        v = row.get(key)
        return isinstance(v, (int, float)) and not math.isnan(v) and v >= limit
    saved = row.get("ms_saved_minus_swap_ms")
    return (at_least("measured_gain_vs_whole_pct", rule["open_gain_at_least_pct"])
            and at_least("measured_gain_vs_best_single_pct", rule["open_gain_at_least_pct"])
            and at_least("measured_gain_low95_pct", rule["open_low95_at_least_pct"])
            and isinstance(saved, (int, float)) and not math.isnan(saved) and saved > 0.0)


def apply_rule(rows: Sequence[Mapping[str, Any]], rule: Mapping[str, float], *, rest_reasons: Sequence[str] = ()
           ) -> Dict[str, Any]:
    """CLOSE / OPEN_STAGE_2 / AT_REST over the main-mesh cells (the bunny control is never in `rows`).

    CLOSE: the free-swap gain over the whole-path tree is under the close line on every cell.
    OPEN_STAGE_2: some cell passes `opens`. Anything else is AT_REST and goes back to the owner.
    A missing or non-finite free-swap gain never closes. `rest_reasons` are facts that keep the rule from
    deciding alone (measured on the fallback mesh, not dragon_res1; cost units that do not stand for ms): with
    any of them the result is AT_REST, and the reason says what the rule alone would have said."""
    if not rows:
        return {"decision": AT_REST, "reason": "no cell was measured", "opening_cells": [], "open_cells": 0}
    free = [r.get("free_gain_vs_whole_pct") for r in rows]
    finite = all(isinstance(v, (int, float)) and math.isfinite(v) for v in free)
    opening = [str(r["unit"]) for r in rows if opens(r, rule)]
    close = finite and all(v < rule["close_free_gain_below_pct"] for v in free)
    top = max((v for v in free if isinstance(v, (int, float)) and math.isfinite(v)), default=math.nan)
    if rest_reasons:
        would = OPEN if opening else (CLOSE if close else AT_REST)
        return {"decision": AT_REST, "opening_cells": opening, "open_cells": len(opening),
                "reason": "; ".join(rest_reasons) + f" (the rule alone would say {would}); the owner decides"}
    if opening:
        return {"decision": OPEN, "opening_cells": opening, "open_cells": len(opening),
                "reason": f"{len(opening)} cell(s) pass every part of the open rule: {', '.join(opening)}"}
    if close:
        return {"decision": CLOSE, "opening_cells": [], "open_cells": 0,
                "reason": f"the free-swap gain is under {rule['close_free_gain_below_pct']:g} % on all "
                          f"{len(rows)} cells (largest {top:.2f} %)"}
    return {"decision": AT_REST, "opening_cells": [], "open_cells": 0,
            "reason": f"between the lines: the largest free-swap gain is {top:.2f} % and no cell passes the open "
                      f"rule; the owner decides"}


def control_matches(measured_pct: float, recorded_pct: float, tolerance_pp: float) -> bool:
    """The bunny control against idea 26's record, in percentage points."""
    return math.isfinite(measured_pct) and abs(measured_pct - recorded_pct) <= tolerance_pp


# -- which cells the sweeps add ------------------------------------------------------------------

def sweep_cells(free_gain_by_path: Mapping[str, float], *, base_segments: int, base_alpha: float,
                sweep_segments: Sequence[int], sweep_alpha: Sequence[float], anchor_path: str,
                early_close_below_pct: float) -> List[Tuple[str, int, float]]:
    """(path, segments, alpha) of the sweep cells, from the five base cells' free-swap gains.

    Under the early line everywhere: one cell only, the anchor path at the largest segment count.
    Otherwise: every sweep segment count on the anchor path and on the best path, and every sweep alpha on the
    best path. The best path is the largest free-swap gain (first in the given order on a tie)."""
    if not free_gain_by_path:
        return []
    if all(math.isfinite(g) and g < early_close_below_pct for g in free_gain_by_path.values()):
        return [(anchor_path, max(sweep_segments), base_alpha)] if sweep_segments else []
    best = max(free_gain_by_path, key=lambda p: (free_gain_by_path[p] if math.isfinite(free_gain_by_path[p])
                                                 else -math.inf))
    cells: List[Tuple[str, int, float]] = []
    for path in (anchor_path, best):
        for n in sweep_segments:
            cell = (path, int(n), base_alpha)
            if int(n) != base_segments and cell not in cells:
                cells.append(cell)
    for a in sweep_alpha:
        cell = (best, base_segments, float(a))
        if float(a) != base_alpha and cell not in cells:
            cells.append(cell)
    return cells
