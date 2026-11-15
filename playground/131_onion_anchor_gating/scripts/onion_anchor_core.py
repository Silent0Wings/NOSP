"""
Idea 131 (onion anchor gating): the report's onion solution as a gate in front of a network. 192 anchors on six concentric
shells (0.4, 0.6, 1, 2, 4, 8 times R0; 32 directions each) store the network's answer; each anchor has a measured 16-bin
anisotropic validity envelope (r*(bin), beta*(bin)). A pose inside its anchor's envelope is served the stored answer with no
inference; a miss runs the network and prefetches the anchor next along the camera's motion.

This module is pure: geometry (anchor lattice, azimuth bins, lookup), envelopes from probe results, the serve decision, the
degenerate-layer guard, the prefetch choice, the held-out camera paths, the bootstrap, the A/A control, the unearned rule
and the gate rows. No GPU, no tool, no network, no torch. Random draws happen only in functions named split_* (rule 9).

    GATE, DECLARED, GATE_SPEC         the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per network)
    anchor_lattice                    the 6 x 32 anchor poses of one mesh (deterministic Fibonacci directions)
    envelope_from_probes              the 16-bin (r*, beta*) of one anchor from its probe results, with the coverage margin
    locate_anchor, serves, decide     the runtime lookup and the hit / miss decision
    guard_verdict                     the degenerate-layer guard (never or always serving) on calibration poses
    prefetch_anchor                   the anchor next along the motion, in the same shell
    split_camera_paths                held-out free-view paths (orbit and rotation walk)
    split_probe_poses                 probe poses around an anchor (training side only)
    split_bootstrap_indices           path resamples for the joint bootstrap
    network_gate                      per network: the worst-seed pooled ratio, its CI, the fidelity share and the A/A control
    unearned_reason                   a PASS that a cheaper arm matches at equal fidelity is recorded unearned, verdict kept

Plan: .ignore/implementation/plan_onion_anchor_gating.md (sections 1 to 3). The gate is PROPOSED [ambigious] [need revision].
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The gate, as proposed in plan_onion_anchor_gating.md section 2 (verbatim). [ambigious] [need revision]: the owner confirms the
# wording and the numbers before any run.
GATE = ("for each of the three networks (idea 56's classifier on its three meshes, idea 100's network on idea 96's 9 merged "
        "meshes, idea 106's network on its 9 meshes), on held-out camera paths (8 per mesh, idea 99's orbit paths with idea "
        "126's rotation walk, 240 frames; three speeds, the gate uses the middle one), taking each mesh's worst of 3 seeds: (a) "
        "the median over meshes of the pooled per-frame decision time of the onion arm (anchor lookup and envelope test on every "
        "frame, plus the network's inference on miss frames, in C++ with a reused ONNX session) over that of running the network "
        "on every frame, < 0.5, with the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109) "
        "< 0.5; and (b) fidelity: on at least 97 % of frames the served answer equals the every-frame answer (for idea 56: "
        "retention rho >= 0.97 of the every-frame split, the report's measure; for masks and lists: at most 0.1 % of cells or "
        "pairs differ). A pooled A/A control (two every-frame arms) must have a CI half-width of at most 0.5 % and a ratio within "
        "0.25 % of 1, else INCOMPLETE. A PASS where idea 132's bucket arm (no envelope, always served) or the fixed-interval arm "
        "is at least as fast at equal fidelity is recorded unearned with the verdict kept. The hit rate (the report's 82 % "
        "claim), envelope sizes per shell, fidelity to the oracle and the end-to-end frame effect are reported only.")
DECLARED = ("PROPOSED 2026-11-15 from plan_onion_anchor_gating.md section 2 by a coding worker; [ambigious] [need revision]; "
            "the owner confirms before any run")

NETWORKS: Tuple[str, ...] = ("classifier_56", "occlusion_100", "tiled_106")   # the three networks the gate quantifies over
SEEDS_EXPECTED = 3            # each mesh's worst of 3 seeds
UNITS_EXPECTED = len(NETWORKS)

SHELL_FACTORS: Tuple[float, ...] = (0.4, 0.6, 1.0, 2.0, 4.0, 8.0)   # the report's six shells, in units of R0
DIRECTIONS = 32               # Fibonacci directions per shell: 6 x 32 = 192 anchors per mesh
BINS = 16                     # azimuth sectors of the anisotropic envelope
ALPHA = 0.1                   # conformal miscoverage: a bin needs ceil((n + 1)(1 - alpha)) served probes
RATIO_MAX = 0.5               # gate (a): median pooled ratio and its CI upper end
FIDELITY_MIN = 0.97           # gate (b): share of frames whose served answer equals the every-frame answer
CI_LEVEL = 0.95
AA_HALF_WIDTH_MAX = 0.005     # A/A control: CI half-width at most 0.5 %
AA_RATIO_MAX = 0.0025         # A/A control: ratio within 0.25 % of 1
HIT_MIN = 0.05                # degenerate-layer guard on calibration poses: hit rate within [5 %, 99.5 %]
HIT_MAX = 0.995
LOG_EPS = 1e-12

GATE_SPEC = GateSpec(
    quantifier="every", unit="network",
    criteria=(Criterion("median_ratio_vs_every", "<", RATIO_MAX),
              Criterion("ci_upper_vs_every", "<", RATIO_MAX),
              Criterion("fidelity_share", ">=", FIDELITY_MIN)),
    quantifier_phrase="for each of the three networks",
    min_units=UNITS_EXPECTED,
    baseline="running the network on every frame",
    notes="Units are the three networks; each row is the worst-seed pooled ratio over the network's meshes.",
)


# -- geometry ---------------------------------------------------------------------------------------------------------------

def fibonacci_directions(n: int = DIRECTIONS) -> np.ndarray:
    """n unit vectors on the sphere, deterministic (Fibonacci lattice). The y axis is the lattice's polar axis."""
    if n < 1:
        raise ValueError("at least one direction is needed")
    golden = math.pi * (3.0 - math.sqrt(5.0))
    i = np.arange(n, dtype=np.float64)
    y = 1.0 - (2.0 * i + 1.0) / n
    r = np.sqrt(np.maximum(0.0, 1.0 - y * y))
    phi = i * golden
    out = np.stack([r * np.cos(phi), y, r * np.sin(phi)], axis=1)
    return out / np.linalg.norm(out, axis=1, keepdims=True)


