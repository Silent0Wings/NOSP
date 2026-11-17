"""
Idea 140 (idea 106's learned tile light lists, with the inference counted): pure functions. Numbers in, numbers out; numpy,
plus onnx / onnxruntime only inside the export helpers (imported lazily). Idea 106's core is loaded by path for its gate
sentence, its tile features, its CSV checks and its guard; nothing of idea 106 is edited or copied.
Plan: .ignore/implementation/plan_tiled_light_lists_counted.md.

    GATE, DECLARED, GATE_SPEC      idea 106's gate sentence (verbatim, Q106.GATE), this idea's tag, its GateSpec
    NEG, POS, choose_logit_threshold   the threshold in logit space (no sigmoid on the timed path) and its calibration
    view_geometry, log_range, in_range the per-view direction and log distance about the light ball, the trained range
    cube_cell, band_of, table_key, key_count   the O(1) table key (direction cell x distance band), as the tool computes it
    bucket_samples, sample_features   the fixed sample points inside every bucket (build-time fill, no randomness)
    unsure_share, choose_unsure_max, bucket_status, served_mask   the table's confidence rule and the fallback
    write_table, read_table        the table file the tool reads (32 768 bits per entry for 256 tiles x 128 lights)
    layers_from_state_dict, mlp_forward, onnx_model, write_mlp, read_mlp   the network as weights, ONNX graph or MLP file
    to_fp16, to_int8               the reduced-precision copies of an ONNX file
    read_counted_csv, counted_header_problems   the tool's time CSV and its extra header keys
    read_threads_csv, pick_threads the measured thread choice
    read_view_phases, phase_rows   the profile pass and the shared phases.csv rows (playground/_shared/phase_timing.py)
    path_shares, quality_flag, max_abs_diff, counted_line   the fallback shares, the hole check, the dump check, the report line
"""
from __future__ import annotations

import csv
import importlib.util
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

_HERE = Path(__file__).resolve()
PLAYGROUND = _HERE.parents[2]
_SHARED = PLAYGROUND / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

from gate_spec import Criterion, GateSpec  # type: ignore # noqa: E402
import phase_timing as PT  # type: ignore # noqa: E402

CORE106 = PLAYGROUND / "106_tiled_light_lists" / "scripts" / "tiled_light_lists_core.py"


