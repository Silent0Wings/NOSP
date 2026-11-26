"""
Idea 195 (mip residency with look-ahead prefetch and approximation arms): pure numpy helpers. No file access, no other
idea imported; the flow passes in the features and the network's forward. Plan: .ignore/implementation/
plan_195_mip_residency_lookahead_two_copies.md, sections 3, 6 and 8.

Layout: a path of V views; each view's plan is a flat vector of E = textures * mips entries (entry e = t * M + m).

    build_tables          cost, texture and mip index of each entry
    greedy                idea 187's plan_greedy, exact, on flat arrays, vectorised in chunks (see its docstring)
    extrapolate_poses     constant-velocity guess of the next k poses (position linear; forward repeats the last rotation)
    vote_tables           per batch view: the number of the next K predicted views that want each entry (K in ks)
    source_index          the latest valid batch view at or before each view (every N views)
    plans_*               one plan per view for each arm, all (V, E) bool, zero before `first`
    account               bytes and calls of one arm (192's accounting: prefetch, stall) plus the one-level-off quality
"""
from __future__ import annotations

import math
from typing import Any, Callable, Dict, Sequence, Tuple

import numpy as np

NEVER = -1_000_000_000


# -- layout and the plan step ------------------------------------------------------------------------------------------
def build_tables(textures: int, mips: int, bytes_per_mip: Sequence[float]) -> Dict[str, Any]:
    T, M = int(textures), int(mips)
    e = np.arange(T * M)
    return {"T": T, "M": M, "E": T * M, "cost": np.tile(np.asarray(bytes_per_mip, np.float64), T),
            "tex": e // M, "neg_mip": -(e % M)}


def greedy(score: np.ndarray, budget: float, tb: Dict[str, Any]) -> np.ndarray:
    """Idea 187's plan_greedy on one flat score vector: highest score first; ties to the coarser mip, then the lower
    texture index; scores of zero or less are never kept; an entry that does not fit is skipped. Exact, not approximate:
    the sorted candidates are taken as the longest prefix that fits, the first entry that does not fit is skipped, and the
    rest of the list continues with the remaining budget (the same decisions as the sequential loop)."""
    s = np.asarray(score, np.float64)
    out = np.zeros(s.shape[0], bool)
    pos = np.flatnonzero(s > 0.0)
    if pos.size == 0 or budget <= 0.0:
        return out
    order = pos[np.lexsort((tb["tex"][pos], tb["neg_mip"][pos], -s[pos]))]
    cost = tb["cost"][order]
    rem = float(budget)
    while order.size:
        fits = cost <= rem  # an entry that cannot fit now never will: the budget only falls
        if not fits.all():
            order = order[fits]
            cost = cost[fits]
            if order.size == 0:
                break
        cs = np.cumsum(cost)
        over = np.flatnonzero(cs > rem)
        if over.size == 0:
            out[order] = True
            break
        j = int(over[0])
        if j > 0:
            out[order[:j]] = True
            rem -= float(cs[j - 1])
        order = order[j + 1:]  # the entry at j does not fit: skipped
        cost = cost[j + 1:]
    return out


def bytes_of(plan: np.ndarray, tb: Dict[str, Any]) -> float:
    return float(tb["cost"][plan].sum())


def threshold_count(m_fraction: float, k: int) -> int:
    """The vote count an entry needs: ceil(M * K), with a guard against float noise."""
    return int(math.ceil(float(m_fraction) * int(k) - 1e-9))


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def extrapolate_poses(pos: np.ndarray, fwd: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    """The next k poses from the last two (pos and fwd are (2, 3): row 0 is view v-1, row 1 is view v). Position: linear,
    p_{v+j} = p_v + j * (p_v - p_{v-1}). Forward: the rotation from f_{v-1} to f_v is applied j times to f_v, renormalised;
    parallel forwards repeat f_v."""
    p = np.asarray(pos, np.float64)
    f = np.asarray(fwd, np.float64)
    if p.shape != (2, 3) or f.shape != (2, 3):
        raise ValueError("extrapolate_poses needs the last two poses, shape (2, 3) each")
    k = int(k)
    steps = np.arange(1, k + 1, dtype=np.float64)[:, None]
    out_p = p[1][None, :] + steps * (p[1] - p[0])[None, :]
    fa, fb = _unit(f[0]), _unit(f[1])
    axis = np.cross(fa, fb)
    sin_a = float(np.linalg.norm(axis))
    if sin_a < 1e-12:
        return out_p, np.repeat(fb[None, :], k, axis=0)
    axis = axis / sin_a
    ang = math.atan2(sin_a, float(np.dot(fa, fb)))
    out_f = np.empty((k, 3), np.float64)
    ax_cross = np.cross(axis, fb)
    ax_dot = float(np.dot(axis, fb))
    for i in range(k):
        a = (i + 1) * ang
        c, s = math.cos(a), math.sin(a)
        out_f[i] = fb * c + ax_cross * s + axis * ax_dot * (1.0 - c)
    return out_p, _unit(out_f)


def angle_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    c = np.sum(_unit(a) * _unit(b), axis=-1)
    return np.degrees(np.arccos(np.clip(c, -1.0, 1.0)))


# -- look-ahead votes (depend on the network and the path only, not on the arm) -------------------------------------
def vote_tables(pos: np.ndarray, fwd: np.ndarray, first: int, ks: Sequence[int], kmax: int,
                features_of: Callable[[np.ndarray, np.ndarray], np.ndarray],
                forward_of: Callable[[np.ndarray], np.ndarray], tb: Dict[str, Any], budget: float) -> Dict[str, Any]:
    """For every batch view b (from `first` to V-2): the next predicted views b+1 .. b+k (poses guessed from v-1 and v) and
    the network's plan of each one. votes[k][b, e] = how many of the first k predicted views want entry e (int8). valid[k][b]
    is True when all k views exist (b + k <= V-1). pose_err: degrees per predicted view, all batches."""
    V = int(pos.shape[0])
    E = int(tb["E"])
    pos = np.asarray(pos, np.float64)
    fwd = np.asarray(fwd, np.float64)
    votes = {int(k): np.zeros((V, E), np.int8) for k in ks}
    valid = {int(k): np.zeros(V, bool) for k in ks}
    pose_err = []
    win_p = np.empty((3 + kmax, 3))
    win_f = np.empty((3 + kmax, 3))
    for b in range(int(first), V - 1):
        ke = min(int(kmax), V - 1 - b)
        wp = win_p[:3 + ke]
        wf = win_f[:3 + ke]
        wp[0], wp[1], wp[2] = pos[b - 2], pos[b - 1], pos[b]
        wf[0], wf[1], wf[2] = fwd[b - 2], fwd[b - 1], fwd[b]
        ep, ef = extrapolate_poses(pos[b - 1:b + 1], fwd[b - 1:b + 1], ke)
        wp[3:] = ep
        wf[3:] = ef
        feats = features_of(wp, wf)
        sc = forward_of(feats[3:3 + ke])
        acc = np.zeros(E, np.int8)
        for j in range(ke):
            acc += greedy(sc[j], budget, tb).astype(np.int8)
            if (j + 1) in votes:
                votes[j + 1][b] = acc
        for k in valid:
            valid[k][b] = (b + k) <= V - 1
        pose_err.append(angle_deg(ef, fwd[b + 1:b + 1 + ke]))
    return {"votes": votes, "valid": valid,
            "pose_err": np.concatenate(pose_err) if pose_err else np.zeros(0)}


def source_index(valid_k: np.ndarray, first: int, n_period: int) -> np.ndarray:
    """For each view, the latest batch view at or before it (batches every n_period views from `first`, only where the batch
    is valid), -1 before the first one."""
    V = valid_k.shape[0]
    mark = np.full(V, -1, np.int64)
    for b in range(int(first), V, int(n_period)):
        if valid_k[b]:
            mark[b] = b
    return np.maximum.accumulate(mark)


# -- the arms: one plan per view -------------------------------------------------------------------------------------
def plans_decision(S: np.ndarray, tb: Dict[str, Any], budget: float, first: int) -> np.ndarray:
    """Idea 192's learned arm: the plan of each view from its own decision scores S (V, E)."""
    V, E = S.shape
    out = np.zeros((V, E), bool)
    for v in range(int(first), V):
        out[v] = greedy(S[v], budget, tb)
    return out


def plans_feedback(need_flat: np.ndarray, tb: Dict[str, Any], budget: float, first: int) -> np.ndarray:
    """113's feedback rule (idea 187's residency_plans with oracle=False): the score of view v is 3 * need of v-1 +
    2 * resident of v-1 + the coarse weight of each mip."""
    V, E = need_flat.shape
    M = tb["M"]
    cw = np.tile((np.arange(M, dtype=np.float64) + 1.0) / M, tb["T"])
    out = np.zeros((V, E), bool)
    prev = np.zeros(E, bool)
    for v in range(int(first), V):
        score = 3.0 * need_flat[v - 1] + 2.0 * prev + cw
        out[v] = greedy(score, budget, tb)
        prev = out[v]
    return out


def plans_boost(S: np.ndarray, tb: Dict[str, Any], budget: float, first: int, H: int, hold_boost: float,
                vote_boost: float, votes: Any = None, src: Any = None, thr: int = 0) -> np.ndarray:
    """Plan step on boosted scores. A resident entry uploaded fewer than H views ago gets hold_boost (held). An entry voted by
    at least thr of the batch's views and not resident gets vote_boost (prefetch candidate). votes[src[v]] is the batch's
    vote vector for view v (src[v] < 0: no batch yet). With votes None this is the hold arm."""
    V, E = S.shape
    out = np.zeros((V, E), bool)
    resident = np.zeros(E, bool)
    since = np.full(E, NEVER, np.int64)
    for v in range(int(first), V):
        held = resident & ((v - since) < H)
        score = S[v].astype(np.float64) + float(hold_boost) * held
        if votes is not None and src[v] >= 0:
            cand = (votes[src[v]] >= thr) & ~resident
            score = score + float(vote_boost) * cand
        plan = greedy(score, budget, tb)
        since[plan & ~resident] = v
        resident = plan
        out[v] = plan
    return out


def plans_vote_strict(S: np.ndarray, DEC: np.ndarray, tb: Dict[str, Any], budget: float, first: int, H: int,
                      votes: np.ndarray, src: np.ndarray, thr: int) -> np.ndarray:
    """The strict rule: the current view's decision (DEC, the learned arm's plan) is always kept. Into the budget left over,
    in this order: entries resident and uploaded fewer than H views ago, then entries that at least thr of the batch's K
    predicted views want (and that are not resident). Prefetch never displaces a decision."""
    V, E = S.shape
    out = np.zeros((V, E), bool)
    resident = np.zeros(E, bool)
    since = np.full(E, NEVER, np.int64)
    zero_votes = np.zeros(E, np.int8)
    for v in range(int(first), V):
        dec = DEC[v]
        left = float(budget) - bytes_of(dec, tb)
        held_c = resident & ~dec & ((v - since) < H)
        p1 = greedy(np.where(held_c, S[v].astype(np.float64), 0.0), left, tb)
        left2 = left - bytes_of(p1, tb)
        vt = votes[src[v]] if src[v] >= 0 else zero_votes
        cand = (vt >= thr) & ~dec & ~p1 & ~resident
        p2 = greedy(np.where(cand, S[v].astype(np.float64), 0.0), left2, tb)
        plan = dec | p1 | p2
        since[plan & ~resident] = v
        resident = plan
        out[v] = plan
    return out


def plans_confident(S: np.ndarray, tb: Dict[str, Any], budget: float, first: int, t: float) -> np.ndarray:
    """Only entries whose score is above t may be kept; the budget may stay unused."""
    V, E = S.shape
    out = np.zeros((V, E), bool)
    for v in range(int(first), V):
        out[v] = greedy(np.where(S[v] > t, S[v].astype(np.float64), 0.0), budget, tb)
    return out


def plans_feedback_plus(F: np.ndarray, S: np.ndarray, tb: Dict[str, Any], budget: float, first: int, t: float) -> np.ndarray:
    """Feedback's plan first (F, the feedback arm's plan), then the network's entries above t that are not in it fill the
    budget left over, most confident first."""
    V, E = S.shape
    out = np.zeros((V, E), bool)
    for v in range(int(first), V):
        left = float(budget) - bytes_of(F[v], tb)
        cand = ~F[v] & (S[v] > t)
        out[v] = F[v] | greedy(np.where(cand, S[v].astype(np.float64), 0.0), left, tb)
    return out


def plans_averaged(S: np.ndarray, tb: Dict[str, Any], budget: float, first: int, alpha: float) -> np.ndarray:
    """The plan step on an exponential average of the scores: A_v = alpha * S_v + (1 - alpha) * A_{v-1}, A starts at S_first."""
    V, E = S.shape
    out = np.zeros((V, E), bool)
    A = None
    for v in range(int(first), V):
        A = S[v].astype(np.float64) if A is None else alpha * S[v] + (1.0 - alpha) * A
        out[v] = greedy(A, budget, tb)
    return out


def plans_hysteresis(DEC: np.ndarray, S: np.ndarray, tb: Dict[str, Any], budget: float, first: int, P: int,
                     keep_boost: float = 2.0) -> np.ndarray:
    """Level hysteresis. The wanted finest level of a texture is the finest mip of its decision (DEC); the loaded level L is
    the finest mip of the previous plan. A texture keeps its loaded entries (boosted, so they stay unless the budget forces
    them out) unless: the wanted level is two or more levels from L, or it is one level away and that same level has been
    wanted for P consecutive views, or L is not set. A texture with no wanted level keeps what it has."""
    V, E = S.shape
    T = tb["T"]
    M = tb["M"]
    out = np.zeros((V, E), bool)
    prev = np.zeros(E, bool)
    L = np.full(T, -1, np.int64)
    cand = np.full(T, -1, np.int64)
    streak = np.zeros(T, np.int64)
    for v in range(int(first), V):
        d2 = DEC[v].reshape(T, M)
        W = np.where(d2.any(axis=1), np.argmax(d2, axis=1), -1).astype(np.int64)
        changed = (W >= 0) & (W != L)
        streak = np.where(changed & (W == cand), streak + 1, np.where(changed, 1, 0))
        cand = np.where(changed, W, cand)
        small = (W >= 0) & (L >= 0) & (np.abs(W - L) == 1)
        keep = (L >= 0) & ((W < 0) | (W == L) | (small & (streak < int(P))))
        boost = np.repeat(keep, M) & prev
        score = S[v].astype(np.float64) + float(keep_boost) * boost
        plan = greedy(score, budget, tb)
        out[v] = plan
        prev = plan
        pm = plan.reshape(T, M)
        L = np.where(pm.any(axis=1), np.argmax(pm, axis=1), -1).astype(np.int64)
    return out


# -- accounting (192's definitions) and the one-level-off quality ----------------------------------------------------
def account(need: np.ndarray, plan: np.ndarray, bytes_per_mip: Sequence[float], first: int, serve: bool = False) -> Dict[str, Any]:
    """Bytes and calls of one arm over the scored views (from `first`), with 192's two disjoint parts:
      prefetch_v = plan_v & ~(plan_{v-1} | need_{v-1})   (planned, and not present after the previous view)
      stall_v    = need_v & ~plan_v                       (needed and not planned: a synchronous miss)
    With serve=True (the nearest-level arm), a stall that a loaded neighbour one level away serves is not charged: the
    coarser neighbour is preferred, then the finer one. Quality: a (view, texture) pair with a needed mip is counted as one
    level off when that mip is not planned and a neighbour is; the longest run of consecutive views with such a pair is
    reported per texture (maximum over textures)."""
    n = np.asarray(need, bool)
    p = np.asarray(plan, bool)
    V, T, M = n.shape
    b = np.asarray(bytes_per_mip, np.float64)
    first = int(first)
    cprow = np.zeros_like(p)
    cprow[..., :-1] = p[..., 1:]
    fprow = np.zeros_like(p)
    fprow[..., 1:] = p[..., :-1]
    miss = n & ~p
    off_c = miss & cprow
    off_f = miss & ~off_c & fprow
    stall = miss & ~off_c & ~off_f if serve else miss
    prefetch = np.zeros_like(p)
    # present after a view: planned, or needed and uploaded (a stall); a level served by a neighbour was never uploaded
    have = p | (n & ~(off_c | off_f)) if serve else p | n
    prefetch[first:] = p[first:] & ~have[first - 1:-1]
    stall[:first] = False
    off_c[:first] = False
    off_f[:first] = False
    bb = b[None, None, :]
    stall_v = (stall * bb).sum(axis=(1, 2))
    pref_v = (prefetch * bb).sum(axis=(1, 2))
    served_v = ((miss & (off_c | off_f)) * bb).sum(axis=(1, 2)) if serve else np.zeros(V)
    pair = n.any(axis=2)
    pair[:first] = False
    off_c_pair = off_c.any(axis=2)
    off_f_pair = off_f.any(axis=2)
    any_off = off_c_pair | off_f_pair
    run = np.zeros(T, np.int64)
    best = np.zeros(T, np.int64)
    for v in range(first, V):
        run = np.where(any_off[v], run + 1, 0)
        best = np.maximum(best, run)
    return {"stall_bytes": float(stall_v.sum()), "prefetch_bytes": float(pref_v.sum()),
            "charged_bytes": float(stall_v.sum() + pref_v.sum()), "missed_bytes": float(stall_v.sum()),
            "served_one_level_off_bytes": float(served_v.sum()),
            "stall_calls": float(stall[first:].sum()), "prefetch_calls": float(prefetch[first:].sum()),
            "views": int(V - first), "pairs": int(pair.sum()), "off_coarser_pairs": int(off_c_pair.sum()),
            "off_finer_pairs": int(off_f_pair.sum()), "longest_run_views": int(best.max()) if T else 0}
