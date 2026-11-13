"""
Idea 106 (a learned light list per screen tile from the camera position): the gate sentence, its note, its GateSpec, the
synthetic scene (lights and camera rows, fixed seeds), the screen tiles, the network features, the threshold rule and a
numpy reference of the tile frustum test. Numbers in, numbers out; numpy only, no import of another idea (only the engine's
gate_spec, as idea 97's pick_core does). Plan: .ignore/implementation/plan_tiled_light_lists.md sections 2, 3.1 to 3.3.

    GATE, DECLARED, GATE_SPEC     the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_lights, split_views     deterministic synthetic lights and camera rows (plan 3.2)
    tile_rects                    the screen tiles, row-major (plan 3.1)
    tile_features                 the 7 network inputs per (view, tile) (plan 3.3)
    choose_tau                    the largest tau whose learned list drops at most `budget` of the visible pairs (plan 3.3)
    reference_inside              numpy reference of the tile frustum test, for the tests (plan 3.1)
    write_cameras, write_lights   the CSV inputs of the tool (plan 3.5)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 89's held-out far cap "
        "views (cap_holdout at distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's "
        "meshes of the pooled sum over views of the CPU time per view of the tiled light list build (for each of the 256 "
        "screen tiles of 64 px on the 1024 x 1024 image, the learned list: the lights with keep_prob at or above tau tested "
        "exactly against the tile's frustum) / the same build by the exact per-tile frustum test of every light (the usual "
        "tiled light culling pass, on the same tile frusta) < 1, and the upper end of its 95 % bootstrap CI over whole "
        "directions (10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled "
        "A/A control (the exact baseline timed twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % "
        "of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is "
        "INCOMPLETE, recorded BLOCKED. Holes (lights the exact test keeps that the learned list skips) are reported only, "
        "as image quality.")
DECLARED = "PROPOSED 2026-11-13, not yet confirmed by the owner (plan_tiled_light_lists.md section 2)"

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact per-tile frustum test of every light (the usual tiled light culling pass, CPU, single thread), on the "
             "same tile frusta and the same held-out views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned list build) / (exact build), with a percentile CI from resampling the shared cap direction "
          "ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control "
          "(full_b / full, the same statistic) is read before the gate; the lights tested, the holes and the network "
          "inference time per view are reported, never gated")

# -- the fixed scene and the tile grid (plan 3.1 and 3.2) --------------------------------------------------------------

IMAGE_W = 1024
IMAGE_H = 1024
TILE = 64
LIGHTS = 128
FOVY_DEG = 45.0
SCENE_SEED = 20261106   # the one light set shared by every mesh
CALIB_SEED = 20261110   # calibration views (threshold only)
TRAIN_SEED = 20261111   # training views (labels of the network)


def split_lights(seed: int, count: int, centre: Sequence[float], region_radius: float) -> np.ndarray:
    """(count, 4) float32: x, y, z and radius of each synthetic point light, uniform in a ball of `region_radius` around
    `centre` (radius 2 % to 8 % of the region). Fixed seed, so every run has the same lights. ValueError for a bad count
    or radius."""
    if int(count) < 1 or not (float(region_radius) > 0.0):
        raise ValueError("count must be at least 1 and region_radius positive")
    rng = np.random.default_rng(int(seed))
    dirs = rng.normal(size=(int(count), 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    r = float(region_radius) * rng.uniform(0.0, 1.0, size=int(count)) ** (1.0 / 3.0)
    pos = np.asarray(centre, np.float64).reshape(3) + dirs * r[:, None]
    radius = float(region_radius) * rng.uniform(0.02, 0.08, size=int(count))
    return np.column_stack([pos, radius]).astype(np.float32)


def split_views(seed: int, count: int, centre: Sequence[float], distances: Sequence[float]) -> np.ndarray:
    """(count, 7) float64 camera rows px, py, pz, tx, ty, tz, fovy (degrees): a random direction from `centre`, a distance
    from the shells, the target at `centre`. Fixed seed. ValueError for no shell or a non-positive distance."""
    shells = np.asarray(distances, np.float64).reshape(-1)
    if shells.size == 0 or not (shells > 0.0).all():
        raise ValueError("distances must be a non-empty list of positive numbers")
    rng = np.random.default_rng(int(seed))
    dirs = rng.normal(size=(int(count), 3))
    dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
    d = shells[rng.integers(0, shells.size, size=int(count))]
    c = np.asarray(centre, np.float64).reshape(3)
    eye = c + dirs * d[:, None]
    target = np.broadcast_to(c, eye.shape)
    fovy = np.full((int(count), 1), FOVY_DEG)
    return np.column_stack([eye, target, fovy])


def tile_rects(width: int = IMAGE_W, height: int = IMAGE_H, tile: int = TILE) -> np.ndarray:
    """(T, 4) int64 pixel rectangles x0, y0, x1, y1 of the tiles, row-major (t = ty * tiles_across + tx). ValueError when the
    image is not a whole number of tiles."""
    if width % tile or height % tile:
        raise ValueError(f"the {width} x {height} image is not a whole number of {tile} px tiles")
    across, down = width // tile, height // tile
    out = np.zeros((across * down, 4), np.int64)
    for j in range(down):
        for i in range(across):
            out[j * across + i] = (i * tile, j * tile, (i + 1) * tile, (j + 1) * tile)
    return out


def tile_features(cameras: Any, rects: Any, width: int, height: int, centre: Sequence[float],
                  region_radius: float) -> np.ndarray:
    """(V, T, 7) float32 network inputs per camera row and tile: unit(eye - centre) (3), log(|eye - centre| / region_radius)
    (1), the tile centre u and v in [0, 1] (2), and 1.0 (bias). ValueError for an eye at the centre or a bad radius."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    rc = np.asarray(rects, np.int64).reshape(-1, 4)
    if not (float(region_radius) > 0.0):
        raise ValueError("region_radius must be positive")
    d = cam[:, :3] - np.asarray(centre, np.float64).reshape(3)
    r = np.linalg.norm(d, axis=1)
    if (r <= 0.0).any():
        raise ValueError("a camera eye lies at the scene centre, which has no direction")
    unit = d / r[:, None]
    logr = np.log(r / float(region_radius))
    u = (rc[:, 0] + rc[:, 2]) / 2.0 / float(width)
    v = (rc[:, 1] + rc[:, 3]) / 2.0 / float(height)
    feat = np.empty((cam.shape[0], rc.shape[0], 7), np.float64)
    feat[:, :, 0:3] = unit[:, None, :]
    feat[:, :, 3] = logr[:, None]
    feat[:, :, 4] = u[None, :]
    feat[:, :, 5] = v[None, :]
    feat[:, :, 6] = 1.0
    return feat.astype(np.float32)


