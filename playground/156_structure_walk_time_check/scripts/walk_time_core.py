"""
Idea 156 - structure walk time check: the pure rules (no binaries, no timing here).

The tool nosp_x156_walk_time writes, per view and structure, the counted operations (node tests, triangle tests,
composite = Ct x node tests + Ci x triangle tests) beside the measured nanoseconds per ray of the same walk. This
module reads those files and answers: does "fewer counted operations" mean "less time"?

    read_walk        the tool's walk_views.csv + walk_raw.csv + walk_meta.json -> WalkTable
    choose_views     which poses are timed: the held-out views of the two repository folds, evenly thinned
    aa_control       the A/A copy against its reference: the timing noise of this run
    score_unit       correlation, agreement of the counted-best and the fastest structure, the time lost by
                     trusting the counts, and the per-view headroom by measured time (split-half, so noise is
                     not read as headroom)
    estimate_seconds the quick run's seconds scaled to the full run
"""
from __future__ import annotations

import csv
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

AA_NAME = "aa-copy"
# The repository's two fold definitions (idea 46's selector_core.split_views, tools/training/dataset_preprocessor.py).
INTERLEAVE_MODULUS = 5
CAP_MIN_DIRECTION_Y = 0.7
SPLITS = ("interleaved", "cap_holdout")


# -- poses and the views to time -----------------------------------------------------------------

