"""
Idea 151 (idea 120's fixed variant: the frustum decision and its network on the GPU): the proposed gate and its GateSpec,
the scene and network files the tool reads, the reference forward pass, the readers of the tool's files, the room, the
unearned mark and the estimate. Numbers in, numbers out; numpy only. Idea 120's core (frustum math, triangle groups,
box classes, threshold rule, guard) is loaded by path and called, never edited.
Plan: .ignore/implementation/plan_frustum_early_stop_gpu_network.md.

    GATE, DECLARED, GATE_SPEC     the PROPOSED gate sentence, its note and its GateSpec (the owner confirms it)
    Q120                          idea 120's frustum_early_stop_core, loaded by path
    group_geometry                the mesh sorted by triangle group: group boxes, index ranges, index buffer
    in_view_labels                (V, G) bool: the exact test keeps the group (its box is not outside the view)
    split_holdout                 seeded fit / held-out rows of the training views
    layers_from_state             the Linear layers of a trained state dict as (weights, biases)
    forward_logits                the network's logits, numpy float32 (the CPU reference of every other path)
    write_scene_bin, read_scene_bin, write_net_bin, read_net_bin   the binary files of the tool
    read_tool_csv                 the tool's CSV files: '#' header lines, then rows
    view_medians, percentiles     per-view medians over the rounds; p50 / p95 / p99 of a column
    room_share                    the most a perfect early stop could take off the exact arm's frame time
    unearned_flags                the summary's mark on a PASS
    train_units, timing_units, scale_seconds, budget_problem      the estimate
"""
from __future__ import annotations

import csv
import importlib.util
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

_PLAYGROUND = Path(__file__).resolve().parents[2]
_SHARED = _PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402

IDEA120_CORE = "playground/120_frustum_early_stop/scripts/frustum_early_stop_core.py"


def _load_120() -> Any:
    name = "idea120_frustum_core"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, _PLAYGROUND.parent / IDEA120_CORE)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


Q120 = _load_120()
N_FEATURES = Q120.N_FEATURES  # 8: unit direction (3), log radius, bias, look direction (3)
VIEW_FLOATS = 48              # per view in scene.bin: 6 planes x 4, 8 features, the 4x4 view-projection (row-major)
MAX_WIDTH = 128               # the tool's hidden pass holds layers up to this width
MAX_HIDDEN = 4

# PROPOSED, not declared: the owner confirms it before a full run counts. One string, split only for line length.
GATE = ("for every size tier of idea 95 (T100k, T250k, T500k), on idea 96's 9 merged meshes, on 48 of idea 95's measured "
        "camera poses per mesh (each kept where the exact test keeps between 5 % and 95 % of the mesh's triangle groups, "
        "drawn with seed 20261121), taking each mesh's worst of 3 seeds: the median over the tier's meshes of the pooled "
        "sum over views of the frame time (glFinish to glFinish: the decision's compute passes on the GPU, the network's "
        "hidden and output layers included, then the indirect draw that reads the decision on the GPU) of the network arm "
        "(a group whose logit is at least tau is kept with no box test, every other group gets the six-plane box test) / "
        "the same pooled sum for the exact arm (every group's box tested against the six planes in one compute pass, the "
        "same draw) < 1, and the upper end of its 95 % bootstrap CI over whole directions (10000 resamples, seed "
        "20261109), resampled jointly across the tier's meshes, < 1. Per tier, a pooled A/A control (the exact arm timed "
        "twice) must have a CI half-width of at most 0.5 % and a ratio within 0.25 % of 1; if it does not, if a tier has "
        "fewer than 3 meshes, if the renderer is not the NVIDIA GPU, or if the learned output is degenerate on any mesh "
        "and seed (the same on every view, accepts every group or none), the verdict is INCOMPLETE, recorded BLOCKED. The "
        "time per decision (p50, p95, p99), the decision time alone against the exact arm, the floor arm (every group "
        "kept, no test, no network), the extra kept groups and the missed groups are reported only; a PASS whose decision "
        "time alone is not below the exact arm's is marked unearned in the summary.")
