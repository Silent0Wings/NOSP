"""
Idea 126 (free-view predictive cell masks with a bucket fallback): the gate sentence, its note and its GateSpec, the free-view
camera paths and the training and calibration poses, the pose features, the view buckets and their masks and range lists,
the nearest bucket, the motion extrapolation and the tolerance rule, the tau rule with its floor, the network-decides guard,
the unearned rule, the frame cost, the cost estimate, and the readers and writers of the tool's files. Numbers in, numbers
out; numpy only at import (torch is imported inside train_mask_net only). Imports no other idea (only the engine's gate_spec).
Plan: .ignore/implementation/plan_free_view_predictive_masks.md (sections 2, 3 and 4).

    GATE, DECLARED, GATE_SPEC         the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    split_free_poses                  training and calibration poses: positions on the shells, view directions within 45 degrees
    split_free_paths                  free-view camera paths: orbit at a fixed angle per frame and a rotation walk at a fixed speed
    split_bootstrap_draws             the path ids drawn for the joint bootstrap (idea 56's scheme, 10000 resamples)
    train_buckets                     k-means over (position, view direction) of the training poses into K buckets
    train_mask_net                    the small MLP (9 inputs, 2 x hidden, one sigmoid per cell), weighted BCE, early stop, ONNX
                                      and the weights file the tool uploads to the GPU
    write_net_weights, read_net_weights, net_forward   the weights file (X126NET1) and a numpy forward pass over it
    read_netcheck                     the tool's netcheck report (the GPU network against ONNX Runtime and a CPU pass)
    pose_features, bucket_features    the network's 9 inputs and the bucket space's 6 numbers per pose
    bucket_masks, constant_mask       the union of the visible cells per bucket; the one fixed mask of the constant arm
    leaf_order, ranges_in_order, bucket_range_bytes   the tree-order cell positions and the range lists the tool uploads
    nearest_bucket                    the bucket whose centre is nearest (position in unit radii + direction in radians)
    extrapolate_pose, within_tolerance  the pose H frames ahead from the last three poses, and the tolerance rule
    choose_tau                        the largest tau whose hole share stays within the budget, never below the floor
    network_problems                  the network-must-decide guard on the calibration poses (every problem, not the first)
    frame_cost, frame_sums            per frame max(CPU, GPU); per-path sums in the shared path-id order
    unearned_reason                   a PASS where the bucket-only arm or the constant mask is at least as fast as the predictive arm
    timing_rounds, timing_units, estimate_hours, estimate_mesh_seconds, write_probe_paths, budget_problem
                                      the cost estimate (a short probe of the tool on each mesh, scaled by its timed units) and
                                      the 6 h limit
    readers and writers               the poses, paths, tree, labels, bucket and frames files of the tool and of this flow
"""
from __future__ import annotations

import csv
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The gate, as in plan_free_view_predictive_masks.md section 2 (verbatim), except the A/A half-width limit: the owner loosened
# it from 0.5 % to 1 % (owner_decisions item 40, 2026-11-15, for idea 126 only).
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on 8 free-view camera paths per "
        "mesh (position and rotation, a fixed speed of 0.03 rad of orbit and 0.02 rad of rotation per frame, seeds drawn by "
        "`split_*`), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled per-frame cost of the "
        "predictive arm, max(render-thread CPU time of the frame: pose read, mask choice, range hand-over, submission; GPU draw "
        "time), over that of back-face culling at the camera with its own per-frame cull and index upload timed the same way, "
        "< 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled jointly "
        "across the tier's meshes, < 1. Per tier, a pooled A/A control (two identical back-face arms) must have a CI half-width "
        "of at most 1 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded BLOCKED; also INCOMPLETE if a tier has fewer "
        "than 3 meshes, the renderer is not the RTX 3080, or the network decides nothing (on any mesh and seed, on the "
        "calibration poses before any timing: the same mask everywhere, every removable cell kept, or every one dropped). A "
        "PASS where the bucket-only arm or the constant mask is at least as fast as the predictive arm (worst seed) is recorded "
        "unearned with the verdict kept. Holes (visible cells missing from the drawn mask, including from a stale prediction) "
        "are reported only.")
DECLARED = "declared 2026-11-15, owner_decisions item 40"

UNITS_EXPECTED = 3            # the tiers of idea 95: T100k, T250k, T500k
CI_LEVEL = 0.95               # the percentile bootstrap level of the gate's CI
TAU_FLOOR = 1e-4              # tau is never below this (audit TEST-02: idea 100's tau collapsed to 2.6e-6)
HOLE_BUDGET = 1e-3            # the hole share allowed on the calibration poses when tau is chosen (0.1 %)
BUDGET_HOURS = 6.0            # the estimate above this ends the run INCOMPLETE, BLOCKED
DIR_WEIGHT = 1.0              # bucket distance: one radian of view direction counts as one unit radius of position
# [ambigious] [need revision]: DIR_WEIGHT and the nearest-bucket rule are this flow's; the tool must use the same rule.
BUCKET_ITERATIONS = 30        # k-means sweeps
MAX_START_TRIES = 10000       # tries to draw a direction above the cap
STEP_TRIES = 16               # tries to take one orbit step that stays above the cap
DISTANCE_STEP_LOG = 0.02      # the log-distance walk per frame (idea 99's step)
HEADING_STEP = 0.5            # the rotation walk's heading change per frame (radians, standard deviation)
PITCH_LIMIT_DEG_DEFAULT = 60.0
PHASE_TOLERANCE = 0.05        # phases.csv: the phase sum within 5 % of the gated CPU mean per frame, else INVALID
NET_MAGIC = b"X126NET1"       # the weights file the tool uploads to the GPU (cpp/src/x126_net.hpp states the layout)
NET_INPUTS = 9
NETCHECK_TOLERANCE = 1e-4     # the GPU network against ONNX Runtime and torch: largest probability difference allowed
INFERENCE_MODE = "gpu_compute"  # the tool's header line `inference`: the mask network runs in a compute shader
WORLD_UP = np.array([0.0, 1.0, 0.0], np.float64)

POSE_COLUMNS: Tuple[str, ...] = ("pose", "x", "y", "z", "dx", "dy", "dz")
PATH_COLUMNS: Tuple[str, ...] = ("frame", "path", "x", "y", "z", "dx", "dy", "dz")
FRAME_COLUMNS: Tuple[str, ...] = ("frame", "path", "arm", "source", "cells_drawn", "triangles_drawn", "ranges", "pred_age",
                                  "pred_hit", "cpu_frame_ns", "gpu_ns_median", "gpu_ns_min", "holes_cells", "resident_bytes")
PHASE_COLUMNS: Tuple[str, ...] = ("mesh", "seed", "arm", "event", "n_events", "lookup_ns", "traverse_ns", "features_ns",
                                  "infer_ns", "decide_ns", "upload_ns", "sync_ns", "submit_ns", "gpu_draw_ns",
                                  "gpu_compute_ns", "cpu_total_ns", "gpu_total_ns", "n_infer_calls", "n_draw_calls",
                                  "bytes_uploaded", "alloc_count")
# Every time column is a MEAN PER FRAME of the tool's profile pass (ns). infer_ns is the CPU side of the GPU inference (its
# submission); gpu_compute_ns is its GPU time (plus the draw-list pass on a hit frame).
PHASE_NS_COLUMNS: Tuple[str, ...] = ("lookup_ns", "traverse_ns", "features_ns", "infer_ns", "decide_ns", "upload_ns", "sync_ns",
                                     "submit_ns", "gpu_draw_ns", "gpu_compute_ns", "cpu_total_ns", "gpu_total_ns")
# The CPU phases of one frame: together they are the frame's CPU time (the draw submission included).
PHASE_SUM_COLUMNS: Tuple[str, ...] = ("lookup_ns", "traverse_ns", "features_ns", "infer_ns", "decide_ns", "upload_ns", "sync_ns",
                                      "submit_ns")
PHASE_INT_COLUMNS: Tuple[str, ...] = ("n_events", "alloc_count")
# per-frame means written by the tool as decimals (0.642 draw calls per frame): floats, not counts (fixed 2026-11-17)
PHASE_MEAN_COLUMNS: Tuple[str, ...] = ("n_infer_calls", "n_draw_calls", "bytes_uploaded")
PHASE_EVENTS: Tuple[str, ...] = ("all", "hit", "fallback")
HEADER_KEYS: Tuple[str, ...] = ("tool", "mode", "renderer", "power_start", "power_end", "order_seed", "warmup", "repeats",
                                "draws", "compute_reps", "inference", "rounds_run", "horizon", "tol_pos", "tol_deg",
                                "triangles", "cells", "seconds", "load_seconds", "label_seconds", "loop_seconds")