def read_pose_directions(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(view ids, unit directions target -> camera) from a `nosp_datagen --dump-poses` CSV."""
    ids: List[int] = []
    dirs: List[List[float]] = []
    with open(path, newline="", encoding="utf-8") as f:
        rows = [ln for ln in f if ln.strip() and not ln.startswith("#")]
    for r in csv.DictReader(rows):
        ids.append(int(r["index"]))
        dirs.append([float(r["px"]) - float(r["tx"]), float(r["py"]) - float(r["ty"]), float(r["pz"]) - float(r["tz"])])
    d = np.asarray(dirs, np.float64).reshape(-1, 3)
    norm = np.linalg.norm(d, axis=1, keepdims=True)
    if len(d) == 0 or np.any(norm <= 0):
        raise ValueError(f"{path}: no pose, or a pose whose camera sits on its target")
    return np.asarray(ids, np.int64), d / norm


def heldout_rows(view_ids: np.ndarray, directions: np.ndarray, split: str) -> np.ndarray:
    """Rows held out by `split`: interleaved = every 5th view id, cap_holdout = direction y > 0.7."""
    if split == "interleaved":
        mask = view_ids % INTERLEAVE_MODULUS == 0
    elif split == "cap_holdout":
        mask = directions[:, 1] > CAP_MIN_DIRECTION_Y
    else:
        raise ValueError(f"unknown split {split!r}")
    return np.nonzero(mask)[0]


def thin(rows: np.ndarray, limit: int) -> np.ndarray:
    """At most `limit` of `rows`, evenly spaced, first and last kept. limit <= 0 keeps all."""
    rows = np.asarray(rows, np.int64)
    if limit <= 0 or len(rows) <= limit:
        return rows
    pick = np.unique(np.round(np.linspace(0, len(rows) - 1, limit)).astype(np.int64))
    return rows[pick]


def choose_views(view_ids: np.ndarray, directions: np.ndarray, per_split: int) -> Dict[str, List[int]]:
    """{split: view ids to time}. A view held out by both folds is timed once and counted in both."""
    return {s: [int(view_ids[r]) for r in thin(heldout_rows(view_ids, directions, s), per_split)] for s in SPLITS}


def views_file_text(chosen: Mapping[str, Sequence[int]]) -> str:
    ids = sorted({int(v) for views in chosen.values() for v in views})
    return "\n".join(str(v) for v in ids) + "\n"


# -- the tool's output ---------------------------------------------------------------------------

@dataclass
class WalkTable:
    views: np.ndarray        # [V] view ids, ascending
    entrants: Tuple[str, ...]  # [E] structure names, the A/A copy included
    node_tests: np.ndarray   # [V, E]
    tri_tests: np.ndarray    # [V, E]
    composite: np.ndarray    # [V, E] counted cost
    ns: np.ndarray           # [V, E] median nanoseconds per ray over the timed rounds
    samples: np.ndarray      # [V, E, R] every timed round, nanoseconds per ray
    hits_equal: np.ndarray   # [V, E] bool: the timed walk returned the counted walk's hits
    meta: Dict[str, Any]

    def index(self, name: str) -> int:
        return self.entrants.index(name)

    def members(self) -> List[str]:
        return [e for e in self.entrants if e != AA_NAME]


def read_walk(folder: Path) -> WalkTable:
    """Read one tool run. Every (view, structure) cell must be present with the same number of timed rounds."""
    folder = Path(folder)
    meta = json.loads((folder / "walk_meta.json").read_text(encoding="utf-8"))
    entrants = tuple(t["name"] for t in meta["timed"])
    with open(folder / "walk_views.csv", newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    views = np.asarray(sorted({int(r["view"]) for r in rows}), np.int64)
    vi = {int(v): i for i, v in enumerate(views)}
    ei = {e: i for i, e in enumerate(entrants)}
    shape = (len(views), len(entrants))
    node, tri = np.full(shape, np.nan), np.full(shape, np.nan)
    comp, ns = np.full(shape, np.nan), np.full(shape, np.nan)
    equal = np.zeros(shape, bool)
    for r in rows:
        v, e = vi[int(r["view"])], ei[r["entrant"]]
        node[v, e], tri[v, e] = float(r["node_tests"]), float(r["tri_tests"])
        comp[v, e], ns[v, e] = float(r["composite"]), float(r["ns_per_ray_median"])
        equal[v, e] = r["hits_equal"] == "1"
    repeats = int(meta["repeats"])
    samples = np.full(shape + (repeats,), np.nan)
    with open(folder / "walk_raw.csv", newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            samples[vi[int(r["view"])], ei[r["entrant"]], int(r["rep"])] = float(r["ns_per_ray"])
    for name, arr in (("walk_views.csv", ns), ("walk_views.csv", comp), ("walk_raw.csv", samples)):
        if not np.all(np.isfinite(arr)) or np.any(arr <= 0):
            raise ValueError(f"{folder / name}: a (view, structure) cell is missing or not positive")
    return WalkTable(views, entrants, node, tri, comp, ns, samples, equal, meta)


# -- statistics ----------------------------------------------------------------------------------

def _rank(x: np.ndarray) -> np.ndarray:
    """Average ranks (ties share their mean rank)."""
    order = np.argsort(x, kind="stable")
    ranks = np.empty(len(x), np.float64)
    ranks[order] = np.arange(len(x), dtype=np.float64)
    for value in np.unique(x):
        same = x == value
        if same.sum() > 1:
            ranks[same] = ranks[same].mean()
    return ranks


def pearson(x: np.ndarray, y: np.ndarray) -> float:
    x, y = np.asarray(x, np.float64), np.asarray(y, np.float64)
    if len(x) < 2 or np.std(x) == 0 or np.std(y) == 0:
        return float("nan")
    return float(np.corrcoef(x, y)[0, 1])


def spearman(x: np.ndarray, y: np.ndarray) -> float:
    return pearson(_rank(np.asarray(x, np.float64)), _rank(np.asarray(y, np.float64)))


def pooled_ratio(num: np.ndarray, den: np.ndarray) -> float:
    d = float(np.sum(den))
    return float(np.sum(num)) / d if d > 0 else float("nan")


def split_bootstrap_draws(n: int, resamples: int, seed: int) -> np.ndarray:
    """[resamples, n] view indices drawn with replacement, seeded (the name idea 65 uses for the same draw). Used only
    for the confidence intervals: no measured number is replaced by a drawn one."""
    return np.random.default_rng(seed).integers(0, n, size=(resamples, n))


def bootstrap_ratio(num: np.ndarray, den: np.ndarray, resamples: int, seed: int) -> Tuple[float, float]:
    """95 % interval of sum(num) / sum(den), views resampled with replacement."""
    num, den = np.asarray(num, np.float64), np.asarray(den, np.float64)
    if len(num) < 2:
        return float("nan"), float("nan")
    pick = split_bootstrap_draws(len(num), resamples, seed)
    ratios = num[pick].sum(axis=1) / den[pick].sum(axis=1)
    lo, hi = np.percentile(ratios, [2.5, 97.5])
    return float(lo), float(hi)


def aa_control(table: WalkTable, resamples: int, seed: int) -> Dict[str, Any]:
    """The A/A copy against its reference (the same tree, in other memory, timed in the same shuffled rounds)."""
    ref = table.meta["aa_reference"]
    a, r = table.ns[:, table.index(AA_NAME)], table.ns[:, table.index(ref)]
    per_view = np.abs(a / r - 1.0)
    ratio = pooled_ratio(a, r)
    lo, hi = bootstrap_ratio(a, r, resamples, seed)
    return {"reference": ref, "pooled_ratio": ratio, "ci_low": lo, "ci_high": hi, "abs_error": abs(ratio - 1.0),
            "per_view_abs_error_median": float(np.median(per_view)),
            "per_view_abs_error_p95": float(np.percentile(per_view, 95))}


def fit_op_prices(node: np.ndarray, tri: np.ndarray, ns_total: np.ndarray) -> Dict[str, float]:
    """Least squares ns = a x node tests + b x triangle tests (no intercept), over (view, structure) points.
    The gates price a triangle test at Ci / Ct = 1.2 node tests; this is what the clock says."""
    x = np.stack([np.ravel(node), np.ravel(tri)], axis=1).astype(np.float64)
    y = np.ravel(ns_total).astype(np.float64)
    coef, *_ = np.linalg.lstsq(x, y, rcond=None)
    pred = x @ coef
    ss_res, ss_tot = float(np.sum((y - pred) ** 2)), float(np.sum((y - y.mean()) ** 2))
    a, b = float(coef[0]), float(coef[1])
    return {"ns_per_node_test": a, "ns_per_tri_test": b, "tri_over_node": (b / a if a > 0 else float("nan")),
            "r2": (1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan"))}


def score_views(table: WalkTable, rows: np.ndarray, members: Sequence[str], rays: int, noise_p95: float,
                resamples: int, seed: int) -> Dict[str, Any]:
    """All the readings of one unit over the views `rows` (indices into table.views)."""
    cols = [table.index(m) for m in members]
    comp, ns = table.composite[np.ix_(rows, cols)], table.ns[np.ix_(rows, cols)]
    samples = table.samples[np.ix_(rows, cols)]
    n_views = len(rows)
    arange = np.arange(n_views)

    # 1. Does the count order the structures as the clock does, inside one view?
    rho = np.asarray([spearman(comp[v], ns[v]) for v in range(n_views)])
    counted_best, fastest = np.argmin(comp, axis=1), np.argmin(ns, axis=1)
    agree = counted_best == fastest
    t_counted, t_fastest = ns[arange, counted_best], ns[arange, fastest]
    lost = pooled_ratio(t_counted, t_fastest)
    lost_lo, lost_hi = bootstrap_ratio(t_counted, t_fastest, resamples, seed)
    beyond_noise = (t_counted / t_fastest - 1.0) > noise_p95

    # 2. One structure for all views: the counted choice and the clock's choice.
    single_counted, single_time = int(np.argmin(comp.sum(axis=0))), int(np.argmin(ns.sum(axis=0)))

    # 3. Headroom of a per-view choice. Counted: the gates' own ceiling. Time: split-half, the structure is picked
    # on the even rounds and paid on the odd rounds, so a pick made by noise earns nothing.
    counted_oracle = pooled_ratio(comp[arange, counted_best], comp[:, single_counted])
    even, odd = np.median(samples[:, :, 0::2], axis=2), np.median(samples[:, :, 1::2], axis=2) if samples.shape[2] > 1 \
        else np.median(samples, axis=2)
    pick_even = np.argmin(even, axis=1)
    single_even = int(np.argmin(even.sum(axis=0)))
    time_oracle = pooled_ratio(odd[arange, pick_even], odd[:, single_even])
    time_lo, time_hi = bootstrap_ratio(odd[arange, pick_even], odd[:, single_even], resamples, seed + 1)
    naive_time_oracle = pooled_ratio(t_fastest, ns[:, single_time])
    # What a selection idea that picks the counted-best structure per view really gets, in time.
    counted_pick_time = pooled_ratio(t_counted, ns[:, single_time])
    cp_lo, cp_hi = bootstrap_ratio(t_counted, ns[:, single_time], resamples, seed + 2)

    per_member: Dict[str, Any] = {}
    for j, m in enumerate(members):
        unit_ns = ns[:, j] * rays / comp[:, j]   # nanoseconds per composite unit, per view
        per_member[m] = {
            "fastest_share": float(np.mean(fastest == j)), "counted_best_share": float(np.mean(counted_best == j)),
            "ns_per_ray_pooled": float(ns[:, j].mean()), "composite_per_ray_pooled": float(comp[:, j].mean() / rays),
            "ns_per_composite_unit_median": float(np.median(unit_ns)),
            "ns_per_composite_unit_p05": float(np.percentile(unit_ns, 5)),
            "ns_per_composite_unit_p95": float(np.percentile(unit_ns, 95)),
            "across_views_pearson": pearson(comp[:, j], ns[:, j]),
        }
    prices = [per_member[m]["ns_per_composite_unit_median"] for m in members]
    return {
        "views": int(n_views), "members": list(members),
        "spearman_median": float(np.nanmedian(rho)), "spearman_p05": float(np.nanpercentile(rho, 5)),
        "spearman_share_above_0_9": float(np.mean(rho >= 0.9)),
        "pooled_log_pearson": pearson(np.log(np.ravel(comp)), np.log(np.ravel(ns))),
        "counted_best_is_fastest_share": float(np.mean(agree)),
        "time_lost_by_counted_pick_pct": 100.0 * (lost - 1.0),
        "time_lost_ci_pct": [100.0 * (lost_lo - 1.0), 100.0 * (lost_hi - 1.0)],
        "views_lost_beyond_noise_share": float(np.mean(beyond_noise)),
        "best_single_counted": members[single_counted], "best_single_time": members[single_time],
        "best_single_agrees": bool(single_counted == single_time),
        "counted_oracle_ratio": counted_oracle,
        "time_oracle_ratio_split_half": time_oracle, "time_oracle_ci": [time_lo, time_hi],
        "time_oracle_ratio_naive": naive_time_oracle,
        "counted_pick_time_ratio": counted_pick_time, "counted_pick_time_ci": [cp_lo, cp_hi],
        "price_spread": (max(prices) / min(prices) if min(prices) > 0 else float("nan")),
        "op_prices": fit_op_prices(table.node_tests[np.ix_(rows, cols)], table.tri_tests[np.ix_(rows, cols)], ns * rays),
        "per_member": per_member,
    }


def score_unit(table: WalkTable, chosen: Mapping[str, Sequence[int]], expected: Sequence[str], resamples: int,
               seed: int) -> Dict[str, Any]:
    """The gate row of one unit (a measurement check) and every reported reading, for all views and per split."""
    rays = int(table.meta["rays_per_view"])
    members = [m for m in expected if m in table.entrants]
    missing = [m for m in expected if m not in table.entrants]
    wanted = sorted({int(v) for views in chosen.values() for v in views})
    have = {int(v) for v in table.views}
    aa = aa_control(table, resamples, seed) if AA_NAME in table.entrants else None
    out: Dict[str, Any] = {
        "structures_not_timed": len(missing), "missing_structures": missing,
        "views_missing": len([v for v in wanted if v not in have]),
        "hit_mismatch": int((~table.hits_equal).sum()),
        "aa_abs_error": aa["abs_error"] if aa else float("nan"), "aa": aa,
        "rays_per_view": rays, "triangles": int(table.meta["triangles"]),
        "not_timed": table.meta.get("not_timed", []),
        "measure_seconds": float(table.meta["measure_seconds"]), "build_seconds": float(table.meta["build_seconds"]),
        "pinned": bool(table.meta.get("pinned")), "high_priority": bool(table.meta.get("high_priority")),
    }
    if len(members) < 2 or aa is None:
        return out
    noise = aa["per_view_abs_error_p95"]
    row_of = {int(v): i for i, v in enumerate(table.views)}
    out["all"] = score_views(table, np.arange(len(table.views)), members, rays, noise, resamples, seed)
    for split, views in chosen.items():
        rows = np.asarray([row_of[int(v)] for v in views if int(v) in row_of], np.int64)
        out[split] = score_views(table, rows, members, rays, noise, resamples, seed) if len(rows) >= 2 else None
    return out


def reading(score: Mapping[str, Any], headroom_min_gain: float) -> str:
    """One plain sentence per unit for the summary. A finding, never a verdict."""
    s = score.get("all")
    if not s:
        return "not scored"
    top = max(s["per_member"].items(), key=lambda kv: kv[1]["fastest_share"])
    gain = 100.0 * (1.0 - s["time_oracle_ratio_split_half"])
    room = "has" if gain >= 100.0 * headroom_min_gain else "has no"
    return (f"{top[0]} is the fastest on {100.0 * top[1]['fastest_share']:.0f} % of the views; picking per view by "
            f"measured time is {gain:.2f} % faster than the one fastest structure, so a per-view choice {room} "
            f"time headroom here (limit {100.0 * headroom_min_gain:g} %); the counted-best structure is the fastest on "
            f"{100.0 * s['counted_best_is_fastest_share']:.0f} % of the views")


# -- the estimate --------------------------------------------------------------------------------

def timed_passes(views: int, structures: int, warmup: int, repeats: int) -> int:
    """Timed samples plus the two counting passes per (view, structure)."""
    return int(views) * int(structures) * (int(warmup) + int(repeats) + 2)


def estimate_seconds(quick: Mapping[str, Mapping[str, Any]], full: Mapping[str, Mapping[str, Any]]) -> Dict[str, Any]:
    """Per unit: the quick run's measure seconds per pass x the full run's passes, plus the build seconds once.
    `quick` and `full` map unit -> {views, structures, warmup, repeats} (+ measure_seconds, build_seconds for quick).
    A unit the quick run did not time has no estimate (None)."""
    per_unit: Dict[str, Optional[float]] = {}
    for unit, want in full.items():
        q = quick.get(unit)
        if not q or not q.get("measure_seconds"):
            per_unit[unit] = None
            continue
        q_passes = timed_passes(q["views"], q["structures"], q["warmup"], q["repeats"])
        f_passes = timed_passes(want["views"], q["structures"], want["warmup"], want["repeats"])
        # [ambigious] [need revision]: linear in passes; the quick run's samples are as long as the full run's
        # (same --min-sample-ms), but its few views may not be typical.
        per_unit[unit] = float(q["measure_seconds"]) / q_passes * f_passes + float(q.get("build_seconds", 0.0))
    known = [v for v in per_unit.values() if v is not None]
    return {"per_unit": per_unit, "total_seconds": (sum(known) if len(known) == len(per_unit) else None),
            "units_without_estimate": [u for u, v in per_unit.items() if v is None]}


def fmt(v: Any, digits: int = 4) -> str:
    return f"{v:.{digits}f}" if isinstance(v, (int, float)) and math.isfinite(v) else "n/a"
