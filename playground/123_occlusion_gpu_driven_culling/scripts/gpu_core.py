"""
Idea 123 (learned culling delegated to the GPU): the gate sentence, its declaration, its GateSpec, the flat layouts the compute
shaders read (the network's weights, the ancestor lists, the removable flags), the CPU reference of the GPU mask pass, the
degeneracy and hole guards, the two ablations, the upload and memory rules and the arm names and tool tokens. Numbers in,
numbers out; numpy only, no import of another idea (only the engine's gate_spec, as idea 121's mask_core does). onnx is
imported inside export_weights only.
Plan: .ignore/implementation/plan_occlusion_gpu_driven_culling.md sections 2 and 3.

    GATE, DECLARED, GATE_SPEC      the gate sentence (plan section 2, verbatim), its declaration and its GateSpec (one row per
                                   tier; memory and upload are criteria)
    N_FEATURES, UPLOAD_LIMIT_BYTES, MEMORY_FACTOR, UNITS_EXPECTED, HOLE_GUARD_FACTOR
    pack_layers, export_weights    the MLP in the layout the compute shader reads: uint32 L, L pairs (in, out), then W and b
    ancestor_paths                 per leaf, in group order: uint32 count, then the node ids from the root to the leaf
    removable_bytes                the removable flags, one byte per group
    cell_mask_reference            the CPU rule of the GPU mask pass: a leaf is kept when every node on its path has keep_prob
                                   >= tau; a non-removable cell is always kept (idea 100's walk, as a path rule)
    constant_mask                  the constant-mask ablation: the least visible groups, up to the share not covered
    distance_rule_mask             the distance ablation: the k removable groups nearest to each camera
    degenerate                     the network-decides-nothing guard (INCOMPLETE)
    hole_guard_trips               the hole guard (INCOMPLETE): the pooled hole share above HOLE_GUARD_FACTOR x idea 100's budget
    mask_mismatches, max_abs_diff  the GPU readback against the CPU reference (reported only)
    hole_shares                    the visible cells the mask draws as 0 (the guard reads the pooled share)
    upload_ok, memory_ratio, memory_ok   the upload rule (256 bytes a frame), the memory rule (1.10 x full + the weights)
    arm_names, arm_tokens          the arms of one run (every label is the arm's NAME) and their tool tokens
    gpu_times                      per view GPU ns of one arm (the pooled statistic is GPU time only)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Mapping, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The gate sentence of plan section 2, verbatim (one string, split across literals only for line length). Owner round 51,
# item 6: the time comparison is against exact back-face culling at the camera point, and the hole guard and the
# network-must-decide guard end the run INCOMPLETE.
GATE = ("for every size tier of idea 95, on idea 96's 9 merged meshes, on idea 89's held-out far cap views (cap_holdout at"
        " distance shells 2, 4 and 8), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled"
        " GPU time on the RTX 3080 of the GPU-driven pass (the network's compute dispatch, the mask and draw-list pass and the"
        " indirect multi-draw of the kept cells of the one shared mesh, all inside one GL_TIME_ELAPSED query, N = 64 repeats"
        " per query) / that of exact back-face culling at the camera point (backface_point, timed on the same cap views in the"
        " same rounds) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed 20261109),"
        " resampled jointly across the tier's meshes, < 1; on every mesh the resident GPU bytes at most 1.10 x the full mesh's"
        " plus the network's weights; and the CPU-to-GPU bytes per frame at most 256. Per tier, a pooled A/A control (the full"
        " mesh drawn twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1, else INCOMPLETE, recorded"
        " BLOCKED; also INCOMPLETE if a tier has fewer than 3 meshes, the renderer is not the RTX 3080, the GL context is below"
        " 4.3 (BLOCKED: no GL 4.3), the network decides nothing (on any mesh and seed its mask is the same on every view, keeps"
        " or drops every removable cell, or removes nothing beyond what a constant mask removes), or the hole guard trips (on"
        " any mesh and seed the pooled share of ray-visible cells that the GPU mask does not draw is above 10 times idea 100's"
        " hole budget). The ratio to the full mesh, the other arms and the holes within the guard are reported only.")
DECLARED = ("DECLARED 2026-11-13, owner round 51 item 6; [ambigious] [need revision] "
            "(plan_occlusion_gpu_driven_culling.md section 2)")

N_FEATURES = 5  # idea 100's network inputs: the unit direction (3), log distance (1), bias (1)
UNITS_EXPECTED = 3
MEMORY_FACTOR = 1.10
UPLOAD_LIMIT_BYTES = 256
HOLE_GUARD_FACTOR = 10.0  # times idea 100's hole budget (config hole_guard_factor)

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_backface", "<", 1.0), Criterion("ci_upper_vs_backface", "<", 1.0),
              Criterion("memory_ratio_worst_vs_full", "<=", MEMORY_FACTOR),
              Criterion("upload_bytes_worst", "<=", float(UPLOAD_LIMIT_BYTES))),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="exact back-face culling at the camera point (backface_point) on the same cap views, timed in the same rounds, "
             "and the full mesh's resident GPU bytes (memory)",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (GPU-driven pass) / (backface_point), with a percentile CI from resampling the shared cap direction ids "
          "jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A control (full_b / "
          "full) is read before the gate; the memory criterion is the largest, over the tier's meshes and seeds, of (the GPU "
          "pass's resident bytes minus the weights' data bytes) over the full mesh's (at most 1.10); the upload criterion is the "
          "largest per-frame CPU-to-GPU byte count (at most 256); the ratio to the full mesh, the CPU-mask arm, the compute "
          "passes alone, the ablations, the agreement with idea 100's ONNX output and the kept share per view are reported, "
          "never gated; the hole guard and the degeneracy guard end the run INCOMPLETE")

ARMS_FIXED: Tuple[str, ...] = ("full", "full_b", "full_copy")  # full_copy: a fresh whole-mesh upload per view (reported)
CONSTANT_ARM = "constant_mask"
BACKFACE_ARM = "backface_point"
DRAW_COLUMNS: Tuple[str, ...] = ("view", "arm", "cells_drawn", "median_ns", "min_ns", "upload_bytes")
NET_FLAGS: Tuple[str, ...] = ("--net-arm", "--compute-arm", "--mask-arm")


def gpu_arm(seed: Any) -> str:
    """The gated arm of one seed: the GPU-driven pass (compute dispatches, mask and draw-list pass, indirect multi-draw)."""
    return f"gpu_net_seed{int(seed)}"


def cpu_arm(seed: Any) -> str:
    """The reported arm of one seed: idea 121's mask, computed on the CPU and uploaded as data."""
    return f"cpu_mask_seed{int(seed)}"


