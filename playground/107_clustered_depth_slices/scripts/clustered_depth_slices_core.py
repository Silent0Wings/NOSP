"""
Idea 107 (learned depth slicing of the camera-aligned light clusters): the gate sentence, its note and its GateSpec, the
depth slices, the cluster counts, the shading-aware cost, the labels, the constant, the degenerate-network checks, the ridge
model and the synthetic scene content. Numbers in, numbers out; numpy only, no import of another idea. Plan:
.ignore/implementation/plan_clustered_depth_slices.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC     the redesigned gate sentence (plan section 2, verbatim), its note and its GateSpec
    GAMMAS, BASELINE_GAMMA        the slicing family's grid (0.25 to 4, 25 values) and the logarithmic baseline (gamma 1)
    split_lights                  anisotropic synthetic lights: clusters on one side of the rig, elongated (seeded)
    split_train_views             synthetic training cameras on log-spaced shells around the rig (seeded)
    view_frame, to_view           camera frame and view-space coordinates (the tool uses the same formulas)
    surface_band                  the depth band where the mesh's surface is assumed (rig depth +- one unit radius)
    slice_edges, view_range       the depth slices of one view, and its near and far
    slice_range                   the first and last slice a light overlaps (binary search; the tool's rule)
    slice_shares                  the share of the surface band that each slice covers (sums to 1)
    light_tests                   light tests, empty, overfull and occupied clusters for one view and one slicing
    light_cost                    the cost of one slicing: light tests + kappa * shading proxy (plan section 3.4)
    lights_in_view                lights whose projected box overlaps the screen in front of the camera
    grid_costs, label_gamma       the cost on each grid gamma of one training view, and the cheapest gamma
    constant_gamma                the one gamma of the constant arm: the grid gamma with the least summed training cost
    camera_features, ridge_fit, predict_gamma   the small model: ridge regression of log(gamma) on the camera
    degenerate_gammas             the reason, if any, that a learned arm made no choice on the gate views
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim. REDESIGNED a third time on 2026-11-13 (owner round 51, item 5, after the third
# audit): tagged [ambigious] [need revision] for the owner to read; the flow runs only after a fable re-audit finds no S0 or S1.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distances 2, 4 and 8 times each mesh's unit radius, which is half its nearest far shell), "
        "taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled sum over views of the CPU time "
        "per view of the clustered binning with the learned depth slices / the same pooled sum with the best constant gamma "
        "(the grid gamma with the least summed cost over the training views, the cost stated in plan section 3.4) < 1, and "
        "the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109), resampled jointly "
        "across the tier's meshes, < 1. The verdict is INCOMPLETE, recorded BLOCKED, when on any mesh and seed the learned "
        "gamma is the same on every gate view (standard deviation of log gamma below 0.1) or sits at a grid end (0.25 or 4) "
        "on every gate view, when its light tests, empty clusters and overfull clusters equal the constant's on every gate "
        "view, or when the logarithmic slices leave fewer than 16 lights in view on any gate view. Per tier, a pooled A/A "
        "control (the constant binning timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of "
        "1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is "
        "INCOMPLETE, recorded BLOCKED. The logarithmic slices (gamma 1), the overfull and occupied clusters, the light tests, "
        "the lights per occupied cluster and idea 89's hole shares are reported only, never gated.")
DECLARED = ("Gate REDESIGNED 2026-11-13 (third re-audit), owner round 51 item 5; [ambigious] [need revision], not yet declared "
            "by the owner (plan_clustered_depth_slices.md section 2)")

UNITS_EXPECTED = 3

GAMMAS = tuple(float(round(g, 4)) for g in np.geomspace(0.25, 4.0, 25))  # 0.25 .. 4.0, log-spaced, 1.0 included
BASELINE_GAMMA = 1.0
GAMMA_MIN, GAMMA_MAX = GAMMAS[0], GAMMAS[-1]
DEGENERATE_STD = 0.1  # standard deviation of log gamma over the gate views below which the learned arm chose nothing

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_const", "<", 1.0), Criterion("ci_upper_vs_const", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the best constant gamma (the grid gamma with the least summed training cost: light tests plus the shading "
             "proxy) on the same views and lights",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (CPU binning time with the learned slices) / (CPU binning time with the constant gamma), with a "
          "percentile CI from resampling the shared cap direction ids jointly across the tier's meshes (idea 56's draws, "
          "10000, seed 20261109); the tier's pooled A/A control (the constant timed twice) is read before the gate; the "
          "degenerate-network checks (gamma spread, grid ends, identical counts, lights in view) end the run before a verdict; "
          "the logarithmic slices (gamma 1), the overfull and occupied clusters, the light tests, the lights per occupied "
          "cluster and idea 89's hole shares are reported, never gated")


# -- synthetic scene content (rule 9: seeded, drawn only in functions named split*) ----------------------------------

def _unit(v: np.ndarray) -> np.ndarray:
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def split_lights(seed: int, rig_centre: Sequence[float], count: int, unit_radius: float, clusters: int = 6) -> np.ndarray:
    """(count, 4) float64 rows x, y, z, radius. Anisotropic: the lights form `clusters` clumps on one side of the rig (a
    seeded main direction; the clumps 0.3 to 1.0 unit radii away), each clump stretched along its own seeded axis (standard
    deviation 0.35 unit radii) and thin across it (0.08). Radii uniform in [0.02, 0.08] * unit_radius. Deterministic for a
    seed. The depth of the clumps from a camera depends on the view direction, so the best slicing does too."""
    rng = np.random.default_rng(int(seed))
    centre = np.asarray(rig_centre, np.float64)
    radius = float(unit_radius)
    main = _unit(rng.normal(size=3))
    side = _unit(0.7 * main[None, :] + 0.3 * _unit(rng.normal(size=(int(clusters), 3))))
    centres = centre + side * (rng.uniform(0.3, 1.0, size=int(clusters)) * radius)[:, None]
    axes = _unit(rng.normal(size=(int(clusters), 3)))
    assign = rng.integers(0, int(clusters), size=int(count))
    along = rng.normal(0.0, 0.35 * radius, size=int(count))
    across = rng.normal(0.0, 0.08 * radius, size=(int(count), 3))
    positions = centres[assign] + along[:, None] * axes[assign] + across
    radii = rng.uniform(0.02, 0.08, size=int(count)) * radius
    return np.column_stack([positions, radii])


def split_train_views(seed: int, rig_centre: Sequence[float], count: int, unit_radius: float,
                      shell_range: Sequence[float] = (1.5, 9.0)) -> np.ndarray:
    """(count, 3) float64 camera positions in uniform directions, at distances log-uniform in shell_range (times the unit
    radius) around the rig centre. The cameras look at the rig centre. These train the model; they are never gate views.
    The default range covers the gate distances 2, 4 and 8 with margin, so the model does not extrapolate."""
    rng = np.random.default_rng(int(seed))
    centre = np.asarray(rig_centre, np.float64)
    direction = _unit(rng.normal(size=(int(count), 3)))
    lo, hi = float(shell_range[0]), float(shell_range[1])
    distance = np.exp(rng.uniform(np.log(lo), np.log(hi), size=int(count))) * unit_radius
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


def surface_band(camera: Sequence[float], target: Sequence[float], up: Sequence[float], rig_centre: Sequence[float],
                 unit_radius: float) -> Tuple[float, float]:
    """The depth band where the mesh's visible surface is assumed to lie: the depth of the rig centre along the view, plus
    and minus one unit radius (the mesh sits within about one unit radius of the rig). Used only to weight the shading proxy."""
    forward, _, _ = view_frame(camera, target, up)
    d0 = float(np.dot(np.asarray(rig_centre, np.float64) - np.asarray(camera, np.float64), forward))
    lo = max(d0 - float(unit_radius), 1e-3 * float(unit_radius))
    return lo, max(d0 + float(unit_radius), lo + 1e-6)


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


def slice_range(edges: np.ndarray, lo: np.ndarray, hi: np.ndarray, slices: int) -> Tuple[np.ndarray, np.ndarray]:
    """First and last slice index (inclusive) that each interval [lo, hi] overlaps: slice k overlaps when edges[k] <= hi and
    edges[k + 1] >= lo. Found by binary search, as the tool does. first > last means no slice."""
    lb = np.searchsorted(edges, lo, side="left")
    ub = np.searchsorted(edges, hi, side="right")
    return np.maximum(lb - 1, 0), np.minimum(ub - 1, slices - 1)


def slice_shares(edges: np.ndarray, band: Tuple[float, float]) -> np.ndarray:
    """The share of the surface band in each slice (sums to 1). A band the slices do not cover splits evenly."""
    b0, b1 = band
    overlap = np.clip(np.minimum(edges[1:], b1) - np.maximum(edges[:-1], b0), 0.0, None)
    total = float(overlap.sum())
    if total <= 0.0:
        return np.full(len(edges) - 1, 1.0 / (len(edges) - 1))
    return overlap / total


def _screen(lights: np.ndarray, tan_half_x: float, tan_half_y: float):
    """Per light: on_screen (in front of the camera and its projected box overlaps the screen), and the box in NDC (lo_x,
    hi_x, lo_y, hi_y), with the whole screen when the camera is inside its sphere."""
    x, y, z, r = lights[:, 0], lights[:, 1], lights[:, 2], lights[:, 3]
    inside = (z - r) <= 1e-6
    zc = np.maximum(z, 1e-6)
    lo_x = np.where(inside, -1.0, (x - r) / (zc * tan_half_x))
    hi_x = np.where(inside, 1.0, (x + r) / (zc * tan_half_x))
    lo_y = np.where(inside, -1.0, (y - r) / (zc * tan_half_y))
    hi_y = np.where(inside, 1.0, (y + r) / (zc * tan_half_y))
    front = (z + r) > 0.0
    on_screen = front & (hi_x >= -1.0) & (lo_x <= 1.0) & (hi_y >= -1.0) & (lo_y <= 1.0)
    return on_screen, lo_x, hi_x, lo_y, hi_y


def lights_in_view(view_lights: np.ndarray, tan_half_x: float, tan_half_y: float) -> int:
    """Lights whose projected box overlaps the screen [-1, 1] x [-1, 1] in front of the camera (the only lights binned)."""
    lights = np.asarray(view_lights, np.float64)
    return int(np.count_nonzero(_screen(lights, tan_half_x, tan_half_y)[0]))


def _membership(edges: np.ndarray, view_lights: np.ndarray, tiles_x: int, tiles_y: int, tan_half_x: float,
                tan_half_y: float) -> np.ndarray:
    """(slices, tiles) lights in each cluster for one slicing (lights off the screen are skipped)."""
    lights = np.asarray(view_lights, np.float64)
    z, r = lights[:, 2], lights[:, 3]
    on_screen, lo_x, hi_x, lo_y, hi_y = _screen(lights, tan_half_x, tan_half_y)
    slices_n = len(edges) - 1
    k0, k1 = slice_range(edges, z - r, z + r, slices_n)
    ks = np.arange(slices_n)
    slices = (ks[None, :] >= k0[:, None]) & (ks[None, :] <= k1[:, None]) & on_screen[:, None]
    ix_lo = np.clip(np.floor((lo_x + 1.0) * 0.5 * tiles_x), 0, tiles_x - 1)
    ix_hi = np.clip(np.floor((hi_x + 1.0) * 0.5 * tiles_x), 0, tiles_x - 1)
    iy_lo = np.clip(np.floor((lo_y + 1.0) * 0.5 * tiles_y), 0, tiles_y - 1)
    iy_hi = np.clip(np.floor((hi_y + 1.0) * 0.5 * tiles_y), 0, tiles_y - 1)
    tile_ix = np.tile(np.arange(tiles_x), tiles_y)  # tile t = iy * tiles_x + ix
    tile_iy = np.repeat(np.arange(tiles_y), tiles_x)
    tiles = ((tile_ix[None, :] >= ix_lo[:, None]) & (tile_ix[None, :] <= ix_hi[:, None]) &
             (tile_iy[None, :] >= iy_lo[:, None]) & (tile_iy[None, :] <= iy_hi[:, None]) & on_screen[:, None])
    # products of 0/1 matrices in float64 are exact at these sizes
    return np.rint(slices.astype(np.float64).T @ tiles.astype(np.float64)).astype(np.int64)


def light_tests(edges: np.ndarray, view_lights: np.ndarray, tiles_x: int, tiles_y: int, tan_half_x: float,
                tan_half_y: float, capacity: int) -> Dict[str, int]:
    """Light tests, empty, overfull and occupied clusters of one view. view_lights are rows x, y, z, r in view space. A light
    overlaps slice k when z + r >= edges[k] and z - r <= edges[k + 1], and the tiles of its projected box, clipped to the
    screen (the whole screen when the camera is inside its sphere). Lights off the screen, or behind the camera, are skipped:
    they cost and count nothing. tests = sum over lights of slices x tiles overlapped (= the cluster memberships); the clusters
    are slices x tiles, empty when no light is in them, overfull when more than capacity lights are, occupied otherwise."""
    counts = _membership(edges, view_lights, tiles_x, tiles_y, tan_half_x, tan_half_y)
    return {"tests": int(counts.sum()), "empty": int(np.count_nonzero(counts == 0)),
            "overfull": int(np.count_nonzero(counts > int(capacity))),
            "occupied": int(np.count_nonzero(counts > 0))}


def light_cost(edges: np.ndarray, view_lights: np.ndarray, tiles_x: int, tiles_y: int, tan_half_x: float,
               tan_half_y: float, capacity: int, band: Tuple[float, float], kappa: float) -> Dict[str, float]:
    """The cost of one slicing of one view (plan section 3.4): cost = tests + shading, where tests are the binning light tests
    (cluster memberships) and shading = kappa * sum over slices k of share_k * M_k, M_k = the memberships of slice k, share_k
    = the slice's share of the surface band. Each tile holds the same pixels, so a cluster's shading work is its lights times
    the pixels of its slice; a coarse slice holding many lights over the surface costs more. kappa = pixels per tile / the
    weight of one binning test in shading units (config binning_to_shading_ratio)."""
    counts = _membership(edges, view_lights, tiles_x, tiles_y, tan_half_x, tan_half_y)
    per_slice = counts.sum(axis=1).astype(np.float64)
    shading = float(kappa) * float(np.dot(slice_shares(edges, band), per_slice))
    tests = float(counts.sum())
    return {"tests": int(tests), "empty": int(np.count_nonzero(counts == 0)),
            "overfull": int(np.count_nonzero(counts > int(capacity))), "occupied": int(np.count_nonzero(counts > 0)),
            "shading": shading, "cost": tests + shading}


def grid_costs(view_lights: np.ndarray, unit_radius: float, slices: int, tiles_x: int, tiles_y: int, tan_half_x: float,
               tan_half_y: float, band: Tuple[float, float], kappa: float) -> np.ndarray:
    """The cost of one view on each grid gamma (same near and far for all of them)."""
    near, far = view_range(view_lights, unit_radius)
    return np.asarray([light_cost(slice_edges(near, far, g, slices), view_lights, tiles_x, tiles_y, tan_half_x, tan_half_y,
                                  0, band, kappa)["cost"] for g in GAMMAS], np.float64)


def label_gamma(view_lights: np.ndarray, unit_radius: float, slices: int, tiles_x: int, tiles_y: int,
                tan_half_x: float, tan_half_y: float, band: Tuple[float, float], kappa: float) -> float:
    """The grid gamma with the least cost on one training view (ties go to the lower gamma)."""
    return float(GAMMAS[int(np.argmin(grid_costs(view_lights, unit_radius, slices, tiles_x, tiles_y, tan_half_x, tan_half_y,
                                                 band, kappa)))])


def constant_gamma(summed_costs: Sequence[float]) -> float:
    """The constant arm's gamma: the grid gamma with the least cost summed over the training views (ties go lower)."""
    values = np.asarray(summed_costs, np.float64)
    if values.shape != (len(GAMMAS),):
        raise ValueError(f"constant_gamma needs one sum per grid gamma ({len(GAMMAS)}), got {values.shape}")
    return float(GAMMAS[int(np.argmin(values))])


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