BACKFACE = "backface"
BACKFACE_B = "backface_b"
BUCKET_ARM = "bucket_only"
CONSTANT_ARM = "constant"
ORACLE_ARM = "oracle"
# Which frame sources each arm family may report (the tool's `source` column).
ARM_SOURCES: Mapping[str, frozenset] = {
    "backface": frozenset({"backface"}),
    "bucket_only": frozenset({"bucket"}),
    "predictive": frozenset({"exact", "bucket"}),
    "constant": frozenset({"constant"}),
    "oracle": frozenset({"oracle"}),
}

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    # [ambigious] [need revision]: model_scored=True as in idea 125; the integrity check may ask for recorded predictions.
    model_scored=True,
    baseline="back-face culling at the camera with its own per-frame cull and index upload, timed the same way (arm backface, "
             "and its A/A twin backface_b)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled per-frame cost ratio (predictive arm) / (back-face arm), with a percentile CI from resampling the 8 path ids "
          "jointly across the tier's meshes (10000, seed 20261109); the tier's pooled A/A control (backface_b / backface, the "
          "same statistic) is read before the gate; the bucket-only arm, the constant mask, the oracle, the holes, the hit rate "
          "and the phase split are reported, never gated. The predictive arm's network runs on the GPU (compute shader, the mask "
          "and the draw list stay on the GPU); its GPU time per frame is its compute passes plus its draw, so the inference is "
          "inside the gated time")


# -- names of the arms -----------------------------------------------------------------------------------------------------

def pred_arm(seed: Any) -> str:
    """The predictive arm of one network seed (the tool's arm name)."""
    return f"predictive_seed{int(seed)}"


def net_token(seed: Any) -> str:
    """The name of one network in the tool's --net flag (the tool's arm is predictive_<name>)."""
    return f"seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool times for every frame, in order: the back-face arm and its A/A twin, the bucket-only arm, the
    predictive arm of each seed, the constant mask and the oracle."""
    return [BACKFACE, BACKFACE_B, BUCKET_ARM] + [pred_arm(s) for s in seeds] + [CONSTANT_ARM, ORACLE_ARM]


def arm_family(arm: str) -> str:
    if arm.startswith("predictive_"):
        return "predictive"
    if arm.startswith(BACKFACE):
        return "backface"
    return arm


# -- camera geometry -------------------------------------------------------------------------------------------------------

def _poses(poses: Any) -> np.ndarray:
    arr = np.asarray(poses, np.float64)
    if arr.ndim != 2 or arr.shape[1] != 6 or arr.shape[0] == 0 or not np.isfinite(arr).all():
        raise ValueError(f"poses must be a non-empty finite (n, 6) array, got {arr.shape}")
    return arr


def _unit_rows(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v, axis=1)
    if (n <= 0.0).any():
        raise ValueError("a view direction has zero length")
    return v / n[:, None]


def _up_vectors(d: np.ndarray) -> np.ndarray:
    """The unit up vector of each unit view direction: world up projected off the view; straight down or up views use z."""
    up = WORLD_UP[None, :] - (d @ WORLD_UP)[:, None] * d
    alt = np.array([0.0, 0.0, 1.0])[None, :] - d[:, 2:3] * d
    n = np.linalg.norm(up, axis=1)
    up = np.where(n[:, None] > 1e-9, up, alt)
    m = np.linalg.norm(up, axis=1)
    if (m <= 1e-9).any():
        raise ValueError("a view direction has no up vector")
    return up / m[:, None]


def pose_features(poses: Any, rig_centre: Sequence[float], unit_radius: float) -> np.ndarray:
    """(n, 9) float32, the network's inputs: (position - rig centre) / unit radius (3), the unit view direction (3), the unit
    up vector (3). poses is (n, 6): x, y, z, dx, dy, dz. ValueError for a non-positive unit radius."""
    p = _poses(poses)
    if not float(unit_radius) > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius!r}")
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    d = _unit_rows(p[:, 3:6])
    rel = (p[:, :3] - rig[None, :]) / float(unit_radius)
    return np.hstack([rel, d, _up_vectors(d)]).astype(np.float32)


def bucket_features(poses: Any, rig_centre: Sequence[float], unit_radius: float) -> np.ndarray:
    """(n, 6) float64, the bucket space: (position - rig centre) / unit radius (3) and the unit view direction (3)."""
    p = _poses(poses)
    if not float(unit_radius) > 0.0:
        raise ValueError(f"unit_radius must be positive, got {unit_radius!r}")
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    d = _unit_rows(p[:, 3:6])
    return np.hstack([(p[:, :3] - rig[None, :]) / float(unit_radius), d])


def _bucket_distance(x: np.ndarray, c: np.ndarray) -> np.ndarray:
    """(n, k): position distance in the bucket space's units plus DIR_WEIGHT times the angle between view directions."""
    dp = np.linalg.norm(x[:, None, :3] - c[None, :, :3], axis=2)
    ang = np.arccos(np.clip(x[:, 3:] @ c[:, 3:].T, -1.0, 1.0))
    return dp + DIR_WEIGHT * ang


def nearest_bucket(centres: Any, query: Sequence[float]) -> int:
    """The index of the bucket whose centre is nearest to one bucket-space point (bucket_features of a pose). Ties go to the
    lower index. ValueError on a shape mismatch."""
    c = np.asarray(centres, np.float64)
    q = np.asarray(query, np.float64).reshape(1, -1)
    if c.ndim != 2 or c.shape[1] != 6 or q.shape[1] != 6 or c.shape[0] == 0:
        raise ValueError(f"centres must be (K, 6) and the query 6 numbers, got {c.shape} and {q.shape}")
    return int(_bucket_distance(q, c)[0].argmin())


# -- random draws (rule 9: only inside functions named split_* or train_*) -------------------------------------------------

def split_free_poses(rig_centre: Sequence[float], distances: Sequence[float], cap_min_y: float, seed: int, n_train: int,
                     n_cal: int, max_angle_deg: float = 45.0) -> Tuple[np.ndarray, np.ndarray]:
    """(train, cal): (n_train, 6) and (n_cal, 6) float64 poses (x, y, z, dx, dy, dz). A position lies at a distance drawn log-
    uniformly between the smallest and largest of `distances` (idea 95's shells) from the rig centre, in a direction with
    y >= cap_min_y (idea 99's cap rule). The view direction is the direction to the rig centre, moved by an angle of at most
    max_angle_deg (uniform on the cap). The only random draws are here (rule 9). ValueError on a bad rig, distance, cap or count."""
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    dist_all = np.asarray(distances, np.float64).reshape(-1)
    cap = float(cap_min_y)
    if not (np.isfinite(rig).all() and dist_all.size and np.isfinite(dist_all).all() and (dist_all > 0.0).all()):
        raise ValueError("rig_centre must be finite and distances finite and positive")
    if not (-1.0 <= cap < 1.0):
        raise ValueError(f"cap_min_y must be in [-1, 1), got {cap_min_y!r}")
    if int(n_train) < 1 or int(n_cal) < 1:
        raise ValueError("n_train and n_cal must be at least 1")
    if not (0.0 < float(max_angle_deg) <= 90.0):
        raise ValueError("max_angle_deg must be in (0, 90]")
    # [ambigious] [need revision]: positions draw a distance log-uniformly between the smallest and largest shell (the plan
    # names the shells, not the draw); the view-direction cone of 45 degrees is the plan's.
    lo, hi = float(dist_all.min()), float(dist_all.max())
    total = int(n_train) + int(n_cal)
    cos_max = math.cos(math.radians(float(max_angle_deg)))
    rng = np.random.default_rng(int(seed))
    out = np.zeros((total, 6), np.float64)
    for i in range(total):
        direction = None
        for _ in range(MAX_START_TRIES):
            v = rng.normal(size=3)
            n = float(np.linalg.norm(v))
            if n > 0.0 and v[1] / n >= cap:
                direction = v / n
                break
        if direction is None:
            raise ValueError(f"no position direction with y >= {cap} in {MAX_START_TRIES} draws")
        dist = math.exp(rng.uniform(math.log(lo), math.log(hi))) if hi > lo else lo
        pos = rig + dist * direction
        centre_dir = -direction                       # the direction from the position to the rig centre (unit)
        e = rng.normal(size=3)
        e -= float(e @ centre_dir) * centre_dir
        while float(np.linalg.norm(e)) < 1e-9:
            e = rng.normal(size=3)
            e -= float(e @ centre_dir) * centre_dir
        e /= float(np.linalg.norm(e))
        f = np.cross(centre_dir, e)                   # unit, orthogonal to both
        theta = math.acos(rng.uniform(cos_max, 1.0))  # uniform on the cap of half-angle max_angle_deg
        phi = rng.uniform(0.0, 2.0 * math.pi)
        d = math.cos(theta) * centre_dir + math.sin(theta) * (math.cos(phi) * e + math.sin(phi) * f)
        d = d / float(np.linalg.norm(d))
        out[i] = (pos[0], pos[1], pos[2], d[0], d[1], d[2])
    return out[:int(n_train)], out[int(n_train):]


