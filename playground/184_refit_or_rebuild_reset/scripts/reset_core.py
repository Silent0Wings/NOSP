"""
Idea 184 (refit or rebuild with features that reset on rebuild; retry of loser 118): pure helpers. Numbers in, numbers out;
numpy only, no binary, no GPU. The gate sentence and its GateSpec, the feature reference, the flat weights file and its
numpy reference network, the one tau chooser shared by the growth arm and the learned arms, the guards, the unearned mark,
the time breakdown arithmetic and the bootstrap split of the training rows. The tree and the motion paths are idea 118's
(loaded by path in run_flow.py); nothing here draws random numbers except split_fit_rows.
Plan: .ignore/implementation/plan_184_refit_or_rebuild_reset.md (owner's choice: gate A, strict, two references).

    GATE, DECLARED, GATE_SPEC        the gate sentence (plan section 7, option A), its tag and its GateSpec
    FEATURES                         the seven features in the tool's order (plan section 4)
    growth_reference                 the growth rule's reference update after a rebuild (plan section 3, reference reset)
    write_flat, read_flat            the flat weights file: int32 (7, 8, 1), then float32 w1, b1, w2, b2
    mlp_forward                      the numpy reference of the tool's MLP (hand-checkable)
    tau_grid                         the learned tau grid: quantiles of the calibration scores (same rule for each seed)
    choose_tau                       THE tau chooser: fastest measured tau whose SAH sum is at most the baseline's; None if none
    network_guard, baseline_guard    the degenerate guards (plan section 8)
    unearned_pass                    ablations at least as fast with SAH no worse (tagged, verdict unchanged)
    phase_shares                     the share arithmetic of the time breakdown (owner's addition, 2026-11-25)
    within_tolerance                 the 5 % check of the phase timers against the gated time
    split_fit_rows                   the training rows of each seed's network, and its held rows (same size for every seed)
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

import sys
from pathlib import Path

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 16 held-out deterministic "
        "moving-object paths per mesh (32 frames each: paths 16 to 31 of split_motion_paths; the 12 training paths and the 4 "
        "calibration paths are excluded), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled "
        "sum over paths (each path's frames timed as one block, K runs per block) of the single-thread time of the learned "
        "refit-or-rebuild update (refit every box, score each candidate node of the top five levels with a small network read "
        "from its live tree, rebuild the subtrees of the top-most candidates whose score is above the calibrated tau, and reset "
        "the features of every rebuilt candidate) divided by the same pooled sum of the growth rule (no network: a candidate is "
        "a rebuild root when its box area has grown past its calibrated factor times its area at its last rebuild) is below 1, "
        "and the upper end of its 95 % bootstrap CI over whole motion paths (10000 resamples, seed 20261109), resampled jointly "
        "across the tier's meshes, is below 1; the same CI upper end of the learned update divided by the engine rule (refit "
        "every frame, rebuild the whole tree when its SAH sum has grown past 1.2 times its value after the last rebuild) is "
        "below 1; and the median over the tier's meshes of the learned update's pooled SAH sum over paths and frames, divided by "
        "the growth rule's, and divided by the engine rule's, is at most 1. All timed by idea 184's tool "
        "(build-variants/x184) on the CPU. Per tier, the pooled A/A controls (baseline_b against baseline, growth_b against "
        "growth) must each have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if not, if a tier has fewer than "
        "3 meshes, or if the GPU named by nvidia-smi is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. The "
        "network must decide: on any mesh and seed where the learned arm never rebuilds, rebuilds the whole tree on every frame, "
        "gives the same score to every candidate on every frame, or matches the growth rule's rebuilds and SAH sum on every frame, "
        "or where the growth or engine rule never rebuilds, the verdict is INCOMPLETE, recorded BLOCKED (degenerate). The tau of "
        "each arm is chosen on the 4 calibration paths only, by choose_tau. The always-refit, interval and always-rebuild ablations "
        "and the oracle are reported only.")
DECLARED = ("RETRY of loser 118 (plan_184 section 1 to 3), gate A, strict, two references (owner's choice 2026-11-25); the "
            "learned arm is not claimed to win unless the verdict says so")

FEATURES = ("log(1 + triangles under the node / mean triangles per group)", "depth / max depth",
            "log area growth since the last rebuild", "centre move since the previous frame / diagonal at the last rebuild",
            "log(1 + frames since the last rebuild)", "log area growth since the previous frame",
            "the parent candidate's area growth since the last rebuild (0 at the root)")
N_IN, N_HIDDEN = 7, 8
FLAT_HEADER = (N_IN, N_HIDDEN, 1)
MAX_ROOT_DEPTH = 4
TOLERANCE = 0.05  # the phase timers within 5 % of the gated time; the named phases within 5 % of the total

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_growth", "<", 1.0), Criterion("ci_upper_vs_growth", "<", 1.0),
              Criterion("ci_upper_vs_baseline", "<", 1.0), Criterion("median_quality_vs_growth", "<=", 1.0),
              Criterion("median_quality_vs_baseline", "<=", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=3,
    model_scored=True,
    baseline="the growth rule (no network; tau chosen on the calibration paths) and the engine rule (refit each frame, rebuild "
             "the whole tree past 1.2 times the SAH sum), timed in the same rounds on the same motion paths",
    notes="one row per size tier: the worst-seed pooled time ratio against the growth rule (median and CI upper end) and "
          "against the engine rule (CI upper end); the worst-seed SAH-sum ratios (median over the tier's meshes) against both; "
          "the pooled A/A controls and the guards are read before any verdict; ablations are reported, never gated")


# -- the feature reset (plan section 3) ----------------------------------------------------------------------------------

def growth_reference(ref_area: Sequence[float], ref_frame: Sequence[float], area_now: Sequence[float], covered: Sequence[bool],
                     frame: int) -> Tuple[np.ndarray, np.ndarray]:
    """The reference reset after a rebuild, as the tool does it: a covered candidate (its root or under a chosen root) takes its
    area now and this frame number; every other candidate keeps its reference. Returns (ref_area, ref_frame) as new arrays.
    ValueError when the lengths differ. Stated as a pure function so the 118 bug (a reference fixed at frame 0) is testable."""
    ra = np.asarray(ref_area, np.float64).copy()
    rf = np.asarray(ref_frame, np.float64).copy()
    now = np.asarray(area_now, np.float64)
    cov = np.asarray(covered, bool)
    if not (ra.shape == rf.shape == now.shape == cov.shape):
        raise ValueError("references, areas and covered flags must cover the same candidates")
    ra[cov] = now[cov]
    rf[cov] = float(frame)
    return ra, rf


def feature_growth(area_now: Sequence[float], ref_area: Sequence[float]) -> np.ndarray:
    """Feature x2: log((area now + 1e-6) / (reference area + 1e-6))."""
    a = np.asarray(area_now, np.float64)
    r = np.asarray(ref_area, np.float64)
    return np.log((a + 1e-6) / (r + 1e-6))


def feature_frames(frame: int, ref_frame: Sequence[float]) -> np.ndarray:
    """Feature x4: log(1 + frames since the candidate's last rebuild)."""
    return np.log1p(float(frame) - np.asarray(ref_frame, np.float64))


# -- the flat weights file and the numpy reference of the tool's network --------------------------------------------------

def write_flat(path: Path, w1: Any, b1: Any, w2: Any, b2: Any) -> Path:
    """The tool's weights file: int32 (7, 8, 1), then float32 w1 (8 x 7, row-major: one row per hidden unit), b1 (8), w2 (8), b2
    (1). ValueError for shapes that are not this network."""
    w1a = np.asarray(w1, np.float64).reshape(-1)
    b1a = np.asarray(b1, np.float64).reshape(-1)
    w2a = np.asarray(w2, np.float64).reshape(-1)
    b2a = np.asarray(b2, np.float64).reshape(-1)
    if w1a.size != N_HIDDEN * N_IN or b1a.size != N_HIDDEN or w2a.size != N_HIDDEN or b2a.size != 1:
        raise ValueError("the network must be 7 inputs, 8 hidden units and 1 output")
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        np.asarray(FLAT_HEADER, "<i4").tofile(f)
        w1a.astype("<f4").tofile(f)
        b1a.astype("<f4").tofile(f)
        w2a.astype("<f4").tofile(f)
        b2a.astype("<f4").tofile(f)
    return path


def read_flat(path: Path) -> Dict[str, np.ndarray]:
    """The weights of write_flat, as float32 arrays: w1 (8, 7), b1 (8,), w2 (8,), b2 (1,). ValueError for a bad header or size."""
    with open(path, "rb") as f:
        head = np.fromfile(f, "<i4", 3)
        data = np.fromfile(f, "<f4")
    if tuple(int(v) for v in head) != FLAT_HEADER:
        raise ValueError(f"{path}: header {tuple(int(v) for v in head)}, expected {FLAT_HEADER}")
    want = N_HIDDEN * N_IN + N_HIDDEN + N_HIDDEN + 1
    if data.size != want:
        raise ValueError(f"{path}: {data.size} values, expected {want}")
    return {"w1": data[:56].reshape(N_HIDDEN, N_IN).copy(), "b1": data[56:64].copy(), "w2": data[64:72].copy(),
            "b2": data[72:73].copy()}


def mlp_forward(net: Mapping[str, Any], x: Any) -> np.ndarray:
    """The numpy reference of the tool's scalar network: score = b2 + sum_j w2_j * relu(b1_j + w1_j . x), for rows x (M, 7).
    Returns (M,) float64. ValueError when x does not have 7 columns."""
    xa = np.asarray(x, np.float64)
    if xa.ndim != 2 or xa.shape[1] != N_IN:
        raise ValueError(f"features must be (M, {N_IN}), got {xa.shape}")
    w1 = np.asarray(net["w1"], np.float64).reshape(N_HIDDEN, N_IN)
    h = np.maximum(xa @ w1.T + np.asarray(net["b1"], np.float64).reshape(-1), 0.0)
    return h @ np.asarray(net["w2"], np.float64).reshape(-1) + float(np.asarray(net["b2"], np.float64).reshape(-1)[0])


# -- the taus ------------------------------------------------------------------------------------------------------------

def tau_grid(scores: Any, quantiles: Sequence[float]) -> List[float]:
    """The learned tau grid of one seed: the given quantiles of its calibration scores (config key tau_quantiles; distinct,
    ascending). Growth uses the grid of the config instead. ValueError for an empty score set or no quantile."""
    s = np.asarray(scores, np.float64).reshape(-1)
    if s.size == 0:
        raise ValueError("no calibration scores")
    if not quantiles or not all(0.0 < float(q) < 1.0 for q in quantiles):
        raise ValueError("the tau quantiles must lie strictly between 0 and 1")
    qs = np.quantile(s, [float(q) for q in quantiles])
    return sorted({float(v) for v in qs})


def choose_tau(grid: Sequence[float], time_ratio: Sequence[float], sah_ratio: Sequence[float]) -> Optional[int]:
    """THE tau chooser, used by the growth arm and by every learned arm alike. Among the grid values whose measured SAH sum on the
    calibration paths is at most the baseline's (sah_ratio <= 1), the one with the lowest measured time ratio (the smaller tau on
    a tie). Returns its index, or None when no value qualifies (the flow then ends INCOMPLETE). ValueError for mismatched lengths."""
    g = list(grid)
    t = np.asarray(time_ratio, np.float64).reshape(-1)
    q = np.asarray(sah_ratio, np.float64).reshape(-1)
    if not (len(g) == t.size == q.size) or not g:
        raise ValueError("grid, time ratios and SAH ratios must cover the same non-empty set")
    best: Optional[int] = None
    for i in range(len(g)):
        if not (np.isfinite(t[i]) and np.isfinite(q[i])) or q[i] > 1.0:
            continue
        if best is None or t[i] < t[best] or (t[i] == t[best] and g[i] < g[best]):
            best = i
    return best


# -- guards (plan section 8) ---------------------------------------------------------------------------------------------

def network_guard(learned: Mapping[str, Any], growth: Mapping[str, Any], nodes: int) -> List[str]:
    """Why the learned arm of one mesh and seed made no decision (empty when it did). Arrays over (paths, frames) flattened:
    rebuilt_roots, rebuilt_nodes, sah_sum, score_min, score_max; `growth` holds rebuilt_nodes and sah_sum of the growth rule on
    the same rows; nodes is the tree's node count."""
    reasons: List[str] = []
    roots = np.asarray(learned["rebuilt_roots"], np.int64).reshape(-1)
    nodes_r = np.asarray(learned["rebuilt_nodes"], np.int64).reshape(-1)
    if int(roots.sum()) == 0:
        reasons.append("the learned arm never rebuilds")
    if nodes_r.size and bool((nodes_r == int(nodes)).all()):
        reasons.append("the learned arm rebuilds the whole tree on every frame")
    lo = np.asarray(learned["score_min"], np.float64).reshape(-1)
    hi = np.asarray(learned["score_max"], np.float64).reshape(-1)
    if lo.size and bool((hi == lo).all()):
        reasons.append("the learned arm gives the same score to every candidate on every frame")
    same_nodes = np.array_equal(nodes_r, np.asarray(growth["rebuilt_nodes"], np.int64).reshape(-1))
    same_sah = bool(np.allclose(np.asarray(learned["sah_sum"], np.float64).reshape(-1),
                                np.asarray(growth["sah_sum"], np.float64).reshape(-1), rtol=1e-9, atol=0.0))
    if same_nodes and same_sah and nodes_r.size:
        reasons.append("the learned arm is identical to the growth rule (same rebuilds and SAH sum on every frame)")
    return reasons


def reference_guard(roots: Any, name: str) -> List[str]:
    """Why a reference arm did not act on one mesh (empty when it did): it never rebuilt on the held-out frames."""
    r = np.asarray(roots, np.int64).reshape(-1)
    if r.size and int(r.sum()) == 0:
        return [f"{name} never rebuilds on the held-out frames, so the comparison measures two refits"]
    return []


def unearned_pass(learned_time: float, learned_quality: float, ablations: Mapping[str, Mapping[str, float]]) -> List[str]:
    """Ablations at least as fast as the learned arm (time ratio at most its) with an SAH-sum ratio at most its. NaN never
    qualifies. A PASS with one of these is tagged unearned; the verdict is unchanged."""
    out: List[str] = []
    for name, v in ablations.items():
        t, q = float(v["time"]), float(v["quality"])
        if np.isfinite(t) and np.isfinite(q) and t <= float(learned_time) and q <= float(learned_quality):
            out.append(name)
    return out


# -- the time breakdown (owner's addition) --------------------------------------------------------------------------------

def phase_shares(phase_ns: Mapping[str, float], total_ns: float) -> Dict[str, float]:
    """The share of each named phase in the arm's total, and the share of the rest (total minus the named phases). A share is a
    fraction of total_ns. ValueError when total_ns is not positive, a phase is negative, or the named phases exceed the total by
    more than 5 % (the timers do not add up)."""
    total = float(total_ns)
    if not total > 0.0:
        raise ValueError("the total time must be positive")
    named = {k: float(v) for k, v in phase_ns.items()}
    if any(v < 0.0 for v in named.values()):
        raise ValueError("a phase time is negative")
    s = sum(named.values())
    if s > total * (1.0 + TOLERANCE):
        raise ValueError(f"the named phases ({s:.0f} ns) exceed the total ({total:.0f} ns) by more than 5 %")
    shares = {k: v / total for k, v in named.items()}
    shares["rest"] = max(total - s, 0.0) / total
    return shares


def within_tolerance(value: float, reference: float) -> bool:
    """True when value is within 5 % of reference (both positive)."""
    if not (reference > 0.0 and value > 0.0):
        return False
    return abs(value - reference) <= TOLERANCE * reference


# -- the training rows (plan section 4) -----------------------------------------------------------------------------------

def split_fit_rows(n_rows: int, seeds: Sequence[int], held_fraction: float = 0.2) -> Tuple[np.ndarray, np.ndarray]:
    """For each seed, a held-out set of rows (held_fraction of n_rows, the same size for every seed) and the fit rows (the rest).
    Returns (fit_rows (S, n_fit), held_rows (S, n_held)) as int64 indexes. ValueError when a split would be empty."""
    n_held = max(1, int(round(held_fraction * n_rows)))
    n_fit = n_rows - n_held
    if n_fit < 1:
        raise ValueError("no fit rows left")
    fit, held = [], []
    for s in seeds:
        rng = np.random.default_rng(int(s))
        order = rng.permutation(n_rows)
        held.append(np.sort(order[:n_held]))
        fit.append(np.sort(order[n_held:]))
    return np.asarray(fit, np.int64), np.asarray(held, np.int64)
