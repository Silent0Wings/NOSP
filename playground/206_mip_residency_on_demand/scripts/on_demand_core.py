"""
Idea 206 (texture level prefetch with the network run only when the camera has moved): pure numpy helpers. No file
access, no random numbers, no import of another idea: the flow passes in idea 195's module (lookahead_core) where the
plan step is needed. Plan: .ignore/implementation/plan_206_mip_residency_on_demand.md.

    run_mask            which views run the network. The trigger of view v tests and stores the pose of view v-1 (the
                        newest pose that the network's inputs and the feedback's need can see), never the pose of v.
    reuse_source        for each view, the index of the view whose decision it uses (the latest run at or before it)
    reused_rows         the score row and the decision row of each view, taken from its source view
    plans_reused        one plan per view on the reused rows: idea 195's level hysteresis (P), or with P None the decision
    plans_hysteresis_runs  the variant (arm on_demand_P_runs): the hysteresis streak advances only on run views
    subdivide_path      each step of a walk cut into k views (positions and forwards interpolated, forwards re-normalised)
    path_motion         median turn (degrees) and median move (percent of the radius) per view of a path
    plan_counts         plan_changed and plan_needed of one arm, and the check that no view marked not needed changes
    run_fraction        the share of the scored views on which the network runs
    decision_cost       (run_fraction * t_net + t_plan) / t_plan_feedback      (cost_plan_every_view)
    decision_cost_when_needed  (run_fraction * t_net + plan_needed_fraction * t_plan) / t_plan_feedback
                        (cost_plan_when_needed: my addition)
"""
from __future__ import annotations

import math
from typing import Any, Dict, Optional, Tuple

import numpy as np


def _unit(v: np.ndarray) -> np.ndarray:
    v = np.asarray(v, np.float64)
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def run_mask(pos: np.ndarray, fwd: np.ndarray, theta_deg: float, d_abs: float, first: int) -> np.ndarray:
    """(V,) bool. Views before `first` never run. The view `first` always runs and stores the pose of view first-1.
    For a later view v, the trigger tests the pose of view v-1 against the stored pose: the forward turned by at least
    theta_deg, or the position moved by at least d_abs. If it fires, view v runs and stores the pose of v-1. So the
    decision of view v is based only on poses up to v-1. theta 0 or d 0 makes every view run."""
    p = np.asarray(pos, np.float64)
    f = _unit(fwd)
    V = int(p.shape[0])
    run = np.zeros(V, bool)
    first = int(first)
    if first >= V:
        return run
    if first < 1:
        raise ValueError("first must be at least 1: the trigger reads the pose before the first view")
    run[first] = True
    stored = first - 1
    theta = float(theta_deg)
    d_min = float(d_abs)
    for v in range(first + 1, V):
        u = v - 1
        cos_ang = float(np.clip(np.dot(f[u], f[stored]), -1.0, 1.0))
        ang = math.degrees(math.acos(cos_ang))
        dist = float(np.linalg.norm(p[u] - p[stored]))
        if ang >= theta or dist >= d_min:
            run[v] = True
            stored = u
    return run


def reuse_source(mask: np.ndarray) -> np.ndarray:
    """(V,) int64. For each view, the index of the latest run at or before it; -1 before the first run."""
    m = np.asarray(mask, bool)
    idx = np.where(m, np.arange(m.shape[0], dtype=np.int64), -1)
    return np.maximum.accumulate(idx)