def split_free_paths(rig_centre: Sequence[float], distances: Sequence[float], cap_min_y: float, seed: int,
                     orbit_step_rad: float = 0.03, rotation_step_rad: float = 0.02, pitch_max_deg: float = PITCH_LIMIT_DEG_DEFAULT,
                     paths: int = 8, frames: int = 240) -> np.ndarray:
    """(paths * frames, 8) float64 rows (frame, path, x, y, z, dx, dy, dz); row path * frames + frame.
    Orbit: the direction from the rig centre turns by exactly orbit_step_rad per frame towards a random tangent (idea 99's
    walk on the sphere, cap rule kept). Distance: a log-distance walk inside the shells. Rotation: the view turns from the
    direction to the rig centre by yaw and pitch offsets that move by exactly rotation_step_rad per frame with a heading that
    walks; pitch is clamped to +- pitch_max_deg. The only random draws are here (rule 9)."""
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    dist_all = np.asarray(distances, np.float64).reshape(-1)
    cap = float(cap_min_y)
    if not (np.isfinite(rig).all() and dist_all.size and np.isfinite(dist_all).all() and (dist_all > 0.0).all()):
        raise ValueError("rig_centre must be finite and distances finite and positive")
    if not (-1.0 <= cap < 1.0):
        raise ValueError(f"cap_min_y must be in [-1, 1), got {cap_min_y!r}")
    if not (np.isfinite(float(orbit_step_rad)) and float(orbit_step_rad) > 0.0):
        raise ValueError(f"orbit_step_rad must be positive, got {orbit_step_rad!r}")
    if not (np.isfinite(float(rotation_step_rad)) and float(rotation_step_rad) > 0.0):
        raise ValueError(f"rotation_step_rad must be positive, got {rotation_step_rad!r}")
    if not (0.0 < float(pitch_max_deg) < 90.0):
        raise ValueError("pitch_max_deg must be in (0, 90)")
    if int(paths) < 1 or int(frames) < 1:
        raise ValueError("paths and frames must be at least 1")
    lo, hi = float(dist_all.min()), float(dist_all.max())
    orbit = float(orbit_step_rad)
    rot = float(rotation_step_rad)
    pitch_max = math.radians(float(pitch_max_deg))
    rng = np.random.default_rng(int(seed))
    n_paths, n_frames = int(paths), int(frames)
    out = np.zeros((n_paths * n_frames, 8), np.float64)
    for path_id in range(n_paths):
        direction = None
        for _ in range(MAX_START_TRIES):
            v = rng.normal(size=3)
            n = float(np.linalg.norm(v))
            if n > 0.0 and v[1] / n >= cap:
                direction = v / n
                break
        if direction is None:
            raise ValueError(f"no start direction with y >= {cap} in {MAX_START_TRIES} draws")
        log_dist = rng.uniform(math.log(lo), math.log(hi)) if hi > lo else math.log(lo)
        heading = rng.uniform(0.0, 2.0 * math.pi)
        yaw = 0.0
        pitch = 0.0
        for frame in range(n_frames):
            if frame > 0:
                for _ in range(STEP_TRIES):
                    t = rng.normal(size=3)
                    t -= float(t @ direction) * direction
                    nt = float(np.linalg.norm(t))
                    if nt <= 1e-12:
                        continue
                    t = t / nt
                    cand = math.cos(orbit) * direction + math.sin(orbit) * t   # a turn of exactly `orbit` radians
                    nc = float(np.linalg.norm(cand))
                    if cand[1] / nc >= cap:
                        direction = cand / nc
                        break
                log_dist = min(max(log_dist + float(rng.normal()) * DISTANCE_STEP_LOG, math.log(lo)), math.log(hi))
                heading += float(rng.normal()) * HEADING_STEP
                yaw += rot * math.cos(heading)                             # (yaw, pitch) moves by exactly `rot` per frame
                pitch = min(max(pitch + rot * math.sin(heading), -pitch_max), pitch_max)
            dist = min(max(math.exp(log_dist), lo), hi)
            pos = rig + dist * direction
            fwd = -direction
            right = np.cross(fwd, WORLD_UP)
            if float(np.linalg.norm(right)) < 1e-9:
                right = np.cross(fwd, np.array([0.0, 0.0, 1.0]))
            right = right / float(np.linalg.norm(right))
            up = np.cross(right, fwd)
            d = math.cos(pitch) * (math.cos(yaw) * fwd + math.sin(yaw) * right) + math.sin(pitch) * up
            d = d / float(np.linalg.norm(d))
            out[path_id * n_frames + frame] = (frame, path_id, pos[0], pos[1], pos[2], d[0], d[1], d[2])
    return out


def split_bootstrap_draws(n_items: int, resamples: int, seed: int) -> np.ndarray:
    """(resamples, n_items) int64 positions into the path ids, drawn with replacement (the joint bootstrap of the gate's CI)."""
    if int(n_items) < 1 or int(resamples) < 1:
        raise ValueError("n_items and resamples must be at least 1")
    rng = np.random.default_rng(int(seed))
    return rng.integers(0, int(n_items), size=(int(resamples), int(n_items)), dtype=np.int64)


def train_buckets(features: Any, k: int, seed: int, iterations: int = BUCKET_ITERATIONS) -> Tuple[np.ndarray, np.ndarray]:
    """k-means over the bucket space (bucket_features) of the training poses: (assign (n,) int64, centres (k, 6)). The start
    centres are k distinct poses drawn with the seed; an emptied bucket takes the pose farthest from its centre. A bucket
    that ends empty is reported by the caller. ValueError for k outside [1, n]."""
    x = np.asarray(features, np.float64)
    if x.ndim != 2 or x.shape[1] != 6 or x.shape[0] == 0 or not np.isfinite(x).all():
        raise ValueError(f"features must be a non-empty finite (n, 6) array, got {x.shape}")
    n = int(x.shape[0])
    if not (1 <= int(k) <= n):
        raise ValueError(f"k must be in [1, {n}], got {k!r}")
    rng = np.random.default_rng(int(seed))
    centres = x[rng.choice(n, size=int(k), replace=False)].copy()
    assign: Optional[np.ndarray] = None
    for _ in range(int(iterations)):
        dist = _bucket_distance(x, centres)
        new = dist.argmin(axis=1).astype(np.int64)
        if assign is not None and np.array_equal(new, assign):
            break
        assign = new
        for j in range(int(k)):
            members = x[assign == j]
            if members.shape[0] == 0:
                centres[j] = x[int(dist.min(axis=1).argmax())]
            else:
                c = members.mean(axis=0)
                c[3:] = c[3:] / max(float(np.linalg.norm(c[3:])), 1e-12)
                centres[j] = c
    assert assign is not None
    return assign, centres