def anchor_lattice(centre: Sequence[float], r0: float) -> Dict[str, np.ndarray]:
    """The 192 anchors of one mesh: shell s, direction k -> id s * DIRECTIONS + k. Each anchor's view points at the centre."""
    if not r0 > 0.0:
        raise ValueError(f"R0 must be positive, got {r0}")
    c = np.asarray(centre, np.float64).reshape(3)
    dirs = fibonacci_directions()
    radii = np.asarray(SHELL_FACTORS, np.float64) * float(r0)
    pos = (c[None, None, :] + radii[:, None, None] * dirs[None, :, :]).reshape(-1, 3)
    view = np.broadcast_to(-dirs[None, :, :], (len(SHELL_FACTORS), DIRECTIONS, 3)).reshape(-1, 3).copy()
    shell = np.repeat(np.arange(len(SHELL_FACTORS)), DIRECTIONS)
    direction = np.tile(np.arange(DIRECTIONS), len(SHELL_FACTORS))
    return {"pos": pos, "view": view, "shell": shell, "dir": direction, "centre": c, "r0": float(r0), "dirs": dirs}


def azimuth_bin(vec: np.ndarray) -> np.ndarray:
    """The envelope's bin of a displacement (or any vectors, shape (..., 3)): the azimuth around the y axis, BINS sectors."""
    v = np.asarray(vec, np.float64)
    az = np.arctan2(v[..., 2], v[..., 0])                        # [-pi, pi]
    return (np.floor((az + math.pi) / (2.0 * math.pi) * BINS).astype(np.int64)) % BINS


