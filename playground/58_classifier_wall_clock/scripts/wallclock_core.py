"""
Idea 58: the files around cwc_arm_timer and the arithmetic of the gate, on measured rows. No tool runs here.

  arms CSV      what the tool times: per view, the classifier's tree, the SAH tree and the best constant
                cell, in an order that rotates from view to view (owner: "the arms alternating per view")
  timer CSV     what the tool measured: per (view, arm) the median of the timed passes, and the counted
                proxy of the same tree, which must reproduce idea 56's per-view costs
  the ratios    pooled wall clock per arm, and idea 56's own CI: a percentile bootstrap over whole
                directions with the same draws for every arm (classifier_core.ratio_ci, imported)

The CI functions are idea 56's, imported from its folder and pinned by sha256 in run_flow.py, so the
interval is computed exactly as idea 56 computed it, on wall clock instead of the proxy.
"""
from __future__ import annotations

import csv
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_idea56_scripts = Path(__file__).resolve().parents[2] / "56_classifier_vs_sah" / "scripts"
# Last on the path: that folder has a run_flow.py of its own, which must never shadow this idea's.
if str(_idea56_scripts) not in sys.path:
    sys.path.append(str(_idea56_scripts))

import classifier_core as C56  # noqa: E402

ARMS: Tuple[str, ...] = ("classifier", "sah", "constant")
SAH_CANDIDATE = -1  # cwc_arm_timer's id for the SAH tree
ARMS_HEADER = "view,arm,candidate"
TIMER_COLUMNS = ("view", "arm", "candidate", "order", "degenerate", "box_tests", "tri_tests", "proxy", "stored_cost",
                 "stored_matches", "scorer_matches", "median_ns", "p10_ns", "p90_ns")

Key = Tuple[int, str]  # (view, arm)


# -- which views, in which order ---------------------------------------------------------

def spread(views: Sequence[int], count: int) -> List[int]:
    """Up to `count` of `views`, evenly spaced and in their order; all of them when count covers them."""
    views = [int(v) for v in views]
    if count <= 0:
        raise ValueError(f"cannot take {count} views")
    if count >= len(views):
        return views
    step = len(views) / count
    return [views[int(i * step)] for i in range(count)]


def arm_order(position: int, arms: Sequence[str] = ARMS) -> List[str]:
    """The arms of the view at `position`, rotated by one per view, so each arm is timed first, second and
    third equally often and a slow drift falls on every arm."""
    k = int(position) % len(arms)
    return list(arms[k:]) + list(arms[:k])


def arms_rows(views: Sequence[int], picks: Sequence[int], constant: int, arms: Sequence[str] = ARMS) -> List[Tuple[int, str, int]]:
    """(view, arm, candidate) in timing order. The classifier arm is its pick on that view, the constant arm
    the best constant cell, the SAH arm the SAH tree."""
    if len(views) != len(picks):
        raise ValueError(f"{len(views)} views but {len(picks)} picks")
    if set(arms) != set(ARMS):
        raise ValueError(f"arms {list(arms)} are not {list(ARMS)}")
    rows = []
    for position, (view, pick) in enumerate(zip(views, picks)):
        tree = {"classifier": int(pick), "sah": SAH_CANDIDATE, "constant": int(constant)}
        rows += [(int(view), arm, tree[arm]) for arm in arm_order(position, arms)]
    return rows


def write_arms_csv(path: Path, rows: Sequence[Tuple[int, str, int]]) -> None:
    Path(path).write_text(ARMS_HEADER + "\n" + "".join(f"{v},{a},{c}\n" for v, a, c in rows), encoding="utf-8")


# -- the tool's output ---------------------------------------------------------------------