def train_mask_net(features_train: Any, labels_train: Any, features_cal: Any, *, seed: int, cfg: Mapping[str, Any],
                   out_dir: Any) -> Dict[str, Any]:
    """A small MLP (9 inputs, two hidden layers of cfg['hidden'], one sigmoid per cell) trained on the training poses' visible
    cells: weighted BCE (positive weight per cell from its training share, clipped to [1, cfg['pos_weight_max']]), a hold-out of
    cfg['held_fraction'] of the poses, early stop after cfg['patience'] epochs without improvement, the best state kept.
    Writes mask_net_seed<seed>.onnx (input 'features' (n, 9), output 'keep_prob' (n, cells)), mask_net_seed<seed>.bin (the
    same weights in the X126NET1 layout: the tool uploads them to the GPU, where the network runs at draw time) and keep_cal.bin
    (float32 (calibration poses, cells) row-major, the same network's probabilities, read by tau and the guard). torch is
    imported here only. The only random draws are the hold-out split and the epoch shuffles (rule 9).
    Trains on CUDA in FP32 (playground/_shared/gpu_train.py: resolve_device, numeric_mode, train_seed_everything); no CUDA is a
    RuntimeError unless NOSP_ALLOW_CPU_TRAIN=1 (recorded as cpu_fallback). cfg['device'] is optional ("cuda" by default);
    The rule is the CPU trainer's (same split, shuffles, minibatches, early stop); the
    weights differ from a CPU fit in the last float bits. The result also names the device, the GPU, the torch build, the
    precision and the training seconds."""
    import torch
    from torch import nn

    import gpu_train as G  # type: ignore  # playground/_shared (on sys.path above)

    x = np.asarray(features_train, np.float32)
    y = np.asarray(labels_train, np.float32)
    xc = np.asarray(features_cal, np.float32)
    if x.ndim != 2 or x.shape[1] != 9 or xc.ndim != 2 or xc.shape[1] != 9:
        raise ValueError(f"features must be (n, 9): got {x.shape} and {xc.shape}")
    if y.ndim != 2 or y.shape[0] != x.shape[0] or y.shape[0] < 2:
        raise ValueError(f"labels {y.shape} must be (n, cells) with n = {x.shape[0]} and at least two poses")
    if not np.isin(y, (0.0, 1.0)).all():
        raise ValueError("labels hold only 0 and 1")
    cells = int(y.shape[1])
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    dev_info = G.resolve_device(cfg.get("device"))  # cuda, or a loud error (CPU only with NOSP_ALLOW_CPU_TRAIN=1)
    dev = torch.device(dev_info["device"])
    G.train_seed_everything(int(seed))
    rng = np.random.default_rng(int(seed))
    n = int(x.shape[0])
    perm = rng.permutation(n)
    n_held = max(1, int(round(n * float(cfg["held_fraction"]))))
    held, fit = perm[:n_held], perm[n_held:]
    if fit.size == 0:
        raise ValueError("no training rows are left after the hold-out split")
    # [ambigious] [need revision]: the architecture (two hidden layers of cfg['hidden'], Adam, the 10 % hold-out, the positive
    # weight rule) is this flow's choice; the plan fixes the inputs, the depth and the width only.
    share = y[fit].mean(axis=0)
    w_pos = np.clip((1.0 - share) / np.maximum(share, 1e-3), 1.0, float(cfg["pos_weight_max"])).astype(np.float32)
    hidden = int(cfg["hidden"])
    batch, epochs, patience = int(cfg["batch"]), int(cfg["epochs"]), int(cfg["patience"])
    # Built on the CPU under the seed (the same initial weights as the CPU trainer), then moved once.
    net = nn.Sequential(nn.Linear(9, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(), nn.Linear(hidden, cells))
    net = net.to(dev)
    optimizer = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    loss_fn = nn.BCEWithLogitsLoss(pos_weight=torch.from_numpy(w_pos).to(dev))
    # All data goes to the device once: no host transfer inside the loop.
    xf, yf = torch.from_numpy(x[fit]).to(dev), torch.from_numpy(y[fit]).to(dev)
    xh, yh = torch.from_numpy(x[held]).to(dev), torch.from_numpy(y[held]).to(dev)
    best: Optional[float] = None
    best_state: Any = None
    best_step = 0
    stale = 0
    epochs_run = 0
    with G.numeric_mode(dev.type):
        t0 = G.synced_clock(dev.type)
        for epoch in range(epochs):
            epochs_run = epoch + 1
            # the same numpy draw per epoch as the CPU trainer; one small index copy per epoch
            order = torch.from_numpy(rng.permutation(fit.size)).to(dev)
            net.train()
            for start in range(0, fit.size, batch):
                idx = order[start:start + batch]
                optimizer.zero_grad()
                loss = loss_fn(net(xf[idx]), yf[idx])
                loss.backward()
                optimizer.step()
            net.eval()
            with torch.no_grad():
                val = float(loss_fn(net(xh), yh))  # the one host sync per epoch: the early stop needs it
            if best is None or val < best - 1e-7:
                best, best_step, stale = val, epoch + 1, 0
                best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}  # stays on the device
            else:
                stale += 1
                if stale >= patience:
                    break
        seconds = G.synced_clock(dev.type) - t0
    # A CPU copy of the best weights writes keep_cal.bin and the ONNX file (the same network the tool loads).
    net = net.to("cpu")
    net.load_state_dict({k: v.to("cpu") for k, v in best_state.items()})
    net.eval()
    with torch.no_grad():
        keep_cal = torch.sigmoid(net(torch.from_numpy(xc))).numpy().astype(np.float32)
    keep_path = out / "keep_cal.bin"
    keep_path.write_bytes(np.ascontiguousarray(keep_cal, dtype="<f4").tobytes())

    class _Head(nn.Module):
        def __init__(self, inner: Any):
            super().__init__()
            self.inner = inner

        def forward(self, features: Any) -> Any:
            return torch.sigmoid(self.inner(features))

    onnx_path = out / f"mask_net_seed{int(seed)}.onnx"
    torch.onnx.export(_Head(net), (torch.zeros(1, 9),), str(onnx_path), input_names=["features"], output_names=["keep_prob"],
                      dynamic_axes={"features": {0: "n"}, "keep_prob": {0: "n"}}, opset_version=17)
    layers = [m for m in net if isinstance(m, nn.Linear)]
    weights_path = write_net_weights(out / f"mask_net_seed{int(seed)}.bin",
                                     [(m.weight.detach().numpy(), m.bias.detach().numpy()) for m in layers])
    return {"onnx": str(onnx_path), "weights": str(weights_path), "keep_cal": str(keep_path), "best_step": int(best_step),
            "val_loss": float(best),
            "fit_rows": int(fit.size), "held_rows": int(held.size), "epochs_run": int(epochs_run),
            "torch_version": str(torch.__version__), "device": dev_info["device"], "device_name": dev_info["device_name"],
            "torch_build": dev_info["torch_build"], "cpu_fallback": bool(dev_info["cpu_fallback"]),
            "device_reason": dev_info["device_reason"], "precision": "fp32", "train_seconds": float(seconds)}


# -- the weights file of the GPU network ---------------------------------------------------------------------------------

def write_net_weights(path: Any, layers: Sequence[Tuple[Any, Any]]) -> Path:
    """The weights file the tool uploads to the GPU: 8 bytes X126NET1; uint32 inputs, hidden1, hidden2, cells; then float32
    W1 (hidden1 x inputs, one row per output), b1, W2, b2, W3 (cells x hidden2), b3, little-endian. `layers` is the three
    (weight, bias) pairs of the trained network, weight as (outputs, inputs). ValueError on a wrong shape or a non-finite
    number."""
    if len(layers) != 3:
        raise ValueError(f"the network has {len(layers)} dense layers, expected 3")
    mats = [(np.asarray(w, np.float32), np.asarray(b, np.float32)) for w, b in layers]
    fan_in = NET_INPUTS
    for w, b in mats:
        if w.ndim != 2 or w.shape[1] != fan_in or b.shape != (w.shape[0],) or w.shape[0] < 1:
            raise ValueError(f"layer {w.shape} with bias {b.shape} does not follow {fan_in} inputs")
        if not (np.isfinite(w).all() and np.isfinite(b).all()):
            raise ValueError("a weight is not finite")
        fan_in = int(w.shape[0])
    head = np.asarray([NET_INPUTS, mats[0][0].shape[0], mats[1][0].shape[0], mats[2][0].shape[0]], "<u4").tobytes()
    body = b"".join(np.ascontiguousarray(w, "<f4").tobytes() + np.ascontiguousarray(b, "<f4").tobytes() for w, b in mats)
    Path(path).write_bytes(NET_MAGIC + head + body)
    return Path(path)


