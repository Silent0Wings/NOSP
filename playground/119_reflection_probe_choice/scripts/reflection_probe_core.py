"""
Idea 119 (learned reflection probe choice per region from the camera position): the gate sentence, its tag and its GateSpec,
the synthetic probe layout on the held-out cap cone, the ground-truth environment and the probes' baked tiles (split_*), the
baseline blend rule and the two ablation rules, the measured labels, the learned choice, the guards (no blend to do, a network
that does not decide), the CSV files the tool reads and writes, and the agreement and direction sums. Numbers in, numbers out;
numpy only, plus the engine's gate_spec (as idea 97's pick_core does). No import of another idea here: idea 100's
camera_features is loaded by run_flow.
Plan: .ignore/implementation/plan_reflection_probe_choice.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the redesigned gate sentence (plan section 2, verbatim), its tag and its GateSpec
    split_probes                   the probe layout on the held-out cap cone, on the far shells, fixed seed (plan 3.2)
    split_env, env_colour          the ground-truth environment (a fixed seeded function of direction), numpy and the GLSL twin
    split_probe_atlas              each probe's tile: the environment as seen from the probe, fixed grid (plan 3.2)
    split_holdout                  the seeded split of the training poses (the held-out part stops the training early)
    baseline_choice                the nearest-containing blend rule (plan 3.3)
    distance_choice, constant_choice   the two ablations: nearest probe overall, and probe 0 for every view (one sample)
    label_from_errors              the measured best probe per training pose against the truth (plan 3.4)
    best_constant_probe            the probe with the lowest total training error: the gate's constant rule (plan 2)
    read_label_errors              the tool's labels CSV as a (V, P) array, every (view, probe) present once
    learned_choice                 one probe per view from the network's logits (plan 3.5)
    write_choice, read_choice      the view,samples,probe0,probe1,weight0 CSV the draw reads (plan 3.6)
    blend_mask, coverage_problems  the views where the baseline blends two probes; BLOCKED when there are too few
    decision_problems              BLOCKED when the learned choice is one probe on every view or copies the baseline
    masked_values                  per-view values with the non-blend views set to 0 (the timing report reads the blend views)
    read_draw_csv, draw_header_problems, renderer_problem, check_draw_rows   the tool's draw CSV (plan 3.6)
    read_quality_csv               the tool's quality CSV (view,arm,error), every (view, arm) present once
    write_env, read_env            the environment's coefficients, the file the tool reads (plan 3.2)
    read_tool_poses, write_tool_poses   the engine's poses.csv read by index; the tool's pose file written
    agreement                      the share of views where the learned probe is the baseline's nearer probe (reported)
    direction_sums                 per-view values summed per shared cap direction id (for the pooled statistic)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED twice: owner
# round 51 item 5, then the coordinator's re-audit of 2026-11-13 (the gate became a quality gate at equal cost). Tagged
# [ambigious] [need revision].
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views at distance shells 2, 4 and 8 (every one of them, one probe sample per fragment in both arms), taking each "
        "mesh's worst of 3 seeds: pooled median image error, against a ground-truth reflection rendered from each fragment's "
        "own position, of the reflection-probe-choice network's frame (one probe sample per fragment, the probe chosen per "
        "region from the camera position) / that of the best constant probe's frame (one probe sample per fragment, the one "
        "probe with the lowest total training-label error, chosen before the held-out views are read), the median over the "
        "tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), "
        "resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the blend baseline's frame, rendered "
        "twice from the same choice file: a determinism check, not a noise control) must have a CI half-width of at most 0.5 % "
        "and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not the RTX 3080, "
        "if on any mesh the blend baseline blends two probes on fewer than 20 % of the held-out far cap views, if the network's "
        "choice is one probe on every view or equals the baseline's nearer probe on every view, or if the labels name one probe "
        "on every training pose of any mesh, the verdict is INCOMPLETE, recorded BLOCKED. The GPU time of the same frames is "
        "reported beside the gate, never gated; the nearest-to-camera probe rule and the blend baseline's error are reported, "
        "never gated; a PASS where a rule is at least as good as the network is recorded as unearned, the verdict kept.")
DECLARED = ("REDESIGNED 2026-11-13 (owner round 51 item 5; re-audits: quality at equal cost, best constant probe) "
            "[ambigious] [need revision] (plan_reflection_probe_choice.md section 2)")

UNITS_EXPECTED = 3
MIN_BLEND_SHARE = 0.2                 # plan 2: the share of held-out views the blend baseline must blend (config min_blend_share)
SHELL_DISTANCES = (2.0, 4.0, 8.0)     # the far shells, in unit radii (idea 96's distances at far_shell_indices 3, 4, 5)
RADIUS_RANGE = (0.6, 1.1)             # influence radius as a share of the probe's distance from the rig centre
ENV_RADIUS_UNITS = 12.0               # the environment sphere, in unit radii: it contains the rig, the probes and the mesh
ENV_WAVES = 9                         # plane waves of the ground-truth environment (3 per channel in the seeded draw)
ABLATIONS = ("constant", "distance")  # reported arms: probe 0 for every view; the nearest probe overall (one sample)

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_nearest", "<", 1.0), Criterion("ci_upper_vs_nearest", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the best constant probe (one probe sample per fragment, the probe with the lowest total training-label error), "
             "rendered in the same views against the same ground-truth reflection; the nearest-to-camera probe and the blend "
             "baseline are reported beside it",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio of image error (learned frame) / (best-constant-probe frame) against the ground-truth reflection, with a "
          "percentile CI from resampling the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, "
          "seed 20261109); the tier's pooled A/A control (baseline_b / baseline: a determinism check) is read before the gate; "
          "the GPU time ratios, the nearest-to-camera rule and the blend baseline's error are reported, never gated; a PASS where "
          "a rule is at least as good as the network is recorded as unearned, the verdict kept")


# -- synthetic content (plan 3.2): random draws are allowed only inside split_* functions (rule 9) ------------------------

def split_probes(rig_centre: Any, unit_radius: float, count: int, seed: int, cap_min_y: float) -> tuple:
    """The synthetic probe layout with a fixed seed, on the held-out cap cone. A probe's direction from the rig centre is
    seeded uniform in the cone of the held-out cameras (height y in [cap_min_y, 1], azimuth uniform); probe p sits at the
    distance of shell SHELL_DISTANCES[p % 3] (unit radii scaled by unit_radius); its influence radius is a seeded share in
    RADIUS_RANGE of that distance. Returns (positions (P, 3), radii (P,)), float64. ValueError for count < 1, a non-positive
    unit radius or cap_min_y outside [-1, 1)."""
    if int(count) < 1:
        raise ValueError(f"count must be at least 1, got {count}")
    radius = float(unit_radius)
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    ymin = float(cap_min_y)
    if not (-1.0 <= ymin < 1.0):
        raise ValueError(f"cap_min_y must lie in [-1, 1), got {cap_min_y}")
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    rng = np.random.default_rng(int(seed))
    n = int(count)
    y = rng.uniform(ymin, 1.0, size=n)
    phi = rng.uniform(0.0, 2.0 * np.pi, size=n)
    s = np.sqrt(1.0 - y * y)
    directions = np.column_stack([s * np.cos(phi), y, s * np.sin(phi)])
    distance = radius * np.asarray(SHELL_DISTANCES, np.float64)[np.arange(n) % len(SHELL_DISTANCES)]
    positions = rig + directions * distance[:, None]
    radii = distance * rng.uniform(RADIUS_RANGE[0], RADIUS_RANGE[1], size=n)
    return positions, radii


def split_env(seed: int) -> Dict[str, np.ndarray]:
    """The ground-truth environment's coefficients, fixed seed: ENV_WAVES plane waves with a wave vector k (3), a phase and an
    RGB amplitude each, all in [-1, 1] (k in [-3, 3]). The same numbers go to the tool's shader (write_env)."""
    rng = np.random.default_rng(int(seed))
    return {"k": rng.uniform(-3.0, 3.0, size=(ENV_WAVES, 3)),
            "phase": rng.uniform(0.0, 2.0 * np.pi, size=ENV_WAVES),
            "amp": rng.uniform(-1.0, 1.0, size=(ENV_WAVES, 3))}