def _load(name: str, path: Path) -> Any:
    """A file of another idea under a private name, loaded once (never edited, never copied)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(name, None)
            raise
    return sys.modules[name]


Q106 = _load("idea106_core", CORE106)

# -- the gate (copied from idea 106, word for word; the owner's to confirm) ----------------------------------------------

GATE = Q106.GATE
DECLARED = ("COPIED from idea 106 2026-11-16 (owner request: does 106's gate survive with inference counted); the owner's to "
            "confirm; the counted line (inference or lookup + learned build vs exact build) is reported beside it, never "
            "gated (plan_tiled_light_lists_counted.md section 2)")
UNITS_EXPECTED = Q106.UNITS_EXPECTED

GATE_SPEC = GateSpec(
    quantifier="every", unit="tier",
    criteria=(Criterion("median_ratio_vs_full", "<", 1.0), Criterion("ci_upper_vs_full", "<", 1.0)),
    quantifier_phrase="for every size tier",
    min_units=UNITS_EXPECTED,
    model_scored=True,
    baseline=Q106.GATE_SPEC.baseline,
    notes="idea 106's gate, unchanged: one row per size tier, the median over the tier's 3 meshes of each mesh's worst-seed "
          "pooled ratio (learned build from idea 106's networks, run here by ONNX Runtime in the tool) / (exact build), "
          "joint whole-direction CI; the tier's pooled A/A control is read first. Reported beside it, never gated: the "
          "counted ratio (view inputs + inference or lookup + fallback + build) / (exact build) of every arm, with its CI, "
          "phase split, thread count and fallback shares")

LIGHTS = Q106.LIGHTS
NEG = -3.4e38  # the keep-everything logit threshold (finite, so the tool's parser takes it)
POS = 3.4e38   # the keep-nothing logit threshold


# -- the threshold in logit space ------------------------------------------------------------------------------------------

def choose_logit_threshold(scores: Any, visible: Any, budget: float) -> float:
    """The largest threshold z whose list (pairs with score >= z) drops at most `budget` of the visible pairs.

    idea 106's choose_tau on any monotone score (logits here, so the timed path needs no sigmoid): the dropped count only
    grows with z and changes only at a visible score, so the candidates are NEG and the sorted visible scores, and a binary
    search keeps the largest candidate within the budget. NEG (keep everything) always qualifies. With no visible pair the
    largest score is returned. ValueError for a negative budget or mismatched shapes."""
    s = np.asarray(scores, np.float64)
    vis = np.asarray(visible, bool)
    if float(budget) < 0.0:
        raise ValueError("budget must not be negative")
    if s.shape != vis.shape or s.ndim < 1:
        raise ValueError(f"scores {s.shape} and visible {vis.shape} must have one shape")
    sv = np.sort(s[vis])
    if sv.size == 0:
        return float(s.max()) if s.size else NEG
    allowed = float(budget) * sv.size
    candidates = np.unique(np.concatenate([[NEG], sv]))
    lo, hi = 0, candidates.size - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if int(np.searchsorted(sv, candidates[mid], side="left")) <= allowed:
            lo = mid
        else:
            hi = mid - 1
    return float(candidates[lo])


def threshold_text(z: float) -> str:
    """The threshold as the tool's argument: the float32 value written so strtof reads it back exactly."""
    return repr(float(np.float32(min(max(float(z), NEG), POS))))


def dropped_share(scores: Any, visible: Any, z: float) -> float:
    """The share of visible pairs whose score is below z (the holes of the list at threshold z)."""
    s = np.asarray(scores, np.float64)
    vis = np.asarray(visible, bool)
    total = int(vis.sum())
    return float((s[vis] < float(z)).sum()) / total if total else 0.0


# -- the view geometry, the key and the range ------------------------------------------------------------------------------

def view_geometry(cameras: Any, centres: Any, radius: float) -> Tuple[np.ndarray, np.ndarray]:
    """(V, 3) unit(eye - light ball centre) and (V,) log(r / radius), float64, the network's first 4 inputs (idea 106's
    tile_features). `centres` is one (3,) point or one per view. ValueError for an eye at its centre."""
    cam = np.asarray(cameras, np.float64).reshape(-1, 7)
    ctr = np.asarray(centres, np.float64).reshape(-1, 3)
    d = cam[:, :3] - ctr
    r = np.linalg.norm(d, axis=1)
    if (r <= 0.0).any() or not (float(radius) > 0.0):
        raise ValueError("an eye at its light ball centre has no direction, or the radius is not positive")
    return d / r[:, None], np.log(r / float(radius))


def log_range(logr: Any, margin: float = 0.0) -> Tuple[float, float]:
    """(lo, hi): the log distance range of the training views, widened by `margin` on each side. ValueError when empty or
    not finite."""
    x = np.asarray(logr, np.float64).reshape(-1)
    if x.size == 0 or not np.isfinite(x).all():
        raise ValueError("the log distances are empty or not finite")
    lo, hi = float(x.min()) - float(margin), float(x.max()) + float(margin)
    if not hi > lo:
        hi = lo + 1e-9
    return lo, hi


def in_range(logr: Any, lo: float, hi: float) -> np.ndarray:
    x = np.asarray(logr, np.float64)
    return np.isfinite(x) & (x >= float(lo)) & (x <= float(hi))


