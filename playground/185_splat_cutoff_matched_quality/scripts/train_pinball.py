"""Pinball-loss training for idea 185: GPU training only, CPU selection scoring.

Training: CUDA only, through playground/_shared/gpu_train.py. If CUDA is missing, or the device record says
cpu_fallback, the script exits 3 (BLOCKED) and writes nothing. It never falls back to the CPU.

Each fit: one MLP (30 -> 64 -> 64 -> 65), 1 scalar head + 64 grid heads, sigmoid outputs, the module-level
head_loss (pinball loss at quantile tau for both heads; the unit tests import this same function), full-batch
Adam on the train views, early stop on the selection views (DeviceEarlyStop keeps the best weights on the device).

Selection (CPU, after the fits): score = mean over the selection views of clip(pred + margin), where margin is
the conformal quantile (level, from --level) of the selection residuals (oracle minus prediction, scalar head).
The lowest score wins; ties go to lower tau, then lower seed. Only selection rows enter the score: no
calibration or test rows.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Sequence

import numpy as np

from calibrate import apply_margin, conformal_margin

SHARED = Path(__file__).resolve().parents[2] / "_shared"
EXIT_BLOCKED = 3
GRID_CELLS = 64
OUT_DIM = 1 + GRID_CELLS


def pinball(y: np.ndarray, p: np.ndarray, tau: float) -> np.ndarray:
    """Pinball (quantile) loss elementwise: tau * (y - p) if y >= p, else (tau - 1) * (y - p)."""
    d = np.asarray(y, dtype=np.float64) - np.asarray(p, dtype=np.float64)
    return np.maximum(tau * d, (tau - 1.0) * d)


def head_loss(yy, logits, tau):
    """Training loss: pinball loss of the scalar head plus the pinball loss of the 64 grid heads, on sigmoid
    outputs. Written with tensor methods only, so importing this module never imports torch."""
    p = logits.sigmoid()
    ds = yy[:, 0] - p[:, 0]
    dg = yy[:, 1:] - p[:, 1:]
    ls = (tau * ds).maximum((tau - 1.0) * ds).mean()
    lg = (tau * dg).maximum((tau - 1.0) * dg).mean()
    return ls + lg


def select_fit(scores: List[Dict[str, object]]) -> Dict[str, object]:
    """Lowest selection score; ties: lower tau, then lower seed."""
    return min(scores, key=lambda s: (float(s["sel_score"]), float(s["tau"]), int(s["seed"])))


def _fit_name(tau: float, seed: int) -> str:
    return f"fit_t{tau:.2f}_s{seed}.pt"


def main(argv: Sequence[str]) -> int:
    ap = argparse.ArgumentParser(description="idea 185 pinball training (CUDA only)")
    ap.add_argument("--arrays", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--taus", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--hidden", default="64,64")
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--patience", type=int, default=25)
    ap.add_argument("--level", type=float, default=0.995)
    a = ap.parse_args(list(argv))

    try:
        import torch
    except ImportError as exc:
        print(f"BLOCKED: train: torch is not installed ({exc}); nothing trained", flush=True)
        return EXIT_BLOCKED
    sys.path.insert(0, str(SHARED))
    import gpu_train as GT

    try:
        dev = GT.resolve_device("cuda")
    except RuntimeError as exc:
        print(f"BLOCKED: train: no CUDA device; the flow never trains on the CPU ({exc})", flush=True)
        return EXIT_BLOCKED
    if dev.get("device") != "cuda" or dev.get("cpu_fallback"):
        print(f"BLOCKED: train: device record is {dev.get('device')!r} with cpu_fallback; refused", flush=True)
        return EXIT_BLOCKED
    cuda = torch.device("cuda")

    arrs = np.load(a.arrays)
    x = np.asarray(arrs["features"], dtype=np.float32)
    t_s = np.asarray(arrs["t_scalar"], dtype=np.float64)
    y = np.concatenate([t_s[:, None], np.asarray(arrs["t_grid"], dtype=np.float64)], axis=1).astype(np.float32)
    tr = np.asarray(arrs["idx_train"], dtype=np.int64)
    sel = np.asarray(arrs["idx_selection"], dtype=np.int64)
    hidden = [int(v) for v in a.hidden.split(",") if v.strip()]
    taus = [float(v) for v in a.taus.split(",") if v.strip()]
    seeds = [int(v) for v in a.seeds.split(",") if v.strip()]
    a.out.mkdir(parents=True, exist_ok=True)

    x_tr = torch.from_numpy(x[tr]).to(cuda)
    y_tr = torch.from_numpy(y[tr]).to(cuda)
    x_sel = torch.from_numpy(x[sel]).to(cuda)
    y_sel = torch.from_numpy(y[sel]).to(cuda)

    fits: List[Dict[str, object]] = []
    with GT.numeric_mode("cuda"):
        for tau in taus:
            for seed in seeds:
                t0 = time.time()
                GT.train_seed_everything(seed)
                net = GT.build_mlp(x.shape[1], hidden, OUT_DIM).to(cuda)
                params = list(net.parameters())
                opt = torch.optim.Adam(params, lr=float(a.lr))
                stop = GT.DeviceEarlyStop(params, 1, int(a.patience), stacked=False, device=cuda)
                steps = 0
                for _ in range(int(a.epochs)):
                    opt.zero_grad(set_to_none=True)
                    loss = head_loss(y_tr, net(x_tr), tau)
                    loss.backward()
                    opt.step()
                    steps += 1
                    with torch.no_grad():
                        val = head_loss(y_sel, net(x_sel), tau)
                    stop.update(val.reshape(1))
                    if stop.all_done():
                        break
                with torch.no_grad():
                    for p, snap in zip(params, stop.snap):
                        p.copy_(snap)
                best_epoch = int(stop.best_step[0].item())
                name = _fit_name(tau, seed)
                state = {k: v.detach().cpu() for k, v in net.state_dict().items()}
                torch.save(state, str(a.out / name))
                fits.append({"tau": tau, "seed": seed, "file": name, "best_epoch": best_epoch,
                             "sel_val_loss": float(stop.best[0].item()), "epochs_run": steps,
                             "train_seconds": round(time.time() - t0, 2)})
                print(f"  fit tau {tau:.2f} seed {seed}: best epoch {best_epoch}, held loss "
                      f"{float(stop.best[0].item()):.5f}, {steps} epochs", flush=True)

    # CPU scoring on the selection views only (not live; picks the fit only).
    import torch as T
    for fit in fits:
        cpu_net = GT.build_mlp(x.shape[1], hidden, OUT_DIM)
        cpu_net.load_state_dict(T.load(str(a.out / fit["file"]), map_location="cpu"))
        cpu_net.eval()
        with T.no_grad():
            p = T.sigmoid(cpu_net(T.from_numpy(x[sel]))).numpy()
        s_pred = p[:, 0].astype(np.float64)
        s_true = t_s[sel]
        margin = conformal_margin(s_true - s_pred, a.level)
        fit["sel_margin"] = margin
        fit["sel_score"] = float(np.mean(apply_margin(s_pred, margin)))
        fit["sel_raw_coverage"] = float(np.mean(s_pred >= s_true))  # reported only

    chosen = select_fit(fits)
    rule = (f"lowest selection score: mean of clip(prediction + conformal margin at level {a.level}, "
            "selection views only); ties: lower tau, then lower seed")
    (a.out / "fits.json").write_text(json.dumps(fits, indent=2), encoding="utf-8")
    (a.out / "selection.json").write_text(json.dumps({
        "device": {k: dev[k] for k in ("device", "device_name", "torch_build", "cpu_fallback")},
        "rule": rule, "level": a.level, "chosen": chosen, "table": fits}, indent=2), encoding="utf-8")
    print(f"selected {chosen['file']} (tau {chosen['tau']}, seed {chosen['seed']}): {rule}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
