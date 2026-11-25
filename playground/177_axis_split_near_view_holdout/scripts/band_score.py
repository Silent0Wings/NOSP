"""
Idea 177: the arithmetic of the bands and of the gate, on measured per-view costs. numpy only; no model, no tool.

Every number here is a pooled sum over views that nosp_pred_eval rebuilt and traced:

  model / SAH              sum(model cost) / sum(SAH cost)
  model / best fixed plane sum(model cost) / sum(cost of the one best constant cell of the training views)
  eta                      (sum SAH - sum model) / (sum SAH - sum oracle): the share of the oracle's gain kept

A view is shell * directions + direction, so one direction appears once per distance. Views of one direction are
not independent, so the 95 % range resamples whole directions (idea 56's paired bootstrap), and every arm is
resampled with the same draws so that a ratio stays paired.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

Ci = Tuple[float, float, float]  # (value, low end, high end)
NO_CI: Ci = (float("nan"), float("nan"), float("nan"))


def direction_ids(views: Sequence[int], directions: int) -> np.ndarray:
    return np.asarray(views, np.int64) % int(directions)


def shell_ids(views: Sequence[int], directions: int) -> np.ndarray:
    return np.asarray(views, np.int64) // int(directions)


def split_bootstrap_draws(clusters: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, clusters) direction positions drawn with replacement. Rule 9 keeps random draws in functions
    named split*: these pick which measured directions a resample holds, never a cost."""
    if clusters < 1 or resamples < 1:
        raise ValueError(f"cannot bootstrap {clusters} directions {resamples} times")
    return np.random.default_rng(int(seed)).integers(0, clusters, size=(int(resamples), int(clusters)))


def _finite(*arrays: np.ndarray) -> bool:
    return all(np.isfinite(np.asarray(a, np.float64)).all() for a in arrays)