def cube_cell(directions: Any, per_side: int) -> np.ndarray:
    """(V,) cube-map cell of each direction (idea 65's formula, as idea 132 documents it; the tool's CubeCell): the
    dominant axis (first maximum wins), its sign, and per_side x per_side cells on that face."""
    d = np.asarray(directions, np.float64).reshape(-1, 3)
    a = np.abs(d)
    axis = np.argmax(a, axis=1)
    rows = np.arange(d.shape[0])
    dominant = a[rows, axis]
    negative = (d[rows, axis] < 0.0).astype(np.int64)
    safe = np.where(dominant > 0.0, dominant, 1.0)
    ps = int(per_side)

    def cell(c: np.ndarray) -> np.ndarray:
        x = np.floor((c / safe + 1.0) * 0.5 * ps)
        x = np.where(np.isfinite(x), x, 0.0)
        return np.clip(x, 0, ps - 1).astype(np.int64)

    u = cell(d[rows, (axis + 1) % 3])
    v = cell(d[rows, (axis + 2) % 3])
    out = (axis * 2 + negative) * ps * ps + u * ps + v
    return np.where(dominant > 0.0, out, 0).astype(np.int64)


def band_of(logr: Any, lo: float, hi: float, bands: int) -> np.ndarray:
    """(V,) distance band of each log distance in [lo, hi] split into `bands` (hi in the last band), -1 outside."""
    x = np.asarray(logr, np.float64).reshape(-1)
    inside = in_range(x, lo, hi)
    b = np.floor((np.where(inside, x, lo) - float(lo)) / (float(hi) - float(lo)) * int(bands))
    b = np.minimum(b, int(bands) - 1).astype(np.int64)
    return np.where(inside, b, -1)


def key_count(per_side: int, bands: int) -> int:
    return 6 * int(per_side) ** 2 * int(bands)


def table_key(directions: Any, logr: Any, per_side: int, bands: int, lo: float, hi: float) -> np.ndarray:
    """(V,) cell * bands + band, or -1 for a miss (outside [lo, hi])."""
    band = band_of(logr, lo, hi, bands)
    return np.where(band >= 0, cube_cell(directions, per_side) * int(bands) + band, -1).astype(np.int64)


def bucket_samples(per_side: int, bands: int, lo: float, hi: float, n: int) -> Tuple[np.ndarray, np.ndarray]:
    """The fixed sample points of every bucket, for the build-time fill: (K, n^3, 3) unit directions and (K, n^3) log
    distances, at the (i + 0.5) / n points of the face cell in u and v and of the band. Deterministic (no draws). Every
    sample's key is its bucket (checked by the tests)."""
    ps, nb, n = int(per_side), int(bands), int(n)
    if ps < 1 or nb < 1 or n < 1 or not float(hi) > float(lo):
        raise ValueError("per_side, bands and n must be at least 1 and lo < hi")
    s = (np.arange(n) + 0.5) / n
    K = key_count(ps, nb)
    dirs = np.empty((K, n ** 3, 3))
    logr = np.empty((K, n ** 3))
    width = (float(hi) - float(lo)) / nb
    for face in range(6):
        axis, negative = face // 2, face % 2
        ua, va = (axis + 1) % 3, (axis + 2) % 3
        for u in range(ps):
            for v in range(ps):
                cell = face * ps * ps + u * ps + v
                for b in range(nb):
                    k = cell * nb + b
                    j = 0
                    for su in s:
                        for sv in s:
                            for sb in s:
                                d = np.zeros(3)
                                d[axis] = -1.0 if negative else 1.0
                                d[ua] = -1.0 + 2.0 * (u + su) / ps
                                d[va] = -1.0 + 2.0 * (v + sv) / ps
                                dirs[k, j] = d / np.linalg.norm(d)
                                logr[k, j] = float(lo) + (b + sb) * width
                                j += 1
    return dirs, logr


