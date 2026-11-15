"""
Idea 125 (occlusion live cache, rebuilt): the gate sentence, its note, its GateSpec, the camera paths, the composite sums, the
arm names and tokens, the constant mask, the network-decides guard, the early stop, the cost estimate and the hit rule. Numbers
in, numbers out; numpy only, no import of another idea (only the engine's gate_spec, as ideas 99 and 121 do).
Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md (sections 2 and 3).

    GATE, DECLARED, GATE_SPEC     the gate sentence (plan section 2, verbatim), its note and its GateSpec (one row per tier)
    split_camera_paths            smooth random camera paths inside the far shells and the cap, one step size per call (the only
                                  random draws of this idea)
    frame_sums, composite         per-frame values summed into the shared sorted path ids; GPU plus CPU per arm
    net_arm, arm_names, arm_tokens  the arm names of one run and the tool's --net-arm / --fixed-arm tokens
    constant_mask                 the one fixed mask of the constant ablation (training keep share at least 0.5, non-removable on)
    mask_bytes                    the mask file the tool reads (uint8, one byte per cell, 1 = draw)
    network_decides_reason        the network-must-decide guard, from the tool's per-arm miss counts
    early_stop_reason             idea 121's full multi-draw result: BLOCKED unless it exists and beats the full draw
    timed_speed_indices           the camera speeds this run times (the gate speed alone unless the reported speeds are on)
    estimate_hours, budget_problem  the cost estimate from idea 99's measured live stage, and the 6 h limit
    hit_in_ball, ball_radius      the cache's hit rule and ball radius (the tool's C++ rule, for the tests)
    unearned_reason               a PASS where the constant ablation is at least as fast as the live arm
    walk_one, camera_features     idea 100's walk and camera features for one pose (the tool's C++ rule, for the tests)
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

# The gate, from the backlog entry occlusion-live-cache-rebuilt, verbatim in the plan's section 2; declared 2026-11-15
# (owner_decisions item 40): the gate speed only is timed.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on idea 99's 8 camera paths per "
        "mesh at a direction step of 0.03 rad per frame (240 frames each, seed 20261299, frames inside idea 89's far shells and "
        "cap), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled per-frame cost (CPU cache "
        "work including feature building, inference, mask walk and draw-list upload, plus the GPU draw time) of the live arm / "
        "the full mesh's GPU draw time < 1, and the upper end of its 95 % bootstrap CI (10000 resamples, seed 20261109, "
        "resampled as idea 99 resamples) < 1. Per tier, a pooled A/A control (full_b / full) must have a CI half-width of at "
        "most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than 3 meshes, if the renderer is not "
        "the RTX 3080, or if the network decides nothing (on any mesh and seed: the same mask on every miss, every cell kept, "
        "or every removable cell dropped), the verdict is INCOMPLETE, recorded BLOCKED. A PASS where the constant ablation is "
        "at least as fast as the live arm (worst seed) is recorded unearned with the verdict kept. Holes are reported only.")
DECLARED = "declared 2026-11-15, owner_decisions item 40"

UNITS_EXPECTED = 3
GATE_SPEED_INDEX = 0          # direction_steps_rad[0] = 0.03 rad per frame: the gate; the other speeds are reported only
BUDGET_HOURS = 6.0            # the cost estimate above this ends the run INCOMPLETE, BLOCKED
CONSTANT_KEEP_SHARE = 0.5     # the constant mask keeps a cell when at least this share of training poses see it
NET_OUTPUT_IS_PER_NODE = True  # idea 100's network: one keep probability per tree node, not per cell

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the full mesh's GPU draw time of the same frames (the full arm, drawn in the same run), with no cache or CPU time "
             "added",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (CPU cache work + live network GPU draw) / full GPU draw, with a percentile CI from resampling the 8 "
          "camera path ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control ((full_b GPU + CPU) / (full GPU + CPU), the same statistic) is read before the gate; the constant and "
          "all_cells ablations, the hit rate, the miss phases and, when switched on, the other speeds are reported, never "
          "gated")

# -- camera paths (idea 99's random walk, the step as a parameter) -----------------------------------------------------

STEP_TRIES = 16
START_TRIES = 10000
DISTANCE_STEP_LOG = 0.02


def split_camera_paths(rig_centre: Sequence[float], distances: Sequence[float], cap_min_y: float, seed: int,
                       direction_step_rad: float, paths: int = 8, frames: int = 240) -> np.ndarray:
    """(paths * frames, 5) float64 rows (frame, path, x, y, z): camera positions around the rig centre, idea 99's walk with the
    direction step of the caller (radians per frame; idea 99 used 0.03). Each path is a random walk on the sphere and in
    distance. The direction d = unit(position - rig_centre) keeps d.y >= cap_min_y, and the distance stays within
    [min(distances), max(distances)]. Row path * frames + frame. The only random draws of this idea are in this function (repo
    rule 9). ValueError on a bad rig, distance, cap, step or size."""
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    dist_all = np.asarray(distances, np.float64).reshape(-1)
    cap = float(cap_min_y)
    step = float(direction_step_rad)
    if not (np.isfinite(rig).all() and dist_all.size and np.isfinite(dist_all).all() and (dist_all > 0.0).all()):
        raise ValueError("rig_centre must be finite and distances finite and positive")
    if not (-1.0 <= cap < 1.0):
        raise ValueError(f"cap_min_y must be in [-1, 1), got {cap_min_y!r}")
    if not (np.isfinite(step) and step > 0.0):
        raise ValueError(f"direction_step_rad must be positive, got {direction_step_rad!r}")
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
                    t = rng.normal(size=3) * step
                    t -= float(t @ direction) * direction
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


# -- composite sums (idea 99's, unchanged) -----------------------------------------------------------------------------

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


# -- arms, tokens and the constant mask ----------------------------------------------------------------------------------

CONSTANT_ARM = "constant"
ALL_CELLS_ARM = "all_cells"
FIXED_ARMS: Tuple[str, ...] = (CONSTANT_ARM, ALL_CELLS_ARM)
FRAME_COLUMNS: Tuple[str, ...] = ("frame", "path", "arm", "hit", "kept_ranges", "kept_triangles", "features_ns", "infer_ns",
                                  "walk_mask_ns", "upload_ns", "lookup_ns", "cpu_ns", "gpu_ns_median", "gpu_ns_min")
PATH_COLUMNS: Tuple[str, ...] = ("frame", "path", "x", "y", "z")


def net_arm(seed: Any) -> str:
    """The live arm of one seed: idea 100's network behind the ball cache."""
    return f"net_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The units the tool times for every frame: the full mesh twice (A/A), then the live arm of each seed, then the two
    fixed arms (the constant mask and all cells)."""
    return ["full", "full_b"] + [net_arm(s) for s in seeds] + list(FIXED_ARMS)


def arm_tokens(seeds: Sequence[Any], onnx_paths: Mapping[Any, Any], taus: Mapping[Any, Any], constant_mask_path: Any) -> List[str]:
    """The tool's flags for the arms, in arm_names order. --net-arm NAME=ONNXPATH:TAU per seed; the fixed arms as --fixed-arm
    (constant names its mask file, all_cells draws every cell). The tool takes the tau after the last colon, so a drive-letter
    path is kept whole."""
    out: List[str] = []
    for s in seeds:
        key = s if s in onnx_paths else str(s)
        tkey = s if s in taus else str(s)
        out += ["--net-arm", f"{net_arm(s)}={onnx_paths[key]}:{float(taus[tkey])!r}"]
    out += ["--fixed-arm", f"{CONSTANT_ARM}={CONSTANT_ARM}:{constant_mask_path}", "--fixed-arm", f"{ALL_CELLS_ARM}={ALL_CELLS_ARM}"]
    return out


def constant_mask(visible_train: Any, removable: Any, share: float = CONSTANT_KEEP_SHARE) -> np.ndarray:
    """(G,) uint8: the one fixed mask of the constant ablation. A cell is drawn when at least `share` of the training poses see
    it, or when it is not removable (always drawn, as in every arm). visible_train is (rows, G) bool, the training labels of
    idea 100. [ambigious] [need revision]: 'training keep share' is read as the visible share of idea 100's training labels.
    ValueError on a shape mismatch, an empty set or a share outside [0, 1]."""
    vis = np.asarray(visible_train, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if vis.ndim != 2 or vis.shape[0] == 0 or vis.shape[1] != rem.size:
        raise ValueError(f"visible_train {vis.shape} must be (rows, {rem.size}) with at least one row")
    if not (0.0 <= float(share) <= 1.0):
        raise ValueError(f"share must be in [0, 1], got {share!r}")
    keep = (vis.mean(axis=0) >= float(share)) | ~rem
    return keep.astype(np.uint8)


def mask_bytes(mask: Any, groups: int) -> bytes:
    """The mask file the tool reads: uint8, one byte per cell, 1 = draw. ValueError for a wrong length or a value other than 0
    and 1."""
    m = np.asarray(mask)
    if m.ndim != 1 or m.size != int(groups):
        raise ValueError(f"mask must have {groups} cells, got shape {m.shape}")
    if not np.isin(m, (0, 1)).all():
        raise ValueError("the mask holds only 0 and 1")
    return np.ascontiguousarray(m, dtype=np.uint8).tobytes()


# -- guards ----------------------------------------------------------------------------------------------------------------

def network_decides_reason(misses: int, distinct_masks: int, all_cells_kept: int, removable_all_dropped: int) -> str:
    """'' when the network decided something on this arm; otherwise the reason the run ends INCOMPLETE, BLOCKED. Counts are per
    arm and mesh: misses (the cache misses of the timed frames), distinct masks (over the misses), misses on which every cell was
    kept, and misses on which every removable cell was dropped. No miss at all is also a block: nothing was decided."""
    if misses <= 0:
        return "BLOCKED: no cache miss in the timed frames, so the network decided nothing"
    if distinct_masks <= 1:
        return "BLOCKED: the network gave the same mask on every miss"
    if all_cells_kept >= misses:
        return "BLOCKED: the network kept every cell on every miss"
    if removable_all_dropped >= misses:
        return "BLOCKED: the network dropped every removable cell on every miss"
    return ""


# -- early stop (idea 121's result) ---------------------------------------------------------------------------------------

def early_stop_reason(verdict: Optional[Mapping[str, Any]], tiers: Sequence[str]) -> str:
    """'' when idea 121's full result exists and its multi-draw of the kept cells is faster than the full draw in every tier;
    otherwise the INCOMPLETE reason. The key metrics of 121's verdict hold median_ratio_vs_full_<tier> (masked / full)."""
    if verdict is None:
        return "BLOCKED: run idea 121 first"
    metrics = verdict.get("key_metrics") or {}
    ratios = {t: metrics.get(f"median_ratio_vs_full_{t}") for t in tiers}
    if any(v is None for v in ratios.values()):
        return "BLOCKED: idea 121's verdict has no multi-draw ratio for every tier"
    if any(float(v) >= 1.0 for v in ratios.values()):
        return "BLOCKED: idea 121's multi-draw already loses to the full draw"
    return ""


