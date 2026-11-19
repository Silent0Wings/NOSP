"""
Idea 130 -- pure pieces of the native per-view latency path and of the GPU training record
(rework 2026-11-16, owner request; plan: .ignore/implementation/plan_view_param_grid_classifier.md section 6).

  weights file        write_weights / read_weights: the grid_classifier MLP as raw float32 (format X130MLP1),
                      read by the C++ tool's AVX2 MLP (cpp/src/nosp_x130_infer.cpp, ReadWeights)
  numpy forward       mlp_forward: the same network in float64, to check the weights file against the ONNX
  tool I/O            write_features_f32, parse_variants, read_calls_csv, read_check_csv
  statistics          latency_stats (p50 / p95 / p99 / mean in us), aa_ratio
  choice              variant_eligible, pick_variant (fastest p50 among the eligible variants)
  training record     check_cuda (no silent CPU fallback), torch_build_label, keep_bf16

Everything here is numpy and the standard library; no torch, no onnxruntime, no tool. Tests:
playground/130_view_param_grid_classifier/tests/test_native_latency.py.
"""
from __future__ import annotations

import csv
import struct
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

WEIGHTS_MAGIC = b"X130MLP1"
HEADER = struct.Struct("<8sIIIIff")          # magic, in_dim, hidden, classes, offsets, t_lo, t_hi (32 bytes)
# State-dict keys of grid_classifier_core.build_grid_net (ARM_GRID), in file order.
STATE_KEYS = ("body.0.weight", "body.0.bias", "body.2.weight", "body.2.bias",
              "logits.weight", "logits.bias", "offset.weight", "offset.bias")
BACKENDS = ("ort", "avx2")
CALLS_COLUMNS = ("variant", "backend", "threads", "round", "call", "row", "ns")
CHECK_COLUMNS = ("variant", "backend", "threads", "rows", "max_abs_logit", "max_abs_offset",
                 "argmax_disagree", "argmax_disagree_clear")


# -- weights file (X130MLP1) ---------------------------------------------------------------------------------------

def _shapes(in_dim: int, hidden: int, classes: int, offsets: int) -> List[Tuple[int, ...]]:
    return [(hidden, in_dim), (hidden,), (hidden, hidden), (hidden,),
            (classes, hidden), (classes,), (offsets, hidden), (offsets,)]


def write_weights(state: Mapping[str, Any], path: Path, *, t_lo: float, t_hi: float) -> Dict[str, int]:
    """The grid_classifier state dict (numpy arrays, or anything np.asarray accepts) -> X130MLP1 file:
    the 32-byte header, then W1, b1, W2, b2, W_logits, b_logits, W_offset, b_offset as little-endian float32,
    each weight matrix row-major [out][in] (torch's Linear layout). Returns the dimensions."""
    arrays = [np.asarray(state[k], dtype=np.float32) for k in STATE_KEYS]
    hidden, in_dim = arrays[0].shape
    classes, offsets = arrays[4].shape[0], arrays[6].shape[0]
    for key, arr, want in zip(STATE_KEYS, arrays, _shapes(in_dim, hidden, classes, offsets)):
        if arr.shape != want:
            raise ValueError(f"{key} has shape {arr.shape}, expected {want}")
        if not np.all(np.isfinite(arr)):
            raise ValueError(f"{key} has a non-finite weight")
    if not (0.0 <= t_lo < t_hi <= 1.0):
        raise ValueError(f"bad offset range [{t_lo}, {t_hi}]")
    with open(path, "wb") as f:
        f.write(HEADER.pack(WEIGHTS_MAGIC, in_dim, hidden, classes, offsets, t_lo, t_hi))
        for arr in arrays:
            f.write(np.ascontiguousarray(arr, dtype="<f4").tobytes())
    return {"in_dim": int(in_dim), "hidden": int(hidden), "classes": int(classes), "offsets": int(offsets)}


