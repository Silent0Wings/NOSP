"""
Idea 204 step 1 (the count): the sine-activated network, the core. numpy for the initialisation, the forward pass, the
planar term and the input building; torch is imported only inside the CUDA functions, so importing this file never
touches the GPU.

The field (one per mesh, the same for every camera):
    f(cell, camera) = a * eta + b0 - o(cell, camera)
    eta = omega . x~         the PLANAR term of idea 179's field (field_core.scores: a * (omega @ xn.T) + b0), where
                             x~ = (x - c) / R and omega = (p - c) / |p - c| (field_core.normalized_points, view_terms)
    o                        the sine network's hidden score: SIREN form, inputs (7) -> one value
    a, b0                    two trainable scalars, initialised to 1 and 0 (the planar term starts as idea 179's)
    drawn when f >= tau (179's rule); hidden when f < tau. Equivalently a cell is hidden when o - a*eta - b0 > -tau.
The planar term is the choice that gives back-facing unseen cells a prior: the atlas has it, the bare network does not
(a cell turned away from the camera carries no pixel, so it has weight 0 in 179's objective).

Network inputs (per cell and camera): the normalised cell centre x~ (3), the camera direction omega (3), and rho - ln 6
(1): the log distance of the camera from the mesh centre in radii, centred on the middle shell of 183's views (3, 6 and
12 radii, idea 179's configs/field.yaml shells_units). 183's views vary in distance, so rho is an input.

Training: CUDA only (require_cuda raises for any other device record; refuse_cpu_training_env ends the flow when
NOSP_ALLOW_CPU_TRAIN is set). 179's objective: per view, the squared hinge max(0, 1 - y f)^2 with the pixel weights of
idea 179's field_train_gpu (visible units max(1, pixels / mean visible), hidden units kappa). Adam with 179's cosine
learning-rate decay (from lr to 5 % of lr), mini-batches of views (every cell of each view in the batch), early stopping
on the validation loss. The FP32 settings come from playground/_shared/gpu_train.numeric_mode (TF32 off, restored after).
"""
from __future__ import annotations

import math
import os
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

N_IN = 7
RHO_CENTRE = math.log(6.0)
ALLOW_CPU_ENV = "NOSP_ALLOW_CPU_TRAIN"
CPU_RULE = "CPU network work is not allowed (owner rule 2026-11-18)"
_SHARED = Path(__file__).resolve().parents[2] / "_shared"

Layers = List[Tuple[np.ndarray, np.ndarray]]


class CpuRefused(SystemExit):
    """The flow's CPU switch is set: the flow ends before any stage runs."""


def refuse_cpu_training_env(environ: Optional[Mapping[str, str]] = None) -> None:
    """The flow's entry: a non-empty NOSP_ALLOW_CPU_TRAIN other than 0 ends the start with a message (as idea 212)."""
    value = str((os.environ if environ is None else environ).get(ALLOW_CPU_ENV, "")).strip()
    if value and value != "0":
        raise CpuRefused(f"refused: {ALLOW_CPU_ENV}={value} is set; {CPU_RULE}. Unset it; only the unit tests set it.")


def require_cuda(device_info: Any) -> None:
    """Training and network scoring here are CUDA or nothing. Any other device record is an error."""
    got = device_info.get("device") if isinstance(device_info, dict) else device_info
    if not isinstance(device_info, dict) or got != "cuda":
        raise RuntimeError(f"idea 204 trains on CUDA only; the device is {got!r}. {CPU_RULE}.")


def _gpu_train():
    if str(_SHARED) not in sys.path:
        sys.path.insert(0, str(_SHARED))
    import gpu_train  # playground/_shared (read only)
    return gpu_train


def cosine_lr(lr: float, epoch: int, epochs: int) -> float:
    """Idea 179's schedule (field_train_gpu._lr_at): cosine decay from lr to 5 % of lr over the epochs (epoch 0-based)."""
    t = float(epoch) / max(int(epochs) - 1, 1)
    return float(lr) * (0.05 + 0.95 * 0.5 * (1.0 + math.cos(math.pi * t)))


def layer_sizes(hidden: Sequence[int]) -> List[int]:
    """[7, h1, ..., hk, 1]."""
    return [N_IN, *[int(h) for h in hidden], 1]