# -- camera speeds timed in this run --------------------------------------------------------------------------------------

def timed_speed_indices(steps: Sequence[float], gate_index: int, reported_enabled: bool) -> List[int]:
    """The indices of the camera speeds this run times. With the reported speeds off (owner_decisions item 40a) only the gate
    speed is timed; with them on, every speed of the config is timed (the later reported-only runs). ValueError when the gate
    index is not one of the speeds."""
    n = len(steps)
    if not (0 <= int(gate_index) < n):
        raise ValueError(f"gate_speed_index {gate_index!r} is not one of the {n} speeds")
    if reported_enabled:
        return list(range(n))
    return [int(gate_index)]


# -- cost estimate ---------------------------------------------------------------------------------------------------------

def estimate_hours(live_seconds_99: float, units_99: int, units_125: int, speeds: int) -> float:
    """Hours for the timed stage of this idea, from idea 99's measured live stage (all its meshes): the same work per timed unit
    and per speed, so the time scales with the units drawn per mesh and with the number of camera speeds. [ambigious] [need
    revision]: the estimate ignores the cache work of the misses, which idea 99's time already includes."""
    if not (live_seconds_99 > 0.0 and units_99 > 0 and units_125 > 0 and speeds > 0):
        raise ValueError("the live seconds, the units and the speeds must be positive")
    return float(live_seconds_99) * (units_125 / units_99) * speeds / 3600.0


