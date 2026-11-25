"""
Idea 179: the trainers, on CUDA only. Idea 27's per-view fit ran on the CPU one view at a time (L-BFGS in a Python loop,
514 s for 2048 views of an 11,102 triangle mesh). Here every view of a mesh is fitted at once on the GPU.

Why it is cheap: the field factorises (field_core.py), so the scores of B views are two matrix products against the static
table of the mesh, f = alpha @ cosA^T - beta @ sinA^T (+ the planar term). No views x units x D tensor is ever built.
The per-view problems share no parameter, the loss is their sum and Adam is element-wise, so one Adam over the stacked
weights makes each view's update exactly the update of its own Adam (the argument of playground/_shared/gpu_train.py).

    require_cuda(info)        RuntimeError unless the device record says cuda. NOSP_ALLOW_CPU_TRAIN does not help here:
                              this idea never trains on the CPU (owner rule, absolute).
    resolve_cuda()            the device record of playground/_shared/gpu_train.py, checked by require_cuda
    train_per_view(...)       one weight set per view: the atlas anchors, and the headroom fits on the held-out views
    train_one_set(...)        idea 27's single weight set for every view (reported arm)
    train_hyper(...)          a small network (omega, rho) -> weights (reported arm)
    scores_cuda(...)          f (V, U) of given weight rows, on the GPU (validation and held-out scoring, untimed)

Objective (idea 27): squared hinge with an L2 penalty on (w, a), b0 free; sample weight max(1, pixels / mean visible
pixels) for a visible unit, kappa for a hidden one; only camera-facing units are samples. Precision FP32 (TF32 off).
Random draws happen in functions named train_* only (repo rule 9).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

_SHARED = Path(__file__).resolve().parents[2] / "_shared"
if str(_SHARED) not in sys.path:
    sys.path.insert(0, str(_SHARED))
_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import field_core as FC  # noqa: E402

MAX_ELEMENTS = 1 << 26  # views x units held on the GPU at once (float32: 256 MB per tensor)


def require_cuda(device_info: Dict[str, Any]) -> None:
    """Training here is CUDA or nothing. A CPU device record (even one allowed by NOSP_ALLOW_CPU_TRAIN) is an error."""
    if not isinstance(device_info, dict) or device_info.get("device") != "cuda":
        got = device_info.get("device") if isinstance(device_info, dict) else device_info
        raise RuntimeError(f"idea 179 trains on CUDA only; the device is {got!r}. CPU training is never allowed "
                           "(owner rule); fix the CUDA build or the driver.")


def resolve_cuda() -> Dict[str, Any]:
    import gpu_train  # playground/_shared (read only)

    info = gpu_train.resolve_device("cuda")
    require_cuda(info)
    return info


def _numeric_mode():
    import gpu_train

    return gpu_train.numeric_mode("cuda", True)


def _chunk(units: int, views: int, max_elements: int) -> int:
    return max(1, min(views, int(max_elements) // max(units, 1)))


def _prepare_targets(pixels: np.ndarray, flags: np.ndarray, kappa: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Per view and unit: y (+1 visible, -1 hidden), the normalised sample weight c (0 for a unit that is no sample), and
    per view whether there is something to separate (both classes present among the camera-facing units)."""
    vis = pixels > 0
    ff = ((flags & 1) != 0) | vis
    px = pixels.astype(np.float64)
    n_vis = (vis & ff).sum(axis=1)
    mean_vis = np.where(n_vis > 0, (px * (vis & ff)).sum(axis=1) / np.maximum(n_vis, 1), 1.0)
    c = np.where(vis, np.maximum(1.0, px / np.maximum(mean_vis, 1e-9)[:, None]), float(kappa)) * ff
    total = c.sum(axis=1)
    two_class = (n_vis > 0) & ((ff & ~vis).sum(axis=1) > 0)
    c = np.where(two_class[:, None], c / np.maximum(total, 1e-30)[:, None], 0.0)
    y = np.where(vis, 1.0, -1.0)
    return y.astype(np.float32), c.astype(np.float32), two_class


