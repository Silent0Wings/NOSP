"""
Idea 192 (step 1): the GPU network work, through playground/_shared/gpu_train.py only.

    train_stacked_fits     one fit per (mesh, texture seed, path): 3 model seeds stacked, one held split shared by all of
                           them, Adam and early stop on the device (gpu_train.train_stacked_mlps). CUDA or nothing.
    predict_stacked        the sigmoid outputs of every stacked model for all views in one batched forward per model
    load_states            the saved weights of one fit, as numpy arrays keyed "0.weight", "0.bias", "2.weight", ...

Torch is imported inside the functions only. There is no CPU fit path: the device record must come from
gpu_train.resolve_device("cuda") and must not be a CPU fallback (the run script checks this as well).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import numpy as np


def load_model(path: Path) -> Dict[str, np.ndarray]:
    """One saved model (one npz per model): its weights keyed like the nn.Sequential state dict."""
    with np.load(path) as z:
        return {k: np.array(z[k]) for k in z.files}


def save_model(path: Path, state: Mapping[str, Any]) -> None:
    """One model's weights as float32 numpy arrays, keyed like the nn.Sequential state dict (torch tensors or arrays)."""
    arrays = {}
    for k, v in state.items():
        raw = v.detach().cpu().numpy() if hasattr(v, "detach") else np.asarray(v)
        arrays[k] = np.asarray(raw, np.float32)
    np.savez_compressed(path, **arrays)


def train_stacked_fits(features: np.ndarray, targets: np.ndarray, held_mask: np.ndarray, *, seeds: Sequence[int],
                       cfg: Mapping[str, Any], device: Mapping[str, Any]) -> Dict[str, Any]:
    """S = len(seeds) MLPs (features -> hidden -> one output per texture and mip), trained together on the device.
    Rows with held_mask True are the early-stop split; the rest are the fit split. The same rows for every model seed.
    `device` is a gpu_train.resolve_device record (CUDA). Returns gpu_train.train_stacked_mlps' result dict."""
    import gpu_train as GT  # type: ignore  (playground/_shared on sys.path)

    if device.get("device") != "cuda" or bool(device.get("cpu_fallback")):
        raise RuntimeError("training needs the CUDA device record; a CPU record is refused")
    held = np.asarray(held_mask, bool)
    fit_idx = np.flatnonzero(~held).astype(np.int64)
    held_idx = np.flatnonzero(held).astype(np.int64)
    s = len(seeds)
    return GT.train_stacked_mlps(
        np.asarray(features, np.float32), np.asarray(targets, np.float32),
        np.tile(fit_idx, (s, 1)), np.tile(held_idx, (s, 1)),
        seeds=[int(x) for x in seeds], hidden=[int(cfg["hidden"])], learning_rate=float(cfg["learning_rate"]),
        max_steps=int(cfg["max_steps"]), patience=int(cfg["patience"]), loss="bce", pos_weight=None,
        device=dict(device), sync_every=int(cfg["sync_every"]), precision=str(cfg["precision"]), deterministic=True)


def predict_stacked(states: Sequence[Mapping[str, np.ndarray]], features: np.ndarray,
                    device: Mapping[str, Any]) -> np.ndarray:
    """Sigmoid outputs of every model for every view: (models, views, outputs) float32. One batched forward per model over
    all views. ReLU between layers, as in gpu_train.build_mlp."""
    import torch

    dev = torch.device(str(device["device"]))
    x = torch.from_numpy(np.asarray(features, np.float32)).to(dev)
    outs: List[np.ndarray] = []
    with torch.no_grad():
        for state in states:
            n_layers = len(state) // 2
            h = x
            for li in range(n_layers):
                w = torch.from_numpy(np.asarray(state[f"{2 * li}.weight"], np.float32)).to(dev)
                b = torch.from_numpy(np.asarray(state[f"{2 * li}.bias"], np.float32)).to(dev)
                h = h @ w.t() + b
                if li < n_layers - 1:
                    h = torch.relu(h)
            outs.append(torch.sigmoid(h).cpu().numpy().astype(np.float32))
    return np.stack(outs)