def sample_features(directions: Any, logr: Any, rects: Any, width: int, height: int) -> np.ndarray:
    """(N, T, 7) float32 network inputs of N (direction, log distance) points, exactly idea 106's tile_features layout."""
    d = np.asarray(directions, np.float64).reshape(-1, 3)
    lr = np.asarray(logr, np.float64).reshape(-1)
    rc = np.asarray(rects, np.int64).reshape(-1, 4)
    u = (rc[:, 0] + rc[:, 2]) / 2.0 / float(width)
    v = (rc[:, 1] + rc[:, 3]) / 2.0 / float(height)
    feat = np.empty((d.shape[0], rc.shape[0], 7), np.float64)
    feat[:, :, 0:3] = d[:, None, :]
    feat[:, :, 3] = lr[:, None]
    feat[:, :, 4] = u[None, :]
    feat[:, :, 5] = v[None, :]
    feat[:, :, 6] = 1.0
    return feat.astype(np.float32)


# -- the table's confidence rule and fallback ------------------------------------------------------------------------------

STATUS_CONFIDENT, STATUS_UNSURE, STATUS_EMPTY = 0, 1, 2


def unsure_share(max_logits: Any, min_logits: Any, z: float) -> np.ndarray:
    """(K,) per bucket: the share of the bucket's kept pairs (max over its samples >= z) on which its samples disagree
    (min < z). 0 for a bucket that keeps nothing."""
    mx = np.asarray(max_logits, np.float64)
    mn = np.asarray(min_logits, np.float64)
    keep = (mx >= float(z)).reshape(mx.shape[0], -1)
    disagree = (keep & (mn < float(z)).reshape(mn.shape[0], -1)).sum(axis=1)
    kept = keep.sum(axis=1)
    return np.where(kept > 0, disagree / np.maximum(kept, 1), 0.0)


def choose_unsure_max(unsure: Any, hole_share: Any, p95_max: float) -> float:
    """The calibrated confidence threshold: the largest t such that the 95th percentile of the per-view hole share over the
    calibration views the table would serve (unsure <= t) is at most `p95_max`. The candidates are the views' unsure
    shares. -1.0 when no candidate qualifies (every view falls back). Views are given per calibration view (their bucket's
    unsure share and the table's hole share on that view)."""
    u = np.asarray(unsure, np.float64).reshape(-1)
    h = np.asarray(hole_share, np.float64).reshape(-1)
    if u.shape != h.shape:
        raise ValueError("unsure and hole_share must be one value per view")
    best = -1.0
    for t in np.unique(u):
        served = u <= t
        if served.any() and float(np.percentile(h[served], 95)) <= float(p95_max):
            best = float(t)
    return best


def bucket_status(view_counts: Any, unsure: Any, unsure_max: float, min_views: int) -> np.ndarray:
    """(K,) uint8 status: empty (2) with fewer than `min_views` training views in the bucket, else unsure (1) when its
    unsure share is above `unsure_max`, else confident (0)."""
    c = np.asarray(view_counts, np.int64)
    u = np.asarray(unsure, np.float64)
    status = np.where(u > float(unsure_max), STATUS_UNSURE, STATUS_CONFIDENT)
    return np.where(c < int(min_views), STATUS_EMPTY, status).astype(np.uint8)


def served_mask(keys: Any, status: Any) -> np.ndarray:
    """(V,) True where the table serves the view (a hit on a confident entry); False means the exact build."""
    k = np.asarray(keys, np.int64)
    st = np.asarray(status, np.uint8)
    ok = k >= 0
    out = np.zeros(k.shape, bool)
    out[ok] = st[k[ok]] == STATUS_CONFIDENT
    return out


_TABLE_HEAD = struct.Struct("<4siiiddiii")


def write_table(path: Any, per_side: int, bands: int, lo: float, hi: float, status: Any, mask: Any) -> Path:
    """The table file of the tool's ParseTable: header, K status bytes, K rows of tiles * lights / 8 bytes (bit p & 7 of
    byte p >> 3 for pair p = t * lights + l, least significant bit first). `mask` is (K, tiles, lights) bool."""
    m = np.asarray(mask, bool)
    st = np.asarray(status, np.uint8).reshape(-1)
    K = key_count(per_side, bands)
    if m.ndim != 3 or m.shape[0] != K or st.size != K or m.shape[2] % 8:
        raise ValueError(f"mask {m.shape} and status {st.shape} must be (K={K}, tiles, lights) with lights % 8 == 0")
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    packed = np.packbits(m.reshape(K, -1), axis=1, bitorder="little")
    with out.open("wb") as fh:
        fh.write(_TABLE_HEAD.pack(b"X140", 1, int(per_side), int(bands), float(lo), float(hi), int(m.shape[1]),
                                  int(m.shape[2]), K))
        fh.write(st.tobytes())
        fh.write(packed.tobytes())
    return out


