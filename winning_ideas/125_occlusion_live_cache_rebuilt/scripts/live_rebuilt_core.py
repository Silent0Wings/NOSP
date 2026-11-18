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

  Rework 2026-11-16 (owner request: "no optimisation, no speed-up, no fallback behaviours"):
    mlp_layers_from_graph         idea 100's exported graph (Gemm / MatMul+Add, ReLU, Sigmoid) as float32 layers
    quantize_rows, mlp_bytes, parse_mlp_bytes   the native weight file of the tool (f32, f16 or int8 output layer, per-row
                                  weight error for the conservative margin)
    logit_threshold, native_logits, lazy_walk   the tool's native rule in numpy (logit vs logit(tau), lazy output units,
                                  unsure -> keep), for the tests
    budget_decisions              the fallback budget (credit per frame, cap, a miss runs at credit >= 0)
    read_bench, pick_engine, engine_flags       the --bench-infer table, the measured engine pick (ort at 1 / 4 / 8 threads
                                  or native f32 / f16 / i8, the fastest that keeps the reference's cells) and its tool flags
    path_shares, phase_summary, counted_ratio   the reported shares (hit / miss / fallback), the per-phase miss cost and the
                                  counted (cache work + inference + draw) / full draw ratio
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
FRAME_COLUMNS: Tuple[str, ...] = ("frame", "path", "arm", "hit", "fallback", "kept_ranges", "kept_triangles", "units_evaluated",
                                  "unsure_units", "lookup_ns", "features_ns", "infer_ns", "walk_mask_ns", "ranges_ns", "upload_ns",
                                  "cpu_ns", "draw_submit_ns", "gpu_ns_median", "gpu_ns_min")
# The cache phases whose sum is cpu_ns (the tool's rule); draw_submit_ns is reported beside them, never added.
CPU_PHASES: Tuple[str, ...] = ("lookup_ns", "features_ns", "infer_ns", "walk_mask_ns", "ranges_ns", "upload_ns")
MISS_PHASES: Tuple[str, ...] = ("features_ns", "infer_ns", "walk_mask_ns", "ranges_ns", "upload_ns")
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


# -- rework 2026-11-16 (owner request): the native network, the engine pick, the fallback budget, the reported shares -----

WEIGHT_KINDS: Tuple[str, ...] = ("f32", "f16", "i8")
_TYPE_CODE = {"f32": 0, "f16": 1, "i8": 2}
_ACT_CODE = {"none": 0, "relu": 1, "sigmoid": 2}
MLP_MAGIC = b"X125MLP1"
MLP_VERSION = 1
SUM_ORDER_SLACK = 1e-5  # the tool's kSumOrderSlack: a relative slack on every margin (float32 summation order)
REFERENCE_ENGINE = "ort_t1"  # the bench's reference: onnxruntime at one thread, idea 100's graph as exported


def mlp_layers_from_graph(nodes: Sequence[Mapping[str, Any]], initializers: Mapping[str, Any],
                          input_name: str = "camera", output_name: str = "keep_prob") -> List[Dict[str, Any]]:
    """Idea 100's exported graph as float32 layers [{"w": (out, in), "b": (out,), "act": "relu" | "sigmoid"}]. `nodes` are
    {"op", "inputs", "outputs", "attrs"} in graph order, `initializers` name -> array. Accepted: a chain from `input_name` of
    Gemm (alpha = beta = 1; transB 1 means W is stored (out, in)) or MatMul + Add, each followed by Relu, the last by Sigmoid
    ending at `output_name`. Anything else is a ValueError (the native engine must compute exactly the exported network)."""
    layers: List[Dict[str, Any]] = []
    cur = input_name
    i = 0
    nodes = list(nodes)
    while i < len(nodes):
        n = nodes[i]
        op, ins, outs, attrs = n["op"], list(n["inputs"]), list(n["outputs"]), dict(n.get("attrs") or {})
        if not ins or ins[0] != cur:
            raise ValueError(f"node {i} ({op}) does not continue the chain from {cur!r}")
        if op == "Gemm":
            if float(attrs.get("alpha", 1.0)) != 1.0 or float(attrs.get("beta", 1.0)) != 1.0 or int(attrs.get("transA", 0)) != 0:
                raise ValueError(f"Gemm node {i} has alpha, beta or transA other than 1, 1, 0")
            w = np.asarray(initializers[ins[1]], np.float32)
            w = w if int(attrs.get("transB", 0)) == 1 else w.T
            b = np.asarray(initializers[ins[2]], np.float32).reshape(-1) if len(ins) > 2 else np.zeros(w.shape[0], np.float32)
            out = outs[0]
            i += 1
        elif op == "MatMul":
            w = np.asarray(initializers[ins[1]], np.float32).T
            if i + 1 >= len(nodes) or nodes[i + 1]["op"] != "Add" or outs[0] not in nodes[i + 1]["inputs"]:
                raise ValueError(f"MatMul node {i} is not followed by its bias Add")
            add = nodes[i + 1]
            bias_name = [x for x in add["inputs"] if x != outs[0]][0]
            b = np.asarray(initializers[bias_name], np.float32).reshape(-1)
            out = add["outputs"][0]
            i += 2
        else:
            raise ValueError(f"node {i}: {op} where a Gemm or MatMul was expected")
        if w.ndim != 2 or b.shape != (w.shape[0],):
            raise ValueError(f"layer {len(layers)}: weights {w.shape} and bias {b.shape} do not match")
        if layers and layers[-1]["w"].shape[0] != w.shape[1]:
            raise ValueError(f"layer {len(layers)} takes {w.shape[1]} inputs, the previous layer gives {layers[-1]['w'].shape[0]}")
        if i >= len(nodes) or nodes[i]["op"] not in ("Relu", "Sigmoid") or list(nodes[i]["inputs"])[:1] != [out]:
            raise ValueError(f"layer {len(layers)} is not followed by Relu or Sigmoid")
        act = "relu" if nodes[i]["op"] == "Relu" else "sigmoid"
        cur = list(nodes[i]["outputs"])[0]
        i += 1
        layers.append({"w": np.ascontiguousarray(w), "b": np.ascontiguousarray(b), "act": act})
        if act == "sigmoid":
            if i != len(nodes) or cur != output_name:
                raise ValueError("the Sigmoid must be the last node and give the output")
            break
    if len(layers) < 2 or layers[-1]["act"] != "sigmoid" or any(L["act"] != "relu" for L in layers[:-1]):
        raise ValueError("the graph must be ReLU hidden layers and one sigmoid output layer")
    return layers


def _round_up_f32(x: np.ndarray) -> np.ndarray:
    """float64 -> float32, never below the input (a margin rounded down could stop being a bound)."""
    x = np.asarray(x, np.float64)
    f = x.astype(np.float32)
    low = f.astype(np.float64) < x
    f[low] = np.nextafter(f[low], np.float32(np.inf))
    return f


def quantize_rows(w: Any, kind: str) -> Dict[str, np.ndarray]:
    """One layer's weights (out, in) stored as `kind`: {"payload": the stored array, "scale": (out,) float32 (int8 step; 1
    otherwise), "err": (out,) float32, the largest |W - stored| of each row, rounded up}. f16 rounds to nearest; int8 is
    symmetric per row (step = max |row| / 127). ValueError for a non-finite weight, an f16 overflow or an unknown kind."""
    w = np.asarray(w, np.float32)
    if w.ndim != 2 or not np.isfinite(w).all():
        raise ValueError("weights must be a finite (out, in) array")
    if kind == "f32":
        return {"payload": w.copy(), "scale": np.ones(w.shape[0], np.float32), "err": np.zeros(w.shape[0], np.float32)}
    if kind == "f16":
        with np.errstate(over="ignore"):
            h = w.astype(np.float16)
        if not np.isfinite(h).all():
            raise ValueError("a weight overflows float16")
        err = np.abs(w.astype(np.float64) - h.astype(np.float64)).max(axis=1)
        return {"payload": h, "scale": np.ones(w.shape[0], np.float32), "err": _round_up_f32(err)}
    if kind == "i8":
        mx = np.abs(w).max(axis=1).astype(np.float32)
        step = np.where(mx > 0.0, mx / np.float32(127.0), np.float32(1.0)).astype(np.float32)
        q = np.clip(np.rint(w / step[:, None]), -127, 127).astype(np.int8)
        recon = q.astype(np.float64) * step.astype(np.float64)[:, None]
        err = np.abs(w.astype(np.float64) - recon).max(axis=1)
        return {"payload": q, "scale": step, "err": _round_up_f32(err)}
    raise ValueError(f"unknown weight kind {kind!r}")


def mlp_bytes(layers: Sequence[Mapping[str, Any]], output_kind: str) -> bytes:
    """The tool's weight file (x125_native_mlp.hpp): hidden layers float32 with ReLU, the output layer as `output_kind`."""
    if output_kind not in WEIGHT_KINDS:
        raise ValueError(f"unknown weight kind {output_kind!r}")
    out = bytearray(MLP_MAGIC)
    out += np.asarray([MLP_VERSION, len(layers)], "<u4").tobytes()
    for li, L in enumerate(layers):
        last = li + 1 == len(layers)
        kind = output_kind if last else "f32"
        q = quantize_rows(L["w"], kind)
        w = np.asarray(L["w"])
        out += np.asarray([w.shape[1], w.shape[0], _TYPE_CODE[kind], _ACT_CODE[L["act"]]], "<u4").tobytes()
        dtype = {"f32": "<f4", "f16": "<f2", "i8": "i1"}[kind]
        out += np.ascontiguousarray(q["payload"], dtype).tobytes()
        out += np.asarray(L["b"], "<f4").tobytes()
        if kind == "i8":
            out += np.asarray(q["scale"], "<f4").tobytes()
        out += np.asarray(q["err"], "<f4").tobytes()
    return bytes(out)


def parse_mlp_bytes(data: bytes) -> List[Dict[str, Any]]:
    """The layers of a weight file, as the tool reads them: [{"w": the dequantised float32 (out, in), "type", "act", "b",
    "scale", "err"}]. ValueError on a bad magic, version, size or trailing bytes."""
    if data[:8] != MLP_MAGIC:
        raise ValueError("not an X125MLP1 weight file")
    version, count = np.frombuffer(data, "<u4", 2, 8)
    if int(version) != MLP_VERSION:
        raise ValueError(f"version {version}")
    at = 16
    layers: List[Dict[str, Any]] = []
    codes = {v: k for k, v in _TYPE_CODE.items()}
    acts = {v: k for k, v in _ACT_CODE.items()}
    for _ in range(int(count)):
        n_in, n_out, t, a = (int(v) for v in np.frombuffer(data, "<u4", 4, at))
        at += 16
        kind = codes[t]
        dtype = {"f32": "<f4", "f16": "<f2", "i8": "i1"}[kind]
        size = np.dtype(dtype).itemsize * n_in * n_out
        if at + size > len(data):
            raise ValueError("truncated weights")
        payload = np.frombuffer(data, dtype, n_in * n_out, at).reshape(n_out, n_in)
        at += size
        b = np.frombuffer(data, "<f4", n_out, at)
        at += 4 * n_out
        scale = np.ones(n_out, np.float32)
        if kind == "i8":
            scale = np.frombuffer(data, "<f4", n_out, at).copy()
            at += 4 * n_out
        err = np.frombuffer(data, "<f4", n_out, at)
        at += 4 * n_out
        w = payload.astype(np.float32) * (scale[:, None] if kind == "i8" else np.float32(1.0))
        layers.append({"w": w, "type": kind, "act": acts[a], "b": b.copy(), "scale": scale, "err": err.copy()})
    if at != len(data):
        raise ValueError("trailing bytes after the last layer")
    return layers


def logit_threshold(tau: float) -> float:
    """logit(tau): sigmoid(z) >= tau <=> z >= logit(tau); -inf for tau <= 0, +inf for tau >= 1 (the tool's LogitThreshold)."""
    t = float(tau)
    if not t > 0.0:
        return -math.inf
    if not t < 1.0:
        return math.inf
    return math.log(t) - math.log1p(-t)


def native_logits(layers: Sequence[Mapping[str, Any]], x: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(logits (N,), margins (N,)) of the native rule for one feature row: float32 ReLU hidden layers, the stored output layer,
    margin_k = err_k x ||h||_1 + slack x (|logit_k| + 1)."""
    h = np.asarray(x, np.float32).reshape(-1)
    for L in layers[:-1]:
        h = np.maximum(np.asarray(L["w"], np.float32) @ h + np.asarray(L["b"], np.float32), 0.0).astype(np.float32)
    last = layers[-1]
    z = (np.asarray(last["w"], np.float32) @ h + np.asarray(last["b"], np.float32)).astype(np.float64)
    m = np.asarray(last["err"], np.float64) * float(np.abs(h).sum()) + SUM_ORDER_SLACK * (np.abs(z) + 1.0)
    return z, m


def lazy_walk(logits: Any, margins: Any, thr: float, left: Sequence[int], right: Sequence[int], group: Sequence[int],
              groups: int) -> Tuple[np.ndarray, int, int]:
    """The tool's LazyWalk: (kept (groups,) bool, units evaluated, unsure units). A tested node is kept when logit + margin >=
    thr; only tested nodes count as evaluated; a kept node within the margin is unsure."""
    z = np.asarray(logits, np.float64).reshape(-1)
    m = np.asarray(margins, np.float64).reshape(-1)
    tested = np.zeros(z.size, bool)
    tested[0] = True
    kept = np.zeros(int(groups), bool)
    visited = unsure = 0
    for k in range(z.size):
        if not tested[k]:
            continue
        visited += 1
        ok = z[k] + m[k] >= thr
        if ok and z[k] - m[k] < thr:
            unsure += 1
        if int(left[k]) < 0:
            if ok:
                kept[int(group[k])] = True
        elif ok:
            tested[int(left[k])] = True
            tested[int(right[k])] = True
    return kept, visited, unsure


def budget_decisions(misses: Sequence[bool], costs: Sequence[float], per_frame: float, cap: float) -> List[str]:
    """The tool's fallback budget over one arm's frames: per frame 'hit', 'run' (the network ran; its cost is paid) or
    'fallback' (a miss with negative credit: the previous ranges are drawn). Credit starts at 0, each frame adds per_frame (capped
    at cap) before the decision, a miss runs at credit >= 0. per_frame <= 0 means no budget: every miss runs."""
    if len(misses) != len(costs):
        raise ValueError("one cost per frame")
    out: List[str] = []
    credit = 0.0
    on = float(per_frame) > 0.0
    for miss, cost in zip(misses, costs):
        if on:
            credit = min(float(cap), credit + float(per_frame))
        if not miss:
            out.append("hit")
        elif on and credit < 0.0:
            out.append("fallback")
        else:
            out.append("run")
            if on:
                credit -= float(cost)
    return out


BENCH_COLUMNS: Tuple[str, ...] = ("net", "engine", "threads", "frames", "median_ns", "p90_ns", "mean_ns", "units_mean",
                                  "unsure_mean", "nodes", "ref_kept_total", "frames_mask_differs", "extra_drop", "extra_keep",
                                  "output_bytes")


def read_bench(lines: Sequence[str]) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_infer_bench.csv lines -> (header, typed rows). '# key=value' words are the header; the columns must be
    BENCH_COLUMNS."""
    header: Dict[str, str] = {}
    body: List[str] = []
    for line in lines:
        if line.startswith("#"):
            for word in line[1:].split():
                if "=" in word:
                    k, v = word.split("=", 1)
                    header[k] = v
        elif line.strip():
            body.append(line.strip())
    if not body or tuple(body[0].split(",")) != BENCH_COLUMNS:
        raise ValueError(f"the bench table must start with the columns {','.join(BENCH_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for line in body[1:]:
        cols = line.split(",")
        if len(cols) != len(BENCH_COLUMNS):
            raise ValueError(f"bench row with {len(cols)} columns: {line}")
        r: Dict[str, Any] = dict(zip(BENCH_COLUMNS, cols))
        for k in ("threads", "frames", "nodes", "ref_kept_total", "frames_mask_differs", "extra_drop", "extra_keep",
                  "output_bytes"):
            r[k] = int(r[k])
        for k in ("median_ns", "p90_ns", "mean_ns", "units_mean", "unsure_mean"):
            r[k] = float(r[k])
        rows.append(r)
    return header, rows


def pick_engine(rows: Sequence[Mapping[str, Any]], max_extra_drop_share: float,
                max_extra_keep_share: float) -> Dict[str, Any]:
    """The engine of one mesh's live run, by measurement: among the engines benched for EVERY net arm, those whose kept groups
    stay within the limits against the reference (extra_drop / ref_kept_total <= max_extra_drop_share: possible new holes;
    extra_keep / ref_kept_total <= max_extra_keep_share: extra drawn cells) on every arm; of those the smallest summed median
    (features + network + walk, cold). Ties go to the reference. {"engine", "threads", "score_ns", "reason", "table"}.
    The reference (ort_t1) is always eligible, so a pick always exists when it was benched; ValueError otherwise."""
    nets = sorted({r["net"] for r in rows})
    by_engine: Dict[str, List[Mapping[str, Any]]] = {}
    for r in rows:
        by_engine.setdefault(r["engine"], []).append(r)
    if REFERENCE_ENGINE not in by_engine:
        raise ValueError(f"the bench has no {REFERENCE_ENGINE} rows (the reference)")
    table: List[Dict[str, Any]] = []
    for engine, rs in by_engine.items():
        if sorted(r["net"] for r in rs) != nets:
            table.append({"engine": engine, "eligible": False, "why": "not benched for every net arm"})
            continue
        drop = max(r["extra_drop"] / max(1, r["ref_kept_total"]) for r in rs)
        keep = max(r["extra_keep"] / max(1, r["ref_kept_total"]) for r in rs)
        why = ""
        if engine != REFERENCE_ENGINE and drop > float(max_extra_drop_share):
            why = f"extra drop share {drop:.6f} > {max_extra_drop_share}"
        elif engine != REFERENCE_ENGINE and keep > float(max_extra_keep_share):
            why = f"extra keep share {keep:.6f} > {max_extra_keep_share}"
        table.append({"engine": engine, "threads": int(rs[0]["threads"]), "eligible": not why, "why": why,
                      "score_ns": float(sum(r["median_ns"] for r in rs)), "extra_drop_share": drop, "extra_keep_share": keep,
                      "units_mean": float(np.mean([r["units_mean"] for r in rs])),
                      "nodes": int(rs[0]["nodes"])})
    ok = [t for t in table if t["eligible"]]
    best = min(ok, key=lambda t: (t["score_ns"], t["engine"] != REFERENCE_ENGINE, t["engine"]))
    ref = next(t for t in table if t["engine"] == REFERENCE_ENGINE)
    reason = (f"{best['engine']}: {best['score_ns'] / 1000.0:.1f} us summed median over {len(nets)} net arm(s), "
              f"reference {REFERENCE_ENGINE} {ref['score_ns'] / 1000.0:.1f} us")
    return {"engine": best["engine"], "threads": best["threads"], "score_ns": best["score_ns"], "reason": reason,
            "table": sorted(table, key=lambda t: t["engine"])}


def engine_flags(engine: str, weight_paths: Mapping[str, Mapping[str, Any]]) -> List[str]:
    """The live run's flags for a picked engine: ort_t<T> -> --engine ort --ort-threads T; native_<kind> -> --engine native
    and one --net-weights NAME=PATH per net arm (weight_paths: arm name -> kind -> path)."""
    if engine.startswith("ort_t"):
        t = int(engine[len("ort_t"):])
        if t < 1:
            raise ValueError(f"bad engine {engine!r}")
        return ["--engine", "ort", "--ort-threads", str(t)]
    if engine.startswith("native_"):
        kind = engine[len("native_"):]
        if kind not in WEIGHT_KINDS:
            raise ValueError(f"bad engine {engine!r}")
        out = ["--engine", "native"]
        for arm in sorted(weight_paths):
            out += ["--net-weights", f"{arm}={weight_paths[arm][kind]}"]
        return out
    raise ValueError(f"bad engine {engine!r}")


def path_shares(rows: Sequence[Mapping[str, Any]]) -> Dict[str, float]:
    """Over a net arm's frame rows: the share of frames that hit, that missed and ran the network, and that fell back (a miss
    with no budget left), plus the fallback share of the misses. Shares of an empty set are nan."""
    n = len(rows)
    if n == 0:
        return {"hit": float("nan"), "run": float("nan"), "fallback": float("nan"), "fallback_of_misses": float("nan")}
    hits = sum(1 for r in rows if int(r["hit"]) == 1)
    falls = sum(1 for r in rows if int(r["fallback"]) == 1)
    runs = n - hits - falls
    misses = runs + falls
    return {"hit": hits / n, "run": runs / n, "fallback": falls / n,
            "fallback_of_misses": (falls / misses) if misses else float("nan")}


def phase_summary(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """Over a net arm's frame rows: the mean of each miss phase over the misses that ran the network, each phase's share of
    their total, the mean lookup and draw submit over every frame, the mean output units evaluated, and the per-frame means
    of the cache work and of the network alone (infer + walk, what the engine pick changes)."""
    runs = [r for r in rows if int(r["hit"]) == 0 and int(r["fallback"]) == 0]
    out: Dict[str, Any] = {"misses_ran": len(runs), "frames": len(rows)}
    total = 0.0
    for k in MISS_PHASES:
        v = float(np.mean([float(r[k]) for r in runs])) if runs else float("nan")
        out[f"miss_mean_{k}"] = v
        total += v if runs else 0.0
    for k in MISS_PHASES:
        out[f"miss_share_{k}"] = (out[f"miss_mean_{k}"] / total) if runs and total > 0.0 else float("nan")
    out["miss_mean_total_ns"] = total if runs else float("nan")
    out["units_evaluated_mean"] = float(np.mean([float(r["units_evaluated"]) for r in runs])) if runs else float("nan")
    out["lookup_mean_ns"] = float(np.mean([float(r["lookup_ns"]) for r in rows])) if rows else float("nan")
    out["draw_submit_mean_ns"] = float(np.mean([float(r["draw_submit_ns"]) for r in rows])) if rows else float("nan")
    out["cpu_per_frame_ns"] = float(np.mean([float(r["cpu_ns"]) for r in rows])) if rows else float("nan")
    out["network_per_frame_ns"] = (float(np.mean([float(r["infer_ns"]) + float(r["walk_mask_ns"]) for r in rows]))
                                   if rows else float("nan"))
    return out


def counted_ratio(cpu_ns: Sequence[float], live_gpu_ns: Sequence[float], full_gpu_ns: Sequence[float]) -> Dict[str, float]:
    """The counted ratio of one arm over the same frames: (cache work + inference + live draw) / full draw, and its parts
    (cpu / full, of which the network's share, and live GPU / full). Inputs are per-frame values; ValueError on unequal lengths
    or a non-positive full draw."""
    c = np.asarray(cpu_ns, np.float64)
    g = np.asarray(live_gpu_ns, np.float64)
    f = np.asarray(full_gpu_ns, np.float64)
    if not (c.shape == g.shape == f.shape) or c.size == 0:
        raise ValueError("cpu, live GPU and full GPU need one value per frame")
    full = float(f.sum())
    if not full > 0.0:
        raise ValueError("the full draw time must be positive")
    return {"counted_ratio": float((c.sum() + g.sum()) / full), "cpu_over_full": float(c.sum() / full),
            "live_gpu_over_full": float(g.sum() / full)}
