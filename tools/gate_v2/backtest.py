"""
Gate v2 back-test, pre-registered 2026-11-16 (tools/gate_v2/preregistration.md is the frozen rule).

What this file does:
  * pure scoring functions (numpy only, deterministic) for rules (b)-(n) of the pre-registration:
    the two-level bootstrap (directions within mesh, then meshes), candidate gate P (pooled
    average, equal weight, with a per-mesh loss guard in two forms), candidate gate C (per mesh,
    Holm-corrected), the statistic variants (pooled vs mean of per-view, equal vs cost weight,
    3-mesh median share), the DEGENERATE rules, the bucket rubric, leave-one-mesh-out, seed
    consistency, the controls and the one-sidedness check;
  * loaders that read an idea's RECORDED per-direction data where it exists and return a
    "no per-direction data" record otherwise (they never invent a number);
  * a CLI that refuses to score anything unless --i-have-committed is passed and the
    tools/gate_v2 folder is clean in git (the commit-first rule). --dry-run only checks which
    recorded files exist; it reads no cost.

Nothing here edits any other file. It writes only the report named by --out (and a .json beside it).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

# ---------------------------------------------------------------------------------------------
# Frozen constants (preregistration.md). Changing any of them after the commit voids the back-test.
# ---------------------------------------------------------------------------------------------
PREREG_DATE = "2026-11-16"
RESAMPLES = 10000
BOOT_SEED = 20261109
CI_LEVEL = 0.95
ALPHA_ONE_SIDED = 0.025          # one-sided, matches a 95 % two-sided CI upper bound < 1
GUARD_MARGIN = 0.002             # margin guard: point ratio > 1 + 0.002 fails the idea
BOUNDARY_BAND = 0.0005           # a mesh this close to a guard boundary is flagged "on the boundary"
DEGEN_NODES = 2.0                # mean nodes visited per view below this: degenerate mesh
DEGEN_SAME = 0.99                # learned answer equal to the baseline answer on >= 99 % of views
EXACT_ONE_TOL = 5e-5             # "ratio exactly 1.0000" = |r - 1| < 5e-5 (4-decimal print)
ZERO_SPREAD_TOL = 1e-12
TIE_SAME = 0.90                  # bucket rubric: same answer on >= 90 % of views reads as a tie
CEILING_ROOM = 0.005             # bucket rubric: headroom below 0.5 % is ceiling-limited
NEAR_BAND = 0.01                 # bucket rubric: within 1 % of the threshold is a near miss
DIRECTION_COS = math.cos(math.radians(0.5))  # two poses within 0.5 deg share a direction
NO_SEED = "-"

PRECHECK = "STOPPED AT PRE-CHECK"
UNRESOLVABLE = "UNRESOLVABLE"
OUTCOMES = ("PASS", "FAIL", "DEGENERATE", UNRESOLVABLE, PRECHECK)
PROXY_GAIN = 0.01                # rule (r): a counted-cost PASS with a gain under 1 % and no timed check

# Rule (t): ideas whose recorded results were seen while these rules were written. A demotion of one
# of them is reported but is NOT the independent demotion rules (h) / (m) require.
SHAPED_RULES = {
    "56": "rules (q)-(r) written after seeing 56 / 58",
    "58": "rules (q)-(r) written after seeing 56 / 58",
    "69": "loss-guard margin 1.002 chosen after seeing 76 / 74 / 69",
    "74": "loss-guard margin 1.002 chosen after seeing 76 / 74 / 69",
    "76": "loss-guard margin 1.002 chosen after seeing 76 / 74 / 69",
    "120": "rules (u)-(x) written after seeing 120",
    "66": "the near miss that started gate v2", "65": "listed near miss", "67": "listed near miss / control",
    "102": "control (structural tie)", "04": "listed near miss / pre-check", "21": "listed near miss",
    "73": "listed near miss", "46": "control (unseen cap)", "41": "pre-check example of rule (o)",
}
BUCKETS = ("pass", "near miss", "structural tie", "real loss", "ceiling-limited", "seed variance",
           "mixed", "degenerate", "unclassified")

# Calibration list (owner item 68): expected, NOT tuned to. Reported as held / broken.
CALIBRATION = (
    {"idea": "76", "mesh": "curved_torus", "recorded_ratio": 1.0020, "expect_margin_guard_trips": False},
    {"idea": "74", "mesh": "curved_torus", "recorded_ratio": 1.0037, "expect_margin_guard_trips": True},
    {"idea": "69", "mesh": "curved_torus", "recorded_ratio": 1.0135, "expect_margin_guard_trips": True},
)

# Controls (rule h). Keys: idea id, or "idea/group".
CONTROLS = (
    {"target": "102", "allowed": ("DEGENERATE", "FAIL"), "why": "structural tie (idea 102)"},
    {"target": "46/cap_holdout", "allowed": ("DEGENERATE", "FAIL"), "why": "46 unseen cap: selector = global best"},
    {"target": "67", "allowed": ("FAIL",), "why": "real average loss (idea 67)"},
    {"target": "04", "allowed": (PRECHECK, "FAIL"), "why": "stopped at pre-check, ceiling-limited (rule o)"},
    {"target": "41", "allowed": (PRECHECK, "FAIL"), "why": "stopped at pre-check, ceiling-limited (rule o)"},
)


class LoaderError(Exception):
    """Recorded data exists but cannot be read consistently: the idea is reported unreadable."""


# ---------------------------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------------------------
@dataclass
class MeshData:
    """One mesh of one group: per-view costs on the SAME views for every seed.

    baseline[s] and arm[s] are aligned arrays over views (a baseline shared by every seed is the
    same array under each key). clusters[i] is the direction of view i (whole directions are
    resampled). oracle is the per-view perfect pick against the baseline, when recorded."""
    mesh: str
    arm: Dict[str, np.ndarray]
    baseline: Dict[str, np.ndarray]
    clusters: np.ndarray
    oracle: Optional[np.ndarray] = None
    same_answer: Optional[Dict[str, np.ndarray]] = None
    nodes_visited: Optional[Dict[str, float]] = None
    recorded: Dict[str, Any] = field(default_factory=dict)  # cross-check numbers, notes
    cluster_kind: str = "direction"
    selection_cost: Optional[Dict[str, np.ndarray]] = None   # rule (q)/(v): recorded selection / inference
    #   cost per view, in the SAME unit as the arm (time for timed ideas); charged arm = arm + this
    alt_baselines: Dict[str, Dict[str, np.ndarray]] = field(default_factory=dict)  # rule (w): model-free
    #   baselines measured on the same views (name -> seed -> per-view cost)

    @property
    def seeds(self) -> List[str]:
        return list(self.arm.keys())

    @property
    def has_seeds(self) -> bool:
        return not (len(self.arm) == 1 and NO_SEED in self.arm)

    def validate(self) -> None:
        n = len(self.clusters)
        if not self.arm:
            raise ValueError(f"{self.mesh}: no arm")
        if set(self.arm) != set(self.baseline):
            raise ValueError(f"{self.mesh}: arm seeds {sorted(self.arm)} != baseline seeds {sorted(self.baseline)}")
        for s in self.arm:
            a, b = np.asarray(self.arm[s], np.float64), np.asarray(self.baseline[s], np.float64)
            if len(a) != n or len(b) != n:
                raise ValueError(f"{self.mesh}/{s}: {len(a)} arm, {len(b)} baseline, {n} cluster entries")
            if not (np.isfinite(a).all() and np.isfinite(b).all()) or (b <= 0).any() or (a < 0).any():
                raise ValueError(f"{self.mesh}/{s}: non-finite or non-positive cost")
        if self.oracle is not None and len(self.oracle) != n:
            raise ValueError(f"{self.mesh}: oracle length {len(self.oracle)} != {n}")


@dataclass
class GroupData:
    name: str              # split or tier, scored as its own claim (the v1 quantifier over groups is kept)
    meshes: List[MeshData]
    measure: str = "counted"               # "counted" (proxy cost) or "timed" (rule u, s)
    aa_half_width: Optional[float] = None  # timed: the measured A/A CI half-width of this test (rule u)


@dataclass
class IdeaData:
    idea: str
    folder: str
    claim: str
    baseline_name: str
    threshold: float = 1.0          # v1 threshold, used by the bucket rubric only
    threshold_op: str = "<"
    v1: Dict[str, Any] = field(default_factory=dict)
    groups: List[GroupData] = field(default_factory=list)
    status: str = "ok"              # "ok" | "no per-direction data: ..." | "unreadable: ..." | "headroom only: ..."
    seed_evidence: List[Dict[str, Any]] = field(default_factory=list)  # recorded per-seed numbers (e.g. idea 21)
    notes: List[str] = field(default_factory=list)
    precheck: bool = False          # rule (o): the idea stopped at a pre-check; groups hold its CEILING arm
    precheck_stat: str = "pooled"   # the statistic the pre-check used: "pooled" or "mean" (of per-view)
    timed_check: bool = False       # rule (r): the PASS was decided with a timed check
    timed_followup: str = ""        # rule (r): a later timed follow-up, quoted as recorded


# ---------------------------------------------------------------------------------------------
# Small pure helpers
# ---------------------------------------------------------------------------------------------
def percentile_ci(values: np.ndarray, level: float = CI_LEVEL) -> Tuple[float, float]:
    v = np.asarray(values, np.float64)
    lo = (1.0 - level) / 2.0
    return float(np.percentile(v, 100 * lo)), float(np.percentile(v, 100 * (1 - lo)))


def _rng(*key: int) -> np.random.Generator:
    return np.random.default_rng(np.random.SeedSequence([int(k) for k in key]))


def direction_clusters(directions: np.ndarray, cos_tol: float = DIRECTION_COS) -> np.ndarray:
    """Group unit directions: a view joins the first earlier cluster within 0.5 deg. Deterministic."""
    d = np.asarray(directions, np.float64)
    d = d / np.linalg.norm(d, axis=1, keepdims=True)
    reps: List[np.ndarray] = []
    out = np.empty(len(d), np.int64)
    for i, v in enumerate(d):
        if reps:
            dots = np.asarray(reps) @ v
            j = int(np.argmax(dots))
            if dots[j] >= cos_tol:
                out[i] = j
                continue
        reps.append(v)
        out[i] = len(reps) - 1
    return out


def holm_adjust(pvalues: Sequence[float]) -> np.ndarray:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    p = np.asarray(pvalues, np.float64)
    m = len(p)
    order = np.argsort(p, kind="stable")
    adj = np.empty(m)
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[idx]))
        adj[idx] = running
    return adj


def holds(value: float, op: str, threshold: float) -> bool:
    return {"<": value < threshold, "<=": value <= threshold, ">": value > threshold,
            ">=": value >= threshold}[op]


# ---------------------------------------------------------------------------------------------
# Per-mesh bootstrap (directions within mesh)
# ---------------------------------------------------------------------------------------------
@dataclass
class MeshStats:
    mesh: str
    seeds: List[str]
    has_seeds: bool
    n_views: int
    n_clusters: int
    cluster_kind: str
    point: float                    # pooled over seeds and views (deciding, item 68 (2))
    point_num: float                # sum of arm costs over seeds and views (cost weighting)
    point_den: float                # sum of baseline costs over seeds and views
    ci_lower: float
    ci_upper: float
    perview_point: float            # mean of per-view ratios (pooled over seeds)
    perview_ci: Tuple[float, float]
    seed_points: Dict[str, float]   # per-seed pooled ratio (reported)
    worst_seed: Optional[str]
    worst_point: Optional[float]
    worst_ci_upper: Optional[float]
    seed_median: Optional[float]
    seeds_consistent: Optional[bool]   # all seeds on the same side of 1 (rule n)
    seeds_side: Optional[str]
    oracle_ratio: Optional[float]
    headroom: Optional[float]           # 1 - oracle_ratio
    gain_captured: Optional[float]      # (1 - point) / (1 - oracle_ratio)
    same_answer_share: Optional[float]
    nodes_visited: Optional[float]
    p_one_sided: float                  # P(boot ratio >= 1), add-one
    boot_ratio: np.ndarray              # (R,) pooled ratio per resample
    boot_num: np.ndarray                # (R,) numerator (cost-weighted pooling)
    boot_den: np.ndarray
    boot_perview: np.ndarray
    recorded: Dict[str, Any]

    def summary(self) -> Dict[str, Any]:
        d = {k: v for k, v in self.__dict__.items() if not k.startswith("boot_")}
        return d


def mesh_bootstrap(mesh: MeshData, resamples: int = RESAMPLES, key: Sequence[int] = (BOOT_SEED,),
                   chunk: int = 1000) -> MeshStats:
    """Resample whole directions (clusters) with replacement, the same draws for every seed (paired)."""
    mesh.validate()
    seeds = mesh.seeds
    _, inv = np.unique(np.asarray(mesh.clusters), return_inverse=True)
    C = int(inv.max()) + 1
    L = np.stack([np.bincount(inv, np.asarray(mesh.arm[s], np.float64), C) for s in seeds])
    B = np.stack([np.bincount(inv, np.asarray(mesh.baseline[s], np.float64), C) for s in seeds])
    PV = np.stack([np.bincount(inv, np.asarray(mesh.arm[s], np.float64) / np.asarray(mesh.baseline[s], np.float64), C)
                   for s in seeds])
    cnt = np.bincount(inv, minlength=C).astype(np.float64)
    S = len(seeds)
    Lsum, Bsum, PVsum = L.sum(0), B.sum(0), PV.sum(0)

    point = float(Lsum.sum() / Bsum.sum())
    pv_point = float(PVsum.sum() / (S * cnt.sum()))
    seed_points = {s: float(L[i].sum() / B[i].sum()) for i, s in enumerate(seeds)}

    rng = _rng(*key)
    ratio = np.empty(resamples); num = np.empty(resamples); den = np.empty(resamples)
    pv = np.empty(resamples); worst = np.empty(resamples)
    for start in range(0, resamples, chunk):
        stop = min(resamples, start + chunk)
        idx = rng.integers(0, C, size=(stop - start, C))
        n_ = Lsum[idx].sum(1); d_ = Bsum[idx].sum(1)
        ratio[start:stop] = n_ / d_; num[start:stop] = n_; den[start:stop] = d_
        pv[start:stop] = PVsum[idx].sum(1) / (S * cnt[idx].sum(1))
        per_seed = L[:, idx].sum(-1) / B[:, idx].sum(-1)
        worst[start:stop] = per_seed.max(0)
    lo, hi = percentile_ci(ratio)

    has_seeds = mesh.has_seeds
    worst_seed = worst_point = worst_hi = seed_med = None
    consistent = side = None
    if has_seeds:
        worst_seed = max(seed_points, key=lambda s: seed_points[s])
        worst_point = seed_points[worst_seed]
        worst_hi = percentile_ci(worst)[1]
        seed_med = float(np.median(list(seed_points.values())))
        consistent, side = seed_consistency(list(seed_points.values()))

    oracle_ratio = headroom = captured = None
    if mesh.oracle is not None:
        base0 = np.asarray(mesh.baseline[seeds[0]], np.float64)
        oracle_ratio = float(np.asarray(mesh.oracle, np.float64).sum() / base0.sum())
        headroom = 1.0 - oracle_ratio
        captured = (1.0 - point) / headroom if headroom > 0 else None
    same = None
    if mesh.same_answer is not None:
        same = float(np.mean([np.mean(np.asarray(mesh.same_answer[s], bool)) for s in mesh.same_answer]))
    nodes = None
    if mesh.nodes_visited:
        nodes = float(np.mean(list(mesh.nodes_visited.values())))
    p = float((1 + np.sum(ratio >= 1.0)) / (resamples + 1))
    return MeshStats(mesh.mesh, seeds, has_seeds, len(inv), C, mesh.cluster_kind, point, float(Lsum.sum()),
                     float(Bsum.sum()), lo, hi, pv_point,
                     percentile_ci(pv), seed_points, worst_seed, worst_point, worst_hi, seed_med, consistent, side,
                     oracle_ratio, headroom, captured, same, nodes, p, ratio, num, den, pv, dict(mesh.recorded))


def seed_consistency(values: Sequence[float], threshold: float = 1.0) -> Tuple[Optional[bool], Optional[str]]:
    """Rule (n): all seeds strictly on the same side of the threshold."""
    v = np.asarray(values, np.float64)
    if len(v) < 2:
        return None, None
    if np.all(v < threshold):
        return True, "below"
    if np.all(v > threshold):
        return True, "above"
    return False, "both"


# ---------------------------------------------------------------------------------------------
# Loss guard (item 68 + addendum), degenerate rules (f)
# ---------------------------------------------------------------------------------------------
def guard_check(point: float, ci_lower: float, margin: Optional[float] = GUARD_MARGIN,
                margin_source: str = "counted-cost margin 0.002") -> Dict[str, Any]:
    """Both guard forms side by side, plus the boundary flags (addendum (1), (3)).

    margin None (a timed test with no recorded A/A half-width): the margin form equals the strict form."""
    strict = ci_lower > 1.0
    margin_trip = strict or (margin is not None and point > 1.0 + margin)
    on_boundary = (abs(ci_lower - 1.0) <= BOUNDARY_BAND) or \
        (margin is not None and abs(point - (1.0 + margin)) <= BOUNDARY_BAND)
    return {"strict_trips": bool(strict), "margin_trips": bool(margin_trip), "on_boundary": bool(on_boundary),
            "margin": margin, "margin_source": margin_source if margin is not None else
            "timed, no A/A recorded: strict form only"}


def mesh_degenerate_flags(st: MeshStats) -> List[str]:
    flags = []
    if st.nodes_visited is not None and st.nodes_visited < DEGEN_NODES:
        flags.append(f"nodes visited {st.nodes_visited:.3f} < {DEGEN_NODES:g}")
    if st.same_answer_share is not None and st.same_answer_share >= DEGEN_SAME:
        flags.append(f"same answer as baseline on {100 * st.same_answer_share:.2f} % of views")
    seed_vals = np.asarray(list(st.seed_points.values()))
    if (abs(st.point - 1.0) < EXACT_ONE_TOL and (st.ci_upper - st.ci_lower) <= ZERO_SPREAD_TOL
            and np.ptp(seed_vals) <= ZERO_SPREAD_TOL and np.all(np.abs(seed_vals - 1.0) < EXACT_ONE_TOL)):
        flags.append("ratio exactly 1.0000 with zero spread across seeds and resamples")
    return flags


def group_degenerate(stats: Sequence[MeshStats]) -> Tuple[bool, Dict[str, List[str]]]:
    """A group is DEGENERATE when MORE than half of its meshes are degenerate."""
    per = {s.mesh: mesh_degenerate_flags(s) for s in stats}
    n_deg = sum(1 for f in per.values() if f)
    return n_deg * 2 > len(stats), per


# ---------------------------------------------------------------------------------------------
# Candidate gate P (pooled average) and C (per mesh, Holm)
# ---------------------------------------------------------------------------------------------
def _pooled_over_meshes(stats: Sequence[MeshStats], mesh_draw: np.ndarray) -> Dict[str, np.ndarray]:
    R = mesh_draw.shape[0]
    W = np.stack([s.boot_ratio for s in stats], 1)           # (R, M)
    NUM = np.stack([s.boot_num for s in stats], 1)
    DEN = np.stack([s.boot_den for s in stats], 1)
    PVW = np.stack([s.boot_perview for s in stats], 1)
    ar = np.arange(R)[:, None]
    picked = W[ar, mesh_draw]
    return {"equal": picked.mean(1), "cost": NUM[ar, mesh_draw].sum(1) / DEN[ar, mesh_draw].sum(1),
            "perview": PVW[ar, mesh_draw].mean(1), "median": np.median(picked, 1)}


def _decide(point: float, upper: float, guard_tripped: bool) -> bool:
    return point < 1.0 and upper < 1.0 and not guard_tripped


def gate_p(stats: Sequence[MeshStats], key: Sequence[int] = (BOOT_SEED,), margin: Optional[float] = GUARD_MARGIN,
           loo: bool = True, margin_source: str = "counted-cost margin 0.002") -> Dict[str, Any]:
    """Pooled-average gate: mean over meshes of each mesh's pooled ratio, equal weight.

    Two-level bootstrap: each mesh's resample r comes from its own direction draws; the mesh-level
    draw picks M meshes with replacement per resample (a mesh drawn twice reuses its direction
    resample r). Pass = point < 1, CI upper < 1, and no mesh trips the loss guard (margin form
    decides; the strict form is reported beside)."""
    stats = list(stats)
    M = len(stats)
    R = len(stats[0].boot_ratio)
    mesh_draw = _rng(*key, 2).integers(0, M, size=(R, M))
    boot = _pooled_over_meshes(stats, mesh_draw)
    points = {
        "equal": float(np.mean([s.point for s in stats])),
        "cost": float(sum(s.point_num for s in stats) / sum(s.point_den for s in stats)),
        "perview": float(np.mean([s.perview_point for s in stats])),
        "median": float(np.median([s.point for s in stats])),
    }
    guards = {s.mesh: guard_check(s.point, s.ci_lower, margin, margin_source) for s in stats}
    strict_trip = any(g["strict_trips"] for g in guards.values())
    margin_trip = any(g["margin_trips"] for g in guards.values())
    out: Dict[str, Any] = {"meshes": [s.mesh for s in stats], "guards": guards,
                           "guard_strict_trips": strict_trip, "guard_margin_trips": margin_trip,
                           "variants": {}}
    for name in ("equal", "cost", "perview", "median"):
        lo, hi = percentile_ci(boot[name])
        out["variants"][name] = {"point": points[name], "ci_lower": lo, "ci_upper": hi,
                                 "share_below_1": float(np.mean(boot[name] < 1.0)),
                                 "pass_margin_guard": _decide(points[name], hi, margin_trip),
                                 "pass_strict_guard": _decide(points[name], hi, strict_trip),
                                 "pass_no_guard": _decide(points[name], hi, False)}
    primary = out["variants"]["equal"]
    out["point"], out["ci_lower"], out["ci_upper"] = primary["point"], primary["ci_lower"], primary["ci_upper"]
    out["pass"] = primary["pass_margin_guard"]
    out["pass_strict_guard"] = primary["pass_strict_guard"]
    out["fragile_weighting"] = out["variants"]["cost"]["pass_margin_guard"] != out["pass"]
    out["fragile_statistic"] = out["variants"]["perview"]["pass_margin_guard"] != out["pass"]
    out["loo"] = leave_one_mesh_out(stats, key, margin) if (loo and M >= 2) else None
    return out


def leave_one_mesh_out(stats: Sequence[MeshStats], key: Sequence[int] = (BOOT_SEED,),
                       margin: Optional[float] = GUARD_MARGIN) -> Dict[str, Any]:
    """Rule (k): drop each mesh in turn, re-score gate P on the rest; does the pass hold for every drop?"""
    stats = list(stats)
    drops = []
    for k, dropped in enumerate(stats):
        rest = [s for j, s in enumerate(stats) if j != k]
        R = len(rest[0].boot_ratio)
        draw = _rng(*key, 3, k).integers(0, len(rest), size=(R, len(rest)))
        eq = _pooled_over_meshes(rest, draw)["equal"]
        point = float(np.mean([s.point for s in rest]))
        lo, hi = percentile_ci(eq)
        trip = any(guard_check(s.point, s.ci_lower, margin)["margin_trips"] for s in rest)
        drops.append({"dropped": dropped.mesh, "point": point, "ci_lower": lo, "ci_upper": hi,
                      "pass": _decide(point, hi, trip)})
    return {"drops": drops, "pass_every_drop": all(d["pass"] for d in drops)}


def gate_c(stats: Sequence[MeshStats], alpha: float = ALPHA_ONE_SIDED) -> Dict[str, Any]:
    """Per-mesh gate: one-sided bootstrap test of ratio < 1 per mesh, Holm-corrected; every mesh must reject."""
    p = [s.p_one_sided for s in stats]
    adj = holm_adjust(p)
    per = {s.mesh: {"point": s.point, "ci_lower": s.ci_lower, "ci_upper": s.ci_upper, "p": p[i],
                    "p_holm": float(adj[i]), "reject_holm": bool(adj[i] <= alpha and s.point < 1.0),
                    "reject_uncorrected": bool(p[i] <= alpha and s.point < 1.0)}
           for i, s in enumerate(stats)}
    return {"alpha": alpha, "per_mesh": per, "pass": all(v["reject_holm"] for v in per.values()),
            "pass_uncorrected": all(v["reject_uncorrected"] for v in per.values())}


def _with(mesh: MeshData, arm: Optional[Dict[str, np.ndarray]] = None,
          baseline: Optional[Dict[str, np.ndarray]] = None) -> MeshData:
    return MeshData(mesh.mesh, arm if arm is not None else mesh.arm, baseline if baseline is not None else mesh.baseline,
                    mesh.clusters, oracle=mesh.oracle, same_answer=mesh.same_answer, nodes_visited=mesh.nodes_visited,
                    recorded=dict(mesh.recorded), cluster_kind=mesh.cluster_kind)


def charged(mesh: MeshData) -> Dict[str, np.ndarray]:
    """Rule (q): the arm with its recorded selection / inference cost added."""
    return {s: np.asarray(mesh.arm[s], np.float64) + np.asarray(mesh.selection_cost[s], np.float64) for s in mesh.seeds}


def strongest_model_free(group: GroupData) -> Tuple[str, Optional[str]]:
    """Rule (w): among the declared baseline and the recorded model-free baselines, the one with the lowest
    total cost over the group's meshes and seeds (only names recorded on EVERY mesh compete)."""
    names = set.intersection(*[set(m.alt_baselines) for m in group.meshes]) if group.meshes else set()
    if not names:
        return "declared", None
    total = {"declared": sum(float(np.sum(m.baseline[s])) for m in group.meshes for s in m.seeds)}
    for n in sorted(names):
        total[n] = sum(float(np.sum(m.alt_baselines[n].get(s, m.alt_baselines[n].get(NO_SEED))))
                       for m in group.meshes for s in m.seeds)
    best = min(total, key=lambda k: (total[k], k != "declared"))
    return best, (best if best != "declared" else None)