def budget_problem(hours: float, limit: float = BUDGET_HOURS) -> str:
    """'' when the estimate fits the budget; otherwise the INCOMPLETE reason, naming the estimate."""
    if hours > limit:
        return f"BLOCKED: estimated {hours:.1f} h"
    return ""


# -- the cache's rule and the walk (for the tests; the tool's C++ rule) -----------------------------------------------

def ball_radius(distance_to_rig: float, covering_radius_rad: float, margin: float, scale: float) -> float:
    """Idea 99's live ball radius: scale x 2 x distance x sin(covering / 2) x (1 + margin)."""
    return float(scale) * 2.0 * float(distance_to_rig) * math.sin(0.5 * float(covering_radius_rad)) * (1.0 + float(margin))


def hit_in_ball(eye: Sequence[float], centre: Sequence[float], radius: float) -> bool:
    """A cache hit: the camera is inside the stored ball (closed). No same-cell key test (audit CODE-01)."""
    e = np.asarray(eye, np.float64).reshape(3)
    c = np.asarray(centre, np.float64).reshape(3)
    return float(np.sum((e - c) ** 2)) <= float(radius) ** 2


def camera_features(camera: Sequence[float], rig_centre: Sequence[float], unit_radius: float) -> np.ndarray:
    """(5,) float32 for one camera: the unit direction of (camera - rig) (3), log(|camera - rig| / unit radius) (1), and 1.0.
    ValueError for a camera at the rig centre or a non-positive unit radius (idea 100's camera_features, one row)."""
    d = np.asarray(camera, np.float64).reshape(3) - np.asarray(rig_centre, np.float64).reshape(3)
    r = float(np.linalg.norm(d))
    if not (float(unit_radius) > 0.0):
        raise ValueError(f"unit_radius must be positive, got {unit_radius!r}")
    if not r > 0.0:
        raise ValueError("a camera lies at the rig centre, which has no direction")
    return np.asarray([d[0] / r, d[1] / r, d[2] / r, math.log(r / float(unit_radius)), 1.0], np.float32)


