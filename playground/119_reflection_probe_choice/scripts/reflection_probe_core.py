"""
Idea 119 (learned reflection probe choice per region from the camera position): the gate sentence, its note, its GateSpec,
the synthetic probe layout and colour atlas (split_*), the baseline blend rule, the measured labels, the learned choice, the
choice CSV the draw reads, and the agreement and direction sums. Numbers in, numbers out; numpy only, plus the engine's
gate_spec (as idea 97's pick_core does). No import of another idea here: idea 100's camera_features is loaded by run_flow.
Plan: .ignore/implementation/plan_reflection_probe_choice.md sections 2, 3.2 to 3.5.

    GATE, DECLARED, GATE_SPEC      the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_probes                   the probe layout, fixed seed (synthetic content, plan 3.2)
    split_probe_atlas              the probes' colour tiles, fixed seed (synthetic content, plan 3.2)
    baseline_choice                the nearest-containing blend rule (plan 3.3)
    label_from_errors              the measured best probe per training pose (plan 3.4)
    read_label_errors              the tool's labels CSV as a (V, P) array, every (view, probe) present once
    learned_choice                 one probe per view from the network's logits (plan 3.5)
    write_choice, read_choice      the view,samples,probe0,probe1,weight0 CSV the draw reads (plan 3.6)
    agreement                      the share of views where the learned probe is the baseline's nearer probe (reported)
    direction_sums                 per-view values summed per shared cap direction id (for the pooled statistic)
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: pooled median GPU time on "
        "the RTX 3080 of N = 512 repeated draws per timer query of the reflection-probe-choice network's frame (one probe "
        "sample per fragment, the probe chosen per region from the camera position) / that of the nearest-containing-probe "
        "blend baseline (two probe samples per fragment where two influence volumes overlap, else one), the median over the "
        "tier's meshes < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed "
        "twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has "
        "fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image "
        "quality and probe-choice agreement are reported only.")
DECLARED = "PROPOSED 2026-11-13, not yet confirmed by the owner (plan_reflection_probe_choice.md section 2)"

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the nearest-containing-probe blend rule (two probe samples where two influence volumes overlap, else one), "
             "drawn by idea 119's tool in the same rounds on the same far cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned probe frame) / (nearest-containing-probe blend frame), with a percentile CI from resampling "
          "the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the "
          "tier's pooled A/A control (baseline_b / baseline, the same statistic) is read before the gate; the probes sampled, "
          "the image error and the probe-choice agreement are reported, never gated")


# -- synthetic content (plan 3.2): random draws are allowed only inside split_* functions (rule 9) ------------------------

def split_probes(rig_centre: Any, unit_radius: float, count: int, seed: int) -> tuple:
    """The synthetic probe layout with a fixed seed. Positions are uniform in a cube of half-extent 0.6 unit radii around
    the rig centre; influence radii are uniform in [0.25, 0.5] unit radii. Returns (positions (P, 3), radii (P,)), float64.
    ValueError for count < 1 or a non-positive unit radius."""
    if int(count) < 1:
        raise ValueError(f"count must be at least 1, got {count}")
    radius = float(unit_radius)
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    rng = np.random.default_rng(int(seed))
    positions = rig + rng.uniform(-0.6, 0.6, size=(int(count), 3)) * radius
    radii = rng.uniform(0.25, 0.5, size=int(count)) * radius
    return positions, radii


def split_probe_atlas(count: int, size: int, seed: int) -> np.ndarray:
    """The probes' colour tiles with a fixed seed: each channel of each tile is the mean of three seeded plane waves, mapped
    to 0..255. Returns uint8 (size, count * size, 4), the tiles side by side (probe p is columns p*size .. (p+1)*size - 1),
    alpha 255. ValueError for count < 1 or size < 2."""
    if int(count) < 1 or int(size) < 2:
        raise ValueError(f"count must be at least 1 and size at least 2, got {count}, {size}")
    rng = np.random.default_rng(int(seed))
    axis = np.linspace(0.0, 1.0, int(size))
    uu, vv = np.meshgrid(axis, axis)
    tiles = np.zeros((int(count), int(size), int(size), 4), np.float64)
    for p in range(int(count)):
        for c in range(3):
            acc = np.zeros((int(size), int(size)), np.float64)
            for _ in range(3):
                kx, ky = rng.uniform(-3.0, 3.0, size=2)
                phase = rng.uniform(0.0, 2.0 * np.pi)
                acc += np.sin(2.0 * np.pi * (kx * uu + ky * vv) + phase)
            tiles[p, :, :, c] = 0.5 + 0.5 * acc / 3.0
        tiles[p, :, :, 3] = 1.0
    side_by_side = np.concatenate(list(tiles), axis=1)  # (size, count * size, 4)
    return np.round(side_by_side * 255.0).astype(np.uint8)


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


def label_from_errors(errors: Any) -> np.ndarray:
    """The measured best probe per training pose (plan 3.4): the argmin of the (V, P) image errors, ties to the lowest probe
    index. ValueError for a non-2-D array, no probe or a non-finite error."""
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


# -- files (plan 3.4, 3.6) ------------------------------------------------------------------------------------------------

CHOICE_COLUMNS = ("view", "samples", "probe0", "probe1", "weight0")
LABEL_COLUMNS = ("view", "probe", "error")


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
    """The arms of one run: the baseline, its A/A twin and one learned arm per seed."""
    return ["baseline", "baseline_b", *[f"learned_seed{int(s)}" for s in seeds]]