def _pct(values: Sequence[float]) -> Dict[str, Any]:
    arr = np.asarray(values, np.float64)
    return {"p50": float(np.percentile(arr, 50)), "p95": float(np.percentile(arr, 95)), "n": int(arr.size)}


def measure_decision_costs(state: Mapping[str, np.ndarray], rows: np.ndarray, device: Mapping[str, Any], reps: int,
                           warmup: int) -> Dict[str, Any]:
    """Measured decision cost of one model, in microseconds (inference only, no training):
      gpu_batch1_us             one view at a time on the GPU: input copied to the device, forward, answer copied back;
                                torch.cuda.synchronize before and after the timed call; warm-up excluded; p50 and p95
      cpu_batch1_us             the same forward on the CPU with torch, batch 1, torch.set_num_threads(1) (restored after)
      gpu_batched_per_view_us   all rows in one batched GPU forward, time divided by the row count (p50 and p95 over the runs)
    `rows` are the scored views' model inputs (n, features); `state` is one model's weights (numpy)."""
    import time

    import torch

    gdev = torch.device(str(device["device"]))
    layers = len(state) // 2
    gpu_w = [(torch.from_numpy(np.asarray(state[f"{2 * li}.weight"], np.float32)).to(gdev),
              torch.from_numpy(np.asarray(state[f"{2 * li}.bias"], np.float32)).to(gdev)) for li in range(layers)]
    cpu_w = [(torch.from_numpy(np.asarray(state[f"{2 * li}.weight"], np.float32)),
              torch.from_numpy(np.asarray(state[f"{2 * li}.bias"], np.float32))) for li in range(layers)]

    def forward(x: Any, weights: Any) -> Any:
        h = x
        for li, (w, b) in enumerate(weights):
            h = h @ w.t() + b
            if li < layers - 1:
                h = torch.relu(h)
        return torch.sigmoid(h)

    rows = np.ascontiguousarray(np.asarray(rows, np.float32))
    n = int(rows.shape[0])
    out: Dict[str, Any] = {"rows": n, "reps": int(reps), "warmup": int(warmup)}
    with torch.no_grad():
        times: List[float] = []
        for i in range(int(warmup) + int(reps)):
            row = np.ascontiguousarray(rows[i % n][None, :])
            torch.cuda.synchronize(gdev)
            t0 = time.perf_counter()
            y = forward(torch.from_numpy(row).to(gdev), gpu_w).cpu().numpy()
            torch.cuda.synchronize(gdev)
            t1 = time.perf_counter()
            if i >= int(warmup):
                times.append((t1 - t0) * 1e6)
        out["gpu_batch1_us"] = _pct(times)
        prev_threads = torch.get_num_threads()
        torch.set_num_threads(1)
        try:
            times = []
            for i in range(int(warmup) + int(reps)):
                row_t = torch.from_numpy(np.ascontiguousarray(rows[i % n][None, :]))
                t0 = time.perf_counter()
                y = forward(row_t, cpu_w).numpy()
                t1 = time.perf_counter()
                if i >= int(warmup):
                    times.append((t1 - t0) * 1e6)
            out["cpu_batch1_us"] = _pct(times)
        finally:
            torch.set_num_threads(prev_threads)
        x_all = torch.from_numpy(rows).to(gdev)
        runs: List[float] = []
        for i in range(int(warmup) + 5):
            torch.cuda.synchronize(gdev)
            t0 = time.perf_counter()
            y = forward(x_all, gpu_w).cpu().numpy()
            torch.cuda.synchronize(gdev)
            t1 = time.perf_counter()
            if i >= int(warmup):
                runs.append((t1 - t0) * 1e6 / max(n, 1))
        out["gpu_batched_per_view_us"] = _pct(runs)
    return out