def compute_arm(seed: Any) -> str:
    """The reported arm of one seed: the GPU compute passes alone (network and mask pass, no draw)."""
    return f"compute_seed{int(seed)}"


def distance_arm(seed: Any) -> str:
    """The reported ablation of one seed: the distance rule with the same number of removable cells kept per view."""
    return f"distance_rule_seed{int(seed)}"


def arm_names(seeds: Sequence[Any]) -> List[str]:
    """The arms the tool draws for every view: the full mesh twice (A/A), then per seed the GPU-driven arm, the CPU mask,
    the compute passes alone and the distance rule, then the constant mask and the backface arm (the gate's baseline)."""
    out: List[str] = list(ARMS_FIXED)
    for s in seeds:
        out += [gpu_arm(s), cpu_arm(s), compute_arm(s), distance_arm(s)]
    return out + [CONSTANT_ARM, BACKFACE_ARM]


def _tau_text(tau: Any) -> str:
    return f"{float(tau):.9g}"


def arm_tokens(seeds: Sequence[Any], nets: Mapping[Any, Tuple[Any, Any]], cpu_masks: Mapping[Any, Any],
               distance_masks: Mapping[Any, Any], constant_path: Any) -> List[str]:
    """Flat tool arguments in the tool's syntax (cpp/src/nosp_x123_gpu_culling.cpp): per seed --net-arm NAME=WEIGHTS:TAU (the
    GPU-driven arm), --compute-arm NAME=WEIGHTS:TAU (compute only), --mask-arm NAME=PATH for the CPU mask and the distance
    rule; then --constant FILE (one row) and --backface-point. nets[seed] = (weights file, tau); cpu_masks and distance_masks
    are (views, G) uint8 mask files. Every NAME is the arm's label (arm_names)."""
    out: List[str] = []
    for s in seeds:
        weights, tau = nets[s] if s in nets else nets[str(s)]
        cpu = cpu_masks[s] if s in cpu_masks else cpu_masks[str(s)]
        dist = distance_masks[s] if s in distance_masks else distance_masks[str(s)]
        out += ["--net-arm", f"{gpu_arm(s)}={weights}:{_tau_text(tau)}",
                "--compute-arm", f"{compute_arm(s)}={weights}:{_tau_text(tau)}",
                "--mask-arm", f"{cpu_arm(s)}={cpu}",
                "--mask-arm", f"{distance_arm(s)}={dist}"]
    out += ["--constant", str(constant_path), "--backface-point"]
    return out