def _table(xn: np.ndarray, rff: FC.Rff, dev: Any) -> Tuple[Any, Any, Any]:
    import torch

    cos_a, sin_a = FC.unit_table(xn, rff)
    return (torch.from_numpy(cos_a.astype(np.float32)).to(dev), torch.from_numpy(sin_a.astype(np.float32)).to(dev),
            torch.from_numpy(np.asarray(xn, np.float32)).to(dev))


def _lr_at(step: int, steps: int, lr: float) -> float:
    """Cosine decay from lr to 5 % of lr."""
    t = step / max(steps - 1, 1)
    return float(lr) * (0.05 + 0.95 * 0.5 * (1.0 + np.cos(np.pi * t)))


def train_per_view(xn: np.ndarray, rff: FC.Rff, omega: np.ndarray, rho: np.ndarray, pixels: np.ndarray,
                   flags: np.ndarray, *, reg: float, kappa: float, steps: int, lr: float, device_info: Dict[str, Any],
                   max_elements: int = MAX_ELEMENTS) -> Tuple[np.ndarray, Dict[str, Any]]:
    """One weight set per view, every view at once (in chunks that fit the GPU). Returns W (V, D + 2) float32 and a
    record. A view with nothing to separate keeps the planar start [a = 1, b0 = 0, w = 0] (idea 27's fallback)."""
    require_cuda(device_info)
    import torch

    dev = torch.device("cuda")
    V, U, D = int(pixels.shape[0]), int(pixels.shape[1]), rff.D
    W = np.zeros((V, D + 2), np.float32)
    W[:, 0] = 1.0
    ph_all = FC.phase(rff, omega, rho)
    y_all, c_all, two_class = _prepare_targets(pixels, flags, kappa)
    t0 = time.perf_counter()
    first_loss, last_loss = 0.0, 0.0
    with _numeric_mode():
        cos_t, sin_t, xn_t = _table(xn, rff, dev)
        B = _chunk(U, V, max_elements)
        for s in range(0, V, B):
            sl = slice(s, min(V, s + B))
            n = sl.stop - sl.start
            om = torch.from_numpy(np.asarray(omega[sl], np.float32)).to(dev)
            cph = torch.from_numpy(np.cos(ph_all[sl]).astype(np.float32)).to(dev)
            sph = torch.from_numpy(np.sin(ph_all[sl]).astype(np.float32)).to(dev)
            y = torch.from_numpy(y_all[sl]).to(dev)
            c = torch.from_numpy(c_all[sl]).to(dev)
            eta = om @ xn_t.T
            w = torch.zeros((n, D), dtype=torch.float32, device=dev, requires_grad=True)
            a = torch.ones((n,), dtype=torch.float32, device=dev, requires_grad=True)
            b = torch.zeros((n,), dtype=torch.float32, device=dev, requires_grad=True)
            opt = torch.optim.Adam([w, a, b], lr=float(lr))
            for step in range(int(steps)):
                for g in opt.param_groups:
                    g["lr"] = _lr_at(step, int(steps), lr)
                f = a[:, None] * eta + b[:, None] + (w * cph) @ cos_t.T - (w * sph) @ sin_t.T
                loss = (c * torch.relu(1.0 - y * f) ** 2).sum() + 0.5 * float(reg) * ((w * w).sum() + (a * a).sum())
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                if step == 0:
                    first_loss += float(loss.detach())
            last_loss += float(loss.detach())
            W[sl, 0] = a.detach().cpu().numpy()
            W[sl, 1] = b.detach().cpu().numpy()
            W[sl, 2:] = w.detach().cpu().numpy()
        torch.cuda.synchronize()
    W[~two_class] = 0.0
    W[~two_class, 0] = 1.0
    return W, {"views": V, "units": U, "D": D, "steps": int(steps), "single_class_views": int((~two_class).sum()),
               "first_loss_sum": first_loss, "last_loss_sum": last_loss, "seconds": time.perf_counter() - t0,
               "device": device_info["device"], "device_name": device_info.get("device_name", ""),
               "views_per_chunk": B}