def power_unresolvable(point: float, ci_lower: float, ci_upper: float) -> Tuple[bool, float]:
    """Rule (s): a timed result whose CI half-width exceeds the gain being tested |1 - point|."""
    half = (ci_upper - ci_lower) / 2.0
    return bool(half > abs(1.0 - point)), float(half)


def score_group(group: GroupData, resamples: int = RESAMPLES, seed: int = BOOT_SEED, group_index: int = 0,
                margin: Optional[float] = GUARD_MARGIN) -> Dict[str, Any]:
    """margin is the counted-cost margin; a timed group uses its own A/A half-width (rule u)."""
    timed = group.measure == "timed"
    use_margin = group.aa_half_width if timed else margin
    source = (f"timed: A/A half-width {group.aa_half_width:.6f}" if (timed and group.aa_half_width is not None)
              else ("timed, no A/A recorded" if timed else f"counted-cost margin {margin:g}"))
    best_name, alt = strongest_model_free(group)
    declared_meshes = group.meshes
    has_sel = all(m.selection_cost is not None for m in group.meshes) and group.meshes
    head = []
    for m in group.meshes:
        arm = charged(m) if has_sel else m.arm
        base = ({s: m.alt_baselines[alt].get(s, m.alt_baselines[alt].get(NO_SEED)) for s in m.seeds}
                if alt else m.baseline)
        head.append(_with(m, arm, base))
    stats = [mesh_bootstrap(m, resamples, (seed, group_index, 1, i)) for i, m in enumerate(head)]
    degen, flags = group_degenerate(stats)
    p = gate_p(stats, (seed, group_index), use_margin, margin_source=source)
    c = gate_c(stats)
    beside: Dict[str, Any] = {}
    if has_sel:   # uncharged ratio beside the charged headline (rule q)
        un = [mesh_bootstrap(_with(m, m.arm, h.baseline), resamples, (seed, group_index, 5, i))
              for i, (m, h) in enumerate(zip(declared_meshes, head))]
        beside["uncharged"] = {s.mesh: {"point": s.point, "ci_lower": s.ci_lower, "ci_upper": s.ci_upper} for s in un}
        beside["uncharged_equal_mean"] = float(np.mean([s.point for s in un]))
    if alt:       # learned vs the declared baseline beside the strongest model-free one (rule w)
        dec = [mesh_bootstrap(_with(m, h.arm, m.baseline), resamples, (seed, group_index, 6, i))
               for i, (m, h) in enumerate(zip(declared_meshes, head))]
        beside["vs_declared_baseline"] = {s.mesh: {"point": s.point, "ci_lower": s.ci_lower, "ci_upper": s.ci_upper}
                                          for s in dec}
        beside["vs_declared_equal_mean"] = float(np.mean([s.point for s in dec]))
    charged_ok = (p["point"] < 1.0) if has_sel else None      # rule (v): a second required condition
    unres, half = power_unresolvable(p["point"], p["ci_lower"], p["ci_upper"])

    def outcome(passed: bool) -> str:
        if degen:
            return "DEGENERATE"
        if passed and (charged_ok is None or charged_ok):
            return "PASS"
        if timed and unres:
            return UNRESOLVABLE
        return "FAIL"
    return {"group": group.name, "stats": stats, "degenerate": degen, "degenerate_flags": flags,
            "gate_p": p, "gate_c": c, "measure": group.measure, "margin_applied": source,
            "baseline_used": best_name if alt else "declared", "beside": beside,
            "charged": bool(has_sel), "charged_ok": charged_ok, "power_half_width": half,
            "power_unresolvable": bool(timed and unres),
            "outcome_p": outcome(p["pass"]), "outcome_p_strict": outcome(p["pass_strict_guard"]),
            "outcome_c": outcome(c["pass"])}