def arm_names_from_tokens(tokens: Sequence[str]) -> List[str]:
    """The arm labels a token list asks the tool for, in order, with the fixed ones (full, full_b) first. The constant mask and
    the backface arm come from their own flags and are not listed here. Used by the tests to check the flow against arm_names."""
    names: List[str] = list(ARMS_FIXED)
    for flag, value in zip(tokens, tokens[1:]):
        if flag in NET_FLAGS:
            names.append(value.split("=", 1)[0])
    return names


# -- the network's weights (plan 3.2, the compute shader's input) -----------------------------------------------------

def pack_layers(layers: Sequence[Tuple[Any, Any]]) -> bytes:
    """The MLP as the compute shader and the tool's parser read it, little-endian: uint32 L (the number of layers), then L
    pairs uint32 (in, out), then per layer its W (out x in, row-major) as float32 and its b (out) as float32. ValueError when
    the layers are empty, a weight and its bias do not match, the layers do not chain, or the first layer is not N_FEATURES
    wide."""
    if not layers:
        raise ValueError("no layers")
    header: List[int] = [len(layers)]
    body = bytearray()
    prev_out = None
    for i, (w_raw, b_raw) in enumerate(layers):
        w = np.asarray(w_raw, np.float32)
        b = np.asarray(b_raw, np.float32).reshape(-1)
        if w.ndim != 2 or w.shape[0] != b.shape[0]:
            raise ValueError(f"layer {i}: weight {w.shape} and bias {b.shape} do not match")
        out_w, in_w = int(w.shape[0]), int(w.shape[1])
        if i == 0 and in_w != N_FEATURES:
            raise ValueError(f"the first layer takes {in_w} inputs, expected {N_FEATURES}")
        if prev_out is not None and in_w != prev_out:
            raise ValueError(f"layer {i} takes {in_w} inputs, the layer before gives {prev_out}")
        header += [in_w, out_w]
        body += np.ascontiguousarray(w, "<f4").tobytes() + np.ascontiguousarray(b, "<f4").tobytes()
        prev_out = out_w
    return np.asarray(header, "<u4").tobytes() + bytes(body)


def weights_data_bytes(blob: bytes) -> int:
    """The bytes of the weight values alone (W and b of every layer): what the tool counts as the weights' resident bytes.
    ValueError for a blob too short to hold its header."""
    if len(blob) < 4:
        raise ValueError("a weight blob needs a layer count")
    layers = int(np.frombuffer(blob[:4], "<u4")[0])
    header = 4 + 8 * layers
    if len(blob) < header:
        raise ValueError("a weight blob is cut short in its header")
    return len(blob) - header


