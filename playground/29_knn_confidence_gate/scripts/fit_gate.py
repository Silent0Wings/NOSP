"""
Idea 29 -- calibration of the kNN confidence gate (plan_knn_confidence_gate.md, section 4.2).

Pure python + numpy. Reads the MEASURED signals written by `nosp_knn_confidence signals`
(one row per calibration / test pose) and chooses, per arm, the threshold triple with the
maximum non-flat coverage whose one-sided Clopper-Pearson lower bound of precision reaches
the target.

  fit --signals calib.csv --k K --out thresholds.json [--precision 0.97] [--confidence 0.95]
      [--eps-flat 0.005] [--retention 0.97]
  conformal-check --signals calib.csv test.csv --k K --resplits N --seed S --out conformal.json
      [--precision 0.97] [--confidence 0.95]

Labels come ONLY from the measured columns of signals.csv (PLAYGROUND_RULES.md rule 9):
`pass_stored` and `flat_stored`, computed by the C++ tool from each query's own stored cost
vector. Nothing here derives a label from a formula.

Comparisons are made in float32, the precision of the C++ KnnGateThresholds and
KnnGateDecision fields, so a threshold written here decides exactly the same way in the
C++ `heldout` and `paths` commands.
"""
from __future__ import annotations

import argparse
import csv
import functools
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

NONE_PLANE = 65535  # plane value the C++ tool writes for "no proposed plane"

# Arm order is the order the C++ tool reports (thresholds.json "arms").
ARMS: Tuple[str, ...] = ("g1", "distance_only", "agree_only", "margin_only",
                         "agree_margin", "agree_dist", "margin_dist")
ARM_SIGNALS: Dict[str, Tuple[str, ...]] = {
    "g1": ("agree", "margin", "dist"),
    "distance_only": ("dist",),
    "agree_only": ("agree",),
    "margin_only": ("margin",),
    "agree_margin": ("agree", "margin"),
    "agree_dist": ("agree", "dist"),
    "margin_dist": ("margin", "dist"),
}
SIGNAL_KEY = {"agree": "agree_min", "margin": "margin_min", "dist": "dist_max"}
SIGNAL_ORDER = ("agree", "margin", "dist")

AGREE_GRID_SIZE = 20
MARGIN_GRID_MAX = 6
DIST_GRID_SIZE = 20

DEFAULT_PRECISION = 0.97
DEFAULT_CONFIDENCE = 0.95
DEFAULT_EPS_FLAT = 0.005
DEFAULT_RETENTION = 0.97


# -- Clopper-Pearson ------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _log_binomial_coefficients(trials: int) -> np.ndarray:
    """log C(n, k) for k = 0..n."""
    lg = np.array([math.lgamma(i + 1) for i in range(trials + 1)])
    k = np.arange(trials + 1)
    return lg[trials] - lg[k] - lg[trials - k]


def cp_lower_bound(successes: int, trials: int, confidence: float = DEFAULT_CONFIDENCE) -> float:
    """One-sided Clopper-Pearson lower bound p_L with P(X >= successes | p_L) = 1 - confidence.

    Found by bisection on the binomial upper tail, evaluated in log space.
    successes = 0 gives 0.0; successes = trials gives (1 - confidence) ** (1 / trials).
    No trials gives 0.0 (nothing is known, so nothing is claimed).
    """
    if not 0.0 < confidence < 1.0:
        raise ValueError(f"confidence must be in (0, 1), got {confidence}")
    if trials <= 0:
        return 0.0
    x = int(successes)
    if not 0 <= x <= trials:
        raise ValueError(f"successes {x} outside 0..{trials}")
    return _cp_lower_bound_cached(x, int(trials), float(confidence))


@functools.lru_cache(maxsize=None)
def _cp_lower_bound_cached(x: int, trials: int, confidence: float) -> float:
    if x == 0:
        return 0.0
    alpha = 1.0 - confidence
    ks = np.arange(x, trials + 1)
    log_c = _log_binomial_coefficients(trials)[x:]
    tail_rest = trials - ks

    def upper_tail(p: float) -> float:
        # P(X >= x | p), increasing in p.
        terms = log_c + ks * math.log(p) + tail_rest * math.log1p(-p)
        top = float(terms.max())
        return math.exp(top) * float(np.exp(terms - top).sum())

    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if mid <= 0.0 or mid >= 1.0:
            break
        if upper_tail(mid) < alpha:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return 0.5 * (lo + hi)


# -- signal tables ----------------------------------------------------------------------

