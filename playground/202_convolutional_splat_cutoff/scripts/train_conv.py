"""Training for idea 202: the convolutional head, on the CUDA GPU ONLY.

No CPU path. If CUDA is missing, or gpu_train would fall back to the CPU, train() raises NoCudaError before it reads
any data. The flow turns that into INCOMPLETE.

Loss, per tile (64 cells, the same cell order as idea 185's grid head):
  cutoff channel     pinball loss at tau_c (0.99, the quantile of idea 185's full fit, fit_t0.99)
  cutoff + margin    pinball loss at tau_u (0.995, idea 185's calibration level); the margin channel is softplus, so the
                     sum is never below the cutoff. The two quantiles differ on purpose: with the same quantile for both,
                     the margin would learn zero.

Model selection: each seed trains full batch with Adam on the train views, and keeps the weights of its lowest selection
loss (early stop after `patience` epochs without a gain). The seed with the lowest selection loss is chosen (ties: lower
seed). The selection views are the only held-out rows read here. The test views are never read by this script.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Sequence

import numpy as np

HERE = Path(__file__).resolve().parent
# HERE is .../playground/202_x/scripts. parents[0] = the idea folder, parents[1] = playground, parents[2] = repository.
SHARED = HERE.parents[1] / "_shared"  # playground/_shared
for _p in (HERE, SHARED):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

GRID_CELLS = 64


class NoCudaError(RuntimeError):
    """Training refused: no CUDA device. The flow ends INCOMPLETE on this error."""


def pinball(y, p, tau: float):
    """Pinball (quantile) loss, elementwise: tau * (y - p) when y >= p, else (tau - 1) * (y - p)."""
    d = np.asarray(y, dtype=np.float64) - np.asarray(p, dtype=np.float64)
    return np.maximum(tau * d, (tau - 1.0) * d)


def cuda_device_record() -> Dict[str, Any]:
    """gpu_train's device record for CUDA. Raises NoCudaError unless the device is cuda with no CPU fallback."""
    import gpu_train as GT  # _shared; imports torch only inside its functions
    try:
        dev = GT.resolve_device("cuda")
    except RuntimeError as exc:
        raise NoCudaError(f"no CUDA device for training ({exc})") from exc
    if dev.get("device") != "cuda" or dev.get("cpu_fallback"):
        raise NoCudaError(f"device record is {dev.get('device')!r} with cpu_fallback={dev.get('cpu_fallback')}; "
                          "training never falls back to the CPU")
    return dev


def head_loss(y, out, tau_c: float, tau_u: float):
    """Torch loss. y: (B, 64) targets. out: (B, 2, 8, 8) from ConvCutoffHead (channel 0 cutoff, channel 1 margin)."""
    import torch

    n = y.shape[0]
    cut = out[:, 0].reshape(n, GRID_CELLS)
    up = cut + out[:, 1].reshape(n, GRID_CELLS)
    dc = y - cut
    du = y - up
    loss_cut = torch.maximum(tau_c * dc, (tau_c - 1.0) * dc).mean()
    loss_up = torch.maximum(tau_u * du, (tau_u - 1.0) * du).mean()
    return loss_cut + loss_up


