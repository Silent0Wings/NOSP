"""
Idea 150: the keep network's training and its build-time inference, both ON THE GPU (PLAYGROUND_RULES section 14).
Plan: .ignore/implementation/plan_shadow_caster_gpu_network.md section 3.3.

    train_split_rows     per seed, the fit rows and the held rows (a tenth) of the training poses
    train_keep_nets      S networks (5 light features -> hidden -> one keep logit per group) trained at once through
                         playground/_shared/gpu_train.py (train_stacked_mlps: CUDA or a loud error; the CPU only with
                         NOSP_ALLOW_CPU_TRAIN=1 in unit tests), full batch, Adam, early stop on the held rows
    infer_keep_prob      keep_prob of many light poses in large batches on the device (calibration and held-out poses);
                         the caller checks a sample against gpu_net_core.forward_numpy (the CPU path)

The run-time inference is NOT here: at run time the tool evaluates the same weights in a compute shader. torch is
imported inside the functions only. Random draws happen in functions named train_* only (repo rule 9).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))

import gpu_train as GT  # type: ignore # noqa: E402

Layers = List[Tuple[np.ndarray, np.ndarray]]


def train_split_rows(n_rows: int, seeds: Sequence[int], held_fraction: float) -> Tuple[np.ndarray, np.ndarray]:
    """(fit (S, n_fit), held (S, n_held)) row indices: per seed a permutation of the training poses from numpy's
    default_rng(seed), its first max(1, round(held_fraction x n)) rows held. ValueError when a side would be empty."""
    n_held = max(1, int(round(float(held_fraction) * int(n_rows))))
    if n_rows - n_held < 1:
        raise ValueError(f"{n_rows} training poses leave no fit row with {n_held} held")
    fit, held = [], []
    for seed in seeds:
        order = np.random.default_rng(int(seed)).permutation(int(n_rows))
        held.append(np.sort(order[:n_held]))
        fit.append(np.sort(order[n_held:]))
    return np.asarray(fit, np.int64), np.asarray(held, np.int64)


def _layers_of(state: Dict[str, Any], n_layers: int) -> Layers:
    """The nn.Sequential state dict of gpu_train.build_mlp as [(W (out, in), b (out,))], float32 numpy."""
    return [(state[f"{2 * i}.weight"].numpy().astype(np.float32), state[f"{2 * i}.bias"].numpy().astype(np.float32))
            for i in range(n_layers)]


def train_keep_nets(features: Any, visible: Any, seeds: Sequence[int], hidden: Sequence[int], *, learning_rate: float,
                    max_steps: int, patience: int, held_fraction: float,
                    device: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """One keep network per seed, trained at once on the device. features (P, 5) float32; visible (P, G) 0/1: the groups
    owning a shadow texel per training pose (the measured labels). Loss: binary cross-entropy on the logits.
    Returns {"models": [{"seed", "layers", "fit_rows", "held_rows", "val_loss", "best_step", "steps_run"}], "device",
    "device_name", "torch_build", "cpu_fallback", "seconds", "network_rows"}."""
    x = np.asarray(features, np.float32)
    y = np.asarray(visible, np.float32)
    if x.ndim != 2 or y.ndim != 2 or x.shape[0] != y.shape[0] or x.shape[0] < 2:
        raise ValueError(f"features (P, 5) and visible (P, G) expected, got {x.shape} and {y.shape}")
    fit, held = train_split_rows(x.shape[0], seeds, held_fraction)
    dev = device or GT.resolve_device()
    t0 = time.perf_counter()
    result = GT.train_stacked_mlps(x, y, fit, held, seeds=[int(s) for s in seeds], hidden=[int(h) for h in hidden],
                                   learning_rate=float(learning_rate), max_steps=int(max_steps), patience=int(patience),
                                   loss="bce", device=dev)
    models = []
    for i, m in enumerate(result["models"]):
        models.append({"seed": int(m["seed"]), "layers": _layers_of(m["state_dict"], len(hidden) + 1),
                       "fit_rows": fit[i], "held_rows": held[i], "val_loss": float(m["val_loss"]),
                       "best_step": int(m["best_step"]), "steps_run": int(m["steps_run"])})
    steps = max(int(m["steps_run"]) for m in result["models"])
    return {"models": models, "device": result["device"], "device_name": result["device_name"],
            "torch_build": result["torch_build"], "cpu_fallback": bool(result["cpu_fallback"]),
            "seconds": float(time.perf_counter() - t0),
            "network_rows": int(fit.shape[1]) * int(y.shape[1]) * len(models) * steps}


def infer_keep_prob(layers: Layers, features: Any, device: Optional[Dict[str, Any]] = None,
                    batch: int = 65536) -> Dict[str, Any]:
    """{"prob" (V, G) float32, "device", "device_name", "seconds", "network_rows"}: keep_prob of every pose, evaluated on
    the device in batches of `batch` poses (FP32, TF32 off). The same arithmetic as gpu_net_core.forward_numpy."""
    import torch

    x = np.asarray(features, np.float32)
    dev_info = device or GT.resolve_device()
    dev = torch.device(dev_info["device"])
    out = np.empty((x.shape[0], int(layers[-1][1].size)), np.float32)
    with GT.numeric_mode(dev.type), torch.no_grad():
        ws = [(torch.from_numpy(np.asarray(w, np.float32)).to(dev), torch.from_numpy(np.asarray(b, np.float32)).to(dev))
              for w, b in layers]
        t0 = GT.synced_clock(dev.type)
        for at in range(0, x.shape[0], int(batch)):
            h = torch.from_numpy(x[at:at + int(batch)]).to(dev)
            for i, (w, b) in enumerate(ws):
                h = torch.addmm(b, h, w.t())
                if i + 1 < len(ws):
                    h = torch.relu(h)
            out[at:at + int(batch)] = torch.sigmoid(h).cpu().numpy()
        seconds = GT.synced_clock(dev.type) - t0
    return {"prob": out, "device": dev_info["device"], "device_name": dev_info["device_name"],
            "seconds": float(seconds), "network_rows": int(out.size)}
