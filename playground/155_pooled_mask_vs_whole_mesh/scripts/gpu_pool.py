"""
Idea 155: the build-time inference of the pool stage, on the GPU (PLAYGROUND_RULES section 14; owner_decisions item 123).

The pooled region masks are built ahead of time from idea 100's network (idea 136's files): one network row per camera point
of every region. This module runs that network on the device of `playground/_shared/gpu_train.py` (CUDA, or a loud error;
the CPU only with NOSP_ALLOW_CPU_TRAIN=1, for the unit tests), in ONE batch, FP32, and keeps the answers equal to the CPU
path's (ONNX Runtime, idea 100's predict_keep):

  * a row with any output near the walk's threshold (within `margin` in pre-sigmoid units, or within `prob_margin` in
    probability) is redone with the CPU session, so neither the device's rounding nor ONNX Runtime's approximate float32
    sigmoid can flip a keep decision;
  * a spread sample of the other rows is compared with the CPU session: the keep decisions (keep_prob >= tau) must be equal
    on every output, else ValueError (the flow stops; nothing is written).

No network runs after this stage: the tool reads the masks as files.

    read_layers          the exported graph's layers (the onnx package of the training venv)
    device_logits        the pre-sigmoid outputs of the layers on a torch device, one batch, FP32
    keep_prob_checked    the keep probabilities for the walk, device first, CPU for the risky rows, checked on a sample
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Sequence, Tuple

import numpy as np

_SCRIPTS = Path(__file__).resolve().parent
_SHARED = _SCRIPTS.parents[1] / "_shared"
for _p in (_SHARED, _SCRIPTS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pooled_whole_core as Q  # noqa: E402

# Distance from the threshold below which a row is redone on the CPU. Pre-sigmoid: idea 131 measured device and CPU
# values at most 1.5e-5 apart on these small MLPs; 1e-4 leaves about 7 times that. Probability: ONNX Runtime's float32
# sigmoid is off by about 1e-7 in absolute terms (seen 2026-11-18 on idea 136's T100k_1 networks, whose tau is 2e-5: the
# exact sigmoid and the session disagreed on one output 1.2e-4 pre-sigmoid units from the threshold); 2e-6 leaves 20 times
# that.
RECHECK_MARGIN = 1.0e-4
RECHECK_PROB_MARGIN = 2.0e-6
CHECK_ROWS = 128


def read_layers(onnx_path: Any) -> List[Dict[str, Any]]:
    """The float32 layers of idea 100's exported network (Q.mlp_layers_from_graph on the graph the onnx package reads)."""
    import onnx  # type: ignore  # the training venv's onnx
    from onnx import numpy_helper  # type: ignore

    model = onnx.load(str(onnx_path))
    inits = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
    nodes = [{"op": n.op_type, "inputs": list(n.input), "outputs": list(n.output),
              "attrs": {a.name: onnx.helper.get_attribute_value(a) for a in n.attribute}} for n in model.graph.node]
    return Q.mlp_layers_from_graph(nodes, inits)


def device_logits(layers: Sequence[Mapping[str, Any]], features: Any, device: str) -> Tuple[np.ndarray, float]:
    """(logits (V, N) float32, seconds): the layers on `device` ("cuda" or "cpu") with torch, the whole batch at once, FP32
    (TF32 off). The seconds cover the weights' upload, the forward pass and the download, after the device has finished."""
    import torch
    import gpu_train  # type: ignore  # playground/_shared

    x_np = np.ascontiguousarray(np.asarray(features, np.float32))
    if x_np.ndim != 2 or x_np.shape[0] == 0 or x_np.shape[1] != np.asarray(layers[0]["w"]).shape[1]:
        raise ValueError(f"features must be a non-empty (V, {np.asarray(layers[0]['w']).shape[1]}) array, got {x_np.shape}")
    dev = torch.device(device)
    with gpu_train.numeric_mode(dev.type), torch.no_grad():
        t0 = gpu_train.synced_clock(dev.type)
        h = torch.from_numpy(x_np).to(dev)
        for k, layer in enumerate(layers):
            w = torch.from_numpy(np.array(layer["w"], np.float32)).to(dev)  # a copy: the graph's arrays are read-only
            b = torch.from_numpy(np.array(layer["b"], np.float32)).to(dev)
            h = torch.addmm(b, h, w.t())
            if k < len(layers) - 1:
                h = torch.relu(h)
        out = h.float().cpu().numpy()
        seconds = gpu_train.synced_clock(dev.type) - t0
    return np.ascontiguousarray(out, np.float32), float(seconds)