def read_timer_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """({key: value} from the '# key=value' lines, rows with numeric columns converted)."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            for token in line[1:].split():
                if "=" in token:
                    key, _, value = token.partition("=")
                    header[key] = value
        elif line.strip():
            body.append(line)
    if not body or tuple(body[0].split(",")) != TIMER_COLUMNS:
        raise ValueError(f"{path}: not a cwc_arm_timer v1 file")
    rows = []
    for raw in csv.DictReader(body):
        rows.append({"view": int(raw["view"]), "arm": raw["arm"], "candidate": int(raw["candidate"]),
                     "order": int(raw["order"]), "degenerate": int(raw["degenerate"]),
                     "box_tests": int(raw["box_tests"]), "tri_tests": int(raw["tri_tests"]),
                     "proxy": float(raw["proxy"]), "stored_cost": float(raw["stored_cost"]),
                     "stored_matches": int(raw["stored_matches"]), "scorer_matches": int(raw["scorer_matches"]),
                     "median_ns": float(raw["median_ns"]), "p10_ns": float(raw["p10_ns"]), "p90_ns": float(raw["p90_ns"])})
    return header, rows


def timer_problems(header: Mapping[str, str], rows: Sequence[Mapping[str, Any]], expected: Sequence[Tuple[int, str, int]], *,
                   warmup: int, repeats: int, schedule: str, need_ac: bool) -> List[str]:
    """Reasons these rows are not the timing that was asked for. Empty means usable."""
    problems = []
    for key, want in (("warmup", warmup), ("repeats", repeats), ("schedule", schedule)):
        if header.get(key) != str(want):
            problems.append(f"{key} {header.get(key)!r}, asked for {want!r}")
    if need_ac and (header.get("power_start") != "1" or header.get("power_end") != "1"):
        problems.append(f"power {header.get('power_start')} -> {header.get('power_end')}: not on AC for the whole run")
    got = [(r["view"], r["arm"], r["candidate"]) for r in rows]
    if got != [(int(v), a, int(c)) for v, a, c in expected]:
        problems.append(f"{len(got)} rows that are not the {len(expected)} (view, arm, candidate) rows asked for, in order")
        return problems
    position: Dict[int, int] = {}
    for r in rows:
        if r["order"] != position.get(r["view"], 0):
            problems.append(f"view {r['view']} {r['arm']}: timed at position {r['order']}, listed at {position.get(r['view'], 0)}")
        position[r["view"]] = position.get(r["view"], 0) + 1
        if not (r["stored_matches"] and r["scorer_matches"]):
            problems.append(f"view {r['view']} {r['arm']}: the timed tree's counts are not the dataset's or the scorer's "
                            f"(stored {r['stored_matches']}, scorer {r['scorer_matches']})")
        if r["arm"] == "sah" and r["degenerate"]:
            problems.append(f"view {r['view']}: the SAH arm is marked degenerate")
        if not (np.isfinite(r["median_ns"]) and r["median_ns"] > 0.0):
            problems.append(f"view {r['view']} {r['arm']}: median {r['median_ns']} ns is not a time")
    return problems


def reference_costs(arms56: Mapping[str, Mapping], split: str, seed: Any, views: Sequence[int]) -> Dict[Key, Tuple[float, int]]:
    """Idea 56's measured proxy per (view, arm) and whether its pick was rejected, from its arms.json."""
    constant = arms56[f"{split}_constant"]["views"]
    classifier = arms56[f"{split}_seed{seed}_classifier"]["views"]
    out: Dict[Key, Tuple[float, int]] = {}
    for v in views:
        c, k = classifier[str(v)], constant[str(v)]
        out[(int(v), "classifier")] = (float(c["cost"]), int(c["degenerate"]))
        out[(int(v), "constant")] = (float(k["cost"]), int(k["degenerate"]))
        out[(int(v), "sah")] = (float(k["sah"]), 0)
    return out


def proxy_problems(rows: Sequence[Mapping[str, Any]], reference: Mapping[Key, Tuple[float, int]], max_rel_error: float) -> List[str]:
    """Rows whose counted proxy or rejected flag is not idea 56's: then the timed tree is not the tree idea 56
    scored. The tolerance only absorbs the 9 digits arms.json was printed with; one box test more is caught."""
    problems = []
    for r in rows:
        key = (int(r["view"]), str(r["arm"]))
        if key not in reference:
            problems.append(f"view {key[0]} {key[1]}: idea 56 has no cost for it")
            continue
        cost, degenerate = reference[key]
        if int(r["degenerate"]) != degenerate:
            problems.append(f"view {key[0]} {key[1]}: rejected {r['degenerate']} here, {degenerate} in idea 56")
        if not cost > 0.0 or abs(float(r["proxy"]) - cost) / cost > max_rel_error:
            problems.append(f"view {key[0]} {key[1]}: proxy {r['proxy']!r}, idea 56 measured {cost!r}")
    return problems


# -- the ratios ------------------------------------------------------------------------------