def train_init_layers(hidden: Sequence[int], w0: float, seed: int) -> Layers:
    """SIREN initialisation. First layer W ~ U(-1/n, 1/n); every later layer (the linear output included) W ~
    U(-sqrt(6/n)/w0, sqrt(6/n)/w0), n = fan in. Biases U(-1/sqrt(n), 1/sqrt(n)). The same seed gives the same weights."""
    rng = np.random.default_rng(int(seed))
    dims = layer_sizes(hidden)
    out: Layers = []
    for i in range(len(dims) - 1):
        fan_in, fan_out = dims[i], dims[i + 1]
        bound = 1.0 / fan_in if i == 0 else math.sqrt(6.0 / fan_in) / float(w0)
        W = rng.uniform(-bound, bound, (fan_out, fan_in)).astype(np.float32)
        b = rng.uniform(-1.0 / math.sqrt(fan_in), 1.0 / math.sqrt(fan_in), fan_out).astype(np.float32)
        out.append((W, b))
    return out


def n_params(layers: Layers) -> int:
    """Network weights and biases only (the planar scalars a and b0 are two more)."""
    return int(sum(W.size + b.size for W, b in layers))


def build_inputs(xn: np.ndarray, omega: np.ndarray, rho: np.ndarray) -> np.ndarray:
    """(V, U, 7) float32: every cell of every camera. xn (U, 3), omega (V, 3), rho (V,)."""
    xn = np.asarray(xn, np.float64)
    om = np.atleast_2d(np.asarray(omega, np.float64))
    r = np.atleast_1d(np.asarray(rho, np.float64)) - RHO_CENTRE
    X = np.empty((om.shape[0], xn.shape[0], N_IN), np.float32)
    X[:, :, 0:3] = xn[None, :, :]
    X[:, :, 3:6] = om[:, None, :]
    X[:, :, 6] = r[:, None]
    return X


def planar_eta(xn: np.ndarray, omega: np.ndarray) -> np.ndarray:
    """eta (V, U) = omega . x~: the planar term of idea 179's field (field_core.scores uses the same product)."""
    return np.atleast_2d(np.asarray(omega, np.float64)) @ np.asarray(xn, np.float64).T


def field_f(o_net: Any, eta: Any, a: float, b0: float) -> Any:
    """f = a * eta + b0 - o: the field value (drawn when f >= tau). Works for numpy arrays of any shape."""
    return float(a) * np.asarray(eta, np.float64) + float(b0) - np.asarray(o_net, np.float64)


def forward_np(layers: Layers, X: np.ndarray, w0: float, dtype: Any = np.float64) -> np.ndarray:
    """The network's o for inputs X (..., 7): the hand-checkable reference (tests) and the CPU timing. Returns (...)."""
    h = np.asarray(X, dtype)
    last = len(layers) - 1
    for i, (W, b) in enumerate(layers):
        z = h @ np.asarray(W, dtype).T + np.asarray(b, dtype)
        h = z if i == last else np.sin(float(w0) * z)
    return h[..., 0]


