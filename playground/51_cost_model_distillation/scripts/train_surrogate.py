"""
Idea 51: train the cost surrogate and the control classifier on measured candidate costs.

    CostSurrogate     encoded pose + candidate id -> log(cost / the view's cheapest cost)
    DirectClassifier  encoded pose -> one logit per candidate, cross-entropy on the measured winner

Both have two hidden layers, and the config gives them the closest parameter counts it can. For a
seed they see the same views in the same order, and they read no view but the training views.
A cell with no measured cost (+inf: a rejected split) is left out of the surrogate's loss and cannot
win for the classifier. The surrogate ranks only the cells measured on some training view, as its loss
never saw the others. A cell measured in training can still be rejected on a held-out view:
nosp_pred_eval scores that choice as the SAH fallback it is, and flags it degenerate.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Tuple

import numpy as np

import rank_candidates as R

try:
    import torch
    from torch import Tensor, nn
    from torch.nn import functional as F
except ImportError:  # the flow's train stage turns this into Incomplete
    torch = None

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "surrogate.json"


def load_config(path: Path = CONFIG) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def log_relative_costs(costs: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """(targets, mask), both (views, candidates). A cell is masked out unless it has a measured cost."""
    costs = np.asarray(costs, np.float64)
    mask = np.isfinite(costs) & (costs > 0.0)
    cheapest = np.min(np.where(mask, costs, np.inf), axis=1, keepdims=True)
    targets = np.zeros(costs.shape, np.float32)
    targets[mask] = np.log(np.where(mask, costs, 1.0) / cheapest)[mask]
    return targets, mask


def winners(costs: np.ndarray) -> np.ndarray:
    """(views,) each view's measured cheapest candidate. A view with no measured cell refuses the run."""
    costs = np.asarray(costs, np.float64)
    finite = np.isfinite(costs)
    if not finite.any(axis=1).all():
        raise ValueError(f"views with no measured candidate: {np.flatnonzero(~finite.any(axis=1))[:8].tolist()}")
    return np.argmin(np.where(finite, costs, np.inf), axis=1)


def measured_cells(costs: np.ndarray) -> np.ndarray:
    """The cells with a measured cost on at least one of the given views. The rest never reach the
    surrogate's loss, so its ranking of them is its initial weights and means nothing."""
    return np.flatnonzero(np.isfinite(np.asarray(costs, np.float64)).any(axis=0))


def best_constant(costs: np.ndarray, sah: np.ndarray) -> int:
    """The repository's best constant cell (HeadroomAudit): the lowest mean cost / SAH among the cells
    finite on every view it is given. Here those are the training views."""
    costs = np.asarray(costs, np.float64)
    usable = np.flatnonzero(np.isfinite(costs).all(axis=0))
    if not len(usable):
        raise ValueError("no candidate is finite on every training view")
    ratios = costs[:, usable] / np.asarray(sah, np.float64)[:, None]
    return int(usable[int(np.argmin(ratios.mean(axis=0)))])


