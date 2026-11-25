"""
Idea 187 (untimed headroom count for loser 113): the pure helpers. numpy only; no file access; no other idea imported.
Plan: .ignore/implementation/plan_187_mip_residency_headroom.md, sections 3 to 5.

    mip_bytes, budget_bytes        bytes of each mip level (RGBA8) and the byte budget as a share of all mip bytes
    coarse_weight, feedback_score  113's score rule for the previous-frame feedback arm, written out again
    plan_greedy                    113's plan_residency: greedy by score under the byte budget, the same tie order
    residency_plans                113's inline feedback loop (oracle=False) and the oracle (oracle=True: the same call
                                   with the view's own need in place of the previous view's need)
    budget_binding                 113's budget_binding: False when the budget holds every mip the scored views need
    bytes_per_view, mesh_sums      missed and needed bytes per view and in total, and their per-direction sums
    room_percent                   room = (missed feedback - missed oracle) / needed, in percent of the needed bytes
    split_direction_draws                bootstrap draws over the direction ids (a count per id and draw), fixed seed
    tier_statistic                 the tier median over its meshes, with a percentile CI over joint direction draws
    every_tier_rule                "room", "rest", "owner" (mixed) or "blocked", from the tier medians
    constant_plan, distance_score, prefetch_bytes_per_view
                                   reported arms only; they never decide
"""
from __future__ import annotations

from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

BYTES_PER_TEXEL = 4  # RGBA8, as in 113
FIRST_SCORED_VIEW = 2  # views 0 and 1 are cold, as in 113


def mip_bytes(base_side: int, mips: int) -> np.ndarray:
    """Bytes of each mip level, RGBA8, float64 of length `mips`."""
    sides = np.array([base_side >> m for m in range(mips)], np.float64)
    return sides * sides * BYTES_PER_TEXEL


def budget_bytes(textures: int, share: float, bytes_per_mip: Sequence[float]) -> float:
    """The byte budget: a share of all mip bytes of all textures (113's schedule uses the same product)."""
    return float(share) * float(textures) * float(np.sum(np.asarray(bytes_per_mip, np.float64)))


def coarse_weight(mips: int) -> np.ndarray:
    """Preference for coarse mips in (0, 1]: the coarsest level is 1, the finest 1/mips (113's coarse_weight)."""
    return (np.arange(mips, dtype=np.float64) + 1.0) / float(mips)


def feedback_score(need_prev: np.ndarray, resident_prev: np.ndarray, mips: int) -> np.ndarray:
    """113's baseline_score: the needed mips of the previous view first (3), then the previous residency (2), then every
    entry by the coarse weight. (textures, mips) float."""
    return (3.0 * np.asarray(need_prev, np.float64) + 2.0 * np.asarray(resident_prev, np.float64)
            + coarse_weight(mips)[None, :])


def distance_score(predicted_mip: np.ndarray, mips: int) -> np.ndarray:
    """113's distance_score (reported arm): the predicted mip scores first, then the coarse weight. (textures, mips)."""
    levels = np.arange(mips, dtype=np.int64)
    hit = np.asarray(predicted_mip, np.int64)[:, None] == levels[None, :]
    return 2.0 * hit + 0.1 * coarse_weight(mips)[None, :]


def plan_greedy(score: np.ndarray, bytes_per_mip: Sequence[float], budget: float) -> np.ndarray:
    """113's plan_residency: (textures, mips) bool. Greedy by score, highest first; ties go to the coarser mip, then to the
    lower texture index. Scores of zero or less are never kept; an entry that does not fit is skipped and the next tried."""
    score = np.asarray(score, np.float64)
    tex_idx, mip_idx = np.indices(score.shape)
    flat = score.ravel()
    order = np.lexsort((tex_idx.ravel(), -mip_idx.ravel(), -flat))
    cost = np.broadcast_to(np.asarray(bytes_per_mip, np.float64)[None, :], score.shape).ravel()
    resident = np.zeros(score.size, bool)
    used = 0.0
    for i in order:
        if flat[i] <= 0.0:
            break
        if used + cost[i] <= budget:
            resident[i] = True
            used += cost[i]
    return resident.reshape(score.shape)


