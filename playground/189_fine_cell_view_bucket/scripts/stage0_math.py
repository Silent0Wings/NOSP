"""
Idea 189, stage 0: pure arithmetic. No file, no tool and no random number. The flow calls these on the tool's sums.

Gains are percent: 100 * (1 - tree / static).
- pooled gain: a ratio of sums over all rows. The stop rule reads this figure.
- mean over normals: the mean over the 12 normals of each normal's own pooled gain. This is the figure to set
  beside idea 37's stored "gain at normal" (which is a mean over normals too).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple


def seeds_disjoint(build_37: int, build: int, select: int, score: Sequence[int]) -> Tuple[bool, str]:
    """True when no two seeds are equal. Seed 0 is idea 37's build set; A, B and C must differ from it and from each other."""
    if not score:
        return False, "no score seeds"
    named: List[Tuple[int, str]] = [(int(build_37), "build_37"), (int(build), "build"), (int(select), "select")]
    named += [(int(s), f"score[{i}]") for i, s in enumerate(score)]
    for i, (seed_a, name_a) in enumerate(named):
        for seed_b, name_b in named[i + 1:]:
            if seed_a == seed_b:
                return False, f"seed {seed_a} is used by {name_a} and {name_b}"
    return True, "disjoint"


def pooled_gain_pct(tree_sum: float, static_sum: float) -> float:
    """100 * (1 - tree / static). The static sum must be positive."""
    if not static_sum > 0:
        raise ValueError(f"static sum must be positive, got {static_sum}")
    return 100.0 * (1.0 - tree_sum / static_sum)


def gain_pct(rows: Sequence[Dict[str, Any]], tree_key: str = "tree_ray", static_key: str = "static_ray") -> float:
    """Pooled gain over rows: a ratio of sums, not a mean of ratios."""
    if not rows:
        raise ValueError("no rows to pool")
    tree = sum(float(r[tree_key]) for r in rows)
    static = sum(float(r[static_key]) for r in rows)
    return pooled_gain_pct(tree, static)


def mean_normal_gain_pct(rows: Sequence[Dict[str, Any]], key: str = "k") -> float:
    """Mean over the normals (rows grouped by `key`) of each group's pooled gain. Each normal counts once."""
    groups: Dict[Any, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(r[key], []).append(r)
    if not groups:
        raise ValueError("no rows to average")
    gains = [gain_pct(group) for _, group in sorted(groups.items(), key=lambda kv: kv[0])]
    return sum(gains) / len(gains)


def half_gain_angle(curve: Sequence[Tuple[float, float]]) -> Optional[float]:
    """
    curve: (angle in degrees, gain in percent), sorted by angle; the first point is the gain at the normal.
    Returns the angle where the gain first falls to half of its value at the normal, by linear interpolation.
    Returns 0.0 when the gain at the normal is not positive. Returns None when the gain never falls to half
    within the sampled angles (reported as ">= the largest sampled angle").
    """
    if not curve:
        raise ValueError("empty curve")
    g0 = float(curve[0][1])
    if not g0 > 0.0:
        return 0.0
    target = g0 / 2.0
    for (a0, g_prev), (a1, g_next) in zip(curve, curve[1:]):
        g_prev, g_next = float(g_prev), float(g_next)
        if g_next <= target:
            return float(a0) + (g_prev - target) / (g_prev - g_next) * (float(a1) - float(a0))
    return None


def half_gain_value(angle: Optional[float], max_angle: float) -> float:
    """The half-gain angle as a number; None (never reached within the samples) counts as the largest sampled angle."""
    return float(max_angle) if angle is None else float(angle)


def median(values: Sequence[float]) -> float:
    ordered = sorted(float(v) for v in values)
    if not ordered:
        raise ValueError("median of nothing")
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return 0.5 * (ordered[mid - 1] + ordered[mid])


def stop_rule(measure2_pct: Dict[str, float], half_deg: Dict[str, Optional[float]], max_angle: float,
              cfg: Dict[str, Any]) -> Dict[str, Any]:
    """
    The owner's stop rule, fixed before the run. A mesh counts only if its OWN measure-2 gain (pooled, as the stop
    rule reads it) is at least `measure2_min_pct` AND its OWN half-gain angle is at least `half_gain_min_deg`.
    Continue if at least `meshes_needed` meshes count; otherwise stop. The median half-gain angle is reported too.
    The outcome is reported, never the verdict.
    """
    per: Dict[str, Dict[str, Any]] = {}
    counted: List[str] = []
    for name in sorted(measure2_pct):
        gain = float(measure2_pct[name])
        angle = half_deg[name]
        half = half_gain_value(angle, max_angle)
        own = gain >= float(cfg["measure2_min_pct"]) and half >= float(cfg["half_gain_min_deg"])
        per[name] = {"measure2_pct": gain, "half_gain_deg": half,
                     "half_gain_beyond_sampled": angle is None, "counts": own}
        if own:
            counted.append(name)
    needed = int(cfg["meshes_needed"])
    return {
        "outcome": "continue" if len(counted) >= needed else "stop",
        "counted_meshes": counted,
        "meshes_needed": needed,
        "measure2_min_pct": float(cfg["measure2_min_pct"]),
        "half_gain_min_deg": float(cfg["half_gain_min_deg"]),
        "per_mesh": per,
        "half_gain_median_deg": median([per[n]["half_gain_deg"] for n in per]),
    }


def validity_row(mesh: str, fidelity_equal: bool, sets_disjoint: bool, parity_ok: bool) -> Dict[str, Any]:
    """One gate row per mesh. Each field is 1.0 (holds) or 0.0 (fails)."""
    return {
        "unit": mesh,
        "fidelity_equal": 1.0 if fidelity_equal else 0.0,
        "sets_disjoint": 1.0 if sets_disjoint else 0.0,
        "parity_ok": 1.0 if parity_ok else 0.0,
    }
