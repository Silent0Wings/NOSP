"""
Idea 55: the predictor behind a held-out view's front.

A policy has to know a view's front before tracing it. This network maps a pose to every entrant's log
composite, on idea 46's selector body, and the deployed graph supplies a front's trace axis. Its output
only ever chooses: the charge is what the sidecar measured for the choice (pareto_policy.py).

It trains for a fixed number of epochs on the training views and reads no held-out view.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping

import numpy as np

import selector_core as C

if C.torch is not None:

    class TraceCostModel(C.nn.Module):
        """Encoded pose -> log composite per entrant. It wraps idea 46's body, whose output is standardized
        here, so the exported graph takes a plain encoded pose and returns log composites."""

        def __init__(self, log_radius_mean: float, log_radius_std: float, log_cost_mean: np.ndarray, log_cost_std: np.ndarray, *, hidden: int):
            super().__init__()
            torch = C.torch
            self.body = C.StructureSelector(log_radius_mean, log_radius_std, hidden=hidden, entrants=len(log_cost_mean))
            self.register_buffer("log_cost_mean", torch.as_tensor(log_cost_mean, dtype=torch.float32))
            self.register_buffer("log_cost_std", torch.as_tensor(log_cost_std, dtype=torch.float32))

        def forward(self, pose):
            return self.log_cost_mean + self.log_cost_std * self.body(pose)


def train_model(encoded: np.ndarray, costs: np.ndarray, train_rows: np.ndarray, *, seed: int, epochs: int, cfg: Mapping[str, Any],
                out_dir: Path, sidecar: Path) -> Dict[str, Any]:
    """Fit on `train_rows`, write <out_dir>/trace_model.onnx bound to `sidecar`. `costs` holds measured
    composites, positive and finite on every training row."""
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch = C.torch
    fit = costs[train_rows]
    if not (np.isfinite(fit).all() and (fit > 0.0).all()):
        raise ValueError("a training row has no measured cost for some entrant")
    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    log_cost = np.log(fit)
    mean, std = log_cost.mean(axis=0), log_cost.std(axis=0)
    std = np.where(std > 0.0, std, 1.0)  # an entrant with no spread needs no scale
    x = torch.from_numpy(encoded[train_rows])
    y = torch.from_numpy(((log_cost - mean) / std).astype(np.float32))
    log_radius = encoded[train_rows, C.POSE_DIM - 1]
    model = TraceCostModel(float(log_radius.mean()), float(log_radius.std()), mean, std, hidden=int(cfg["model"]["hidden"]))
    opt = torch.optim.Adam(model.parameters(), lr=float(cfg["train"]["learning_rate"]))
    batch = int(cfg["train"]["batch"])

    first = last = float("nan")
    for epoch in range(int(epochs)):
        order = torch.from_numpy(gen.permutation(len(train_rows)))
        total = 0.0
        for b in range(0, len(order), batch):
            idx = order[b:b + batch]
            loss = ((model.body(x[idx]) - y[idx]) ** 2).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        last = total / len(order)
        first = last if epoch == 0 else first

    model.eval()
    ckpt = out_dir / "trace_model.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "trace_model.onnx"
    # idea 46's tensor names, so that its OnnxSelector runs this graph. The output holds log composites.
    torch.onnx.export(model, torch.zeros(1, C.POSE_DIM), str(onnx_path), input_names=[C.INPUT_NAME], output_names=[C.OUTPUT_NAME],
                      dynamic_axes={C.INPUT_NAME: {0: "batch"}, C.OUTPUT_NAME: {0: "batch"}}, opset_version=14, dynamo=False)
    stamp_onnx(onnx_path, provenance_for_dataset(sidecar, ckpt))
    info = {"seed": seed, "onnx": str(onnx_path), "train_views": int(len(train_rows)), "epochs": int(epochs),
            "first_train_loss": first, "final_train_loss": last}
    (out_dir / "model_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info
