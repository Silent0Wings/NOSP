"""Idea 176: the pure arithmetic of the count (gain in %, strongest baseline, bootstrap range, decision line).

No timing and no gate here. A gain is in % of the baseline's counted cost: positive = the rule costs less.
"""
from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

import numpy as np

from hash_draws import HashStream

DECISION_THRESHOLD_PCT = 2.0


def gain_percent(rule_total: float, base_total: float) -> float:
    """100 * (1 - rule / baseline). Raises when the baseline is not positive."""
    if not base_total > 0.0:
        raise ValueError("the baseline total must be positive")
    return 100.0 * (1.0 - rule_total / base_total)


def strongest_baseline(totals: Dict[str, float]) -> str:
    """The baseline with the lowest counted total. Ties keep the first name given."""
    if not totals:
        raise ValueError("no baselines")
    best = None
    for name, value in totals.items():
        if best is None or value < totals[best]:
            best = name
    return best


def bootstrap_gain(rule_by_case: Sequence[np.ndarray], base_by_case: Sequence[np.ndarray], n_boot: int,
                   seed: int) -> Tuple[float, float]:
    """95 % range (2.5 and 97.5 percentile) of the pooled gain in %, resampling rays inside each case.

    rule_by_case and base_by_case hold one per-ray counted cost array per case (same length within a case).
    """
    if len(rule_by_case) != len(base_by_case) or not rule_by_case:
        raise ValueError("need matching per-case arrays")
    stream = HashStream("176:bootstrap", seed)
    gains = np.empty(n_boot, dtype=np.float64)
    for b in range(n_boot):
        rule_sum = 0.0
        base_sum = 0.0
        for r, s in zip(rule_by_case, base_by_case):
            n = len(r)
            idx = stream.integers(0, n, n)
            rule_sum += float(r[idx].sum())
            base_sum += float(s[idx].sum())
        gains[b] = gain_percent(rule_sum, base_sum)
    lo, hi = np.percentile(gains, [2.5, 97.5])
    return float(lo), float(hi)


def decision_line(gain: float, lo: float, hi: float, threshold: float = DECISION_THRESHOLD_PCT) -> str:
    """The one decision line of the report."""
    if gain >= threshold:
        verdict = "above 2 %: ask the owner about a timed build"
    else:
        verdict = "under 2 %: rest"
    return (f"counted gain against the strongest baseline: {gain:.2f} % "
            f"(range {lo:.2f} to {hi:.2f}): {verdict}")


def sum_by_name(values: Sequence[float], names: Sequence[str]) -> Dict[str, float]:
    """Helper for the report: totals keyed by name, names in first-seen order."""
    out: Dict[str, float] = {}
    for n, v in zip(names, values):
        out[n] = out.get(n, 0.0) + float(v)
    return out


def pct_share(part: float, whole: float) -> float:
    """Share in % (0 when the whole is 0)."""
    return 0.0 if whole == 0 else 100.0 * part / whole