def view_angle_deg(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Angle in degrees between two sets of view vectors (shape (..., 3)); unit vectors are normalised first."""
    na = np.asarray(a, np.float64)
    nb = np.asarray(b, np.float64)
    na = na / np.maximum(np.linalg.norm(na, axis=-1, keepdims=True), LOG_EPS)
    nb = nb / np.maximum(np.linalg.norm(nb, axis=-1, keepdims=True), LOG_EPS)
    return np.degrees(np.arccos(np.clip(np.sum(na * nb, axis=-1), -1.0, 1.0)))


def locate_anchor(pos: Sequence[float], centre: Sequence[float], r0: float, dirs: np.ndarray = None) -> int:
    """The anchor id of a pose: the shell nearest in log distance from the centre, then the direction cell nearest in angle."""
    dirs = fibonacci_directions() if dirs is None else dirs
    v = np.asarray(pos, np.float64) - np.asarray(centre, np.float64)
    d = float(np.linalg.norm(v))
    if d <= 0.0:
        raise ValueError("the pose sits on the centre: no direction cell")
    factors = np.log(np.asarray(SHELL_FACTORS, np.float64))
    shell = int(np.argmin(np.abs(factors - math.log(d / float(r0)))))
    cell = int(np.argmax(dirs @ (v / d)))
    return shell * DIRECTIONS + cell


# -- envelopes --------------------------------------------------------------------------------------------------------------

def conformal_rank(n: int, alpha: float = ALPHA) -> int:
    """ceil((n + 1)(1 - alpha)): the number of served probes a bin needs before its radius is trusted."""
    return int(math.ceil((n + 1) * (1.0 - alpha)))


def _coverage_cut(values: np.ndarray, ok: np.ndarray, k_min: int, alpha: float) -> int:
    """Sort the probes by value. Return the largest count c (c >= k_min) such that the first c probes hold at least (1 - alpha)
    of served answers, or 0 when no count does. The envelope bound is the value of the c-th probe."""
    order = np.argsort(values, kind="stable")
    cum_ok = np.cumsum(ok[order].astype(np.int64))
    counts = np.arange(1, order.size + 1)
    feasible = np.where((counts >= k_min) & (cum_ok >= (1.0 - alpha) * counts))[0]
    return int(feasible[-1] + 1) if feasible.size else 0


def envelope_from_probes(dist: Sequence[float], angle: Sequence[float], ok: Sequence[bool], bins: Sequence[int],
                         alpha: float = ALPHA) -> Dict[str, np.ndarray]:
    """The 16-bin envelope of one anchor. dist (units of R0), angle (degrees), ok (the served answer matched the network's
    answer within the budget), bins (azimuth bin of each probe). Per bin, on the probes of that bin:
      r*    the largest distance c-th probe such that the first c probes (by distance) hold at least 1 - alpha served answers,
            with c >= conformal_rank(n) (the coverage margin);
      beta* the same rule on the angle, over the probes within r*.
    A bin with no such count is uncalibrated: radius and angle 0, always inferred (the engine's cellsUncalibrated rule). The
    radius never extrapolates past the largest probed distance."""
    dist = np.asarray(dist, np.float64)
    angle = np.asarray(angle, np.float64)
    ok = np.asarray(ok, bool)
    bins = np.asarray(bins, np.int64)
    if not (dist.shape == angle.shape == ok.shape == bins.shape):
        raise ValueError("probe arrays must share one shape")
    r = np.zeros(BINS)
    beta = np.zeros(BINS)
    calibrated = np.zeros(BINS, bool)
    for b in range(BINS):
        sel = np.where(bins == b)[0]
        if sel.size == 0:
            continue
        k_min = conformal_rank(sel.size, alpha)
        c = _coverage_cut(dist[sel], ok[sel], k_min, alpha)
        if c == 0:
            continue
        order = sel[np.argsort(dist[sel], kind="stable")]
        within = order[:c]
        r_b = float(dist[within[-1]])
        c2 = _coverage_cut(angle[within], ok[within], k_min, alpha)
        if c2 == 0:
            continue
        sorted_angle = within[np.argsort(angle[within], kind="stable")]
        beta_b = float(angle[sorted_angle[c2 - 1]])
        r[b], beta[b], calibrated[b] = r_b, beta_b, True
    return {"r": r, "beta": beta, "calibrated": calibrated}


def serves(env: Mapping[str, np.ndarray], dist: float, angle: float, bin_id: int) -> bool:
    """True when the pose lies inside its bin's envelope: calibrated, distance within r*, view angle within beta*."""
    b = int(bin_id)
    return bool(env["calibrated"][b] and dist <= env["r"][b] and angle <= env["beta"][b])


def decide(env: Mapping[str, np.ndarray], pos: Sequence[float], view: Sequence[float], anchor_pos: Sequence[float],
           anchor_view: Sequence[float], r0: float) -> Tuple[bool, float, float]:
    """The runtime test for one pose against its anchor: (hit, distance in R0, view angle in degrees)."""
    disp = np.asarray(pos, np.float64) - np.asarray(anchor_pos, np.float64)
    dist = float(np.linalg.norm(disp)) / float(r0)
    angle = float(view_angle_deg(np.asarray(view), np.asarray(anchor_view)))
    bin_id = int(azimuth_bin(disp))
    return serves(env, dist, angle, bin_id), dist, angle


def guard_verdict(hit_rate: float) -> str:
    """The degenerate-layer guard, before any timing: '' when the rate is usable, else the failure in words."""
    if not math.isfinite(hit_rate):
        return "hit rate is not finite"
    if hit_rate <= HIT_MIN:
        return f"never serving (hit rate {hit_rate:.4f} <= {HIT_MIN})"
    if hit_rate >= HIT_MAX:
        return f"always serving (hit rate {hit_rate:.4f} >= {HIT_MAX})"
    return ""


def prefetch_anchor(anchor_id: int, motion: Sequence[float], dirs: np.ndarray = None) -> int:
    """The anchor next along the camera's motion: the same shell, the direction cell best aligned with the motion vector
    (a zero motion keeps the anchor)."""
    dirs = fibonacci_directions() if dirs is None else dirs
    shell, cell = divmod(int(anchor_id), DIRECTIONS)
    m = np.asarray(motion, np.float64)
    n = float(np.linalg.norm(m))
    if n <= LOG_EPS:
        return int(anchor_id)
    nxt = int(np.argmax(dirs @ (m / n)))
    return shell * DIRECTIONS + nxt


# -- random draws (split_* only, rule 9) -------------------------------------------------------------------------------------

def split_camera_paths(centre: Sequence[float], r0: float, seed: int, paths: int, frames: int, orbit_step_rad: float,
                       rotation_step_rad: float, pitch_max_deg: float) -> Dict[str, np.ndarray]:
    """Held-out free-view paths around one mesh: the camera orbits at R0 (azimuth steps of orbit_step_rad, the sign drawn per
    path), the pitch is clamped to pitch_max_deg, and the view yaws by rotation_step_rad per frame (the sign drawn per frame).
    Returns pos (paths, frames, 3) and view (paths, frames, 3)."""
    rng = np.random.default_rng(int(seed))
    c = np.asarray(centre, np.float64).reshape(3)
    pitch_max = math.radians(pitch_max_deg)
    pos = np.zeros((paths, frames, 3))
    view = np.zeros((paths, frames, 3))
    for p in range(paths):
        az = rng.uniform(0.0, 2.0 * math.pi)
        el = rng.uniform(-0.5, 0.5) * pitch_max
        step = orbit_step_rad * (1.0 if rng.uniform() < 0.5 else -1.0)
        yaw = 0.0
        for t in range(frames):
            az += step
            el = float(np.clip(el, -pitch_max, pitch_max))
            pos[p, t] = c + r0 * np.array([math.cos(el) * math.cos(az), math.sin(el), math.cos(el) * math.sin(az)])
            yaw += rotation_step_rad * (1.0 if rng.uniform() < 0.5 else -1.0)
            toward = c - pos[p, t]
            toward /= np.linalg.norm(toward)
            cy, sy = math.cos(yaw), math.sin(yaw)
            view[p, t] = np.array([cy * toward[0] + sy * toward[2], toward[1], -sy * toward[0] + cy * toward[2]])
    return {"pos": pos, "view": view}


def split_probe_poses(anchor_pos: Sequence[float], anchor_view: Sequence[float], r0: float, seed: int, n: int,
                      max_dist_r0: float, max_angle_deg: float) -> Dict[str, np.ndarray]:
    """n probe poses around one anchor, training side only: displacement uniform in a ball of radius max_dist_r0 * R0, view
    offset uniform within max_angle_deg of the anchor's view."""
    rng = np.random.default_rng(int(seed))
    radius = rng.uniform(0.0, 1.0, n) ** (1.0 / 3.0) * max_dist_r0 * float(r0)
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    pos = np.asarray(anchor_pos, np.float64)[None, :] + radius[:, None] * d
    base = np.asarray(anchor_view, np.float64)
    base = base / np.linalg.norm(base)
    tilt = rng.uniform(0.0, math.radians(max_angle_deg), n)
    side = rng.normal(size=(n, 3))
    side -= (side @ base)[:, None] * base[None, :]
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    view = np.cos(tilt)[:, None] * base[None, :] + np.sin(tilt)[:, None] * side
    return {"pos": pos, "view": view}


def split_bootstrap_indices(n_paths: int, resamples: int, seed: int) -> np.ndarray:
    """Path ids resampled with replacement, shape (resamples, n_paths). The same ids are used for every mesh and seed."""
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_paths), size=(int(resamples), int(n_paths)))


