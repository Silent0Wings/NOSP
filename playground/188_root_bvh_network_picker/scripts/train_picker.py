"""
Idea 188: the picker models.

The MLP is a network. It trains on CUDA only, through playground/_shared/gpu_train.py; the caller refuses any other
device. The linear model and the boosted trees are not networks and fit on the CPU. Selection uses the inner cap
only: the rows passed as `inner_rows` are used for early stopping and for choosing the config, never for fitting.
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import picker_core as PC


def train_mlp_models(gt: Any, X: np.ndarray, Y: np.ndarray, fit_rows: Sequence[int], inner_rows: Sequence[int], *,
                     seeds: Sequence[int], hidden: Sequence[int], learning_rate: float, max_steps: int,
                     patience: int, device: Dict[str, Any]) -> Dict[str, Any]:
    """S MLPs at once through gpu_train.train_stacked_mlps (mse on cost / SAH). device is a resolve_device() record
    that must be CUDA; gpu_train also refuses CPU unless the env allows it, which the caller already blocks."""
    if device.get("device") != "cuda" or device.get("cpu_fallback"):
        raise RuntimeError("MLP training needs CUDA without fallback")
    fit = np.asarray(fit_rows, np.int64)
    inner = np.asarray(inner_rows, np.int64)
    s = len(seeds)
    t0 = time.time()
    out = gt.train_stacked_mlps(X, Y, np.tile(fit, (s, 1)), np.tile(inner, (s, 1)), seeds=list(seeds),
                                hidden=list(hidden), learning_rate=float(learning_rate), max_steps=int(max_steps),
                                patience=int(patience), loss="mse", device=device)
    seconds = time.time() - t0
    models = []
    for m in out["models"]:
        sd = {k: v.detach().cpu().numpy() for k, v in m["state_dict"].items()}
        models.append({"seed": int(m["seed"]), "layers": PC.layers_from_state(sd),
                       "best_step": int(m["best_step"]), "steps_run": int(m["steps_run"]),
                       "reached_max_steps": bool(int(m["steps_run"]) >= int(max_steps)),
                       "val_loss": float(m["val_loss"])})
    return {"models": models, "seconds": float(seconds), "device": out["device"],
            "device_name": out["device_name"], "torch_build": out["torch_build"], "precision": out["precision"]}


def train_linear(X: np.ndarray, Y: np.ndarray, fit_rows: Sequence[int], ridge: float = 1e-3) -> List[Tuple[np.ndarray, np.ndarray]]:
    """Ridge regression on the features (CPU, closed form). One layer, so the native forward is a single product."""
    fit = np.asarray(fit_rows, np.int64)
    x = np.asarray(X[fit], np.float64)
    y = np.asarray(Y[fit], np.float64)
    x1 = np.hstack([x, np.ones((len(x), 1))])
    a = x1.T @ x1 + float(ridge) * np.eye(x1.shape[1])
    beta = np.linalg.solve(a, x1.T @ y)
    return [(beta[:-1].T.astype(np.float32), beta[-1].astype(np.float32))]


def train_boosted(X: np.ndarray, Y: np.ndarray, fit_rows: Sequence[int], max_iter: int = 100) -> Optional[List[Any]]:
    """One gradient-boosted tree per kept plane (CPU). None when scikit-learn is not installed; the arm is then not run."""
    try:
        from sklearn.ensemble import HistGradientBoostingRegressor
    except ImportError:
        return None
    fit = np.asarray(fit_rows, np.int64)
    x = np.asarray(X[fit], np.float64)
    models = []
    for k in range(Y.shape[1]):
        m = HistGradientBoostingRegressor(max_iter=int(max_iter), random_state=0)
        m.fit(x, np.asarray(Y[fit, k], np.float64))
        models.append(m)
    return models


def predict_boosted(models: Sequence[Any], X: np.ndarray) -> np.ndarray:
    x = np.asarray(X, np.float64)
    return np.column_stack([m.predict(x) for m in models]).astype(np.float32)
