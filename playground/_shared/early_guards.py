"""
Early guards: cheap, untimed checks a flow runs on data it already has (masks, labels, per-view counts) BEFORE its timed GPU
draw, so a run that a guard would block ends INCOMPLETE (BLOCKED) in seconds instead of after hours of timing (owner
2026-11-16, "runs must be faster": idea 122 timed for 3 h, then ended on the network-must-decide guard).

Pure numpy, no file or process access, no random draw. Each function returns '' (or None-free values) when the data pass,
else a one-line reason the caller puts in its INCOMPLETE ("BLOCKED: ...") message. The flows keep their own post-timing
guards: an early guard is a copy run first, never a replacement.

Which existing guard each function mirrors (same rule, same order of checks, same wording where one exists):

    degenerate_reason       idea 121 mask_core.degenerate_reason (owner round 51, the network-must-decide guard): the drawn
                            mask equals the complement of the removable groups on every view, keeps or drops everything,
                            is the same on every view, or more than 90 % of the views share one mask. Idea 122's
                            pooled_async_core.degenerate is the per-frame form of the same guard (needs the async draw's
                            frame log, so it cannot run before the draw; the mask-side half of it is this function).
    top_mask_share          the "90 % on one mask" part of the above, as a number (reported beside the reason)
    hole_shares             idea 121 mask_core.hole_shares and idea 100's masks stage (pooled and worst-view share of the
                            visible groups the mask does not draw; a view with no visible group counts 0)
    hole_budget_problem     idea 121 mask_core.hole_problem (pooled share above factor x idea 100's hole budget) and idea
                            100 node_core.choose_tau (the calibration poses' pooled drop share is at most the budget)
    flip_floor_problem      idea 114 pick_ray_first_node_core.flip_share_problem (owner round 51 floor and decision 58):
                            the pooled share (sum of counts / sum of opportunities) at least `floor` and at least
                            `view_share_min` of the views with a non-zero share; on per-view arrays instead of CSV rows
    tier_shortfall_problem  idea 95 size_core.tier_shortfalls as idea 100's score stage reads it (a full run with a tier
                            short of meshes is INCOMPLETE); the tier list is passed in, so this module imports nothing

Batched-inference helpers (owner 2026-11-16 item 2: one batched ONNX call per mesh and seed instead of one call per view,
with the per-view latency still measured and reported on a fixed sample):

    sample_rows             a fixed, evenly spaced sample of view positions (no random draw; repo rule 9)
    near_threshold_views    views with a probability within eps of the threshold (where batched and per-view rounding
                            could disagree on the walk; the caller recomputes those views one at a time)
    batch_mismatch          '' when the batched outputs equal the per-view ones on the sample, else the reason
    latency_summary         p50, p95 and mean in microseconds of per-call wall times (warm-up excluded by the caller)
    ort_threads_from_env    NOSP_ORT_THREADS (default 1), the intra-op thread count of an untimed batched call
"""
from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Sequence, Tuple

import numpy as np

TOP_MASK_SHARE_MAX = 0.9  # idea 121's "more than 90 % of the views on one mask" (owner round 51)


def _mask(mask: Any, removable: Any) -> Tuple[np.ndarray, np.ndarray]:
    m = np.asarray(mask).astype(bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] != rem.size:
        raise ValueError(f"mask {m.shape} must be (views, {rem.size}) with at least one view")
    return m, rem


def top_mask_share(mask: Any) -> float:
    """The share of the views that draw the most common mask (1.0 when every view draws the same one). ValueError for an
    empty or non-2-D mask."""
    m = np.asarray(mask).astype(bool)
    if m.ndim != 2 or m.shape[0] == 0:
        raise ValueError(f"mask {m.shape} must be (views, groups) with at least one view")
    _, counts = np.unique(m, axis=0, return_counts=True)
    return float(counts.max()) / float(m.shape[0])