# -- scoring ----------------------------------------------------------------------------------------------------------------

def _pooled_ratio(num: np.ndarray, den: np.ndarray, idx: np.ndarray) -> np.ndarray:
    """num, den: (meshes, seeds, paths) summed frame times. For each resample row of idx (R, P): per mesh the worst seed of the
    pooled ratio, then the median over meshes. Returns (R,)."""
    n = num[:, :, idx].sum(axis=-1)          # (M, S, R)
    d = den[:, :, idx].sum(axis=-1)
    per_seed = n / np.maximum(d, LOG_EPS)
    per_mesh = per_seed.max(axis=1)           # worst of the seeds, (M, R)
    return np.median(per_mesh, axis=0)


def arm_tensor(rows: Sequence[Mapping[str, Any]], arm: str, meshes: Sequence[str], seeds: Sequence[int],
               paths: Sequence[int]) -> np.ndarray:
    """Frame times summed per (mesh, seed, path) for one arm. Every combination must be present (a missing one is an error)."""
    mi = {m: i for i, m in enumerate(meshes)}
    si = {s: i for i, s in enumerate(seeds)}
    pi = {p: i for i, p in enumerate(paths)}
    total = np.zeros((len(meshes), len(seeds), len(paths)))
    seen = np.zeros(total.shape, bool)
    for r in rows:
        if r["arm"] != arm:
            continue
        key = (mi[r["mesh"]], si[r["seed"]], pi[r["path"]])
        total[key] += float(r["ns"])
        seen[key] = True
    if not seen.all():
        raise ValueError(f"arm {arm!r} is missing mesh x seed x path combinations")
    return total


