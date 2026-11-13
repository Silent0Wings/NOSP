"""
Idea 112 (a material and state sort learned together with the draw order): the gate sentence, its note, its GateSpec, the
synthetic material ids, the state sort (the baseline), the oracle order used as the training target, the pair features
and the pixel-difference counter. Numbers in, numbers out; numpy only, no import of another idea (only the engine's
gate_spec, as idea 97's pick_core does).
Plan: .ignore/implementation/plan_state_sort_order.md sections 2, 3.1 to 3.4.

    GATE, DECLARED, GATE_SPEC      the proposed gate sentence (plan section 2, verbatim), its note and its GateSpec
    split_materials                deterministic shader and texture id per group (plan 3.2; a fixed seed, no other source)
    state_sort_order               the baseline: shader, then texture, then front to back (plan 3.1)
    count_switches                 state switches of an order: changes of (shader, texture) between consecutive draws
    oracle_order, rank_targets     the training target: a depth window with a state sort inside it (plan 3.3)
    pair_features                  the 10 network inputs of one view, one row per group (plan 3.4)
    diff_pixels                    the count of pixels that differ between two frames (reported, never gated)
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, List, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

# The sentence of plan section 2, verbatim (one string, split across literals only for line length). PROPOSED: the owner
# confirms or changes it by multiple choice before any run.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on the synthetic material and "
        "texture ids of section 3.2 with idea 89's held-out far cap views (cap_holdout at distance shells 2, 4 and 8), taking "
        "each mesh's worst of 3 seeds: pooled median GPU time on the RTX 3080 of N = 512 repeated draws per timer query of the "
        "mesh's draw set in the learned order (the network's sort key per view, state switches counted, not timed "
        "separately) / that of the state sort (the same draw set sorted by shader, then texture, front to back within each "
        "state) < 1, the median over the tier's meshes, and the upper end of its 95 % bootstrap CI over whole directions "
        "(10000 resamples, seed 20261109), resampled jointly across the tier's meshes, < 1, with two draws of one mesh never "
        "timed back to back. Per tier, a pooled A/A control (the state sort timed twice, on two separate uploads of the mesh) "
        "must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has fewer than "
        "3 meshes, or if the renderer is not the RTX 3080, the verdict is INCOMPLETE, recorded BLOCKED. Image quality and "
        "correctness (pixel differences against the state sort) are reported only.")
DECLARED = ("PROPOSED 2026-11-13, not yet confirmed by the owner (plan_state_sort_order.md section 2)")

UNITS_EXPECTED = 3
FEATURES = 10  # the width of pair_features

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_statesort", "<", 1.0), Criterion("ci_upper_vs_statesort", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the same draw set sorted by shader, then texture, front to back within each state (the usual engine key), "
             "timed in the same rounds on the same cap views",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's worst-seed "
          "pooled ratio (learned order GPU draw) / (state sort GPU draw), with a percentile CI from resampling the shared cap "
          "direction ids jointly across the tier's meshes (idea 56's draws, 10000, seed 20261109); the tier's pooled A/A "
          "control (statesort_b / statesort, the same statistic) is read before the gate; the state switches, the ONNX "
          "inference time per view, the kept triangles and the pixel differences are reported, never gated")


# -- the synthetic ids (plan 3.2) -------------------------------------------------------------------------------------

def split_materials(groups: int, mesh_index: int, shaders: int, textures: int, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """Shader and texture id per group, drawn from default_rng([seed, mesh_index]): shader in [0, shaders), texture in
    [0, textures). Deterministic for a fixed (seed, mesh_index); the only source of material ids in this idea.
    ValueError for a group count below 1 or fewer than 1 shader or texture."""
    if groups < 1 or shaders < 1 or textures < 1:
        raise ValueError("groups, shaders and textures must each be at least 1")
    rng = np.random.default_rng([int(seed), int(mesh_index)])
    shader = rng.integers(0, shaders, size=groups, dtype=np.int64)
    texture = rng.integers(0, textures, size=groups, dtype=np.int64)
    return shader, texture


# -- the baseline and the counts (plan 3.1) ---------------------------------------------------------------------------

def state_sort_order(draw_set: Any, shader: Any, texture: Any, distance: Any) -> np.ndarray:
    """The baseline order of a view's draw set: the group indices sorted by shader, then texture, then distance (front to
    back); ties by group index (np.lexsort is stable on the index order). `draw_set` is the group indices kept by the
    view. ValueError for mismatched per-group arrays."""
    ids = np.asarray(draw_set, np.int64).reshape(-1)
    sh = np.asarray(shader, np.int64).reshape(-1)
    te = np.asarray(texture, np.int64).reshape(-1)
    d = np.asarray(distance, np.float64).reshape(-1)
    if not (sh.shape == te.shape == d.shape):
        raise ValueError(f"shader {sh.shape}, texture {te.shape} and distance {d.shape} must cover the same groups")
    if ids.size == 0:
        return ids
    # Keys are the group's values taken in the draw set's own order, so the sort is over the drawn groups only.
    order = np.lexsort((ids, d[ids], te[ids], sh[ids]))  # primary: shader; then texture; then distance; then index
    return ids[order]


def learned_order(draw_set: Any, keys: Any) -> np.ndarray:
    """The learned order of a view's draw set: the group indices sorted by the network's key (ascending), ties by group
    index. Mirrors the tool's learned arm (plan 3.5). ValueError for a key that is not finite."""
    ids = np.asarray(draw_set, np.int64).reshape(-1)
    k = np.asarray(keys, np.float64).reshape(-1)
    if not np.isfinite(k[ids]).all():
        raise ValueError("a key of a drawn group is not finite")
    if ids.size == 0:
        return ids
    order = np.lexsort((ids, k[ids]))
    return ids[order]


