"""
Idea 192 (timed retry of loser 113, step 1): the pure helpers. numpy only; no file access; no other idea imported.
Plan: .ignore/implementation/plan_192_mip_residency_timed_retry.md, sections 2, 3, 5 and 9.

    fine_path                  each segment of a coarse path split into `sub` sub-views (slerp of the direction from the
                               rig, log-lerp of the distance); each sub-view inherits the direction id of its end view
    split_direction_draws      bootstrap draws over the direction ids (fixed seed). Random draws only here.
    charged_parts              the two parts of the upload bytes per scored view, with call counts:
                                 prefetch_v = plan_v & ~(plan_{v-1} | need_{v-1})
                                 stall_v    = need_v & ~plan_v          (113's stall: the misses)
    charged_bytes_per_view     prefetch bytes + stall bytes per scored view
    arm_sums                   one arm's totals over the scored views: missed (stall) bytes, charged bytes (all, the first
                               scored view on its own, and the views after it), needed bytes, peak stall, per-direction sums
    pair_record                the room of a learned arm against feedback, its per-direction difference, and the charge
                               ratio from the view after the first scored one (the cold fill of the first view is reported
                               on its own, next to the ratio that includes it)
    worst_of                   the worst of several pair records (the lowest room; a NaN room is the worst)
    room_percent               room = (missed feedback - missed arm) / need, percent of the needed bytes
    tier_room                  tier median over meshes of the chosen records, with a percentile CI from joint direction draws
    cap_holds                  every charge ratio finite and at most the cap
    shares                     each part as a share of the sum of the parts
"""
from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

import numpy as np

FINE_SUB_VIEWS = 8  # each coarse step is split into 8 (about 1.7 degrees per view)


# -- fine path (no random draws) -------------------------------------------------------------------------------------

def fine_path(pos: np.ndarray, fwd: np.ndarray, direction_index: np.ndarray, rig_centre: Sequence[float],
              sub: int = FINE_SUB_VIEWS) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Split every segment of a coarse path into `sub` sub-views. Sub-view k (k = 0..sub-1) of the segment from view i to
    view i+1 sits at fraction (k+1)/sub of the segment: its direction from the rig is the slerp of the two end directions,
    its distance from the rig the log-lerp of the two end distances. Its direction id is the id of its end view, i+1.
    The first output row is view 0 itself. Returns (pos, fwd, direction_index), with 1 + sub * (views - 1) rows; fwd points
    at the rig, as in 113's data. `fwd` of the input is not used: the forwards are rebuilt from the rig."""
    p = np.asarray(pos, np.float64)
    rig = np.asarray(rig_centre, np.float64)
    ids = np.asarray(direction_index, np.int64)
    rel = p - rig[None, :]
    dist = np.maximum(np.linalg.norm(rel, axis=1), 1e-12)
    dirs = rel / dist[:, None]
    ts = (np.arange(int(sub), dtype=np.float64) + 1.0) / float(sub)
    chunks: List[np.ndarray] = [p[:1]]
    dir_out: List[np.ndarray] = [ids[:1]]
    for i in range(p.shape[0] - 1):
        a, b = dirs[i], dirs[i + 1]
        omega = float(np.arccos(np.clip(float(np.dot(a, b)), -1.0, 1.0)))
        if omega < 1e-9:
            d = np.repeat(a[None, :], int(sub), axis=0)
        else:
            d = ((np.sin((1.0 - ts) * omega)[:, None] * a[None, :] + np.sin(ts * omega)[:, None] * b[None, :])
                 / math.sin(omega))
            d = d / np.linalg.norm(d, axis=1, keepdims=True)
        r = np.exp((1.0 - ts) * math.log(dist[i]) + ts * math.log(dist[i + 1]))
        chunks.append(rig[None, :] + r[:, None] * d)
        dir_out.append(np.full(int(sub), ids[i + 1], np.int64))
    fine_pos = np.vstack(chunks)
    rel_f = rig[None, :] - fine_pos
    fine_fwd = rel_f / np.maximum(np.linalg.norm(rel_f, axis=1, keepdims=True), 1e-12)
    return fine_pos, fine_fwd, np.concatenate(dir_out)


