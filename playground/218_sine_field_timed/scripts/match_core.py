"""
Idea 218: the match rule, the fresh-view check, the view seeds and the view-collision check. Pure numpy. No GPU, no
torch, no tool, nothing trained here.

Conventions (idea 179's and idea 204's, unchanged): a unit is drawn when f >= tau and hidden when f < tau. The atlas
arm uses its own threshold (winner 183's file). The sine arm's f is a * eta + b0 - o (sine_core.field_f). A "wrong
pixel share" of one view is the covered pixels on hidden units over all covered pixels (179's hidden_px).

The fair match (plan section 4; the owner's pick, decision 345: median AND 95th percentile together):
    match_threshold   the largest sine threshold, over the MATCH views (never used for training, stopping or selection),
                      for which BOTH the median and the 95th percentile of the sine wrong-pixel shares are at most the
                      atlas's on the same views.
    holds_on_fresh    the check on the fresh views (quality and timed sets): the sine median at most the atlas's plus
                      0.05 points, the sine 95th percentile at most the atlas's plus 0.25 points. Reported, not decisive.
    view_seed         the seeds of the new view sets (no earlier idea read them); used_view_seeds / earlier_seeds /
                      seed_clashes check that against the seed lists of ideas 179, 183, 190 and 204.
    collisions        new views that lie too close to a view of another set (the flow stops on any collision).

Deterministic. Nothing here draws random numbers.
"""
from __future__ import annotations

import math
from typing import Any, Dict, Iterable, List, Sequence, Tuple

import numpy as np

SEED_BASE = {"match": 202621810, "quality": 202621820, "timed": 202621860}
ROUND_ORDER_SEED_BASE = 202621840
BOOTSTRAP_SEED = 202621850
VIEW_KINDS = ("match", "quality", "timed")


def view_seed(kind: str, statue_index: int) -> int:
    """The seed of a new view set for statue k (0 to 4), kind in match / quality / timed."""
    if kind not in SEED_BASE:
        raise ValueError(f"unknown view set {kind!r}")
    if statue_index < 0:
        raise ValueError("statue index must be 0 or more")
    return SEED_BASE[kind] + int(statue_index)


def round_order_seed(seed_index: int) -> int:
    """The timing seed of a seed index (0 for 1337, 1 for 2024, 2 for 7)."""
    return ROUND_ORDER_SEED_BASE + int(seed_index)


def used_view_seeds(statues: int, shells: int, model_seeds: int) -> Dict[str, List[int]]:
    """Every seed number idea 218 feeds to a generator: per view set the statue seeds plus the shell index that idea
    179's split_shell_views adds (seed + shell), the round-order seeds and the bootstrap seed."""
    out: Dict[str, List[int]] = {}
    for kind in VIEW_KINDS:
        out[kind] = sorted({view_seed(kind, k) + s for k in range(int(statues)) for s in range(int(shells))})
    out["round_order"] = [round_order_seed(i) for i in range(int(model_seeds))]
    out["bootstrap"] = [BOOTSTRAP_SEED]
    return out


def own_seed_overlaps(used: Dict[str, List[int]]) -> List[Tuple[str, str, int]]:
    """Seed numbers two of idea 218's own uses share (must be empty)."""
    names = sorted(used)
    out: List[Tuple[str, str, int]] = []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            out += [(a, b, int(s)) for s in sorted(set(used[a]) & set(used[b]))]
    return out


def collect_seed_values(config: Any) -> List[int]:
    """Every integer stored under a key whose name contains 'seed' in a loaded config (dicts and lists walked)."""
    found: List[int] = []

    def walk(node: Any, under_seed: bool) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                walk(v, under_seed or "seed" in str(k).lower())
        elif isinstance(node, (list, tuple)):
            for v in node:
                walk(v, under_seed)
        elif under_seed and isinstance(node, int) and not isinstance(node, bool):
            found.append(int(node))

    walk(config, False)
    return sorted(set(found))


