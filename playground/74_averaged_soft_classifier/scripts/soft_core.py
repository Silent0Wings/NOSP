"""
Idea 74: the arithmetic and the model of the averaged soft classifier. Pure functions first (numpy), then the
torch parts, which import torch only when called so the pure ones are testable on their own.

    averaged costs   mean of the jitter grids, masked where the dataset or the tool rejected the cell
    soft target      r = log(c_bar / min c_bar), p proportional to exp(-r / tau), finite cells only
    view weight      sah / mean_train(sah)
    residual head    logits = log p_constant + f(x); with f = 0 the model is the constant prior
    masked loss/pick cross-entropy over the finite cells of the view; a masked cell is never picked

Idea 51's `_export` and `parameter_count` are imported by the flow and passed in; nothing of idea 51 is copied.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Optional, Sequence, Tuple

import numpy as np

PRIOR_FLOOR = 1e-6
NEG = -1e9


# -- pure numpy -----------------------------------------------------------------------------

def finite_cells(cost: np.ndarray) -> np.ndarray:
    """(views, cells) bool: a measured, positive cost."""
    cost = np.asarray(cost, np.float64)
    return np.isfinite(cost) & (cost > 0.0)


def averaged_costs(matrices: Sequence[np.ndarray], dataset_cost: np.ndarray) -> np.ndarray:
    """Mean over the jitter grids. A cell is NaN (masked) when the dataset marked it rejected (+inf), or the tool
    rejected it, or any grid has no finite positive cost for it. The dataset's own rejection stays masked."""
    if not len(matrices):
        raise ValueError("no jitter grid")
    stack = np.stack([np.asarray(m, np.float64) for m in matrices])
    if stack.shape[1:] != np.asarray(dataset_cost).shape:
        raise ValueError(f"grids are {stack.shape[1:]}, the dataset cost is {np.asarray(dataset_cost).shape}")
    ok = finite_cells(stack).all(axis=0) & finite_cells(dataset_cost)
    mean = stack.mean(axis=0)
    return np.where(ok, mean, np.nan)


def soft_target(cost: np.ndarray, tau: float) -> Tuple[np.ndarray, np.ndarray]:
    """(p, mask). r = log(c / min c) over the finite cells of a view, p = exp(-r / tau) normalised over those cells.
    Masked cells get exactly 0. Every row sums to 1. A view with no finite cell raises."""
    if not tau > 0.0:
        raise ValueError(f"tau must be positive, got {tau}")
    cost = np.asarray(cost, np.float64)
    mask = finite_cells(cost)
    if not mask.any(axis=1).all():
        raise ValueError(f"views with no finite cell: {np.flatnonzero(~mask.any(axis=1))[:8].tolist()}")
    cheapest = np.min(np.where(mask, cost, np.inf), axis=1, keepdims=True)
    r = np.where(mask, np.log(np.where(mask, cost, 1.0) / cheapest), 0.0)
    logit = np.where(mask, -r / tau, -np.inf)
    logit = logit - logit.max(axis=1, keepdims=True)
    p = np.where(mask, np.exp(logit), 0.0)
    return p / p.sum(axis=1, keepdims=True), mask