def _all_view_loss(torch: Any, weights_of: Any, tabs: Tuple[Any, Any, Any], omega: np.ndarray, ph_all: np.ndarray,
                   y_all: np.ndarray, c_all: np.ndarray, B: int, dev: Any) -> Any:
    """The mean over views of each view's normalised squared hinge, summed chunk by chunk (gradients accumulate)."""
    cos_t, sin_t, xn_t = tabs
    V = len(omega)
    total = torch.zeros((), dtype=torch.float32, device=dev)
    for s in range(0, V, B):
        sl = slice(s, min(V, s + B))
        om = torch.from_numpy(np.asarray(omega[sl], np.float32)).to(dev)
        cph = torch.from_numpy(np.cos(ph_all[sl]).astype(np.float32)).to(dev)
        sph = torch.from_numpy(np.sin(ph_all[sl]).astype(np.float32)).to(dev)
        y = torch.from_numpy(y_all[sl]).to(dev)
        c = torch.from_numpy(c_all[sl]).to(dev)
        a, b, w = weights_of(sl, om)
        f = a[:, None] * (om @ xn_t.T) + b[:, None] + (w * cph) @ cos_t.T - (w * sph) @ sin_t.T
        total = total + (c * torch.relu(1.0 - y * f) ** 2).sum()
    return total / float(V)


def train_one_set(xn: np.ndarray, rff: FC.Rff, omega: np.ndarray, rho: np.ndarray, pixels: np.ndarray,
                  flags: np.ndarray, *, reg: float, kappa: float, steps: int, lr: float, device_info: Dict[str, Any],
                  max_elements: int = MAX_ELEMENTS) -> Tuple[np.ndarray, Dict[str, Any]]:
    """Idea 27's single weight set over every training view (the model that fitted badly there; reported arm).
    Full-batch Adam. Returns W (1, D + 2) float32."""
    require_cuda(device_info)
    import torch

    dev = torch.device("cuda")
    V, U, D = int(pixels.shape[0]), int(pixels.shape[1]), rff.D
    ph_all = FC.phase(rff, omega, rho)
    y_all, c_all, _ = _prepare_targets(pixels, flags, kappa)
    t0 = time.perf_counter()
    history: List[float] = []
    with _numeric_mode():
        tabs = _table(xn, rff, dev)
        B = _chunk(U, V, max_elements)
        w = torch.zeros((D,), dtype=torch.float32, device=dev, requires_grad=True)
        ab = torch.tensor([1.0, 0.0], dtype=torch.float32, device=dev, requires_grad=True)
        opt = torch.optim.Adam([w, ab], lr=float(lr))

        def weights_of(sl: slice, om: Any) -> Tuple[Any, Any, Any]:
            n = om.shape[0]
            return ab[0].expand(n), ab[1].expand(n), w[None, :].expand(n, D)

        for step in range(int(steps)):
            for g in opt.param_groups:
                g["lr"] = _lr_at(step, int(steps), lr)
            loss = _all_view_loss(torch, weights_of, tabs, omega, ph_all, y_all, c_all, B, dev) \
                + 0.5 * float(reg) * ((w * w).sum() + ab[0] ** 2)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            if step % 25 == 0 or step == int(steps) - 1:
                history.append(float(loss.detach()))
        torch.cuda.synchronize()
        W = np.concatenate([ab.detach().cpu().numpy(), w.detach().cpu().numpy()]).astype(np.float32)[None, :]
    return W, {"views": V, "units": U, "D": D, "steps": int(steps), "loss": history,
               "seconds": time.perf_counter() - t0, "device": device_info["device"]}


