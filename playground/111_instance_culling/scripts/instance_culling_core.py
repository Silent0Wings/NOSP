"""
Idea 111 (per-instance culling of many copies of one mesh, extends idea 37): the gate sentence, its note, its GateSpec, the
synthetic instance layout and camera path (split_*), the frustum planes, the sphere test, the threshold band, the per-view
keep rule, the joint bootstrap and the CSV checks. Numbers in, numbers out; numpy only, no import of another idea (only the
engine's gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_instance_culling.md sections 2, 3.

    GATE, DECLARED, GATE_SPEC        the PROPOSED gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_instances, split_views     the synthetic instance layout and the camera path (fixed seed, repo rule 9)
    look_at, perspective             the view and projection matrices (math convention, column vectors)
    frustum_planes                   six planes from the clip matrix, rows r3 +- r0, r3 +- r1, r3 +- r2, normalised
    sphere_visible                   the baseline test: every instance's bounding sphere against the six planes
    choose_band                      tau_lo and tau_hi from calibration probabilities and labels
    keep_split, learned_draw         the per-instance rule of the network arm (draw, drop, or test)
    pooled_ratio, joint_ci           the per-tier statistic and its whole-direction bootstrap CI (draft; see TODO below)
    aa_ok                            the pooled A/A control check
    check_csv                        the header and value checks for PREFIX_instancing.csv
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k) where the meshes apply, on idea 96's 9 merged meshes with the "
        "instance layout of split_instances, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), "
        "taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the GPU plus "
        "CPU time of the draw pass of the per-instance culling network (instances with keep_prob at or above tau_hi drawn "
        "without a test, below tau_lo dropped without a test, the rest tested against the six frustum planes by their "
        "bounding spheres; then one instanced draw of the kept instances) / the same sum for the baseline (a CPU "
        "bounding-sphere test of every instance against the six frustum planes, then the same instanced draw of the "
        "survivors) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), "
        "resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed twice) must have "
        "a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE "
        "if a tier has fewer than 3 meshes or the renderer is not the RTX 3080. Image quality and correctness (instances "
        "wrongly dropped, hole share) are reported only.")
DECLARED = ("PROPOSED 2026-11-13, not yet confirmed by the owner (plan_instance_culling.md section 2); "
            "no run may use this gate before the owner confirms it")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="a CPU bounding-sphere frustum test of every instance, then the same instanced draw of the survivors (the usual "
             "engine technique), timed in the same rounds on the same cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (per-instance culling network: draw, drop or sphere test, then the instanced draw) / (sphere test of "
          "every instance, then the instanced draw), with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (10000, seed 20261109); the tier's pooled A/A control (baseline_b / baseline, the "
          "same statistic) is read before the gate; the tests run per view, the instances drawn, the draw calls and the "
          "hole and wrong-drop shares are reported, never gated")


# -- synthetic scene and camera path (fixed seeds; repo rule 9) ------------------------------------------------------------

def split_instances(seed: int = 20261113, count: int = 1024, extent: float = 40.0) -> Dict[str, np.ndarray]:
    """One mesh drawn `count` times on a ground square of half-width `extent` (metres). Deterministic for a fixed seed:
    centres (count, 3) float32, scale (count,) float32, radius (count,) float32 (bounding sphere of the scaled mesh)."""
    rng = np.random.default_rng(seed)
    centres = np.empty((count, 3), np.float32)
    centres[:, 0] = rng.uniform(-extent, extent, count)
    centres[:, 1] = rng.uniform(0.0, 6.0, count)
    centres[:, 2] = rng.uniform(-extent, extent, count)
    scale = rng.uniform(0.5, 1.5, count).astype(np.float32)
    radius = (0.5 * scale).astype(np.float32)  # the unit mesh has a bounding sphere of radius 0.5 before scaling
    return {"centres": centres, "scale": scale, "radius": radius}


def split_views(seed: int = 20261113, views: int = 64, orbit: float = 60.0) -> Dict[str, np.ndarray]:
    """A deterministic orbit of cameras looking at the origin: eyes (views, 3), targets (views, 3), fovy (views,) in degrees."""
    rng = np.random.default_rng(seed)
    angles = np.linspace(0.0, 2.0 * np.pi, views, endpoint=False) + rng.uniform(0.0, 0.05, views)
    heights = 8.0 + 6.0 * rng.uniform(0.0, 1.0, views)
    eyes = np.stack([orbit * np.cos(angles), heights, orbit * np.sin(angles)], axis=1).astype(np.float32)
    targets = np.zeros((views, 3), np.float32)
    fovy = np.full(views, 45.0, np.float32)
    return {"eyes": eyes, "targets": targets, "fovy": fovy}


# -- matrices and frustum (math convention, column vectors, OpenGL depth range) --------------------------------------------

def look_at(eye: np.ndarray, target: np.ndarray, up: Sequence[float] = (0.0, 1.0, 0.0)) -> np.ndarray:
    """The 4x4 view matrix (math convention): rows are the camera axes, the last column carries the translation."""
    eye = np.asarray(eye, np.float64)
    f = np.asarray(target, np.float64) - eye
    f = f / np.linalg.norm(f)
    s = np.cross(f, np.asarray(up, np.float64))
    s = s / np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def perspective(fovy_deg: float, aspect: float, near: float, far: float) -> np.ndarray:
    """The 4x4 projection matrix (math convention, clip z in -w..w as OpenGL)."""
    t = 1.0 / np.tan(np.radians(fovy_deg) / 2.0)
    m = np.zeros((4, 4))
    m[0, 0] = t / aspect
    m[1, 1] = t
    m[2, 2] = (far + near) / (near - far)
    m[2, 3] = 2.0 * far * near / (near - far)
    m[3, 2] = -1.0
    return m


def frustum_planes(clip: np.ndarray) -> np.ndarray:
    """Six planes (6, 4) from the clip matrix P @ V: rows r3 + r0, r3 - r0, r3 + r1, r3 - r1, r3 + r2, r3 - r2, each
    normalised on its xyz part. A point p is inside a plane when n . p + d >= 0."""
    m = np.asarray(clip, np.float64)
    planes = np.stack([m[3] + m[0], m[3] - m[0], m[3] + m[1], m[3] - m[1], m[3] + m[2], m[3] - m[2]])
    norms = np.linalg.norm(planes[:, :3], axis=1)
    if np.any(norms == 0.0):
        raise ValueError("degenerate frustum plane")
    return planes / norms[:, None]


def sphere_visible(planes: np.ndarray, centres: np.ndarray, radii: np.ndarray) -> np.ndarray:
    """The baseline test: bool (I,) true when the bounding sphere is not wholly outside any plane."""
    d = np.asarray(centres, np.float64) @ planes[:, :3].T + planes[:, 3]  # (I, 6)
    return np.all(d >= -np.asarray(radii, np.float64)[:, None], axis=1)


# -- the threshold band (plan section 3) ------------------------------------------------------------------------------------

def choose_band(probs: np.ndarray, labels: np.ndarray, budget_visible_lo: float = 0.001,
                budget_hidden_hi: float = 0.01) -> Tuple[float, float]:
    """(tau_lo, tau_hi) from one seed's calibration probabilities (poses, I) and visibility labels (poses, I) in {0, 1}.
    tau_lo: at most `budget_visible_lo` of the visible instances have keep_prob below it.
    tau_hi: at most `budget_hidden_hi` of the hidden instances have keep_prob above it.
    Raises ValueError when a class is empty or the band is inverted (tau_lo > tau_hi)."""
    p = np.asarray(probs, np.float64).ravel()
    y = np.asarray(labels).ravel() > 0.5
    if p.shape != y.shape:
        raise ValueError("probs and labels differ in size")
    vis, hid = p[y], p[~y]
    if vis.size == 0 or hid.size == 0:
        raise ValueError("calibration needs both visible and hidden instances")
    tau_lo = float(np.quantile(vis, budget_visible_lo, method="lower"))
    tau_hi = float(np.quantile(hid, 1.0 - budget_hidden_hi, method="higher"))
    if tau_lo > tau_hi:
        raise ValueError(f"band inverted: tau_lo {tau_lo} > tau_hi {tau_hi}")
    return tau_lo, tau_hi


# -- the per-view rule of the network arm (plan section 3) ------------------------------------------------------------------

def keep_split(keep_prob: np.ndarray, tau_lo: float, tau_hi: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(draw_now, drop, test) bool arrays: keep_prob at or above tau_hi is drawn without a test, below tau_lo is dropped
    without a test, the rest are tested. The three are disjoint and cover every instance."""
    p = np.asarray(keep_prob, np.float64)
    draw_now = p >= tau_hi
    drop = p < tau_lo
    test = ~(draw_now | drop)
    return draw_now, drop, test