DECLARED = ("PROPOSED 2026-11-18, not declared (the owner confirms the gate); built, not run; the pre-check expects no room "
            "(plan_frustum_early_stop_gpu_network.md section 3)")

UNITS_EXPECTED = 3

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_frame", "<", 1.0), Criterion("ci_upper_frame", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline="the exact frustum test done on the GPU: every triangle group's box against the six planes in one compute "
             "pass, the answer written as indirect draw commands and drawn from there, timed on the same views in the "
             "same rounds",
    notes="one row per size tier (T100k, T250k, T500k): the median over the tier's 3 merged meshes of each mesh's "
          "worst-seed pooled ratio of the network arm's frame time to the exact arm's, with a percentile CI from "
          "resampling the shared direction indices jointly across the tier's meshes (idea 56's draws, 10000, seed "
          "20261109); the network runs in the timed frame (hidden pass and output layer on the GPU, weights in GPU "
          "buffers, no read-back); the tier's pooled A/A control (exact_b / exact) is read before the gate; the "
          "degenerate-output guard ends the run BLOCKED before any timing; the decision time alone, its percentiles, the "
          "floor arm, the room, the extra and missed groups are reported, never gated")


# -- geometry ----------------------------------------------------------------------------------------------------------

def group_geometry(triangles: Any, group_of: Any, group_lo: Any, group_hi: Any) -> Dict[str, np.ndarray]:
    """The mesh sorted by triangle group, as the tool draws it: boxes (G, 8) float32 (lo xyz, 0, hi xyz, 0), ranges
    (G, 2) uint32 (first index, index count) and the index buffer (3 x triangles,) uint32 in group order (stable, so the
    triangle order inside a group is the mesh's). ValueError when a group has no triangle or the shapes disagree."""
    tri = np.asarray(triangles, np.int64).reshape(-1, 3)
    gof = np.asarray(group_of, np.int64).reshape(-1)
    lo, hi = np.asarray(group_lo, np.float64), np.asarray(group_hi, np.float64)
    if gof.shape[0] != tri.shape[0] or lo.shape != hi.shape or lo.ndim != 2 or lo.shape[1] != 3:
        raise ValueError("triangles, group_of and the group bounds do not agree")
    groups = lo.shape[0]
    counts = np.bincount(gof, minlength=groups)
    if counts.shape[0] != groups or (counts == 0).any():
        raise ValueError("every group needs at least one triangle and every triangle a known group")
    order = np.argsort(gof, kind="stable")
    first = np.concatenate([[0], np.cumsum(counts)[:-1]])
    boxes = np.zeros((groups, 8), np.float32)
    boxes[:, 0:3], boxes[:, 4:7] = lo, hi
    ranges = np.stack([3 * first, 3 * counts], axis=1).astype(np.uint32)
    return {"boxes": boxes, "ranges": ranges, "indices": tri[order].reshape(-1).astype(np.uint32)}


def in_view_labels(planes: Any, boxes: Any) -> np.ndarray:
    """(V, G) bool: the exact test keeps the group (idea 120's classify_nodes says INTERSECT or INSIDE). boxes (G, 8) as
    group_geometry writes them, read back as float32 so the labels are those of the boxes the tool tests."""
    b = np.asarray(boxes, np.float32)
    if b.ndim != 2 or b.shape[1] != 8:
        raise ValueError(f"boxes must be (G, 8), got {b.shape}")
    return Q120.classify_nodes(planes, b[:, 0:3], b[:, 4:7]) != Q120.OUTSIDE