def read_table(path: Any) -> Dict[str, Any]:
    raw = Path(path).read_bytes()
    magic, version, ps, nb, lo, hi, tiles, lights, K = _TABLE_HEAD.unpack_from(raw, 0)
    if magic != b"X140" or version != 1 or K != key_count(ps, nb):
        raise ValueError(f"{path}: not a version 1 X140 table")
    at = _TABLE_HEAD.size
    status = np.frombuffer(raw, np.uint8, K, at)
    row = tiles * lights // 8
    packed = np.frombuffer(raw, np.uint8, K * row, at + K).reshape(K, row)
    if at + K + K * row != len(raw):
        raise ValueError(f"{path}: {len(raw)} bytes, expected {at + K + K * row}")
    mask = np.unpackbits(packed, axis=1, bitorder="little").reshape(K, tiles, lights).astype(bool)
    return {"per_side": ps, "bands": nb, "lo": lo, "hi": hi, "status": status.copy(), "mask": mask}


# -- the networks as weights, ONNX graphs and MLP files --------------------------------------------------------------------

def layers_from_state_dict(state: Mapping[str, Any]) -> List[Tuple[np.ndarray, np.ndarray]]:
    """[(W (out, in), b (out,)), ...] float32 of a torch Sequential of Linear and ReLU (keys 'N.weight', 'N.bias'), in
    index order. ValueError when a weight has no bias or the shapes do not chain."""
    idx = sorted({int(k.split(".")[0]) for k in state if k.endswith(".weight")})
    layers: List[Tuple[np.ndarray, np.ndarray]] = []
    for i in idx:
        if f"{i}.bias" not in state:
            raise ValueError(f"layer {i} has a weight and no bias")
        w = np.asarray(_numpy(state[f"{i}.weight"]), np.float32)
        b = np.asarray(_numpy(state[f"{i}.bias"]), np.float32).reshape(-1)
        if w.ndim != 2 or w.shape[0] != b.size or (layers and layers[-1][0].shape[0] != w.shape[1]):
            raise ValueError(f"layer {i}: shapes {w.shape}, {b.shape} do not chain")
        layers.append((w, b))
    if not layers:
        raise ValueError("no Linear layers in the state dict")
    return layers


def _numpy(x: Any) -> np.ndarray:
    return x.detach().cpu().numpy() if hasattr(x, "detach") else np.asarray(x)


def mlp_forward(layers: Sequence[Tuple[np.ndarray, np.ndarray]], x: Any) -> np.ndarray:
    """(N, out) float32 logits: ReLU after every layer but the last (the reference for the exports)."""
    h = np.asarray(x, np.float32).reshape(-1, layers[0][0].shape[1])
    for k, (w, b) in enumerate(layers):
        h = h @ w.T + b
        if k + 1 < len(layers):
            h = np.maximum(h, 0.0)
    return h.astype(np.float32)


def multiply_adds(layers: Sequence[Tuple[np.ndarray, np.ndarray]], rows: int) -> int:
    """Multiply-adds of one forward over `rows` input rows."""
    return int(rows) * int(sum(w.shape[0] * w.shape[1] for w, _ in layers))