def earlier_seeds(bases: Iterable[int], statues: int = 16, shells: int = 3, statue_step: int = 100,
                  offsets: Sequence[int] = (0,), model_seeds: Sequence[int] = ()) -> List[int]:
    """The seed numbers an earlier idea may have used, from its config's base values: base + offset + statue_step * k
    + shell (idea 179's view lattices; idea 183 adds an offset), base + a model seed (179's round order), base + 1
    (idea 204's batch order). A superset on purpose: the check must not miss one."""
    out = set()
    for b in bases:
        for off in list(offsets) + [0]:
            for k in range(int(statues)):
                for s in range(int(shells)):
                    out.add(int(b) + int(off) + int(statue_step) * k + s)
        for m in model_seeds:
            out.add(int(b) + int(m))
        out.add(int(b) + 1)
    return sorted(out)


def seed_clashes(new: Iterable[int], old: Iterable[int]) -> List[int]:
    """Seed numbers of idea 218 that an earlier idea may have used (must be empty)."""
    return sorted(set(int(v) for v in new) & set(int(v) for v in old))


def _stack(rows: Sequence[np.ndarray]) -> np.ndarray:
    a = np.asarray(rows, np.float64)
    if a.ndim != 2 or a.shape[0] == 0:
        raise ValueError("expected one row of numbers per view")
    return a


def wrong_px_per_view(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], tau: float) -> List[float]:
    """Per view: covered pixels on hidden units (f < tau) over all covered pixels."""
    F, P = _stack(fs), _stack(pixels)
    if F.shape != P.shape:
        raise ValueError(f"scores {F.shape} and pixels {P.shape} differ")
    covered = np.maximum(P.sum(axis=1), 1.0)
    return ((P * (F < float(tau))).sum(axis=1) / covered).tolist()


def share_stats(values: Sequence[float]) -> Dict[str, float]:
    """Median, 95th percentile and largest of per-view shares (the tail is the point of the rule)."""
    a = np.asarray(list(values), np.float64)
    if a.size == 0:
        raise ValueError("no views")
    return {"median": float(np.median(a)), "p95": float(np.percentile(a, 95)), "max": float(a.max()), "views": int(a.size)}


def candidate_taus(fs: Sequence[np.ndarray], count: int) -> np.ndarray:
    """Candidate thresholds: evenly spaced quantiles of all sine scores on the match views, plus one below every score
    (hides nothing). Sorted and unique."""
    allf = _stack(fs).ravel()
    q = np.unique(np.quantile(allf, np.linspace(0.0, 1.0, int(count))))
    return np.concatenate([[float(allf.min()) - 1.0], q])


def meets_rule(stats: Dict[str, float], ref: Dict[str, float]) -> bool:
    """The match rule at one threshold: median AND 95th percentile at most the atlas's."""
    return stats["median"] <= ref["median"] and stats["p95"] <= ref["p95"]


def match_threshold(fs: Sequence[np.ndarray], pixels: Sequence[np.ndarray], atlas_wrong: Sequence[float],
                    candidates: int = 512) -> Dict[str, float]:
    """The largest candidate tau whose sine median AND 95th percentile are at most the atlas's on these views.

    fs, pixels: the sine scores and the pixel counts of the MATCH views. atlas_wrong: the atlas's per-view wrong-pixel
    shares on the same views (at the atlas's own threshold). A higher threshold hides more cells in every view, so each
    view's share, and with it the median and the 95th percentile, never falls as the threshold rises: the candidates
    that meet the rule are a prefix of the sorted list, found by bisection (about 10 evaluations instead of 513). The
    first candidate hides nothing (zero wrong pixels), so an answer always exists."""
    ref = share_stats(atlas_wrong)
    F, P = _stack(fs), _stack(pixels)
    if len(atlas_wrong) != F.shape[0]:
        raise ValueError("the atlas's shares and the sine scores are not of the same views")
    cand = candidate_taus(F, candidates)

    def stats_at(i: int) -> Dict[str, float]:
        return share_stats(wrong_px_per_view(F, P, float(cand[i])))

    if not meets_rule(stats_at(0), ref):
        raise ValueError("no sine threshold meets the median and the 95th percentile of the atlas on the match views")
    lo, hi = 0, len(cand) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if meets_rule(stats_at(mid), ref):
            lo = mid
        else:
            hi = mid - 1
    st = stats_at(lo)
    return {"tau": float(cand[lo]), "sine_median": st["median"], "sine_p95": st["p95"], "sine_max": st["max"],
            "atlas_median": ref["median"], "atlas_p95": ref["p95"], "match_views": ref["views"],
            "candidates": int(candidates), "candidate_index": int(lo),
            "hides_nothing": bool(float(cand[lo]) <= float(F.min()))}


