"""
Idea 201: the radial basis picker's fitting. Two functions, both named train_*:

  train_init_centres  k-means on the fit rows (numpy, fixed seed); centre directions, log radii, widths and cost
                      vectors start from the cluster statistics.
  train_rbf_models    centres, widths and cost vectors trained on CUDA by MSE on cost / SAH, with early stopping on
                      the inner rows. Refuses to run unless the device record is CUDA without fallback.

Idea 188's rules are kept: fit rows and inner rows come from the caller, the inner rows only pick the stopping point.
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path
from typing import Any, Dict, Sequence

import numpy as np

_IDEA188_SCRIPTS = Path(__file__).resolve().parents[2] / "188_root_bvh_network_picker" / "scripts"
if str(_IDEA188_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_IDEA188_SCRIPTS))
import picker_core as PC  # noqa: E402  (idea 188, read only)

import rbf_core as RB  # noqa: E402

KMEANS_ITERS = 30
EVAL_CHUNK = 8192


def train_init_centres(X: np.ndarray, Y: np.ndarray, K: int, seed: int) -> Dict[str, np.ndarray]:
    """k-means (4 features: unit direction, standardised log radius) on the fit rows, fixed seed. Per cluster: the mean
    direction (normalised), the mean log radius, the angle width (median member angle, floor 0.02 rad), the log-radius
    width (std of member log radii, floor 0.02) and the mean cost vector."""
    rng = np.random.default_rng(int(seed))
    X = np.asarray(X, np.float64)
    Y = np.asarray(Y, np.float64)
    n = len(X)
    if n == 0 or K <= 0:
        raise ValueError("k-means needs rows and K > 0")
    d = PC.unit_rows(X[:, :3])
    lg = X[:, 3]
    scale = lg.std() if lg.std() > 0 else 1.0
    feats = np.column_stack([d, (lg - lg.mean()) / scale])
    cent = feats[rng.choice(n, size=K, replace=n < K)].copy()
    assign = np.zeros(n, np.int64)
    for _ in range(KMEANS_ITERS):
        d2 = (feats ** 2).sum(1)[:, None] - 2.0 * feats @ cent.T + (cent ** 2).sum(1)[None, :]
        assign = np.argmin(d2, axis=1)
        counts = np.bincount(assign, minlength=K).astype(np.float64)
        for c in range(feats.shape[1]):
            sums = np.bincount(assign, weights=feats[:, c], minlength=K)
            ok = counts > 0
            cent[ok, c] = sums[ok] / counts[ok]
    dirs = np.zeros((K, 3))
    logr = np.zeros(K)
    wa = np.zeros(K)
    wr = np.zeros(K)
    cost = np.zeros((K, Y.shape[1]))
    gmean = Y.mean(axis=0)
    for k in range(K):
        m = assign == k
        if not m.any():
            dirs[k] = d[rng.integers(n)]
            logr[k] = lg.mean()
            wa[k] = 0.1
            wr[k] = max(lg.std(), 0.02)
            cost[k] = gmean
            continue
        mean = d[m].mean(axis=0)
        norm = np.linalg.norm(mean)
        dirs[k] = mean / norm if norm > 1e-12 else d[m][0]
        logr[k] = lg[m].mean()
        chord = np.linalg.norm(d[m] - dirs[k], axis=1)
        ang = 2.0 * np.arcsin(np.minimum(chord / 2.0, 1.0))
        wa[k] = max(float(np.median(ang)), 0.02)
        wr[k] = max(float(lg[m].std()), 0.02)
        cost[k] = Y[m].mean(axis=0)
    return {"dirs": dirs.astype(np.float32), "logr": logr.astype(np.float32), "wa": wa.astype(np.float32),
            "wr": wr.astype(np.float32), "cost": cost.astype(np.float32)}


def train_rbf_models(X: np.ndarray, Y: np.ndarray, fit_rows: Sequence[int], inner_rows: Sequence[int],
                     init: Dict[str, np.ndarray], *, seed: int, max_steps: int, patience: int, lr: float,
                     batch: int, device: Dict[str, Any], eval_every: int = 100) -> Dict[str, Any]:
    """One radial basis network on CUDA. Minibatch Adam on MSE (cost / SAH); the inner rows are scored every
    eval_every steps; the best state is kept; training stops after `patience` steps without a better inner MSE.
    reached_max_steps is True when the step cap ended the run (reported, never gates)."""
    if device.get("device") != "cuda" or device.get("cpu_fallback"):
        raise RuntimeError("RBF training needs CUDA without fallback")
    import torch
    import torch.nn.functional as Fn

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is not available; the radial basis network is not trained on the CPU")
    dev = torch.device("cuda")
    torch.manual_seed(int(seed))
    gen = torch.Generator(device=dev)
    gen.manual_seed(int(seed))
    t0 = time.time()
    Xt = torch.as_tensor(np.asarray(X, np.float32), device=dev)
    Yt = torch.as_tensor(np.asarray(Y, np.float32), device=dev)
    fit = torch.as_tensor(np.asarray(fit_rows, np.int64), device=dev)
    inner = torch.as_tensor(np.asarray(inner_rows, np.int64), device=dev)
    cdir = torch.nn.Parameter(torch.as_tensor(np.asarray(init["dirs"], np.float32), device=dev))
    clog = torch.nn.Parameter(torch.as_tensor(np.asarray(init["logr"], np.float32), device=dev))
    rwa = torch.nn.Parameter(torch.as_tensor(RB.inv_softplus(init["wa"]).astype(np.float32), device=dev))
    rwr = torch.nn.Parameter(torch.as_tensor(RB.inv_softplus(init["wr"]).astype(np.float32), device=dev))
    cost = torch.nn.Parameter(torch.as_tensor(np.asarray(init["cost"], np.float32), device=dev))
    params = [cdir, clog, rwa, rwr, cost]
    opt = torch.optim.Adam(params, lr=float(lr))

    def widths():
        return Fn.softplus(rwa) + RB.WIDTH_FLOOR, Fn.softplus(rwr) + RB.WIDTH_FLOOR

    def blend_t(x):
        u = cdir / cdir.norm(dim=1, keepdim=True).clamp_min(1e-12)
        dot = x[:, :3] @ u.t()
        chord = torch.sqrt((2.0 - 2.0 * dot).clamp_min(1e-12))
        ang = 2.0 * torch.asin((chord * 0.5).clamp(max=1.0 - 1e-6))
        wa, wr = widths()
        lw = -((ang / wa) ** 2) - (((x[:, 3:4] - clog) / wr) ** 2)
        return torch.softmax(lw, dim=1) @ cost

    best, best_step, best_state = float("inf"), 0, None
    steps, stopped = 0, False
    for step in range(1, int(max_steps) + 1):
        idx = fit[torch.randint(0, int(fit.numel()), (int(batch),), generator=gen, device=dev)]
        loss = ((blend_t(Xt[idx]) - Yt[idx]) ** 2).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        steps = step
        if step % int(eval_every) == 0 or step == int(max_steps):
            with torch.no_grad():
                se = 0.0
                for s in range(0, int(inner.numel()), EVAL_CHUNK):
                    ii = inner[s:s + EVAL_CHUNK]
                    se += float(((blend_t(Xt[ii]) - Yt[ii]) ** 2).sum().item())
                val = se / (int(inner.numel()) * int(Yt.shape[1]))
            if not math.isfinite(val):
                raise RuntimeError(f"validation loss is not finite at step {step}; the run is refused")
            if val < best:
                best, best_step = val, step
                best_state = [p.detach().clone() for p in params]
            elif step - best_step >= int(patience):
                stopped = True
                break
    with torch.no_grad():
        for p, saved in zip(params, best_state):
            p.copy_(saved)
        wa, wr = widths()
        dirs = cdir / cdir.norm(dim=1, keepdim=True).clamp_min(1e-12)
        out = {"dirs": dirs.cpu().numpy().astype(np.float32), "logr": clog.cpu().numpy().astype(np.float32),
               "wa": wa.cpu().numpy().astype(np.float32), "wr": wr.cpu().numpy().astype(np.float32),
               "cost": cost.cpu().numpy().astype(np.float32)}
    return {"params": out, "best_step": int(best_step), "steps_run": int(steps), "val_mse": float(best),
            "reached_max_steps": bool((not stopped) and steps >= int(max_steps)),
            "seconds": float(time.time() - t0), "device_name": torch.cuda.get_device_name(0)}