def reused_rows(S: np.ndarray, DEC: np.ndarray, src: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """The score rows S (V, E) and the decision rows DEC (V, E) of each view, taken from its source view. A view without a
    source (src < 0) gets zeros and no decision."""
    s = np.asarray(src, np.int64)
    ok = s >= 0
    idx = np.where(ok, s, 0)
    S_od = np.asarray(S)[idx].copy()
    DEC_od = np.asarray(DEC, bool)[idx].copy()
    S_od[~ok] = 0
    DEC_od[~ok] = False
    return S_od, DEC_od


def plans_reused(lc: Any, S: np.ndarray, DEC: np.ndarray, src: np.ndarray, tb: Any, budget: float, first: int,
                 P: Optional[int], keep_boost: float = 2.0) -> np.ndarray:
    """One plan per view on the reused rows. With P (an int): idea 195's level hysteresis, lc.plans_hysteresis, on the
    reused decision and score rows (a reused decision passes the hysteresis after P views with no new network evidence).
    With P None: the reused decision alone. `lc` is idea 195's lookahead_core module, passed in by the flow."""
    S_od, DEC_od = reused_rows(S, DEC, src)
    if P is None:
        return DEC_od
    return lc.plans_hysteresis(DEC_od, S_od, tb, budget, int(first), int(P), float(keep_boost))


def plans_hysteresis_runs(lc: Any, DEC: np.ndarray, S: np.ndarray, tb: Any, budget: float, first: int, P: int,
                          keep_boost: float, mask: np.ndarray) -> np.ndarray:
    """Local variant of idea 195's level hysteresis (idea 195's file is not edited): the streak and the candidate level
    advance only on run views. A reused decision on a non-run view is not new evidence, so it cannot confirm itself.
    The rest is idea 195's rule; with every view a run view it equals lc.plans_hysteresis exactly (tested)."""
    V, E = S.shape
    T = int(tb["T"])
    M = int(tb["M"])
    m = np.asarray(mask, bool)
    out = np.zeros((V, E), bool)
    prev = np.zeros(E, bool)
    L = np.full(T, -1, np.int64)
    cand = np.full(T, -1, np.int64)
    streak = np.zeros(T, np.int64)
    for v in range(int(first), V):
        d2 = np.asarray(DEC[v], bool).reshape(T, M)
        W = np.where(d2.any(axis=1), np.argmax(d2, axis=1), -1).astype(np.int64)
        changed = (W >= 0) & (W != L)
        if m[v]:
            streak = np.where(changed & (W == cand), streak + 1, np.where(changed, 1, 0))
            cand = np.where(changed, W, cand)
        small = (W >= 0) & (L >= 0) & (np.abs(W - L) == 1)
        keep = (L >= 0) & ((W < 0) | (W == L) | (small & (streak < int(P))))
        boost = np.repeat(keep, M) & prev
        score = S[v].astype(np.float64) + float(keep_boost) * boost
        plan = lc.greedy(score, budget, tb)
        out[v] = plan
        prev = plan
        pm = plan.reshape(T, M)
        L = np.where(pm.any(axis=1), np.argmax(pm, axis=1), -1).astype(np.int64)
    return out


def subdivide_path(pos: np.ndarray, fwd: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    """Each step of the walk cut into k views. View j of the step from view i to view i+1 is at i + j/k (positions linearly
    interpolated; forwards interpolated and re-normalised). The walk's last view is appended. Output length (V-1)*k + 1;
    original view i is at index i*k. No random numbers."""
    p = np.asarray(pos, np.float64)
    f = _unit(fwd)
    k = int(k)
    if k < 1:
        raise ValueError("k must be at least 1")
    V = int(p.shape[0])
    if V < 2:
        return p.copy(), f.copy()
    t = np.arange(k, dtype=np.float64) / k
    dp = p[1:] - p[:-1]
    df = f[1:] - f[:-1]
    P = p[:-1, None, :] + t[None, :, None] * dp[:, None, :]
    F = f[:-1, None, :] + t[None, :, None] * df[:, None, :]
    P = np.vstack([P.reshape(-1, 3), p[-1:]])
    F = np.vstack([_unit(F.reshape(-1, 3)), f[-1:]])
    return P, F


def path_motion(pos: np.ndarray, fwd: np.ndarray, radius: float) -> Dict[str, float]:
    """Median turn (degrees) between consecutive forwards and median move (percent of the radius) between consecutive
    positions."""
    if float(radius) <= 0.0:
        raise ValueError("radius must be positive")
    p = np.asarray(pos, np.float64)
    f = _unit(fwd)
    if p.shape[0] < 2:
        return {"median_turn_deg": float("nan"), "median_move_pct": float("nan")}
    cos_ang = np.clip(np.sum(f[1:] * f[:-1], axis=1), -1.0, 1.0)
    turn = np.degrees(np.arccos(cos_ang))
    move = np.linalg.norm(p[1:] - p[:-1], axis=1) / float(radius) * 100.0
    return {"median_turn_deg": float(np.median(turn)), "median_move_pct": float(np.median(move))}


def plan_counts(plans: np.ndarray, mask: np.ndarray, first: int, P: Optional[int]) -> Dict[str, Any]:
    """Cost counts of one arm over the scored views (from `first`).
      plan_changed: non-run views whose plan differs from the previous view's plan.
      plan_needed:  run views, plus non-run views the rule does not cover. The rule is a prediction made from the past:
                    with hysteresis P, a non-run view is covered once the P non-run views before it (since the last run)
                    each repeated the previous plan; without hysteresis (P None) every non-run view is covered.
      violations:   covered views whose plan actually changed (the flow ends INCOMPLETE if any)."""
    pl = np.asarray(plans, bool)
    m = np.asarray(mask, bool)
    V = int(pl.shape[0])
    first = int(first)
    changed = np.zeros(V, bool)
    if V > first + 1:
        changed[first + 1:] = np.any(pl[first + 1:] != pl[first:-1], axis=1)
    nonrun = ~m
    nonrun[:first] = False
    needed = np.zeros(V, bool)
    needed[first:] = m[first:]
    violations = []
    streak = 0
    for v in range(first, V):
        if m[v]:
            streak = 0
            continue
        covered = True if P is None else streak >= int(P)
        if not covered:
            needed[v] = True
        elif changed[v]:
            violations.append(v)
        streak = 0 if changed[v] else streak + 1
    return {"views": V - first, "run_views": int(m[first:].sum()),
            "plan_changed": int((changed & nonrun).sum()), "plan_needed": int(needed[first:].sum()),
            "violations": len(violations), "first_violation": int(violations[0]) if violations else -1}


def run_fraction(mask: np.ndarray, first: int) -> float:
    """The share of the scored views (from `first`) on which the network runs."""
    m = np.asarray(mask, bool)[int(first):]
    return float(m.mean()) if m.size else 0.0


def decision_cost(run_fraction_value: float, t_net: float, t_plan: float, t_plan_feedback: float) -> float:
    """cost_plan_every_view as a ratio to feedback's per-view decision cost:
        (run_fraction * t_net + t_plan) / t_plan_feedback
    t_net: the network part (features and forward) of one run; t_plan: the plan step on every view; t_plan_feedback:
    feedback's per-view decision cost. Same unit for all three (idea 196 records microseconds per view). For the feedback
    arm pass run_fraction 0 and t_plan = t_plan_feedback, which gives exactly 1."""
    if float(t_plan_feedback) <= 0.0:
        raise ValueError("t_plan_feedback must be positive")
    return (float(run_fraction_value) * float(t_net) + float(t_plan)) / float(t_plan_feedback)


def decision_cost_when_needed(run_fraction_value: float, plan_needed_fraction: float, t_net: float, t_plan: float,
                              t_plan_feedback: float) -> float:
    """cost_plan_when_needed (my addition) as a ratio to feedback's per-view decision cost:
        (run_fraction * t_net + plan_needed_fraction * t_plan) / t_plan_feedback"""
    if float(t_plan_feedback) <= 0.0:
        raise ValueError("t_plan_feedback must be positive")
    return (float(run_fraction_value) * float(t_net) + float(plan_needed_fraction) * float(t_plan)) / float(t_plan_feedback)