def train_hyper(xn: np.ndarray, rff: FC.Rff, omega: np.ndarray, rho: np.ndarray, pixels: np.ndarray,
                flags: np.ndarray, *, hidden: Sequence[int], reg: float, kappa: float, steps: int, lr: float, seed: int,
                device_info: Dict[str, Any], max_elements: int = MAX_ELEMENTS
                ) -> Tuple[List[Tuple[np.ndarray, np.ndarray]], Dict[str, Any]]:
    """A small network (omega, rho) -> [a, b0, w]: Linear, ReLU, Linear, ReLU, Linear (reported arm). The last layer
    starts at the planar field (zero weights, bias a = 1). Full-batch Adam. Returns the layers [(W (out, in), b)]."""
    require_cuda(device_info)
    import torch

    if len(hidden) != 2:
        raise ValueError("the hyper network has two hidden layers")
    dev = torch.device("cuda")
    V, U, D = int(pixels.shape[0]), int(pixels.shape[1]), rff.D
    ph_all = FC.phase(rff, omega, rho)
    y_all, c_all, _ = _prepare_targets(pixels, flags, kappa)
    rho_t = np.asarray(rho, np.float32)
    t0 = time.perf_counter()
    history: List[float] = []
    with _numeric_mode():
        torch.manual_seed(int(seed))
        torch.cuda.manual_seed_all(int(seed))
        net = torch.nn.Sequential(torch.nn.Linear(4, int(hidden[0])), torch.nn.ReLU(),
                                  torch.nn.Linear(int(hidden[0]), int(hidden[1])), torch.nn.ReLU(),
                                  torch.nn.Linear(int(hidden[1]), D + 2))
        with torch.no_grad():
            net[4].weight.zero_()
            net[4].bias.zero_()
            net[4].bias[0] = 1.0
        net = net.to(dev)
        tabs = _table(xn, rff, dev)
        B = _chunk(U, V, max_elements)
        opt = torch.optim.Adam(net.parameters(), lr=float(lr))
        penalty = [torch.zeros((), device=dev)]

        def weights_of(sl: slice, om: Any) -> Tuple[Any, Any, Any]:
            x = torch.cat([om, torch.from_numpy(rho_t[sl]).to(dev)[:, None]], dim=1)
            out = net(x)
            penalty[0] = penalty[0] + (out[:, 2:] ** 2).sum() + (out[:, 0] ** 2).sum()
            return out[:, 0], out[:, 1], out[:, 2:]

        for step in range(int(steps)):
            for g in opt.param_groups:
                g["lr"] = _lr_at(step, int(steps), lr)
            penalty[0] = torch.zeros((), device=dev)
            loss = _all_view_loss(torch, weights_of, tabs, omega, ph_all, y_all, c_all, B, dev)
            loss = loss + 0.5 * float(reg) * penalty[0] / float(V)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            if step % 25 == 0 or step == int(steps) - 1:
                history.append(float(loss.detach()))
        torch.cuda.synchronize()
        layers = [(net[i].weight.detach().cpu().numpy().astype(np.float32),
                   net[i].bias.detach().cpu().numpy().astype(np.float32)) for i in (0, 2, 4)]
    return layers, {"views": V, "units": U, "D": D, "hidden": [int(h) for h in hidden], "steps": int(steps),
                    "loss": history, "seconds": time.perf_counter() - t0, "device": device_info["device"]}


def scores_cuda(xn: np.ndarray, rff: FC.Rff, weights: np.ndarray, omega: np.ndarray, rho: np.ndarray, *,
                device_info: Dict[str, Any], max_elements: int = MAX_ELEMENTS) -> np.ndarray:
    """f (V, U) float32 of the weight rows (V, D + 2) at the cameras (omega, rho), computed on the GPU (untimed)."""
    require_cuda(device_info)
    import torch

    dev = torch.device("cuda")
    V, U = len(omega), len(xn)
    ph_all = FC.phase(rff, omega, rho)
    out = np.zeros((V, U), np.float32)
    with _numeric_mode(), torch.no_grad():
        cos_t, sin_t, xn_t = _table(xn, rff, dev)
        B = _chunk(U, V, max_elements)
        for s in range(0, V, B):
            sl = slice(s, min(V, s + B))
            om = torch.from_numpy(np.asarray(omega[sl], np.float32)).to(dev)
            w = torch.from_numpy(np.asarray(weights[sl], np.float32)).to(dev)
            cph = torch.from_numpy(np.cos(ph_all[sl]).astype(np.float32)).to(dev)
            sph = torch.from_numpy(np.sin(ph_all[sl]).astype(np.float32)).to(dev)
            f = w[:, 0:1] * (om @ xn_t.T) + w[:, 1:2] + (w[:, 2:] * cph) @ cos_t.T - (w[:, 2:] * sph) @ sin_t.T
            out[sl] = f.cpu().numpy()
    return out