def train(arrays: Path, out_dir: Path, cfg: Dict[str, Any], seeds: Sequence[int], epochs: int) -> Dict[str, Any]:
    """Train one fit per seed on CUDA; choose the lowest selection loss. Writes conv_s<seed>.pt, fits.json and
    train_log.json (with elapsed seconds). Raises NoCudaError before reading anything when CUDA is not available."""
    dev = cuda_device_record()
    import torch
    import gpu_train as GT
    import conv_model as CM

    t_all = time.time()
    with np.load(Path(arrays)) as z:
        x = np.asarray(z["features"], dtype=np.float32)
        y = np.asarray(z["t_grid"], dtype=np.float32)
        tr = np.asarray(z["idx_train"], dtype=np.int64)
        sel = np.asarray(z["idx_selection"], dtype=np.int64)
    if y.shape[1] != GRID_CELLS:
        raise ValueError(f"t_grid has {y.shape[1]} columns, expected {GRID_CELLS}")

    cuda = torch.device("cuda")
    x_tr = torch.from_numpy(x[tr]).to(cuda)
    y_tr = torch.from_numpy(y[tr]).to(cuda)
    x_sel = torch.from_numpy(x[sel]).to(cuda)
    y_sel = torch.from_numpy(y[sel]).to(cuda)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tau_c = float(cfg["cutoff_tau"])
    tau_u = float(cfg["margin_tau"])
    patience = int(cfg["patience"])

    fits = []
    with GT.numeric_mode("cuda"):
        for seed in seeds:
            seed = int(seed)
            GT.train_seed_everything(seed)
            net = CM.ConvCutoffHead(n_in=x.shape[1], stem_hidden=int(cfg["stem_hidden"]),
                                    base=int(cfg["base_channels"]), mid=int(cfg["mid_channels"]),
                                    last=int(cfg["last_channels"])).to(cuda)
            opt = torch.optim.Adam(net.parameters(), lr=float(cfg["lr"]))
            t0 = GT.synced_clock("cuda")
            best = float("inf")
            best_epoch = -1
            best_state = None
            stale = 0
            steps = 0
            for epoch in range(int(epochs)):
                opt.zero_grad(set_to_none=True)
                loss = head_loss(y_tr, net(x_tr), tau_c, tau_u)
                loss.backward()
                opt.step()
                steps += 1
                with torch.no_grad():
                    val = float(head_loss(y_sel, net(x_sel), tau_c, tau_u).item())
                if val < best:
                    best, best_epoch, stale = val, epoch, 0
                    best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
                else:
                    stale += 1
                    if stale >= patience:
                        break
            t1 = GT.synced_clock("cuda")
            if best_state is None:
                raise RuntimeError(f"seed {seed}: no finite selection loss; nothing kept")
            state_cpu = {k: v.detach().cpu() for k, v in best_state.items()}
            name = f"conv_s{seed}.pt"
            torch.save(state_cpu, str(out_dir / name))
            fits.append({"seed": seed, "file": name, "weights_sha256": CM.weights_hash(state_cpu),
                         "best_epoch": best_epoch, "sel_pinball_loss": best, "epochs_run": steps,
                         "train_seconds": round(float(t1 - t0), 3)})
            print(f"  seed {seed}: best epoch {best_epoch}, selection loss {best:.6f}, {steps} epochs, "
                  f"{t1 - t0:.1f} s", flush=True)

    chosen = min(fits, key=lambda f: (float(f["sel_pinball_loss"]), int(f["seed"])))
    rule = ("lowest selection pinball loss (cutoff at tau_c plus cutoff+margin at tau_u, selection views only); "
            "ties: lower seed")
    log = {"device": {k: dev.get(k) for k in ("device", "device_name", "torch_build", "cpu_fallback")},
           "rule": rule, "tau_cutoff": tau_c, "tau_margin_sum": tau_u, "epochs_max": int(epochs),
           "patience": patience, "chosen": chosen, "fits": fits,
           "train_seconds_total": round(float(sum(f["train_seconds"] for f in fits)), 3),
           "elapsed_seconds": round(time.time() - t_all, 3)}
    (out_dir / "fits.json").write_text(json.dumps(fits, indent=2), encoding="utf-8")
    (out_dir / "train_log.json").write_text(json.dumps(log, indent=2), encoding="utf-8")
    print(f"selected conv_s{chosen['seed']}.pt: {rule}", flush=True)
    return {"chosen_file": str(out_dir / chosen["file"]), "chosen_seed": int(chosen["seed"]),
            "weights_sha256": chosen["weights_sha256"], "fits": fits, "train_log": str(out_dir / "train_log.json"),
            "elapsed_seconds": log["elapsed_seconds"]}
