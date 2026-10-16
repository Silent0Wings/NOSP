"""
Idea 32 -- conformal hit-rule calibration for the condensed kNN prototype solver
(plan_onion_knn_prototype_solver.md section 4.4; interface: .ignore/implementation/idea32_interfaces.md).

Pure python + numpy. Reads the MEASURED calibration-fold signals written by
`nosp_knn_prototype signals --fold calib` and chooses the threshold triple
(agree_min, margin_min, dist_max) of the single arm `knn_proto` with the maximum
non-flat hit rate whose one-sided Clopper-Pearson lower bound of non-flat precision
reaches the target.

  --signals calib.csv --k K --out thresholds.json [--target 0.97] [--confidence 0.95]
      [--eps-flat 0.005] [--retention 0.97] [--signals-enabled agree,margin,dist]
      [--curve-targets 0.90,0.95,0.97,0.98,0.99] [--curve-out curve.csv] [--stats-out stats.json]

Algorithm (grid search on the calibration fold only):
  * eligible row: non-flat, has a prototype and a plane, no NaN signal. Only eligible rows
    can be accepted; every non-flat row counts in the hit-rate denominator.
  * grids: agree = 20 quantiles (method="lower") of eligible s_agree, margin = m/k values
    (at most 6, always including 0), dist = 20 quantiles of eligible s_dist.
  * a signal not in --signals-enabled is disabled: its threshold is written as null and
    it does not enter the search.
  * feasible: one-sided Clopper-Pearson lower bound of precision (pass_stored among the
    accepted non-flat rows) >= target, with at least one accepted row.
  * choice: maximum non-flat hit rate (accepted / all non-flat rows). Ties: higher
    precision, then larger agree_min, larger margin_min, smaller dist_max (a disabled
    signal ranks as the least strict value).
  * no feasible triple -> feasible false, every threshold null (the arm accepts nothing).

Labels come ONLY from the measured columns flat_stored and pass_stored (PLAYGROUND_RULES
rule 9). Comparisons are made in float32, the precision of the C++ thresholds, so a value
written here decides the same way in `nosp_knn_prototype heldout` and `paths`.
`epsilon_flat` and `retention` are recorded for the reader; they must match the values the
signals were measured with (the signals CSV does not carry them).

Exit codes: 0 written; 1 error (arguments, I/O, columns, folds other than calib, empty input).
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
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

NONE_PLANE = 65535
NONE_PROTOTYPE = 4294967295
ARM = "knn_proto"
SIGNAL_ORDER: Tuple[str, ...] = ("agree", "margin", "dist")
SIGNAL_KEY = {"agree": "agree_min", "margin": "margin_min", "dist": "dist_max"}
REQUIRED_COLUMNS: Tuple[str, ...] = ("fold", "plane", "prototype", "s_agree", "s_margin", "s_dist",
                                     "flat_stored", "pass_stored")

AGREE_GRID_SIZE = 20
DIST_GRID_SIZE = 20
MARGIN_GRID_MAX = 6

DEFAULT_TARGET = 0.97
DEFAULT_CONFIDENCE = 0.95
DEFAULT_EPS_FLAT = 0.005
DEFAULT_RETENTION = 0.97
DEFAULT_CURVE_TARGETS: Tuple[float, ...] = (0.90, 0.95, 0.97, 0.98, 0.99)

CURVE_COLUMNS = ("target", "feasible", "agree_min", "margin_min", "dist_max",
                 "calib_accepted_nonflat", "calib_passed_nonflat", "calib_precision_nonflat",
                 "calib_cp_lower", "calib_hit_rate_nonflat")


# -- Clopper-Pearson ------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _log_choose(n: int) -> np.ndarray:
    """log C(n, k) for k = 0..n."""
    lg = np.array([math.lgamma(i + 1.0) for i in range(n + 1)], dtype=np.float64)
    k = np.arange(n + 1)
    return lg[n] - lg[k] - lg[n - k]


@functools.lru_cache(maxsize=None)
def _cp_lower_cached(x: int, n: int, confidence: float) -> float:
    if x == 0:
        return 0.0
    alpha = 1.0 - confidence
    ks = np.arange(x, n + 1)
    logc = _log_choose(n)[x:]
    rest = n - ks

    def upper_tail(p: float) -> float:
        # P(X >= x | p) for X ~ Binomial(n, p); increasing in p. Evaluated in log space.
        terms = logc + ks * math.log(p) + rest * math.log1p(-p)
        top = float(terms.max())
        return math.exp(top) * float(np.exp(terms - top).sum())

    lo, hi = 0.0, 1.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if upper_tail(mid) < alpha:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-13:
            break
    return 0.5 * (lo + hi)


def cp_lower_bound(successes: int, trials: int, confidence: float = DEFAULT_CONFIDENCE) -> float:
    """One-sided Clopper-Pearson lower bound p_L: P(X >= successes | p_L) = 1 - confidence.

    successes = 0 gives 0.0; successes = trials gives (1 - confidence) ** (1 / trials);
    no trials gives 0.0 (nothing is known, so nothing is claimed)."""
    _check_probability(confidence, "confidence")
    if trials <= 0:
        return 0.0
    x, n = int(successes), int(trials)
    if not 0 <= x <= n:
        raise ValueError(f"successes {x} outside 0..{n}")
    return _cp_lower_cached(x, n, float(confidence))


# -- grids ----------------------------------------------------------------------------

def margin_grid(k: int) -> np.ndarray:
    """Candidate margin thresholds m/k: all of 0..k when there are at most MARGIN_GRID_MAX,
    otherwise MARGIN_GRID_MAX evenly spaced m values. Always includes 0."""
    if k < 1:
        raise ValueError(f"k must be >= 1, got {k}")
    all_m = list(range(k + 1))
    if len(all_m) <= MARGIN_GRID_MAX:
        picks = all_m
    else:
        picks = sorted({int(round(i * k / (MARGIN_GRID_MAX - 1))) for i in range(MARGIN_GRID_MAX)})
    return np.asarray([np.float32(m / k) for m in picks], dtype=np.float32)


def quantile_grid(values: np.ndarray, size: int) -> np.ndarray:
    """Up to `size` distinct OBSERVED values spanning the data (method="lower": no
    interpolation, so every candidate is a value the calibration fold produced)."""
    if values.size == 0:
        return np.empty(0, dtype=np.float32)
    q = np.quantile(values.astype(np.float64), np.linspace(0.0, 1.0, size), method="lower")
    return np.unique(q.astype(np.float32))


# -- signal table ---------------------------------------------------------------------

def read_calib_signals(path: Path) -> Dict[str, np.ndarray]:
    """Read a `nosp_knn_prototype signals --fold calib` CSV into aligned arrays.

    Raises ValueError on a missing column, an empty file, or any fold other than calib."""
    path = Path(path)
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        missing = [c for c in REQUIRED_COLUMNS if c not in fields]
        if missing:
            raise ValueError(f"{path}: signals CSV lacks column(s) {missing}")
        rows = list(reader)
    if not rows:
        raise ValueError(f"{path}: no signal rows")
    folds = sorted({str(r["fold"]).strip() for r in rows})
    if folds != ["calib"]:
        raise ValueError(f"{path}: thresholds are fitted on the calib fold only (found {folds})")
    return {
        "plane": np.array([int(float(r["plane"])) for r in rows], dtype=np.int64),
        "prototype": np.array([int(float(r["prototype"])) for r in rows], dtype=np.int64),
        "s_agree": np.array([float(r["s_agree"]) for r in rows], dtype=np.float32),
        "s_margin": np.array([float(r["s_margin"]) for r in rows], dtype=np.float32),
        "s_dist": np.array([float(r["s_dist"]) for r in rows], dtype=np.float32),
        "flat": np.array([int(float(r["flat_stored"])) == 1 for r in rows], dtype=bool),
        "passed": np.array([int(float(r["pass_stored"])) == 1 for r in rows], dtype=bool),
    }


def eligible_mask(t: Dict[str, np.ndarray]) -> np.ndarray:
    """Rows a hit rule can accept: non-flat, with a prototype and a plane, no NaN signal.
    A NaN comparison is false in C++, so a NaN row is never accepted here either."""
    return ((~t["flat"]) & (t["plane"] != NONE_PLANE) & (t["prototype"] != NONE_PROTOTYPE)
            & ~np.isnan(t["s_agree"]) & ~np.isnan(t["s_margin"]) & ~np.isnan(t["s_dist"]))


def build_grids(t: Dict[str, np.ndarray], k: int) -> Dict[str, np.ndarray]:
    el = eligible_mask(t)
    agree = t["s_agree"][el]
    dist = t["s_dist"][el]
    return {
        "agree": quantile_grid(agree[np.isfinite(agree)], AGREE_GRID_SIZE),
        "margin": margin_grid(k),
        "dist": quantile_grid(dist[np.isfinite(dist)], DIST_GRID_SIZE),
    }


def accept_mask(t: Dict[str, np.ndarray], thr: Dict[str, Optional[float]]) -> np.ndarray:
    """Rows the hit rule accepts. A signal whose threshold is None is disabled."""
    mask = eligible_mask(t)
    if thr.get("agree") is not None:
        mask = mask & (t["s_agree"] >= np.float32(thr["agree"]))
    if thr.get("margin") is not None:
        mask = mask & (t["s_margin"] >= np.float32(thr["margin"]))
    if thr.get("dist") is not None:
        mask = mask & (t["s_dist"] <= np.float32(thr["dist"]))
    return mask


def evaluate(t: Dict[str, np.ndarray], thr: Dict[str, Optional[float]], confidence: float) -> Dict[str, Any]:
    n_nonflat = int(np.count_nonzero(~t["flat"]))
    mask = accept_mask(t, thr)
    accepted = int(np.count_nonzero(mask))
    passed = int(np.count_nonzero(mask & t["passed"]))
    return {
        "accepted": accepted,
        "passed": passed,
        "n_nonflat": n_nonflat,
        "precision": passed / accepted if accepted else float("nan"),
        "hit_rate": accepted / n_nonflat if n_nonflat else float("nan"),
        "lower": cp_lower_bound(passed, accepted, confidence),
    }


def _candidates(grids: Dict[str, np.ndarray], enabled: Sequence[str]) -> Iterator[Dict[str, Optional[float]]]:
    axes = [grids[s].tolist() if s in enabled else [None] for s in SIGNAL_ORDER]
    for combo in itertools.product(*axes):
        yield {s: (None if v is None else float(v)) for s, v in zip(SIGNAL_ORDER, combo)}


def _tie_key(thr: Dict[str, Optional[float]], precision: float) -> Tuple[float, float, float, float, float]:
    agree = thr["agree"] if thr["agree"] is not None else -math.inf
    margin = thr["margin"] if thr["margin"] is not None else -math.inf
    dist = -thr["dist"] if thr["dist"] is not None else -math.inf
    return (precision, agree, margin, dist)


# -- the fit --------------------------------------------------------------------------

def _check_probability(value: float, name: str) -> None:
    if not 0.0 < float(value) < 1.0:
        raise ValueError(f"{name} must be in (0, 1), got {value}")


def parse_enabled(text: str) -> Tuple[str, ...]:
    """'agree,dist' -> ('agree', 'dist') in canonical order. Empty text enables nothing."""
    names = {s.strip() for s in text.split(",") if s.strip()}
    unknown = sorted(names - set(SIGNAL_ORDER))
    if unknown:
        raise ValueError(f"unknown signal(s) {unknown}; choose from {list(SIGNAL_ORDER)}")
    return tuple(s for s in SIGNAL_ORDER if s in names)


def fit_hit_rule(t: Dict[str, np.ndarray], k: int, target: float,
                 confidence: float = DEFAULT_CONFIDENCE,
                 enabled: Sequence[str] = SIGNAL_ORDER) -> Dict[str, Any]:
    """The feasible triple with the maximum non-flat hit rate (see the module docstring)."""
    _check_probability(target, "target")
    _check_probability(confidence, "confidence")
    enabled = tuple(s for s in SIGNAL_ORDER if s in set(enabled))
    grids = build_grids(t, k)
    n_nonflat = int(np.count_nonzero(~t["flat"]))
    best_key: Optional[Tuple[float, ...]] = None
    best: Optional[Tuple[Dict[str, Optional[float]], Dict[str, Any]]] = None
    for thr in _candidates(grids, enabled):
        stats = evaluate(t, thr, confidence)
        if stats["accepted"] == 0 or stats["lower"] < target:
            continue
        key = (stats["hit_rate"],) + _tie_key(thr, stats["precision"])
        if best_key is None or key > best_key:
            best_key, best = key, (thr, stats)
    base = {"target": float(target), "confidence": float(confidence), "k": int(k),
            "enabled": list(enabled), "n_nonflat": n_nonflat}
    if best is None:
        return {**base, "feasible": False, "agree": None, "margin": None, "dist": None,
                "accepted": None, "passed": None, "precision": None, "hit_rate": None, "lower": None}
    thr, stats = best
    return {**base, "feasible": True, "agree": thr["agree"], "margin": thr["margin"], "dist": thr["dist"],
            "accepted": stats["accepted"], "passed": stats["passed"], "precision": stats["precision"],
            "hit_rate": stats["hit_rate"], "lower": stats["lower"]}


def curve(t: Dict[str, np.ndarray], k: int, targets: Sequence[float], confidence: float,
          enabled: Sequence[str] = SIGNAL_ORDER) -> List[Dict[str, Any]]:
    """The precision / hit-rate frontier on the calibration fold: one fit per target."""
    return [fit_hit_rule(t, k, target, confidence, enabled) for target in targets]


def thresholds_document(fit: Dict[str, Any], *, k: int, eps_flat: float, retention: float) -> Dict[str, Any]:
    """thresholds.json in the shape nosp_knn_prototype reads (idea32 interface spec)."""
    arm: Dict[str, Any] = {}
    for s in SIGNAL_ORDER:
        arm[SIGNAL_KEY[s]] = fit[s] if fit["feasible"] else None
    arm["feasible"] = bool(fit["feasible"])
    return {"epsilon_flat": float(eps_flat), "retention": float(retention), "k": int(k),
            "arms": {ARM: arm}}


# -- CLI ------------------------------------------------------------------------------

def _csv_cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, float):
        return "" if not math.isfinite(value) else f"{value:.9g}"
    return value


def _json_num(value: Any) -> Any:
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _curve_row(fit: Dict[str, Any]) -> Dict[str, Any]:
    return {"target": fit["target"], "feasible": int(fit["feasible"]),
            "agree_min": fit["agree"], "margin_min": fit["margin"], "dist_max": fit["dist"],
            "calib_accepted_nonflat": fit["accepted"], "calib_passed_nonflat": fit["passed"],
            "calib_precision_nonflat": fit["precision"], "calib_cp_lower": fit["lower"],
            "calib_hit_rate_nonflat": fit["hit_rate"]}


def _write_curve_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(CURVE_COLUMNS)
        for r in rows:
            w.writerow([_csv_cell(r[c]) for c in CURVE_COLUMNS])


def _parse_targets(text: str) -> List[float]:
    out = []
    for part in text.split(","):
        part = part.strip()
        if part:
            value = float(part)
            _check_probability(value, "curve target")
            out.append(value)
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Idea 32 conformal hit-rule calibration (calib fold only).")
    ap.add_argument("--signals", required=True, type=Path, help="nosp_knn_prototype signals --fold calib CSV")
    ap.add_argument("--k", required=True, type=int, help="prototype k (the model's k)")
    ap.add_argument("--out", required=True, type=Path, help="thresholds.json for nosp_knn_prototype heldout/paths")
    ap.add_argument("--target", type=float, default=DEFAULT_TARGET, help="precision target (default 0.97)")
    ap.add_argument("--confidence", type=float, default=DEFAULT_CONFIDENCE, help="one-sided CP confidence")
    ap.add_argument("--eps-flat", type=float, default=DEFAULT_EPS_FLAT, help="recorded in thresholds.json")
    ap.add_argument("--retention", type=float, default=DEFAULT_RETENTION, help="recorded in thresholds.json")
    ap.add_argument("--signals-enabled", default=",".join(SIGNAL_ORDER),
                    help="comma list of agree,margin,dist; a disabled signal is written as null")
    ap.add_argument("--curve-targets", default=",".join(str(x) for x in DEFAULT_CURVE_TARGETS),
                    help="precision targets for the reported precision / hit-rate curve")
    ap.add_argument("--curve-out", type=Path, help="optional CSV of the curve")
    ap.add_argument("--stats-out", type=Path, help="optional JSON: the chosen fit and the curve")
    a = ap.parse_args(argv)
    try:
        enabled = parse_enabled(a.signals_enabled)
        targets = _parse_targets(a.curve_targets)
        table = read_calib_signals(a.signals)
        fit = fit_hit_rule(table, a.k, a.target, a.confidence, enabled)
        doc = thresholds_document(fit, k=a.k, eps_flat=a.eps_flat, retention=a.retention)
        curve_rows = [_curve_row(c) for c in curve(table, a.k, targets, a.confidence, enabled)]
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(doc, indent=2), encoding="utf-8")
        if a.curve_out is not None:
            _write_curve_csv(a.curve_out, curve_rows)
        if a.stats_out is not None:
            stats = {"target": a.target, "confidence": a.confidence, "k": a.k,
                     "calib_rows": int(table["plane"].shape[0]),
                     "fit": {key: _json_num(val) for key, val in fit.items()},
                     "curve": [{key: _json_num(val) for key, val in row.items()} for row in curve_rows]}
            a.stats_out.parent.mkdir(parents=True, exist_ok=True)
            a.stats_out.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    except (ValueError, OSError) as exc:
        print(f"calibrate_hit: {exc}", file=sys.stderr)
        return 1
    state = "feasible" if fit["feasible"] else "INFEASIBLE (no triple reaches the target)"
    print(f"calibrate_hit: k={a.k} target={a.target} {state}; non-flat rows={fit['n_nonflat']}; "
          f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