def fidelity_share(rows: Sequence[Mapping[str, Any]], arm: str, meshes: Sequence[str], seeds: Sequence[int]) -> float:
    """The lowest, over mesh x seed, of the share of frames whose served answer equals the every-frame answer."""
    shares = []
    for m in meshes:
        for s in seeds:
            hits = [int(r["match"]) for r in rows if r["arm"] == arm and r["mesh"] == m and r["seed"] == s]
            if not hits:
                raise ValueError(f"no frames for arm {arm!r}, mesh {m}, seed {s}")
            shares.append(sum(hits) / len(hits))
    return float(min(shares))


def ci_from_stats(stats: np.ndarray, level: float = CI_LEVEL) -> Tuple[float, float]:
    lo, hi = np.percentile(stats, [100.0 * (1.0 - level) / 2.0, 100.0 * (1.0 + level) / 2.0])
    return float(lo), float(hi)


def network_gate(rows: Sequence[Mapping[str, Any]], network: str, meshes: Sequence[str], seeds: Sequence[int],
                 paths: Sequence[int], bootstrap_resamples: int, bootstrap_seed: int,
                 onion: str = "onion", every: str = "every") -> Dict[str, Any]:
    """One network's gate row. The ratio is the onion arm's pooled frame time over the every-frame arm's; the CI resamples
    whole paths jointly across the meshes. `network` is carried for the report only."""
    num = arm_tensor(rows, onion, meshes, seeds, paths)
    den = arm_tensor(rows, every, meshes, seeds, paths)
    idx = split_bootstrap_indices(len(paths), bootstrap_resamples, bootstrap_seed)
    point = float(_pooled_ratio(num, den, np.arange(len(paths))[None, :])[0])
    lo, hi = ci_from_stats(_pooled_ratio(num, den, idx))
    return {"unit": network, "median_ratio_vs_every": point, "ci_lower_vs_every": lo, "ci_upper_vs_every": hi,
            "fidelity_share": fidelity_share(rows, onion, meshes, seeds)}