def combine_outcomes(outcomes: Sequence[str]) -> str:
    """Across groups: any FAIL -> FAIL; else UNRESOLVABLE; else DEGENERATE; else PASS."""
    if not outcomes:
        raise ValueError("no group outcome")
    for o in ("FAIL", UNRESOLVABLE, "DEGENERATE"):
        if o in outcomes:
            return o
    return "PASS"


# ---------------------------------------------------------------------------------------------
# Bucket rubric (g)
# ---------------------------------------------------------------------------------------------
@dataclass
class UnitEvidence:
    """The evidence fields one unit (mesh x group, or one per-seed check) needs for its bucket."""
    name: str
    value: float                       # the value the deciding rule uses (pooled for v2 meshes)
    threshold: float = 1.0
    op: str = "<"                      # the unit passes when value <op> threshold
    ci_lower: Optional[float] = None
    ci_upper: Optional[float] = None
    seed_values: Sequence[float] = ()
    oracle_ratio: Optional[float] = None
    same_answer_share: Optional[float] = None
    nodes_visited: Optional[float] = None
    degenerate_flags: Sequence[str] = ()

    @property
    def lower_better(self) -> bool:
        return self.op in ("<", "<=")

    def passes(self) -> bool:
        if not holds(self.value, self.op, self.threshold):
            return False
        if self.lower_better and self.ci_upper is not None:
            return holds(self.ci_upper, self.op, self.threshold)
        if not self.lower_better and self.ci_lower is not None:
            return holds(self.ci_lower, self.op, self.threshold)
        return True


def is_tie(u: UnitEvidence) -> bool:
    """Tie evidence, checked BEFORE pass/fail: a unit that 'passes' on 0.5 % of its views is still a tie."""
    return bool((u.nodes_visited is not None and u.nodes_visited < DEGEN_NODES) or
                (u.same_answer_share is not None and u.same_answer_share >= TIE_SAME) or
                any("exactly 1.0000" in f for f in u.degenerate_flags))