def hidden_targets(pixels: np.ndarray, flags: np.ndarray, kappa: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """179's targets (field_train_gpu._prepare_targets, copied): y (+1 visible, -1 hidden), the per-view normalised
    sample weight c (0 for a unit that is no sample), and per view whether both classes are present."""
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


# -- CUDA ---------------------------------------------------------------------------------------------------------

def to_torch_params(torch: Any, layers: Layers, device: Any, requires_grad: bool = False) -> List[Any]:
    out: List[Any] = []
    for W, b in layers:
        out.append(torch.tensor(np.asarray(W, np.float32), device=device, requires_grad=requires_grad))
        out.append(torch.tensor(np.asarray(b, np.float32), device=device, requires_grad=requires_grad))
    return out


def planar_to_torch(torch: Any, planar: Sequence[float], device: Any, requires_grad: bool = False) -> List[Any]:
    """[a, b0] as tensors of shape (1,)."""
    return [torch.tensor([float(planar[0])], device=device, requires_grad=requires_grad),
            torch.tensor([float(planar[1])], device=device, requires_grad=requires_grad)]


def torch_features(torch: Any, xn_t: Any, om: Any, r: Any) -> Any:
    """(B, U, 7) on the device: xn_t (U, 3), om (B, 3), r (B,) raw rho."""
    B, U = om.shape[0], xn_t.shape[0]
    return torch.cat([xn_t.unsqueeze(0).expand(B, U, 3), om.unsqueeze(1).expand(B, U, 3),
                      (r - RHO_CENTRE).view(B, 1, 1).expand(B, U, 1)], dim=2)


def forward_torch(torch: Any, params: List[Any], X: Any, w0: float) -> Any:
    """o (..., U) from torch parameters [W0, b0, W1, b1, ...] and inputs (..., 7)."""
    n = len(params) // 2
    h = X
    for i in range(n):
        z = h @ params[2 * i].T + params[2 * i + 1]
        h = z if i == n - 1 else torch.sin(float(w0) * z)
    return h[..., 0]


def train_sine(xn: np.ndarray, omega_tr: np.ndarray, rho_tr: np.ndarray, y_tr: np.ndarray, c_tr: np.ndarray,
               omega_va: np.ndarray, rho_va: np.ndarray, y_va: np.ndarray, c_va: np.ndarray, *,
               hidden: Sequence[int], w0: float, seed: int, lr: float, max_epochs: int, patience: int,
               batch_views: int, device_info: Dict[str, Any], tag: str = "",
               log: Optional[Callable[[str], None]] = None,
               chunk_views: Optional[int] = None) -> Tuple[Layers, Tuple[float, float], Dict[str, Any]]:
    """Trains one network and the planar scalars a, b0 on the training views; keeps the state of the best validation
    loss (early stopping). Logs one line every 10 epochs through `log`. Raises RuntimeError for any device but CUDA,
    before any tensor is made. Returns (layers, (a, b0), meta); meta.stopped_by is "patience" or "max_epochs"."""
    require_cuda(device_info)
    import torch

    GT = _gpu_train()
    t0 = time.perf_counter()
    dev = torch.device("cuda")
    with GT.numeric_mode("cuda", True):
        params = to_torch_params(torch, train_init_layers(hidden, w0, seed), dev, requires_grad=True)
        planar = planar_to_torch(torch, (1.0, 0.0), dev, requires_grad=True)     # a = 1, b0 = 0 at the start
        opt = torch.optim.Adam(params + planar, lr=float(lr))
        xn_t = torch.tensor(np.asarray(xn, np.float32), device=dev)
        tr = [torch.tensor(np.asarray(v, np.float32), device=dev) for v in (omega_tr, rho_tr, y_tr, c_tr)]
        va = [torch.tensor(np.asarray(v, np.float32), device=dev) for v in (omega_va, rho_va, y_va, c_va)]

        def view_loss(om: Any, r: Any, y: Any, c: Any) -> Any:
            o = forward_torch(torch, params, torch_features(torch, xn_t, om, r), w0)
            f = planar[0] * (om @ xn_t.T) + planar[1] - o                        # f = a * eta + b0 - o
            return (c * torch.relu(1.0 - y * f) ** 2).sum(dim=1)                 # 179's squared hinge, per view

        # chunk_views (added 2026-11-27 after lucy_2m5 filled the 8 GB card): the views of one batch go through the
        # network in pieces of this many views and their gradients are summed before the one optimiser step. The step
        # is the same batch mean as before (up to float rounding); only the memory held at once is smaller.
        chunk = max(1, min(int(batch_views), int(chunk_views) if chunk_views else int(batch_views)))

        def val_loss() -> float:
            n = int(va[0].shape[0])
            total = 0.0
            with torch.no_grad():
                for s in range(0, n, chunk):
                    sl = slice(s, min(n, s + chunk))
                    total += float(view_loss(va[0][sl], va[1][sl], va[2][sl], va[3][sl]).sum())
            return total / max(n, 1)

        V = int(tr[0].shape[0])
        order_rng = np.random.default_rng(int(seed) + 1)
        best, best_state, bad, history = float("inf"), None, 0, []
        stopped_by = "max_epochs"
        for epoch in range(int(max_epochs)):
            lr_e = cosine_lr(lr, epoch, max_epochs)
            for g in opt.param_groups:
                g["lr"] = lr_e
            perm = torch.as_tensor(order_rng.permutation(V), device=dev)
            train_sum = 0.0
            for s in range(0, V, int(batch_views)):
                idx = perm[s:s + int(batch_views)]
                nb = int(idx.shape[0])
                opt.zero_grad(set_to_none=True)
                batch_sum = 0.0
                for c0 in range(0, nb, chunk):
                    sub = idx[c0:c0 + chunk]
                    part = view_loss(tr[0][sub], tr[1][sub], tr[2][sub], tr[3][sub]).sum() / nb
                    part.backward()
                    batch_sum += float(part.detach())
                opt.step()
                train_sum += batch_sum * nb
            vl = val_loss()
            tl = train_sum / V
            history.append({"epoch": epoch + 1, "train": tl, "val": vl, "lr": lr_e,
                            "seconds": time.perf_counter() - t0})
            if log is not None and (epoch + 1) % 10 == 0:
                log(f"{tag} epoch {epoch + 1}: train loss {tl:.6f}, validation loss {vl:.6f}, "
                    f"{time.perf_counter() - t0:.1f} s")
            if math.isfinite(vl) and vl < best - 1e-9:
                best, bad = vl, 0
                best_state = [p.detach().clone() for p in params + planar]
            else:
                bad += 1
                if bad >= int(patience):
                    stopped_by = "patience"
                    break
    if best_state is None:
        raise RuntimeError("validation loss never became finite: the run is not a result")
    arrays = [p.detach().cpu().numpy() for p in best_state]
    nl = (len(arrays) - 2) // 2
    layers: Layers = [(arrays[2 * i].astype(np.float32), arrays[2 * i + 1].astype(np.float32)) for i in range(nl)]
    a_val, b_val = float(arrays[-2][0]), float(arrays[-1][0])
    finite = [h for h in history if math.isfinite(h["val"])]
    best_epoch = min(finite, key=lambda h: (h["val"], h["epoch"]))["epoch"]
    meta = {"hidden": [int(h) for h in hidden], "w0": float(w0), "seed": int(seed), "lr": float(lr),
            "epochs_run": len(history), "max_epochs": int(max_epochs), "patience": int(patience),
            "stopped_by": stopped_by, "best_epoch": int(best_epoch), "best_val_loss": float(best),
            "history": history, "seconds": time.perf_counter() - t0, "device": "cuda",
            "params": n_params(layers) + 2, "planar": [a_val, b_val],
            "views_train": V, "views_validation": int(va[0].shape[0])}
    return layers, (a_val, b_val), meta


def score_cuda(layers: Layers, planar: Sequence[float], xn: np.ndarray, omega: np.ndarray, rho: np.ndarray,
               w0: float, device_info: Dict[str, Any], batch_views: int = 16) -> np.ndarray:
    """f (V, U) float32 of the field (planar term included) at the cameras, on CUDA. Validation and held-out scoring."""
    require_cuda(device_info)
    import torch

    GT = _gpu_train()
    dev = torch.device("cuda")
    V = int(np.atleast_2d(omega).shape[0])
    out = np.zeros((V, len(xn)), np.float32)
    with GT.numeric_mode("cuda", True), torch.no_grad():
        params = to_torch_params(torch, layers, dev)
        pl = planar_to_torch(torch, planar, dev)
        xn_t = torch.tensor(np.asarray(xn, np.float32), device=dev)
        om_all = np.atleast_2d(np.asarray(omega, np.float32))
        r_all = np.atleast_1d(np.asarray(rho, np.float32))
        for s in range(0, V, int(batch_views)):
            sl = slice(s, min(V, s + int(batch_views)))
            om = torch.tensor(om_all[sl], device=dev)
            r = torch.tensor(r_all[sl], device=dev)
            o = forward_torch(torch, params, torch_features(torch, xn_t, om, r), w0)
            f = pl[0] * (om @ xn_t.T) + pl[1] - o
            out[sl] = f.cpu().numpy()
    return out


def sine_prepare_cuda(torch: Any, dev: Any, xn_t: Any, omega: np.ndarray, rho: np.ndarray) -> Dict[str, Any]:
    """HOST PREPARATION of the sine arm for one call (not part of the gated device pass): the inputs are built and
    uploaded, then the device is synchronised so no copy is still running when the pass starts."""
    om = torch.tensor(np.atleast_2d(np.asarray(omega, np.float32)), device=dev)
    r = torch.tensor(np.atleast_1d(np.asarray(rho, np.float32)), device=dev)
    prepared = {"om": om, "X": torch_features(torch, xn_t, om, r)}
    torch.cuda.synchronize()
    return prepared


def sine_device_pass(torch: Any, params: List[Any], planar_t: List[Any], prepared: Dict[str, Any], xn_t: Any,
                     w0: float) -> Any:
    """THE GATED DEVICE PASS of the sine arm: planar term, the network, the combination; then the device is synchronised."""
    eta = prepared["om"] @ xn_t.T
    o = forward_torch(torch, params, prepared["X"], w0)
    f = planar_t[0] * eta + planar_t[1] - o
    torch.cuda.synchronize()
    return f