def walk_one(keep_prob: Sequence[float], tau: float, left: Sequence[int], right: Sequence[int], group: Sequence[int],
             groups: int) -> Tuple[np.ndarray, int]:
    """Idea 100's walk for one pose (node_core.walk_batch with V = 1): (kept (groups,) bool, nodes read). The tool's WalkTree
    rule. Non-removable cells are added by the caller."""
    kp = np.asarray(keep_prob, np.float64).reshape(-1)
    n = kp.size
    tested = np.zeros(n, bool)
    tested[0] = True
    kept = np.zeros(int(groups), bool)
    for k in range(n):
        if not tested[k]:
            continue
        ok = kp[k] >= float(tau)
        if int(left[k]) < 0:
            if ok:
                kept[int(group[k])] = True
        elif ok:
            tested[int(left[k])] = True
            tested[int(right[k])] = True
    return kept, int(tested.sum())


# -- the unearned rule (owner round 51 style: a PASS a substitute matches is not the network's) --------------------------

def unearned_reason(constant_ratio: float, live_ratio: float) -> str:
    """'' when the live arm is faster than the constant ablation (the network's share is earned); otherwise the note the verdict
    carries (the PASS is kept, marked UNEARNED). Both ratios are the pooled worst-seed medians of the tier."""
    if float(constant_ratio) <= float(live_ratio):
        return (f"the constant mask ({float(constant_ratio):.4f} of the full draw) is at least as fast as the live arm "
                f"({float(live_ratio):.4f})")
    return ""
