"""Idea 165: the standard gate's arithmetic (owner standard gate, PLAYGROUND_RULES section 16).

Inputs are measured frame times, arrays of shape (seeds, meshes, views): per view, the summed whole frame time of
one arm (max(GPU, host submit) + host decision, every cost inside). Nothing here is a measurement; it only combines
measured arrays.

Verdict per tier, against one baseline:
  1. worst of 3 seeds: each mesh keeps the seed with the largest pooled ratio (onion / baseline);
  2. the tier's point ratio is the median over the tier's meshes of those worst ratios, and must be below 1;
  3. the 95 % bootstrap upper end (10000 resamples of the held-out views, the same view indices for every mesh of
     the tier, seed 20261109) must be below 1.
A/A control: the baseline against itself, run twice (adjacent, alternating): the ratio must be within 0.25 % of 1
and the CI half-width at most 0.5 %; otherwise the gate is INCOMPLETE, not FAIL.
"""
from __future__ import annotations

from typing import Dict, Sequence

import numpy as np

BOOT_N = 10000
BOOT_SEED = 20261109
AA_RATIO_MAX = 0.0025
AA_HALF_WIDTH_MAX = 0.005


def pooled_ratio(num: np.ndarray, den: np.ndarray, view_idx=None) -> np.ndarray:
    """Per mesh: sum over the chosen views of num divided by the same sum of den. num, den: (meshes, views)."""
    if view_idx is not None:
        num, den = num[:, view_idx], den[:, view_idx]
    return num.sum(axis=1) / den.sum(axis=1)


def worst_seed_choice(onion: np.ndarray, base: np.ndarray) -> np.ndarray:
    """onion, base: (seeds, meshes, views). Returns (meshes,) the index of the worst seed per mesh (largest ratio)."""
    ratios = np.stack([pooled_ratio(onion[s], base[s]) for s in range(onion.shape[0])])  # (seeds, meshes)
    return ratios.argmax(axis=0)


def tier_ratio(onion: np.ndarray, base: np.ndarray) -> Dict[str, object]:
    """Point estimate of one tier against one baseline, worst seed per mesh, then the median over meshes."""
    seeds = worst_seed_choice(onion, base)
    mesh_idx = np.arange(onion.shape[1])
    o = onion[seeds, mesh_idx]  # (meshes, views), the worst seed's arrays
    b = base[seeds, mesh_idx]
    per_mesh = pooled_ratio(o, b)
    return dict(seed_per_mesh=seeds.tolist(), per_mesh=per_mesh.tolist(), median=float(np.median(per_mesh)),
                o=o, b=b)


def split_bootstrap_draws(clusters: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, clusters) view positions, drawn with replacement (the same helper as idea 56's split_bootstrap_draws:
    rule 9 keeps random draws in functions named split*; they pick which measured views a resample holds, never a cost)."""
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


def gate_tier(onion: np.ndarray, base: np.ndarray) -> Dict[str, object]:
    """One tier against one baseline: the point ratio, the CI upper end and the verdict of the two checks."""
    t = tier_ratio(onion, base)
    ci = bootstrap_upper(t["o"], t["b"])
    return dict(median=t["median"], per_mesh=t["per_mesh"], seed_per_mesh=t["seed_per_mesh"], ci=ci,
                passed=bool(t["median"] < 1.0 and ci["hi"] < 1.0))


def aa_check(a_first: np.ndarray, a_second: np.ndarray) -> Dict[str, object]:
    """A/A control of one tier: the same arm twice (seeds, meshes, views). INCOMPLETE when the limits fail."""
    t = tier_ratio(a_first, a_second)
    ci = bootstrap_upper(t["o"], t["b"])
    ok = abs(t["median"] - 1.0) <= AA_RATIO_MAX and ci["half_width"] <= AA_HALF_WIDTH_MAX
    return dict(ratio=t["median"], half_width=ci["half_width"], ok=bool(ok))


def decide_tier(onion: np.ndarray, base_strong: np.ndarray, base_whole: np.ndarray, aa: Dict[str, object]) -> str:
    """'INCOMPLETE' when the A/A control fails; else 'PASS' only when the tuned onion beats both baselines, else 'FAIL'."""
    if not aa["ok"]:
        return "INCOMPLETE"
    s = gate_tier(onion, base_strong)
    w = gate_tier(onion, base_whole)
    return "PASS" if (s["passed"] and w["passed"]) else "FAIL"


def gate_sentence(tier: str, per_mesh_count: int) -> str:
    """The gate text for one tier, as written in the README and the config."""
    return (f"{tier}: over {per_mesh_count} merged meshes and the held-out views, the median over meshes of the tuned "
            "onion's worst-of-3-seeds whole frame time (per-view-reset protocol) is below winner 160's V2 setting run in the "
            "same tool and protocol AND below the whole-mesh draw, and the upper end of the 95 % bootstrap range is below 1 "
            "against each.")


def holes_report(wrong_parts: Sequence[int], visible: Sequence[int]) -> float:
    """Holes (wrongly hidden parts) as a share of visible parts. Reported only; never a criterion."""
    v = float(np.sum(visible))
    return float(np.sum(wrong_parts)) / v if v > 0 else 0.0
