"""
Idea 113 (texture mip residency predicted from the camera path): the gate sentence, its GateSpec, the synthetic texture
patches and training camera path (split_*, fixed seeds), the needed mips, the residency plans and the small model. Numbers
in, numbers out; numpy only, no import of another idea. Plan: .ignore/implementation/plan_mip_residency_prefetch.md,
sections 2 and 3.

    GATE, DECLARED, GATE_SPEC          the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    split_textures                     the synthetic texture patches of one mesh (fixed seed)
    split_camera_path                  the synthetic training camera path (fixed seed)
    wanted_mips                        (views, textures) the mip whose texels match a pixel, -1 where not visible
    need_masks                         (views, textures, mips) bool: the one mip a view needs of each visible texture
    plan_residency                     (textures, mips) bool: greedy by score under a byte budget, deterministic ties
    missing_uploads                    the need masks that the residency plan does not hold
    pose_features, training_pairs      the 8 model inputs of a pose; (pose of view v-1, needs of view v) pairs
    init_model, train_model, predict   a one-hidden-layer tanh MLP, BCE, full-batch gradient descent
    direction_sums                     per-view values summed per direction id
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

BYTES_PER_TEXEL = 4  # RGBA8
UNITS_EXPECTED = 3

# The sentence of plan section 2, verbatim (proposed by the main session; the owner confirms it before any run). One string,
# split across literals only for line length.
GATE = ("for every size tier of idea 95 (T100k: 80k to 150k triangles, T250k: 200k to 300k, T500k: 400k to 600k), on idea "
        "96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking each "
        "mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the synchronous mip "
        "upload stall per view (the time, timed by idea 113's tool, of the mip levels the view needs that are not resident "
        "after the residency plan made from the camera path with the learned scores at the same byte budget as the "
        "baseline) / the same pooled sum for the previous-frame feedback residency (the plan made from the previous view's "
        "needed mips) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the baseline timed "
        "twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has "
        "fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image "
        "quality and missed texels are reported only.")
DECLARED = ("Gate PROPOSED 2026-11-13 by the main session, not yet confirmed by the owner "
            "(plan_mip_residency_prefetch.md section 2)")

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_baseline", "<", 1.0), Criterion("ci_upper_vs_baseline", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the previous-frame feedback residency at the same byte budget (the plan made from the previous view's needed "
             "mips), its synchronous upload stall timed by the same tool",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned residency stall) / (feedback residency stall), with a percentile CI from resampling the "
          "shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's "
          "pooled A/A control (baseline_b stall / baseline stall) is read before the gate; the missed shares and the "
          "prefetch bytes are reported, never gated")


# -- synthetic content (fixed seeds) --------------------------------------------------------------------------------------

def mip_sides(base_side: int, mips: int) -> np.ndarray:
    """Side in texels of each mip level (level 0 is the base), int64."""
    return np.array([base_side >> m for m in range(mips)], np.int64)


def mip_bytes(base_side: int, mips: int) -> np.ndarray:
    """Bytes of each mip level, RGBA8, float64 of length `mips`."""
    sides = mip_sides(base_side, mips).astype(np.float64)
    return sides * sides * BYTES_PER_TEXEL


def split_textures(seed: int, count: int, box_min: Sequence[float], box_max: Sequence[float],
                   size_range: Sequence[float]) -> Dict[str, np.ndarray]:
    """Synthetic texture patches: centres uniform in the box, world sizes uniform in size_range. Fixed seed, so the same
    call gives the same patches on every machine."""
    rng = np.random.default_rng(seed)
    lo = np.asarray(box_min, np.float64)
    hi = np.asarray(box_max, np.float64)
    centres = lo + (hi - lo) * rng.random((count, 3))
    low, high = float(size_range[0]), float(size_range[1])
    sizes = low + (high - low) * rng.random(count)
    return {"centres": centres, "sizes": sizes}


def split_camera_path(seed: int, views: int, rig_centre: Sequence[float], radius: float) -> Tuple[np.ndarray, np.ndarray]:
    """A synthetic training camera path: an orbit around the rig with a slow random walk in angle. Returns (positions,
    forwards), both (views, 3); forwards are unit vectors pointing at the rig."""
    rng = np.random.default_rng(seed)
    t = np.arange(views, dtype=np.float64)
    theta = np.cumsum(rng.normal(0.01, 0.004, views)) + rng.uniform(0.0, 2.0 * np.pi)
    phi = 0.4 + 0.25 * np.sin(0.01 * t + rng.uniform(0.0, 2.0 * np.pi))
    dist = radius * (1.0 + 0.3 * np.sin(0.007 * t + rng.uniform(0.0, 2.0 * np.pi)))
    rig = np.asarray(rig_centre, np.float64)
    offset = np.stack([np.cos(theta) * np.cos(phi), np.sin(phi), np.sin(theta) * np.cos(phi)], axis=1)
    pos = rig + dist[:, None] * offset
    fwd = rig - pos
    fwd /= np.linalg.norm(fwd, axis=1, keepdims=True)
    return pos, fwd


# -- needs ----------------------------------------------------------------------------------------------------------------

def wanted_mips(pos: np.ndarray, fwd: np.ndarray, centres: np.ndarray, sizes: np.ndarray, fovy_deg: float, height: int,
                base_side: int, mips: int) -> np.ndarray:
    """(views, textures) int64: the mip whose texel size matches one pixel at the texture's distance, clipped to 0..mips-1;
    -1 where the texture's centre is not in the view (in front, and within 1.25 times the half field of view)."""
    d = centres[None, :, :] - pos[:, None, :]
    dist = np.maximum(np.linalg.norm(d, axis=2), 1e-12)
    dot = np.einsum("vtk,vk->vt", d, fwd)
    visible = (dot > 0.0) & (dot / dist >= np.cos(np.radians(0.625 * fovy_deg)))
    pixel_world = dist * 2.0 * np.tan(np.radians(fovy_deg) / 2.0) / float(height)
    texel_world = np.asarray(sizes, np.float64)[None, :] / float(base_side)
    level = np.clip(np.round(np.log2(pixel_world / texel_world)), 0, mips - 1).astype(np.int64)
    return np.where(visible, level, -1)