def residency_plans(need: np.ndarray, bytes_per_mip: Sequence[float], budget: float, *, oracle: bool = False,
                    first: int = FIRST_SCORED_VIEW) -> np.ndarray:
    """Plans of every view, (views, textures, mips) bool, computed in path order as 113's schedule loop does it.

    Feedback (oracle=False): view v is planned from the needs of view v-1 and the plan of view v-1 (113's rule).
    Oracle (oracle=True): view v is planned from its own need and the plan of view v-1. Views before `first` get an
    all-zero score, so they keep nothing, as in 113."""
    need = np.asarray(need, bool)
    n_views, n_tex, n_mip = need.shape
    plans = np.zeros(need.shape, bool)
    resident_prev = np.zeros((n_tex, n_mip), bool)
    for v in range(n_views):
        if v < first or (not oracle and v == 0):
            score = np.zeros((n_tex, n_mip), np.float64)
        else:
            source = v if oracle else v - 1
            score = feedback_score(need[source], resident_prev, n_mip)
        plans[v] = plan_greedy(score, bytes_per_mip, budget)
        resident_prev = plans[v]
    return plans


def budget_binding(need_scored: np.ndarray, bytes_per_mip: Sequence[float], budget: float) -> bool:
    """113's budget_binding: True when the mips the scored views need, all together, do not fit the budget."""
    union = np.asarray(need_scored, bool).any(axis=0)
    total = float((union * np.asarray(bytes_per_mip, np.float64)[None, :]).sum())
    return total > float(budget)


def bytes_per_view(mask: np.ndarray, bytes_per_mip: Sequence[float]) -> np.ndarray:
    """(views,) float: the bytes of the True entries of a (views, textures, mips) mask, per view."""
    b = np.asarray(bytes_per_mip, np.float64)
    return (np.asarray(mask, bool) * b[None, None, :]).sum(axis=(1, 2))


def room_percent(missed_feedback: float, missed_oracle: float, needed: float) -> float:
    """room = (missed feedback - missed oracle) / needed, in percent. NaN when nothing is needed."""
    if not float(needed) > 0.0:
        return float("nan")
    return 100.0 * (float(missed_feedback) - float(missed_oracle)) / float(needed)


def direction_sums(values: np.ndarray, direction_index: np.ndarray, count: int) -> np.ndarray:
    """Per-view values summed into their direction id, length `count`."""
    return np.bincount(np.asarray(direction_index, np.int64), weights=np.asarray(values, np.float64), minlength=int(count))


def mesh_sums(need: np.ndarray, feedback_plans: np.ndarray, oracle_plans: np.ndarray, bytes_per_mip: Sequence[float],
              direction_index: np.ndarray, n_ids: int, first: int = FIRST_SCORED_VIEW) -> Dict[str, object]:
    """One mesh's totals over the scored views (from `first` on): missed bytes of both plans, needed bytes, the room, and
    the per-direction sums of (missed feedback - missed oracle) and of the needed bytes, for the bootstrap."""
    need_s = np.asarray(need, bool)[first:]
    fb_miss = bytes_per_view(need_s & ~np.asarray(feedback_plans, bool)[first:], bytes_per_mip)
    or_miss = bytes_per_view(need_s & ~np.asarray(oracle_plans, bool)[first:], bytes_per_mip)
    need_v = bytes_per_view(need_s, bytes_per_mip)
    dirs = np.asarray(direction_index, np.int64)[first:]
    miss_fb, miss_or, needed = float(fb_miss.sum()), float(or_miss.sum()), float(need_v.sum())
    return {
        "miss_feedback": miss_fb,
        "miss_oracle": miss_or,
        "need": needed,
        "room": room_percent(miss_fb, miss_or, needed),
        "diff_dir": direction_sums(fb_miss - or_miss, dirs, n_ids).tolist(),
        "need_dir": direction_sums(need_v, dirs, n_ids).tolist(),
    }