def choose_tau(probs: Any, visible: Any, budget: float) -> float:
    """The largest tau whose learned list drops at most `budget` of the visible pairs over the calibration views.

    probs (V, T, L) are the keep probabilities, visible (V, T, L) bool the exact lists. A pair is dropped when its probability
    is below tau, so the dropped count is the number of visible probabilities below tau: it only grows with tau, and it
    changes only at a visible probability. The candidates are 0 and the visible probabilities, sorted ascending, and a binary
    search keeps the largest candidate whose dropped share is at most `budget`. Candidate 0 always qualifies. With no visible
    pair the largest probability is returned (every pair qualifies). ValueError for a negative budget or mismatched shapes."""
    p = np.asarray(probs, np.float64)
    vis = np.asarray(visible, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if p.ndim != 3 or p.shape != vis.shape:
        raise ValueError(f"probs {p.shape} and visible {vis.shape} must be the same (V, T, L) array")
    pv = np.sort(p[vis])
    total = int(pv.size)
    if total == 0:
        return float(p.max()) if p.size else 0.0
    allowed = float(budget) * total
    candidates = np.unique(np.concatenate([[0.0], pv]))
    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        dropped = int(np.searchsorted(pv, candidates[mid], side="left"))
        if dropped <= allowed:
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


def reference_inside(camera: Sequence[float], rects: Any, width: int, height: int, lights: Any) -> np.ndarray:
    """(T, L) bool reference of the tile frustum test of plan 3.1 for one camera row (px, py, pz, tx, ty, tz, fovy degrees):
    the four side planes through the eye, unit inward normals, and the conservative sphere test. Loops, for the tests only."""
    cam = np.asarray(camera, np.float64).reshape(7)
    rc = np.asarray(rects, np.int64).reshape(-1, 4)
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    eye, target = cam[:3], cam[3:6]
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.array([0.0, 1.0, 0.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    tan_y = np.tan(np.radians(cam[6]) / 2.0)
    tan_x = tan_y * float(width) / float(height)

    def ray(ndc_x: float, ndc_y: float) -> np.ndarray:
        return fwd + ndc_x * tan_x * right + ndc_y * tan_y * up

    def nx(px: float) -> float:
        return 2.0 * px / float(width) - 1.0

    def ny(py: float) -> float:
        return 1.0 - 2.0 * py / float(height)

    out = np.zeros((rc.shape[0], lt.shape[0]), bool)
    for t, (x0, y0, x1, y1) in enumerate(rc):
        corners = [ray(nx(x0), ny(y0)), ray(nx(x1), ny(y0)), ray(nx(x1), ny(y1)), ray(nx(x0), ny(y1))]
        mid = ray(nx((x0 + x1) / 2.0), ny((y0 + y1) / 2.0))
        normals = []
        for k in range(4):
            n = np.cross(corners[k], corners[(k + 1) % 4])
            n /= np.linalg.norm(n)
            if float(n @ mid) < 0.0:
                n = -n
            normals.append(n)
        for l, (cx, cy, cz, rad) in enumerate(lt):
            dvec = np.array([cx, cy, cz]) - eye
            out[t, l] = all(float(n @ dvec) >= -rad for n in normals)
    return out


def write_cameras(path: Any, cameras: Any) -> Path:
    """Writes the camera CSV the tool reads: header px,py,pz,tx,ty,tz,fovy, one row per camera. Returns the path."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["px,py,pz,tx,ty,tz,fovy"] + [",".join(f"{v:.9g}" for v in row) for row in cam]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def write_lights(path: Any, lights: Any) -> Path:
    """Writes the light CSV the tool reads: header x,y,z,radius, one row per light. Returns the path."""
    lt = np.asarray(lights, np.float64).reshape(-1, 4)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["x,y,z,radius"] + [",".join(f"{v:.9g}" for v in row) for row in lt]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def grid_shape(width: int = IMAGE_W, height: int = IMAGE_H, tile: int = TILE) -> Tuple[int, int]:
    """(tiles across, tiles down)."""
    return width // tile, height // tile