def holds_on_fresh(sine_stats: Dict[str, float], atlas_stats: Dict[str, float], median_tol_pts: float,
                   p95_tol_pts: float) -> Dict[str, object]:
    """The fresh-view check. Shares are fractions; the tolerances are in points (0.05 points = 0.0005)."""
    d_med = 100.0 * (sine_stats["median"] - atlas_stats["median"])
    d_p95 = 100.0 * (sine_stats["p95"] - atlas_stats["p95"])
    holds = d_med <= float(median_tol_pts) and d_p95 <= float(p95_tol_pts)
    return {"holds": bool(holds), "delta_median_pts": d_med, "delta_p95_pts": d_p95}


def collisions(new: np.ndarray, old: np.ndarray, angle_deg: float, log_distance: float) -> List[Tuple[int, int]]:
    """Pairs (i, j) of new views and old views closer than the angle (degrees, between camera directions from the
    centre) AND within the log distance (ln of the distance ratio; idea 179's own check uses 0.05). new, old: (n, 3)
    eye positions relative to the centre, already in the same frame. Empty list = no collision."""
    a = np.asarray(new, np.float64)
    b = np.asarray(old, np.float64)
    if a.size == 0 or b.size == 0:
        return []
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    if np.any(na <= 0) or np.any(nb <= 0):
        raise ValueError("a view sits on the centre")
    ua = a / na[:, None]
    ub = b / nb[:, None]
    cosang = np.clip(ua @ ub.T, -1.0, 1.0)
    ang = np.degrees(np.arccos(cosang))
    dlog = np.abs(np.log(na)[:, None] - np.log(nb)[None, :])
    hits = np.argwhere((ang < float(angle_deg)) & (dlog < float(log_distance)))
    return [(int(i), int(j)) for i, j in hits]


def nearest_angle_deg(new: np.ndarray, old: np.ndarray, log_distance: float) -> float:
    """The smallest angle (degrees) between a new view and an old view at about the same distance; 360 when no old view
    shares a distance shell (reported beside the collision check, as idea 179 reports its nearest pair)."""
    a = np.asarray(new, np.float64)
    b = np.asarray(old, np.float64)
    if a.size == 0 or b.size == 0:
        return 360.0
    na = np.linalg.norm(a, axis=1)
    nb = np.linalg.norm(b, axis=1)
    ang = np.degrees(np.arccos(np.clip((a / na[:, None]) @ (b / nb[:, None]).T, -1.0, 1.0)))
    same = np.abs(np.log(na)[:, None] - np.log(nb)[None, :]) < float(log_distance)
    return float(np.where(same, ang, 360.0).min())


def within_collision_limit(hits: Sequence[Tuple[int, int]]) -> bool:
    """True when there is no collision at all (the flow's rule: any collision stops the run)."""
    return len(hits) == 0


def fresh_view_ok(n_views: int, expected: int) -> bool:
    """The number of views of a set is what the plan states (512, 512 or 108; quick runs state their own)."""
    return int(n_views) == int(expected)


def finite_all(values: Sequence[float]) -> bool:
    return all(math.isfinite(float(v)) for v in values)