def unit_label(u: UnitEvidence) -> Tuple[str, str]:
    """(label, reason) of a failing unit, by fixed precedence: tie, ceiling, seed-split, loss, near, other."""
    thr = u.threshold
    if is_tie(u):
        return "tie", "nodes < 2, or same answer on >= 90 % of views, or an exact 1.0000"
    if u.lower_better and u.oracle_ratio is not None and \
       ((not holds(u.oracle_ratio, u.op, thr)) or (1.0 - u.oracle_ratio) < CEILING_ROOM):
        return "ceiling", f"oracle ratio {u.oracle_ratio:.5f}: the perfect pick cannot clear {thr:g} or room < 0.5 %"
    seeds = list(u.seed_values)
    if len(seeds) >= 2:
        ok = [holds(v, u.op, thr) for v in seeds]
        median_ok = holds(float(np.median(seeds)), u.op, thr)
        if any(ok) and not all(ok) and median_ok and not holds(u.value, u.op, thr):
            return "seed-split", "seeds on both sides; the seed median passes, the deciding value fails"
    worse = (lambda x: x > thr) if u.lower_better else (lambda x: x < thr)
    if u.lower_better and u.ci_lower is not None and u.ci_lower > thr:
        return "loss", f"CI lower {u.ci_lower:.5f} above {thr:g}"
    if not u.lower_better and u.ci_upper is not None and u.ci_upper < thr:
        return "loss", f"CI upper {u.ci_upper:.5f} below {thr:g}"
    if len(seeds) >= 2 and all(worse(v) for v in seeds) and worse(u.value):
        return "loss", "every seed on the losing side (consistent, rule n)"
    if abs(u.value - thr) <= NEAR_BAND * max(1.0, abs(thr)):
        return "near", f"value {u.value:.5f} within 1 % of {thr:g}, not significantly worse"
    if u.ci_lower is None and u.ci_upper is None and worse(u.value) and abs(u.value - thr) > NEAR_BAND:
        return "loss", "beyond 1 % on the losing side (no CI recorded)"
    return "other", "fits no rubric label"


LABEL_TO_BUCKET = {"tie": "structural tie", "ceiling": "ceiling-limited", "seed-split": "seed variance",
                   "loss": "real loss", "near": "near miss", "other": "unclassified"}


def assign_bucket(units: Sequence[UnitEvidence], outcome: Optional[str] = None) -> Dict[str, Any]:
    """Fixed rubric (g). Evidence per unit is returned with the assignment."""
    units = list(units)
    if not units:
        return {"bucket": "unclassified", "evidence": [], "reason": "no evidence"}
    evidence = []
    for u in units:
        lab, why = ("pass", "passes its threshold") if (u.passes() and not is_tie(u)) else unit_label(u)
        evidence.append({"unit": u.name, "value": u.value, "threshold": u.threshold, "op": u.op,
                         "ci_lower": u.ci_lower, "ci_upper": u.ci_upper, "seed_values": list(u.seed_values),
                         "oracle_ratio": u.oracle_ratio, "same_answer_share": u.same_answer_share,
                         "nodes_visited": u.nodes_visited, "label": lab, "reason": why})
    ties = sum(1 for e in evidence if e["label"] == "tie")
    if ties * 2 > len(evidence):
        return {"bucket": "structural tie", "evidence": evidence, "reason": "more than half of the units tie"}
    if outcome == "DEGENERATE":
        return {"bucket": "degenerate", "evidence": evidence, "reason": "a degenerate rule fired"}
    failing = [e["label"] for e in evidence if e["label"] != "pass"]
    if not failing:
        return {"bucket": "pass", "evidence": evidence, "reason": "every unit passes"}
    kinds = sorted(set(failing))
    if len(kinds) == 1:
        return {"bucket": LABEL_TO_BUCKET[kinds[0]], "evidence": evidence, "reason": f"every failing unit: {kinds[0]}"}
    return {"bucket": "mixed", "evidence": evidence,
            "reason": "failing units: " + ", ".join(f"{k} x{failing.count(k)}" for k in kinds)}


def units_from_stats(stats: Sequence[MeshStats], flags: Mapping[str, Sequence[str]], group: str,
                     threshold: float, op: str) -> List[UnitEvidence]:
    return [UnitEvidence(name=f"{group}/{s.mesh}", value=s.point, threshold=threshold, op=op,
                         ci_lower=s.ci_lower, ci_upper=s.ci_upper,
                         seed_values=list(s.seed_points.values()) if s.has_seeds else (),
                         oracle_ratio=s.oracle_ratio, same_answer_share=s.same_answer_share,
                         nodes_visited=s.nodes_visited, degenerate_flags=flags.get(s.mesh, ()))
            for s in stats]


# ---------------------------------------------------------------------------------------------
# Verdict moves, one-sidedness (m), controls (h), calibration, A/A margin (addendum (2))
# ---------------------------------------------------------------------------------------------
def count_moves(rows: Sequence[Mapping[str, str]], candidate_key: str) -> Dict[str, Any]:
    """rows: {"idea", "v1", candidate_key}. DEGENERATE is never a move (counted aside)."""
    rescues = [r["idea"] for r in rows if r["v1"] == "FAIL" and r[candidate_key] == "PASS"]
    demotions = [r["idea"] for r in rows if r["v1"] == "PASS" and r[candidate_key] == "FAIL"]
    to_degen = [r["idea"] for r in rows if r["v1"] in ("PASS", "FAIL") and r[candidate_key] == "DEGENERATE"]
    to_unres = [r["idea"] for r in rows if r["v1"] in ("PASS", "FAIL") and r[candidate_key] == UNRESOLVABLE]
    independent = [i for i in demotions if i not in SHAPED_RULES]
    if not demotions and not rescues:
        side = "no verdict moved"
    elif not independent and rescues:
        side = ("one-sided: candidate rejected (rescues only)" if not demotions else
                "one-sided: candidate rejected (demotions only among ideas that shaped the rules: "
                + ", ".join(demotions) + ")")
    elif not demotions:
        side = "one-sided: candidate rejected (rescues only)"
    elif not rescues:
        side = "one-sided: candidate rejected (demotions only)"
    else:
        side = "two-sided"
    return {"rescues": rescues, "demotions": demotions, "independent_demotions": independent,
            "to_degenerate": to_degen, "to_unresolvable": to_unres, "sidedness": side}


def check_controls(outcomes: Mapping[str, str], controls: Sequence[Mapping[str, Any]] = CONTROLS) -> List[Dict[str, Any]]:
    """outcomes maps "idea" and "idea/group" to an outcome. A control not scored counts as broken."""
    out = []
    for c in controls:
        got = outcomes.get(c["target"])
        out.append({"target": c["target"], "why": c["why"], "allowed": list(c["allowed"]), "got": got,
                    "holds": got in c["allowed"]})
    return out


def decide_candidate(controls: Sequence[Mapping[str, Any]], moves: Mapping[str, Any]) -> Dict[str, Any]:
    """Rule (h)+(m): P is accepted only if every control holds AND >= 1 rescue AND >= 1 demotion."""
    reasons = [f"control {c['target']} broken (got {c['got']}, allowed {c['allowed']})" for c in controls if not c["holds"]]
    if not moves.get("independent_demotions", [i for i in moves["demotions"] if i not in SHAPED_RULES]):
        reasons.append("no past PASS demoted among ideas that did not shape the rules: one-sided"
                       + (f" (demoted but rule-shaping: {moves['demotions']})" if moves["demotions"] else ""))
    if not moves["rescues"]:
        reasons.append("no FAIL rescued: one-sided")
    accepted = not reasons
    return {"candidate_p_accepted": accepted, "chosen_gate": "P (pooled average)" if accepted else "C (per mesh, Holm)",
            "reasons": reasons}


def check_calibration(observed: Mapping[Tuple[str, str], Mapping[str, Any]],
                      calibration: Sequence[Mapping[str, Any]] = CALIBRATION) -> List[Dict[str, Any]]:
    """observed[(idea, mesh)] = guard_check(...) dict plus "point". Missing -> "not scored"."""
    rows = []
    for c in calibration:
        o = observed.get((c["idea"], c["mesh"]))
        if o is None:
            rows.append({**c, "status": "not scored"})
            continue
        held = bool(o["margin_trips"]) == bool(c["expect_margin_guard_trips"])
        rows.append({**c, "point": o.get("point"), "ci_lower": o.get("ci_lower"), "margin_trips": o["margin_trips"],
                     "on_boundary": o["on_boundary"], "status": "held" if held else "BROKEN"})
    return rows


def aa_margin(half_widths: Sequence[float]) -> Optional[float]:
    """Principled margin candidate: median A/A (or tie) CI half-width across recorded ideas."""
    v = [float(x) for x in half_widths if x is not None and np.isfinite(x) and x > 0]
    return float(np.median(v)) if v else None


# ---------------------------------------------------------------------------------------------
# Idea-level scoring
# ---------------------------------------------------------------------------------------------
def score_idea(idea: IdeaData, resamples: int = RESAMPLES, seed: int = BOOT_SEED,
               alt_margin: Optional[float] = None) -> Dict[str, Any]:
    res: Dict[str, Any] = {"idea": idea.idea, "folder": idea.folder, "claim": idea.claim,
                           "baseline": idea.baseline_name, "v1": idea.v1, "status": idea.status,
                           "notes": list(idea.notes), "groups": []}
    if idea.status != "ok":
        units = [UnitEvidence(**e) for e in idea.seed_evidence] if idea.seed_evidence else []
        res["bucket"] = assign_bucket(units) if units else {"bucket": "unclassified", "evidence": [],
                                                            "reason": "no per-direction data and no unit evidence"}
        res["outcome_p"] = res["outcome_c"] = res["outcome_p_strict"] = "NOT SCORED"
        return res
    res["headroom_section"] = headroom_section(idea, resamples, seed)
    if idea.precheck:
        res["status"] = "stopped at pre-check"
        for key in ("outcome_p", "outcome_p_strict", "outcome_c", "outcome_p_alt_margin"):
            res[key] = PRECHECK
        units = []
        for row in res["headroom_section"]:
            if not row["recorded"]:
                continue
            v = row["mean_ratio"] if idea.precheck_stat == "mean" else row["pooled_ratio"]
            units.append(UnitEvidence(name=f"{row['group']}/{row['mesh']} ceiling ({idea.precheck_stat})", value=v,
                                      threshold=idea.threshold, op=idea.threshold_op, oracle_ratio=v,
                                      seed_values=list(row["seed_ratios"].values()) if row["has_seeds"] else ()))
        res["bucket"] = assign_bucket(units)
        return res
    units: List[UnitEvidence] = []
    for gi, g in enumerate(idea.groups):
        gr = score_group(g, resamples, seed, gi)
        if alt_margin is not None:
            if g.measure == "counted":
                alt = gate_p(gr["stats"], (seed, gi), float(alt_margin), loo=False)
                ok = alt["pass"] and (gr["charged_ok"] is None or gr["charged_ok"])
                gr["outcome_p_alt_margin"] = "DEGENERATE" if gr["degenerate"] else ("PASS" if ok else "FAIL")
            else:
                gr["outcome_p_alt_margin"] = gr["outcome_p"]   # timed groups keep their own A/A margin
            gr["alt_margin"] = alt_margin
        units += units_from_stats(gr["stats"], gr["degenerate_flags"], g.name, idea.threshold, idea.threshold_op)
        res["groups"].append(gr)
    for key in ("outcome_p", "outcome_p_strict", "outcome_c") + (("outcome_p_alt_margin",) if alt_margin is not None else ()):
        res[key] = combine_outcomes([g[key] for g in res["groups"]])
    res["bucket"] = assign_bucket(units, res["outcome_p"])
    res["proxy_flags"] = proxy_flags(idea, res)
    return res