def pooled_ratio(cost: np.ndarray, baseline: np.ndarray) -> float:
    """sum(cost) / sum(baseline); NaN (which no criterion accepts) unless every value is finite and there is data."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    if not len(cost) or not _finite(cost, baseline) or baseline.sum() <= 0.0:
        return float("nan")
    return float(cost.sum() / baseline.sum())


def pooled_eta(cost: np.ndarray, sah: np.ndarray, oracle: np.ndarray) -> float:
    """(sum SAH - sum cost) / (sum SAH - sum oracle). NaN when the oracle has no gain over SAH to keep."""
    cost, sah, oracle = (np.asarray(a, np.float64) for a in (cost, sah, oracle))
    if not len(cost) or not _finite(cost, sah, oracle):
        return float("nan")
    room = sah.sum() - oracle.sum()
    if room <= 0.0:
        return float("nan")
    return float((sah.sum() - cost.sum()) / room)


def _sums(values: np.ndarray, position: np.ndarray, clusters: int) -> np.ndarray:
    return np.bincount(position, np.asarray(values, np.float64), clusters)


def _percentiles(resampled: np.ndarray, level: float) -> Tuple[float, float]:
    tail = 100.0 * (1.0 - float(level)) / 2.0
    resampled = resampled[np.isfinite(resampled)]
    if not len(resampled):
        return float("nan"), float("nan")
    return float(np.percentile(resampled, tail)), float(np.percentile(resampled, 100.0 - tail))


def ratio_ci(cost: np.ndarray, baseline: np.ndarray, directions: np.ndarray, draws: np.ndarray, level: float) -> Ci:
    """The pooled ratio and its percentile bootstrap range over whole directions."""
    cost, baseline = np.asarray(cost, np.float64), np.asarray(baseline, np.float64)
    if not len(cost) == len(baseline) == len(directions):
        raise ValueError(f"{len(cost)} costs, {len(baseline)} baselines, {len(directions)} directions")
    point = pooled_ratio(cost, baseline)
    if not np.isfinite(point):
        return NO_CI
    ids, position = np.unique(directions, return_inverse=True)
    if draws.shape[1] != len(ids):
        raise ValueError(f"draws cover {draws.shape[1]} directions, the views have {len(ids)}")
    a, b = _sums(cost, position, len(ids)), _sums(baseline, position, len(ids))
    low, high = _percentiles(a[draws].sum(axis=1) / b[draws].sum(axis=1), level)
    return point, low, high


def eta_ci(cost: np.ndarray, sah: np.ndarray, oracle: np.ndarray, directions: np.ndarray, draws: np.ndarray,
           level: float) -> Ci:
    """Pooled eta and its range, the same draws as the ratios. A resample with no oracle gain is left out."""
    point = pooled_eta(cost, sah, oracle)
    if not np.isfinite(point):
        return NO_CI
    ids, position = np.unique(directions, return_inverse=True)
    if draws.shape[1] != len(ids):
        raise ValueError(f"draws cover {draws.shape[1]} directions, the views have {len(ids)}")
    c, s, o = (_sums(x, position, len(ids))[draws].sum(axis=1) for x in (cost, sah, oracle))
    room = s - o
    with np.errstate(divide="ignore", invalid="ignore"):
        resampled = np.where(room > 0.0, (s - c) / room, np.nan)
    low, high = _percentiles(resampled, level)
    return point, low, high


def _column(rows: Mapping[str, Mapping[str, float]], order: Sequence[int], key: str) -> np.ndarray:
    return np.array([float(rows[str(v)][key]) for v in order], np.float64)


def measure_region(arms: Mapping[str, Mapping[str, Mapping[str, float]]], views: Sequence[int], directions: int,
                   seeds: Sequence[Any], *, model_arm: str, resamples: int, seed: int, level: float,
                   other_arms: Sequence[str] = ()) -> Dict[str, Any]:
    """Every number of one region (a band, the near views, the old cap) from the measured rows in arms.json.

    arms: {arm name: {view id: {"cost", "sah", "opt", "degenerate"}}}; the arms "constant" (best fixed plane) and
    "lookup" (nearest trained view) are shared by all seeds, "<model_arm>_seed<N>" is one seed's network.
    Nothing here chooses anything."""
    order = sorted(int(v) for v in views)
    if not order:
        return {"views": 0, "directions": 0, "empty": True, "seeds": {}}
    dirs = direction_ids(order, directions)
    constant = _column(arms["constant"], order, "cost")
    sah = _column(arms["constant"], order, "sah")
    oracle = _column(arms["constant"], order, "opt")
    draws = split_bootstrap_draws(len(np.unique(dirs)), resamples, seed)
    out: Dict[str, Any] = {
        "views": len(order), "directions": int(draws.shape[1]), "empty": False,
        "oracle_vs_sah": ratio_ci(oracle, sah, dirs, draws, level),
        "constant_vs_sah": ratio_ci(constant, sah, dirs, draws, level),
        "constant_eta": eta_ci(constant, sah, oracle, dirs, draws, level),
        "oracle_gain_vs_constant_pct": 100.0 * (1.0 - pooled_ratio(oracle, constant)),
        "seeds": {}}
    for name in ("lookup", *other_arms):
        if name in arms:
            cost = _column(arms[name], order, "cost")
            out[name] = {"vs_sah": ratio_ci(cost, sah, dirs, draws, level),
                         "vs_constant": ratio_ci(cost, constant, dirs, draws, level),
                         "eta": eta_ci(cost, sah, oracle, dirs, draws, level)}
    for one in seeds:
        rows = arms[f"{model_arm}_seed{one}"]
        cost = _column(rows, order, "cost")
        got = {"vs_sah": ratio_ci(cost, sah, dirs, draws, level),
               "vs_constant": ratio_ci(cost, constant, dirs, draws, level),
               "eta": eta_ci(cost, sah, oracle, dirs, draws, level),
               "rejected_picks": int(sum(float(rows[str(v)]["degenerate"]) > 0 for v in order))}
        if "lookup" in arms:
            got["vs_lookup"] = ratio_ci(cost, _column(arms["lookup"], order, "cost"), dirs, draws, level)
        out["seeds"][str(one)] = got
    return out


def gate_row(seed: Any, measured: Mapping[str, Any]) -> Dict[str, Any]:
    """One seed's gate row from the near views: eta, and the upper ends of the two 95 % ranges."""
    got = measured["seeds"][str(seed)] if not measured.get("empty") else None
    nan = float("nan")
    return {"unit": f"seed {seed}",
            "eta": got["eta"][0] if got else nan,
            "ratio_vs_constant_ci_upper": got["vs_constant"][2] if got else nan,
            "ratio_vs_sah_ci_upper": got["vs_sah"][2] if got else nan}


def gate_rows(measured: Mapping[str, Any], seeds: Sequence[Any]) -> List[Dict[str, Any]]:
    return [gate_row(s, measured) for s in seeds]


def row_passes(row: Mapping[str, Any], *, min_eta: float, max_ci_upper: float) -> bool:
    """The gate's three checks on one row; NaN passes nothing. The flow decides through GateSpec with the same
    thresholds; this copy serves the band table and the "works up to" sentence (reported only)."""
    vals = (row.get("eta"), row.get("ratio_vs_constant_ci_upper"), row.get("ratio_vs_sah_ci_upper"))
    if any(v is None or not np.isfinite(float(v)) for v in vals):
        return False
    return float(vals[0]) >= min_eta and float(vals[1]) < max_ci_upper and float(vals[2]) < max_ci_upper


