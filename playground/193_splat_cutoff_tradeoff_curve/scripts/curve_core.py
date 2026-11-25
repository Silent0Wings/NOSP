"""Pure helpers for idea 193 (splat cutoff trade-off curve). numpy only: no file, no process, no random draw.

A margin is added to a raw cutoff and the result is clipped to [0, 1] (idea 185's apply_margin does the same).
A share is a fraction of views. A removal is the percent of sort keys saved against no cutoff (b0_frustum).
"""
from __future__ import annotations

import math
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

MARGIN_TOL = 1e-12
PSNR_CAP_DB = 200.0  # the evaluator's PSNR for an exact match (lossless view)


def clip_unit(raw, margin: float) -> np.ndarray:
    """Raw cutoff plus margin, clipped to [0, 1]. The margin must be a finite number >= 0."""
    m = float(margin)
    if not math.isfinite(m) or m < 0.0:
        raise ValueError(f"margin must be a finite number >= 0, got {margin}")
    return np.clip(np.asarray(raw, dtype=np.float64) + m, 0.0, 1.0)


def margins_for_arm(listed: Sequence[float], own: float, include_own: bool = True) -> List[Tuple[float, str]]:
    """The arm's margins, sorted, as (margin, label). Each listed value appears once. The arm's own margin is
    added once (label 'own'); when the list already holds it the label is 'list+own'."""
    out: List[Tuple[float, str]] = []
    for m in sorted(float(x) for x in listed):
        if not any(abs(m - q) <= MARGIN_TOL for q, _ in out):
            out.append((m, "list"))
    if include_own:
        own_m = float(own)
        if not math.isfinite(own_m) or own_m < 0.0:
            raise ValueError(f"own margin must be a finite number >= 0, got {own}")
        hits = [i for i, (q, _) in enumerate(out) if abs(q - own_m) <= MARGIN_TOL]
        if hits:
            out[hits[0]] = (out[hits[0]][0], "list+own")
        else:
            out.append((own_m, "own"))
            out.sort(key=lambda t: t[0])
    return out


def _finite_or_low(psnr) -> np.ndarray:
    v = np.asarray(psnr, dtype=np.float64).reshape(-1)
    return np.where(np.isfinite(v), v, -np.inf)


def share_at(psnr, floor_db: float) -> float:
    """Fraction of views at floor_db dB or more. A missing or NaN PSNR counts as below the floor."""
    v = _finite_or_low(psnr)
    if v.size == 0:
        return float("nan")
    return float(np.mean(v >= float(floor_db)))


def removal_pct(arm_keys: float, b0_keys: float) -> float:
    """Percent of the no-cutoff sort keys that the arm does not sort."""
    if not float(b0_keys) > 0.0:
        return float("nan")
    return 100.0 * (1.0 - float(arm_keys) / float(b0_keys))


def arm_summary(psnr, arm_keys: float, b0_keys: float, floors: Sequence[float] = (40.0, 35.0, 30.0)) -> Dict[str, float]:
    """One curve point: keys, removal, share of views at each floor, worst and mean PSNR."""
    v = _finite_or_low(psnr)
    out: Dict[str, float] = {
        "tile_keys": float(arm_keys),
        "removal_pct": removal_pct(arm_keys, b0_keys),
        "worst_psnr_db": float(np.min(v)) if v.size else float("nan"),
        "mean_psnr_db": float(np.mean(v)) if v.size else float("nan"),
    }
    for f in floors:
        out[f"share_{int(f)}db"] = share_at(psnr, f)
    out["median_psnr_db"] = float(np.median(v)) if v.size else float("nan")
    out["views_at_cap"] = float(np.sum(v >= PSNR_CAP_DB)) if v.size else 0.0
    return out


def best_margin(rows: Sequence[Dict[str, object]], arm: str, floor_db: float, share: float) -> Optional[Dict[str, object]]:
    """The largest removal of one arm over its margins that keeps at least `share` of the views at floor_db dB.
    Ties go to the smaller margin. None when no margin of the arm meets the level."""
    key = f"share_{int(floor_db)}db"
    ok = [r for r in rows if r["arm"] == arm and float(r[key]) >= float(share) - 1e-12]
    if not ok:
        return None
    best = min(ok, key=lambda r: (-float(r["removal_pct"]), float(r["margin"])))
    return {"margin": float(best["margin"]), "removal_pct": float(best["removal_pct"]),
            "label": str(best.get("label", ""))}


def matched_quality(rows: Sequence[Dict[str, object]], arms: Sequence[str], floor_db: float,
                    share: float) -> Dict[str, Optional[Dict[str, object]]]:
    """At one quality level, the best margin of each arm (None where no margin meets the level)."""
    return {a: best_margin(rows, a, floor_db, share) for a in arms}


def shares(parts: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
    """Each part's share of the sum of the measured parts, in percent. A part given as None was not measured: it
    gets None and is left out of the sum. Nothing measured gives None for every part."""
    measured = {k: float(v) for k, v in parts.items() if v is not None}
    total = sum(measured.values())
    return {k: (100.0 * measured[k] / total if k in measured and total > 0.0 else None) for k in parts}


def points_minus(best: Dict[str, Optional[Dict[str, object]]], arm: str, ref: str) -> Optional[float]:
    """Removal of arm minus removal of ref, in points. None when either arm has no margin at the level."""
    a, b = best.get(arm), best.get(ref)
    if a is None or b is None:
        return None
    return float(a["removal_pct"]) - float(b["removal_pct"])
