"""
Idea 99 (the occlusion mesh with live inference and an onion cache): the gate sentence, its note, its GateSpec, the camera
paths and the composite sums. Numbers in, numbers out; numpy only, no import of another idea. Plan:
.ignore/implementation/plan_occlusion_live_onion_cache.md section 2 (the gate is a proposal until the owner confirms it).

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    split_camera_paths            smooth random camera paths inside the far shells and the cap (the only random draws)
    frame_sums                    per-frame values summed into the shared sorted path ids
    composite                     per-path sums of GPU draw time plus CPU time, arm by arm
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Dict, Mapping, Sequence

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (the proposal of 2026-11-13; the owner confirms or changes it before any run).
# One string, split across literals only for line length.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea "
        "96's 9 merged meshes with idea 95's trained networks (3 seeds), on 8 camera paths per mesh of 240 frames each (seed "
        "20261299, frames inside idea 89's far shells and cap), taking each mesh's worst of 3 seeds: the median over the "
        "tier's meshes of the pooled sum over frames of (CPU time of the frame's cache lookup, and on a miss its features, "
        "inference, index build and index upload + the GPU draw time of the frame's live network kept mesh) / the pooled sum "
        "of the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI over whole paths (10000 resamples, "
        "seed 20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (two separate "
        "uploads of the full mesh, the same statistic) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % "
        "of 1; if it does not, if a tier has fewer than 3 meshes, or if the renderer is not the RTX 3080, the verdict is "
        "INCOMPLETE, recorded BLOCKED. Holes are reported only.")
DECLARED = ("Gate declared 2026-11-13 by the owner in the goal (round 50), before any run "
            "(plan_occlusion_live_onion_cache.md section 2)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the full mesh's GPU draw time of the same frames (the full arm, drawn in the same run), with no cache or CPU "
             "time added",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (CPU cache work + live network GPU draw) / full GPU draw, with a percentile CI from resampling the 8 "
          "camera path ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control ((full_b GPU + CPU) / (full GPU + CPU), the same statistic) is read before the gate; the back-face arm, the "
          "CPU share, the hit rate and the miss cost are reported, never gated")

# The random walk of split_camera_paths, per frame: the direction moves by a tangent step whose components have this
# standard deviation (radians); the distance moves by this standard deviation of its natural log. A step that would leave
# the cap is redrawn up to STEP_TRIES times, then the camera stays where it is for that frame.
DIRECTION_STEP_RAD = 0.03
DISTANCE_STEP_LOG = 0.02
STEP_TRIES = 16
START_TRIES = 10000


def split_camera_paths(rig_centre: Sequence[float], distances: Sequence[float], cap_min_y: float, seed: int,
                       paths: int = 8, frames: int = 240) -> np.ndarray:
    """(paths * frames, 5) float64 rows (frame, path, x, y, z): camera positions around the rig centre. Each path is a random
    walk on the sphere and in distance. The direction d = unit(position - rig_centre) keeps d.y >= cap_min_y, and the
    distance stays within [min(distances), max(distances)]. Row path * frames + frame. The only random draws of this idea
    are in this function (repo rule 9). ValueError on a bad rig, distance, cap or size."""
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    dist_all = np.asarray(distances, np.float64).reshape(-1)
    cap = float(cap_min_y)
    if not (np.isfinite(rig).all() and dist_all.size and np.isfinite(dist_all).all() and (dist_all > 0.0).all()):
        raise ValueError("rig_centre must be finite and distances finite and positive")
    if not (-1.0 <= cap < 1.0):
        raise ValueError(f"cap_min_y must be in [-1, 1), got {cap_min_y!r}")
    if int(paths) < 1 or int(frames) < 1:
        raise ValueError("paths and frames must be at least 1")
    lo, hi = float(dist_all.min()), float(dist_all.max())
    rng = np.random.default_rng(int(seed))
    out = np.zeros((int(paths) * int(frames), 5), np.float64)
    for path_id in range(int(paths)):
        direction = None
        for _ in range(START_TRIES):
            v = rng.normal(size=3)
            n = float(np.linalg.norm(v))
            if n > 0.0 and v[1] / n >= cap:
                direction = v / n
                break
        if direction is None:
            raise ValueError(f"no start direction with y >= {cap} in {START_TRIES} draws")
        log_dist = rng.uniform(math.log(lo), math.log(hi)) if hi > lo else math.log(lo)
        for frame in range(int(frames)):
            if frame > 0:
                for _ in range(STEP_TRIES):
                    t = rng.normal(size=3) * DIRECTION_STEP_RAD
                    t -= float(t @ direction) * direction  # tangent to the sphere at the current direction
                    cand = direction + t
                    n = float(np.linalg.norm(cand))
                    if n > 0.0 and cand[1] / n >= cap:
                        direction = cand / n
                        break
                log_dist = log_dist + float(rng.normal()) * DISTANCE_STEP_LOG
                log_dist = min(max(log_dist, math.log(lo)), math.log(hi))
            dist = min(max(math.exp(log_dist), lo), hi)
            position = rig + dist * direction
            out[path_id * int(frames) + frame] = (frame, path_id, position[0], position[1], position[2])
    return out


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


def composite(gpu: Mapping[str, np.ndarray], cpu: Mapping[str, np.ndarray], arms: Sequence[str]) -> Dict[str, np.ndarray]:
    """arm -> per-path sum of GPU draw ns plus CPU ns (both per frame, summed over the path's frames). The two inputs must
    hold every arm over the same path ids; a shape mismatch or a non-finite sum is a ValueError."""
    out: Dict[str, np.ndarray] = {}
    for arm in arms:
        g, c = np.asarray(gpu[arm], np.float64), np.asarray(cpu[arm], np.float64)
        if g.shape != c.shape:
            raise ValueError(f"arm {arm}: GPU sums {g.shape} and CPU sums {c.shape} differ")
        total = g + c
        if not np.isfinite(total).all():
            raise ValueError(f"arm {arm}: a summed time is not finite")
        out[arm] = total
    return out