def aa_control(rows: Sequence[Mapping[str, Any]], meshes: Sequence[str], seeds: Sequence[int], paths: Sequence[int],
               bootstrap_resamples: int, bootstrap_seed: int, every: str = "every", every_b: str = "every_b") -> Dict[str, Any]:
    """Two identical every-frame arms: the ratio must sit within AA_RATIO_MAX of 1 with a CI half-width of at most
    AA_HALF_WIDTH_MAX. ok is False otherwise (the verdict is then INCOMPLETE, never a PASS)."""
    num = arm_tensor(rows, every_b, meshes, seeds, paths)
    den = arm_tensor(rows, every, meshes, seeds, paths)
    idx = split_bootstrap_indices(len(paths), bootstrap_resamples, bootstrap_seed)
    point = float(_pooled_ratio(num, den, np.arange(len(paths))[None, :])[0])
    lo, hi = ci_from_stats(_pooled_ratio(num, den, idx))
    half = (hi - lo) / 2.0
    return {"ratio": point, "ci_lower": lo, "ci_upper": hi, "half_width": half,
            "ok": bool(half <= AA_HALF_WIDTH_MAX and abs(point - 1.0) <= AA_RATIO_MAX)}


def unearned_reason(onion_ratio: float, cheaper_ratio: float, cheaper_fidelity: float, label: str) -> str:
    """'' unless the cheaper arm (bucket-only or fixed-interval) is at least as fast as the onion arm at equal fidelity."""
    if cheaper_fidelity >= FIDELITY_MIN and cheaper_ratio <= onion_ratio:
        return f"{label} arm at least as fast at equal fidelity ({cheaper_ratio:.4f} vs {onion_ratio:.4f})"
    return ""


def gate_rows_to_decision_input(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The rows GATE_SPEC.evaluate reads: one per network, with the three measured criteria and the unit name."""
    return [{"unit": r["unit"], "median_ratio_vs_every": r["median_ratio_vs_every"],
             "ci_upper_vs_every": r["ci_upper_vs_every"], "fidelity_share": r["fidelity_share"]} for r in rows]