def hard_target(cost: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """One-hot on each view's cheapest finite cell (ties to the first), and the finite mask."""
    cost = np.asarray(cost, np.float64)
    mask = finite_cells(cost)
    if not mask.any(axis=1).all():
        raise ValueError(f"views with no finite cell: {np.flatnonzero(~mask.any(axis=1))[:8].tolist()}")
    win = np.argmin(np.where(mask, cost, np.inf), axis=1)
    p = np.zeros(cost.shape, np.float64)
    p[np.arange(len(cost)), win] = 1.0
    return p, mask


def view_weights(sah: np.ndarray, train_sah: np.ndarray) -> np.ndarray:
    """sah / mean of the training sah: costlier views count more, the training mean is 1."""
    train_sah = np.asarray(train_sah, np.float64)
    if not len(train_sah) or train_sah.mean() <= 0.0:
        raise ValueError("no training sah to normalise by")
    return np.asarray(sah, np.float64) / float(train_sah.mean())


def constant_prior(target: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """log p_constant: the weighted mean soft target, floored then renormalised, as logs. Fitted on the rows given."""
    w = np.asarray(weights, np.float64)
    p = (np.asarray(target, np.float64) * w[:, None]).sum(axis=0) / w.sum()
    p = np.maximum(p, PRIOR_FLOOR)
    return np.log(p / p.sum())


def head_logits(log_prior: np.ndarray, f_out: np.ndarray) -> np.ndarray:
    """The prior-residual head: log p_constant + f(x)."""
    return np.asarray(log_prior, np.float64)[None, :] + np.asarray(f_out, np.float64)


def softmax(logits: np.ndarray) -> np.ndarray:
    z = np.asarray(logits, np.float64)
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def masked_soft_ce_np(logits: np.ndarray, target: np.ndarray, mask: np.ndarray, weights: np.ndarray) -> float:
    """sum_v w_v * (-sum_c p_vc log softmax_masked(logits)_vc) / sum_v w_v. The softmax runs over the finite cells."""
    z = np.where(mask, np.asarray(logits, np.float64), -np.inf)
    z = z - z.max(axis=1, keepdims=True)
    logp = z - np.log(np.exp(z).sum(axis=1, keepdims=True))
    per_view = -(np.where(mask, target, 0.0) * np.where(mask, logp, 0.0)).sum(axis=1)
    w = np.asarray(weights, np.float64)
    return float((w * per_view).sum() / w.sum())


def pick(logits: np.ndarray, usable: np.ndarray) -> np.ndarray:
    """argmax over the usable cells only. `usable` is (cells,) or (views, cells) bool; a masked cell is never picked.
    Ties go to the lowest cell."""
    logits = np.asarray(logits, np.float64)
    usable = np.asarray(usable, bool)
    if usable.ndim == 1:
        usable = np.broadcast_to(usable, logits.shape)
    if not usable.any(axis=1).all():
        raise ValueError("a view has no usable cell")
    return np.argmax(np.where(usable, logits, -np.inf), axis=1).astype(np.int64)


def scored_cost(cost: np.ndarray, sah: np.ndarray, rows: np.ndarray, picks: np.ndarray) -> np.ndarray:
    """Per-row cost of a pick; the default SAH cost where the pick is rejected (non-finite)."""
    rows = np.asarray(rows, np.int64)
    got = np.asarray(cost, np.float64)[rows, np.asarray(picks, np.int64)]
    return np.where(np.isfinite(got), got, np.asarray(sah, np.float64)[rows])


def assert_no_cap(cap_rows: np.ndarray, **named_rows: np.ndarray) -> None:
    """Refuse when any cap view is in a row set that fits or tunes."""
    cap = set(int(v) for v in np.asarray(cap_rows).ravel())
    for name, rows in named_rows.items():
        bad = cap & set(int(v) for v in np.asarray(rows).ravel())
        if bad:
            raise ValueError(f"{len(bad)} cap views are in {name}, e.g. {sorted(bad)[:8]}: no cap view may fit or tune")


def choose_tau(taus: Sequence[float], evaluate: Callable[[float], float]) -> Tuple[float, Mapping[float, float]]:
    """The tau with the lowest inner-cap pooled cost; ties to the smallest tau. `evaluate(tau)` is pooled cost."""
    scores = {float(t): float(evaluate(float(t))) for t in sorted(taus)}
    best = min(scores, key=lambda t: (scores[t], t))
    return best, scores


def usable_cells(cost: np.ndarray, rows: np.ndarray) -> np.ndarray:
    """(cells,) cells with a measured cost on at least one of the given (training) rows."""
    return finite_cells(np.asarray(cost)[np.asarray(rows, np.int64)]).any(axis=0)


def rot6d_from_records(records: np.ndarray) -> np.ndarray:
    """(n, 6) the first two columns of each pose's rotation matrix (as dataset_preprocessor.quat_to_rot6d)."""
    from dataset_preprocessor import canonicalize_quaternions, quat_to_rot6d  # type: ignore

    pose = records["pose"]
    quats = np.stack([pose["rotW"], pose["rotX"], pose["rotY"], pose["rotZ"]], axis=1)
    return quat_to_rot6d(canonicalize_quaternions(quats))


def encode_features(key_direction: np.ndarray, key_log_radius: np.ndarray, rot6d: np.ndarray) -> np.ndarray:
    """[unit direction from the rig target (3), log radius (1), rot6d (6)] = the layout of
    encode_pose_direction_logdist_rot6d, with the rig target as the centre."""
    d = np.asarray(key_direction, np.float64)
    out = np.concatenate([d, np.asarray(key_log_radius, np.float64).reshape(-1, 1), np.asarray(rot6d, np.float64)], axis=1)
    return out.astype(np.float32)


# -- torch ----------------------------------------------------------------------------------

def split_rng(seed: int) -> np.random.Generator:
    """Minibatch order only, as idea 51's trainer (default_rng(seed)). It picks which measured views a step holds,
    never a cost or a prediction."""
    return np.random.default_rng(seed)


def make_head(feature_dim: int, hidden: int, cells: int, log_prior: np.ndarray):
    """f(x) is idea 56's DirectClassifier body (two hidden layers of `hidden`, ReLU). The model outputs
    log_prior + f(x). The last layer starts at zero so that the untrained model is the constant prior."""
    import torch
    from torch import nn

    class ResidualHead(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.body = nn.Sequential(nn.Linear(feature_dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                                      nn.Linear(hidden, cells))
            nn.init.zeros_(self.body[-1].weight)
            nn.init.zeros_(self.body[-1].bias)
            self.register_buffer("log_prior", torch.from_numpy(np.asarray(log_prior, np.float32)))

        def forward(self, x):  # type: ignore[no-untyped-def]
            return self.log_prior[None, :] + self.body(x)

    return ResidualHead()


def masked_soft_ce(logits, target, mask, weights):  # type: ignore[no-untyped-def]
    """Torch twin of masked_soft_ce_np."""
    import torch
    from torch.nn import functional as F

    z = logits.masked_fill(~mask, NEG)
    logp = F.log_softmax(z, dim=1)
    per_view = -(target * logp.masked_fill(~mask, 0.0)).sum(dim=1)
    return (weights * per_view).sum() / weights.sum()


def train_head(features: np.ndarray, target: np.ndarray, mask: np.ndarray, weights: np.ndarray, *, seed: int,
               steps: int, hidden: int, learning_rate: float, batch_views: int, weight_decay: float,
               prior: bool, out_dir: Any, dataset: Any, export: Callable[..., Any],
               pose_input: str) -> Mapping[str, Any]:
    """Adam for `steps` minibatch steps on rows of (features, target). `prior=False` starts from a zero prior
    (a plain classifier head). Seeds as idea 51: torch.manual_seed(seed), default_rng(seed) for the batch order.
    `export` is idea 51's `_export`. Returns the onnx path, the first and last loss and the log prior."""
    import torch
    from pathlib import Path

    torch.manual_seed(seed)
    gen = split_rng(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cells = target.shape[1]
    log_prior = constant_prior(target, weights) if prior else np.zeros(cells)
    model = make_head(features.shape[1], hidden, cells, log_prior)
    x = torch.from_numpy(np.asarray(features, np.float32))
    y = torch.from_numpy(np.asarray(target, np.float32))
    m = torch.from_numpy(np.asarray(mask, bool))
    w = torch.from_numpy(np.asarray(weights, np.float32))
    rows = len(x)
    optimizer = torch.optim.Adam(model.parameters(), lr=float(learning_rate), weight_decay=float(weight_decay))
    model.train()
    order = gen.permutation(rows)
    cursor = 0
    first = last = float("nan")
    window = []
    for step in range(int(steps)):
        if cursor + batch_views > rows:
            order = gen.permutation(rows)
            cursor = 0
        idx = torch.from_numpy(order[cursor:cursor + batch_views])
        cursor += batch_views
        loss = masked_soft_ce(model(x[idx]), y[idx], m[idx], w[idx])
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        value = float(loss.item())
        if step == 0:
            first = value
        window.append(value)
        if len(window) > 200:
            window.pop(0)
        last = float(np.mean(window))
    model.eval()
    path = export(model, (torch.zeros(2, features.shape[1]),), (pose_input,), out_dir, dataset)
    return {"onnx": str(path), "first_loss": first, "final_loss": last, "log_prior": log_prior, "model": model,
            "parameters": int(sum(int(p.numel()) for p in model.parameters()))}


def torch_logits(model: Any, features: np.ndarray) -> np.ndarray:
    """The in-memory model's logits (used while tuning, before anything is exported)."""
    import torch

    with torch.no_grad():
        return model(torch.from_numpy(np.asarray(features, np.float32))).numpy().astype(np.float64)


def predict_logits(onnx_path: Any, features: np.ndarray, output: str, pose_input: str) -> np.ndarray:
    """The exported graph's logits for every row, on one thread (the graph is what nosp_pred_eval's picks come from)."""
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])
    return session.run([output], {pose_input: np.asarray(features, np.float32)})[0].astype(np.float64)