# -- bootstrap (random draws only in split_* functions) -----------------------------------------------------------------

def split_direction_draws(n_ids: int, resamples: int, seed: int) -> np.ndarray:
    """Bootstrap draws over the direction ids: (resamples, n_ids) float counts, each row summing to n_ids. Fixed seed; the
    same draws are used for every mesh of a tier (a joint resample)."""
    rng = np.random.default_rng(int(seed))
    picks = rng.integers(0, int(n_ids), size=(int(resamples), int(n_ids)))
    counts = np.zeros((int(resamples), int(n_ids)), np.float64)
    for b in range(int(resamples)):
        counts[b] = np.bincount(picks[b], minlength=int(n_ids))
    return counts


# -- accounting ----------------------------------------------------------------------------------------------------------

def _bytes_per_view(mask: np.ndarray, bytes_per_mip: np.ndarray) -> np.ndarray:
    """(views,) bytes of the True entries of a (views, textures, mips) mask."""
    return (np.asarray(mask, bool) * bytes_per_mip[None, None, :]).sum(axis=(1, 2))


def charged_parts(plans: np.ndarray, need: np.ndarray, bytes_per_mip: Sequence[float], first: int) -> Dict[str, np.ndarray]:
    """The two disjoint parts of the upload bytes of each scored view (from `first` on), with their call counts:
      prefetch_v = plan_v & ~(plan_{v-1} | need_{v-1})   (planned, and not present after the previous view)
      stall_v    = need_v & ~plan_v                       (needed and not planned: a synchronous miss, as 113 counts it)
    The resident set before view v is plan_v by definition, so a mip needed at v-1 and at v but never planned is a stall at
    both views. Needs first >= 1."""
    b = np.asarray(bytes_per_mip, np.float64)
    p = np.asarray(plans, bool)
    n = np.asarray(need, bool)
    prev = p[first - 1:-1] | n[first - 1:-1]
    pref = p[first:] & ~prev
    stall = n[first:] & ~p[first:]
    return {"prefetch_bytes": _bytes_per_view(pref, b), "stall_bytes": _bytes_per_view(stall, b),
            "prefetch_calls": pref.sum(axis=(1, 2)).astype(np.float64),
            "stall_calls": stall.sum(axis=(1, 2)).astype(np.float64)}


def charged_bytes_per_view(plans: np.ndarray, need: np.ndarray, bytes_per_mip: Sequence[float], first: int) -> np.ndarray:
    """Charged upload bytes per scored view: prefetch bytes plus stall bytes (the two parts are disjoint)."""
    parts = charged_parts(plans, need, bytes_per_mip, first)
    return parts["prefetch_bytes"] + parts["stall_bytes"]


def shares(parts: Dict[str, float]) -> Dict[str, float]:
    """Each part as a share of the sum of all parts (0.0 for every part when the sum is 0)."""
    total = float(sum(float(v) for v in parts.values()))
    return {k: (float(v) / total if total > 0.0 else 0.0) for k, v in parts.items()}


def room_percent(missed_feedback: float, missed_arm: float, needed: float) -> float:
    """room = (missed feedback - missed arm) / needed, in percent. NaN when nothing is needed."""
    if not float(needed) > 0.0:
        return float("nan")
    return 100.0 * (float(missed_feedback) - float(missed_arm)) / float(needed)