def proxy_flags(idea: IdeaData, res: Mapping[str, Any]) -> Dict[str, Any]:
    """Rule (r): a PASS decided on counted (proxy) cost with a gain under 1 % and no timed check."""
    counted = all(g["measure"] == "counted" for g in res["groups"])
    gains = [1.0 - g["gate_p"]["point"] for g in res["groups"]]
    small = bool(gains) and min(gains) < PROXY_GAIN
    flag = counted and small and not idea.timed_check
    return {"v2_proxy_only_pass": bool(flag and res.get("outcome_p") == "PASS"),
            "v1_proxy_only_pass": bool(flag and idea.v1.get("verdict") == "PASS"),
            "smallest_group_gain_pct": 100 * min(gains) if gains else None,
            "timed_followup": idea.timed_followup or None}


def headroom_section(idea: IdeaData, resamples: int = RESAMPLES, seed: int = BOOT_SEED) -> List[Dict[str, Any]]:
    """Rule (p)/(i): one headroom section per idea: the ceiling vs the baseline per mesh, with a
    direction-bootstrap CI, per seed where the ceiling has seeds (best seed and all seeds), and the
    pooled vs mean-of-per-view reading. For a pre-check idea the ceiling IS the recorded arm."""
    rows = []
    for gi, g in enumerate(idea.groups):
        for mi, m in enumerate(g.meshes):
            if idea.precheck:
                ceil = MeshData(m.mesh, m.arm, m.baseline, m.clusters, cluster_kind=m.cluster_kind)
            elif m.oracle is not None:
                s0 = m.seeds[0]
                ceil = MeshData(m.mesh, {NO_SEED: np.asarray(m.oracle, np.float64)}, {NO_SEED: m.baseline[s0]},
                                m.clusters, cluster_kind=m.cluster_kind)
            else:
                rows.append({"group": g.name, "mesh": m.mesh, "recorded": False})
                continue
            st = mesh_bootstrap(ceil, resamples, (seed, gi, 4, mi))
            best = min(st.seed_points, key=lambda k: st.seed_points[k]) if st.has_seeds else None
            rows.append({"group": g.name, "mesh": m.mesh, "recorded": True, "has_seeds": st.has_seeds,
                         "pooled_ratio": st.point, "ci_lower": st.ci_lower, "ci_upper": st.ci_upper,
                         "mean_ratio": st.perview_point, "mean_ci": st.perview_ci,
                         "pooled_room_pct": 100 * (1 - st.point), "mean_room_pct": 100 * (1 - st.perview_point),
                         "seed_ratios": st.seed_points if st.has_seeds else {},
                         "best_seed": best, "best_seed_ratio": st.seed_points[best] if best else None})
    return rows


# ---------------------------------------------------------------------------------------------
# Loaders (read recorded data only)
# ---------------------------------------------------------------------------------------------
def read_csv_rows(path: Path) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(ln for ln in f if not ln.startswith("#")))


def read_views_csv(path: Path) -> Dict[int, Dict[str, float]]:
    """nosp_eval per-view rows: view_id -> {sah, sah_rebuilt, opt, pred}."""
    rows = read_csv_rows(path)
    if not rows or "pred_cost" not in rows[0]:
        raise LoaderError(f"{path}: not a nosp_eval views CSV")
    out = {}
    for r in rows:
        out[int(r["view_id"])] = {"sah": float(r["sah_cost_dataset"]), "sah_rebuilt": float(r["sah_cost_rebuilt"]),
                                  "opt": float(r["opt_cost"]), "pred": float(r["pred_cost"])}
    return out


def read_pose_directions(path: Path) -> Dict[int, np.ndarray]:
    rows = read_csv_rows(path)
    return {int(r["index"]): np.array([float(r["px"]) - float(r["tx"]), float(r["py"]) - float(r["ty"]),
                                       float(r["pz"]) - float(r["tz"])]) for r in rows}


def clusters_for(view_ids: Sequence[int], poses: Optional[Path]) -> Tuple[np.ndarray, str]:
    if poses is None or not poses.exists():
        return np.arange(len(view_ids)), "view (directions not recorded: CI treats each view as a direction)"
    dirs = read_pose_directions(poses)
    missing = [v for v in view_ids if v not in dirs]
    if missing:
        raise LoaderError(f"{poses}: {len(missing)} scored views have no pose (e.g. {missing[:3]})")
    return direction_clusters(np.stack([dirs[v] for v in view_ids])), "direction"


def read_verdict(folder: Path) -> Dict[str, Any]:
    p = folder / "verdict.json"
    if not p.exists():
        return {"verdict": "MISSING"}
    v = json.loads(p.read_text(encoding="utf-8"))
    return {k: v.get(k) for k in ("verdict", "gate", "detail", "passed", "total", "mode")} | {"key_metrics": v.get("key_metrics", {})}


@dataclass
class Registry:
    idea: str
    folder: str
    claim: str
    baseline: str
    kind: str = "views_csv"       # views_csv | npz76 | draw102 | struct46 | none | headroom04
    threshold: float = 1.0
    op: str = "<"
    groups: Dict[str, List[str]] = field(default_factory=dict)   # group -> meshes
    seeds: Sequence[str] = ()
    arm: str = ""                 # path pattern with {mesh} {group} {seed}
    baseline_arm: str = ""        # empty: the SAH column of the arm file
    poses: str = ""               # path pattern with {mesh}
    reason: str = ""              # for kind == none
    json_check: bool = True       # cross-check costRatio in the arm's .json twin
    precheck: bool = False        # rule (o): stopped at a pre-check; the arm is the ceiling
    precheck_stat: str = "pooled"
    alt_baselines: Dict[str, str] = field(default_factory=dict)   # rule (w): name -> views CSV pattern (pred_cost)
    timed_check: bool = False
    timed_followup: str = ""


def _views_csv_loader(reg: Registry, root: Path) -> IdeaData:
    base = root / reg.folder / "full"
    idea = _idea_shell(reg, base)
    for gname, meshes in reg.groups.items():
        g = GroupData(gname, [])
        for mesh in meshes:
            arms, bases, same = {}, {}, {}
            ids_ref: Optional[List[int]] = None
            opt = None
            mism = 0
            checks = {}
            for seed in reg.seeds:
                p = base / reg.arm.format(mesh=mesh, group=gname, seed=seed)
                if not p.exists():
                    raise LoaderError(f"missing {p}")
                rows = read_views_csv(p)
                ids = sorted(rows)
                if ids_ref is None:
                    ids_ref = ids
                elif ids != ids_ref:
                    raise LoaderError(f"{p}: views differ from the other seeds")
                pred = np.array([rows[v]["pred"] for v in ids])
                if reg.baseline_arm:
                    bp = base / reg.baseline_arm.format(mesh=mesh, group=gname, seed=seed)
                    brows = read_views_csv(bp)
                    if sorted(brows) != ids:
                        raise LoaderError(f"{bp}: views differ from {p}")
                    b = np.array([brows[v]["pred"] for v in ids])
                else:
                    b = np.array([rows[v]["sah"] for v in ids])
                    mism += int(np.sum(np.abs(b - np.array([rows[v]["sah_rebuilt"] for v in ids])) > 1e-6 * b))
                    opt = np.array([rows[v]["opt"] for v in ids])
                    j = p.with_name(p.name.replace("_views.csv", ".json"))
                    if reg.json_check and j.exists():
                        rec = json.loads(j.read_text(encoding="utf-8")).get("costRatio")
                        if rec is not None:
                            checks[seed] = {"recorded_costRatio": float(rec), "recomputed": float(pred.sum() / b.sum())}
                arms[seed], bases[seed] = pred, b
                same[seed] = np.abs(pred - b) <= 1e-9 * np.maximum(1.0, np.abs(b))
            cl, kind = clusters_for(ids_ref or [], (base / reg.poses.format(mesh=mesh)) if reg.poses else None)
            alts: Dict[str, Dict[str, np.ndarray]] = {}
            for an, pat in reg.alt_baselines.items():
                ap_ = base / pat.format(mesh=mesh, group=gname, seed=NO_SEED)
                if not ap_.exists():
                    raise LoaderError(f"missing model-free baseline {ap_}")
                arows = read_views_csv(ap_)
                if sorted(arows) != ids_ref:
                    raise LoaderError(f"{ap_}: views differ from the arm")
                alts[an] = {NO_SEED: np.array([arows[v]["pred"] for v in ids_ref])}
            md = MeshData(mesh, arms, bases, cl, oracle=opt, same_answer=same, cluster_kind=kind, alt_baselines=alts,
                          recorded={"sah_dataset_vs_rebuilt_mismatches": mism, "costRatio_check": checks,
                                    "same_answer_proxy": "learned cost equal to the baseline cost on the view"})
            bad = [s for s, c in checks.items() if abs(c["recorded_costRatio"] - c["recomputed"]) > 1e-5]
            if bad:
                raise LoaderError(f"{mesh}: recomputed pooled ratio differs from the recorded costRatio for seeds {bad}")
            g.meshes.append(md)
        idea.groups.append(g)
    return idea


def _idea_shell(reg: Registry, base: Path) -> IdeaData:
    v1 = read_verdict(base)
    stopped = reg.precheck or str(v1.get("detail") or "").startswith("stopped early")
    return IdeaData(reg.idea, reg.folder, reg.claim, reg.baseline, reg.threshold, reg.op, v1,
                    precheck=stopped, precheck_stat=reg.precheck_stat, timed_check=reg.timed_check,
                    timed_followup=reg.timed_followup)