def env_colour(omega: Any, env: Mapping[str, np.ndarray]) -> np.ndarray:
    """The environment's colour (N, 3) in [0, 1] in unit directions omega (N, 3): clip(0.5 + sum_i amp_i cos(k_i . w + phase_i)
    / 6). The GLSL twin in the tool is the same formula. ValueError for a non-(N, 3) input."""
    w = np.asarray(omega, np.float64)
    if w.ndim != 2 or w.shape[1] != 3:
        raise ValueError(f"omega must be (N, 3), got {w.shape}")
    arg = w @ np.asarray(env["k"], np.float64).T + np.asarray(env["phase"], np.float64)[None, :]  # (N, waves)
    s = np.cos(arg) @ np.asarray(env["amp"], np.float64)                                          # (N, 3)
    return np.clip(0.5 + s / 6.0, 0.0, 1.0)


def split_probe_atlas(positions: Any, rig_centre: Any, env_radius: float, size: int, env: Mapping[str, np.ndarray]) -> np.ndarray:
    """Each probe's colour tile, baked from the probe's own position: texel (row i, column j) of probe p is the environment at
    the point where the ray from the probe, in the direction the shader maps to that texel, meets the environment sphere
    (centre rig_centre, radius env_radius); the environment is read at that point's direction from the rig. Texel (i, j) has
    v = (i + 0.5) / size and u = (j + 0.5) / size, as the shader's (u, v). Returns uint8 (size, P * size, 4), probe p in
    columns p*size .. (p+1)*size - 1, alpha 255. ValueError for a probe outside the sphere, or size < 2."""
    pos = np.asarray(positions, np.float64).reshape(-1, 3)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    radius = float(env_radius)
    if int(size) < 2:
        raise ValueError(f"size must be at least 2, got {size}")
    if not np.isfinite(radius) or radius <= 0.0:
        raise ValueError("env_radius must be positive")
    if (np.linalg.norm(pos - rig, axis=1) >= radius).any():
        raise ValueError("a probe lies outside the environment sphere")
    s = int(size)
    centres = (np.arange(s) + 0.5) / s
    v, u = np.meshgrid(centres, centres, indexing="ij")          # rows i (v), columns j (u)
    phi = 2.0 * np.pi * (u - 0.5)
    theta = np.pi * v
    r = np.stack([np.sin(theta) * np.cos(phi), np.cos(theta), np.sin(theta) * np.sin(phi)], axis=-1).reshape(-1, 3)
    tiles = np.zeros((pos.shape[0], s, s, 4), np.float64)
    for p in range(pos.shape[0]):
        oc = pos[p] - rig
        b = r @ oc
        c = float(oc @ oc) - radius * radius                    # < 0: the probe is inside the sphere
        t = -b + np.sqrt(b * b - c)
        q = pos[p][None, :] + r * t[:, None]
        omega = (q - rig[None, :]) / np.linalg.norm(q - rig[None, :], axis=1, keepdims=True)
        tiles[p, :, :, :3] = env_colour(omega, env).reshape(s, s, 3)
        tiles[p, :, :, 3] = 1.0
    side_by_side = np.concatenate(list(tiles), axis=1)            # (size, P * size, 4)
    return np.round(side_by_side * 255.0).astype(np.uint8)