def degenerate_reason(mask: Any, removable: Any, top_share_max: float = TOP_MASK_SHARE_MAX) -> str:
    """The network-must-decide guard on a drawn mask (views, G) bool, 1 = the group is drawn. '' when the mask is not
    degenerate, else the reason: it equals the complement of the removable groups on every view (the baseline's own rule,
    checked first because it is also 'the same on every view' and says more), keeps or drops everything (share drawn 0 or
    1), is the same on every view, or more than top_share_max of the views share one mask. Mirrors idea 121's
    mask_core.degenerate_reason. ValueError on a shape mismatch."""
    m, rem = _mask(mask, removable)
    if (m == ~rem[None, :]).all():
        return "the mask equals the complement of the removable groups on every view"
    share = float(m.mean())
    if share in (0.0, 1.0):
        return f"the mask keeps or drops everything (share drawn {share:g})"
    if (m == m[0:1]).all():
        return "the mask is the same on every view"
    top = top_mask_share(m)
    if top > float(top_share_max):
        return (f"more than {100.0 * float(top_share_max):g} % of the views share one mask ({100.0 * top:.1f} % of "
                f"{m.shape[0]} views)")
    return ""


def hole_shares(visible: Any, drawn: Any) -> Tuple[float, float]:
    """(pooled, worst view) share of the visible groups the mask does not draw. A view with no visible group counts 0;
    no visible group at all gives (0, 0). ValueError on a shape mismatch."""
    vis = np.asarray(visible, bool)
    d = np.asarray(drawn).astype(bool)
    if vis.ndim != 2 or vis.shape != d.shape:
        raise ValueError(f"visible {vis.shape} and drawn {d.shape} must be the same (views, G) shape")
    holes = vis & ~d
    total = int(vis.sum())
    pooled = float(holes.sum()) / total if total else 0.0
    if vis.shape[0] == 0:
        return pooled, 0.0
    per_view = vis.sum(axis=1)
    worst = float(np.max(np.where(per_view > 0, holes.sum(axis=1) / np.maximum(per_view, 1), 0.0)))
    return pooled, worst


def hole_budget_problem(pooled: Any, hole_budget: Any, factor: float = 1.0, slack: float = 0.0,
                        where: str = "the calibration views") -> str:
    """'' when the pooled hole share is at most factor x hole_budget + slack, else the reason. `slack` is an absolute share
    the caller may allow for a known rounding tie (e.g. one visible group of the pooled count, when the threshold is itself
    one of the calibration probabilities). Mirrors idea 121's hole_problem and idea 100's choose_tau rule. ValueError for
    a negative budget, factor or slack."""
    if not (float(hole_budget) >= 0.0 and float(factor) >= 0.0 and float(slack) >= 0.0):
        raise ValueError("the hole budget, the factor and the slack must not be negative")
    limit = float(factor) * float(hole_budget)
    if float(pooled) > limit + float(slack):
        return (f"the pooled hole share on {where} is {float(pooled):.6f}, above {float(factor):g} x the hole budget "
                f"({float(hole_budget):g}) = {limit:.6f}" + (f" (+ slack {float(slack):.2g})" if slack else ""))
    return ""


def flip_floor_problem(counts: Any, opportunities: Any, floor: float, view_share_min: float, label: str = "arm") -> str:
    """'' when the pooled share sum(counts) / sum(opportunities) is at least `floor` and at least `view_share_min` of the
    views have a non-zero share (a view with no opportunity counts as zero), else the reason (with up to 5 zero views by
    position). Idea 114's flip floor: counts = order flips, opportunities = both-hit inner nodes, floor 0.01,
    view_share_min 0.90. ValueError for empty or mismatched arrays or negative counts."""
    c = np.asarray(counts, np.float64).reshape(-1)
    o = np.asarray(opportunities, np.float64).reshape(-1)
    if c.size == 0 or c.shape != o.shape:
        raise ValueError(f"counts {c.shape} and opportunities {o.shape} must be one non-empty value per view")
    if (c < 0).any() or (o < 0).any():
        raise ValueError("counts and opportunities must not be negative")
    total = float(o.sum())
    if total == 0.0:
        return f"degenerate: {label} has no opportunity on any of the {c.size} views"
    pooled = float(c.sum()) / total
    shares = np.where(o > 0, c / np.maximum(o, 1e-300), 0.0)
    nonzero = float((shares > 0).mean())
    if pooled >= float(floor) and nonzero >= float(view_share_min):
        return ""
    zero = [int(i) for i in np.flatnonzero(shares <= 0)[:5]]
    return (f"degenerate: {label} pooled share {100.0 * pooled:.2f} % (floor {100.0 * float(floor):g} %), "
            f"{100.0 * nonzero:.1f} % of views with a non-zero share (floor {100.0 * float(view_share_min):g} %), "
            f"zero views {zero}")


