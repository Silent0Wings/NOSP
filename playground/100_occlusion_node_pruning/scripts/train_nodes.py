"""Node network for idea 100 (a network that switches off tree nodes from the camera position).

A small MLP maps the 5 camera features of a pose to one logit per tree node (multi-label: a node is visible on a pose when
any group under it is). Trained with BCE and a positive weight from the label balance, Adam, full batch, early stop on a
held-out tenth of the training poses. Exported to ONNX (input "camera" (batch, 5), output "keep_prob" (batch, N), sigmoid)
and read back with onnxruntime.

torch, torch.nn and onnxruntime are imported inside the functions only, so this module imports with numpy alone.
Random draws happen in split_holdout only (repo rule 9); torch.manual_seed(seed) fixes the weights, as idea 79's
train_masks.py does. The training is full batch, so no minibatch order is drawn.
"""

import copy
from pathlib import Path
from typing import Any, Dict, Tuple

import os

import numpy as np

N_FEATURES = 5


POS_WEIGHT_MAX = 100.0


def split_holdout(n_rows: int, seed: int, fraction: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), both sorted ascending: the held-out rows are the first max(1, round(fraction x n)) of a
    permutation drawn from np.random.default_rng(seed). The only random draw of this module. ValueError when n_rows is
    below 2 or the fraction leaves no fit row."""
    n = int(n_rows)
    if n < 2:
        raise ValueError(f"need at least 2 rows to hold out, got {n}")
    k = max(1, int(round(float(fraction) * n)))
    if k >= n:
        raise ValueError(f"fraction {fraction} holds out every one of {n} rows")
    perm = np.random.default_rng(int(seed)).permutation(n)
    held = np.sort(perm[:k]).astype(np.int64)
    fit = np.sort(perm[k:]).astype(np.int64)
    return fit, held


def train_node_net(features: Any, node_labels: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Trains on the fit rows of split_holdout(P, seed, cfg["val_fraction"]) and stops early on the held-out rows.

    features (P, 5) float32 (camera_features), node_labels (P, N) bool (node_labels of the group labels). cfg keys: hidden
    (list of widths), learning_rate, max_steps, patience (steps without a better held-out loss), val_fraction, threads.
    The state with the lowest held-out loss is kept and exported to out_dir/node_net_seed{seed}.onnx.
    Returns {"onnx", "parameters", "first_loss", "final_loss", "best_step", "steps_run", "val_loss", "fit_rows",
    "held_rows", "threads", "torch_version"}.
    """
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(node_labels, bool)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"node_labels must be (P, N) with P = {x_np.shape[0]}, got {y_np.shape}")
    fit, held = split_holdout(x_np.shape[0], seed, float(cfg["val_fraction"]))

    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.set_num_threads(int(cfg["threads"]))
    torch.manual_seed(int(seed))
    n_nodes = int(y_np.shape[1])
    layers: list = []
    prev = N_FEATURES
    for width in cfg["hidden"]:
        layers += [nn.Linear(prev, int(width)), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, n_nodes))
    net = nn.Sequential(*layers)
    parameters = int(sum(int(p.numel()) for p in net.parameters()))

    class ExportWrapper(nn.Module):
        def __init__(self, inner: nn.Module) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, h):  # type: ignore[no-untyped-def]
            return torch.sigmoid(self.inner(h))

    y_fit = y_np[fit].astype(np.float32)
    pos = y_fit.sum(axis=0)
    neg = float(fit.size) - pos
    # Clipped to [1, POS_WEIGHT_MAX]: a node seen on every fit pose (the root) would get weight 0 and an unconstrained
    # logit, and a rare node would dominate the loss (audit S1).
    pos_weight = torch.from_numpy(np.clip(neg / np.maximum(pos, 1.0), 1.0, POS_WEIGHT_MAX).astype(np.float32))
    x_fit, x_held = torch.from_numpy(x_np[fit]), torch.from_numpy(x_np[held])
    y_fit_t = torch.from_numpy(y_fit)
    y_held_t = torch.from_numpy(y_np[held].astype(np.float32))

    optimizer = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    max_steps, patience = int(cfg["max_steps"]), int(cfg["patience"])
    best_state = None
    best_loss = float("inf")
    best_step = 0
    stale = 0
    losses: list = []
    steps_run = 0
    for step in range(1, max_steps + 1):
        net.train()
        logits = net(x_fit)
        loss = F.binary_cross_entropy_with_logits(logits, y_fit_t, pos_weight=pos_weight)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))
        steps_run = step
        net.eval()
        with torch.no_grad():
            val = float(F.binary_cross_entropy_with_logits(net(x_held), y_held_t, pos_weight=pos_weight).item())
        if val < best_loss:
            best_loss, best_step, stale = val, step, 0
            best_state = copy.deepcopy(net.state_dict())
        else:
            stale += 1
            if stale >= patience:
                break

    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    onnx_path = out_path / f"node_net_seed{int(seed)}.onnx"
    wrapper = ExportWrapper(net)
    wrapper.eval()
    torch.onnx.export(wrapper, (torch.zeros(2, N_FEATURES),), str(onnx_path), input_names=["camera"],
                      output_names=["keep_prob"], dynamic_axes={"camera": {0: "batch"}, "keep_prob": {0: "batch"}},
                      opset_version=17, dynamo=False)
    return {"onnx": str(onnx_path), "parameters": parameters, "first_loss": losses[0], "final_loss": losses[-1],
            "best_step": int(best_step), "steps_run": int(steps_run), "val_loss": float(best_loss),
            "fit_rows": int(fit.size), "held_rows": int(held.size), "threads": int(torch.get_num_threads()),
            "torch_version": str(torch.__version__)}


_SESSIONS: Dict[str, Any] = {}


def _session(onnx_path: Any) -> Any:
    """One inference session per file, built on first use, so a timed call holds no session setup."""
    key = str(onnx_path)
    if key not in _SESSIONS:
        import onnxruntime as ort

        options = ort.SessionOptions()
        # Owner 2026-11-16 (runs must be faster): the intra-op thread count is NOSP_ORT_THREADS (default 1, the
        # recorded runs' setting). The main session sets it for untimed stages; a timed per-view call keeps 1 unless
        # the run's record says otherwise. Logged in owner_decisions item 61.
        options.intra_op_num_threads = max(1, int(os.environ.get("NOSP_ORT_THREADS", "1") or "1"))
        options.inter_op_num_threads = 1
        _SESSIONS[key] = ort.InferenceSession(key, options, providers=["CPUExecutionProvider"])
    return _SESSIONS[key]


def predict_keep(onnx_path: Any, features: Any) -> np.ndarray:
    """float32 (V, N) keep probabilities from the exported graph, CPU provider, one thread, in input order. The session is
    built once per file (_session), so the flow's perf_counter around a single-view call times the inference only."""
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    out = _session(onnx_path).run(["keep_prob"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1)
