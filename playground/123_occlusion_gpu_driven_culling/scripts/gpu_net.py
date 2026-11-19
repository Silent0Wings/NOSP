"""Idea 123's build-time network evaluation on the GPU (PLAYGROUND_RULES section 14: network work runs on the GPU).

  device_info()              the training device record (gpu_train.resolve_device): CUDA, or a loud RuntimeError
  predict_keep_gpu(layers, features, info)
                             float32 (V, N) keep probabilities of idea 100's MLP for one batch of camera features, one
                             torch call on the GPU. `layers` come from gpu_core.onnx_layers (the ONNX file's initialisers);
                             a CPU device is refused here, so no silent CPU fallback.

The flow makes one batch call per mesh and seed (the tau calibration poses and the cap views together, or the first cap
view as the readback reference). The answers are checked equal to the ONNX Runtime path on a sample in
tests/test_gpu_net.py. TF32 is off, so the float32 arithmetic matches the exported graph up to float rounding.

torch is imported inside the functions only.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

N_FEATURES = 5  # idea 100's camera features (node_core.camera_features)
_INFO: Optional[Dict[str, Any]] = None


def device_info() -> Dict[str, Any]:
    """gpu_train.resolve_device() once per process; raises unless CUDA is available."""
    global _INFO
    if _INFO is None:
        import gpu_train  # type: ignore

        info = gpu_train.resolve_device()
        if info["device"] != "cuda":
            raise RuntimeError(f"network evaluation needs CUDA, got {info['device']} ({info['device_reason']})")
        _INFO = info
    return _INFO


def predict_keep_gpu(layers: Sequence[Tuple[np.ndarray, np.ndarray]], features: Any,
                     info: Optional[Dict[str, Any]] = None) -> np.ndarray:
    """float32 (V, N) keep probabilities for features (V, N_FEATURES). layers: [(W (out, in), b (out,))], ReLU between
    layers, a sigmoid at the end. One batch, one device call; the result is copied back to the host once."""
    import torch

    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    if not layers:
        raise ValueError("no layers")
    dev_info = info if info is not None else device_info()
    if dev_info["device"] != "cuda":
        raise RuntimeError("network evaluation needs CUDA; the CPU is not used for it")
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    dev = torch.device("cuda")
    with torch.no_grad():
        h = torch.tensor(x, device=dev)
        for i, (w, b) in enumerate(layers):
            W = torch.tensor(np.asarray(w, np.float32), device=dev)  # torch.tensor copies (the ONNX arrays are read-only)
            B = torch.tensor(np.asarray(b, np.float32).reshape(-1), device=dev)
            h = torch.nn.functional.linear(h, W, B)
            if i < len(layers) - 1:
                h = torch.relu(h)
        p = torch.sigmoid(h)
    return p.float().cpu().numpy().reshape(x.shape[0], -1)
