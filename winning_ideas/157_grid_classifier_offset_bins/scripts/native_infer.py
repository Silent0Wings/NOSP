"""
Idea 157 -- pure pieces of the native per-view decision path (plan: .ignore/implementation/
plan_grid_classifier_offset_bins.md, section 5).

  weights file   write_weights / read_weights: the offset_bins MLP as raw float32 (format X157MLP1), read by
                 cpp/src/nosp_x157_infer.cpp; its sha256 is recorded at export and checked by the tool at load
  numpy forward  mlp_forward: the same network in float64, to check the weights file against the ONNX
  tool inputs    write_scene_f64 (camera target, up, mesh descriptors), write_views_f32 (position, fov)
  tool outputs   read_calls_csv, read_outputs_f32, read_decisions_csv
  statistics     latency_stats (p50 / p95 / p99 / mean in us), decision_stats (feature, network, total), aa_ratio
  checks         check_outputs (native vs ONNX Runtime), variant_eligible, gated_variant (and the fallback flag)

Everything here is numpy and the standard library; no torch, no onnxruntime. Tests: tests/test_native_infer.py.
"""
from __future__ import annotations

import csv
import hashlib
import struct
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

WEIGHTS_MAGIC = b"X157MLP1"
HEADER = struct.Struct("<8sIIIIff")          # magic, in_dim, hidden, classes, bins, t_lo, t_hi (32 bytes)
# State-dict keys of offset_bins_core.build_net (ARM_BINS), in file order.
STATE_KEYS = ("body.0.weight", "body.0.bias", "body.2.weight", "body.2.bias",
              "logits.weight", "logits.bias", "bins.weight", "bins.bias")
BACKENDS = ("avx2", "scalar")
CALLS_COLUMNS = ("variant", "backend", "round", "call", "row", "feature_ns", "network_ns")
DECISION_COLUMNS = ("variant", "backend", "row", "class", "bin", "t")
SCENE_DOUBLES = 21


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# -- weights file (X157MLP1) ---------------------------------------------------------------------------------------

def _shapes(in_dim: int, hidden: int, classes: int, bins: int) -> List[Tuple[int, ...]]:
    return [(hidden, in_dim), (hidden,), (hidden, hidden), (hidden,),
            (classes, hidden), (classes,), (classes * bins, hidden), (classes * bins,)]


def write_weights(state: Mapping[str, Any], path: Path, *, bins: int, t_lo: float, t_hi: float) -> Dict[str, Any]:
    """The offset_bins state dict (numpy arrays) -> X157MLP1 file: the 32-byte header, then W1, b1, W2, b2,
    W_logits, b_logits, W_bins, b_bins as little-endian float32, each matrix row-major [out][in] (torch's Linear
    layout; the bin rows are normal-major: row = normal * bins + bin). Returns the dimensions and the file's sha256."""
    arrays = [np.asarray(state[k], dtype=np.float32) for k in STATE_KEYS]
    hidden, in_dim = arrays[0].shape
    classes = arrays[4].shape[0]
    for key, arr, want in zip(STATE_KEYS, arrays, _shapes(in_dim, hidden, classes, bins)):
        if arr.shape != want:
            raise ValueError(f"{key} has shape {arr.shape}, expected {want}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{key} has a non-finite weight")
    if not (0.0 <= t_lo < t_hi <= 1.0):
        raise ValueError(f"bad offset range [{t_lo}, {t_hi}]")
    with open(path, "wb") as f:
        f.write(HEADER.pack(WEIGHTS_MAGIC, in_dim, hidden, classes, bins, t_lo, t_hi))
        for arr in arrays:
            f.write(np.ascontiguousarray(arr, dtype="<f4").tobytes())
    return {"in_dim": int(in_dim), "hidden": int(hidden), "classes": int(classes), "bins": int(bins),
            "sha256": sha256_file(path)}