def read_signals(path: Path) -> Dict[str, np.ndarray]:
    """Read a `nosp_knn_confidence signals` CSV into aligned arrays.

    Floats are float32 (the C++ precision); 'inf', '-inf' and 'nan' parse as written."""
    path = Path(path)
    needed = ("plane", "s_agree", "s_margin", "s_dist", "flat_stored", "pass_stored")
    plane, agree, margin, dist, flat, passed = [], [], [], [], [], []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in needed if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: signals CSV lacks column(s) {missing}")
        for row in reader:
            plane.append(int(float(row["plane"])))
            agree.append(float(row["s_agree"]))
            margin.append(float(row["s_margin"]))
            dist.append(float(row["s_dist"]))
            flat.append(int(float(row["flat_stored"])) == 1)
            passed.append(int(float(row["pass_stored"])) == 1)
    return {
        "plane": np.asarray(plane, dtype=np.int64),
        "s_agree": np.asarray(agree, dtype=np.float32),
        "s_margin": np.asarray(margin, dtype=np.float32),
        "s_dist": np.asarray(dist, dtype=np.float32),
        "flat": np.asarray(flat, dtype=bool),
        "passed": np.asarray(passed, dtype=bool),
    }


def subset(table: Dict[str, np.ndarray], idx: np.ndarray) -> Dict[str, np.ndarray]:
    return {key: value[idx] for key, value in table.items()}


def concat_tables(a: Dict[str, np.ndarray], b: Dict[str, np.ndarray]) -> Dict[str, np.ndarray]:
    return {key: np.concatenate([a[key], b[key]]) for key in a}


def _eligible(table: Dict[str, np.ndarray]) -> np.ndarray:
    """Non-flat rows that have a proposed plane and no NaN signal (the only rows a gate can
    accept). A NaN comparison is false in C++, so a NaN row is never accepted here either.
    Coverage denominators still count every non-flat row."""
    return ((~table["flat"]) & (table["plane"] != NONE_PLANE)
            & ~np.isnan(table["s_agree"]) & ~np.isnan(table["s_dist"]))


def margin_grid(k: int) -> np.ndarray:
    """Candidate margin thresholds: the distinct values m/k that s_margin can take.

    At most MARGIN_GRID_MAX values, always including 0 (no margin constraint) and 1."""
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    all_m = list(range(k + 1))
    if len(all_m) <= MARGIN_GRID_MAX:
        picks = all_m
    else:
        picks = sorted({int(round(i * k / (MARGIN_GRID_MAX - 1))) for i in range(MARGIN_GRID_MAX)})
    return np.asarray([np.float32(m / k) for m in picks], dtype=np.float32)


def _quantile_grid(values: np.ndarray, size: int) -> np.ndarray:
    """Up to `size` distinct observed values spanning the data (method='lower': no interpolation,
    so every candidate is a value the calibration pass actually produced)."""
    if values.size == 0:
        return np.empty(0, dtype=np.float32)
    q = np.quantile(values.astype(np.float64), np.linspace(0.0, 1.0, size), method="lower")
    return np.unique(q.astype(np.float32))


def build_grids(table: Dict[str, np.ndarray], k: int) -> Dict[str, np.ndarray]:
    """Candidate values per signal, from the calibration rows the gate could accept."""
    eligible = _eligible(table)
    agree = table["s_agree"][eligible]
    dist = table["s_dist"][eligible]
    return {
        "agree": _quantile_grid(agree[np.isfinite(agree)], AGREE_GRID_SIZE),
        "margin": margin_grid(k),
        "dist": _quantile_grid(dist[np.isfinite(dist)], DIST_GRID_SIZE),
    }


def accept_mask(table: Dict[str, np.ndarray], thr: Optional[Dict[str, Optional[float]]]) -> np.ndarray:
    """Rows the gate accepts. thr=None means the arm is infeasible: it accepts nothing.
    A signal whose threshold is None is disabled."""
    if thr is None:
        return np.zeros(table["plane"].shape, dtype=bool)
    mask = _eligible(table).copy()
    if thr.get("agree") is not None:
        mask &= table["s_agree"] >= np.float32(thr["agree"])
    if thr.get("margin") is not None:
        mask &= table["s_margin"] >= np.float32(thr["margin"])
    if thr.get("dist") is not None:
        mask &= table["s_dist"] <= np.float32(thr["dist"])
    return mask


def arm_stats(table: Dict[str, np.ndarray], thr: Optional[Dict[str, Optional[float]]],
              confidence: float) -> Dict[str, Any]:
    """Accepted / passed counts and the rates on NON-FLAT rows.

    precision = passed / accepted (non-flat), coverage = accepted / all non-flat rows."""
    n_nonflat = int(np.count_nonzero(~table["flat"]))
    mask = accept_mask(table, thr)
    accepted = int(np.count_nonzero(mask))
    passed = int(np.count_nonzero(mask & table["passed"]))
    return {
        "accepted": accepted,
        "passed": passed,
        "n_nonflat": n_nonflat,
        "precision": passed / accepted if accepted else float("nan"),
        "coverage": accepted / n_nonflat if n_nonflat else float("nan"),
        "lower": cp_lower_bound(passed, accepted, confidence),
    }