def read_net_weights(path: Any) -> List[Tuple[np.ndarray, np.ndarray]]:
    """The three (weight, bias) pairs of a weights file. ValueError on a wrong magic or a size that does not match its header."""
    data = Path(path).read_bytes()
    if len(data) < 24 or data[:8] != NET_MAGIC:
        raise ValueError(f"{path}: not a weights file (magic {NET_MAGIC.decode()})")
    n_in, h1, h2, cells = (int(v) for v in np.frombuffer(data, "<u4", 4, 8))
    if n_in != NET_INPUTS or min(h1, h2, cells) < 1:
        raise ValueError(f"{path}: dimensions {n_in}, {h1}, {h2}, {cells} are not a {NET_INPUTS}-input network")
    shapes = [(h1, n_in), (h2, h1), (cells, h2)]
    floats = sum(r * c + r for r, c in shapes)
    if len(data) != 24 + 4 * floats:
        raise ValueError(f"{path}: {len(data)} bytes, its header asks for {24 + 4 * floats}")
    out: List[Tuple[np.ndarray, np.ndarray]] = []
    at = 24
    for r, c in shapes:
        w = np.frombuffer(data, "<f4", r * c, at).reshape(r, c)
        b = np.frombuffer(data, "<f4", r, at + 4 * r * c)
        at += 4 * (r * c + r)
        out.append((w, b))
    return out


def net_forward(layers: Sequence[Tuple[Any, Any]], features: Any) -> np.ndarray:
    """(n, cells) float32 keep probabilities of the network in `layers` (ReLU, ReLU, sigmoid) for (n, 9) features: the rule
    the GPU shader follows. A reference for the checks, never a timed path."""
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != NET_INPUTS:
        raise ValueError(f"features must be (n, {NET_INPUTS}): got {x.shape}")
    (w1, b1), (w2, b2), (w3, b3) = [(np.asarray(w, np.float32), np.asarray(b, np.float32)) for w, b in layers]
    h = np.maximum(x @ w1.T + b1, 0.0)
    h = np.maximum(h @ w2.T + b2, 0.0)
    z = (h @ w3.T + b3).astype(np.float64)
    return (1.0 / (1.0 + np.exp(-z))).astype(np.float32)


def read_netcheck(path: Any) -> Dict[str, Any]:
    """The tool's PREFIX_netcheck.txt (key=value lines): the counts as ints, the differences and tau as floats, the rest text.
    ValueError when a needed key is missing or is not a number."""
    raw: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            raw[key.strip()] = value.strip()
    out: Dict[str, Any] = dict(raw)
    try:
        for key in ("poses", "cells", "onnx", "mask_cells_differ_cpu_ref", "mask_cells_differ_onnx", "mask_cells_total",
                    "gpu_infer_ns", "cpu_submit_ns"):
            out[key] = int(raw[key])
        for key in ("tau", "tolerance", "max_abs_diff_cpu_ref", "max_abs_diff_onnx"):
            out[key] = float(raw[key])
    except (KeyError, ValueError) as exc:
        raise ValueError(f"{path}: the netcheck report lacks a number ({exc})") from exc
    return out


# -- masks, ranges and the constant mask ------------------------------------------------------------------------------------