def learned_draw(keep_prob: np.ndarray, planes: np.ndarray, centres: np.ndarray, radii: np.ndarray,
                 tau_lo: float, tau_hi: float) -> Tuple[np.ndarray, int]:
    """(drawn bool (I,), tests run) for the network arm of one view: draw_now is drawn, drop is not, the tested ones are drawn
    when their sphere passes the frustum test. The tested count is what the CPU pays for."""
    draw_now, _drop, test = keep_split(keep_prob, tau_lo, tau_hi)
    passed = np.zeros(test.shape, bool)
    if np.any(test):
        passed[test] = sphere_visible(planes, np.asarray(centres)[test], np.asarray(radii)[test])
    return draw_now | passed, int(np.count_nonzero(test))


# -- statistics (draft; the joint CI is replaced by idea 93's pooled core once its names are read) -------------------------

def pooled_ratio(learned_sum: float, baseline_sum: float) -> float:
    """Pooled sum of the learned arm over the pooled sum of the baseline, both over the same views."""
    if not (np.isfinite(learned_sum) and np.isfinite(baseline_sum)) or baseline_sum <= 0.0:
        raise ValueError("pooled sums must be finite and the baseline positive")
    return float(learned_sum) / float(baseline_sum)


def joint_ci(learned: Mapping[str, np.ndarray], baseline: Mapping[str, np.ndarray], resamples: int = 10000,
             seed: int = 20261109, alpha: float = 0.05) -> Tuple[float, float, float]:
    """(median over meshes of the pooled ratio, CI lower, CI upper) from resampling whole directions jointly across the
    meshes. learned[mesh] and baseline[mesh] are per-direction sums (directions,), the same direction order for every mesh.
    The median is over the meshes of each resample's pooled ratio, as the gate's statistic."""
    names = sorted(learned)
    if names != sorted(baseline) or not names:
        raise ValueError("learned and baseline must hold the same non-empty set of meshes")
    L = np.stack([np.asarray(learned[n], np.float64) for n in names])   # (M, D)
    B = np.stack([np.asarray(baseline[n], np.float64) for n in names])
    if L.shape != B.shape or L.ndim != 2:
        raise ValueError("per-direction sums must share one (meshes, directions) shape")
    rng = np.random.default_rng(seed)
    d = L.shape[1]
    idx = rng.integers(0, d, size=(resamples, d))
    ratios = L[:, idx].sum(axis=2) / B[:, idx].sum(axis=2)              # (M, resamples)
    per_resample = np.median(ratios, axis=0)
    point = float(np.median(L.sum(axis=1) / B.sum(axis=1)))
    lo, hi = np.quantile(per_resample, [alpha / 2.0, 1.0 - alpha / 2.0])
    return point, float(lo), float(hi)


