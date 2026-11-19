"""Node-score network for idea 104 (a learned draw order): a small MLP maps the 5 camera features of a pose to one score per
tree node, trained on the regression targets log1p(visible pixels) of the node's subtree (MSE), Adam, full batch, early stop
on a held-out tenth of the training poses. Exported to ONNX: input "camera" (batch, 5), output "score" (batch, N), no
activation (a score, not a probability). Plan: .ignore/implementation/plan_occlusion_draw_order.md, section 3.

Pattern of idea 100's train_nodes.py (BCE on visibility, the same split and early stop), with the loss and the output
changed. That file is not imported; this module is the trainer of idea 104.

torch, torch.nn and onnxruntime are imported inside the functions only, so this module imports with numpy alone. The one
random draw is split_holdout (np.random.default_rng(seed)); torch.manual_seed(seed) fixes the weights. Training is full batch,
so no minibatch order is drawn.
"""

import copy
from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np

N_FEATURES = 5


def split_holdout(n_rows: int, seed: int, fraction: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), both sorted ascending: the held-out rows are the first max(1, round(fraction x n)) of a
    permutation drawn from np.random.default_rng(seed). ValueError when n_rows is below 2 or the fraction leaves no fit row."""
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


def train_score_net(features: Any, targets: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Trains on the fit rows of split_holdout(P, seed, cfg["val_fraction"]) and stops early on the held-out rows.

    features (P, 5) float32 (camera_features), targets (P, N) float32 (regression_targets: log1p of the pixels per node).
    cfg keys: hidden (list of widths), learning_rate, max_steps, patience (steps without a better held-out loss),
    val_fraction, threads. The state with the lowest held-out loss is kept and exported to out_dir/score_net_seed{seed}.onnx.
    Returns {"onnx", "parameters", "first_loss", "final_loss", "best_step", "steps_run", "val_loss", "fit_rows",
    "held_rows", "threads", "torch_version"}. ValueError for a shape that is not (P, 5) and (P, N) with P >= 2.
    """
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(targets, np.float32)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"targets must be (P, N) with P = {x_np.shape[0]}, got {y_np.shape}")
    if not np.isfinite(y_np).all():
        raise ValueError("targets are not finite")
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

    x_fit, x_held = torch.from_numpy(x_np[fit]), torch.from_numpy(x_np[held])
    y_fit_t = torch.from_numpy(y_np[fit])
    y_held_t = torch.from_numpy(y_np[held])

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
        loss = F.mse_loss(net(x_fit), y_fit_t)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))
        steps_run = step
        net.eval()
        with torch.no_grad():
            val = float(F.mse_loss(net(x_held), y_held_t).item())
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
    onnx_path = out_path / f"score_net_seed{int(seed)}.onnx"
    torch.onnx.export(net, (torch.zeros(2, N_FEATURES),), str(onnx_path), input_names=["camera"],
                      output_names=["score"], dynamic_axes={"camera": {0: "batch"}, "score": {0: "batch"}},
                      opset_version=17, dynamo=False)
    return {"onnx": str(onnx_path), "parameters": parameters, "first_loss": losses[0], "final_loss": losses[-1],
            "best_step": int(best_step), "steps_run": int(steps_run), "val_loss": float(best_loss),
            "fit_rows": int(fit.size), "held_rows": int(held.size), "threads": int(torch.get_num_threads()),
            "torch_version": str(torch.__version__)}