def bucket_masks(visible: Any, assign: Any, k: int, removable: Any) -> np.ndarray:
    """(k, G) uint8: bucket j's mask is the union of its poses' visible cells, with the non-removable cells always drawn.
    An empty bucket keeps only the non-removable cells. ValueError on a shape mismatch or an assignment outside [0, k).
    [ambigious] [need revision]: the non-removable cells are always drawn in every arm (as in idea 125); the plan says the
    bucket mask is the union of visible cells only."""
    vis = np.asarray(visible, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    a = np.asarray(assign, np.int64).reshape(-1)
    if vis.ndim != 2 or vis.shape[1] != rem.size or vis.shape[0] != a.size:
        raise ValueError(f"visible {vis.shape}, assign {a.shape} and removable {rem.shape} do not agree")
    if a.size and (a.min() < 0 or a.max() >= int(k)):
        raise ValueError("a bucket assignment is outside [0, k)")
    out = np.zeros((int(k), rem.size), np.uint8)
    for j in range(int(k)):
        union = vis[a == j].any(axis=0) if (a == j).any() else np.zeros(rem.size, bool)
        out[j] = (union | ~rem).astype(np.uint8)
    return out


def constant_mask(visible: Any, removable: Any, share: float) -> np.ndarray:
    """(G,) uint8: the one fixed mask of the constant arm. A cell is drawn when at least `share` of the training poses see it,
    or when it is not removable. ValueError on a shape mismatch, an empty set or a share outside [0, 1]."""
    vis = np.asarray(visible, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if vis.ndim != 2 or vis.shape[0] == 0 or vis.shape[1] != rem.size:
        raise ValueError(f"visible {vis.shape} must be (rows, {rem.size}) with at least one row")
    if not (0.0 <= float(share) <= 1.0):
        raise ValueError(f"share must be in [0, 1], got {share!r}")
    return ((vis.mean(axis=0) >= float(share)) | ~rem).astype(np.uint8)


def leaf_order(left: Any, right: Any, group: Any) -> np.ndarray:
    """(G,) int64: the group index of each leaf in depth-first, left-first order. A kept subtree is one contiguous run of these
    positions. ValueError when the leaves are not each group exactly once."""
    lt = np.asarray(left, np.int64).reshape(-1)
    rt = np.asarray(right, np.int64).reshape(-1)
    gp = np.asarray(group, np.int64).reshape(-1)
    out: List[int] = []
    stack = [0]
    while stack:
        k = stack.pop()
        if lt[k] < 0:
            out.append(int(gp[k]))
        else:
            stack.append(int(rt[k]))
            stack.append(int(lt[k]))
    order = np.asarray(out, np.int64)
    if not np.array_equal(np.sort(order), np.arange(order.size, dtype=np.int64)):
        raise ValueError("the tree's leaves are not each group exactly once")
    return order


def ranges_in_order(mask: Any, order: Any) -> List[Tuple[int, int]]:
    """The maximal runs of drawn cells, read in tree order: [(start, count), ...] over the tree-order positions."""
    m = np.asarray(mask, bool).reshape(-1)[np.asarray(order, np.int64)]
    padded = np.concatenate([[0], m.astype(np.int8), [0]])
    d = np.diff(padded)
    starts = np.flatnonzero(d == 1)
    ends = np.flatnonzero(d == -1)
    return [(int(s), int(e - s)) for s, e in zip(starts, ends)]


def bucket_range_bytes(masks: Any, order: Any) -> bytes:
    """The bucket_ranges.bin file as the tool's ReadSpanTable reads it (x126_core.cpp): one little-endian uint32 bucket
    count K, then for each bucket in order one uint32 count n and n pairs of uint32 (begin, end): spans [begin, end) of
    tree-order positions. (Until 2026-11-17 this wrote no K and (start, count) pairs, which the tool refused.)"""
    rows = np.asarray(masks, np.uint8)
    parts: List[bytes] = [np.asarray([rows.shape[0]], "<u4").tobytes()]
    for row in rows:
        rs = [(s, s + n) for s, n in ranges_in_order(row, order)]
        parts.append(np.asarray([len(rs)], "<u4").tobytes())
        if rs:
            parts.append(np.asarray(rs, "<u4").reshape(-1).tobytes())
    return b"".join(parts)


def read_bucket_ranges(data: bytes, buckets: int) -> List[List[Tuple[int, int]]]:
    """Reads bucket_ranges.bin back as [(begin, end), ...] per bucket (tests and checks). ValueError when the leading
    count is not `buckets` or the bytes do not hold exactly that many lists."""
    words = np.frombuffer(data, "<u4")
    if words.size < 1 or int(words[0]) != int(buckets):
        raise ValueError("bucket_ranges.bin does not start with the bucket count")
    out: List[List[Tuple[int, int]]] = []
    pos = 1
    for _ in range(int(buckets)):
        if pos >= words.size:
            raise ValueError("bucket_ranges.bin ends inside a bucket")
        n = int(words[pos])
        pos += 1
        if pos + 2 * n > words.size:
            raise ValueError("bucket_ranges.bin ends inside a range list")
        out.append([(int(words[pos + 2 * i]), int(words[pos + 2 * i + 1])) for i in range(n)])
        pos += 2 * n
    if pos != words.size:
        raise ValueError("bucket_ranges.bin has bytes after the last bucket")
    return out


def mask_bytes(mask: Any, groups: int) -> bytes:
    """A mask file the tool reads: uint8, one byte per cell, 1 = draw. ValueError for a wrong length or a value other than 0, 1."""
    m = np.asarray(mask)
    if m.ndim != 1 or m.size != int(groups):
        raise ValueError(f"mask must have {groups} cells, got shape {m.shape}")
    if not np.isin(m, (0, 1)).all():
        raise ValueError("the mask holds only 0 and 1")
    return np.ascontiguousarray(m, dtype=np.uint8).tobytes()


# -- the tau rule and the guard ---------------------------------------------------------------------------------------------

def choose_tau(keep: Any, visible: Any, removable: Any, budget: float = HOLE_BUDGET, floor: float = TAU_FLOOR) -> Dict[str, Any]:
    """The threshold of one network on the calibration poses: a cell is drawn when keep >= tau or it is not removable. The
    hole share is the visible cells not drawn over all visible cells. The result is the largest tau >= floor whose hole share
    is at most budget (more tau, fewer cells drawn, more holes). When even the floor exceeds the budget, tau is the floor and
    budget_met is False. Returns {"tau", "hole_share", "budget_met"}."""
    kp = np.asarray(keep, np.float64)
    vis = np.asarray(visible, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if kp.ndim != 2 or kp.shape != vis.shape or kp.shape[1] != rem.size:
        raise ValueError(f"keep {kp.shape}, visible {vis.shape} and removable {rem.shape} do not agree")
    if not np.isfinite(kp).all():
        raise ValueError("a keep probability is not finite")
    if not (0.0 <= float(budget) < 1.0) or not (float(floor) > 0.0):
        raise ValueError("budget must be in [0, 1) and floor positive")
    total = int(vis.sum())
    # [ambigious] [need revision]: 'the largest tau within the budget' is this flow's reading of 'tau per seed so the hole share
    # is at most 0.1 %'; the plan gives the budget and the floor only.

    def holes(tau: float) -> float:
        drawn = (kp >= tau) | ~rem[None, :]
        return float((vis & ~drawn).sum()) / total if total else 0.0

    cands = np.concatenate([[float(floor)], np.unique(kp[kp > float(floor)])])
    if holes(float(cands[0])) > float(budget):
        return {"tau": float(floor), "hole_share": holes(float(floor)), "budget_met": False}
    lo, hi = 0, int(cands.size) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if holes(float(cands[mid])) <= float(budget):
            lo = mid
        else:
            hi = mid - 1
    tau = float(cands[lo])
    return {"tau": tau, "hole_share": holes(tau), "budget_met": True}


def network_problems(masks: Any, removable: Any) -> List[str]:
    """Every reason the network decided nothing on these calibration poses (masks (V, G) bool, the drawn masks). [] when it
    decided something. The reasons: no pose, the same mask on every pose, every removable cell kept on every pose, every
    removable cell dropped on every pose, no removable cell at all."""
    m = np.asarray(masks, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if m.ndim != 2 or m.shape[1] != rem.size:
        raise ValueError(f"masks {m.shape} and removable {rem.shape} do not agree")
    if m.shape[0] == 0:
        return ["no calibration pose"]
    problems: List[str] = []
    if np.unique(m, axis=0).shape[0] <= 1:
        problems.append("the same mask on every calibration pose")
    if not rem.any():
        problems.append("no removable cell: the network has nothing to decide")
    else:
        if m[:, rem].all():
            problems.append("every removable cell kept on every calibration pose")
        if not m[:, rem].any():
            problems.append("every removable cell dropped on every calibration pose")
    return problems


# -- frames, costs and the unearned rule ----------------------------------------------------------------------------------

def frame_cost(cpu_ns: Any, gpu_ns: Any) -> np.ndarray:
    """Per frame max(render-thread CPU time, GPU time). The tool's GPU time of a predictive frame is its compute passes (the
    network, every frame) plus its draw, so the inference is inside the cost. ValueError for a shape mismatch or a non-finite
    or negative time."""
    c = np.asarray(cpu_ns, np.float64).reshape(-1)
    g = np.asarray(gpu_ns, np.float64).reshape(-1)
    if c.shape != g.shape:
        raise ValueError(f"{c.size} CPU times and {g.size} GPU times")
    if not (np.isfinite(c).all() and np.isfinite(g).all()) or (c < 0).any() or (g < 0).any():
        raise ValueError("a frame time is not finite or is negative")
    return np.maximum(c, g)


def frame_sums(values: Sequence[float], path_ids: Sequence[int], ids: Any) -> np.ndarray:
    """(len(ids),) sums of `values` per path id, in the order of the sorted `ids`. A frame whose path is not in `ids`, or an id
    with no frame, is a ValueError: the joint resample needs one shared set of path ids."""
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


def unearned_reason(predictive_ratio: float, bucket_ratio: float, constant_ratio: float) -> str:
    """'' when the predictive arm is faster than both the bucket-only arm and the constant mask; otherwise the note the verdict
    carries (the PASS is kept and marked UNEARNED). The ratios are the pooled worst-seed medians of one tier."""
    p, b, c = float(predictive_ratio), float(bucket_ratio), float(constant_ratio)
    if b <= p or c <= p:
        return (f"the bucket-only arm ({b:.4f} of the back-face arm) or the constant mask ({c:.4f}) is at least as fast as the "
                f"predictive arm ({p:.4f})")
    return ""


def timing_rounds(warmup: int, repeats: int) -> int:
    """The rounds the tool really runs over every frame: the warm-up rounds, the kept rounds and its one profile pass."""
    if int(warmup) < 0 or int(repeats) < 1:
        raise ValueError("warmup must be at least 0 and repeats at least 1")
    return int(warmup) + int(repeats) + 1


def timing_units(meshes: int, arms: int, rounds: int, paths: int, frames: int) -> int:
    """The timed units of a timing run: one unit is one frame of one path of one arm in one round. `rounds` is every round
    the tool runs (timing_rounds: warm-up, kept and the profile pass), not only the kept ones."""
    if min(meshes, arms, rounds, paths, frames) < 1:
        raise ValueError("every count must be at least 1")
    return int(meshes) * int(arms) * int(rounds) * int(paths) * int(frames)


def estimate_hours(measured_seconds: float, measured_units: int, full_units: int) -> float:
    """Hours of a timing run from another run's seconds per timed unit. Only fair between meshes of the same size: a unit's
    seconds grow with the triangles (a 512-draw GPU query per unit), so the quick run's tiny mesh gives a lower bound."""
    if not (float(measured_seconds) > 0.0 and int(measured_units) > 0 and int(full_units) > 0):
        raise ValueError("the measured seconds and the units must be positive")
    return float(measured_seconds) / float(measured_units) * float(full_units) / 3600.0


def estimate_mesh_seconds(header: Mapping[str, str], probe_frames: int, full_frames: int, full_rounds: int) -> Dict[str, float]:
    """The seconds of the full timing run of ONE mesh, from a short probe of the tool on that same mesh (same arms, same
    networks, a few frames of every path). The probe's header gives its three parts: load_seconds (mesh and tables: paid
    once), label_seconds (one label render per frame: scaled by the frames) and loop_seconds (the timed loop: scaled by
    frames x rounds; the arms are the same). `probe_frames` and `full_frames` are the frames over all paths; `full_rounds`
    is timing_rounds of the full run; the probe's rounds are its header's rounds_run. ValueError on a missing or bad field."""
    try:
        load, label, loop = (float(header[k]) for k in ("load_seconds", "label_seconds", "loop_seconds"))
        probe_rounds = int(header["rounds_run"])
    except (KeyError, ValueError) as exc:
        raise ValueError(f"the probe's header lacks a timing field ({exc})") from exc
    if min(int(probe_frames), int(full_frames), int(full_rounds), probe_rounds) < 1 or min(load, label, loop) < 0.0:
        raise ValueError("the probe's frames, rounds and seconds must be positive")
    label_full = label * float(full_frames) / float(probe_frames)
    loop_full = loop * (float(full_frames) * float(full_rounds)) / (float(probe_frames) * float(probe_rounds))
    return {"load_seconds": load, "label_seconds": label_full, "loop_seconds": loop_full,
            "seconds": load + label_full + loop_full, "seconds_per_unit_frame": loop / float(probe_frames * probe_rounds)}


def write_probe_paths(src: Any, dst: Any, frames_per_path: int) -> int:
    """Copies the first `frames_per_path` frames of every path of a paths file (the estimate's probe). Returns the frames
    written. ValueError when the file has no such frame."""
    if int(frames_per_path) < 1:
        raise ValueError("the probe needs at least one frame per path")
    kept = 0
    with open(src, newline="", encoding="utf-8") as fin, open(dst, "w", newline="", encoding="utf-8") as fout:
        reader = csv.DictReader(fin)
        if tuple(reader.fieldnames or ()) != PATH_COLUMNS:
            raise ValueError(f"{src}: columns {list(reader.fieldnames or [])} are not {list(PATH_COLUMNS)}")
        writer = csv.DictWriter(fout, fieldnames=list(PATH_COLUMNS))
        writer.writeheader()
        for row in reader:
            if int(row["frame"]) < int(frames_per_path):
                writer.writerow(row)
                kept += 1
    if kept == 0:
        raise ValueError(f"{src}: no frame below {frames_per_path}")
    return kept


def budget_problem(hours: float, limit: float = BUDGET_HOURS) -> str:
    """'' when the estimate fits the budget; otherwise the INCOMPLETE reason, naming the estimate."""
    if hours > limit:
        return f"BLOCKED: estimated {hours:.1f} h, above the {limit:g} h limit"
    return ""


def phase_consistent(row: Mapping[str, Any], gated_cpu_ns_per_frame: float, tol: float = PHASE_TOLERANCE) -> bool:
    """True when the sum of the CPU phases of a phases.csv row (lookup .. submit, each a mean per frame of the profile pass)
    is within tol of the same arm's gated CPU time per frame (the mean of its frame rows' cpu_frame_ns). Both sides are per
    frame. A phase breakdown that fails this is INVALID (reported only)."""
    g = float(gated_cpu_ns_per_frame)
    if not g > 0.0:
        return False
    total = sum(float(row[c]) for c in PHASE_SUM_COLUMNS)
    return abs(total - g) <= float(tol) * g


# -- tool-facing checks ---------------------------------------------------------------------------------------------------

def renderer_problem(header: Mapping[str, str], required: str) -> Optional[str]:
    renderer = header.get("renderer", "")
    if required not in renderer:
        return f"renderer {renderer!r} does not contain {required!r}"
    return None


def cpu_problem(header: Mapping[str, str], required: str) -> Optional[str]:
    cpu = header.get("cpu", "")
    if required not in cpu:
        return f"cpu {cpu!r} does not contain {required!r} (the tool's header must name the CPU)"
    return None


def disk_problem(free_bytes: float, min_gb: float) -> Optional[str]:
    if float(free_bytes) < float(min_gb) * 1024 ** 3:
        return f"only {float(free_bytes) / 1024 ** 3:.1f} GB free, {min_gb} GB needed"
    return None


def header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int, draws: int, horizon: float,
                    tol_pos: float, tol_deg: float, compute_reps: int, allow_battery: bool = False) -> List[str]:
    """Every header problem except the renderer and the CPU (see renderer_problem, cpu_problem). Empty when as asked."""
    missing = [k for k in HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    if header["inference"] != INFERENCE_MODE:
        problems.append(f"inference {header['inference']!r}: the mask network must run on the GPU ({INFERENCE_MODE})")
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats), ("draws", draws),
                      ("compute_reps", compute_reps), ("rounds_run", timing_rounds(warmup, repeats))):
        try:
            if int(header[key]) != int(want):
                problems.append(f"{key} {header[key]!r}, expected {want}")
        except ValueError:
            problems.append(f"{key} {header[key]!r} is not an integer")
    for key, want in (("horizon", horizon), ("tol_pos", tol_pos), ("tol_deg", tol_deg)):
        try:
            if abs(float(header[key]) - float(want)) > 1e-9:
                problems.append(f"{key} {header[key]!r}, expected {want}")
        except ValueError:
            problems.append(f"{key} {header[key]!r} is not a number")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def frame_problems(rows: Sequence[Mapping[str, Any]], paths: int, frames: int, arms: Sequence[str]) -> List[str]:
    """Every problem of the frame rows, collected: one row per (frame, path, arm) asked for and nothing else; each arm's
    source allowed for its family; the predictive fields zero for the non-predictive arms; finite, positive times."""
    want = {(f, p, a) for f in range(int(frames)) for p in range(int(paths)) for a in arms}
    seen: set = set()
    problems: List[str] = []
    for r in rows:
        key = (int(r["frame"]), int(r["path"]), str(r["arm"]))
        if key not in want:
            problems.append(f"row {key} was not asked for")
        elif key in seen:
            problems.append(f"repeated row {key}")
        seen.add(key)
        fam = arm_family(key[2])
        if str(r["source"]) not in ARM_SOURCES.get(fam, frozenset()):
            problems.append(f"row {key}: source {r['source']!r} is not allowed for the {fam} arm")
        if fam != "predictive" and (int(r["pred_hit"]) != 0 or int(r["pred_age"]) != 0):
            problems.append(f"row {key}: a non-predictive arm reports a prediction")
        if fam == "predictive" and int(r["pred_hit"]) not in (0, 1):
            problems.append(f"row {key}: pred_hit {r['pred_hit']} is not 0 or 1")
        cpu, gmed, gmin = float(r["cpu_frame_ns"]), float(r["gpu_ns_median"]), float(r["gpu_ns_min"])
        # a frame that draws nothing (the camera looks away on a free-view path) may time 0 ns on the GPU (fixed 2026-11-17)
        floor_ok = (gmed >= 0.0 and gmin >= 0.0) if int(r["triangles_drawn"]) == 0 else (gmed > 0.0 and gmin > 0.0)
        if not (np.isfinite(cpu) and cpu >= 0.0 and np.isfinite(gmed) and np.isfinite(gmin) and floor_ok and gmin <= gmed):
            problems.append(f"row {key}: times are not finite or not positive (cpu {cpu}, gpu median {gmed}, gpu min {gmin})")
        if int(r["holes_cells"]) < 0 or int(r["resident_bytes"]) < 0:
            problems.append(f"row {key}: holes or resident bytes are negative")
    missing = sorted(want - seen)
    if missing:
        problems.append(f"{len(missing)} frame rows are missing, e.g. {missing[:4]}")
    return problems


# -- camera motion ---------------------------------------------------------------------------------------------------------

def angle_deg(a: Sequence[float], b: Sequence[float]) -> float:
    """The angle in degrees between two non-zero 3-vectors."""
    va = np.asarray(a, np.float64).reshape(3)
    vb = np.asarray(b, np.float64).reshape(3)
    na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
    if not (na > 0.0 and nb > 0.0):
        raise ValueError("an angle needs two non-zero vectors")
    return math.degrees(math.acos(min(1.0, max(-1.0, float(va @ vb) / (na * nb)))))


def extrapolate_pose(positions: Any, directions: Any, horizon: float) -> Tuple[np.ndarray, np.ndarray]:
    """The pose `horizon` frames ahead from the last three poses (row 0 oldest, row 2 newest): position + horizon x the mean
    per-frame velocity of the last two steps; direction = the newest direction + horizon x the mean change of the last two
    steps, renormalised (the newest direction when that is zero). Returns (position (3,), direction (3,) unit)."""
    p = np.asarray(positions, np.float64).reshape(3, 3)
    d = np.asarray(directions, np.float64).reshape(3, 3)
    if not (np.isfinite(p).all() and np.isfinite(d).all()):
        raise ValueError("the poses are not finite")
    h = float(horizon)
    pred_pos = p[2] + h * (p[2] - p[0]) / 2.0
    cand = d[2] + h * (d[2] - d[0]) / 2.0
    n = float(np.linalg.norm(cand))
    if n > 1e-12:
        pred_dir = cand / n
    else:
        pred_dir = d[2] / float(np.linalg.norm(d[2]))
    return pred_pos, pred_dir


def within_tolerance(pred_pos: Sequence[float], pred_dir: Sequence[float], true_pos: Sequence[float], true_dir: Sequence[float],
                     unit_radius: float, tol_pos: float, tol_deg: float) -> bool:
    """True when the predicted pose is within tol_pos unit radii of the true position and within tol_deg degrees of the true
    view direction (both inclusive). ValueError for a non-positive unit radius."""
    if not float(unit_radius) > 0.0:
        raise ValueError("unit_radius must be positive")
    dp = float(np.linalg.norm(np.asarray(pred_pos, np.float64).reshape(3) - np.asarray(true_pos, np.float64).reshape(3)))
    return dp / float(unit_radius) <= float(tol_pos) and angle_deg(pred_dir, true_dir) <= float(tol_deg)


# -- readers and writers ---------------------------------------------------------------------------------------------------

def split_header(lines: Sequence[str]) -> Tuple[Dict[str, str], List[str]]:
    """(header, body): '# key=value' lines are the header; a line may hold several space-separated pairs, except the renderer
    and cpu lines, whose values contain spaces and are taken whole. Every other non-blank line is body."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in lines:
        if line.startswith("#"):
            text = line[1:].strip()
            if "=" not in text:
                continue
            key, value = text.split("=", 1)
            if key.strip() in ("renderer", "cpu"):
                header[key.strip()] = value.strip()
                continue
            for word in text.split():
                if "=" in word:
                    k, v = word.split("=", 1)
                    header[k.strip()] = v.strip()
        elif line.strip():
            body.append(line)
    return header, body


def read_groups(path: Any) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(removable (G,) bool, centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx, cy,
    cz, nx, ny, nz, cone, area, triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: the group column is not 0..G-1 in order")
    flags = []
    for r in rows:
        text = r["removable"].strip().lower()
        if text not in ("0", "1", "false", "true"):
            raise ValueError(f"{path}: removable flag {r['removable']!r} is not 0 or 1")
        flags.append(text in ("1", "true"))
    removable = np.asarray(flags, bool)
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centroid, triangles


def read_bits(path: Any, rows: int, groups: int) -> np.ndarray:
    """(rows, groups) bool of a uint8 file written row-major; a size mismatch is a ValueError."""
    data = np.fromfile(path, np.uint8)
    if data.size != int(rows) * int(groups):
        raise ValueError(f"{path}: {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(int(rows), int(groups)).astype(bool)


def read_u8_mask(path: Any, groups: int) -> np.ndarray:
    """(groups,) bool of a one-row uint8 file (removable.bin, constant.bin)."""
    data = np.fromfile(path, np.uint8)
    if data.size != int(groups):
        raise ValueError(f"{path}: {data.size} bytes, expected {groups}")
    return data.astype(bool)


def read_u32(path: Any, count: int) -> np.ndarray:
    """(count,) int64 of a little-endian uint32 file (leaf_order.bin); a size mismatch is a ValueError."""
    data = np.fromfile(path, "<u4")
    if data.size != int(count):
        raise ValueError(f"{path}: {data.size} words, expected {count}")
    return data.astype(np.int64)


def read_f32_matrix(path: Any, rows: int, cols: int) -> np.ndarray:
    """(rows, cols) float32 of a little-endian float32 row-major file (keep_cal.bin)."""
    data = np.fromfile(path, "<f4")
    if data.size != int(rows) * int(cols):
        raise ValueError(f"{path}: {data.size} floats, expected {rows} x {cols}")
    return data.reshape(int(rows), int(cols)).astype(np.float32)


def read_labels_header(path: Any) -> Dict[str, str]:
    """PREFIX_labels_header.txt: 'key=value' lines (poses, cells, width, height, renderer)."""
    out: Dict[str, str] = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        text = line.lstrip("#").strip()
        if "=" in text:
            k, v = text.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def read_poses(path: Any) -> np.ndarray:
    """(n, 6) float64 of a poses csv (columns pose, x, y, z, dx, dy, dz; pose ids 0..n-1 in order)."""
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != POSE_COLUMNS:
            raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(POSE_COLUMNS)}")
        rows = list(reader)
    if [int(r["pose"]) for r in rows] != list(range(len(rows))):
        raise ValueError(f"{path}: pose ids are not 0..n-1 in order")
    return np.asarray([[float(r[c]) for c in POSE_COLUMNS[1:]] for r in rows], np.float64).reshape(-1, 6)


def write_poses(path: Any, poses: Any) -> Path:
    """The poses csv the tool reads: pose, x, y, z, dx, dy, dz; the directions are unit vectors."""
    p = _poses(poses)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(POSE_COLUMNS)
        for i, r in enumerate(p):
            writer.writerow([i, *(f"{float(v):.17g}" for v in r)])
    return Path(path)


def write_paths(path: Any, rows: Any) -> Path:
    """The camera paths csv the tool reads: frame, path, x, y, z, dx, dy, dz (one row per frame of each path)."""
    r = np.asarray(rows, np.float64)
    if r.ndim != 2 or r.shape[1] != 8 or not np.isfinite(r).all():
        raise ValueError(f"path rows must be finite (n, 8), got {r.shape}")
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(PATH_COLUMNS)
        for row in r:
            writer.writerow([int(row[0]), int(row[1]), *(f"{float(v):.17g}" for v in row[2:])])
    return Path(path)


def write_tree_csv(path: Any, left: Any, right: Any, group: Any) -> Path:
    """The tree the tool reads: header left,right,group, then one row per node (breadth-first, as idea 100's build_tree)."""
    lt, rt, gp = np.asarray(left, np.int64), np.asarray(right, np.int64), np.asarray(group, np.int64)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["left", "right", "group"])
        for k in range(int(lt.shape[0])):
            writer.writerow([int(lt[k]), int(rt[k]), int(gp[k])])
    return Path(path)


def write_buckets_csv(path: Any, centres: Any, poses_per_bucket: Any, drawn_cells: Any) -> Path:
    """The bucket centres the tool's nearest lookup reads: bucket, x, y, z, dx, dy, dz (bucket_features space), then the
    training poses in the bucket and the cells the bucket draws (reported)."""
    c = np.asarray(centres, np.float64)
    counts = np.asarray(poses_per_bucket, np.int64).reshape(-1)
    drawn = np.asarray(drawn_cells, np.int64).reshape(-1)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["bucket", "x", "y", "z", "dx", "dy", "dz", "poses", "cells_drawn"])
        for j in range(c.shape[0]):
            writer.writerow([j, *(f"{float(v):.17g}" for v in c[j]), int(counts[j]), int(drawn[j])])
    return Path(path)


def read_frames(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_frames.csv: (header, rows). The columns must be FRAME_COLUMNS; each row is typed. ValueError on a bad field."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != FRAME_COLUMNS:
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(FRAME_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        where = f"{path} frame {r.get('frame')!r} path {r.get('path')!r} arm {r.get('arm')!r}"
        try:
            rows.append({"frame": int(r["frame"]), "path": int(r["path"]), "arm": r["arm"], "source": r["source"],
                         "cells_drawn": int(r["cells_drawn"]), "triangles_drawn": int(r["triangles_drawn"]),
                         "ranges": int(r["ranges"]), "pred_age": int(r["pred_age"]), "pred_hit": int(r["pred_hit"]),
                         "cpu_frame_ns": float(r["cpu_frame_ns"]), "gpu_ns_median": float(r["gpu_ns_median"]),
                         "gpu_ns_min": float(r["gpu_ns_min"]), "holes_cells": int(r["holes_cells"]),
                         "resident_bytes": int(r["resident_bytes"])})
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{where}: a field is not a number") from exc
    return header, rows


def read_phases(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_phases.csv: (header, rows). The columns must be PHASE_COLUMNS; the seed and mesh stay text, the counts are ints,
    the times floats; event must be all, hit or fallback. ValueError on a bad field."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != PHASE_COLUMNS:
        raise ValueError(f"{path}: columns {list(reader.fieldnames or [])} are not {list(PHASE_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        if r.get("event") not in PHASE_EVENTS:
            raise ValueError(f"{path}: event {r.get('event')!r} is not one of {list(PHASE_EVENTS)}")
        try:
            row: Dict[str, Any] = {"mesh": r["mesh"], "seed": r["seed"], "arm": r["arm"], "event": r["event"]}
            for c in PHASE_INT_COLUMNS:
                row[c] = int(r[c])
            for c in PHASE_NS_COLUMNS + PHASE_MEAN_COLUMNS:
                row[c] = float(r[c])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{path} arm {r.get('arm')!r}: a field is not a number") from exc
        rows.append(row)
    return header, rows


def read_quick_measured(path: Any) -> Tuple[float, int]:
    """A run's timing measurement (measured.json: seconds, units; units count every round the tool ran). ValueError when it is
    missing a field or not positive."""
    import json

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    seconds, units = float(data["seconds"]), int(data["units"])
    if not (seconds > 0.0 and units > 0):
        raise ValueError(f"{path}: seconds and units must be positive")
    return seconds, units