def arm_sums(need: np.ndarray, plan: np.ndarray, bytes_per_mip: Sequence[float], direction_index: np.ndarray,
             n_ids: int, first: int) -> Dict[str, object]:
    """One arm's totals over the scored views (from `first` on). 'missed' is the stall (synchronous) bytes. 'charged' is
    prefetch plus stall; 'charged_first' is the first scored view on its own (the cold fill); 'charged_after' is the views
    after it. 'stall_peak' is the largest stall of one view (the peak resident bytes are budget + stall_peak)."""
    b = np.asarray(bytes_per_mip, np.float64)
    n = np.asarray(need, bool)
    p = np.asarray(plan, bool)
    dirs = np.asarray(direction_index, np.int64)[first:]
    need_v = _bytes_per_view(n[first:], b)
    parts = charged_parts(p, n, b, first)
    charged_v = parts["prefetch_bytes"] + parts["stall_bytes"]
    missed_v = parts["stall_bytes"]

    def by_dir(v: np.ndarray) -> List[float]:
        return np.bincount(dirs, weights=v, minlength=int(n_ids)).astype(np.float64).tolist()

    return {"missed": float(missed_v.sum()), "charged": float(charged_v.sum()),
            "charged_first": float(charged_v[0]), "charged_after": float(charged_v[1:].sum()),
            "need": float(need_v.sum()), "prefetch": float(parts["prefetch_bytes"].sum()),
            "stall_charged": float(parts["stall_bytes"].sum()),
            "prefetch_calls": float(parts["prefetch_calls"].sum()), "stall_calls": float(parts["stall_calls"].sum()),
            "missed_calls": float(parts["stall_calls"].sum()), "views": int(dirs.shape[0]),
            "stall_peak": float(missed_v.max()) if missed_v.size else 0.0,
            "missed_dir": by_dir(missed_v), "need_dir": by_dir(need_v)}


def pair_record(feedback: Dict[str, object], arm: Dict[str, object]) -> Dict[str, object]:
    """The room of `arm` against `feedback` (both from arm_sums on the same need). The charge ratio is taken from the views
    after the first scored view (no cold fill); the ratio that includes the cold fill is reported as well."""
    fb_missed = float(feedback["missed"])
    arm_missed = float(arm["missed"])
    needed = float(feedback["need"])
    diff = np.asarray(feedback["missed_dir"], np.float64) - np.asarray(arm["missed_dir"], np.float64)
    fb_after = float(feedback["charged_after"])
    fb_all = float(feedback["charged"])
    ratio = float(arm["charged_after"]) / fb_after if fb_after > 0.0 else float("nan")
    ratio_cold = float(arm["charged"]) / fb_all if fb_all > 0.0 else float("nan")
    return {"room": room_percent(fb_missed, arm_missed, needed), "diff_dir": diff.tolist(),
            "need_dir": list(feedback["need_dir"]), "need": needed, "missed_feedback": fb_missed,
            "missed_arm": arm_missed, "charge_ratio": ratio, "charge_ratio_cold": ratio_cold,
            "charged_first_arm": float(arm["charged_first"]), "charged_first_feedback": float(feedback["charged_first"])}


def worst_of(records: Sequence[Dict[str, object]]) -> Dict[str, object]:
    """The worst record: the lowest room. A NaN room counts as the worst."""
    if not records:
        raise ValueError("no records to choose from")

    def key(r: Dict[str, object]) -> float:
        v = float(r["room"])
        return v if np.isfinite(v) else -math.inf

    return min(records, key=key)


def cap_holds(ratios: Sequence[float], cap: float) -> bool:
    """True when there is at least one ratio and every ratio is finite and at most the cap."""
    vals = [float(x) for x in ratios]
    return bool(vals) and all(np.isfinite(x) and x <= float(cap) for x in vals)


def tier_room(records: Sequence[Dict[str, object]], counts: np.ndarray, level: float = 0.95) -> Dict[str, object]:
    """One tier: the median over its meshes of each chosen record's room, with a percentile CI from the joint direction
    draws (each draw re-weights the direction ids once for every mesh of the tier, then takes the median over the meshes)."""
    point = [float(r["room"]) for r in records]
    draws = []
    for r in records:
        diff = np.asarray(r["diff_dir"], np.float64)
        need = np.asarray(r["need_dir"], np.float64)
        num = counts @ diff
        den = counts @ need
        with np.errstate(divide="ignore", invalid="ignore"):
            draws.append(np.where(den > 0.0, 100.0 * num / den, np.nan))
    joint = np.median(np.vstack(draws), axis=0)
    alpha = (1.0 - float(level)) / 2.0
    lo, hi = np.nanpercentile(joint, [100.0 * alpha, 100.0 * (1.0 - alpha)])
    return {"median": float(np.median(point)), "ci_lower": float(lo), "ci_upper": float(hi),
            "per_mesh": point, "resamples": int(counts.shape[0])}