def export_weights(onnx_path: Any) -> bytes:
    """The MLP of idea 100's ONNX file as the compute shader reads it (pack_layers)."""
    return pack_layers(onnx_layers(onnx_path))


def onnx_layers(onnx_path: Any) -> List[Tuple[np.ndarray, np.ndarray]]:
    """[(weight (out, in) float32, bias (out,) float32)] of idea 100's ONNX MLP, in layer order. The graph must be Gemm, Relu,
    ..., Gemm, Sigmoid (idea 100's train_nodes.py export); anything else is a ValueError. onnx is imported here only.
    The GPU batch (gpu_net.predict_keep_gpu) and the shader's blob both read the network through this."""
    import onnx
    from onnx import helper, numpy_helper

    model = onnx.load(str(onnx_path))
    graph = model.graph
    ops = [n.op_type for n in graph.node]
    gemms = [n for n in graph.node if n.op_type == "Gemm"]
    if not gemms:
        raise ValueError(f"{onnx_path}: no Gemm node; the graph is {ops}")
    expected: List[str] = []
    for i in range(len(gemms)):
        expected.append("Gemm")
        if i < len(gemms) - 1:
            expected.append("Relu")
    expected.append("Sigmoid")
    if ops != expected:
        raise ValueError(f"{onnx_path}: the graph is {ops}, expected the MLP {expected}")
    inits = {t.name: numpy_helper.to_array(t) for t in graph.initializer}
    layers: List[Tuple[np.ndarray, np.ndarray]] = []
    for node in gemms:
        attr = {a.name: helper.get_attribute_value(a) for a in node.attribute}
        if float(attr.get("alpha", 1.0)) != 1.0 or float(attr.get("beta", 1.0)) != 1.0 or int(attr.get("transA", 0)) != 0:
            raise ValueError(f"{onnx_path}: a Gemm node has alpha, beta or transA other than 1, 1, 0")
        if len(node.input) < 3 or node.input[1] not in inits or node.input[2] not in inits:
            raise ValueError(f"{onnx_path}: a Gemm node's weight or bias is not an initializer")
        w = np.asarray(inits[node.input[1]], np.float32)
        b = np.asarray(inits[node.input[2]], np.float32).reshape(-1)
        if int(attr.get("transB", 0)) != 1:
            w = w.T  # B stored as (in, out): the layout wanted is (out, in)
        layers.append((np.ascontiguousarray(w), b))
    return layers


# -- the tree's flat layouts (plan 3.1, 3.4) -------------------------------------------------------------------------

def _parents(tree: Any) -> Tuple[np.ndarray, np.ndarray]:
    """(parent (N,), leaf_of_group (G,)) of a tree with idea 100's layout: breadth-first ids (a child's id is larger than its
    parent's), left and right -1 for a leaf, group the leaf's group index (0..G-1). ValueError when the layout is not so."""
    left = np.asarray(tree.left, np.int64).reshape(-1)
    right = np.asarray(tree.right, np.int64).reshape(-1)
    group = np.asarray(tree.group, np.int64).reshape(-1)
    n = int(left.shape[0])
    if n == 0 or right.shape[0] != n or group.shape[0] != n:
        raise ValueError("the tree's left, right and group arrays must cover the same nodes")
    parent = np.full(n, -1, np.int64)
    for k in range(n):
        if left[k] >= 0:
            if not (k < left[k] < n and k < right[k] < n):
                raise ValueError(f"node {k} has a child with a smaller id (the ids must be breadth-first)")
            parent[left[k]] = k
            parent[right[k]] = k
    leaves = np.flatnonzero(left < 0)
    gids = group[leaves]
    if sorted(gids.tolist()) != list(range(leaves.size)):
        raise ValueError("the leaves' group indices must be 0..G-1")
    leaf_of_group = np.empty(leaves.size, np.int64)
    leaf_of_group[gids] = leaves
    return parent, leaf_of_group