def read_weights(path: Path) -> Dict[str, Any]:
    """X130MLP1 file -> {"in_dim", "hidden", "classes", "offsets", "t_lo", "t_hi", <STATE_KEYS>: float32 arrays}."""
    data = Path(path).read_bytes()
    if len(data) < HEADER.size:
        raise ValueError(f"{path}: shorter than the header")
    magic, in_dim, hidden, classes, offsets, t_lo, t_hi = HEADER.unpack_from(data, 0)
    if magic != WEIGHTS_MAGIC:
        raise ValueError(f"{path}: not an X130MLP1 file")
    out: Dict[str, Any] = {"in_dim": in_dim, "hidden": hidden, "classes": classes, "offsets": offsets,
                           "t_lo": float(t_lo), "t_hi": float(t_hi)}
    pos = HEADER.size
    for key, shape in zip(STATE_KEYS, _shapes(in_dim, hidden, classes, offsets)):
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
    """(N, in_dim) features -> (class_logits (N, classes), offset (N, offsets)) in float64, the network of
    build_grid_net (two SiLU layers, a logits head and an offset head mapped into [t_lo, t_hi])."""
    w = {k: np.asarray(weights[k], dtype=np.float64) for k in STATE_KEYS}
    h = np.asarray(x, dtype=np.float64)
    if h.ndim != 2 or h.shape[1] != w["body.0.weight"].shape[1]:
        raise ValueError(f"features must be (N, {w['body.0.weight'].shape[1]}), got {h.shape}")
    h = _silu(h @ w["body.0.weight"].T + w["body.0.bias"])
    h = _silu(h @ w["body.2.weight"].T + w["body.2.bias"])
    logits = h @ w["logits.weight"].T + w["logits.bias"]
    z = h @ w["offset.weight"].T + w["offset.bias"]
    t_lo, t_hi = float(weights["t_lo"]), float(weights["t_hi"])
    return logits, t_lo + (t_hi - t_lo) / (1.0 + np.exp(-z))