def count_switches(order: Any, shader: Any, texture: Any) -> int:
    """State switches of an order: the number of consecutive pairs whose (shader, texture) differ. An order of one draw or
    none has no switch."""
    o = np.asarray(order, np.int64).reshape(-1)
    if o.size < 2:
        return 0
    sh = np.asarray(shader, np.int64)[o]
    te = np.asarray(texture, np.int64)[o]
    return int(np.count_nonzero((sh[1:] != sh[:-1]) | (te[1:] != te[:-1])))


# -- the training target (plan 3.3) -----------------------------------------------------------------------------------

def oracle_order(depth: Any, shader: Any, texture: Any, window: float) -> np.ndarray:
    """Rank per group (int64, a permutation of 0..G-1) for one view. Visible groups (finite depth) are taken in depth order;
    a window opens at the nearest unassigned group d0 and takes every unassigned group with depth at most d0 + window; the
    groups of a window are stably sorted by (shader, texture), and windows follow each other. Invisible groups (inf depth)
    come after every visible group, in index order. ValueError for a negative window or mismatched arrays."""
    d = np.asarray(depth, np.float64).reshape(-1)
    sh = np.asarray(shader, np.int64).reshape(-1)
    te = np.asarray(texture, np.int64).reshape(-1)
    if float(window) < 0.0:
        raise ValueError("window must not be negative")
    if not (d.shape == sh.shape == te.shape):
        raise ValueError(f"depth {d.shape}, shader {sh.shape} and texture {te.shape} must cover the same groups")
    g = d.shape[0]
    vis = np.flatnonzero(np.isfinite(d))
    seq: List[int] = []
    if vis.size:
        by_depth = vis[np.lexsort((vis, d[vis]))]  # primary: depth; ties by index
        i = 0
        while i < by_depth.size:
            limit = d[by_depth[i]] + float(window)
            j = i
            while j < by_depth.size and d[by_depth[j]] <= limit:
                j += 1
            block = by_depth[i:j]
            block = block[np.lexsort((block, te[block], sh[block]))]
            seq.extend(int(x) for x in block)
            i = j
    hidden = np.flatnonzero(~np.isfinite(d))
    seq.extend(int(x) for x in hidden)
    rank = np.empty(g, np.int64)
    rank[np.asarray(seq, np.int64)] = np.arange(g, dtype=np.int64)
    return rank


