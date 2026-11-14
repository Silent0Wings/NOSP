"""
Idea 122 (pooled region masks now, the exact mask once it is ready): the gate sentence, its note, its GateSpec, the pool's
region centres and region masks, the pooled region a frame draws, the frame time, the degeneracy guard, the unearned mark,
the memory figure (reported only), the arm names, the tool's arguments and the binary layouts the tool reads. Numbers in,
numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 101's query_core does).
Plan: .ignore/implementation/plan_occlusion_pooled_masks_async.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC        the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier;
                                     the memory figure is reported, not gated)
    split_pool_centres               the pool's region centres and radii (the only random draws of this file)
    region_points, region_points_all the k camera points of one region, and of every region in order
    region_mask, pool_masks          the cell mask of one region, and of every region: the union of the walk over its points
    choose_pooled                    the pooled region a frame draws (the nearest ball that holds the camera, else the nearest centre)
    frame_time, frame_sums           per frame the larger of CPU and GPU time, summed into the shared sorted path ids
    degenerate                       the guard: the network must decide something (plan section 2)
    unearned                         the mark: a PASS is unearned where the budget-matched distance rule is at least as fast
    memory_ratio                     the resident bytes of an arm over those of the baseline (reported only)
    arm_names                        the arms of one run (full, backface, backface_b, then four per seed)
    net_tokens, pool_tokens          the '--onnx-arm' and '--pool' tokens (one network and one pool file per seed)
    pool_bytes, centre_bytes         the binary files the tool reads (plan section 3)
    FRAME_COLUMNS, PATH_COLUMNS      the frame CSV and the camera path CSV layouts (the tool writes exactly FRAME_COLUMNS)
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). REDESIGNED: owner round 51
# items 5 and 6 (the union rule is dropped; the baseline is exact back-face culling); tagged [ambigious] [need revision].
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on 8 camera paths per mesh of 240 frames (idea 99's "
        "split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the "
        "pooled sum over frames of the frame time (the larger of the frame's CPU time on the render thread and its GPU draw "
        "time, each for one draw of the frame, the inference running on a second thread and never waited for) of the "
        "pooled-then-async arm (the pooled mask until its exact mask is ready, then the exact mask alone) / that of exact "
        "back-face culling at the camera point, per frame (idea 121's rule, drawn on the same paths and timed in the same "
        "rounds) < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled "
        "jointly across the tier's meshes, < 1; per tier, a pooled A/A control (the back-face arm drawn twice) must have a CI "
        "half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a "
        "tier has fewer than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing on any mesh and seed "
        "(its exact masks are the same on every frame of that mesh, or keep or drop every cell on every frame, or equal the "
        "pooled masks on every frame). Holes are not computed in this design.")
DECLARED = ("REDESIGNED 2026-11-13, owner round 51 items 5 and 6 (main-session reading); [ambigious] [need revision] "
            "(plan_occlusion_pooled_masks_async.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="exact back-face culling at the camera point, per frame (idea 121's rule), drawn on the same camera paths and "
             "timed in the same rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (pooled-then-async frame time) / (back-face frame time), with a percentile CI from resampling the 8 camera "
          "path ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control "
          "(backface_b / backface, the same statistic) is read before the gate. The memory figure (the arm's resident bytes over "
          "the baseline's), the pooled-only, exact-now and distance-rule arms, the share of frames by source, the age of the "
          "exact mask, the inference time and the mask counts are reported, never gated; the distance rule's PASS mark "
          "(unearned) is a mark, not a criterion")

# Region ball and pool (plan section 3). A region's k points: its centre and k - 1 points on a sphere of REGION_SPREAD x the
# radius around it, spread by a fixed Fibonacci lattice (no random draw).
REGION_POINTS = 7
REGION_SPREAD = 0.7
START_TRIES = 10000
GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))

ARMS_FIXED: Tuple[str, ...] = ("full", "backface", "backface_b")
SOURCES: Tuple[str, ...] = ("full", "pooled", "exact", "rule", "backface")
PATH_COLUMNS: Tuple[str, ...] = ("frame", "path", "x", "y", "z")
# The tool writes exactly these columns (cpp/src/nosp_x122_pooled_async.cpp, the header line in Run).
FRAME_COLUMNS: Tuple[str, ...] = ("frame", "path", "arm", "source", "cells_drawn", "triangles_drawn", "age", "mask_id",
                                  "differ_cells",
                                  "inference_ns", "cpu_ns", "gpu_ns_median", "gpu_ns_min", "resident_bytes")


# -- the pool (plan 3.2) ----------------------------------------------------------------------------------------------

def split_pool_centres(rig_centre: Sequence[float], distances: Sequence[float], cap_min_y: float, unit_radius: float,
                       covering_radius_rad: float, margin: float, seed: int, count: int = 100) -> np.ndarray:
    """(count, 4) float64 rows (x, y, z, radius): region centres (camera positions) inside the far shells and the cap, drawn
    by a fixed seed. The direction d = unit(centre - rig) keeps d.y >= cap_min_y + margin (margin is a clearance above the
    cap, in the unit direction's y); the distance is log-uniform in [min(distances), max(distances)]. The region radius is
    idea 79's covering radius at the centre's distance, covering_radius_rad x distance (idea 99's live ball, scale 1).
    unit_radius is checked as the network's unit (positive) and is not otherwise used here. The only random draws of this
    file are in this function (repo rule 9). ValueError on a bad rig, distance, cap, margin, radius or count."""
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    dist_all = np.asarray(distances, np.float64).reshape(-1)
    cap, clearance = float(cap_min_y), float(margin)
    radius_rad, unit = float(covering_radius_rad), float(unit_radius)
    if not (np.isfinite(rig).all() and dist_all.size and np.isfinite(dist_all).all() and (dist_all > 0.0).all()):
        raise ValueError("rig_centre must be finite and distances finite and positive")
    if not (-1.0 <= cap < 1.0 and 0.0 <= clearance and cap + clearance < 1.0):
        raise ValueError(f"cap_min_y {cap_min_y!r} and margin {margin!r} leave no direction above the cap")
    if not (0.0 < radius_rad < math.pi and np.isfinite(unit) and unit > 0.0):
        raise ValueError("covering_radius_rad must be in (0, pi) and unit_radius must be positive")
    if int(count) < 1:
        raise ValueError("count must be at least 1")
    lo, hi = float(dist_all.min()), float(dist_all.max())
    rng = np.random.default_rng(int(seed))
    out = np.zeros((int(count), 4), np.float64)
    for i in range(int(count)):
        direction = None
        for _ in range(START_TRIES):
            v = rng.normal(size=3)
            n = float(np.linalg.norm(v))
            if n > 0.0 and v[1] / n >= cap + clearance:
                direction = v / n
                break
        if direction is None:
            raise ValueError(f"no direction with y >= {cap + clearance} in {START_TRIES} draws")
        dist = math.exp(rng.uniform(math.log(lo), math.log(hi))) if hi > lo else lo
        pos = rig + dist * direction
        out[i] = (pos[0], pos[1], pos[2], radius_rad * dist)
    return out


def _spread_directions(k: int) -> np.ndarray:
    """(k - 1, 3) unit vectors spread over the sphere by a Fibonacci lattice; the same for every call (no random draw)."""
    m = int(k) - 1
    if m <= 0:
        return np.zeros((0, 3), np.float64)
    i = np.arange(m, dtype=np.float64) + 0.5
    z = 1.0 - 2.0 * i / m
    r = np.sqrt(np.maximum(0.0, 1.0 - z * z))
    phi = i * GOLDEN_ANGLE
    return np.column_stack([r * np.cos(phi), z, r * np.sin(phi)])


def region_points(centre: Sequence[float], radius: float, k: int = REGION_POINTS) -> np.ndarray:
    """(k, 3) camera points of one region: its centre, then k - 1 points on a sphere of REGION_SPREAD x radius around it.
    ValueError for k < 1, a non-finite centre or a radius that is not positive."""
    c = np.asarray(centre, np.float64).reshape(3)
    r = float(radius)
    if int(k) < 1 or not (np.isfinite(c).all() and np.isfinite(r) and r > 0.0):
        raise ValueError("a region needs k >= 1, a finite centre and a positive radius")
    return np.vstack([c[None, :], c[None, :] + (REGION_SPREAD * r) * _spread_directions(k)])


def region_points_all(centres: Any, k: int = REGION_POINTS) -> np.ndarray:
    """(P * k, 3) camera points of every region, region-major: region p's k points are rows p * k .. p * k + k - 1."""
    c = np.asarray(centres, np.float64)
    if c.ndim != 2 or c.shape[1] != 4 or c.shape[0] == 0:
        raise ValueError(f"centres must be a non-empty (P, 4) array, got {c.shape}")
    return np.vstack([region_points(row[:3], row[3], k) for row in c])


def region_mask(walk_fn: Any, centre: Sequence[float], radius: float, k: int = REGION_POINTS) -> np.ndarray:
    """(G,) bool: the cells kept by the walk at any of the region's k points (True = drawn). walk_fn maps (n, 3) camera
    positions to an (n, G) bool; the union covers the region (conservative). ValueError if walk_fn returns another shape."""
    kept = np.asarray(walk_fn(region_points(centre, radius, k)), bool)
    if kept.ndim != 2 or kept.shape[0] != int(k) or kept.shape[1] == 0:
        raise ValueError(f"walk_fn must return (k, G) for the k points, got {kept.shape}")
    return kept.any(axis=0)


def pool_masks(walk_fn: Any, centres: Any, k: int = REGION_POINTS) -> np.ndarray:
    """(P, G) bool: the region mask of every pooled region, from one batched walk over all the regions' points."""
    pts = region_points_all(centres, k)
    kept = np.asarray(walk_fn(pts), bool)
    if kept.ndim != 2 or kept.shape[0] != pts.shape[0] or kept.shape[1] == 0:
        raise ValueError(f"walk_fn must return ({pts.shape[0]}, G) for the points, got {kept.shape}")
    count = pts.shape[0] // int(k)
    return kept.reshape(count, int(k), kept.shape[1]).any(axis=1)


def choose_pooled(centres: Any, camera: Sequence[float]) -> int:
    """The pooled region a frame draws (plan section 3, one rule): the nearest region whose ball holds the camera; if no ball
    does, the single nearest centre. Returns the region index. centres is (P, 4): x, y, z, radius. Ties: lowest index. This is
    the rule of the C++ tool's PoolLookup."""
    c = np.asarray(centres, np.float64)
    cam = np.asarray(camera, np.float64).reshape(3)
    if c.ndim != 2 or c.shape[1] != 4 or c.shape[0] == 0:
        raise ValueError(f"centres must be a non-empty (P, 4) array, got {c.shape}")
    d = np.linalg.norm(c[:, :3] - cam, axis=1)
    order = np.argsort(d, kind="stable")
    inside = order[d[order] <= c[order, 3]]
    if inside.size:
        return int(inside[0])
    return int(order[0])


# -- frame time, sums, guard, mark (plan 2 and 3.4) -------------------------------------------------------------------

def frame_time(cpu_ns: Any, gpu_ns: Any, arm: str = "") -> np.ndarray:
    """Per frame, the larger of the render thread's CPU ns and the frame's GPU draw ns (float64), both for one draw. The
    inference runs on its own thread and is never added. ValueError on a shape mismatch, a value that is not finite, a
    negative CPU time or a non-positive GPU time."""
    c = np.asarray(cpu_ns, np.float64).reshape(-1)
    g = np.asarray(gpu_ns, np.float64).reshape(-1)
    if c.shape != g.shape:
        raise ValueError(f"arm {arm!r}: CPU {c.shape} and GPU {g.shape} differ")
    if not (np.isfinite(c).all() and np.isfinite(g).all() and (c >= 0.0).all() and (g >= 0.0).all()):
        raise ValueError(f"arm {arm!r}: a time is not finite or negative")
    return np.maximum(c, g)


def frame_sums(values: Sequence[float], path_ids: Sequence[int], ids: np.ndarray) -> np.ndarray:
    """(len(ids),) sums of `values` per path id, in the order of the sorted `ids`. A frame whose path is not in `ids`, or an
    id of `ids` with no frame, is a ValueError: the joint resample needs one shared set of path ids."""
    vals = np.asarray(values, np.float64).reshape(-1)
    pids = np.asarray(path_ids, np.int64).reshape(-1)
    ids = np.asarray(ids, np.int64).reshape(-1)
    if vals.shape != pids.shape:
        raise ValueError(f"{vals.size} values, {pids.size} path ids")
    if ids.size == 0 or not (np.diff(ids) > 0).all():
        raise ValueError("ids must be a non-empty, strictly increasing list of path ids")
    if not np.isfinite(vals).all():
        raise ValueError("a frame value is not finite")
    position = np.searchsorted(ids, pids)
    if (position >= ids.size).any() or (ids[np.minimum(position, ids.size - 1)] != pids).any():
        raise ValueError("a frame's path is not one of the shared path ids")
    if np.setdiff1d(ids, pids).size:
        raise ValueError("a shared path id has no frame on this mesh")
    return np.bincount(position, vals, ids.size)


def degenerate(mask_ids: Any, differ_cells: Any, cells_drawn: Any, groups: int) -> str:
    """'' when the network decides something, else the reason it does not (plan section 2: INCOMPLETE). One row per frame:
    mask_ids is the exact mask's id in use (-1 on a frame that drew the pooled mask only), differ_cells the cells where that
    exact mask differs from the frame's pooled mask, cells_drawn the cells the exact mask keeps. Only the frames that drew an
    exact mask are judged: the exact mask is the same on every such frame, or equals the pooled mask on every such frame, or
    keeps or drops every cell on every such frame, or no exact mask was ever ready -> the reason. ValueError for no frame, a
    shape mismatch or groups < 1."""
    ids = np.asarray(mask_ids, np.int64).reshape(-1)
    differ = np.asarray(differ_cells, np.int64).reshape(-1)
    cells = np.asarray(cells_drawn, np.int64).reshape(-1)
    if ids.size == 0 or ids.shape != differ.shape or ids.shape != cells.shape:
        raise ValueError(f"mask ids {ids.shape}, differing counts {differ.shape} and cell counts {cells.shape} must be one "
                         "non-empty row per frame")
    if int(groups) < 1:
        raise ValueError("groups must be at least 1")
    used = ids >= 0
    if not used.any():
        return "no exact mask was ready on any frame of the mesh"
    ids, differ, cells = ids[used], differ[used], cells[used]
    if np.unique(ids).size == 1:
        return "the exact mask is the same on every frame of the mesh"
    if (differ == 0).all():
        return "the exact mask equals the pooled mask on every frame of the mesh"
    if ((cells == 0) | (cells == int(groups))).all():
        return "the exact mask keeps or drops every cell on every frame of the mesh"
    return ""


def unearned(rule_median: float, gate_median: float) -> bool:
    """The mark (idea 104's rule, main-session reading): True when the budget-matched distance rule is at least as fast as the
    pooled-then-async arm (its pooled ratio to the back-face baseline is at or below the gate's). A PASS in such a tier is
    marked UNEARNED: the network made no choice the rule does not make too."""
    return bool(float(rule_median) <= float(gate_median))


# -- memory (reported only) -------------------------------------------------------------------------------------------

def memory_ratio(arm_bytes: float, base_bytes: float) -> float:
    """The arm's resident GPU bytes over the baseline's. Reported only (owner round 51, coordinator item 4). ValueError for
    a count that is not positive."""
    a, f = float(arm_bytes), float(base_bytes)
    if not (a > 0.0 and f > 0.0):
        raise ValueError("resident bytes must be positive")
    return a / f


# -- arms and tool arguments (plan section 3) -------------------------------------------------------------------------

def net_name(seed: Any) -> str:
    """The name a seed's network and pool file carry on the tool's command line (the arm names are built from it)."""
    return f"seed{int(seed)}"


def async_arm(seed: Any) -> str:
    """The gated arm of one seed: the pooled mask until the exact mask is ready, then the exact mask alone."""
    return f"pooled_async_{net_name(seed)}"


def pooled_arm(seed: Any) -> str:
    """The reported arm of one seed: the pooled mask only, never the exact mask."""
    return f"pooled_only_{net_name(seed)}"


def exact_arm(seed: Any) -> str:
    """The reported arm of one seed: idea 121's exact mask computed synchronously for the frame (for comparison)."""
    return f"exact_now_{net_name(seed)}"


def distance_arm(seed: Any) -> str:
    """The reported ablation of one seed: a distance rule in place of the network, with the same kept-cell budget (reported
    only)."""
    return f"distance_rule_{net_name(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool draws for every frame, in the tool's unit order: full, the back-face baseline and its A/A twin, then
    per seed the gated arm and its three reported arms."""
    out: List[str] = list(ARMS_FIXED)
    for s in seeds:
        out += [async_arm(s), pooled_arm(s), exact_arm(s), distance_arm(s)]
    return out


def net_tokens(nets: Mapping[Any, Tuple[Any, float]]) -> List[str]:
    """Flat '--onnx-arm' tokens, one per seed in seed order: NAME=ONNX:TAU, the network of idea 100 and its tau. The tool
    splits at the last ':' (a path carries a drive colon)."""
    out: List[str] = []
    for s in sorted(nets, key=lambda v: int(v)):
        path, tau = nets[s]
        out += ["--onnx-arm", f"{net_name(s)}={path}:{float(tau):.17g}"]
    return out


def pool_tokens(paths: Mapping[Any, Any]) -> List[str]:
    """Flat '--pool' tokens, one per seed in seed order: NAME=PATH of that seed's (regions, G) uint8 pool file. The name is the
    network's name, so each pool belongs to the --onnx-arm of the same name."""
    out: List[str] = []
    for s in sorted(paths, key=lambda v: int(v)):
        out += ["--pool", f"{net_name(s)}={paths[s]}"]
    return out


def pool_bytes(masks: Any) -> bytes:
    """The pool file the tool reads for one seed: uint8 (regions, G), row-major, little endian, no header; row p is the
    region of centre row p of the tool's --pool-centres file. ValueError for an empty array or a value other than 0 and 1."""
    m = np.asarray(masks)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] == 0:
        raise ValueError(f"pool masks must be a non-empty (regions, G) array, got {m.shape}")
    if not np.isin(m, (0, 1)).all():
        raise ValueError("the pool masks hold only 0 and 1")
    return np.ascontiguousarray(m, dtype=np.uint8).tobytes()


def centre_bytes(centres: Any) -> bytes:
    """The pool centres file the tool reads: float32 (regions, 4) x, y, z, radius, row-major, little endian, no header.
    ValueError for a bad shape, a non-finite value or a radius that is not positive."""
    c = np.asarray(centres, np.float64)
    if c.ndim != 2 or c.shape[1] != 4 or c.shape[0] == 0:
        raise ValueError(f"centres must be a non-empty (regions, 4) array, got {c.shape}")
    if not np.isfinite(c).all() or (c[:, 3] <= 0.0).any():
        raise ValueError("centres must be finite and every radius positive")
    return np.ascontiguousarray(c, dtype="<f4").tobytes()


def centroid_bytes(centroids: Any) -> bytes:
    """The group centroids file the tool reads for the distance rule: float32 (G, 3) x, y, z, row-major, little endian, no
    header; row g is idea 79's group g. ValueError for a bad shape or a non-finite value."""
    c = np.asarray(centroids, np.float64)
    if c.ndim != 2 or c.shape[1] != 3 or c.shape[0] == 0 or not np.isfinite(c).all():
        raise ValueError(f"centroids must be a finite non-empty (G, 3) array, got {c.shape}")
    return np.ascontiguousarray(c, dtype="<f4").tobytes()