def tier_shortfall_problem(tier_by_mesh: Mapping[str, str], tiers: Sequence[str], per_tier: int) -> str:
    """'' when every tier in `tiers` has at least per_tier meshes in tier_by_mesh, else one '; '-joined line per short
    tier (idea 95's size_core.tier_shortfalls wording)."""
    out = []
    for tier in tiers:
        have = sorted(m for m, t in tier_by_mesh.items() if t == tier)
        if len(have) < int(per_tier):
            out.append(f"{tier}: {len(have)} of {int(per_tier)} merged meshes kept ({', '.join(have) or 'none'})")
    return "; ".join(out)


# -- batched inference ------------------------------------------------------------------------------------------------

def sample_rows(n: int, k: int) -> np.ndarray:
    """min(n, k) distinct positions in 0..n-1, evenly spaced and including both ends (deterministic: no random draw).
    ValueError for n < 1 or k < 1."""
    if int(n) < 1 or int(k) < 1:
        raise ValueError(f"need n >= 1 and k >= 1, got {n}, {k}")
    if int(k) >= int(n):
        return np.arange(int(n), dtype=np.int64)
    return np.unique(np.round(np.linspace(0, int(n) - 1, int(k))).astype(np.int64))


def near_threshold_views(probs: Any, tau: float, eps: float) -> np.ndarray:
    """(V,) bool: views with some probability within eps of tau (|p - tau| <= eps). There a 1-ulp difference between a
    batched and a one-view call could change the walk (keep is p >= tau), so the caller recomputes those views one at a
    time to keep the masks exactly those of the per-view path."""
    p = np.asarray(probs, np.float64)
    if p.ndim != 2:
        raise ValueError(f"probs must be (views, nodes), got {p.shape}")
    return (np.abs(p - float(tau)) <= float(eps)).any(axis=1)


def batch_mismatch(batched: Any, per_view: Any, positions: Any, atol: float = 0.0) -> str:
    """'' when batched[positions] equals per_view (rows in the order of positions) within atol (0 = bitwise), else the
    reason naming the largest difference and its view position. ValueError on a shape mismatch."""
    b = np.asarray(batched)
    pv = np.asarray(per_view)
    pos = np.asarray(positions, np.int64).reshape(-1)
    if b.ndim != 2 or pv.ndim != 2 or pv.shape != (pos.size, b.shape[1]):
        raise ValueError(f"batched {b.shape}, per_view {pv.shape} and {pos.size} positions do not agree")
    if pos.size == 0:
        return ""
    diff = np.abs(b[pos].astype(np.float64) - pv.astype(np.float64))
    worst = float(diff.max())
    if worst > float(atol):
        at = int(pos[int(np.argmax(diff.max(axis=1)))])
        return (f"the batched outputs differ from the one-view outputs by up to {worst:.3g} (view position {at}, "
                f"tolerance {float(atol):g})")
    return ""


def latency_summary(seconds: Any) -> Dict[str, Any]:
    """{'p50_us', 'p95_us', 'mean_us', 'calls'} of per-call wall times in seconds (linear-interpolated percentiles).
    ValueError for no call."""
    t = np.asarray(seconds, np.float64).reshape(-1)
    if t.size == 0:
        raise ValueError("no timed call")
    return {"p50_us": float(np.percentile(t, 50)) * 1e6, "p95_us": float(np.percentile(t, 95)) * 1e6,
            "mean_us": float(t.mean()) * 1e6, "calls": int(t.size)}


def ort_threads_from_env(default: int = 1, name: str = "NOSP_ORT_THREADS") -> int:
    """The intra-op thread count of an untimed batched ONNX Runtime call: the environment variable (default 1, the
    recorded runs' setting), at least 1. ValueError for a value that is not an integer."""
    text = os.environ.get(name, "")
    if not text.strip():
        return max(1, int(default))
    try:
        return max(1, int(text))
    except ValueError:
        raise ValueError(f"{name}={text!r} is not an integer") from None