def rank_targets(depth_rows: Any, shader: Any, texture: Any, window: float) -> np.ndarray:
    """(V, G) float32 targets: oracle_order's rank divided by G - 1 (a value in [0, 1]), one row per training view. A single
    group gives 0. ValueError for a non-2-D depth array."""
    d = np.asarray(depth_rows, np.float64)
    if d.ndim != 2:
        raise ValueError(f"depth_rows must be (V, G), got {d.shape}")
    g = d.shape[1]
    out = np.zeros((d.shape[0], g), np.float32)
    for v in range(d.shape[0]):
        rank = oracle_order(d[v], shader, texture, window)
        out[v] = rank / float(max(g - 1, 1))
    return out


# -- the network inputs (plan 3.4) ------------------------------------------------------------------------------------

def pair_features(camera: Any, centroids: Any, normals: Any, triangles: Any, shader: Any, texture: Any, rig_centre: Any,
                  unit_radius: float, shaders: int, textures: int) -> np.ndarray:
    """(G, 10) float32 for one camera position. Columns: the unit direction of (camera - rig) (3), log(|camera - rig| /
    unit_radius) (1), the bias 1.0 (1), log(|centroid - camera| / unit_radius) (1), the dot of the group normal with the
    unit view direction from the group to the camera (1), shader / (shaders - 1) (1), texture / (textures - 1) (1), and
    log1p(triangles) / 10 (1). ValueError for a camera at the rig centre, a camera on a centroid, a non-positive radius or
    shapes that do not match."""
    cam = np.asarray(camera, np.float64).reshape(3)
    c = np.asarray(centroids, np.float64).reshape(-1, 3)
    n = np.asarray(normals, np.float64).reshape(-1, 3)
    tri = np.asarray(triangles, np.float64).reshape(-1)
    sh = np.asarray(shader, np.float64).reshape(-1)
    te = np.asarray(texture, np.float64).reshape(-1)
    rig = np.asarray(rig_centre, np.float64).reshape(3)
    radius = float(unit_radius)
    if not (np.isfinite(radius) and radius > 0.0):
        raise ValueError(f"unit_radius must be a positive number, got {unit_radius!r}")
    if not (c.shape[0] == n.shape[0] == tri.shape[0] == sh.shape[0] == te.shape[0]):
        raise ValueError("centroids, normals, triangles, shader and texture must cover the same groups")
    if int(shaders) < 2 or int(textures) < 2:
        raise ValueError("shaders and textures must be at least 2 to scale their ids")
    d_rig = cam - rig
    r_rig = float(np.linalg.norm(d_rig))
    if r_rig <= 0.0:
        raise ValueError("the camera lies at the rig centre, which has no direction")
    unit_rig = d_rig / r_rig
    to_cam = cam[None, :] - c
    dist = np.linalg.norm(to_cam, axis=1)
    if (dist <= 0.0).any():
        raise ValueError("the camera lies on a group centroid, which has no view direction")
    view = to_cam / dist[:, None]
    out = np.empty((c.shape[0], FEATURES), np.float64)
    out[:, 0:3] = unit_rig[None, :]
    out[:, 3] = np.log(r_rig / radius)
    out[:, 4] = 1.0
    out[:, 5] = np.log(dist / radius)
    out[:, 6] = np.einsum("gk,gk->g", n, view)
    out[:, 7] = sh / float(shaders - 1)
    out[:, 8] = te / float(textures - 1)
    out[:, 9] = np.log1p(tri) / 10.0
    return out.astype(np.float32)


# -- the reported pixel count (plan 3.5) ------------------------------------------------------------------------------

def diff_pixels(frame_a: Any, frame_b: Any) -> int:
    """The number of pixels whose colour differs between two frames of the same size (a pixel differs when any channel
    does). Reported, never gated. ValueError for frames of different shape."""
    a = np.asarray(frame_a)
    b = np.asarray(frame_b)
    if a.shape != b.shape:
        raise ValueError(f"frames {a.shape} and {b.shape} differ in shape")
    if a.ndim == 3:
        return int(np.count_nonzero((a != b).any(axis=2)))
    return int(np.count_nonzero(a != b))