def cuda_smoke(device_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A seconds-long check on a tiny synthetic field: the batched per-view fit lowers its loss on CUDA. No mesh, no
    labels file, nothing written. Used by tests/test_train_gpu.py (skipped when CUDA is absent)."""
    info = device_info or resolve_cuda()
    rff = FC.train_sample_rff(16, 0.15, 0.35, 0.5, 2026)
    xn = FC.fibonacci_dirs(96) * 0.8
    eyes = FC.fibonacci_dirs(12) * 3.0
    omega, rho = FC.view_terms(eyes, (0, 0, 0), 1.0)
    front = (xn @ omega.T).T > 0.1                      # a convex toy: the camera-facing half is visible
    pixels = np.where(front, 10, 0).astype(np.uint32)
    flags = np.ones_like(pixels, dtype=np.uint8)
    W, rec = train_per_view(xn, rff, omega, rho, pixels, flags, reg=1e-3, kappa=1.0, steps=60, lr=0.05,
                            device_info=info)
    f = scores_cuda(xn, rff, W, omega, rho, device_info=info)
    acc = float(((f >= 0.0) == front).mean())
    return {"first_loss": rec["first_loss_sum"], "last_loss": rec["last_loss_sum"], "accuracy": acc,
            "device": rec["device"], "seconds": rec["seconds"]}


def fit_step_probe(device_info: Dict[str, Any], *, views: int, units: int, D: int, hidden: Sequence[int],
                   steps: int = 8) -> Dict[str, Any]:
    """A timing aid of the flow's full-run estimate, never a model: the seconds of ONE optimiser step of each trainer at
    a full-run size, on the convex toy of cuda_smoke scaled up (no mesh, no labels file, nothing written, the weights
    are thrown away). The quick run's real fits are too small to show how a step grows with views x units (their time
    is the fixed cost of a step), so the estimate reads the slope here. Each trainer runs with `steps` and with
    4 x `steps`, twice each, the faster kept; the difference is 3 x `steps` steps without the set-up."""
    require_cuda(device_info)
    rff = FC.train_sample_rff(int(D), 0.15, 0.35, 0.5, 2026)
    xn = FC.fibonacci_dirs(int(units)) * 0.8
    eyes = FC.fibonacci_dirs(int(views)) * 3.0
    omega, rho = FC.view_terms(eyes, (0, 0, 0), 1.0)
    pixels = np.where((xn @ omega.T).T > 0.1, 10, 0).astype(np.uint32)
    flags = np.ones_like(pixels, dtype=np.uint8)
    common = dict(reg=1e-3, kappa=1.0, device_info=device_info)

    def seconds(kind: str, n: int) -> float:
        if kind == "atlas":
            return train_per_view(xn, rff, omega, rho, pixels, flags, steps=n, lr=0.05, **common)[1]["seconds"]
        if kind == "one_set":
            return train_one_set(xn, rff, omega, rho, pixels, flags, steps=n, lr=0.02, **common)[1]["seconds"]
        return train_hyper(xn, rff, omega, rho, pixels, flags, hidden=hidden, steps=n, lr=0.002, seed=0, **common)[1]["seconds"]

    out: Dict[str, Any] = {"views": int(views), "units": int(units), "D": int(D), "steps": int(steps),
                           "device": device_info["device"], "step_seconds": {}}
    for kind in ("atlas", "one_set", "hyper"):
        seconds(kind, 2)  # warm the kernels of this trainer
        short = min(seconds(kind, int(steps)) for _ in range(2))
        long = min(seconds(kind, 4 * int(steps)) for _ in range(2))
        if not long > short:
            raise RuntimeError(f"fit_step_probe: {kind} took {long:.4f} s for {4 * int(steps)} steps and {short:.4f} s for "
                               f"{int(steps)}: the machine is too busy to time a step")
        out["step_seconds"][kind] = (long - short) / (3 * int(steps))
    return out