def read_weights(path: Path, expect_sha256: Optional[str] = None) -> Dict[str, Any]:
    """X157MLP1 file -> {"in_dim", "hidden", "classes", "bins", "t_lo", "t_hi", "sha256", <STATE_KEYS>: arrays}.
    With expect_sha256, a file whose sha256 differs is refused before it is parsed (as the native tool does)."""
    data = Path(path).read_bytes()
    got = hashlib.sha256(data).hexdigest()
    if expect_sha256 is not None and got != expect_sha256:
        raise ValueError(f"{path}: sha256 is {got}, expected {expect_sha256}")
    if len(data) < HEADER.size:
        raise ValueError(f"{path}: shorter than the header")
    magic, in_dim, hidden, classes, bins, t_lo, t_hi = HEADER.unpack_from(data, 0)
    if magic != WEIGHTS_MAGIC:
        raise ValueError(f"{path}: not an X157MLP1 file")
    out: Dict[str, Any] = {"in_dim": in_dim, "hidden": hidden, "classes": classes, "bins": bins,
                           "t_lo": float(t_lo), "t_hi": float(t_hi), "sha256": got}
    pos = HEADER.size
    for key, shape in zip(STATE_KEYS, _shapes(in_dim, hidden, classes, bins)):
        n = int(np.prod(shape))
        if pos + 4 * n > len(data):
            raise ValueError(f"{path}: truncated at {key}")
        out[key] = np.frombuffer(data, dtype="<f4", count=n, offset=pos).reshape(shape).astype(np.float32)
        pos += 4 * n
    if pos != len(data):
        raise ValueError(f"{path}: {len(data) - pos} trailing bytes")
    return out


def _silu(z: np.ndarray) -> np.ndarray:
    return z / (1.0 + np.exp(-z))