def need_masks(wanted: np.ndarray, mips: int) -> np.ndarray:
    """(views, textures, mips) bool: True at the one mip each visible texture needs in each view."""
    levels = np.arange(mips, dtype=np.int64)
    return wanted[:, :, None] == levels[None, None, :]


# -- residency ------------------------------------------------------------------------------------------------------------

def plan_residency(score: np.ndarray, bytes_per_mip: Sequence[float], budget_bytes: float) -> np.ndarray:
    """(textures, mips) bool: the entries kept resident. Greedy by score, highest first; ties go to the coarser mip (the
    cheaper one), then to the lower texture index. Scores of zero or less are never kept; an entry that does not fit the
    budget is skipped and the next one tried."""
    score = np.asarray(score, np.float64)
    tex_idx, mip_idx = np.indices(score.shape)
    flat = score.ravel()
    order = np.lexsort((tex_idx.ravel(), -mip_idx.ravel(), -flat))
    cost = np.broadcast_to(np.asarray(bytes_per_mip, np.float64)[None, :], score.shape).ravel()
    resident = np.zeros(score.size, bool)
    used = 0.0
    for i in order:
        if flat[i] <= 0.0:
            break
        if used + cost[i] <= budget_bytes:
            resident[i] = True
            used += cost[i]
    return resident.reshape(score.shape)


def missing_uploads(need: np.ndarray, resident: np.ndarray) -> np.ndarray:
    """(textures, mips) bool: the mips a view needs that the residency plan does not hold. These are the timed uploads."""
    return np.asarray(need, bool) & ~np.asarray(resident, bool)


# -- model ----------------------------------------------------------------------------------------------------------------

def pose_features(pos: np.ndarray, fwd: np.ndarray, rig_centre: Sequence[float], radius: float) -> np.ndarray:
    """(poses, 8): the unit offset from the rig (3), log of distance over radius (1), the forward vector (3), a bias of 1."""
    rel = np.asarray(pos, np.float64) - np.asarray(rig_centre, np.float64)
    dist = np.maximum(np.linalg.norm(rel, axis=1, keepdims=True), 1e-12)
    unit = rel / dist
    log_d = np.log(dist / float(radius))
    return np.concatenate([unit, log_d, np.asarray(fwd, np.float64), np.ones((rel.shape[0], 1))], axis=1)


def training_pairs(pos: np.ndarray, fwd: np.ndarray, need: np.ndarray, rig_centre: Sequence[float],
                   radius: float) -> Tuple[np.ndarray, np.ndarray]:
    """Pairs (features of the pose of view v-1, needs of view v) for v = 1..V-1. Targets are (V-1, textures * mips), in the
    row-major order of the (textures, mips) plan."""
    views = need.shape[0]
    x = pose_features(pos[:-1], fwd[:-1], rig_centre, radius)
    y = np.asarray(need[1:], np.float64).reshape(views - 1, -1)
    return x, y


def init_model(seed: int, inputs: int, hidden: int, outputs: int) -> Dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    return {"w1": rng.normal(0.0, 1.0 / np.sqrt(inputs), (inputs, hidden)), "b1": np.zeros(hidden),
            "w2": rng.normal(0.0, 1.0 / np.sqrt(hidden), (hidden, outputs)), "b2": np.zeros(outputs)}


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def _forward(model: Mapping[str, np.ndarray], x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    h = np.tanh(x @ model["w1"] + model["b1"])
    z = h @ model["w2"] + model["b2"]
    return h, z


def train_model(x: np.ndarray, y: np.ndarray, seed: int, hidden: int, epochs: int,
                lr: float) -> Tuple[Dict[str, np.ndarray], List[float]]:
    """Full-batch gradient descent on the BCE loss, summed over outputs and averaged over samples. Returns the weights and
    the loss before each epoch."""
    model = init_model(seed, x.shape[1], hidden, y.shape[1])
    n = float(x.shape[0])
    losses: List[float] = []
    for _ in range(int(epochs)):
        h, z = _forward(model, x)
        p = _sigmoid(z)
        eps = 1e-12
        losses.append(float(-np.mean(np.sum(y * np.log(p + eps) + (1.0 - y) * np.log(1.0 - p + eps), axis=1))))
        dz = (p - y) / n
        dh = (dz @ model["w2"].T) * (1.0 - h * h)
        grads = {"w2": h.T @ dz, "b2": dz.sum(axis=0), "w1": x.T @ dh, "b1": dh.sum(axis=0)}
        for key, g in grads.items():
            model[key] = model[key] - lr * g
    return model, losses


def predict(model: Mapping[str, np.ndarray], x: np.ndarray) -> np.ndarray:
    """Sigmoid outputs, (poses, textures * mips)."""
    return _sigmoid(_forward(model, x)[1])


# -- sums -----------------------------------------------------------------------------------------------------------------

def direction_sums(values: np.ndarray, direction_index: np.ndarray, count: int) -> np.ndarray:
    """Per-view values summed into their direction (index into the direction ids), length `count`."""
    out = np.zeros(count, np.float64)
    np.add.at(out, np.asarray(direction_index, np.int64), np.asarray(values, np.float64))
    return out
