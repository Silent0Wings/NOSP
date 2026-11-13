"""
Idea 107 (learned depth slicing of the camera-aligned light clusters): the gate sentence, its note and its GateSpec, the
depth slices, the cluster counts, the labels, the ridge model and the synthetic scene content. Numbers in, numbers out;
numpy only, no import of another idea. Plan: .ignore/implementation/plan_clustered_depth_slices.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC     the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    GAMMAS, BASELINE_GAMMA        the slicing family's grid (0.5 to 2.0) and the logarithmic baseline (gamma 1)
    split_lights                  synthetic lights around the rig (seeded; rule 9: the only random draws)
    split_train_views             synthetic training cameras on shells around the rig (seeded)
    view_frame, to_view           camera frame and view-space coordinates (the tool uses the same formulas)
    slice_edges, view_range       the depth slices of one view, and its near and far
    light_tests                   light tests, empty and overfull clusters for one view and one slicing
    label_gamma                   the grid gamma with the fewest light tests on one training view
    camera_features, ridge_fit, predict_gamma   the small model: ridge regression of log(gamma) on the camera
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim. PROPOSED on 2026-11-13: the owner has not confirmed it, so no run is made.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's "
        "meshes of the pooled sum over views of the CPU time per view of the clustered binning with the learned depth slices "
        "/ the same pooled sum with the fixed logarithmic slices (gamma 1) < 1, and the upper end of its 95 % bootstrap CI "
        "over whole directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, "
        "a pooled A/A control (the logarithmic binning timed twice) must have a CI half-width of at most 0.5 % and a ratio "
        "within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the "
        "verdict is INCOMPLETE, recorded BLOCKED. Image quality and correctness are reported only, and so are the light "
        "tests, the empty clusters and the overfull clusters.")
DECLARED = ("Gate PROPOSED 2026-11-13 by the main session, not yet confirmed by the owner "
            "(plan_clustered_depth_slices.md section 2)")

UNITS_EXPECTED = 3

GAMMAS = tuple(round(0.5 + 0.1 * i, 1) for i in range(16))  # 0.5 .. 2.0
BASELINE_GAMMA = 1.0
GAMMA_MIN, GAMMA_MAX = GAMMAS[0], GAMMAS[-1]

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the fixed logarithmic depth slices (gamma 1, the usual exponential slicing) on the same views and lights",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (CPU binning time with the learned slices) / (CPU binning time with gamma 1), with a percentile CI "
          "from resampling the shared cap direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed "
          "20261109); the tier's pooled A/A control (gamma 1 timed twice) is read before the gate; the light tests, the "
          "empty and overfull clusters and idea 89's hole shares are reported, never gated")


# -- synthetic scene content (rule 9: seeded, drawn only in functions named split*) ----------------------------------

def split_lights(seed: int, rig_centre: Sequence[float], count: int, unit_radius: float) -> np.ndarray:
    """(count, 4) float64 rows x, y, z, radius: lights uniform in the ball of radius unit_radius around the rig centre,
    radii uniform in [0.02, 0.08] * unit_radius. Deterministic for a seed."""
    rng = np.random.default_rng(int(seed))
    centre = np.asarray(rig_centre, np.float64)
    direction = rng.normal(size=(int(count), 3))
    direction /= np.linalg.norm(direction, axis=1, keepdims=True)
    radius_frac = rng.uniform(0.0, 1.0, size=int(count)) ** (1.0 / 3.0)
    positions = centre + direction * (radius_frac * unit_radius)[:, None]
    radii = rng.uniform(0.02, 0.08, size=int(count)) * unit_radius
    return np.column_stack([positions, radii])


def split_train_views(seed: int, rig_centre: Sequence[float], count: int, unit_radius: float) -> np.ndarray:
    """(count, 3) float64 camera positions on shells of radius 1.0 to 3.0 * unit_radius around the rig centre. The
    cameras look at the rig centre. These train the model; they are never gate views."""
    rng = np.random.default_rng(int(seed))
    centre = np.asarray(rig_centre, np.float64)
    direction = rng.normal(size=(int(count), 3))
    direction /= np.linalg.norm(direction, axis=1, keepdims=True)
    distance = rng.uniform(1.0, 3.0, size=int(count)) * unit_radius
    return centre + direction * distance[:, None]


# -- frames, slices and cluster counts -------------------------------------------------------------------------------

def view_frame(camera: Sequence[float], target: Sequence[float], up: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(forward, right, up) unit vectors. When up is parallel to the view direction, the axis (1, 0, 0) replaces it."""
    cam = np.asarray(camera, np.float64)
    forward = np.asarray(target, np.float64) - cam
    forward /= np.linalg.norm(forward)
    up_v = np.asarray(up, np.float64)
    right = np.cross(forward, up_v)
    if np.linalg.norm(right) < 1e-9:
        right = np.cross(forward, np.array([1.0, 0.0, 0.0]))
    right /= np.linalg.norm(right)
    up_v = np.cross(right, forward)
    return forward, right, up_v


