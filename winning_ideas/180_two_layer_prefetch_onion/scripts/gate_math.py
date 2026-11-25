"""Idea 180: the gate's arithmetic. The base is idea 165's scripts/gate_math.py (copied: pooled ratio, worst of 3
seeds, median over meshes, joint bootstrap over the held-out views, A/A control); the decision is this idea's gate
(option A, confirmed by the owner 2026-11-24).

Inputs are measured frame times, arrays of shape (seeds, meshes, views): per view, the whole frame time of one arm
(max(GPU, host submit) + host decision; layer 2's prefetch work is inside the GPU time and the submit of the frame that
issues it). Nothing here is a measurement; it only combines measured arrays.

Per tier, against one baseline:
  1. worst of 3 seeds: each mesh keeps the seed with the largest pooled ratio (arm / baseline);
  2. the tier's point ratio is the median over the tier's meshes of those worst ratios, and must be below 1;
  3. the upper end of the 95 % bootstrap range (10000 resamples of the held-out views, the same view indices for every
     mesh of the tier, seed 20261109) must be below 1.
Gate A, per tier: (two160 vs V2 on winner 160's own path) AND (two160 vs the whole-mesh draw on that path) AND
(two160 vs V2 on idea 163's 0.5 degrees per frame path). A/A control: the live baseline against its twin on the gate
paths, within 0.25 % of 1 with a half-width of at most 0.5 %; otherwise INCOMPLETE, not FAIL.
"""
from __future__ import annotations

from typing import Dict, Sequence

import numpy as np

BOOT_N = 10000
BOOT_SEED = 20261109
AA_RATIO_MAX = 0.0025
AA_HALF_WIDTH_MAX = 0.005
GATE_CHECKS = ("own_vs_v2", "own_vs_whole", "fast_vs_v2")


def pooled_ratio(num: np.ndarray, den: np.ndarray, view_idx=None) -> np.ndarray:
    """Per mesh: sum over the chosen views of num divided by the same sum of den. num, den: (meshes, views)."""
    if view_idx is not None:
        num, den = num[:, view_idx], den[:, view_idx]
    return num.sum(axis=1) / den.sum(axis=1)


def worst_seed_choice(arm: np.ndarray, base: np.ndarray) -> np.ndarray:
    """arm, base: (seeds, meshes, views). Returns (meshes,) the index of the worst seed per mesh (largest ratio)."""
    ratios = np.stack([pooled_ratio(arm[s], base[s]) for s in range(arm.shape[0])])  # (seeds, meshes)
    return ratios.argmax(axis=0)


def tier_ratio(arm: np.ndarray, base: np.ndarray) -> Dict[str, object]:
    """Point estimate of one tier against one baseline, worst seed per mesh, then the median over meshes."""
    arm, base = np.asarray(arm, np.float64), np.asarray(base, np.float64)
    if arm.shape != base.shape or arm.ndim != 3 or arm.size == 0:
        raise ValueError(f"arm {arm.shape} and baseline {base.shape} must be equal (seeds, meshes, views) arrays")
    if not (np.isfinite(arm).all() and np.isfinite(base).all() and (arm > 0).all() and (base > 0).all()):
        raise ValueError("a frame time is not finite and positive")
    seeds = worst_seed_choice(arm, base)
    mesh_idx = np.arange(arm.shape[1])
    o = arm[seeds, mesh_idx]  # (meshes, views), the worst seed's arrays
    b = base[seeds, mesh_idx]
    per_mesh = pooled_ratio(o, b)
    return dict(seed_per_mesh=seeds.tolist(), per_mesh=per_mesh.tolist(), median=float(np.median(per_mesh)), o=o, b=b)