if torch is not None:
    class CostSurrogate(nn.Module):
        def __init__(self, pose_dim: int, hidden: int, embed: int, candidates: int = R.CANDIDATE_COUNT):
            super().__init__()
            self.candidate = nn.Embedding(candidates, embed)
            self.body = nn.Sequential(nn.Linear(pose_dim + embed, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                                      nn.Linear(hidden, 1))

        def forward(self, pose_enc: Tensor, candidate_id: Tensor) -> Tensor:  # log relative cost
            return self.body(torch.cat([pose_enc, self.candidate(candidate_id)], dim=1)).squeeze(1)


    class DirectClassifier(nn.Module):
        def __init__(self, pose_dim: int, hidden: int, candidates: int = R.CANDIDATE_COUNT):
            super().__init__()
            self.body = nn.Sequential(nn.Linear(pose_dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                                      nn.Linear(hidden, candidates))

        def forward(self, pose_enc: Tensor) -> Tensor:
            return self.body(pose_enc)


def parameter_count(model) -> int:
    return sum(int(p.numel()) for p in model.parameters())


def _fit(model, batch_loss: Callable[[np.ndarray], Any], rows: int, order_of_epoch: Callable[[], np.ndarray], *,
         epochs: int, cfg: Mapping[str, Any]) -> Tuple[float, float]:
    """Adam over minibatches of views. batch_loss takes positions into the training rows. Returns the
    first and the last epoch's mean loss."""
    optimizer = torch.optim.Adam(model.parameters(), lr=float(cfg["train"]["learning_rate"]))
    batch = int(cfg["train"]["batch_views"])
    first = last = float("nan")
    model.train()
    for epoch in range(int(epochs)):
        order = order_of_epoch()
        total = 0.0
        for start in range(0, rows, batch):
            positions = order[start:start + batch]
            loss = batch_loss(positions)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += float(loss.item()) * len(positions)
        last = total / rows
        first = last if epoch == 0 else first
    model.eval()
    return first, last


def _export(model, args: Tuple, names: Tuple[str, ...], out_dir: Path, dataset: Path) -> Path:
    from onnx_provenance import provenance_for_dataset, stamp_onnx

    ckpt = out_dir / "model.pt"
    torch.save(model.state_dict(), ckpt)
    path = out_dir / "model.onnx"
    axes = {name: {0: "batch"} for name in (*names, R.OUTPUT)}
    torch.onnx.export(model, args, str(path), input_names=list(names), output_names=[R.OUTPUT], dynamic_axes=axes,
                      opset_version=14, dynamo=False)
    stamp_onnx(path, provenance_for_dataset(dataset, ckpt))
    return path


def train_surrogate(encoded: np.ndarray, costs: np.ndarray, train_rows: np.ndarray, *, seed: int, epochs: int,
                    cfg: Mapping[str, Any], out_dir: Path, dataset: Path) -> Dict[str, Any]:
    """Least squares on log relative cost, over the measured cells of the training views."""
    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only
    out_dir.mkdir(parents=True, exist_ok=True)
    targets, mask = log_relative_costs(costs[train_rows])
    x = torch.from_numpy(np.asarray(encoded[train_rows], np.float32))
    y, m = torch.from_numpy(targets), torch.from_numpy(mask)
    cells = costs.shape[1]
    ids = torch.arange(cells, dtype=torch.int64)
    model = CostSurrogate(x.shape[1], int(cfg["surrogate"]["hidden"]), int(cfg["surrogate"]["embed"]), cells)

    def batch_loss(positions: np.ndarray):
        idx = torch.from_numpy(positions)
        predicted = model(x[idx].repeat_interleave(cells, dim=0), ids.repeat(len(positions)))
        keep = m[idx].reshape(-1)
        return F.mse_loss(predicted[keep], y[idx].reshape(-1)[keep])

    first, last = _fit(model, batch_loss, len(train_rows), lambda: gen.permutation(len(train_rows)), epochs=epochs, cfg=cfg)
    path = _export(model, (torch.zeros(2, x.shape[1]), torch.zeros(2, dtype=torch.int64)), (R.POSE_INPUT, R.CANDIDATE_INPUT),
                   out_dir, dataset)
    return {"onnx": str(path), "parameters": parameter_count(model), "first_loss": first, "final_loss": last}


def train_classifier(encoded: np.ndarray, costs: np.ndarray, train_rows: np.ndarray, *, seed: int, epochs: int,
                     cfg: Mapping[str, Any], out_dir: Path, dataset: Path) -> Dict[str, Any]:
    """The control: cross-entropy on each training view's measured winner."""
    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only: the surrogate's, for the same seed
    out_dir.mkdir(parents=True, exist_ok=True)
    x = torch.from_numpy(np.asarray(encoded[train_rows], np.float32))
    winner = torch.from_numpy(winners(costs[train_rows]))
    model = DirectClassifier(x.shape[1], int(cfg["classifier"]["hidden"]), costs.shape[1])

    def batch_loss(positions: np.ndarray):
        idx = torch.from_numpy(positions)
        return F.cross_entropy(model(x[idx]), winner[idx])

    first, last = _fit(model, batch_loss, len(train_rows), lambda: gen.permutation(len(train_rows)), epochs=epochs, cfg=cfg)
    path = _export(model, (torch.zeros(2, x.shape[1]),), (R.POSE_INPUT,), out_dir, dataset)
    return {"onnx": str(path), "parameters": parameter_count(model), "first_loss": first, "final_loss": last}