def _strictness(thr: Dict[str, Optional[float]]) -> Tuple[float, float, float]:
    """Tie-break: larger agree/margin floors and a smaller distance cap are stricter."""
    return (float(thr["agree"]) if thr.get("agree") is not None else 0.0,
            float(thr["margin"]) if thr.get("margin") is not None else 0.0,
            -float(thr["dist"]) if thr.get("dist") is not None else 0.0)


def search_arm(table: Dict[str, np.ndarray], arm: str, grids: Dict[str, np.ndarray], k: int,
               precision: float, confidence: float) -> Dict[str, Any]:
    """Grid search for one arm: the feasible setting with the maximum non-flat coverage.

    Feasible = one-sided Clopper-Pearson lower bound of the accepted non-flat precision
    >= precision. Ties: higher lower bound, then stricter thresholds."""
    signals = ARM_SIGNALS[arm]
    best_key = None
    best: Optional[Tuple[Dict[str, Optional[float]], Dict[str, Any]]] = None
    if all(grids[s].size for s in signals):
        for combo in itertools.product(*(grids[s].tolist() for s in signals)):
            thr: Dict[str, Optional[float]] = {s: None for s in SIGNAL_ORDER}
            for s, value in zip(signals, combo):
                thr[s] = float(value)
            stats = arm_stats(table, thr, confidence)
            if stats["lower"] < precision:
                continue
            key = (stats["coverage"], stats["lower"], _strictness(thr))
            if best_key is None or key > best_key:
                best_key, best = key, (thr, stats)
    result: Dict[str, Any] = {"k": int(k)}
    for s in SIGNAL_ORDER:
        result[SIGNAL_KEY[s]] = None
    if best is None:
        result.update({"feasible": False, "calib_accepted_nonflat": None,
                       "calib_precision_nonflat": None, "calib_cp_lower": None,
                       "calib_coverage_nonflat": None})
        return result
    thr, stats = best
    for s in SIGNAL_ORDER:
        result[SIGNAL_KEY[s]] = thr[s] if s in signals else None
    result.update({"feasible": True, "calib_accepted_nonflat": stats["accepted"],
                   "calib_precision_nonflat": stats["precision"], "calib_cp_lower": stats["lower"],
                   "calib_coverage_nonflat": stats["coverage"]})
    return result


def fit_all_arms(table: Dict[str, np.ndarray], k: int, precision: float,
                 confidence: float) -> Dict[str, Dict[str, Any]]:
    grids = build_grids(table, k)
    return {arm: search_arm(table, arm, grids, k, precision, confidence) for arm in ARMS}


def _thresholds_for_eval(arm_result: Dict[str, Any]) -> Optional[Dict[str, Optional[float]]]:
    if not arm_result["feasible"]:
        return None
    return {s: arm_result[SIGNAL_KEY[s]] for s in SIGNAL_ORDER}