def mlp_forward(weights: Mapping[str, Any], x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(N, in_dim) features -> (class_logits (N, classes), bin_logits (N, classes * bins)) in float64."""
    w = {k: np.asarray(weights[k], dtype=np.float64) for k in STATE_KEYS}
    h = np.asarray(x, dtype=np.float64)
    if h.ndim != 2 or h.shape[1] != w["body.0.weight"].shape[1]:
        raise ValueError(f"features must be (N, {w['body.0.weight'].shape[1]}), got {h.shape}")
    h = _silu(h @ w["body.0.weight"].T + w["body.0.bias"])
    h = _silu(h @ w["body.2.weight"].T + w["body.2.bias"])
    return h @ w["logits.weight"].T + w["logits.bias"], h @ w["bins.weight"].T + w["bins.bias"]


def max_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError(f"shapes differ: {a.shape} vs {b.shape}")
    return float(np.max(np.abs(a - b))) if a.size else 0.0


# -- tool inputs -------------------------------------------------------------------------------------------------------

def write_scene_f64(path: Path, *, target: Sequence[float], up: Sequence[float], centroid: Sequence[float],
                    extents: Sequence[float], covariance: np.ndarray, pca_axis: Sequence[float]) -> None:
    """The per-scene constants of idea 16's feature encoder, as 21 little-endian float64: target 3, up 3,
    centroid 3, extents 3, covariance xx yy zz xy xz yz, pca axis 3 (the tool's --scene)."""
    cov = np.asarray(covariance, dtype=np.float64)
    if cov.shape != (3, 3):
        raise ValueError(f"covariance must be 3 x 3, got {cov.shape}")
    parts = [np.asarray(v, dtype=np.float64).reshape(-1) for v in (target, up, centroid, extents)]
    parts.append(np.array([cov[0, 0], cov[1, 1], cov[2, 2], cov[0, 1], cov[0, 2], cov[1, 2]]))
    parts.append(np.asarray(pca_axis, dtype=np.float64).reshape(-1))
    flat = np.concatenate(parts)
    if flat.shape != (SCENE_DOUBLES,) or not np.all(np.isfinite(flat)):
        raise ValueError("scene needs 21 finite values")
    Path(path).write_bytes(flat.astype("<f8").tobytes())


def write_views_f32(path: Path, positions: np.ndarray, fov: np.ndarray) -> int:
    """(rows, 3) camera positions and (rows,) fov in degrees -> rows x 4 little-endian float32 (the tool's
    --views). Returns the row count."""
    pos = np.asarray(positions, dtype=np.float32)
    f = np.asarray(fov, dtype=np.float32).reshape(-1, 1)
    if pos.ndim != 2 or pos.shape[1] != 3 or pos.shape[0] == 0 or f.shape[0] != pos.shape[0]:
        raise ValueError(f"views need (rows, 3) positions and (rows,) fov, got {pos.shape} and {f.shape}")
    both = np.concatenate([pos, f], axis=1)
    if not np.all(np.isfinite(both)):
        raise ValueError("a view is not finite")
    Path(path).write_bytes(np.ascontiguousarray(both, dtype="<f4").tobytes())
    return int(pos.shape[0])


# -- tool outputs ------------------------------------------------------------------------------------------------------

def _read_csv(path: Path, columns: Sequence[str]) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: missing columns {missing}")
        return list(reader)


def read_calls_csv(path: Path) -> Dict[str, Dict[str, Any]]:
    """<prefix>_calls.csv -> {variant label: {"backend", "feature_ns", "network_ns"}} (per-call arrays)."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in _read_csv(path, CALLS_COLUMNS):
        rec = out.setdefault(r["variant"], {"backend": r["backend"], "feature_ns": [], "network_ns": []})
        rec["feature_ns"].append(float(r["feature_ns"]))
        rec["network_ns"].append(float(r["network_ns"]))
    if not out:
        raise ValueError(f"{path}: no timed calls")
    for rec in out.values():
        for key in ("feature_ns", "network_ns"):
            rec[key] = np.asarray(rec[key], dtype=np.float64)
            if not np.all(np.isfinite(rec[key])) or np.any(rec[key] < 0.0):
                raise ValueError(f"{path}: a call time is negative or not finite")
    return out


def read_decisions_csv(path: Path) -> Dict[str, Dict[str, np.ndarray]]:
    """<prefix>_decisions.csv -> {variant label: {"class", "bin", "t"}} in row order."""
    rows: Dict[str, List[Tuple[int, int, int, float]]] = {}
    for r in _read_csv(path, DECISION_COLUMNS):
        rows.setdefault(r["variant"], []).append((int(r["row"]), int(r["class"]), int(r["bin"]), float(r["t"])))
    out: Dict[str, Dict[str, np.ndarray]] = {}
    for label, items in rows.items():
        items.sort()
        if [i[0] for i in items] != list(range(len(items))):
            raise ValueError(f"{path}: variant {label} does not list every row once")
        out[label] = {"class": np.array([i[1] for i in items], dtype=np.int64),
                      "bin": np.array([i[2] for i in items], dtype=np.int64),
                      "t": np.array([i[3] for i in items], dtype=np.float64)}
    return out


def read_outputs_f32(path: Path, rows: int, classes: int, bins: int) -> Tuple[np.ndarray, np.ndarray]:
    """<prefix>_outputs_<i>.f32 -> (class logits (rows, classes), the picked normal's bin logits (rows, bins))."""
    a = np.fromfile(path, dtype="<f4")
    if a.size != rows * (classes + bins):
        raise ValueError(f"{path}: {a.size} floats, expected {rows} x ({classes} + {bins})")
    a = a.reshape(rows, classes + bins)
    return a[:, :classes].astype(np.float64), a[:, classes:].astype(np.float64)


def read_features_f32(path: Path, rows: int, dim: int) -> np.ndarray:
    a = np.fromfile(path, dtype="<f4")
    if a.size != rows * dim:
        raise ValueError(f"{path}: {a.size} floats, expected {rows} x {dim}")
    return a.reshape(rows, dim)


# -- statistics ----------------------------------------------------------------------------------------------------------

def latency_stats(ns: np.ndarray) -> Dict[str, float]:
    """Per-call ns -> mean / p50 / p95 / p99 / max in microseconds, and the call count."""
    v = np.asarray(ns, dtype=np.float64) / 1e3
    if v.size == 0:
        raise ValueError("no calls")
    p50, p95, p99 = np.percentile(v, [50, 95, 99])
    return {"mean_us": float(v.mean()), "p50_us": float(p50), "p95_us": float(p95), "p99_us": float(p99),
            "max_us": float(v.max()), "calls": int(v.size)}


def decision_stats(rec: Mapping[str, Any]) -> Dict[str, Any]:
    """One variant's calls -> statistics of the feature building, of the network, and of the whole decision
    (feature + network of the SAME call), and the feature share of the mean."""
    feature = np.asarray(rec["feature_ns"], dtype=np.float64)
    network = np.asarray(rec["network_ns"], dtype=np.float64)
    if feature.shape != network.shape:
        raise ValueError("feature and network call counts differ")
    total = latency_stats(feature + network)
    out = {"total": total, "feature": latency_stats(feature), "network": latency_stats(network)}
    out["feature_share_of_mean"] = (out["feature"]["mean_us"] / total["mean_us"]) if total["mean_us"] > 0.0 else 0.0
    return out


def aa_ratio(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """A/A control: p50 of the second identical run over the first (1.0 = no drift)."""
    if a["p50_us"] <= 0.0:
        raise ValueError("A/A reference p50 is not positive")
    return float(b["p50_us"] / a["p50_us"])


# -- checks ----------------------------------------------------------------------------------------------------------------

def _top2_gap(v: np.ndarray) -> np.ndarray:
    s = np.sort(np.asarray(v, dtype=np.float64), axis=1)
    return s[:, -1] - s[:, -2]


def check_outputs(native_logits: np.ndarray, native_bin_row: np.ndarray, native_class: np.ndarray,
                  native_bin: np.ndarray, ref_logits: np.ndarray, ref_bins: np.ndarray, tol: float) -> Dict[str, Any]:
    """The native tool's outputs against a reference (ONNX Runtime) on the same rows.
    ref_bins is (rows, classes * bins); the native tool reports only the picked normal's bin row, so the bin
    logits are compared on the rows where both picked the same normal. A disagreement is `clear` when the
    reference's top-2 gap is above 2 x tol, i.e. it cannot be float rounding."""
    nl, nb = np.asarray(native_logits, dtype=np.float64), np.asarray(native_bin_row, dtype=np.float64)
    rl, rb = np.asarray(ref_logits, dtype=np.float64), np.asarray(ref_bins, dtype=np.float64)
    rows, classes = rl.shape
    bins = nb.shape[1]
    if nl.shape != rl.shape or rb.shape != (rows, classes * bins) or nb.shape[0] != rows:
        raise ValueError(f"shapes differ: native {nl.shape} / {nb.shape}, reference {rl.shape} / {rb.shape}")
    nc, nk = np.asarray(native_class, dtype=np.int64), np.asarray(native_bin, dtype=np.int64)
    rc = np.argmax(rl, axis=1)
    ref_rows = rb.reshape(rows, classes, bins)[np.arange(rows), rc]
    rk = np.argmax(ref_rows, axis=1)
    same = nc == rc
    class_gap, bin_gap = _top2_gap(rl), _top2_gap(ref_rows)
    bin_differs = same & (nk != rk)
    return {"rows": int(rows),
            "max_abs_logit": max_abs_diff(nl, rl),
            "max_abs_bin": max_abs_diff(nb[same], ref_rows[same]) if np.any(same) else 0.0,
            "class_disagree": int(np.sum(~same)),
            "class_disagree_clear": int(np.sum(~same & (class_gap > 2.0 * tol))),
            "bin_disagree": int(np.sum(bin_differs)),
            "bin_disagree_clear": int(np.sum(bin_differs & (bin_gap > 2.0 * tol)))}


def variant_eligible(check: Optional[Mapping[str, Any]], rows_expected: int, tol: float) -> Tuple[bool, str]:
    """A variant may be gated when it was checked on every row, its logits are within tol of the reference, and
    its normal and bin differ on no row with a clear top-2 gap."""
    if check is None:
        return False, "not checked against ONNX Runtime"
    if check["rows"] != rows_expected:
        return False, f"checked on {check['rows']} of {rows_expected} rows"
    if not (check["max_abs_logit"] <= tol and check["max_abs_bin"] <= tol):
        return False, (f"outputs differ from ONNX Runtime (logit {check['max_abs_logit']:.3g}, "
                       f"bin {check['max_abs_bin']:.3g}, tolerance {tol:.3g})")
    if check["class_disagree_clear"] != 0 or check["bin_disagree_clear"] != 0:
        return False, (f"decision differs on {check['class_disagree_clear']} normals and "
                       f"{check['bin_disagree_clear']} bins with a clear top-2 gap")
    return True, "ok"


def parse_backends(spec: Sequence[str]) -> List[str]:
    out = [str(s) for s in spec]
    if not out or any(b not in BACKENDS for b in out):
        raise ValueError(f"backends must be a non-empty list of {BACKENDS}, got {list(spec)}")
    return out


def gated_variant(meta: Mapping[str, Any]) -> Dict[str, Any]:
    """The tool's first variant is the gated one. Returns its label, the backend asked for, the backend that ran,
    and whether that was the fallback (asked avx2, ran scalar)."""
    variants = meta.get("variants") or []
    if not variants:
        raise ValueError("the tool's meta file lists no variant")
    v = variants[0]
    return {"label": v["label"], "requested": v["requested"], "used": v["used"],
            "fallback": bool(v["requested"] != v["used"]), "reason": v.get("reason", "")}