def onnx_model(layers: Sequence[Tuple[np.ndarray, np.ndarray]], rows: Optional[int]) -> Any:
    """An ONNX ModelProto (opset 17): input 'x' (rows, in) float32 -> MatMul + Add (+ Relu) per layer -> 'logits' (rows,
    out). rows None makes the first dimension symbolic ('rows'); the tool needs a fixed rows (the 256 tiles). Built from the
    weights directly (no exporter), with MatMul nodes so dynamic INT8 quantisation applies to every layer."""
    import onnx
    from onnx import TensorProto, helper, numpy_helper

    nodes, inits = [], []
    cur = "x"
    for k, (w, b) in enumerate(layers):
        wn, bn, mm, ad = f"W{k}", f"b{k}", f"mm{k}", f"add{k}"
        inits += [numpy_helper.from_array(np.ascontiguousarray(w.T, np.float32), wn),
                  numpy_helper.from_array(np.asarray(b, np.float32), bn)]
        last = k + 1 == len(layers)
        nodes.append(helper.make_node("MatMul", [cur, wn], [mm], name=mm))
        out = "logits" if last else ad
        nodes.append(helper.make_node("Add", [mm, bn], [out], name=ad))
        if not last:
            nodes.append(helper.make_node("Relu", [out], [f"relu{k}"], name=f"relu{k}"))
            cur = f"relu{k}"
    dim = "rows" if rows is None else int(rows)
    graph = helper.make_graph(nodes, "x140_light_list_net",
                              [helper.make_tensor_value_info("x", TensorProto.FLOAT, [dim, int(layers[0][0].shape[1])])],
                              [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [dim, int(layers[-1][0].shape[0])])],
                              initializer=inits)
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], producer_name="nosp_idea140")
    model.ir_version = 8
    onnx.checker.check_model(model)
    return model


def to_fp16(model: Any) -> Any:
    """FP16 weights and compute, float32 input and output (onnxruntime.transformers.float16, keep_io_types)."""
    from onnxruntime.transformers.float16 import convert_float_to_float16
    return convert_float_to_float16(model, keep_io_types=True)


def to_int8(src: Any, dst: Any) -> Path:
    """Dynamic INT8 quantisation of every MatMul (weights int8 per tensor, activations quantised per call)."""
    from onnxruntime.quantization import QuantType, quantize_dynamic
    quantize_dynamic(str(src), str(dst), op_types_to_quantize=["MatMul"], weight_type=QuantType.QInt8)
    return Path(dst)


_MLP_HEAD = struct.Struct("<4sii")


def write_mlp(path: Any, layers: Sequence[Tuple[np.ndarray, np.ndarray]]) -> Path:
    """The tool's MLP file: 'X14M', version 1, layer count, then per layer out, in, W (out x in) and b float32."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        fh.write(_MLP_HEAD.pack(b"X14M", 1, len(layers)))
        for w, b in layers:
            w = np.ascontiguousarray(w, np.float32)
            fh.write(struct.pack("<ii", w.shape[0], w.shape[1]))
            fh.write(w.tobytes())
            fh.write(np.ascontiguousarray(b, np.float32).tobytes())
    return out


def read_mlp(path: Any) -> List[Tuple[np.ndarray, np.ndarray]]:
    raw = Path(path).read_bytes()
    magic, version, count = _MLP_HEAD.unpack_from(raw, 0)
    if magic != b"X14M" or version != 1:
        raise ValueError(f"{path}: not a version 1 X14M file")
    at = _MLP_HEAD.size
    layers = []
    for _ in range(count):
        o, i = struct.unpack_from("<ii", raw, at)
        at += 8
        w = np.frombuffer(raw, np.float32, o * i, at).reshape(o, i).copy()
        at += 4 * o * i
        b = np.frombuffer(raw, np.float32, o, at).copy()
        at += 4 * o
        layers.append((w, b))
    if at != len(raw):
        raise ValueError(f"{path}: trailing bytes")
    return layers


# -- the tool's files ------------------------------------------------------------------------------------------------------

COLUMNS = ["view", "arm", "tests", "kept_pairs", "lit_tiles", "holes", "list_hash", "median_ns", "min_ns", "path", "key"]
PATHS = ("exact", "model", "table", "probs")
_TOKEN = re.compile(r"(\w+)=(\S+)")


def read_counted_csv(path: Any) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_lights.csv of this tool: (header, rows). Rows carry idea 106's fields (so idea 106's arm_stats and guard read
    them) plus path and key. ValueError for other columns, a bad number or an unknown path."""
    header: Dict[str, str] = {}
    body: List[str] = []
    with Path(path).open("r", encoding="utf-8") as fh:
        for line in fh:
            s = line.rstrip("\r\n")
            if s.startswith("#"):
                text = s[1:].strip()
                if text.startswith("renderer=") or text.startswith("vendor="):
                    key, _, value = text.partition("=")
                    header[key] = value
                else:
                    header.update({k: v for k, v in _TOKEN.findall(text)})
            elif s.strip():
                body.append(s)
    if not body or [c.strip() for c in body[0].split(",")] != COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for line in body[1:]:
        parts = line.split(",")
        if len(parts) != len(COLUMNS):
            raise ValueError(f"{path}: a row with {len(parts)} fields: {line!r}")
        r = dict(zip(COLUMNS, parts))
        if r["path"] not in PATHS:
            raise ValueError(f"{path}: unknown path {r['path']!r}")
        rows.append({"view": int(r["view"]), "arm": r["arm"], "tests": int(r["tests"]),
                     "kept_pairs": int(r["kept_pairs"]), "lit_tiles": int(r["lit_tiles"]), "holes": int(r["holes"]),
                     "list_hash": int(r["list_hash"], 16), "median_ns": float(r["median_ns"]),
                     "min_ns": float(r["min_ns"]), "path": r["path"], "key": int(r["key"])})
    return header, rows