def _npz76_loader(reg: Registry, root: Path) -> IdeaData:
    base = root / reg.folder / "full"
    idea = _idea_shell(reg, base)
    scores = json.loads((base / "02_score" / "scores.json").read_text(encoding="utf-8"))
    skipped = json.loads((base / "02_score" / "skipped.json").read_text(encoding="utf-8"))
    if skipped:
        idea.notes.append(f"skipped meshes recorded by the idea: {skipped}")
    g = GroupData("cap_holdout", [])
    for mesh in reg.groups["cap_holdout"]:
        z = np.load(base / "02_score" / mesh / "arrays.npz")
        arm, sah = z["lookup_cost"].astype(np.float64), z["sah_cap"].astype(np.float64)
        rec = float(scores[mesh]["ratio_vs_sah"])
        if abs(arm.sum() / sah.sum() - rec) > 1e-6:
            raise LoaderError(f"76/{mesh}: lookup / SAH recomputed {arm.sum() / sah.sum():.6f} != recorded {rec:.6f}")
        g.meshes.append(MeshData(mesh, {NO_SEED: arm}, {NO_SEED: sah}, z["cap_direction"].astype(np.int64),
                                 oracle=z["oracle_cost"].astype(np.float64),
                                 alt_baselines={"constant plane": {NO_SEED: z["const_cost"].astype(np.float64)}},
                                 same_answer={NO_SEED: np.abs(arm - sah) <= 1e-9 * sah},
                                 recorded={"recorded_ratio_vs_sah": rec, "recorded_ci_upper": scores[mesh].get("ci_upper"),
                                           "recorded_ci_lower": scores[mesh].get("ci_lower")}))
    idea.groups.append(g)
    idea.notes.append("no seeds: CI covers direction sampling only (the lookup is deterministic)")
    return idea


def _draw102_loader(reg: Registry, root: Path, psnr_floor: float = 40.0) -> IdeaData:
    base = root / reg.folder / "full"
    idea = _idea_shell(reg, base)
    state = json.loads((base / "state.json").read_text(encoding="utf-8"))
    levels = state["stages"]["levels"]["outputs"]["levels"]
    scores = json.loads((base / "09_score" / "scores.json").read_text(encoding="utf-8"))
    for tier, meshes in reg.groups.items():
        aa = scores["units"][tier]["control"].get("half_width")
        g = GroupData(tier, [], measure="timed", aa_half_width=float(aa) if aa is not None else None)
        for mesh in meshes:
            rows = read_csv_rows(base / "08_draw" / mesh / "run_draw.csv")
            by: Dict[str, Dict[int, Tuple[float, float, int]]] = {}
            for r in rows:
                by.setdefault(r["arm"], {})[int(r["view"])] = (float(r["median_ns"]), float(r["psnr_db"]), int(r["kept_triangles"]))
            ids = sorted(by["full"])
            full = np.array([by["full"][v][0] for v in ids])

            def cost(arm: str) -> np.ndarray:
                t = np.array([by[arm][v][0] for v in ids]); q = np.array([by[arm][v][1] for v in ids])
                return np.where(q < psnr_floor, full, t)   # below 40 dB counts at the full mesh's time
            dist = cost("distance")
            arms, bases, same, nodes = {}, {}, {}, {}
            for s in reg.seeds:
                a = f"learned_seed{s}"
                if a not in by or sorted(by[a]) != ids:
                    raise LoaderError(f"102/{mesh}: arm {a} missing or on other views")
                arms[s], bases[s] = cost(a), dist
                same[s] = np.array([by[a][v][2] == by["distance"][v][2] and by[a][v][0] == by["distance"][v][0] for v in ids])
                nodes[s] = float(levels[mesh][s]["nodes_visited_mean"])
            md = MeshData(mesh, arms, bases, np.arange(len(ids)), same_answer=same, nodes_visited=nodes,
                          cluster_kind="view (each far cap view is one direction in idea 89's set; no pose file here)",
                          recorded={"recorded_worst_seed_ratio": scores["units"][tier]["gate"]["per_mesh"].get(mesh)})
            g.meshes.append(md)
        idea.groups.append(g)
    idea.notes.append("102: worst-seed ratio recorded by the idea is printed beside the pooled one; A/A rows (full_b) are not scored")
    return idea


def _struct46_loader(reg: Registry, root: Path) -> IdeaData:
    base = root / reg.folder / "full"
    idea = _idea_shell(reg, base)
    repo = root.parent.parent
    sys.path.insert(0, str(repo / "tools" / "training"))
    try:
        from nosp_struct_schema import ENTRANT_NAMES, STATUS_OK, read_nospstruct, summarize  # type: ignore
    finally:
        sys.path.pop(0)
    ds = read_nospstruct(base / "02_select" / "structures.nospstruct")
    summ = summarize(ds)
    comp = ds["views"]["costs"]["composite"].astype(np.float64)
    status = ds["views"]["costs"]["status"]
    gbest_name = str(summ["global_best_name"])
    gbest = comp[:, int(summ["global_best"])]
    entrants = ("flatbvh-sah", "uniform-grid", "tinybvh", "bvh-index")   # idea 46 selector_core.ENTRANTS
    ids_e = [ENTRANT_NAMES.index(e) for e in entrants]
    ok = status[:, ids_e] == STATUS_OK
    oracle_all = np.where(ok, comp[:, ids_e], np.inf).min(1)
    scores = json.loads((base / "05_score" / "scores.json").read_text(encoding="utf-8"))
    for split in reg.groups:
        arms, bases, same = {}, {}, {}
        ids_ref = None
        for s in reg.seeds:
            rows = read_csv_rows(base / "05_score" / f"{split}_seed{s}_regret.csv")
            ids = [int(r["viewId"]) for r in rows]
            if ids_ref is None:
                ids_ref = ids
            elif ids != ids_ref:
                raise LoaderError(f"46/{split}/{s}: views differ between seeds")
            meas = np.array([float(r["measuredCost"]) for r in rows])
            col = np.array([comp[v, ENTRANT_NAMES.index(r["entrant"])] for v, r in zip(ids, rows)])
            if np.max(np.abs(meas - col) / col) > 1e-9:
                raise LoaderError(f"46/{split}/{s}: CSV measuredCost does not match the sidecar composite")
            arms[s], bases[s] = meas, gbest[ids]
            same[s] = np.array([r["entrant"] == gbest_name for r in rows])
        rec = scores["folds"][split]["heldout_global_best"]
        if abs(gbest[ids_ref].mean() - rec) > 1e-6 * rec:
            raise LoaderError(f"46/{split}: global-best mean {gbest[ids_ref].mean()} != recorded {rec}")
        cl, kind = clusters_for(ids_ref, base / reg.poses)
        idea.groups.append(GroupData(split, [MeshData("bunny", arms, bases, cl, oracle=oracle_all[ids_ref],
                                                      same_answer=same, cluster_kind=kind,
                                                      recorded={"global_best": gbest_name})]))
    return idea


def _headroom04_loader(reg: Registry, root: Path) -> IdeaData:
    base = root / reg.folder / "full"
    idea = _idea_shell(reg, base)
    idea.precheck, idea.precheck_stat = True, "mean"
    rows = read_views_csv(base / "02_ordering_residual" / "oracle_views.csv")
    ids = sorted(rows)
    sah = np.array([rows[v]["sah"] for v in ids]); opt = np.array([rows[v]["opt"] for v in ids])
    idea.notes.append("idea 04 containment puzzle (backlog 10a) is NOT resolved here: the axis family's per-view "
                      "oracle is not in this folder")
    idea.groups.append(GroupData("all", [MeshData("bunny", {NO_SEED: opt}, {NO_SEED: sah}, np.arange(len(ids)),
                                                  cluster_kind="view (no pose file in idea 04's output)")]))
    return idea


def _seed_evidence_21(v1: Mapping[str, Any]) -> List[Dict[str, Any]]:
    km = v1.get("key_metrics", {})
    inter = [km[k] for k in sorted(km) if k.startswith("interleaved_eta_pooled_seed")]
    cap = [km[k] for k in sorted(km) if k.startswith("cap_holdout_eta_pooled_seed")]
    if not inter or not cap:
        return []
    return [{"name": "interleaved eta (per seed, >= 0.85)", "value": float(min(inter)), "threshold": 0.85, "op": ">=",
             "seed_values": [float(x) for x in inter]},
            {"name": "cap_holdout eta (per seed, > 0.514)", "value": float(min(cap)), "threshold": 0.514, "op": ">",
             "seed_values": [float(x) for x in cap]}]


SEEDS3 = ("1337", "7", "42")
MESH3 = ["bunny", "dragon_res4", "dragon_res3"]
MESH9 = ["high_depth_complexity", "elongated_diagonal", "ellipsoid_cluster", "curved_torus", "suzane_lvl_1",
         "bunny", "dragon_res4", "dragon_res3", "crytek_sponza"]