def _finite_or_none(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def thresholds_document(arms: Dict[str, Dict[str, Any]], *, k: int, eps_flat: float,
                        retention: float, confidence: float, precision: float) -> Dict[str, Any]:
    """thresholds.json in the format the C++ tool reads (idea29 interface spec)."""
    out_arms = {}
    for arm in ARMS:
        r = arms[arm]
        out_arms[arm] = {key: _finite_or_none(r[key]) for key in (
            "k", "agree_min", "margin_min", "dist_max", "feasible", "calib_accepted_nonflat",
            "calib_precision_nonflat", "calib_cp_lower", "calib_coverage_nonflat")}
    return {"k": int(k), "epsilon_flat": float(eps_flat), "retention": float(retention),
            "confidence": float(confidence), "precision_target": float(precision),
            "arms": out_arms}


# -- conformal check ----------------------------------------------------------------------

def split_resplits(n: int, seed: int, count: int) -> List[Tuple[np.ndarray, np.ndarray]]:
    """`count` random 50/50 splits of range(n): (fit_index, eval_index) pairs, seeded."""
    rng = np.random.default_rng(seed)
    half = n // 2
    out: List[Tuple[np.ndarray, np.ndarray]] = []
    for _ in range(count):
        perm = rng.permutation(n)
        out.append((np.sort(perm[:half]), np.sort(perm[half:])))
    return out


def conformal_check(table: Dict[str, np.ndarray], *, k: int, resplits: int, seed: int,
                    precision: float, confidence: float) -> Dict[str, Any]:
    """Fit g1 on one half of the pooled calibration + test rows, measure its non-flat
    precision on the other half, repeat over random resplits."""
    n = int(table["plane"].shape[0])
    with_acc = passes = no_acc = infeasible = 0
    precisions: List[float] = []
    for fit_idx, eval_idx in split_resplits(n, seed, resplits):
        fit_table = subset(table, fit_idx)
        eval_table = subset(table, eval_idx)
        fit = search_arm(fit_table, "g1", build_grids(fit_table, k), k, precision, confidence)
        if not fit["feasible"]:
            infeasible += 1
        stats = arm_stats(eval_table, _thresholds_for_eval(fit), confidence)
        if stats["accepted"] == 0:
            no_acc += 1
            continue
        with_acc += 1
        precisions.append(stats["precision"])
        if stats["precision"] >= precision:
            passes += 1
    return {
        "k": int(k), "resplits": int(resplits), "seed": int(seed), "precision_target": float(precision),
        "confidence": float(confidence), "pool_rows": n,
        "resplits_with_acceptance": with_acc, "resplits_pass": passes,
        "resplits_no_acceptance": no_acc, "resplits_infeasible_fit": infeasible,
        "fraction_pass_of_accepting": passes / with_acc if with_acc else None,
        "fraction_pass_of_all": passes / resplits if resplits else None,
        "median_precision": float(np.median(precisions)) if precisions else None,
        "min_precision": float(np.min(precisions)) if precisions else None,
    }


# -- command line ---------------------------------------------------------------------------

def _cmd_fit(args: argparse.Namespace) -> int:
    table = read_signals(Path(args.signals))
    arms = fit_all_arms(table, args.k, args.precision, args.confidence)
    doc = thresholds_document(arms, k=args.k, eps_flat=args.eps_flat, retention=args.retention,
                              confidence=args.confidence, precision=args.precision)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    for arm in ARMS:
        r = arms[arm]
        if r["feasible"]:
            print(f"{arm}: feasible agree_min={r['agree_min']} margin_min={r['margin_min']} "
                  f"dist_max={r['dist_max']} coverage={r['calib_coverage_nonflat']:.4f} "
                  f"cp_lower={r['calib_cp_lower']:.4f}")
        else:
            print(f"{arm}: infeasible (no threshold triple reaches the bound)")
    print(f"wrote {out}")
    return 0


def _cmd_conformal(args: argparse.Namespace) -> int:
    calib = read_signals(Path(args.signals[0]))
    test = read_signals(Path(args.signals[1]))
    table = concat_tables(calib, test)
    doc = conformal_check(table, k=args.k, resplits=args.resplits, seed=args.seed,
                          precision=args.precision, confidence=args.confidence)
    doc["signals"] = [str(Path(s).name) for s in args.signals]
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    print(f"conformal: {doc['resplits_pass']}/{doc['resplits_with_acceptance']} accepting resplits "
          f"reach precision {args.precision}; {doc['resplits_no_acceptance']} accepted nothing")
    print(f"wrote {out}")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="kNN confidence gate calibration (idea 29)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    fit = sub.add_parser("fit", help="choose thresholds per arm on the calibration signals")
    fit.add_argument("--signals", required=True, help="calib signals.csv")
    fit.add_argument("--k", type=int, required=True)
    fit.add_argument("--out", required=True)
    fit.add_argument("--precision", type=float, default=DEFAULT_PRECISION)
    fit.add_argument("--confidence", type=float, default=DEFAULT_CONFIDENCE)
    fit.add_argument("--eps-flat", dest="eps_flat", type=float, default=DEFAULT_EPS_FLAT,
                     help="recorded only: must equal the value used by nosp_knn_confidence signals")
    fit.add_argument("--retention", type=float, default=DEFAULT_RETENTION,
                     help="recorded only: must equal the value used by nosp_knn_confidence signals")
    fit.set_defaults(func=_cmd_fit)

    conf = sub.add_parser("conformal-check", help="random resplits: precision of g1 on held-out halves")
    conf.add_argument("--signals", nargs=2, required=True, metavar=("CALIB", "TEST"))
    conf.add_argument("--k", type=int, required=True)
    conf.add_argument("--resplits", type=int, required=True)
    conf.add_argument("--seed", type=int, required=True)
    conf.add_argument("--out", required=True)
    conf.add_argument("--precision", type=float, default=DEFAULT_PRECISION)
    conf.add_argument("--confidence", type=float, default=DEFAULT_CONFIDENCE)
    conf.set_defaults(func=_cmd_conformal)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