def counted_header_problems(header: Mapping[str, str], *, inner_counted: int, profile_reps: int) -> List[str]:
    """The header keys this tool adds to idea 106's (idea 106's header_problems checks the rest)."""
    problems: List[str] = []
    for key, want in (("picks_counted", inner_counted), ("profile_reps", profile_reps)):
        if str(header.get(key)) != str(int(want)):
            problems.append(f"{key} {header.get(key)!r}, expected {int(want)}")
    return problems


def read_threads_csv(path: Any) -> List[Dict[str, Any]]:
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.startswith("#")]
    reader = csv.DictReader(lines)
    if reader.fieldnames != ["model", "threads", "median_ns", "min_ns", "calls"]:
        raise ValueError(f"{path}: the columns are not model,threads,median_ns,min_ns,calls")
    return [{"model": r["model"], "threads": int(r["threads"]), "median_ns": float(r["median_ns"]),
             "min_ns": float(r["min_ns"]), "calls": int(r["calls"])} for r in reader]


def pick_threads(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Per model, the thread count with the lowest median Run time (a tie goes to fewer threads), and every measurement."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        entry = out.setdefault(str(r["model"]), {"threads": None, "median_ns": math.inf, "measured": {}})
        entry["measured"][int(r["threads"])] = float(r["median_ns"])
    for entry in out.values():
        best = min(entry["measured"].items(), key=lambda kv: (kv[1], kv[0]))
        entry["threads"], entry["median_ns"] = int(best[0]), float(best[1])
    return out


PHASE_VIEW_COLUMNS = ["view", "arm", "path", "reps", "features_ns", "lookup_ns", "infer_ns", "traverse_ns", "total_ns"]


def read_view_phases(path: Any) -> List[Dict[str, Any]]:
    lines = [ln for ln in Path(path).read_text(encoding="utf-8").splitlines() if ln.strip()]
    reader = csv.DictReader(lines)
    if reader.fieldnames != PHASE_VIEW_COLUMNS:
        raise ValueError(f"{path}: the columns are not {','.join(PHASE_VIEW_COLUMNS)}")
    out = []
    for r in reader:
        row: Dict[str, Any] = {"view": int(r["view"]), "arm": r["arm"], "path": r["path"], "reps": int(r["reps"])}
        for c in PHASE_VIEW_COLUMNS[4:]:
            row[c] = float(r[c])
        out.append(row)
    return out


def phase_rows(view_phases: Sequence[Mapping[str, Any]], timed: Sequence[Mapping[str, Any]], *, mesh: str, seed: int,
               arm: str) -> List[Dict[str, object]]:
    """The shared phases.csv rows (hit, miss, all) of one counted arm on one mesh: per event the summed per-call phase ns
    over its views, cpu_total_ns the summed gated per-call medians of the same views (the consistency check's reference).
    hit = the model or table path, miss = the exact fallback. Phases: features, lookup, infer, traverse (the build)."""
    prof = {int(r["view"]): r for r in view_phases if r["arm"] == arm}
    gated = {int(r["view"]): float(r["median_ns"]) for r in timed if r["arm"] == arm}
    if sorted(prof) != sorted(gated):
        raise ValueError(f"{arm}: the profile pass covers views {sorted(prof)[:5]}..., the gated pass {sorted(gated)[:5]}...")
    out: List[Dict[str, object]] = []
    for event, keep in (("hit", lambda p: p != "exact"), ("miss", lambda p: p == "exact"), ("all", lambda p: True)):
        views = [v for v, r in prof.items() if keep(r["path"])]
        phases = {"features": 0, "lookup": 0, "infer": 0, "traverse": 0}
        for v in views:
            for p in phases:
                phases[p] += int(round(float(prof[v][f"{p}_ns"])))
        infer_calls = sum(1 for v in views if prof[v]["path"] == "model")
        out.append(PT.make_row(mesh=mesh, seed=int(seed), arm=arm, event=event, n_events=len(views), phase_ns=phases,
                               cpu_total_ns=int(round(sum(gated[v] for v in views))), n_infer_calls=infer_calls))
    return out


PHASES_NA = ("decide", "upload", "sync", "gpu_draw", "gpu_compute")


# -- the counted report ----------------------------------------------------------------------------------------------------

def path_shares(rows: Sequence[Mapping[str, Any]], arm: str) -> Dict[str, float]:
    """The share of an arm's views on each path (model, table, exact)."""
    paths = [r["path"] for r in rows if r["arm"] == arm]
    n = len(paths)
    return {p: (sum(1 for x in paths if x == p) / n if n else float("nan")) for p in ("model", "table", "exact")}


def quality_flag(hole_share: float, reference: float, slack: float) -> bool:
    """True when an arm keeps the quality: its held-out hole share is at most the reference's (idea 106's network at
    float32) plus `slack`."""
    return bool(np.isfinite(hole_share) and float(hole_share) <= float(reference) + float(slack))


def max_abs_diff(a: Any, b: Any) -> float:
    x = np.asarray(a, np.float64)
    y = np.asarray(b, np.float64)
    if x.shape != y.shape:
        raise ValueError(f"shapes {x.shape} and {y.shape} differ")
    return float(np.max(np.abs(x - y))) if x.size else 0.0


def counted_line(family: str, counted: Mapping[str, float], build: Optional[float], shares: Mapping[str, float],
                 phases: Mapping[str, float], threads: Optional[str]) -> str:
    """One report line: 'inference (or lookup) + learned build vs exact build' of one arm family on one tier."""
    share = ", ".join(f"{k} {100.0 * v:.1f} %" for k, v in shares.items() if np.isfinite(v))
    split = ", ".join(f"{k} {v / 1000.0:.1f} us" for k, v in phases.items())
    build_txt = f"; learned build alone {build:.4f}" if build is not None and np.isfinite(build) else ""
    thr = f"; threads {threads}" if threads else ""
    ci = (f" (CI {counted['ci_lower']:.4f} to {counted['ci_upper']:.4f})"
          if np.isfinite(counted.get("ci_lower", float("nan"))) and np.isfinite(counted.get("ci_upper", float("nan"))) else "")
    return f"{family}: counted / exact {counted['median']:.4f}{ci}{build_txt}; per view {split}; paths {share}{thr}"
