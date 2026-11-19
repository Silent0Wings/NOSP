"""
Idea 155 (idea 122's pooled mask alone, against the whole mesh): the gate sentence as DECLARED (standard gate), its GateSpec, the pool's
region centres and region masks (idea 122's, copied), the fixed mask (idea 125's, copied), the layers of idea 100's exported
network (for the build-time inference on the GPU), the frame cost, the holes, the percentiles, the estimate, the arm names,
the tool's arguments and the binary layouts the tool reads. Numbers in, numbers out; numpy only (and the shared gate_spec),
no import of another idea. Plan: .ignore/implementation/plan_pooled_mask_vs_whole_mesh.md sections 2 to 4.

    GATE, DECLARED, GATE_SPEC        the gate sentence (plan section 2, verbatim), its status and its GateSpec (one row per
                                     tier; NOT model-scored: the gated arm is a stored mask and a lookup)
    split_pool_centres               the pool's region centres and radii (the only random draws of this file; idea 122's)
    region_points_all, pool_masks    the camera points of every region, and the region masks (the union of the walk)
    choose_pooled, choose_pooled_many  the pooled region a camera draws (the rule of the tool's PoolLookup)
    constant_mask                    idea 125's one fixed mask (training keep share at least 0.5, non-removable on)
    mlp_layers_from_graph            idea 100's exported graph as float32 layers (idea 125's reader, copied)
    logit_cut, near_cut_rows         the threshold in pre-sigmoid units, and the rows the CPU must redo
    frame_cost, frame_sums           per frame max(CPU, GPU) ns per draw, summed into the shared sorted path ids
    hole_stats                       wrongly hidden groups against ray labels (reported only, never pass / fail)
    percentiles                      p50 / p95 / p99 of a time
    pool_network_rows, scaled_seconds, timing_iterations, timing_seconds_estimate
                                     the estimate: the pool stage's network rows and seconds, the timing stage's seconds
    pool_removes_nothing             the reported note of a pool that hides nothing
    arm_names, pool_tokens           the arms of one run and the tool's '--pool' tokens
    pool_bytes, centre_bytes, mask_bytes  the binary files the tool reads
    FRAME_COLUMNS, PATH_COLUMNS      the frame CSV and the camera path CSV layouts (the tool writes exactly FRAME_COLUMNS)
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length).
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 8 camera paths per mesh of "
            "240 frames (idea 99's split_camera_paths, seed 20261299), taking each mesh's worst of 3 seeds: the median over the "
            "tier's meshes of the pooled sum over frames of the frame cost of the pooled arm (idea 122's pooled region masks, 100 "
            "per mesh and seed, built ahead of time; per frame the lookup of the camera's region and one multi-draw of that "
            "region's stored ranges of one resident index buffer; no network at run time; the lookup and the submission run every "
            "frame inside the timed region) is below each of the same sums for (a) the whole mesh drawn with one call and the "
            "GPU's hardware back-face culling, (b) idea 125's fixed mask, and (c) a live back-face and frustum cull done on the "
            "GPU (its compute pass and indirect draw inside the timed region), each as its median over the tier's meshes, and the "
            "upper end of each comparison's 95 % bootstrap CI over whole paths (10000 resamples, seed 20261109), resampled "
            "jointly across the tier's meshes, is below 1 as well: every ratio < 1 and every CI upper end < 1. Every arm uses the "
            "GPU's hardware back-face culling; the frame cost is max(GPU time, CPU time on the render thread) per draw, every "
            "draw starting with a depth clear. Per tier, a pooled A/A control (the whole mesh drawn from two uploads) must be "
            "within 0.25 % of 1 with a CI half-width of at most 0.5 %, else INCOMPLETE; also INCOMPLETE if a tier has fewer than "
            "3 meshes or the renderer is not the RTX 3080. Holes of the pooled mask and of the fixed mask on idea 96's held-out "
            "far cap views are counted and reported only; holes are not a pass/fail criterion. Reported only, never gated: the "
            "triangles sent, the time per decision (p50 / p95 / p99), and a pool that hides nothing.")
DECLARED = ("DECLARED by the owner 2026-11-18 (multiple choice, owner_decisions item 138): the standard gate. Built 2026-11-18 "
            "from the owner's choice 'Yes, pooled-only variant' (owner_decisions item 111). The strongest baseline is the whole "
            "mesh or idea 125's fixed mask or the live GPU cull, whichever is fastest: each is gated (plan section 2).")

UNITS_EXPECTED = 3

# The gated arm is a stored mask and a nearest-region lookup, not a trained model's prediction made at run time:
# model_scored stays False, as idea 147 (check_verdict_is_legitimate asks a model-scored gate for recorded predictions with
# a model sha256). A network builds the masks ahead of time, on the GPU, in the pool stage; its files are pinned.
GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0),
              Criterion("median_ratio_vs_fixed_mask", "<", 1.0), Criterion("ci_upper_vs_fixed_mask", "<", 1.0),
              Criterion("median_ratio_vs_gpu_cull", "<", 1.0), Criterion("ci_upper_vs_gpu_cull", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=False,
    baseline="every real baseline of the idea, each gated: the whole mesh (one draw call, the GPU's hardware back-face "
             "culling, the A/A pair's first upload), idea 125's fixed mask, and the live GPU back-face and frustum cull; "
             "same camera paths, timed in the same rounds",
    notes="one row per size tier: the median over the tier's 3 merged meshes of each mesh's worst-seed pooled ratio against "
          "each baseline (pooled arm frame cost / baseline frame cost), with a percentile CI from resampling the 8 camera "
          "path ids jointly across the tier's meshes (10000 resamples, seed 20261109); the tier's pooled A/A control "
          "(full_b / full) is read before the gate; the gated arm is a stored mask and a lookup, not a model; triangles "
          "sent, decision times and holes are reported only")

# Region ball and pool (idea 122's values). A region's k points: its centre and k - 1 points on a sphere of REGION_SPREAD x
# the radius around it, spread by a fixed Fibonacci lattice (no random draw).
REGION_POINTS = 7
REGION_SPREAD = 0.7
START_TRIES = 10000
GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))
CONSTANT_KEEP_SHARE = 0.5  # idea 125's constant_keep_share

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b")
FIXED_ARM = "fixed_mask"
GPU_CULL_ARM = "gpu_cull"
SOURCES: Tuple[str, ...] = ("full", "pooled", "fixed", "gpu_cull")
PATH_COLUMNS: Tuple[str, ...] = ("frame", "path", "x", "y", "z")
# The tool writes exactly these columns (cpp/src/nosp_x155_pooled_whole.cpp, the header line in Run).
FRAME_COLUMNS: Tuple[str, ...] = ("frame", "path", "arm", "source", "region", "contains", "cells_drawn", "triangles_drawn",
                                  "ranges", "decision_ns", "cpu_ns", "cpu_ns_max", "gpu_ns_median", "gpu_ns_min",
                                  "resident_bytes")


# -- the pool (idea 122's rules, copied) ------------------------------------------------------------------------------

def split_pool_centres(rig_centre: Sequence[float], distances: Sequence[float], cap_min_y: float, unit_radius: float,
                       covering_radius_rad: float, margin: float, seed: int, count: int = 100) -> np.ndarray:
    """(count, 4) float64 rows (x, y, z, radius): region centres (camera positions) inside the far shells and the cap, drawn
    by a fixed seed. The direction d = unit(centre - rig) keeps d.y >= cap_min_y + margin; the distance is log-uniform in
    [min(distances), max(distances)]. The region radius is covering_radius_rad x distance. Idea 122's function, unchanged,
    so the same seed gives the same centres. The only random draws of this file are in this function (repo rule 9).
    ValueError on a bad rig, distance, cap, margin, radius or count."""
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


def pool_masks(kept_points: Any, regions: int, k: int = REGION_POINTS) -> np.ndarray:
    """(P, G) bool: the region mask of every pooled region, the union of the walk's kept groups over the region's k points.
    kept_points is (P * k, G) bool, region-major (the rows of region_points_all). ValueError on another shape."""
    kept = np.asarray(kept_points, bool)
    if kept.ndim != 2 or kept.shape[0] != int(regions) * int(k) or kept.shape[1] == 0 or int(regions) < 1:
        raise ValueError(f"kept_points must be ({int(regions) * int(k)}, G) for {regions} regions of {k} points, got "
                         f"{kept.shape}")
    return kept.reshape(int(regions), int(k), kept.shape[1]).any(axis=1)


def choose_pooled(centres: Any, camera: Sequence[float]) -> int:
    """The pooled region a frame draws (one rule, idea 122's): the nearest region whose ball holds the camera; if no ball
    does, the single nearest centre. Returns the region index. centres is (P, 4): x, y, z, radius. Ties: lowest index.
    This is the rule of the C++ tool's PoolLookup."""
    return int(choose_pooled_many(centres, np.asarray(camera, np.float64).reshape(1, 3))[0][0])


def choose_pooled_many(centres: Any, cameras: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(region (V,) int64, contains (V,) bool) for V cameras: choose_pooled for each, and whether a ball held the camera."""
    c = np.asarray(centres, np.float64)
    cam = np.asarray(cameras, np.float64)
    if c.ndim != 2 or c.shape[1] != 4 or c.shape[0] == 0:
        raise ValueError(f"centres must be a non-empty (P, 4) array, got {c.shape}")
    if cam.ndim != 2 or cam.shape[1] != 3:
        raise ValueError(f"cameras must be (V, 3), got {cam.shape}")
    d2 = ((cam[:, None, :] - c[None, :, :3]) ** 2).sum(axis=2)
    inside = d2 <= (c[None, :, 3] ** 2)
    nearest = d2.argmin(axis=1)  # lowest index on a tie
    nearest_inside = np.where(inside, d2, np.inf).argmin(axis=1)
    contains = inside.any(axis=1)
    return np.where(contains, nearest_inside, nearest).astype(np.int64), contains


def force_non_removable(masks: Any, removable: Any) -> np.ndarray:
    """The masks (..., G) as the tool draws them: a group that may not be removed is always drawn. bool."""
    m = np.asarray(masks, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if m.shape[-1] != rem.size:
        raise ValueError(f"masks {m.shape} and removable {rem.shape} must agree on the groups")
    return m | ~rem


def pool_removes_nothing(masks: Any, removable: Any) -> str:
    """'' when the pool hides something, else the note the summary shows (reported only: such a mesh simply cannot win).
    masks (P, G) as built; the tool forces non-removable groups on."""
    drawn = force_non_removable(masks, removable)
    if drawn.all():
        return "every region draws every group: the pooled arm is the whole mesh plus a lookup"
    if (drawn == drawn[0]).all():
        return "every region draws the same groups: the pool is one fixed mask"
    return ""


# -- idea 125's fixed mask (copied) -----------------------------------------------------------------------------------

def constant_mask(visible_train: Any, removable: Any, share: float = CONSTANT_KEEP_SHARE) -> np.ndarray:
    """(G,) uint8: idea 125's one fixed mask. A cell is drawn when at least `share` of the training poses see it, or when it
    is not removable. visible_train is (rows, G) bool, the training labels of idea 100. ValueError on a shape mismatch, an
    empty set or a share outside [0, 1]."""
    vis = np.asarray(visible_train, bool)
    rem = np.asarray(removable, bool).reshape(-1)
    if vis.ndim != 2 or vis.shape[0] == 0 or vis.shape[1] != rem.size:
        raise ValueError(f"visible_train {vis.shape} must be (rows, {rem.size}) with at least one row")
    if not (0.0 <= float(share) <= 1.0):
        raise ValueError(f"share must be in [0, 1], got {share!r}")
    keep = (vis.mean(axis=0) >= float(share)) | ~rem
    return keep.astype(np.uint8)


# -- idea 100's exported network, for the build-time inference on the GPU ----------------------------------------------

def mlp_layers_from_graph(nodes: Sequence[Mapping[str, Any]], initializers: Mapping[str, Any],
                          input_name: str = "camera", output_name: str = "keep_prob") -> List[Dict[str, Any]]:
    """Idea 100's exported graph as float32 layers [{"w": (out, in), "b": (out,), "act": "relu" | "sigmoid"}] (idea 125's
    reader, copied). `nodes` are {"op", "inputs", "outputs", "attrs"} in graph order, `initializers` name -> array.
    Accepted: a chain from `input_name` of Gemm (alpha = beta = 1; transB 1 means W is stored (out, in)) or MatMul + Add,
    each followed by Relu, the last by Sigmoid ending at `output_name`. Anything else is a ValueError."""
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
            raise ValueError(f"layer {len(layers)} takes {w.shape[1]} inputs, the previous layer gives "
                             f"{layers[-1]['w'].shape[0]}")
        if i >= len(nodes) or nodes[i]["op"] not in ("Relu", "Sigmoid") or list(nodes[i]["inputs"])[:1] != [out]:
            raise ValueError(f"layer {len(layers)} is not followed by Relu or Sigmoid")
        act = "relu" if nodes[i]["op"] == "Relu" else "sigmoid"
        cur = list(nodes[i]["outputs"])[0]
        i += 1
        layers.append({"w": np.ascontiguousarray(w), "b": np.ascontiguousarray(b), "act": act})
        if act == "sigmoid":
            if i != len(nodes) or cur != output_name:
                raise ValueError(f"the Sigmoid must end the graph at {output_name!r}")
            return layers
    raise ValueError("the graph has no final Sigmoid layer")


def mlp_forward_numpy(layers: Sequence[Mapping[str, Any]], features: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(logits (V, N) float32, keep_prob (V, N) float32) of the layers on the CPU with numpy: the reference of the unit
    tests. The last layer's pre-sigmoid values are the logits."""
    h = np.asarray(features, np.float32)
    for k, layer in enumerate(layers):
        h = h @ np.asarray(layer["w"], np.float32).T + np.asarray(layer["b"], np.float32)
        if k < len(layers) - 1:
            h = np.maximum(h, np.float32(0.0))
    with np.errstate(over="ignore"):
        prob = (1.0 / (1.0 + np.exp(-h.astype(np.float64)))).astype(np.float32)
    return h.astype(np.float32), prob


def logit_cut(tau: float) -> float:
    """The threshold tau of the walk (keep_prob >= tau) in pre-sigmoid units: log(tau / (1 - tau)); -inf for tau <= 0 (no
    probability is below it), +inf for tau >= 1."""
    t = float(tau)
    if not np.isfinite(t):
        raise ValueError(f"tau must be finite, got {tau!r}")
    if t <= 0.0:
        return -math.inf
    if t >= 1.0:
        return math.inf
    return math.log(t / (1.0 - t))


def near_cut_rows(logits: Any, tau: float, margin: float, prob_margin: float = 0.0) -> np.ndarray:
    """The row numbers (ascending, int64) with at least one output near the walk's threshold: its pre-sigmoid value within
    `margin` of the threshold, or its probability within `prob_margin` of tau (ONNX Runtime's float32 sigmoid is an
    approximation with an absolute error near 1e-7, which is large in pre-sigmoid units when tau is tiny). On such a row
    the device's rounding could flip a keep decision, so the flow redoes the row with the CPU session. A threshold at or
    below 0, or at or above 1, gives no row (every output is kept, or none). ValueError on a bad shape or a negative
    margin."""
    z = np.asarray(logits, np.float64)
    if z.ndim != 2:
        raise ValueError(f"logits must be (V, N), got {z.shape}")
    if not (float(margin) >= 0.0 and float(prob_margin) >= 0.0):
        raise ValueError(f"margins must be >= 0, got {margin!r} and {prob_margin!r}")
    cut = logit_cut(tau)
    if not math.isfinite(cut):
        return np.zeros(0, np.int64)
    near = np.abs(z - cut) <= float(margin)
    if float(prob_margin) > 0.0:
        with np.errstate(over="ignore"):
            near |= np.abs(1.0 / (1.0 + np.exp(-z)) - float(tau)) <= float(prob_margin)
    return np.flatnonzero(near.any(axis=1)).astype(np.int64)


def spread_rows(count: int, sample: int) -> np.ndarray:
    """`sample` row numbers spread evenly over 0..count-1 (all of them when sample >= count): the rows whose device answer
    is compared with the CPU path's. No random draw."""
    n, s = int(count), int(sample)
    if n < 1 or s < 1:
        raise ValueError("count and sample must be at least 1")
    if s >= n:
        return np.arange(n, dtype=np.int64)
    return np.unique(np.linspace(0, n - 1, s).round().astype(np.int64))


# -- frame cost and sums ----------------------------------------------------------------------------------------------

def frame_cost(cpu_ns: Any, gpu_ns: Any, arm: str = "") -> np.ndarray:
    """Per frame, the larger of the render thread's CPU ns and the GPU ns of one draw iteration (float64). Both clocks span
    the same work of the tool (depth clear, the arm's per-frame decision, its draw), so nothing is added on top.
    ValueError on a shape mismatch, a value that is not finite or negative, or a frame whose cost is not positive."""
    c = np.asarray(cpu_ns, np.float64).reshape(-1)
    g = np.asarray(gpu_ns, np.float64).reshape(-1)
    if c.shape != g.shape:
        raise ValueError(f"arm {arm!r}: CPU {c.shape} and GPU {g.shape} differ")
    if not (np.isfinite(c).all() and np.isfinite(g).all() and (c >= 0.0).all() and (g >= 0.0).all()):
        raise ValueError(f"arm {arm!r}: a time is not finite or negative")
    total = np.maximum(c, g)
    if not (total > 0.0).all():
        raise ValueError(f"arm {arm!r}: a frame cost is not positive")
    return total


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


def percentiles(values: Any) -> Dict[str, float]:
    """{"p50", "p95", "p99", "max"} of a non-empty set of times (linear interpolation). ValueError when empty or not finite."""
    v = np.asarray(values, np.float64).reshape(-1)
    if v.size == 0 or not np.isfinite(v).all():
        raise ValueError("percentiles need at least one finite value")
    p50, p95, p99 = (float(x) for x in np.percentile(v, [50.0, 95.0, 99.0]))
    return {"p50": p50, "p95": p95, "p99": p99, "max": float(v.max())}


# -- holes (reported only) --------------------------------------------------------------------------------------------

def hole_stats(drawn: Any, visible: Any, triangles: Any) -> Dict[str, float]:
    """Wrongly hidden groups of a mask against ray labels, over V views: drawn (V, G) bool is what the arm draws on each
    view, visible (V, G) bool what the rays see, triangles (G,) the group sizes. Returns the hole share by groups and by
    triangles (hidden-but-visible over visible, pooled over the views), the share of views with at least one hole, the worst
    view's share by groups, and the triangles drawn over the mesh (mean over views). Reported only: never pass / fail.
    ValueError on a shape mismatch or when no group is visible on any view."""
    d = np.asarray(drawn, bool)
    v = np.asarray(visible, bool)
    t = np.asarray(triangles, np.float64).reshape(-1)
    if d.ndim != 2 or d.shape != v.shape or d.shape[1] != t.size or d.shape[0] == 0:
        raise ValueError(f"drawn {d.shape}, visible {v.shape} and triangles {t.shape} must be (V, G), (V, G), (G,)")
    if not v.any() or not (t.sum() > 0.0):
        raise ValueError("no group is visible on any view, or the mesh has no triangle")
    holes = v & ~d
    per_view_visible = v.sum(axis=1)
    per_view = np.divide(holes.sum(axis=1), per_view_visible, out=np.zeros(d.shape[0], np.float64),
                         where=per_view_visible > 0)
    return {"views": int(d.shape[0]),
            "hole_share_groups": float(holes.sum() / v.sum()),
            "hole_share_triangles": float((holes * t).sum() / (v * t).sum()),
            "views_with_a_hole": float(holes.any(axis=1).mean()),
            "worst_view_hole_share_groups": float(per_view.max()),
            "drawn_share_triangles": float((d * t).sum(axis=1).mean() / t.sum()),
            "visible_share_triangles": float((v * t).sum(axis=1).mean() / t.sum())}


# -- the estimate -----------------------------------------------------------------------------------------------------

def pool_network_rows(meshes: int, seeds: int, regions: int, points: int = REGION_POINTS) -> int:
    """Network rows of the pool stage: one row per camera point (regions x points) per mesh and seed."""
    for name, v in (("meshes", meshes), ("seeds", seeds), ("regions", regions), ("points", points)):
        if int(v) < 1:
            raise ValueError(f"{name} must be at least 1")
    return int(meshes) * int(seeds) * int(regions) * int(points)


def scaled_seconds(quick_seconds: float, quick_work: float, full_work: float) -> float:
    """A stage's seconds in the full run, scaled from its seconds in the quick run by the work ratio (network rows for the
    pool stage). ValueError when a value is not positive and finite."""
    q, wq, wf = float(quick_seconds), float(quick_work), float(full_work)
    if not (np.isfinite([q, wq, wf]).all() and q >= 0.0 and wq > 0.0 and wf > 0.0):
        raise ValueError("the quick seconds must be >= 0 and both work counts positive")
    return q * wf / wq


def timing_iterations(triangles: Sequence[int], frames: int, rounds: int, arms: int, draws: int) -> Tuple[float, float]:
    """(iterations, triangle_iterations) of the timing stage: every mesh draws frames x rounds x arms x draws iterations;
    triangle_iterations sums the mesh's triangles over them (every arm counted as the whole mesh: an upper figure)."""
    tri = np.asarray(triangles, np.float64).reshape(-1)
    if tri.size == 0 or not (tri > 0).all() or min(int(frames), int(rounds), int(arms), int(draws)) < 1:
        raise ValueError("triangles, frames, rounds, arms and draws must be positive")
    per_mesh = float(int(frames) * int(rounds) * int(arms) * int(draws))
    return per_mesh * tri.size, per_mesh * float(tri.sum())


def timing_seconds_estimate(quick_seconds: float, quick_iterations: float, quick_triangle_iterations: float,
                            full_iterations: float, full_triangle_iterations: float, ns_per_triangle: float) -> float:
    """The timing stage's seconds in the full run. Two parts: the quick run's seconds scaled by the iteration count (the
    cost of an iteration at the quick mesh's size: clears, calls, the tool's bookkeeping), plus the triangles a full-run
    iteration draws beyond the quick mesh's, at `ns_per_triangle` (a recorded draw cost per triangle; the config says where
    it was read). The quick mesh is tiny, so scaling its seconds by triangles alone would overstate the full run many
    times. ValueError on a value that is not finite, a non-positive count or a negative cost."""
    vals = [float(quick_seconds), float(quick_iterations), float(quick_triangle_iterations), float(full_iterations),
            float(full_triangle_iterations), float(ns_per_triangle)]
    if not np.isfinite(vals).all() or vals[0] < 0.0 or min(vals[1:5]) <= 0.0 or vals[5] < 0.0:
        raise ValueError("the estimate needs finite seconds >= 0, positive counts and a cost per triangle >= 0")
    q, qi, qti, fi, fti, ns = vals
    quick_triangles = qti / qi  # triangles per iteration in the quick run
    extra = max(0.0, fti - fi * quick_triangles)
    return q * fi / qi + extra * ns * 1.0e-9


# -- arms and tool arguments ------------------------------------------------------------------------------------------

def net_name(seed: Any) -> str:
    """The name a seed's pool file carries on the tool's command line (the arm name is built from it)."""
    return f"seed{int(seed)}"


def pooled_arm(seed: Any) -> str:
    """The gated arm of one seed: the pooled region mask of the camera's region, drawn from its stored ranges."""
    return f"pooled_{net_name(seed)}"


def arm_names(seeds: Sequence[Any], fixed: bool = True, gpu_cull: bool = True) -> List[str]:
    """The arms the tool draws for every frame, in the tool's unit order: full and its A/A twin, the pooled arm of each seed,
    idea 125's fixed mask, the GPU cull."""
    return [*ARMS_FIXED, *[pooled_arm(s) for s in seeds], *([FIXED_ARM] if fixed else []),
            *([GPU_CULL_ARM] if gpu_cull else [])]


def pool_tokens(paths: Mapping[Any, Any]) -> List[str]:
    """Flat '--pool' tokens, one per seed in seed order: NAME=PATH of that seed's (regions, G) uint8 pool file."""
    out: List[str] = []
    for s in sorted(paths, key=lambda v: int(v)):
        out += ["--pool", f"{net_name(s)}={paths[s]}"]
    return out


def pool_bytes(masks: Any) -> bytes:
    """The pool file the tool reads for one seed: uint8 (regions, G), row-major, no header; row p is the region of centre
    row p of the tool's --pool-centres file. ValueError for an empty array or a value other than 0 and 1."""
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


def mask_bytes(mask: Any, groups: int) -> bytes:
    """A one-mask file the tool reads (--fixed-mask, --removable): uint8, one byte per group. ValueError for a wrong length
    or a value other than 0 and 1."""
    m = np.asarray(mask)
    if m.ndim != 1 or m.size != int(groups):
        raise ValueError(f"mask must have {groups} cells, got shape {m.shape}")
    if not np.isin(m, (0, 1)).all():
        raise ValueError("the mask holds only 0 and 1")
    return np.ascontiguousarray(m, dtype=np.uint8).tobytes()


def pct_faster(ratio: float) -> str:
    """0.80 -> '20.0 % faster', 1.05 -> '5.0 % slower' (ratio = ours / baseline)."""
    if not np.isfinite(ratio):
        return "n/a"
    d = (1.0 - float(ratio)) * 100.0
    return f"{abs(d):.1f} % {'faster' if d >= 0 else 'slower'}"