def to_view(points: np.ndarray, camera: Sequence[float], forward: np.ndarray, right: np.ndarray,
            up_v: np.ndarray) -> np.ndarray:
    """(n, 3) view-space x, y and depth z (along forward) of world points."""
    rel = np.asarray(points, np.float64)[:, :3] - np.asarray(camera, np.float64)
    return np.column_stack([rel @ right, rel @ up_v, rel @ forward])


def slice_edges(near: float, far: float, gamma: float, slices: int) -> np.ndarray:
    """The K + 1 depth edges z_k = near * (far / near) ** ((k / K) ** gamma). gamma 1 is the logarithmic slicing."""
    if not (near > 0.0 and far > near and gamma > 0.0 and slices >= 1):
        raise ValueError(f"slice_edges needs 0 < near < far, gamma > 0, slices >= 1 (got {near}, {far}, {gamma}, {slices})")
    k = np.arange(slices + 1, dtype=np.float64) / slices
    return near * (far / near) ** (k ** gamma)


def view_range(view_lights: np.ndarray, unit_radius: float) -> Tuple[float, float]:
    """near and far of one view from its lights (view-space rows x, y, z, r): near = max(0.05 * unit_radius, the smallest
    z - r), far = the largest z + r (a light is never cut off the far end). Guarded so that far > near."""
    z, r = view_lights[:, 2], view_lights[:, 3]
    near = max(0.05 * unit_radius, float(np.min(z - r)))
    far = float(np.max(z + r))
    if far <= near:
        far = near * 1.01
    return near, far