def split_holdout(n_rows: int, seed: int, fraction: float) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), sorted: the held-out rows are the first max(1, round(fraction x n)) of a permutation
    from np.random.default_rng(seed) (idea 100's rule). ValueError when no fit row or no held row is left."""
    n = int(n_rows)
    k = max(1, int(round(float(fraction) * n)))
    if n < 2 or k >= n:
        raise ValueError(f"cannot hold out {k} of {n} rows")
    perm = np.random.default_rng(int(seed)).permutation(n)
    return np.sort(perm[k:]).astype(np.int64), np.sort(perm[:k]).astype(np.int64)


# -- the network ---------------------------------------------------------------------------------------------------------

def layers_from_state(state: Dict[str, Any]) -> Tuple[List[np.ndarray], List[np.ndarray]]:
    """(weights, biases) of an nn.Sequential(Linear, ReLU, ..., Linear) state dict (keys '0.weight', '0.bias', '2.weight',
    ...): weights[l] is (out, in) float32, biases[l] (out,) float32, in layer order."""
    idx = sorted({int(k.split(".")[0]) for k in state})
    weights = [np.asarray(state[f"{i}.weight"], np.float32) for i in idx]
    biases = [np.asarray(state[f"{i}.bias"], np.float32) for i in idx]
    check_layers(weights, biases)
    return weights, biases


def check_layers(weights: Sequence[np.ndarray], biases: Sequence[np.ndarray]) -> List[int]:
    """The layer sizes [8, hidden..., outputs] of a network the tool can run. ValueError otherwise."""
    if len(weights) != len(biases) or not 2 <= len(weights) <= MAX_HIDDEN + 1:
        raise ValueError(f"the tool runs 1 to {MAX_HIDDEN} hidden layers, got {len(weights) - 1}")
    dims = [int(weights[0].shape[1])]
    for w, b in zip(weights, biases):
        if w.ndim != 2 or b.shape != (w.shape[0],) or w.shape[1] != dims[-1]:
            raise ValueError("the layers do not chain")
        dims.append(int(w.shape[0]))
    if dims[0] != N_FEATURES or max(dims[1:-1]) > MAX_WIDTH:
        raise ValueError(f"the network must read {N_FEATURES} features and have hidden layers of at most {MAX_WIDTH}")
    return dims


def forward_logits(weights: Sequence[np.ndarray], biases: Sequence[np.ndarray], features: Any) -> np.ndarray:
    """(V, outputs) float32 logits: ReLU after every layer but the last. The reference of the GPU paths."""
    x = np.asarray(features, np.float32)
    last = len(weights) - 1
    for l, (w, b) in enumerate(zip(weights, biases)):
        x = x @ np.asarray(w, np.float32).T + np.asarray(b, np.float32)
        if l < last:
            x = np.maximum(x, 0.0)
    return x.astype(np.float32)


def write_net_bin(path: Any, weights: Sequence[np.ndarray], biases: Sequence[np.ndarray]) -> Path:
    """'N151', uint32 layers, uint32 dims[layers + 1], then per layer W (out x in, row-major) and b, float32."""
    dims = check_layers(weights, biases)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        f.write(b"N151")
        f.write(struct.pack("<I", len(weights)))
        np.asarray(dims, "<u4").tofile(f)
        for w, b in zip(weights, biases):
            np.asarray(w, "<f4").tofile(f)
            np.asarray(b, "<f4").tofile(f)
    return out


def read_net_bin(path: Any) -> Tuple[List[np.ndarray], List[np.ndarray]]:
    raw = Path(path).read_bytes()
    if raw[:4] != b"N151":
        raise ValueError(f"{path}: not a network file of idea 151")
    layers = struct.unpack_from("<I", raw, 4)[0]
    dims = np.frombuffer(raw, "<u4", layers + 1, 8).astype(int)
    pos = 8 + 4 * (layers + 1)
    weights, biases = [], []
    for l in range(layers):
        n_w = int(dims[l + 1] * dims[l])
        weights.append(np.frombuffer(raw, "<f4", n_w, pos).reshape(dims[l + 1], dims[l]).copy())
        pos += 4 * n_w
        biases.append(np.frombuffer(raw, "<f4", int(dims[l + 1]), pos).copy())
        pos += 4 * int(dims[l + 1])
    if pos != len(raw):
        raise ValueError(f"{path}: {len(raw)} bytes, its header says {pos}")
    return weights, biases


# -- the scene file ------------------------------------------------------------------------------------------------------

def write_scene_bin(path: Any, boxes: Any, ranges: Any, planes: Any, features: Any, view_projs: Any, vertices: Any,
                    indices: Any) -> Path:
    """'X151', uint32 version 1, groups, views, vertices, indices; then boxes (G, 8) f4, ranges (G, 2) u4, the views
    (V, 48) f4 (planes 24, features 8, view-projection 16 row-major), vertices (N, 3) f4, indices u4."""
    bx = np.asarray(boxes, "<f4")
    rg = np.asarray(ranges, "<u4")
    pl = np.asarray(planes, "<f4")
    ft = np.asarray(features, "<f4")
    vp = np.asarray(view_projs, "<f4")
    vt = np.asarray(vertices, "<f4").reshape(-1, 3)
    ix = np.asarray(indices, "<u4").reshape(-1)
    g, v = bx.shape[0], pl.shape[0]
    if bx.shape != (g, 8) or rg.shape != (g, 2) or pl.shape != (v, 6, 4) or ft.shape != (v, N_FEATURES) \
            or vp.shape != (v, 4, 4) or g == 0 or v == 0 or ix.size == 0 or ix.size % 3:
        raise ValueError("scene arrays do not agree: boxes (G, 8), ranges (G, 2), planes (V, 6, 4), features (V, 8), "
                         "view-projections (V, 4, 4), triangles")
    if int((rg[:, 0].astype(np.int64) + rg[:, 1]).max()) > ix.size or int(ix.max()) >= vt.shape[0]:
        raise ValueError("an index range or a vertex index is out of range")
    views = np.concatenate([pl.reshape(v, 24), ft, vp.reshape(v, 16)], axis=1)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        f.write(b"X151")
        f.write(struct.pack("<5I", 1, g, v, vt.shape[0], ix.size))
        for a in (bx, rg, views.astype("<f4"), vt, ix):
            a.tofile(f)
    return out


def read_scene_bin(path: Any) -> Dict[str, np.ndarray]:
    raw = Path(path).read_bytes()
    if raw[:4] != b"X151" or struct.unpack_from("<I", raw, 4)[0] != 1:
        raise ValueError(f"{path}: not a version 1 scene file of idea 151")
    g, v, nv, ni = struct.unpack_from("<4I", raw, 8)
    pos = 24
    out: Dict[str, np.ndarray] = {}
    for key, dtype, shape in (("boxes", "<f4", (g, 8)), ("ranges", "<u4", (g, 2)), ("views", "<f4", (v, VIEW_FLOATS)),
                              ("vertices", "<f4", (nv, 3)), ("indices", "<u4", (ni,))):
        n = int(np.prod(shape))
        out[key] = np.frombuffer(raw, dtype, n, pos).reshape(shape).copy()
        pos += 4 * n
    if pos != len(raw):
        raise ValueError(f"{path}: {len(raw)} bytes, its header says {pos}")
    return out


# -- the tool's files ----------------------------------------------------------------------------------------------------

def read_tool_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """'#' lines are the header (key,value), then the column line and the rows."""
    head: Dict[str, str] = {}
    body: List[str] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            key, _, value = line[1:].strip().partition(",")
            head[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return head, list(csv.DictReader(body))


def header_problems(head: Dict[str, str], *, warmup: int, repeats: int, width: int, height: int, groups: int,
                    views: int, renderer_required: str) -> List[str]:
    """What the samples header says against what the flow asked for. A wrong renderer or battery power is listed first."""
    out: List[str] = []
    if renderer_required and renderer_required.lower() not in head.get("renderer", "").lower():
        out.append(f"renderer {head.get('renderer')!r} is not {renderer_required}")
    if head.get("power") != "ac":
        out.append(f"power {head.get('power')!r}")
    for key, want in (("warmup", warmup), ("repeats", repeats), ("width", width), ("height", height), ("groups", groups),
                      ("views", views)):
        if head.get(key) != str(int(want)):
            out.append(f"{key} {head.get(key)!r}, asked {want}")
    return out


def view_medians(rows: Sequence[Dict[str, str]], arms: Sequence[str], views: int, repeats: int,
                 column: str) -> Dict[str, np.ndarray]:
    """{arm: (views,) median over the rounds of `column`}. ValueError unless every (view, arm) has `repeats` rows."""
    table = {a: np.full((int(views), int(repeats)), np.nan) for a in arms}
    for r in rows:
        arm, v, k = r["arm"], int(r["view"]), int(r["round"])
        if arm not in table or not (0 <= v < views and 0 <= k < repeats) or not np.isnan(table[arm][v, k]):
            raise ValueError(f"unexpected sample row: view {v}, arm {arm}, round {k}")
        table[arm][v, k] = float(r[column])
    for a, t in table.items():
        if np.isnan(t).any():
            raise ValueError(f"arm {a}: {int(np.isnan(t).sum())} samples are missing")
    return {a: np.median(t, axis=1) for a, t in table.items()}


def percentiles(rows: Sequence[Dict[str, str]], arm: str, column: str) -> Dict[str, float]:
    """p50, p95 and p99 of one arm's `column` over every sample (all views, all rounds), in the column's unit."""
    vals = np.asarray([float(r[column]) for r in rows if r["arm"] == arm], np.float64)
    if vals.size == 0:
        raise ValueError(f"arm {arm} has no sample")
    p50, p95, p99 = np.percentile(vals, [50, 95, 99])
    return {"p50": float(p50), "p95": float(p95), "p99": float(p99)}


def room_share(exact_decision: Any, floor_decision: Any, exact_frame: Any) -> float:
    """The most a perfect early stop could take off the exact arm's frame time: (exact decision - floor decision) /
    exact frame, on pooled sums over the views. The floor decision keeps every group with no test and no network, so no
    early stop can decide faster. Below zero means the exact test is already at the floor (noise)."""
    e, f, fr = (float(np.sum(np.asarray(a, np.float64))) for a in (exact_decision, floor_decision, exact_frame))
    if not (np.isfinite([e, f, fr]).all() and fr > 0.0):
        raise ValueError("room_share needs finite sums and a positive frame time")
    return (e - f) / fr


def unearned_flags(decision_ratio: float) -> List[str]:
    """'decision': the network arm's decision time alone is not below the exact arm's (ratio >= 1), so a frame-time PASS
    has no mechanism behind it. NaN gives no mark."""
    return ["decision"] if np.isfinite(decision_ratio) and decision_ratio >= 1.0 else []


# -- the estimate ---------------------------------------------------------------------------------------------------------

def train_units(train_views: int, groups: Sequence[int], seeds: int, max_steps: int) -> int:
    """Network rows of the training stage at its step limit: views x outputs (groups) x seeds x steps, summed over meshes."""
    return int(sum(int(train_views) * int(g) * int(seeds) * int(max_steps) for g in groups))


def timing_units(meshes: int, views: int, arms: int, rounds: int) -> int:
    """Timed samples of a tool stage: meshes x views x arms x (warm-up + timed rounds)."""
    return int(meshes) * int(views) * int(arms) * int(rounds)


def scale_seconds(quick_seconds: float, quick_units: int, units: int) -> float:
    """A linear scale of the quick run's seconds per unit. ValueError for a quick run with no unit."""
    if int(quick_units) <= 0 or not np.isfinite(quick_seconds) or quick_seconds < 0.0:
        raise ValueError("the quick run recorded no units or a bad time")
    return float(quick_seconds) * float(units) / float(quick_units)


def budget_problem(seconds: float, budget_hours: float) -> str:
    """'' when the estimate fits the budget, else the BLOCKED message."""
    hours = float(seconds) / 3600.0
    if hours > float(budget_hours):
        return f"BLOCKED: the estimate is {hours:.2f} h, over the budget of {budget_hours:.2f} h"
    return ""