def works_up_to(band_names: Sequence[str], band_upper_deg: Sequence[float], per_band: Mapping[str, Mapping[str, Any]],
                seeds: Sequence[Any], *, min_eta: float, max_ci_upper: float, min_directions: int) -> Dict[str, Any]:
    """The report's sentence. Walk the bands from the nearest outwards: the model "works" in a band when every seed
    passes the gate's three checks there. The answer is the upper edge of the last band that works before the
    first one that does not. Empty bands are skipped; a band with fewer than `min_directions` scored directions is
    marked thin (its ranges are wide) but still read."""
    limit: Optional[float] = None
    notes: List[str] = []
    for name, upper in zip(band_names, band_upper_deg):
        measured = per_band.get(name, {"empty": True})
        if measured.get("empty"):
            notes.append(f"{name}: no test direction")
            continue
        passing = sum(row_passes(gate_row(s, measured), min_eta=min_eta, max_ci_upper=max_ci_upper) for s in seeds)
        thin = measured["directions"] < int(min_directions)
        notes.append(f"{name}: {passing}/{len(seeds)} seeds pass" + (f" (thin: {measured['directions']} directions)" if thin else ""))
        if passing != len(seeds):
            break
        limit = float(upper)
    sentence = (f"works up to {limit:g} degrees from the nearest trained view" if limit is not None
                else "does not work in the nearest band that has test views")
    return {"limit_deg": limit, "sentence": sentence, "notes": notes}


def ranges_overlap(a: Ci, b: Ci) -> bool:
    """Whether two (value, low, high) ranges share a point; False when either is undefined."""
    if not all(np.isfinite(x) for x in (*a, *b)):
        return False
    return a[1] <= b[2] and b[1] <= a[2]


def lookup_note(near: Mapping[str, Any], seeds: Sequence[Any]) -> Dict[str, Any]:
    """Is the nearest-trained-view lookup as good as the network on the near views? "As good" = the 95 % ranges of
    lookup / SAH and of network / SAH overlap, for every seed. Then a table, not a network, is enough."""
    if near.get("empty") or "lookup" not in near:
        return {"overlapping_seeds": 0, "seeds": len(seeds), "table_is_enough": False, "line": ""}
    overlapping = sum(ranges_overlap(near["lookup"]["vs_sah"], near["seeds"][str(s)]["vs_sah"]) for s in seeds)
    enough = overlapping == len(seeds) and len(seeds) > 0
    line = (f"The nearest-trained-view lookup is as good as the network on the near views (the 95 % ranges overlap for "
            f"{overlapping} of {len(seeds)} seeds): a table, not a network, is enough here."
            if enough else
            f"The network's range differs from the nearest-trained-view lookup's on {len(seeds) - overlapping} of "
            f"{len(seeds)} seeds (near views).")
    return {"overlapping_seeds": int(overlapping), "seeds": len(seeds), "table_is_enough": bool(enough), "line": line}


def ci_text(ci: Sequence[float], digits: int = 4) -> str:
    if not np.isfinite(ci[0]):
        return "n/a"
    return f"{ci[0]:.{digits}f} [{ci[1]:.{digits}f}, {ci[2]:.{digits}f}]"


def band_table(band_names: Sequence[str], per_band: Mapping[str, Mapping[str, Any]], seeds: Sequence[Any]) -> List[str]:
    """One markdown table, the bands as columns (plan step 8)."""
    cols = [b for b in band_names]
    def cell(band: str, fn) -> str:
        m = per_band.get(band, {"empty": True})
        return "no views" if m.get("empty") else fn(m)
    lines = ["| | " + " | ".join(f"{b} deg" for b in cols) + " |", "|---|" + "---:|" * len(cols),
             "| scored directions / views | " + " | ".join(cell(b, lambda m: f"{m['directions']} / {m['views']}") for b in cols) + " |",
             "| oracle / SAH | " + " | ".join(cell(b, lambda m: ci_text(m["oracle_vs_sah"])) for b in cols) + " |",
             "| best fixed plane / SAH | " + " | ".join(cell(b, lambda m: ci_text(m["constant_vs_sah"])) for b in cols) + " |",
             "| oracle's gain over the fixed plane (%) | " + " | ".join(cell(b, lambda m: f"{m['oracle_gain_vs_constant_pct']:.2f}") for b in cols) + " |",
             "| nearest-trained-view lookup / SAH | " + " | ".join(cell(b, lambda m: ci_text(m["lookup"]["vs_sah"]) if "lookup" in m else "n/a") for b in cols) + " |",
             "| lookup eta | " + " | ".join(cell(b, lambda m: ci_text(m["lookup"]["eta"], 3) if "lookup" in m else "n/a") for b in cols) + " |"]
    for s in seeds:
        key = str(s)
        lines.append(f"| seed {s}: model / SAH | " + " | ".join(cell(b, lambda m: ci_text(m["seeds"][key]["vs_sah"])) for b in cols) + " |")
        lines.append(f"| seed {s}: model / best fixed plane | " + " | ".join(cell(b, lambda m: ci_text(m["seeds"][key]["vs_constant"])) for b in cols) + " |")
        lines.append(f"| seed {s}: eta | " + " | ".join(cell(b, lambda m: ci_text(m["seeds"][key]["eta"], 3)) for b in cols) + " |")
    return lines