def max_abs_diff(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError(f"shapes differ: {a.shape} vs {b.shape}")
    return float(np.max(np.abs(a - b))) if a.size else 0.0


# -- tool I/O --------------------------------------------------------------------------------------------------------

def write_features_f32(features: np.ndarray, path: Path) -> Tuple[int, int]:
    """(rows, dim) features -> raw little-endian float32, row-major (the tool's --features). Returns (rows, dim)."""
    f = np.asarray(features, dtype="<f4")
    if f.ndim != 2 or f.shape[0] == 0 or not np.all(np.isfinite(f)):
        raise ValueError(f"features must be a finite non-empty (rows, dim) array, got {f.shape}")
    Path(path).write_bytes(np.ascontiguousarray(f).tobytes())
    return int(f.shape[0]), int(f.shape[1])


def parse_variants(spec: Sequence[str]) -> List[Tuple[str, int]]:
    """["ort:1", "avx2:1", ...] -> [("ort", 1), ("avx2", 1), ...]. The AVX2 MLP is single-threaded."""
    out: List[Tuple[str, int]] = []
    for item in spec:
        backend, sep, threads = str(item).partition(":")
        if not sep or backend not in BACKENDS or not threads.isdigit() or int(threads) < 1:
            raise ValueError(f"bad variant {item!r} (want ort:<threads> or avx2:1)")
        if backend == "avx2" and int(threads) != 1:
            raise ValueError("the AVX2 MLP runs on one thread (avx2:1)")
        out.append((backend, int(threads)))
    if not out:
        raise ValueError("no variants")
    return out


def variant_name(backend: str, threads: int) -> str:
    return f"{backend}:{int(threads)}"


def _read_csv(path: Path, columns: Sequence[str]) -> List[Dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [c for c in columns if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path}: missing columns {missing}")
        return list(reader)


def read_calls_csv(path: Path) -> Dict[str, Dict[str, Any]]:
    """The tool's <prefix>_calls.csv -> {variant label: {"backend", "threads", "ns": per-call ns array}}.
    The label is the tool's (backend:threads#index), so two runs of one variant (the A/A control) stay apart."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in _read_csv(path, CALLS_COLUMNS):
        rec = out.setdefault(r["variant"], {"backend": r["backend"], "threads": int(r["threads"]), "ns": []})
        rec["ns"].append(float(r["ns"]))
    if not out:
        raise ValueError(f"{path}: no timed calls")
    for rec in out.values():
        rec["ns"] = np.asarray(rec["ns"], dtype=np.float64)
        if not np.all(np.isfinite(rec["ns"])) or np.any(rec["ns"] < 0.0):
            raise ValueError(f"{path}: a call time is negative or not finite")
    return out


def read_check_csv(path: Path) -> Dict[str, Dict[str, Any]]:
    """The tool's <prefix>_check.csv (every variant against the reference ORT session, all rows) -> by label."""
    out: Dict[str, Dict[str, Any]] = {}
    for r in _read_csv(path, CHECK_COLUMNS):
        out[r["variant"]] = {"backend": r["backend"], "threads": int(r["threads"]), "rows": int(r["rows"]),
                             "max_abs_logit": float(r["max_abs_logit"]), "max_abs_offset": float(r["max_abs_offset"]),
                             "argmax_disagree": int(r["argmax_disagree"]),
                             "argmax_disagree_clear": int(r["argmax_disagree_clear"])}
    return out


# -- statistics and the choice ---------------------------------------------------------------------------------------

def latency_stats(ns: np.ndarray) -> Dict[str, float]:
    """Per-call ns -> mean / p50 / p95 / p99 / max in microseconds, and the call count."""
    v = np.asarray(ns, dtype=np.float64) / 1e3
    if v.size == 0:
        raise ValueError("no calls")
    p50, p95, p99 = np.percentile(v, [50, 95, 99])
    return {"mean_us": float(v.mean()), "p50_us": float(p50), "p95_us": float(p95), "p99_us": float(p99),
            "max_us": float(v.max()), "calls": int(v.size)}


def aa_ratio(a: Mapping[str, float], b: Mapping[str, float]) -> float:
    """A/A control: p50 of the second identical run over the first (1.0 = no drift)."""
    if a["p50_us"] <= 0.0:
        raise ValueError("A/A reference p50 is not positive")
    return float(b["p50_us"] / a["p50_us"])


def variant_eligible(check: Optional[Mapping[str, Any]], rows_expected: int, tol: float) -> Tuple[bool, str]:
    """A variant may be picked when it was checked on every row, its logits and offsets are within tol of the
    reference ORT session, and its argmax differs on no row whose reference top-2 gap is clear of the tolerance."""
    if check is None:
        return False, "not checked against ONNX Runtime"
    if check["rows"] != rows_expected:
        return False, f"checked on {check['rows']} of {rows_expected} rows"
    if not (check["max_abs_logit"] <= tol and check["max_abs_offset"] <= tol):
        return False, (f"outputs differ from ONNX Runtime (logit {check['max_abs_logit']:.3g}, "
                       f"offset {check['max_abs_offset']:.3g}, tolerance {tol:.3g})")
    if check["argmax_disagree_clear"] != 0:
        return False, f"argmax differs on {check['argmax_disagree_clear']} rows with a clear top-2 gap"
    return True, "ok"


def pick_variant(stats: Mapping[str, Mapping[str, float]], meta: Mapping[str, Mapping[str, Any]],
                 checks: Mapping[str, Mapping[str, Any]], rows_expected: int, tol: float) -> Dict[str, Any]:
    """The fastest eligible variant: lowest p50, then lowest p99, then fewer threads, then ORT before AVX2.
    stats / meta / checks are keyed by the tool's variant label. Returns the choice and every variant's reason."""
    reasons: Dict[str, str] = {}
    pool = []
    for label, st in stats.items():
        ok, why = variant_eligible(checks.get(label), rows_expected, tol)
        reasons[label] = why
        if ok:
            m = meta[label]
            pool.append((st["p50_us"], st["p99_us"], int(m["threads"]), BACKENDS.index(m["backend"]), label))
    if not pool:
        raise ValueError("no variant is eligible: " + "; ".join(f"{k}: {v}" for k, v in sorted(reasons.items())))
    best = min(pool)[-1]
    return {"label": best, "backend": meta[best]["backend"], "threads": int(meta[best]["threads"]),
            "variant": variant_name(meta[best]["backend"], meta[best]["threads"]), "reasons": reasons}


# -- training record ---------------------------------------------------------------------------------------------------

def check_cuda(available: bool, torch_version: str, device: str = "cuda") -> None:
    """Training is on the GPU: no silent CPU fallback. Raises RuntimeError when the configured device is CUDA and
    the interpreter's torch cannot see a CUDA device (a +cpu build, a missing driver)."""
    if not str(device).startswith("cuda"):
        raise RuntimeError(f"training device {device!r} is not CUDA; the owner asked for GPU training "
                           f"(configs/grid_classifier.json train.device)")
    if not available:
        raise RuntimeError(f"torch {torch_version} sees no CUDA device (torch.cuda.is_available() is False); "
                           f"install the CUDA wheel in tools/training/.venv. No CPU fallback.")


def torch_build_label(torch_version: str, cuda_version: Optional[str]) -> str:
    """'2.8.0+cu126 (CUDA 12.6)' or '2.8.0+cpu (no CUDA)'."""
    return f"{torch_version} (CUDA {cuda_version})" if cuda_version else f"{torch_version} (no CUDA)"


def keep_bf16(fp32: Mapping[str, Any], bf16: Mapping[str, Any], *, max_top1_drop: float,
              max_val_loss_rise: float) -> Tuple[bool, str]:
    """BF16 autocast is kept only when it keeps the quality, measured on the validation views: its val top-1 is at
    most max_top1_drop below FP32's and its best val loss at most max_val_loss_rise above FP32's."""
    for name, s in (("fp32", fp32), ("bf16", bf16)):
        if s.get("val_top1") is None or s.get("best_val_loss") is None:
            return False, f"{name} has no validation measurement"
    drop = float(fp32["val_top1"]) - float(bf16["val_top1"])
    rise = float(bf16["best_val_loss"]) - float(fp32["best_val_loss"])
    if drop > max_top1_drop:
        return False, f"bf16 val top-1 is {drop:.4f} below fp32 (limit {max_top1_drop})"
    if rise > max_val_loss_rise:
        return False, f"bf16 best val loss is {rise:.4g} above fp32 (limit {max_val_loss_rise})"
    return True, f"bf16 keeps the quality (top-1 drop {drop:.4f}, val loss rise {rise:.4g})"