def ancestor_paths(tree: Any) -> bytes:
    """The per-leaf ancestor lists the mask pass reads, in group order, little-endian: for each group g, uint32 count, then
    count uint32 node ids from the root (id 0) down to the leaf itself, inclusive (the tool's --paths layout). ValueError on a
    layout that _parents rejects."""
    parent, leaf_of_group = _parents(tree)
    out = bytearray()
    for leaf in leaf_of_group:
        path: List[int] = []
        k = int(leaf)
        while k >= 0:
            path.append(k)
            k = int(parent[k])
        path.reverse()
        out += np.asarray([len(path)], "<u4").tobytes()
        out += np.asarray(path, "<u4").tobytes()
    return bytes(out)


def removable_bytes(removable: Any) -> bytes:
    """The removable flags, one uint8 per group (1 = the group may be removed), row order = group order."""
    r = np.asarray(removable, bool).reshape(-1)
    if r.size == 0:
        raise ValueError("no group")
    return np.ascontiguousarray(r.astype(np.uint8)).tobytes()


# -- the CPU reference of the GPU mask pass (plan 3, mask and draw list) ---------------------------------------------

def cell_mask_reference(keep_prob: Any, tree: Any, tau: Any, removable: Any) -> np.ndarray:
    """(views, G) uint8 mask, 1 = draw the cell. A leaf is kept when every node on its path from the root has keep_prob >=
    tau (idea 100's walk, written as a path rule; the two agree, which the tests check on a small tree). A non-removable
    cell is always kept. keep_prob is (views, N). ValueError on a shape mismatch."""
    kp = np.asarray(keep_prob, np.float64)
    parent, leaf_of_group = _parents(tree)
    n = int(parent.shape[0])
    if kp.ndim != 2 or kp.shape[1] != n:
        raise ValueError(f"keep_prob must be (views, {n}), got {kp.shape}")
    rem = np.asarray(removable, bool).reshape(-1)
    if rem.shape[0] != leaf_of_group.shape[0]:
        raise ValueError(f"removable must cover {leaf_of_group.shape[0]} groups, got {rem.shape[0]}")
    ok = kp >= float(tau)
    kept_node = np.zeros(kp.shape, bool)
    for k in range(n):  # parents before children (breadth-first ids)
        kept_node[:, k] = ok[:, k] if parent[k] < 0 else ok[:, k] & kept_node[:, parent[k]]
    kept = kept_node[:, leaf_of_group]
    return np.ascontiguousarray((kept | ~rem[None, :]).astype(np.uint8))


# -- ablations (reported only) ---------------------------------------------------------------------------------------

def constant_mask(train_visible: Any, share: float = 0.999) -> np.ndarray:
    """(G,) uint8 constant mask: the groups are sorted by how often they are visible on the training poses, and the least
    visible ones are dropped while the visibility they carry stays within (1 - share) of all visibility. share 1 drops only
    the groups never visible. No visibility at all keeps every group. ValueError on a non-2-D input or share outside (0, 1]."""
    vis = np.asarray(train_visible, bool)
    if vis.ndim != 2 or vis.shape[0] == 0 or vis.shape[1] == 0:
        raise ValueError(f"train_visible must be a non-empty (poses, G) array, got {vis.shape}")
    if not (0.0 < float(share) <= 1.0):
        raise ValueError(f"share must be in (0, 1], got {share!r}")
    counts = vis.sum(axis=0).astype(np.int64)
    total = int(counts.sum())
    keep = np.ones(counts.shape[0], np.uint8)
    if total == 0:
        return keep
    budget = (1.0 - float(share)) * total
    dropped = 0
    for g in np.argsort(counts, kind="stable"):
        if dropped + int(counts[g]) > budget:
            break
        dropped += int(counts[g])
        keep[g] = 0
    return keep


