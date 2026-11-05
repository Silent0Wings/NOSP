"""
Idea 48: idea 09's recipe with a weight per training view.

Everything but the weight is tools/training/train_recursive_predictor.py: its features, tensors, model,
seed handling, full-batch Adam, learning rate, levels and exporter, and its loss

    L = CE(axis) + MSE(t) + BCE(is_leaf)

with each view's nodes counted w times in the terms' sums and in the counts that divide them. That
script is restated here, not imported: its run_seed seeds numpy outside a function the rule-9 scan
allows, and an imported tools module's hit breaks this flow's integrity unless it is in the baseline,
which is outside this folder. At w = 1 for every view this is that script's training to the bit, which
test_curriculum_tools.py checks by comparing the graphs the two write, so the copy cannot drift unseen.
The trainer is given only the batches it may read: no held-out view is passed in.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Mapping, Sequence, Tuple

import numpy as np

_shared = Path(__file__).resolve().parents[2] / "_shared"
if str(_shared) not in sys.path:
    sys.path.insert(0, str(_shared))

import flow_common  # type: ignore # noqa: E402,F401  (puts tools/training on sys.path)
from nosp_hier_features import build_dataset_samples  # type: ignore # noqa: E402
from nosp_train.models_recursive import (DEFAULT_LEVELS, DEFAULT_MAX_NODES, RecursiveNodeModel,  # type: ignore # noqa: E402
                                         batched_recursive_forward, export_onnx)

LEARNING_RATE = 1e-3  # train_recursive_predictor's default


def load_batches(hier: Path, mesh: Path, view_ids: Sequence[int]) -> Dict[int, Dict]:
    """{view: the recipe's tensor batch}, for `view_ids` only."""
    import torch

    views = [int(v) for v in view_ids]
    return {view: {"features": torch.as_tensor(sample.features, dtype=torch.float32),
                   "camera": torch.as_tensor(sample.camera, dtype=torch.float32),
                   "parent_index": torch.as_tensor(sample.parent_index, dtype=torch.int64),
                   "axis": torch.as_tensor(sample.axis, dtype=torch.int64),
                   "t": torch.as_tensor(sample.t, dtype=torch.float32),
                   "is_leaf": torch.as_tensor(sample.is_leaf, dtype=torch.float32),
                   "internal": torch.as_tensor(sample.axis >= 0, dtype=torch.bool)}
            for view, sample in zip(views, build_dataset_samples(hier, mesh, views))}


def check_weights(view_weights: Mapping[int, float]) -> None:
    values = np.array(list(view_weights.values()), np.float64)
    if not values.size or not np.all(np.isfinite(values)) or (values < 0.0).any() or not (values > 0.0).any():
        raise ValueError("view weights must be finite, not negative, and not all zero")


def weighted_loss(model, batches: Mapping[int, Dict], view_weights: Mapping[int, float], levels: int = DEFAULT_LEVELS):
    """The recipe's compute_loss with each view's nodes counted `view_weights[view]` times: (total, parts).
    Sorted views, as the recipe's split gives them, so sums add in its order."""
    import torch
    import torch.nn.functional as F

    zero = torch.zeros((), dtype=torch.float32)
    ce_sum, mse_sum, bce_sum = zero, zero, zero
    internal_weight = node_weight = 0.0
    for view in sorted(view_weights):
        batch, weight = batches[view], float(view_weights[view])
        axis_logits, t_offset, is_leaf, _hidden = batched_recursive_forward(model, batch["features"], batch["camera"],
                                                                            batch["parent_index"], levels=levels)
        mask = batch["internal"]
        count = int(mask.sum().item())
        if count > 0:
            ce_sum = ce_sum + weight * F.cross_entropy(axis_logits[mask], batch["axis"][mask], reduction="sum")
            mse_sum = mse_sum + weight * F.mse_loss(t_offset[mask], batch["t"][mask].reshape(-1, 1), reduction="sum")
            internal_weight += weight * count
        bce_sum = bce_sum + weight * F.binary_cross_entropy(is_leaf.reshape(-1), batch["is_leaf"].reshape(-1), reduction="sum")
        node_weight += weight * int(batch["is_leaf"].numel())
    axis_ce = ce_sum / internal_weight if internal_weight else zero
    t_mse = mse_sum / internal_weight if internal_weight else zero
    leaf_bce = bce_sum / node_weight if node_weight else zero
    total = axis_ce + t_mse + leaf_bce
    return total, {"axis_ce": float(axis_ce.detach().item()), "t_mse": float(t_mse.detach().item()),
                   "leaf_bce": float(leaf_bce.detach().item()), "total": float(total.detach().item())}


def train(batches: Mapping[int, Dict], view_weights: Mapping[int, float], *, seed: int, epochs: int, out_path: Path) -> Tuple[object, Dict[str, float]]:
    """recipe.run_seed with the weighted loss, then its exporter. Returns (model, info)."""
    import torch

    check_weights(view_weights)
    torch.manual_seed(int(seed))
    np.random.seed(int(seed) % (1 << 32))
    model = RecursiveNodeModel()
    optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
    model.train()
    first = last = float("nan")
    for epoch in range(int(epochs)):
        optimizer.zero_grad(set_to_none=True)
        total, parts = weighted_loss(model, batches, view_weights)
        total.backward()
        optimizer.step()
        last = parts["total"]
        if epoch == 0:
            first = last
    model.eval()
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    export_onnx(model, Path(out_path), levels=DEFAULT_LEVELS, max_nodes=DEFAULT_MAX_NODES)
    return model, {"first_loss": first, "final_loss": last, "views": len(view_weights)}


def heldout_axis_accuracy(model, batches: Mapping[int, Dict]) -> float:
    """The recipe's held-out metric, on a trained model: axis accuracy over internal nodes."""
    import torch

    correct = total = 0
    model.eval()
    with torch.no_grad():
        for view in sorted(batches):
            batch = batches[view]
            axis_logits, _, _, _ = batched_recursive_forward(model, batch["features"], batch["camera"], batch["parent_index"],
                                                             levels=DEFAULT_LEVELS)
            mask = batch["internal"]
            correct += int((axis_logits[mask].argmax(dim=1) == batch["axis"][mask]).sum().item())
            total += int(mask.sum().item())
    return correct / total if total else 0.0
