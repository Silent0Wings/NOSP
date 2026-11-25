"""Margins, ONNX export and parity for idea 185. Runs on the CPU, one pose per ONNX call (batch 1).

Why CPU: the predicted cutoff feeds the CPU culling of the reference rasteriser, so the network runs where
its answer is used. Training is on the GPU (train_pinball.py). Torch and onnxruntime are imported inside the
functions, so the pure helpers load without them.

Steps:
  1. Export a raw graph (sigmoid heads, zero margins) for calibration. It is an intermediate file, not deployed.
  2. Run it at batch 1 on the calibration views. Margins: conformal quantile of the residuals.
       scalar head: t_scalar - pred over views
       grid head:   per view, max over the 64 cells of (t_grid - pred); conformal quantile over views
  3. Export the deployed ONNX (sigmoid + margin, clamped to [0, 1]). Stamp dataset provenance.
  4. Parity: deployed ONNX against the torch graph, batch 1, test views (tolerance 1e-5).
  5. Predictions CSV for the test views (view_id, t_scalar_pred, t_grid_pred_00..63) for the evaluator.
Exit 3 (BLOCKED) when torch or onnxruntime is missing.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = Path(__file__).resolve().parents[3]
SHARED = Path(__file__).resolve().parents[2] / "_shared"
TOOLS = REPO / "tools" / "training"
GRID_CELLS = 64
PARITY_TOL = 1e-5
INPUT = "features"
EXIT_BLOCKED = 3


def conformal_index(n: int, level: float) -> int:
    """Finite-sample conformal index: ceil((n + 1) * level) - 1, clipped to [0, n - 1]."""
    if n < 1:
        raise ValueError("no calibration rows")
    k = int(math.ceil((n + 1) * float(level))) - 1
    return min(max(k, 0), n - 1)


def conformal_margin(residuals: Sequence[float], level: float) -> float:
    """max(0, conformal quantile of the residuals). Residuals are oracle minus prediction."""
    r = np.sort(np.asarray(residuals, dtype=np.float64).reshape(-1))
    if not np.all(np.isfinite(r)):
        raise ValueError("non-finite residual")
    return max(0.0, float(r[conformal_index(r.size, level)]))


def view_residuals_grid(t_true: np.ndarray, pred: np.ndarray) -> np.ndarray:
    """Per view: the largest (oracle - prediction) over its 64 cells."""
    return np.max(np.asarray(t_true, dtype=np.float64) - np.asarray(pred, dtype=np.float64), axis=1)


def apply_margin(pred: np.ndarray, delta: float) -> np.ndarray:
    return np.clip(np.asarray(pred, dtype=np.float64) + float(delta), 0.0, 1.0)


def write_predictions_csv(path: Path, view_id: np.ndarray, t_scalar: np.ndarray, t_grid: np.ndarray = None) -> None:
    header = ["view_id", "t_scalar_pred"]
    if t_grid is not None:
        header += [f"t_grid_pred_{i:02d}" for i in range(GRID_CELLS)]
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        for k, vid in enumerate(view_id):
            row = [int(vid), f"{float(t_scalar[k]):.9g}"]
            if t_grid is not None:
                row += [f"{float(x):.9g}" for x in t_grid[k]]
            w.writerow(row)


def _load_net(ckpt: Path, in_dim: int, hidden: Sequence[int]):
    import torch
    import gpu_train as GT  # noqa: E402  (_shared; numpy-only at import)

    net = GT.build_mlp(in_dim, list(hidden), 1 + GRID_CELLS)
    net.load_state_dict(torch.load(str(ckpt), map_location="cpu"))
    net.eval()
    return net


def _deployed_module(net, delta_s: float, delta_g: float):
    import torch

    class Deployed(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.net = net
            self.register_buffer("delta_s", torch.tensor(float(delta_s), dtype=torch.float32))
            self.register_buffer("delta_g", torch.tensor(float(delta_g), dtype=torch.float32))

        def forward(self, features):
            out = self.net(features)
            t_s = torch.clamp(torch.sigmoid(out[:, :1]) + self.delta_s, 0.0, 1.0)
            t_g = torch.clamp(torch.sigmoid(out[:, 1:]) + self.delta_g, 0.0, 1.0)
            return t_s, t_g

    return Deployed().eval()


def _export(net, delta_s: float, delta_g: float, path: Path, in_dim: int) -> None:
    import torch

    mod = _deployed_module(net, delta_s, delta_g)
    dummy = torch.zeros((1, in_dim), dtype=torch.float32)
    kwargs = dict(input_names=[INPUT], output_names=["t_scalar", "t_grid"],
                  dynamic_axes={INPUT: {0: "batch"}, "t_scalar": {0: "batch"}, "t_grid": {0: "batch"}},
                  opset_version=17)
    torch.onnx.export(mod, (dummy,), str(path), dynamo=False, **kwargs)


def _run_rows(onnx_path: Path, feats: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """One ONNX call per row (batch 1), CPU execution provider."""
    import onnxruntime as ort

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    n = feats.shape[0]
    s = np.zeros(n, dtype=np.float64)
    g = np.zeros((n, GRID_CELLS), dtype=np.float64)
    for i in range(n):
        out = sess.run(["t_scalar", "t_grid"], {INPUT: feats[i:i + 1]})
        s[i] = float(out[0][0, 0])
        g[i] = out[1][0]
    return s, g


def measure_onnx_latency(onnx_path: Path, feats: np.ndarray, warmup: int = 50) -> Dict[str, object]:
    """Single-pose latency of the deployed ONNX on CPU, batch 1. Reported only (not gated, not tile keys)."""
    import onnxruntime as ort

    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    feats = np.asarray(feats, dtype=np.float32)
    for i in range(min(int(warmup), feats.shape[0])):
        sess.run(["t_scalar", "t_grid"], {INPUT: feats[i:i + 1]})
    times = []
    for i in range(feats.shape[0]):
        t0 = time.perf_counter_ns()
        sess.run(["t_scalar", "t_grid"], {INPUT: feats[i:i + 1]})
        times.append(time.perf_counter_ns() - t0)
    us = np.asarray(times, dtype=np.float64) / 1000.0
    return {"poses": int(us.size), "p50_us": float(np.percentile(us, 50)), "p99_us": float(np.percentile(us, 99)),
            "mean_us": float(us.mean()), "backend": "onnxruntime CPUExecutionProvider, batch 1", "network": True}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv: Sequence[str]) -> int:
    ap = argparse.ArgumentParser(description="idea 185 margins, ONNX export and parity (CPU)")
    ap.add_argument("--arrays", type=Path, required=True)
    ap.add_argument("--ckpt", type=Path, required=True)
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--hidden", default="64,64")
    ap.add_argument("--level", type=float, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(list(argv))
    sys.path.insert(0, str(TOOLS))
    sys.path.insert(0, str(SHARED))
    try:
        import torch as T
        import onnx  # noqa: F401
        import onnxruntime  # noqa: F401
        from onnx_provenance import provenance_for_dataset, stamp_onnx
    except ImportError as exc:
        print(f"BLOCKED: calibrate_export: {exc}; no ONNX and no predictions", flush=True)
        return EXIT_BLOCKED

    hidden = [int(x) for x in a.hidden.split(",") if x.strip()]
    arrs = np.load(a.arrays)
    feats = np.asarray(arrs["features"], dtype=np.float32)
    t_s = np.asarray(arrs["t_scalar"], dtype=np.float64)
    t_g = np.asarray(arrs["t_grid"], dtype=np.float64)
    cal = np.asarray(arrs["idx_calibration"], dtype=np.int64)
    test = np.asarray(arrs["idx_test"], dtype=np.int64)
    view_id = np.asarray(arrs["view_id"], dtype=np.int64)
    in_dim = feats.shape[1]
    out = a.out
    out.mkdir(parents=True, exist_ok=True)

    net = _load_net(a.ckpt, in_dim, hidden)
    raw_path = out / "calib_raw_graph.onnx"
    _export(net, 0.0, 0.0, raw_path, in_dim)
    cal_s, cal_g = _run_rows(raw_path, feats[cal])
    delta_s = conformal_margin(t_s[cal] - cal_s, a.level)
    delta_g = conformal_margin(view_residuals_grid(t_g[cal], cal_g), a.level)

    dep = out / "splat_cutoff_185.onnx"
    _export(net, delta_s, delta_g, dep, in_dim)
    stamp_onnx(dep, provenance_for_dataset(a.dataset, a.ckpt))

    test_s, test_g = _run_rows(dep, feats[test])
    mod = _deployed_module(net, delta_s, delta_g)
    worst = 0.0
    with T.no_grad():
        for i in range(test.size):
            ts, tg = mod(T.from_numpy(feats[int(test[i]):int(test[i]) + 1].copy()))
            worst = max(worst, abs(float(ts[0, 0]) - test_s[i]), float(np.max(np.abs(tg.numpy()[0] - test_g[i]))))
    if worst > PARITY_TOL:
        print(f"ONNX parity failed: max abs error {worst:.3g} > {PARITY_TOL:g}", flush=True)
        return 1

    csv_path = out / "pred_model.csv"
    write_predictions_csv(csv_path, view_id[test], test_s, test_g)
    result = {"margins": {"model_scalar": delta_s, "model_grid": delta_g}, "level": a.level,
              "n_calibration": int(cal.size), "n_test": int(test.size), "onnx": str(dep),
              "onnx_sha256": _sha256(dep), "parity_max_abs_err": worst, "predictions_csv": str(csv_path),
              "calibration_graph": str(raw_path), "checkpoint": str(a.ckpt)}
    (out / "calibrate.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"margins: scalar {delta_s:.5f}, grid {delta_g:.5f}; parity {worst:.2e}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