def split_direction_draws(n_ids: int, resamples: int, seed: int) -> np.ndarray:
    """Bootstrap draws over the direction ids: (resamples, n_ids) float counts, each row summing to n_ids. Fixed seed, so
    the same draws come out on every machine. The same draws are used for every mesh of a tier (a joint resample)."""
    rng = np.random.default_rng(int(seed))
    picks = rng.integers(0, int(n_ids), size=(int(resamples), int(n_ids)))
    counts = np.zeros((int(resamples), int(n_ids)), np.float64)
    for b in range(int(resamples)):
        counts[b] = np.bincount(picks[b], minlength=int(n_ids))
    return counts


def _room_draws(diff: np.ndarray, needed: np.ndarray, counts: np.ndarray) -> np.ndarray:
    num = counts @ np.asarray(diff, np.float64)
    den = counts @ np.asarray(needed, np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(den > 0.0, 100.0 * num / den, np.nan)


def tier_statistic(diffs: Sequence[Sequence[float]], needs: Sequence[Sequence[float]], counts: np.ndarray,
                   level: float = 0.95) -> Dict[str, object]:
    """One tier: the median over its meshes of each mesh's room, and a percentile CI from the joint direction draws (each
    draw re-weights the direction ids once for every mesh of the tier, then takes the median over the meshes)."""
    point: List[float] = []
    for d, n in zip(diffs, needs):
        total = float(np.sum(n))
        point.append(100.0 * float(np.sum(d)) / total if total > 0.0 else float("nan"))
    draws = np.vstack([_room_draws(d, n, counts) for d, n in zip(diffs, needs)])
    joint = np.median(draws, axis=0)
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.nanpercentile(joint, [100.0 * alpha, 100.0 * (1.0 - alpha)])
    return {"median": float(np.median(point)), "ci_lower": float(lo), "ci_upper": float(hi),
            "per_mesh": [float(x) for x in point], "resamples": int(counts.shape[0])}


def every_tier_rule(values: Mapping[str, float], threshold: float) -> str:
    """The owner's rule on the tier medians: "room" when every tier is above the threshold, "rest" when every tier is
    under it, "owner" when the tiers are mixed (or one sits exactly on it), "blocked" when there is no finite value."""
    if not values:
        return "blocked"
    vals = [float(v) for v in values.values()]
    if any(not np.isfinite(v) for v in vals):
        return "blocked"
    if all(v > float(threshold) for v in vals):
        return "room"
    if all(v < float(threshold) for v in vals):
        return "rest"
    return "owner"


def constant_plan(n_views: int, n_tex: int, n_mip: int, bytes_per_mip: Sequence[float], budget: float,
                  first: int = FIRST_SCORED_VIEW) -> np.ndarray:
    """113's constant ablation (reported only): the coarse-mip plan, the same on every view from `first` on."""
    score = np.broadcast_to(coarse_weight(n_mip)[None, :], (n_tex, n_mip)).copy()
    plan = plan_greedy(score, bytes_per_mip, budget)
    out = np.zeros((n_views, n_tex, n_mip), bool)
    out[first:] = plan
    return out


def prefetch_bytes_per_view(plans: np.ndarray, bytes_per_mip: Sequence[float], first: int = FIRST_SCORED_VIEW) -> float:
    """Bytes newly brought in per scored view (reported only), counted as 113 counts them: the previous plan starts empty."""
    plans = np.asarray(plans, bool)
    b = np.asarray(bytes_per_mip, np.float64)
    prev = np.zeros(plans.shape[1:], bool)
    total = 0.0
    for v in range(first, plans.shape[0]):
        total += float(((plans[v] & ~prev) * b[None, :]).sum())
        prev = plans[v]
    return total / float(max(plans.shape[0] - first, 1))