def table(rows: Sequence[Mapping[str, Any]]) -> Dict[Key, Mapping[str, Any]]:
    out: Dict[Key, Mapping[str, Any]] = {}
    for r in rows:
        key = (int(r["view"]), str(r["arm"]))
        if key in out:
            raise ValueError(f"view {key[0]} {key[1]} timed twice")
        out[key] = r
    return out


def column(rows: Mapping[Key, Mapping[str, Any]], views: Sequence[int], arm: str, field: str) -> np.ndarray:
    return np.array([float(rows[(int(v), arm)][field]) for v in views], np.float64)


def bootstrap_draws(views: Sequence[int], directions: int, resamples: int, seed: int) -> np.ndarray:
    """Idea 56's draws: whole directions, with replacement, one set for every seed and arm."""
    return C56.split_bootstrap_draws(len(np.unique(C56.direction_ids(np.asarray(views), directions))), resamples, seed)


def measure_seed(rows: Sequence[Mapping[str, Any]], views: Sequence[int], directions: int, *, draws: np.ndarray,
                 level: float) -> Dict[str, Any]:
    """Every ratio of one seed from its timed rows. Nothing here chooses anything."""
    t = table(rows)
    order = sorted(int(v) for v in views)
    view_arr = np.array(order, np.int64)
    dirs, shells = C56.direction_ids(view_arr, directions), C56.shell_ids(view_arr, directions)
    ns = {arm: column(t, order, arm, "median_ns") for arm in ARMS}
    proxy = {arm: column(t, order, arm, "proxy") for arm in ARMS}
    labels = sorted(int(s) for s in np.unique(shells))
    first = np.array([int(t[(v, "classifier")]["order"]) for v in order])
    measured: Dict[str, Any] = {
        "views": len(order), "directions": int(draws.shape[1]), "shells": labels,
        "vs_sah": C56.ratio_ci(ns["classifier"], ns["sah"], dirs, draws, level),
        "vs_constant": C56.ratio_ci(ns["classifier"], ns["constant"], dirs, draws, level),
        "constant_vs_sah": C56.ratio_ci(ns["constant"], ns["sah"], dirs, draws, level),
        "proxy_vs_sah": C56.pooled_ratio(proxy["classifier"], proxy["sah"]),
        "proxy_vs_constant": C56.pooled_ratio(proxy["classifier"], proxy["constant"]),
        "pooled_ms": {arm: float(ns[arm].sum() / 1e6) for arm in ARMS},
        "sah_share_per_shell": [float(ns["sah"][shells == s].sum() / ns["sah"].sum()) for s in labels],
        "per_shell": [C56.pooled_ratio(ns["classifier"][shells == s], ns["sah"][shells == s]) for s in labels],
        "constant_per_shell": [C56.pooled_ratio(ns["constant"][shells == s], ns["sah"][shells == s]) for s in labels],
        # The timing order's footprint: classifier / SAH over the views where the classifier ran at each position.
        "vs_sah_by_position": [C56.pooled_ratio(ns["classifier"][first == p], ns["sah"][first == p]) for p in range(len(ARMS))],
        "rejected_picks": int(sum(int(t[(v, "classifier")]["degenerate"]) for v in order)),
    }
    return measured


def gate_rows(measured: Mapping[str, Mapping[str, Any]], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    """One row per seed. A seed with no measurement gets no row, so the gate counts it missing."""
    rows = []
    for seed in seeds:
        if str(seed) not in measured:
            continue
        point, _, upper = measured[str(seed)]["vs_sah"]
        rows.append({"unit": str(seed), "ratio_vs_sah": point, "ratio_vs_sah_ci_upper": upper,
                     "ratio_vs_constant_ci_upper": measured[str(seed)]["vs_constant"][2]})
    return rows


# -- inference time (reported, never gated) --------------------------------------------------

def median_call_ns(call: Callable[[int], object], items: int, *, warmup: int, repeats: int,
                   clock: Callable[[], int] = time.perf_counter_ns) -> List[float]:
    """Per item i, the median wall time of `repeats` calls of call(i), after `warmup` calls of call(0)."""
    if items <= 0 or repeats <= 0 or warmup < 0:
        raise ValueError(f"cannot time {items} items x {repeats} repeats after {warmup} warm-up calls")
    for _ in range(int(warmup)):
        call(0)
    medians = []
    for i in range(int(items)):
        times = []
        for _ in range(int(repeats)):
            start = clock()
            call(i)
            times.append(clock() - start)
        medians.append(float(statistics.median(times)))
    return medians