def degenerate_gammas(gammas: Sequence[float], min_std: float = DEGENERATE_STD) -> Optional[str]:
    """The reason the learned gammas on the gate views made no choice, or None. No choice: all sit at a grid end, or the
    gammas are the same on every view (standard deviation of log gamma below min_std)."""
    g = np.asarray(gammas, np.float64)
    if g.size == 0 or not np.all(np.isfinite(g)):
        return "the learned gammas are empty or not finite"
    if np.all(g <= GAMMA_MIN) or np.all(g >= GAMMA_MAX):
        return f"the learned gamma sits at a grid end ({GAMMA_MIN if np.all(g <= GAMMA_MIN) else GAMMA_MAX}) on every gate view"
    if float(np.std(np.log(g))) < float(min_std):
        return f"the learned gamma is the same on every gate view (std of log gamma {float(np.std(np.log(g))):.4f})"
    return None


# -- per-direction sums (numbers in, numbers out) ----------------------------------------------------------------------

def direction_sums(values: Sequence[float], directions: Sequence[int], ids: Sequence[int]) -> np.ndarray:
    """Per shared direction id, the sum of the per-view values (one per view, in the order of `directions`)."""
    total = {int(i): 0.0 for i in ids}
    for value, direction in zip(values, directions):
        total[int(direction)] += float(value)
    return np.asarray([total[int(i)] for i in ids], np.float64)