def aa_ok(half_width: float, ratio: float, half_width_max: float = 0.005, ratio_max: float = 0.0025) -> bool:
    """The pooled A/A control: CI half-width at most 0.5 % and the ratio within 0.25 % of 1."""
    return bool(half_width <= half_width_max and abs(ratio - 1.0) <= ratio_max)


# -- CSV checks (PREFIX_instancing.csv, plan section 3) ---------------------------------------------------------------------

CSV_COLUMNS = ("view", "arm", "instances_drawn", "draw_calls", "gpu_ns_median", "gpu_ns_min", "cpu_ns_median")


def check_csv(header: Sequence[str], rows: Sequence[Mapping[str, str]]) -> None:
    """Raises ValueError unless the header is CSV_COLUMNS, every row has finite non-negative times, and the GPU column is
    filled (a -1 means the GPU timer is not wired: the draft's state, which the flow reports as INCOMPLETE)."""
    if tuple(header) != CSV_COLUMNS:
        raise ValueError(f"header {tuple(header)} is not {CSV_COLUMNS}")
    for r in rows:
        for col in ("gpu_ns_median", "gpu_ns_min", "cpu_ns_median"):
            v = float(r[col])
            if not np.isfinite(v) or v < 0.0:
                raise ValueError(f"{col} is {v} in view {r['view']} arm {r['arm']}")
        if int(r["instances_drawn"]) < 0 or int(r["draw_calls"]) < 0:
            raise ValueError(f"negative count in view {r['view']} arm {r['arm']}")
