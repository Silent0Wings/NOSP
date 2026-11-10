"""Group-visibility network for idea 79 (view-culled imposter buckets).

Trains a small residual MLP that predicts, for one (entry, group) row, the probability that the group is
visible from the entry's ball. The model is exported to ONNX and read back with onnxruntime.

torch, torch.nn and onnxruntime are imported inside the functions only, so this module imports with numpy alone.
Seeds follow idea 51: torch.manual_seed(seed) for the weights, and np.random.default_rng(seed) for the minibatch
order, which picks which rows a step holds and never a label or a prediction.
"""

from pathlib import Path
from typing import Any, Dict

import numpy as np


def make_weights(visible: Any, false_removal_weight: float) -> np.ndarray:
    """float32 weights: `false_removal_weight` on visible rows (removing them is a false removal), 1 elsewhere."""
    flags = np.asarray(visible, dtype=bool)
    return np.where(flags, float(false_removal_weight), 1.0).astype(np.float32)


def train_visibility(features: np.ndarray, visible: np.ndarray, weights: np.ndarray, *, seed: int,
                     cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Weighted BCE on logits, Adam, `steps` minibatches of `batch` rows. Exports the sigmoid to
    `out_dir/visibility_seed{seed}.onnx` (input "features", output "visible_prob", batch dynamic).

    cfg keys: hidden, blocks, steps, batch, learning_rate, weight_decay, false_removal_weight.
    Returns {"onnx": str, "first_loss": float, "final_loss": float, "parameters": int}.
    """
    x_np = np.asarray(features, dtype=np.float32)
    y_np = np.asarray(visible, dtype=np.float32)
    w_np = np.asarray(weights, dtype=np.float32)
    if x_np.ndim != 2 or x_np.shape[0] == 0 or x_np.shape[1] == 0:
        raise ValueError("features must be a non-empty 2-D array")
    if len(y_np) != len(x_np) or len(w_np) != len(x_np):
        raise ValueError("features, visible and weights must have the same number of rows")

    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.manual_seed(int(seed))
    gen = np.random.default_rng(int(seed))
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    in_dim = int(x_np.shape[1])
    hidden = int(cfg["hidden"])
    blocks = int(cfg["blocks"])

    class ResidualBlock(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.body = nn.Sequential(nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(), nn.Linear(hidden, hidden))

        def forward(self, h):  # type: ignore[no-untyped-def]
            return h + self.body(h)

    class VisibilityNet(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.inp = nn.Linear(in_dim, hidden)
            self.blocks = nn.ModuleList([ResidualBlock() for _ in range(blocks)])
            self.head = nn.Sequential(nn.ReLU(), nn.Linear(hidden, 1))

        def forward(self, h):  # type: ignore[no-untyped-def]
            h = self.inp(h)
            for block in self.blocks:
                h = block(h)
            return self.head(h).squeeze(-1)

    class ExportWrapper(nn.Module):
        def __init__(self, net: nn.Module) -> None:
            super().__init__()
            self.net = net

        def forward(self, h):  # type: ignore[no-untyped-def]
            return torch.sigmoid(self.net(h))

    model = VisibilityNet()
    parameters = int(sum(int(p.numel()) for p in model.parameters()))
    x = torch.from_numpy(x_np)
    y = torch.from_numpy(y_np)
    w = torch.from_numpy(w_np)
    rows = int(x.shape[0])
    batch = min(int(cfg["batch"]), rows)
    steps = int(cfg["steps"])

    optimizer = torch.optim.Adam(model.parameters(), lr=float(cfg["learning_rate"]),
                                 weight_decay=float(cfg["weight_decay"]))
    model.train()
    order = gen.permutation(rows)
    cursor = 0
    losses = []
    for _ in range(steps):
        if cursor + batch > rows:
            order = gen.permutation(rows)
            cursor = 0
        idx = torch.from_numpy(order[cursor:cursor + batch].astype(np.int64))
        cursor += batch
        logits = model(x[idx])
        wb = w[idx]
        loss = F.binary_cross_entropy_with_logits(logits, y[idx], weight=wb, reduction="sum") / wb.sum()
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))

    first_loss = losses[0] if losses else float("nan")
    final_loss = float(np.mean(losses[-200:])) if losses else float("nan")

    model.eval()
    onnx_path = out_path / f"visibility_seed{int(seed)}.onnx"
    wrapper = ExportWrapper(model)
    wrapper.eval()
    torch.onnx.export(wrapper, (torch.zeros(2, in_dim),), str(onnx_path), input_names=["features"],
                      output_names=["visible_prob"],
                      dynamic_axes={"features": {0: "batch"}, "visible_prob": {0: "batch"}},
                      opset_version=17, dynamo=False)
    return {"onnx": str(onnx_path), "first_loss": first_loss, "final_loss": final_loss, "parameters": parameters}


def predict_visible(onnx_path: Any, features: np.ndarray, batch: int = 65536) -> np.ndarray:
    """float32 (N,) visibility probabilities from the exported graph, CPU provider, one thread, in input order."""
    import onnxruntime as ort

    x = np.asarray(features, dtype=np.float32)
    if x.shape[0] == 0:
        return np.zeros(0, dtype=np.float32)
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])
    parts = []
    step = int(batch)
    for start in range(0, x.shape[0], step):
        out = session.run(["visible_prob"], {"features": x[start:start + step]})[0]
        parts.append(np.asarray(out, dtype=np.float32).reshape(-1))
    return np.concatenate(parts).astype(np.float32)