def light_tests(edges: np.ndarray, view_lights: np.ndarray, tiles_x: int, tiles_y: int, tan_half_x: float,
                tan_half_y: float, capacity: int) -> Dict[str, int]:
    """Light tests, empty clusters and overfull clusters of one view. view_lights are rows x, y, z, r in view space. A light
    overlaps the slice k when z + r >= edges[k] and z - r <= edges[k + 1], and the tiles of its projected bounding box (the
    whole screen when the camera is inside its sphere). tests = sum over lights of slices x tiles overlapped; the clusters
    are slices x tiles, empty when no light is in them, overfull when more than capacity lights are."""
    lights = np.asarray(view_lights, np.float64)
    x, y, z, r = lights[:, 0], lights[:, 1], lights[:, 2], lights[:, 3]
    k_lo, k_hi = edges[:-1], edges[1:]
    slices = ((z[:, None] + r[:, None]) >= k_lo[None, :]) & ((z[:, None] - r[:, None]) <= k_hi[None, :])
    inside = (z - r) <= 1e-6
    zc = np.maximum(z, 1e-6)
    lo_x = np.where(inside, -1.0, (x - r) / (zc * tan_half_x))
    hi_x = np.where(inside, 1.0, (x + r) / (zc * tan_half_x))
    lo_y = np.where(inside, -1.0, (y - r) / (zc * tan_half_y))
    hi_y = np.where(inside, 1.0, (y + r) / (zc * tan_half_y))
    ix_lo = np.clip(np.floor((lo_x + 1.0) * 0.5 * tiles_x), 0, tiles_x - 1)
    ix_hi = np.clip(np.floor((hi_x + 1.0) * 0.5 * tiles_x), 0, tiles_x - 1)
    iy_lo = np.clip(np.floor((lo_y + 1.0) * 0.5 * tiles_y), 0, tiles_y - 1)
    iy_hi = np.clip(np.floor((hi_y + 1.0) * 0.5 * tiles_y), 0, tiles_y - 1)
    tile_ix = np.tile(np.arange(tiles_x), tiles_y)  # tile t = iy * tiles_x + ix
    tile_iy = np.repeat(np.arange(tiles_y), tiles_x)
    tiles = ((tile_ix[None, :] >= ix_lo[:, None]) & (tile_ix[None, :] <= ix_hi[:, None]) &
             (tile_iy[None, :] >= iy_lo[:, None]) & (tile_iy[None, :] <= iy_hi[:, None]))
    per_light = slices.sum(axis=1).astype(np.int64) * tiles.sum(axis=1).astype(np.int64)
    counts = slices.astype(np.int64).T @ tiles.astype(np.int64)  # (slices, tiles): lights in each cluster
    return {"tests": int(per_light.sum()), "empty": int(np.count_nonzero(counts == 0)),
            "overfull": int(np.count_nonzero(counts > int(capacity)))}


def label_gamma(view_lights: np.ndarray, unit_radius: float, slices: int, tiles_x: int, tiles_y: int,
                tan_half_x: float, tan_half_y: float, capacity: int) -> float:
    """The grid gamma with the fewest light tests on one training view (ties go to the lower gamma)."""
    near, far = view_range(view_lights, unit_radius)
    tests = [light_tests(slice_edges(near, far, g, slices), view_lights, tiles_x, tiles_y, tan_half_x, tan_half_y,
                         capacity)["tests"] for g in GAMMAS]
    return float(GAMMAS[int(np.argmin(tests))])


# -- the small model -------------------------------------------------------------------------------------------------

def camera_features(cameras: np.ndarray, rig_centre: Sequence[float], unit_radius: float) -> np.ndarray:
    """(n, 5): unit(camera - rig) (3), log(|camera - rig| / unit_radius), and the bias 1.0."""
    rel = np.asarray(cameras, np.float64) - np.asarray(rig_centre, np.float64)
    dist = np.linalg.norm(rel, axis=1)
    unit = rel / np.maximum(dist, 1e-12)[:, None]
    return np.column_stack([unit, np.log(np.maximum(dist, 1e-12) / unit_radius), np.ones(len(rel))])


def ridge_fit(features: np.ndarray, target: np.ndarray, lam: float) -> np.ndarray:
    """Closed-form ridge regression weights; the bias (last column) is not penalised."""
    x = np.asarray(features, np.float64)
    y = np.asarray(target, np.float64)
    penalty = np.eye(x.shape[1]) * float(lam)
    penalty[-1, -1] = 0.0
    return np.linalg.solve(x.T @ x + penalty, x.T @ y)


def predict_gamma(weights: np.ndarray, features: np.ndarray) -> np.ndarray:
    """gamma = exp(features . weights), clipped to the grid's range."""
    return np.clip(np.exp(np.asarray(features, np.float64) @ np.asarray(weights, np.float64)), GAMMA_MIN, GAMMA_MAX)


# -- per-direction sums (numbers in, numbers out) ----------------------------------------------------------------------

def direction_sums(values: Sequence[float], directions: Sequence[int], ids: Sequence[int]) -> np.ndarray:
    """Per shared direction id, the sum of the per-view values (one per view, in the order of `directions`)."""
    total = {int(i): 0.0 for i in ids}
    for value, direction in zip(values, directions):
        total[int(direction)] += float(value)
    return np.asarray([total[int(i)] for i in ids], np.float64)