def split_bootstrap_draws(clusters: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, clusters) view positions, drawn with replacement (idea 165's helper, as idea 56's: rule 9 keeps
    random draws in functions named split*; they pick which measured views a resample holds, never a cost)."""
    if clusters < 1 or resamples < 1:
        raise ValueError(f"cannot bootstrap {clusters} views {resamples} times")
    return np.random.default_rng(seed).integers(0, clusters, size=(resamples, clusters))


def bootstrap_upper(o: np.ndarray, b: np.ndarray, n: int = BOOT_N, seed: int = BOOT_SEED, q: float = 0.975,
                    lo_q: float = 0.025) -> Dict[str, float]:
    """Joint resampling of the held-out views (the same view indices for all meshes of the tier). o, b: (meshes, views)."""
    draws = split_bootstrap_draws(o.shape[1], n, seed)
    stats = np.empty(n)
    for i in range(n):
        stats[i] = np.median(pooled_ratio(o, b, draws[i]))
    lo, hi = float(np.quantile(stats, lo_q)), float(np.quantile(stats, q))
    return dict(lo=lo, hi=hi, half_width=(hi - lo) / 2.0)


def gate_tier(arm: np.ndarray, base: np.ndarray, n: int = BOOT_N) -> Dict[str, object]:
    """One tier against one baseline: the point ratio, the CI upper end and the verdict of the two checks."""
    t = tier_ratio(arm, base)
    ci = bootstrap_upper(t["o"], t["b"], n=n)
    return dict(median=t["median"], per_mesh=t["per_mesh"], seed_per_mesh=t["seed_per_mesh"], ci=ci,
                passed=bool(t["median"] < 1.0 and ci["hi"] < 1.0))


def aa_check(a_first: np.ndarray, a_second: np.ndarray, n: int = BOOT_N) -> Dict[str, object]:
    """A/A control of one tier: the same arm twice (seeds, meshes, views). INCOMPLETE when the limits fail."""
    t = tier_ratio(a_first, a_second)
    ci = bootstrap_upper(t["o"], t["b"], n=n)
    ok = abs(t["median"] - 1.0) <= AA_RATIO_MAX and ci["half_width"] <= AA_HALF_WIDTH_MAX
    return dict(ratio=t["median"], half_width=ci["half_width"], ok=bool(ok))


def decide_tier(checks: Dict[str, Dict[str, object]], aa_ok: bool) -> str:
    """Gate A for one tier. checks: {'own_vs_v2', 'own_vs_whole', 'fast_vs_v2'} -> gate_tier results. 'INCOMPLETE'
    when the A/A control failed; else 'PASS' only when all three checks passed, else 'FAIL'."""
    missing = [k for k in GATE_CHECKS if k not in checks]
    if missing:
        raise ValueError(f"gate checks missing: {missing}")
    if not aa_ok:
        return "INCOMPLETE"
    return "PASS" if all(bool(checks[k]["passed"]) for k in GATE_CHECKS) else "FAIL"


def gate_row(tier: str, checks: Dict[str, Dict[str, object]]) -> Dict[str, object]:
    """The GateSpec row of one tier: the six gated numbers."""
    return {"unit": tier,
            "own_ratio_vs_v2": checks["own_vs_v2"]["median"], "own_ci_upper_vs_v2": checks["own_vs_v2"]["ci"]["hi"],
            "own_ratio_vs_whole": checks["own_vs_whole"]["median"], "own_ci_upper_vs_whole": checks["own_vs_whole"]["ci"]["hi"],
            "fast_ratio_vs_v2": checks["fast_vs_v2"]["median"], "fast_ci_upper_vs_v2": checks["fast_vs_v2"]["ci"]["hi"]}


def frame_ns(cold_ns: float, warm_ns: float, host_submit_ns: float, host_decide_ns: float) -> float:
    """One view's whole frame time (ns per frame), idea 149's rule as ideas 160 and 165 use it: the GPU part is the mean
    of the cold and the warm pass; frame = max(GPU, host submit) + host decision. Every cost of the arm is inside it:
    a prefetch is submitted in the timed frame that issues it, and the predictor runs inside the timed decision."""
    gpu = 0.5 * (float(cold_ns) + float(warm_ns))
    return max(gpu, float(host_submit_ns)) + float(host_decide_ns)


def pct(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = arm / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"


def holes_report(wrong_parts: Sequence[float], visible: Sequence[float]) -> float:
    """Holes (wrongly hidden parts) as a share of visible parts. Reported only; never a criterion."""
    v = float(np.sum(visible))
    return float(np.sum(wrong_parts)) / v if v > 0 else 0.0


def quick_early_stop(ratio_own: float, ratio_fast: float, wasted_pct_own: float, wasted_pct_fast: float,
                     wasted_max_pct: float = 30.0) -> bool:
    """The plan's quick-run stop: two160 slower than V2 on BOTH gate paths with wasted prefetches above the limit."""
    slower = ratio_own >= 1.0 and ratio_fast >= 1.0
    return bool(slower and max(wasted_pct_own, wasted_pct_fast) > wasted_max_pct)