def _sigmoid32(logits: np.ndarray) -> np.ndarray:
    with np.errstate(over="ignore"):
        return (1.0 / (1.0 + np.exp(-np.asarray(logits, np.float64)))).astype(np.float32)


def keep_prob_checked(onnx_path: Any, features: Any, tau: float, cpu_predict: Callable[[Any, Any], np.ndarray],
                      device_info: Mapping[str, Any], *, margin: float = RECHECK_MARGIN,
                      prob_margin: float = RECHECK_PROB_MARGIN, check_rows: int = CHECK_ROWS) -> Tuple[np.ndarray, Dict[str, Any]]:
    """(keep_prob (V, N) float32, record). The network's rows on the device of `device_info` (a gpu_train.resolve_device()
    record); the rows near the threshold tau replaced by the CPU session's rows (`cpu_predict(onnx_path, features)`, idea
    100's predict_keep); then a spread sample of `check_rows` other rows compared with the CPU session on the decision
    keep_prob >= tau: any difference is a ValueError. The record holds the device, its name, the rows, the rows redone on
    the CPU, the rows checked and the seconds of each part."""
    feats = np.ascontiguousarray(np.asarray(features, np.float32))
    layers = read_layers(onnx_path)
    logits, device_s = device_logits(layers, feats, str(device_info["device"]))
    prob = _sigmoid32(logits)
    risky = Q.near_cut_rows(logits, tau, margin, prob_margin)
    t0 = time.perf_counter()
    if risky.size:
        prob[risky] = np.asarray(cpu_predict(onnx_path, feats[risky]), np.float32)
    recheck_s = time.perf_counter() - t0

    safe = np.setdiff1d(np.arange(feats.shape[0], dtype=np.int64), risky)
    sample = safe[Q.spread_rows(safe.size, check_rows)] if safe.size else safe
    t0 = time.perf_counter()
    differing = 0
    max_abs = 0.0
    if sample.size:
        ref = np.asarray(cpu_predict(onnx_path, feats[sample]), np.float32)
        differing = int(((ref >= np.float32(tau)) != (prob[sample] >= np.float32(tau))).sum())
        max_abs = float(np.abs(ref.astype(np.float64) - prob[sample].astype(np.float64)).max())
    check_s = time.perf_counter() - t0
    if differing:
        raise ValueError(f"{onnx_path}: {differing} keep decisions differ between the device and the CPU session on "
                         f"{sample.size} checked rows (margins {margin}, {prob_margin}); raise the margins")
    record = {"device": str(device_info["device"]), "device_name": str(device_info.get("device_name", "")),
              "torch_build": str(device_info.get("torch_build", "")),
              "cpu_fallback": bool(device_info.get("cpu_fallback", False)),
              "network_rows": int(feats.shape[0]), "outputs_per_row": int(logits.shape[1]),
              "rows_redone_on_cpu": int(risky.size), "rows_checked_against_cpu": int(sample.size),
              "differing_decisions": int(differing), "max_abs_prob_difference_on_checked_rows": max_abs,
              "margin_pre_sigmoid": float(margin), "margin_probability": float(prob_margin),
              "device_seconds": float(device_s), "cpu_recheck_seconds": float(recheck_s),
              "cpu_check_seconds": float(check_s)}
    return prob, record