def split_holdout(n: int, fraction: float, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """A seeded split of n training poses: (train positions, held-out positions), the held-out part `fraction` of n (at
    least 1). ValueError when n is too small for both parts or the fraction is outside (0, 1)."""
    if not (0.0 < float(fraction) < 1.0):
        raise ValueError(f"held-out fraction must lie in (0, 1), got {fraction}")
    n_hold = max(1, int(round(int(n) * float(fraction))))
    if int(n) - n_hold < 1:
        raise ValueError(f"{n} training poses are too few for a held-out part of {n_hold}")
    perm = np.random.default_rng(int(seed)).permutation(int(n))
    return np.sort(perm[n_hold:]), np.sort(perm[:n_hold])


# -- the choices (plan 3.3, 3.4, 3.5) -------------------------------------------------------------------------------------

def baseline_choice(cameras: Any, positions: Any, radii: Any) -> Dict[str, np.ndarray]:
    """The nearest-containing blend rule (plan 3.3). A probe contains a camera when its distance is at most its radius.
    Two or more containing: the two nearest of them (ties by index), samples 2, weight0 = d2 / (d1 + d2) for the nearer.
    Exactly one containing: that probe, samples 1. None containing: the nearest probe overall, samples 1.
    Returns {"samples", "probe0", "probe1", "weight0"} arrays over the cameras (int64, int64, int64, float64).
    ValueError for mismatched shapes, no probe or a non-positive radius."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    pos = np.asarray(positions, np.float64).reshape(-1, 3)
    rad = np.asarray(radii, np.float64).reshape(-1)
    if pos.shape[0] < 1 or pos.shape[0] != rad.shape[0]:
        raise ValueError(f"positions {pos.shape} and radii {rad.shape} must describe at least one probe")
    if not (np.isfinite(rad).all() and (rad > 0.0).all()):
        raise ValueError("every probe radius must be positive and finite")
    dist = np.linalg.norm(cam[:, None, :] - pos[None, :, :], axis=2)  # (V, P)
    order = np.argsort(dist, axis=1, kind="stable")  # nearest first, ties by index
    inside = dist <= rad[None, :]
    count_in = inside.sum(axis=1)
    samples = np.ones(cam.shape[0], np.int64)
    probe0 = order[:, 0].astype(np.int64)
    probe1 = probe0.copy()
    weight0 = np.ones(cam.shape[0], np.float64)
    for v in np.nonzero(count_in == 1)[0]:
        probe0[v] = int(np.nonzero(inside[v])[0][0])
    for v in np.nonzero(count_in >= 2)[0]:
        ids = [int(p) for p in order[v] if inside[v, p]][:2]
        d1, d2 = float(dist[v, ids[0]]), float(dist[v, ids[1]])
        samples[v] = 2
        probe0[v], probe1[v] = ids[0], ids[1]
        total = d1 + d2
        weight0[v] = 1.0 if total <= 0.0 else d2 / total
    return {"samples": samples, "probe0": probe0, "probe1": probe1, "weight0": weight0}


def distance_choice(cameras: Any, positions: Any) -> Dict[str, np.ndarray]:
    """Ablation: the nearest probe overall, one sample, weight 1 (a distance rule with no containment test). ValueError for
    no probe."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    pos = np.asarray(positions, np.float64).reshape(-1, 3)
    if pos.shape[0] < 1:
        raise ValueError("at least one probe is needed")
    dist = np.linalg.norm(cam[:, None, :] - pos[None, :, :], axis=2)
    best = np.argmin(dist, axis=1).astype(np.int64)  # ties to the lower index
    return {"samples": np.ones(cam.shape[0], np.int64), "probe0": best, "probe1": best.copy(),
            "weight0": np.ones(cam.shape[0], np.float64)}


def constant_choice(views: int, probes: int, probe: int = 0) -> Dict[str, np.ndarray]:
    """Ablation: the same probe for every view, one sample. ValueError when the probe index is outside 0..probes-1."""
    if not (0 <= int(probe) < int(probes)):
        raise ValueError(f"probe {probe} is outside 0..{probes - 1}")
    n = int(views)
    return {"samples": np.ones(n, np.int64), "probe0": np.full(n, int(probe), np.int64),
            "probe1": np.full(n, int(probe), np.int64), "weight0": np.ones(n, np.float64)}


def best_constant_probe(errors: Any) -> int:
    """The one probe with the lowest total error over the training poses (the gate's constant rule, chosen before the held-out
    views are read). Ties go to the lower index. ValueError for a non-2-D array or a non-finite error."""
    err = np.asarray(errors, np.float64)
    if err.ndim != 2 or err.shape[1] < 1:
        raise ValueError(f"errors must be a (V, P) array with P >= 1, got {err.shape}")
    if not np.isfinite(err).all():
        raise ValueError("an image error is not finite")
    return int(np.argmin(err.sum(axis=0)))


def label_from_errors(errors: Any) -> np.ndarray:
    """The measured best probe per training pose (plan 3.4): the argmin of the (V, P) image errors against the truth, ties to
    the lowest probe index. ValueError for a non-2-D array, no probe or a non-finite error."""
    err = np.asarray(errors, np.float64)
    if err.ndim != 2 or err.shape[1] < 1:
        raise ValueError(f"errors must be a (V, P) array with P >= 1, got {err.shape}")
    if not np.isfinite(err).all():
        raise ValueError("an image error is not finite")
    return np.argmin(err, axis=1).astype(np.int64)


def learned_choice(logits: Any) -> Dict[str, np.ndarray]:
    """One probe per view from the network's (V, P) logits (plan 3.5): the argmax, one sample, weight 1. ValueError for a
    non-2-D array, no probe or a non-finite logit."""
    z = np.asarray(logits, np.float64)
    if z.ndim != 2 or z.shape[1] < 1:
        raise ValueError(f"logits must be a (V, P) array with P >= 1, got {z.shape}")
    if not np.isfinite(z).all():
        raise ValueError("a logit is not finite")
    best = np.argmax(z, axis=1).astype(np.int64)
    return {"samples": np.ones(z.shape[0], np.int64), "probe0": best, "probe1": best.copy(),
            "weight0": np.ones(z.shape[0], np.float64)}


# -- guards (plan 2 and the owner's rule: the network must decide something) ----------------------------------------------

def blend_mask(choice: Mapping[str, np.ndarray]) -> np.ndarray:
    """True on the views where the choice blends two probes (samples 2): the views where the two arms can differ in time."""
    return np.asarray(choice["samples"]) == 2


def coverage_problems(baseline: Mapping[str, np.ndarray], min_share: float) -> List[str]:
    """One problem when the blend baseline blends on fewer than `min_share` of the views (it does no real work there)."""
    samples = np.asarray(baseline["samples"])
    share = float(np.mean(samples == 2)) if samples.size else 0.0
    if share < float(min_share):
        return [f"the blend baseline blends two probes on {100.0 * share:.1f} % of the held-out views, below "
                f"{100.0 * float(min_share):.0f} %"]
    return []


def decision_problems(learned: Mapping[str, np.ndarray], baseline: Mapping[str, np.ndarray]) -> List[str]:
    """Problems that make a learned choice a non-decision (BLOCKED, never a verdict): one probe on every view (the output is
    constant), or the baseline's nearer probe on every view (it changes nothing beyond the baseline). Empty when it decides."""
    out: List[str] = []
    probes = np.asarray(learned["probe0"])
    if probes.size and np.unique(probes).size == 1:
        out.append(f"the learned choice is probe {int(probes[0])} on every view (constant output)")
    base = np.asarray(baseline["probe0"])
    if probes.size and probes.shape == base.shape and bool(np.all(probes == base)):
        out.append("the learned choice equals the baseline's nearer probe on every view (changes nothing beyond the baseline)")
    return out


def masked_values(values: Any, mask: Any) -> np.ndarray:
    """Per-view values with the views outside the mask set to 0 (the timing report reads the blend views only). ValueError on
    a shape mismatch or a non-finite value."""
    v = np.asarray(values, np.float64).reshape(-1)
    m = np.asarray(mask, bool).reshape(-1)
    if v.shape != m.shape:
        raise ValueError(f"{v.shape[0]} values and {m.shape[0]} mask entries")
    if not np.isfinite(v).all():
        raise ValueError("a view value is not finite")
    return np.where(m, v, 0.0)


# -- files (plan 3.4, 3.6) ------------------------------------------------------------------------------------------------

CHOICE_COLUMNS = ("view", "samples", "probe0", "probe1", "weight0")
LABEL_COLUMNS = ("view", "probe", "error")
QUALITY_COLUMNS = ("view", "arm", "error")
DRAW_COLUMNS = ("view", "arm", "probes_sampled", "draws", "gpu_ns_median", "gpu_ns_min")
DRAW_HEADER_KEYS = ("tool", "mode", "renderer", "power_start", "power_end", "allow_battery", "order_seed", "warmup", "repeats",
                    "draws", "probes", "width", "height")
POSE_COLUMNS = ("eye_x", "eye_y", "eye_z", "target_x", "target_y", "target_z", "up_x", "up_y", "up_z")
ENGINE_POSE_HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy"
ENV_COLUMNS = ("k_x", "k_y", "k_z", "phase", "amp_r", "amp_g", "amp_b")


def write_choice(path: Any, choice: Dict[str, np.ndarray]) -> Path:
    """Writes the choice CSV (header view,samples,probe0,probe1,weight0; row k is view row k). Returns the path."""
    n = int(np.asarray(choice["samples"]).shape[0])
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(CHOICE_COLUMNS)
        for k in range(n):
            w.writerow([k, int(choice["samples"][k]), int(choice["probe0"][k]), int(choice["probe1"][k]),
                        f"{float(choice['weight0'][k]):.9f}"])
    return out


def read_choice(path: Any) -> Dict[str, np.ndarray]:
    """Reads a choice CSV written by write_choice. ValueError for a wrong header, views not 0..n-1 in order, samples other
    than 1 or 2, or a weight outside [0, 1]."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = tuple(next(reader, ()))
        rows = [r for r in reader if r]
    if header != CHOICE_COLUMNS:
        raise ValueError(f"{path}: header {header}, expected {CHOICE_COLUMNS}")
    if [int(r[0]) for r in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: views must be 0..{len(rows) - 1} in order")
    samples = np.array([int(r[1]) for r in rows], np.int64)
    weight = np.array([float(r[4]) for r in rows], np.float64)
    if not np.isin(samples, (1, 2)).all():
        raise ValueError(f"{path}: samples must be 1 or 2")
    if not ((weight >= 0.0) & (weight <= 1.0)).all():
        raise ValueError(f"{path}: weight0 must lie in [0, 1]")
    return {"samples": samples, "probe0": np.array([int(r[2]) for r in rows], np.int64),
            "probe1": np.array([int(r[3]) for r in rows], np.int64), "weight0": weight}


def read_label_errors(path: Any, views: int, probes: int) -> np.ndarray:
    """The tool's labels CSV (header view,probe,error) as a (views, probes) float64 array. ValueError unless every
    (view, probe) pair appears exactly once."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = tuple(next(reader, ()))
        rows = [r for r in reader if r and not r[0].startswith("#")]
    if header != LABEL_COLUMNS:
        raise ValueError(f"{path}: header {header}, expected {LABEL_COLUMNS}")
    out = np.full((int(views), int(probes)), np.nan, np.float64)
    for r in rows:
        v, p = int(r[0]), int(r[1])
        if not (0 <= v < views and 0 <= p < probes):
            raise ValueError(f"{path}: view {v} probe {p} outside {views} x {probes}")
        if not np.isnan(out[v, p]):
            raise ValueError(f"{path}: view {v} probe {p} appears twice")
        out[v, p] = float(r[2])
    if np.isnan(out).any():
        raise ValueError(f"{path}: some (view, probe) pairs are missing")
    return out


def read_quality_csv(path: Any, views: int, arms: Sequence[str]) -> Dict[str, np.ndarray]:
    """The tool's quality CSV (header view,arm,error): {arm: (views,) error array}. ValueError unless every (view, arm) pair of
    the asked arms appears exactly once, with a finite non-negative error, and nothing else appears."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = tuple(next(reader, ()))
        rows = [r for r in reader if r and not r[0].startswith("#")]
    if header != QUALITY_COLUMNS:
        raise ValueError(f"{path}: header {header}, expected {QUALITY_COLUMNS}")
    out = {a: np.full(int(views), np.nan, np.float64) for a in arms}
    for r in rows:
        v, arm, err = int(r[0]), r[1], float(r[2])
        if arm not in out or not (0 <= v < views):
            raise ValueError(f"{path}: row view {v} arm {arm} is not asked for")
        if not np.isnan(out[arm][v]):
            raise ValueError(f"{path}: view {v} arm {arm} appears twice")
        if not (np.isfinite(err) and err >= 0.0):
            raise ValueError(f"{path}: view {v} arm {arm} error {err} is not a finite non-negative number")
        out[arm][v] = err
    for arm in arms:
        if np.isnan(out[arm]).any():
            raise ValueError(f"{path}: arm {arm} misses {int(np.isnan(out[arm]).sum())} views")
    return out


def write_env(path: Any, env: Mapping[str, np.ndarray]) -> Path:
    """Writes the environment's coefficients (header ENV_COLUMNS, one wave per row). Returns the path."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(ENV_COLUMNS)
        for i in range(ENV_WAVES):
            w.writerow([f"{float(x):.9g}" for x in [*env["k"][i], env["phase"][i], *env["amp"][i]]])
    return out


def read_env(path: Any) -> Dict[str, np.ndarray]:
    """Reads the coefficients written by write_env. ValueError for another header or row count."""
    with open(path, encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = tuple(next(reader, ()))
        rows = [[float(x) for x in r] for r in reader if r]
    if header != ENV_COLUMNS or len(rows) != ENV_WAVES:
        raise ValueError(f"{path}: expected header {ENV_COLUMNS} and {ENV_WAVES} rows")
    arr = np.asarray(rows, np.float64)
    return {"k": arr[:, 0:3], "phase": arr[:, 3], "amp": arr[:, 4:7]}


def renderer_problem(header: Mapping[str, str], required: str) -> Any:
    """None when the renderer named in the header contains `required` (the RTX 3080), else what it says."""
    renderer = header.get("renderer", "")
    if required not in renderer:
        return f"renderer {renderer!r} does not contain {required!r}"
    return None


def read_draw_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """The tool's draw CSV: (header, rows). The '# key=value' lines are the header; then the columns of DRAW_COLUMNS. Each row
    is typed: view, probes_sampled and draws are int, the two times are float (nanoseconds per draw). ValueError on any
    other column layout or a row that does not parse."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with open(path, encoding="utf-8", newline="") as f:
        for line in f.read().splitlines():
            if line.startswith("#"):
                if "=" in line:
                    key, value = line[1:].split("=", 1)
                    header[key.strip()] = value.strip()
            elif line.strip():
                body.append(line)
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != DRAW_COLUMNS:
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(DRAW_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        try:
            rows.append({"view": int(r["view"]), "arm": r["arm"], "probes_sampled": int(r["probes_sampled"]),
                         "draws": int(r["draws"]), "gpu_ns_median": float(r["gpu_ns_median"]),
                         "gpu_ns_min": float(r["gpu_ns_min"])})
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"{path}: a row does not parse ({exc})") from exc
    return header, rows


def draw_header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, draws: int,
                         allow_battery: bool) -> List[str]:
    """Every header problem except the renderer (renderer_problem). Empty when the header is as asked."""
    missing = [k for k in DRAW_HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("draws", draws)):
        if str(header[key]).strip() != str(int(want)):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def check_draw_rows(rows: Sequence[Mapping[str, Any]], views: Sequence[int], arms: Sequence[str]) -> None:
    """ValueError unless the rows hold exactly one row for every (view, arm) asked for, and nothing else."""
    want = {(int(v), str(a)) for v in views for a in arms}
    got: Dict[Tuple[int, str], int] = {}
    for r in rows:
        key = (int(r["view"]), str(r["arm"]))
        got[key] = got.get(key, 0) + 1
    repeated = [k for k, n in got.items() if n > 1]
    if repeated:
        raise ValueError(f"repeated rows for {repeated[:4]}")
    extra = sorted(set(got) - want)
    if extra:
        raise ValueError(f"rows for (view, arm) not asked for: {extra[:4]}")
    missing = sorted(want - set(got))
    if missing:
        raise ValueError(f"{len(missing)} (view, arm) rows are missing, e.g. {missing[:4]}")


def read_tool_poses(path: Any) -> np.ndarray:
    """The engine's poses.csv (comment lines '#', header index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,...) as (N, 9) float64:
    eye, target and up of each pose, in index order (index must count 0..N-1). ValueError for another header, a gap in the
    index, or a non-finite number."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f.read().splitlines() if line.strip() and not line.startswith("#")]
    if not lines or not lines[0].startswith(ENGINE_POSE_HEADER):
        raise ValueError(f"{path}: header must start with {ENGINE_POSE_HEADER}")
    rows = list(csv.DictReader(lines))
    if not rows:
        raise ValueError(f"{path}: no pose rows")
    index = [int(r["index"]) for r in rows]
    if index != list(range(len(rows))):
        raise ValueError(f"{path}: the index column must count 0..{len(rows) - 1} in order")
    keys = ("px", "py", "pz", "tx", "ty", "tz", "ux", "uy", "uz")
    out = np.asarray([[float(r[k]) for k in keys] for r in rows], np.float64)
    if not np.isfinite(out).all():
        raise ValueError(f"{path}: a pose number is not finite")
    return out


def write_tool_poses(path: Any, poses: Any) -> Path:
    """Writes the tool's pose file: header eye_x..up_z, one row per pose in index order. Returns the path."""
    arr = np.asarray(poses, np.float64).reshape(-1, 9)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(POSE_COLUMNS)
        for row in arr:
            w.writerow([f"{float(x):.9g}" for x in row])
    return out


def agreement(baseline: Dict[str, np.ndarray], learned: Dict[str, np.ndarray]) -> float:
    """The share of views where the learned probe is the baseline's nearer probe (reported, never gated).
    ValueError for mismatched or empty choices."""
    a = np.asarray(baseline["probe0"])
    b = np.asarray(learned["probe0"])
    if a.shape != b.shape or a.size == 0:
        raise ValueError(f"choices must cover the same non-empty views, got {a.shape} and {b.shape}")
    return float(np.mean(a == b))


def direction_sums(view_values: Any, view_directions: Any, direction_ids: Any) -> np.ndarray:
    """Per-view values summed per shared cap direction id, in the order of direction_ids (the pooled statistic's
    input). A direction id with no view gets 0. ValueError for mismatched views or a non-finite value."""
    vals = np.asarray(view_values, np.float64).reshape(-1)
    dirs = np.asarray(view_directions, np.int64).reshape(-1)
    ids = np.asarray(direction_ids, np.int64).reshape(-1)
    if vals.shape != dirs.shape:
        raise ValueError(f"{vals.shape[0]} view values and {dirs.shape[0]} view directions")
    if not np.isfinite(vals).all():
        raise ValueError("a view value is not finite")
    position: Dict[int, int] = {int(d): i for i, d in enumerate(ids)}
    out = np.zeros(ids.shape[0], np.float64)
    for value, d in zip(vals, dirs):
        out[position[int(d)]] += value
    return out


def arm_names(seeds: List[int]) -> List[str]:
    """The timed arms of one run: the baseline, its A/A twin, one learned arm per seed, then the two ablations (reported)."""
    return ["baseline", "baseline_b", *[f"learned_seed{int(s)}" for s in seeds], *[f"ablation_{a}" for a in ABLATIONS]]