REGISTRY: Dict[str, Registry] = {r.idea: r for r in [
    Registry("66", "66_classifier_bucket_table", "the classifier bucket table beats SAH on unseen directions",
             "SAH", groups={"cap_holdout": MESH3}, seeds=SEEDS3,
             arm="06_score/{mesh}_cap_holdout_seed{seed}_table_views.csv", poses="02_prepare/idea51_poses.csv",
             alt_baselines={"constant cell": "06_score/{mesh}_cap_holdout_constant_views.csv"}),
    Registry("67", "67_model_tree_bucket_table", "the merged model-tree table beats SAH on held-out views",
             "SAH", groups={"heldout": MESH3}, seeds=SEEDS3,
             arm="07_score/{mesh}_seed{seed}_merged_views.csv", poses="02_poses/{mesh}_poses.csv"),
    Registry("69", "69_classifier_onion_cache", "the merged onion cache beats SAH on unseen directions",
             "SAH", groups={"cap_holdout": MESH3}, seeds=SEEDS3,
             arm="06_score/{mesh}_cap_holdout_seed{seed}_merged_views.csv", poses="02_prepare/idea51_poses.csv",
             alt_baselines={"constant cell": "06_score/{mesh}_cap_holdout_constant_views.csv"}),
    Registry("56", "56_classifier_vs_sah", "the classifier beats SAH on unseen directions", "SAH",
             groups={"cap_holdout": ["bunny"]}, seeds=SEEDS3,
             arm="05_score/cap_holdout_seed{seed}_classifier_views.csv", poses="02_prepare/idea51_poses.csv",
             alt_baselines={"constant plane": "05_score/cap_holdout_constant_views.csv"},
             timed_followup="idea 58 (timed follow-up, as recorded by the owner): wall / SAH 0.9943-1.0046, CI upper "
                            "1.006-1.011; 1.024-1.034 with ~16 us inference charged"),
    Registry("74", "74_averaged_soft_classifier", "the averaged soft classifier beats default SAH on unseen directions",
             "default SAH", groups={"cap_holdout": MESH9}, seeds=SEEDS3,
             arm="04_score/{mesh}_seed{seed}_gated_views.csv", poses="02_measure/{mesh}/poses.csv"),
    Registry("43", "43_recursive_node_wise_rollback", "learned rollback beats no rollback at depth 3", "no-rollback arm",
             threshold=0.99, op="<=", groups={"heldout": ["bunny"]}, seeds=SEEDS3,
             arm="07_score_arms/seed{seed}_learned_views.csv", baseline_arm="07_score_arms/seed{seed}_no_rollback_views.csv"),
    Registry("47", "47_hybrid_global_local_split", "H1 (fixed root + node-wise) is no worse than H0 (fully node-wise)",
             "H0 arm", op="<=", groups={"heldout": ["bunny"]}, seeds=SEEDS3,
             arm="08_score_arms/seed{seed}_H1_views.csv", baseline_arm="08_score_arms/seed{seed}_H0_views.csv"),
    Registry("61", "61_hybrid_root_confirm", "H1 (fixed root + node-wise) is no worse than H0 (fully node-wise)",
             "H0 arm", op="<=", groups={"heldout": ["bunny"]}, seeds=SEEDS3,
             arm="08_score_arms/seed{seed}_H1_views.csv", baseline_arm="08_score_arms/seed{seed}_H0_views.csv"),
    Registry("76", "76_fair_knn_lookup", "the fair k-NN lookup beats default SAH on unseen directions", "default SAH",
             kind="npz76", groups={"cap_holdout": MESH9}),
    Registry("102", "102_occlusion_node_lod", "the network's level per node draws faster than the distance rule",
             "distance-only level rule", kind="draw102", seeds=("1337", "2024", "7"),
             groups={t: [f"{t}_{i}" for i in (1, 2, 3)] for t in ("T100k", "T250k", "T500k")}),
    Registry("46", "46_per_view_selection_regret_loss", "the regret-trained selector beats the one global-best structure",
             "global-best structure", threshold=0.985, op="<=", kind="struct46", seeds=SEEDS3,
             groups={"interleaved": ["bunny"], "cap_holdout": ["bunny"]}, poses="01_poses/poses.csv"),
    Registry("65", "65_structure_bucket_table", "the structure bucket table beats the best single structure",
             "best single structure", threshold=0.97, op="<=", kind="none",
             reason="the table's per-view picks are not recorded (scores.json keeps pick counts only); "
                    "per-structure costs exist in structures.nospstruct but the table would have to be re-fitted"),
    Registry("21", "21_axis_split_model1_hdc_3bands_8seeds", "Model 1 clears eta on every seed", "nosp_eval eta",
             threshold=0.85, op=">=", kind="none",
             reason="per-view costs are not recorded (predictions only; the dataset is a binary cache outside the "
                    "output folder); per-seed etas from verdict.json are used for the bucket"),
    Registry("73", "73_direction_distance_table", "the direction-distance table beats default SAH", "default SAH",
             kind="none", reason="only aggregate scores.json is recorded (no per-view costs); no seeds: deterministic"),
    Registry("04", "04_free_oriented_split_family", "free-oriented headroom >= 1 % over SAH (G1: mean of per-view)",
             "SAH", threshold=0.99, op="<=", kind="headroom04", precheck=True, precheck_stat="mean"),
    Registry("41", "41_recursive_node_wise_with_memory", "M2 beats M0 at depth 3 (pre-check: the M3 bound must reach 0.99)",
             "M0 arm", threshold=0.99, op="<=", groups={"heldout": ["bunny"]}, seeds=SEEDS3,
             arm="04_score_bound/M3_seed{seed}_views.csv", baseline_arm="04_score_bound/M0_seed{seed}_views.csv",
             precheck=True),
]}

LOADERS: Dict[str, Callable[[Registry, Path], IdeaData]] = {
    "views_csv": _views_csv_loader, "npz76": _npz76_loader, "draw102": _draw102_loader,
    "struct46": _struct46_loader, "headroom04": _headroom04_loader}


def load_idea(idea_id: str, output_root: Path) -> IdeaData:
    """Never invents: unknown idea, missing data or inconsistent files give a non-"ok" status."""
    reg = REGISTRY.get(idea_id)
    if reg is None:
        return IdeaData(idea_id, "?", "?", "?", status="no per-direction data: idea not in the registry")
    base = output_root / reg.folder / "full"
    if reg.kind == "none":
        idea = _idea_shell(reg, base)
        idea.status = f"no per-direction data: {reg.reason}"
        if reg.idea == "21":
            idea.seed_evidence = _seed_evidence_21(idea.v1)
        return idea
    try:
        return LOADERS[reg.kind](reg, output_root)
    except (LoaderError, FileNotFoundError, KeyError, ValueError) as e:
        idea = _idea_shell(reg, base)
        idea.status = f"unreadable: {type(e).__name__}: {e}"
        return idea


def expected_files(idea_id: str, output_root: Path) -> Dict[str, bool]:
    """Dry run: which recorded files the loader would read exist (no file is opened)."""
    reg = REGISTRY.get(idea_id)
    if reg is None or reg.kind == "none":
        return {}
    base = output_root / reg.folder / "full"
    paths: List[Path] = [base / "verdict.json"]
    for g, meshes in reg.groups.items():
        for m in meshes:
            for s in (reg.seeds or [NO_SEED]):
                if reg.kind == "views_csv":
                    paths.append(base / reg.arm.format(mesh=m, group=g, seed=s))
                    if reg.baseline_arm:
                        paths.append(base / reg.baseline_arm.format(mesh=m, group=g, seed=s))
                elif reg.kind == "struct46":
                    paths.append(base / "05_score" / f"{g}_seed{s}_regret.csv")
            for pat in reg.alt_baselines.values():
                paths.append(base / pat.format(mesh=m, group=g, seed=NO_SEED))
            if reg.kind == "npz76":
                paths.append(base / "02_score" / m / "arrays.npz")
            if reg.kind == "draw102":
                paths.append(base / "08_draw" / m / "run_draw.csv")
            if reg.poses:
                paths.append(base / reg.poses.format(mesh=m))
    if reg.kind == "struct46":
        paths.append(base / "02_select" / "structures.nospstruct")
    if reg.kind == "headroom04":
        paths.append(base / "02_ordering_residual" / "oracle_views.csv")
    return {str(p.relative_to(output_root)): p.exists() for p in dict.fromkeys(paths)}


def collect_aa_half_widths(output_root: Path) -> List[Tuple[str, str, float]]:
    """Recorded A/A (tie) CI half-widths from every idea's verdict key_metrics (data the gate does not decide on)."""
    out = []
    for vf in sorted(output_root.glob("*/full/verdict.json")):
        try:
            km = json.loads(vf.read_text(encoding="utf-8")).get("key_metrics", {}) or {}
        except (OSError, ValueError):
            continue
        for k, v in km.items():
            if re.search(r"aa.*half_width", k) and isinstance(v, (int, float)):
                out.append((vf.parent.parent.name, k, float(v)))
    return out


# ---------------------------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------------------------
def _f(x: Any, nd: int = 5) -> str:
    if x is None:
        return "-"
    if isinstance(x, bool):
        return "yes" if x else "no"
    if isinstance(x, float):
        return f"{x:.{nd}f}"
    return str(x)


