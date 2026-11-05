"""
Idea 46: train one arm of the selector and export the graph the flow scores.

Both arms start from the same initial weights and see the same minibatch order for a seed, so the
loss is the only difference between them. They train for a fixed number of epochs and read no
held-out view: nothing is selected on the folds the gate scores.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Mapping

import numpy as np

import selector_core as C

ARMS = ("ce", "regret")


def train_arm(arm: str, encoded: np.ndarray, table: C.CostTable, train_rows: np.ndarray, *, seed: int, epochs: int,
              cfg: Mapping[str, Any], out_dir: Path, sidecar: Path) -> Dict[str, Any]:
    """Fit `arm` on `train_rows`, write <out_dir>/selector.onnx bound to `sidecar`."""
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    torch = C.torch
    if arm not in ARMS:
        raise ValueError(f"unknown arm {arm!r}; expected one of {ARMS}")
    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    x = torch.from_numpy(encoded[train_rows])
    costs = torch.from_numpy(table.costs[train_rows])
    winner = torch.from_numpy(table.winner[train_rows])
    log_radius = encoded[train_rows, C.POSE_DIM - 1]
    model = C.StructureSelector(float(log_radius.mean()), float(log_radius.std()), hidden=int(cfg["model"]["hidden"]),
                                entrants=len(table.entrants))
    opt = torch.optim.Adam(model.parameters(), lr=float(cfg["train"]["learning_rate"]))
    batch = int(cfg["train"]["batch"])

    first = last = float("nan")
    for epoch in range(int(epochs)):
        order = torch.from_numpy(gen.permutation(len(train_rows)))
        total = 0.0
        for b in range(0, len(order), batch):
            idx = order[b:b + batch]
            logits = model(x[idx])
            loss = C.regret_loss(logits, costs[idx]) if arm == "regret" else C.ce_loss(logits, winner[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        last = total / len(order)
        first = last if epoch == 0 else first

    model.eval()
    ckpt = out_dir / "selector.pt"
    torch.save(model.state_dict(), ckpt)
    onnx_path = out_dir / "selector.onnx"
    torch.onnx.export(model, torch.zeros(1, C.POSE_DIM), str(onnx_path), input_names=[C.INPUT_NAME],
                      output_names=[C.OUTPUT_NAME], dynamic_axes={C.INPUT_NAME: {0: "batch"}, C.OUTPUT_NAME: {0: "batch"}},
                      opset_version=14, dynamo=False)
    stamp_onnx(onnx_path, provenance_for_dataset(sidecar, ckpt))
    info = {"arm": arm, "seed": seed, "onnx": str(onnx_path), "train_views": int(len(train_rows)), "epochs": int(epochs),
            "first_train_loss": first, "final_train_loss": last, "entrants": list(table.entrants)}
    (out_dir / "selector_info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info