def distance_rule_mask(cameras: Any, centroids: Any, removable: Any, keep_count: Any) -> np.ndarray:
    """(V, G) uint8 distance rule: per camera, the keep_count removable groups whose centroids are nearest to it are drawn,
    the other removable groups are not; non-removable groups are always drawn. keep_count is the number of removable cells
    the CPU mask keeps on the calibration poses (the flow passes it), so both rules spend the same budget. ValueError on shape
    errors."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 3)
    cen = np.asarray(centroids, np.float64).reshape(-1, 3)
    rem = np.asarray(removable, bool).reshape(-1)
    if cam.shape[0] == 0 or cen.shape[0] != rem.shape[0]:
        raise ValueError(f"cameras {cam.shape} and centroids {cen.shape} with removable {rem.shape} do not match")
    k = int(keep_count)
    if k < 0:
        raise ValueError("keep_count must not be negative")
    out = np.zeros((cam.shape[0], rem.shape[0]), np.uint8)
    out[:, ~rem] = 1
    rem_idx = np.flatnonzero(rem)
    for v in range(cam.shape[0]):
        d = np.linalg.norm(cen[rem_idx] - cam[v], axis=1)
        out[v, rem_idx[np.argsort(d, kind="stable")][:k]] = 1
    return out


# -- guards (plan 2: INCOMPLETE, never a verdict) ---------------------------------------------------------------------

def degenerate(masks: Any, constant_mask_row: Any, removable: Any) -> bool:
    """True when the network decides nothing for one mesh and seed: (a) its mask is the same on every view, or (b) it keeps
    every removable cell on every view, or drops every one, or (c) the cells it removes are all removed by the constant
    mask as well. masks is the GPU pass's (views, G) readback; constant_mask_row (G,) and removable (G,) are the flow's.
    A mesh with no removable cell is degenerate too. ValueError on shape errors or empty input."""
    m = np.asarray(masks).astype(bool)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] == 0:
        raise ValueError(f"masks must be a non-empty (views, G) array, got {m.shape}")
    c = np.asarray(constant_mask_row).astype(bool).reshape(-1)
    rem = np.asarray(removable, bool).reshape(-1)
    if c.shape[0] != m.shape[1] or rem.shape[0] != m.shape[1]:
        raise ValueError(f"masks {m.shape}, constant {c.shape} and removable {rem.shape} must cover the same groups")
    if not rem.any():
        return True
    same_everywhere = bool((m == m[0:1]).all())
    removable_cells = m[:, rem]
    keeps_all = bool(removable_cells.all())
    drops_all = not bool(removable_cells.any())
    removed_net = (~m) & rem[None, :]
    removed_constant = (~c) & rem
    nothing_beyond = not bool((removed_net & ~removed_constant[None, :]).any())
    return same_everywhere or keeps_all or drops_all or nothing_beyond


def hole_shares(visible: Any, mask: Any) -> Tuple[float, float]:
    """(pooled, worst view) share of the visible cells the mask draws as 0. A view with no visible cell counts 0. ValueError on
    a shape mismatch."""
    vis = np.asarray(visible, bool)
    drawn = np.asarray(mask).astype(bool)
    if vis.shape != drawn.shape or vis.ndim != 2:
        raise ValueError(f"visible {vis.shape} and mask {drawn.shape} must be the same (views, G) shape")
    holes = vis & ~drawn
    total = int(vis.sum())
    pooled = float(holes.sum()) / total if total else 0.0
    per_view = vis.sum(axis=1)
    worst = float(np.max(np.where(per_view > 0, holes.sum(axis=1) / np.maximum(per_view, 1), 0.0))) if vis.shape[0] else 0.0
    return pooled, worst


def hole_guard_trips(pooled: Any, budget: Any, factor: Any = HOLE_GUARD_FACTOR) -> bool:
    """True when the pooled hole share is above factor x idea 100's hole budget: the guard that ends the run INCOMPLETE. The
    hole share is never a gate criterion. ValueError for a negative budget or a factor that is not positive."""
    if not float(budget) >= 0.0:
        raise ValueError(f"the hole budget must not be negative, got {budget!r}")
    if not float(factor) > 0.0:
        raise ValueError(f"the hole guard factor must be positive, got {factor!r}")
    return float(pooled) > float(factor) * float(budget)


# -- readbacks against the CPU reference (reported only) -------------------------------------------------------------

def mask_mismatches(gpu: Any, cpu: Any) -> int:
    """The number of cells where the GPU mask and the CPU mask differ. ValueError on a shape mismatch."""
    g = np.asarray(gpu).astype(bool)
    c = np.asarray(cpu).astype(bool)
    if g.shape != c.shape:
        raise ValueError(f"gpu {g.shape} and cpu {c.shape} masks must have the same shape")
    return int(np.count_nonzero(g != c))


def max_abs_diff(a: Any, b: Any) -> float:
    """The largest absolute difference of two keep-probability arrays (float64). ValueError on a shape mismatch or no value."""
    x = np.asarray(a, np.float64)
    y = np.asarray(b, np.float64)
    if x.shape != y.shape or x.size == 0:
        raise ValueError(f"arrays {x.shape} and {y.shape} must match and be non-empty")
    return float(np.max(np.abs(x - y)))


# -- upload and memory (plan 2, gate criteria) -----------------------------------------------------------------------

def upload_ok(bytes_per_frame: Any, limit: int = UPLOAD_LIMIT_BYTES) -> bool:
    """True when the CPU-to-GPU bytes per frame are at most the limit (the gate's 256). ValueError for a negative count."""
    if float(bytes_per_frame) < 0.0:
        raise ValueError(f"bytes per frame must not be negative, got {bytes_per_frame!r}")
    return float(bytes_per_frame) <= float(limit)


def memory_ratio(bytes_net: Any, bytes_full: Any, weights_bytes: Any) -> float:
    """The GPU pass's resident bytes without the network's weight values, over the full mesh's (the gate's memory criterion,
    at most 1.10). The tool counts the weight values (W and b) as the weights' bytes; the descriptors and activations stay in.
    ValueError when the full mesh's bytes are not positive or the weights are negative."""
    if not float(bytes_full) > 0.0:
        raise ValueError(f"the full mesh's bytes must be positive, got {bytes_full!r}")
    if float(weights_bytes) < 0.0:
        raise ValueError("the weights' bytes must not be negative")
    return (float(bytes_net) - float(weights_bytes)) / float(bytes_full)


def memory_ok(bytes_net: Any, bytes_full: Any, weights_bytes: Any, factor: float = MEMORY_FACTOR) -> bool:
    """True when the GPU pass's resident bytes are at most factor x the full mesh's plus the network's weights (plan 2)."""
    if not float(factor) >= 0.0:
        raise ValueError("factor must not be negative")
    if not float(bytes_full) > 0.0:
        raise ValueError(f"the full mesh's bytes must be positive, got {bytes_full!r}")
    return float(bytes_net) <= float(factor) * float(bytes_full) + float(weights_bytes)


# -- pass time -------------------------------------------------------------------------------------------------------

def gpu_times(gpu_ns: Any, arm: str = "") -> np.ndarray:
    """Per view GPU ns of one arm (float64). The pooled statistic is GPU time only (plan section 2). ValueError when a value
    is not finite and positive."""
    g = np.asarray(gpu_ns, np.float64).reshape(-1)
    if not (np.isfinite(g).all() and (g > 0.0).all()):
        raise ValueError(f"arm {arm!r}: a GPU time is not finite and positive")
    return g