def render_report(results: Sequence[Mapping[str, Any]], summary: Mapping[str, Any], header: Mapping[str, Any]) -> str:
    L = [f"# Gate v2 back-test report", "",
         f"Pre-registered {PREREG_DATE} (tools/gate_v2/preregistration.md); commit {header.get('commit')}; "
         f"resamples {RESAMPLES}, seed {BOOT_SEED}. Old v1 verdicts are printed beside every v2 result.", "",
         "## Summary", "",
         "| idea | v1 (recorded) | P margin guard | P strict guard | P alt margin | C (Holm) | bucket | flags | data |",
         "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        fl = []
        pf = r.get("proxy_flags") or {}
        if pf.get("v1_proxy_only_pass"):
            fl.append("v1 proxy-only PASS")
        if pf.get("v2_proxy_only_pass"):
            fl.append("v2 proxy-only PASS")
        if r["idea"] in SHAPED_RULES:
            fl.append("shaped the rules")
        L.append(f"| {r['idea']} | {r['v1'].get('verdict')} | {r.get('outcome_p')} | {r.get('outcome_p_strict')} | "
                 f"{r.get('outcome_p_alt_margin', '-')} | {r.get('outcome_c')} | {r['bucket']['bucket']} | "
                 f"{', '.join(fl) or '-'} | {r['status']} |")
    L += ["", "## Decision (rules h, m)", ""]
    for k in ("moves_p", "moves_c"):
        m = summary[k]
        L.append(f"- {k}: rescues {m['rescues']}, demotions {m['demotions']} (independent of the rules: "
                 f"{m['independent_demotions']}), to DEGENERATE {m['to_degenerate']}, to UNRESOLVABLE "
                 f"{m['to_unresolvable']}: **{m['sidedness']}**")
    for c in summary["controls_p"]:
        L.append(f"- control {c['target']} ({c['why']}): got {c['got']}, allowed {c['allowed']}: {'holds' if c['holds'] else 'BROKEN'}")
    d = summary["decision"]
    L.append(f"- **candidate P accepted: {d['candidate_p_accepted']}; chosen gate: {d['chosen_gate']}**"
             + (f" ({'; '.join(d['reasons'])})" if d["reasons"] else ""))
    L += ["", "## Loss-guard calibration (item 68, expected, not tuned to)", ""]
    for c in summary["calibration"]:
        L.append(f"- {c['idea']} {c['mesh']}: recorded {c['recorded_ratio']}, v2 point {_f(c.get('point'))}, "
                 f"CI lower {_f(c.get('ci_lower'))}, margin trips {_f(c.get('margin_trips'))}, expected "
                 f"{c['expect_margin_guard_trips']}, on boundary {_f(c.get('on_boundary'))}: **{c['status']}**")
    L.append("- The 1.002 margin was chosen AFTER seeing ideas 76 / 74 / 69: it is not independent evidence.")
    am = summary.get("aa_margin")
    L.append(f"- Principled margin candidate (median recorded A/A or tie CI half-width, {summary.get('aa_count', 0)} values): "
             f"{_f(am, 6)}; verdicts that change with 1 + that value in place of 1.002: {summary.get('alt_margin_changes')}")
    for r in results:
        L += ["", f"## Idea {r['idea']} ({r['folder']})", "",
              f"- claim: {r['claim']}; baseline: {r['baseline']}",
              f"- v1 gate (recorded): {r['v1'].get('gate')}",
              f"- v1 verdict (recorded): {r['v1'].get('verdict')}: {r['v1'].get('detail')}",
              f"- data: {r['status']}"]
        for n in r.get("notes", []):
            L.append(f"- note: {n}")
        L += ["", "### headroom (ceiling vs baseline, rule p)", ""]
        for h in r.get("headroom_section", []):
            if not h["recorded"]:
                L.append(f"- {h['group']}/{h['mesh']}: ceiling not recorded")
                continue
            seeds = (", ".join(f"{k} {v:.5f}" for k, v in h["seed_ratios"].items()) + f"; best seed {h['best_seed']} "
                     f"{h['best_seed_ratio']:.5f}") if h["has_seeds"] else "no seeds"
            L.append(f"- {h['group']}/{h['mesh']}: ceiling / baseline pooled {h['pooled_ratio']:.5f} (CI {h['ci_lower']:.5f}-"
                     f"{h['ci_upper']:.5f}, room {h['pooled_room_pct']:.3f} %), mean of per-view {h['mean_ratio']:.5f} "
                     f"(room {h['mean_room_pct']:.3f} %); seeds: {seeds}")
        for g in r.get("groups", []):
            p, c = g["gate_p"], g["gate_c"]
            L += ["", f"### group {g['group']}: P {g['outcome_p']} (strict {g['outcome_p_strict']}), C {g['outcome_c']}", "",
                  f"- measure {g['measure']}; guard margin applied: {g['margin_applied']}; baseline used: "
                  f"{g['baseline_used']}; selection / inference charged: {_f(g['charged'])}"
                  + (f" (charged ratio < 1: {_f(g['charged_ok'])})" if g['charged'] else "")
                  + (f"; CI half-width {g['power_half_width']:.5f} exceeds the gain: UNRESOLVABLE" if g['power_unresolvable'] else ""),
                  *([f"- beside: {json.dumps(g['beside'])[:600]}"] if g['beside'] else []), "",
                  "| mesh | pooled ratio | CI lower | CI upper | per-view mean | seeds | worst seed | seed median | consistent (n) | "
                  "oracle | headroom | captured | same answer | nodes | guard strict | guard margin | on boundary | degenerate | clusters |",
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for s in g["stats"]:
                gd = p["guards"][s.mesh]
                seeds = ", ".join(f"{k} {v:.5f}" for k, v in s.seed_points.items()) if s.has_seeds else \
                    "no seeds: CI covers direction sampling only"
                L.append(f"| {s.mesh} | {_f(s.point)} | {_f(s.ci_lower, 6)} | {_f(s.ci_upper, 6)} | {_f(s.perview_point)} | {seeds} | "
                         f"{(s.worst_seed + ' ' + _f(s.worst_point)) if s.has_seeds else '-'} | {_f(s.seed_median)} | "
                         f"{_f(s.seeds_consistent)} {s.seeds_side or ''} | {_f(s.oracle_ratio)} | {_f(s.headroom)} | "
                         f"{_f(s.gain_captured, 3)} | {_f(s.same_answer_share, 4)} | {_f(s.nodes_visited, 3)} | "
                         f"{_f(gd['strict_trips'])} | {_f(gd['margin_trips'])} | {_f(gd['on_boundary'])} | "
                         f"{'; '.join(g['degenerate_flags'][s.mesh]) or '-'} | {s.n_clusters} {s.cluster_kind} |")
                if s.recorded:
                    rec = {k: v for k, v in s.recorded.items() if not k.startswith("_")}
                    L.append(f"| | recorded: {json.dumps(rec)[:300]} |||||||||||||||||| |")
            L.append("")
            for name, v in p["variants"].items():
                L.append(f"- P variant {name}: point {_f(v['point'])}, CI {_f(v['ci_lower'])}-{_f(v['ci_upper'])}, "
                         f"share of resamples < 1 {v['share_below_1']:.4f}, pass (margin guard) {_f(v['pass_margin_guard'])}, "
                         f"pass (strict guard) {_f(v['pass_strict_guard'])}")
            L.append(f"- fragile to weighting: {_f(p['fragile_weighting'])}; fragile to statistic: {_f(p['fragile_statistic'])}")
            if p["loo"]:
                L.append(f"- leave-one-mesh-out (k): pass holds for every drop: {_f(p['loo']['pass_every_drop'])}; " +
                         "; ".join(f"drop {d['dropped']}: {d['point']:.5f} (CI upper {d['ci_upper']:.5f}) {'PASS' if d['pass'] else 'FAIL'}"
                                   for d in p["loo"]["drops"]))
            L.append("- gate C: " + "; ".join(f"{m}: p {v['p']:.5f}, Holm {v['p_holm']:.5f}, {'reject' if v['reject_holm'] else 'keep'} H0"
                                             for m, v in c["per_mesh"].items())
                     + f"; uncorrected pass {_f(c['pass_uncorrected'])}")
        pf = r.get("proxy_flags") or {}
        if pf:
            L.append(f"- proxy rule (r): v1 proxy-only PASS {_f(pf.get('v1_proxy_only_pass'))}, v2 proxy-only PASS "
                     f"{_f(pf.get('v2_proxy_only_pass'))}, smallest gain {_f(pf.get('smallest_group_gain_pct'), 3)} %"
                     + (f"; timed follow-up: {pf['timed_followup']}" if pf.get("timed_followup") else ""))
        if r["idea"] in SHAPED_RULES:
            L.append(f"- shaped the rules (t): {SHAPED_RULES[r['idea']]}; its demotion does not count as independent")
        b = r["bucket"]
        L += ["", f"- **bucket: {b['bucket']}** ({b['reason']})"]
        for e in b["evidence"]:
            L.append(f"  - {e['unit']}: {e['label']} ({e['reason']}); value {_f(e['value'])} {e['op']} {e['threshold']}, "
                     f"CI {_f(e['ci_lower'])}-{_f(e['ci_upper'])}, seeds {[round(x, 5) for x in e['seed_values']]}, "
                     f"oracle {_f(e['oracle_ratio'])}, same {_f(e['same_answer_share'], 4)}, nodes {_f(e['nodes_visited'], 3)}")
    return "\n".join(L) + "\n"


def summarize_run(results: Sequence[Mapping[str, Any]], aa_values: Sequence[float]) -> Dict[str, Any]:
    scored = [r for r in results if r["status"] == "ok" and r["v1"].get("verdict") in ("PASS", "FAIL")]
    rows = [{"idea": r["idea"], "v1": r["v1"]["verdict"], "p": r["outcome_p"], "c": r["outcome_c"]} for r in scored]
    outcomes_p: Dict[str, str] = {}
    outcomes_c: Dict[str, str] = {}
    calib_obs: Dict[Tuple[str, str], Dict[str, Any]] = {}
    alt_changes = []
    for r in results:
        if r["status"] == "stopped at pre-check":
            outcomes_p[r["idea"]] = outcomes_c[r["idea"]] = PRECHECK
            continue
        if r["status"] != "ok":
            continue
        outcomes_p[r["idea"]] = r["outcome_p"]; outcomes_c[r["idea"]] = r["outcome_c"]
        for g in r["groups"]:
            outcomes_p[f"{r['idea']}/{g['group']}"] = g["outcome_p"]
            outcomes_c[f"{r['idea']}/{g['group']}"] = g["outcome_c"]
            for s in g["stats"]:
                calib_obs[(r["idea"], s.mesh)] = {**g["gate_p"]["guards"][s.mesh], "point": s.point, "ci_lower": s.ci_lower}
        if "outcome_p_alt_margin" in r and r["outcome_p_alt_margin"] != r["outcome_p"]:
            alt_changes.append(f"{r['idea']}: {r['outcome_p']} -> {r['outcome_p_alt_margin']}")
    moves_p = count_moves(rows, "p")
    controls_p = check_controls(outcomes_p)
    return {"moves_p": moves_p, "moves_c": count_moves(rows, "c"), "controls_p": controls_p,
            "controls_c": check_controls(outcomes_c), "decision": decide_candidate(controls_p, moves_p),
            "calibration": check_calibration(calib_obs), "aa_margin": aa_margin(aa_values), "aa_count": len(aa_values),
            "alt_margin_changes": alt_changes or "none"}


# ---------------------------------------------------------------------------------------------
# CLI (commit-first rule)
# ---------------------------------------------------------------------------------------------
def git_state(repo: Path) -> Tuple[Optional[str], str]:
    """(HEAD commit, porcelain status of tools/gate_v2). Only called on a real run."""
    head = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True)
    st = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", "tools/gate_v2"], capture_output=True, text=True)
    return (head.stdout.strip() or None), st.stdout.strip()


def main(argv: Optional[Sequence[str]] = None, git: Callable[[Path], Tuple[Optional[str], str]] = git_state) -> int:
    repo = Path(__file__).resolve().parents[2]
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    ap.add_argument("--ideas", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--dry-run", action="store_true", help="list the recorded files the loaders would read; score nothing")
    ap.add_argument("--i-have-committed", action="store_true", help="required to score: the pre-registration is committed")
    ap.add_argument("--output-root", default=str(repo / "playground" / "_output"))
    a = ap.parse_args(argv)
    root = Path(a.output_root)
    if a.dry_run:
        lines = ["# Gate v2 dry run (no cost read, nothing scored)", ""]
        for i in a.ideas:
            reg = REGISTRY.get(i)
            lines.append(f"- {i}: {'not in registry' if reg is None else reg.kind}"
                         + (f" ({reg.reason})" if reg is not None and reg.kind == "none" else ""))
            for p, ok in expected_files(i, root).items():
                lines.append(f"  - {'ok' if ok else 'MISSING'} {p}")
        Path(a.out).write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 0
    if not a.i_have_committed:
        print("REFUSED: commit tools/gate_v2 first (pre-registration), then pass --i-have-committed.", file=sys.stderr)
        return 2
    head, dirty = git(repo)
    if head is None or dirty:
        print(f"REFUSED: tools/gate_v2 is not committed cleanly (HEAD {head}, status: {dirty or 'n/a'}).", file=sys.stderr)
        return 3
    aa = collect_aa_half_widths(root)
    margin = aa_margin([v for _, _, v in aa])
    results = []
    for i in a.ideas:
        idea = load_idea(i, root)
        r = score_idea(idea, alt_margin=margin)
        results.append(r)
    summary = summarize_run(results, [v for _, _, v in aa])
    summary["aa_sources"] = aa
    text = render_report(results, summary, {"commit": head})
    Path(a.out).write_text(text, encoding="utf-8")

    def _plain(x: Any) -> Any:
        if isinstance(x, MeshStats):
            return _plain(x.summary())
        if isinstance(x, dict):
            return {str(k): _plain(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [_plain(v) for v in x]
        if isinstance(x, np.ndarray):
            return None
        if isinstance(x, (np.floating, np.integer, np.bool_)):
            return x.item()
        return x
    Path(a.out).with_suffix(".json").write_text(json.dumps(_plain({"results": results, "summary": summary,
                                                                     "commit": head}), indent=1), encoding="utf-8")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
