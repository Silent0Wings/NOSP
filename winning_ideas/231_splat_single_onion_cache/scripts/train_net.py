"""Idea 231: the one network of the onion cache (plan 2.D and 3.8). Trained on the GPU only.

Started by run_flow.py with the training interpreter (-B) and the stage's time limit:

    train_net.py --job JOB.json

One network with a shared body and two outputs: 4096 (or cells) mask logits and one stop level (log10). The inputs are
the 8 view numbers of idea 230 (standardised with the train mean and deviation stored in net.bin).

JOB.json keys (checked by check_job):
  truth_dir_train, truth_dir_calib  folders of the truth pass (truth.csv, cellmax.f32, cellfeat.f32)
  cells_json                        cells.json of the cell build: "cells", "nbr_start", "nbr" (CSR neighbour lists)
  ladder                            the stop levels, ascending
  level_db, slack_db, eps           the PSNR bar, the slack of the loosest rung, the contribution threshold
  seed                              the seed of the torch initial weights and of the held split
  net                               hidden [h1, h2], pos_weight, level_weight, level_over, target_ring, learning_rate,
                                    weight_decay, max_steps, patience, held_share
  out_dir, result                   where net.bin and the result JSON go

Outputs: out_dir/net.bin (net_core layout, plan 3.3) and the result JSON at job["result"].

Exit codes: 0 written; 1 a data or parity error (torch against numpy above 0.0001); 2 a bad job or a missing input;
4 no CUDA device or torch not installed. The network is never trained on the CPU: no environment switch allows it.

The features, the level target and the needed matrix come from idea 230's fit_trees.load_truth (read by path); the
neighbour grow of the mask target is cells_core.dilate.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

import numpy as np

HERE = Path(__file__).resolve().parent
IDEA = HERE.parent
PLAYGROUND = IDEA.parent
PARENT_SCRIPTS = PLAYGROUND / "230_splat_cells_view_stop" / "scripts"
SHARED = PLAYGROUND / "_shared"
for _folder in (SHARED, PARENT_SCRIPTS, HERE):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import cells_core as CC  # noqa: E402  (idea 230's, read by path; numpy only)
import fit_trees as FT  # noqa: E402  (idea 230's load_truth; numpy at import)
import gpu_train as GT  # noqa: E402  (playground/_shared; torch is imported inside its functions)
import net_core as NC  # noqa: E402  (this idea; numpy only)

N_IN = 8                    # view numbers per view (plan 2.4, 230's f0..f7)
PARITY_TOL = 1e-4           # torch against numpy, largest absolute difference on the calib rows
TIMING_CALLS = 200          # batch-1 forwards on the GPU, transfer included (reported only)
JOB_KEYS = ("truth_dir_train", "truth_dir_calib", "cells_json", "ladder", "level_db", "slack_db", "eps", "seed", "net",
            "out_dir", "result")
NET_KEYS = ("hidden", "pos_weight", "level_weight", "level_over", "target_ring", "learning_rate", "weight_decay",
            "max_steps", "patience", "held_share")


class JobError(ValueError):
    """A job that lacks a key or holds a value that cannot be used."""


class NoCudaError(RuntimeError):
    """No CUDA device: the network is not trained (there is no CPU path)."""


class ParityError(ValueError):
    """Torch and numpy disagree on the calib rows by more than PARITY_TOL."""


def check_job(job: Mapping[str, Any]) -> None:
    """Refuses a job with a missing top-level or net key, a hidden shape that is not two layers, or a share, step count
    or rate that cannot be used."""
    missing = [k for k in JOB_KEYS if k not in job]
    if missing:
        raise JobError(f"job is missing keys {missing}")
    net = job["net"]
    if not isinstance(net, Mapping):
        raise JobError("job key net must be an object")
    missing = [k for k in NET_KEYS if k not in net]
    if missing:
        raise JobError(f"job net is missing keys {missing}")
    hidden = list(net["hidden"])
    if len(hidden) != 2 or any(int(h) < 1 for h in hidden):
        raise JobError(f"net hidden must be two positive widths, got {hidden}")
    if not 0.0 < float(net["held_share"]) < 1.0:
        raise JobError(f"net held_share must be between 0 and 1, got {net['held_share']}")
    if int(net["max_steps"]) < 1 or int(net["patience"]) < 1:
        raise JobError("net max_steps and patience must be at least 1")
    if float(net["learning_rate"]) <= 0.0:
        raise JobError("net learning_rate must be above 0")
    if not 0.0 < float(net["level_over"]) < 1.0:
        raise JobError("net level_over must be between 0 and 1")
    if len(list(job["ladder"])) < 1:
        raise JobError("job ladder is empty")


def split_held_rows(n: int, share: float, seed: int) -> Tuple[np.ndarray, np.ndarray]:
    """Seeded split of n train views into (fit, held) index arrays, both ascending. The held count is
    max(1, round(share x n)). The draw is a torch generator seeded from seed, so it does not depend on the global
    state of any other library."""
    import torch

    n = int(n)
    if n < 2:
        raise JobError(f"the held split needs at least 2 train views, got {n}")
    if not 0.0 < float(share) < 1.0:
        raise JobError(f"held share must be between 0 and 1, got {share}")
    held_n = max(1, int(round(float(share) * n)))
    if held_n >= n:
        raise JobError("the held share leaves no fit view")
    gen = torch.Generator()
    gen.manual_seed(int(seed))
    perm = torch.randperm(n, generator=gen).numpy()
    return np.sort(perm[held_n:]), np.sort(perm[:held_n])


def mask_targets(need: Any, nbr_start: Any, nbr: Any, ring: int) -> np.ndarray:
    """The mask target: the needed cells grown by `ring` rings of neighbour cells, float32 (views, cells) of 0 and 1."""
    return CC.dilate(np.asarray(need, bool), nbr_start, nbr, int(ring)).astype(np.float32)


def standardise_stats(feats: Any) -> Tuple[np.ndarray, np.ndarray]:
    """Train mean and deviation of the view numbers, float32 (8,). A deviation of 0 (a constant number) is set to 1, so
    net.bin always holds a usable scale."""
    x = np.asarray(feats, np.float64)
    mean = x.mean(axis=0)
    std = x.std(axis=0)
    std = np.where(std > 1e-12, std, 1.0)
    return mean.astype(np.float32), std.astype(np.float32)


def level_loss(pred: Any, target: Any, over: float) -> Any:
    """One-sided level loss: e = pred - target; mean of over x max(e, 0) + (1 - over) x max(-e, 0). A looser stop
    (e > 0) costs `over`, a tighter one costs 1 - over."""
    import torch

    e = pred - target
    return (float(over) * torch.clamp(e, min=0.0) + (1.0 - float(over)) * torch.clamp(-e, min=0.0)).mean()


def loss_terms(mask_logits: Any, level_pred: Any, mask_target: Any, level_target: Any, *, pos_weight: float,
               level_weight: float, level_over: float) -> Tuple[Any, Any, Any]:
    """(total, bce, level): the mask BCE with logits (a needed cell weighted by pos_weight) plus level_weight times the
    one-sided level loss. Means over views and cells."""
    import torch
    from torch.nn import functional as F

    pw = torch.as_tensor(float(pos_weight), dtype=mask_logits.dtype, device=mask_logits.device)
    bce = F.binary_cross_entropy_with_logits(mask_logits, mask_target, pos_weight=pw)
    lvl = level_loss(level_pred, level_target, level_over)
    total = bce + float(level_weight) * lvl
    return total, bce, lvl


def require_cuda() -> Dict[str, Any]:
    """The GPU training record. Refuses when CUDA is not there; the CPU is never used, whatever the environment says."""
    import torch

    if not torch.cuda.is_available():
        raise NoCudaError(f"CUDA is not available to torch {torch.__version__}; the onion network trains on the GPU only. "
                          "Install the CUDA build of torch or fix the driver.")
    info = GT.resolve_device("cuda")
    if info["device"] != "cuda":
        raise NoCudaError("the training device is not cuda; the onion network trains on the GPU only")
    return info


def _np32(t: Any) -> np.ndarray:
    """A torch tensor as a contiguous float32 numpy array on the host."""
    return np.ascontiguousarray(t.detach().cpu().numpy(), dtype=np.float32)


def fit_network(cfg: Mapping[str, Any], seed: int, cells: int, tensors: Tuple[Any, ...], device: Any) -> Tuple[Any, Any, float]:
    """Full-batch Adam on the fit views, early stop on the held views. The best held weights are restored at the end.
    Returns (model, early stop object, seconds of the loop)."""
    import torch

    hidden = [int(h) for h in cfg["hidden"]]
    GT.train_seed_everything(int(seed))
    model = GT.build_mlp(N_IN, hidden, cells + 1).to(device)
    params = list(model.parameters())
    opt = torch.optim.Adam(params, lr=float(cfg["learning_rate"]), weight_decay=float(cfg["weight_decay"]))
    es = GT.DeviceEarlyStop(params, 1, int(cfg["patience"]), stacked=False, device=device)
    xf, yf, lf, xh, yh, lh = tensors
    kw = {"pos_weight": float(cfg["pos_weight"]), "level_weight": float(cfg["level_weight"]),
          "level_over": float(cfg["level_over"])}
    start = GT.synced_clock(device.type)
    with GT.numeric_mode(device.type):
        for _ in range(int(cfg["max_steps"])):
            opt.zero_grad(set_to_none=True)
            out = model(xf)
            total, _, _ = loss_terms(out[:, :cells], out[:, cells], yf, lf, **kw)
            total.backward()
            opt.step()
            with torch.no_grad():
                out_h = model(xh)
                held, _, _ = loss_terms(out_h[:, :cells], out_h[:, cells], yh, lh, **kw)
            es.update(held.reshape(1))
            if es.all_done():
                break
        with torch.no_grad():
            for p, snap in zip(params, es.snap):
                p.copy_(snap)
    seconds = GT.synced_clock(device.type) - start
    return model, es, seconds


def train(job: Mapping[str, Any]) -> Dict[str, Any]:
    """Trains the network, writes out_dir/net.bin and returns the result dict (the keys of plan 3.8)."""
    import torch

    check_job(job)
    info = require_cuda()
    device = torch.device("cuda")
    cfg = job["net"]
    seed = int(job["seed"])
    ladder = np.asarray(job["ladder"], np.float64)
    level_db = float(job["level_db"])
    slack_db = float(job["slack_db"])
    eps = float(job["eps"])
    tr = FT.load_truth(Path(job["truth_dir_train"]), ladder, level_db, slack_db, eps)
    ca = FT.load_truth(Path(job["truth_dir_calib"]), ladder, level_db, slack_db, eps)
    cj = json.loads(Path(job["cells_json"]).read_text(encoding="utf-8"))
    cells = int(cj["cells"])
    if tr["cells"] != cells or ca["cells"] != cells:
        raise ValueError(f"the truth files hold {tr['cells']} and {ca['cells']} cells, cells.json says {cells}")
    nbr_start = np.asarray(cj["nbr_start"], np.int64)
    nbr = np.asarray(cj["nbr"], np.int64)
    hidden = [int(h) for h in cfg["hidden"]]
    target = mask_targets(tr["need"], nbr_start, nbr, int(cfg["target_ring"]))
    fit_idx, held_idx = split_held_rows(tr["views"], float(cfg["held_share"]), seed)
    mean, std = standardise_stats(tr["feats"])

    def z(feats: Any) -> np.ndarray:
        """The view numbers standardised with the train mean and deviation, float32."""
        return ((np.asarray(feats, np.float32) - mean) / std).astype(np.float32)

    def dev(arr: Any) -> Any:
        """A numpy array on the training device."""
        return torch.as_tensor(np.ascontiguousarray(arr), device=device)

    zf = z(tr["feats"])
    tensors = (dev(zf[fit_idx]), dev(target[fit_idx]), dev(tr["lstar"][fit_idx].astype(np.float32)),
               dev(zf[held_idx]), dev(target[held_idx]), dev(tr["lstar"][held_idx].astype(np.float32)))
    model, es, seconds = fit_network(cfg, seed, cells, tensors, device)
    if not bool(torch.isfinite(es.best).all()):
        raise ValueError("the held loss is not finite; the network training diverged")

    lins = [model[0], model[2], model[4]]
    net = {"cells": cells, "h1": hidden[0], "h2": hidden[1], "mean": mean, "std": std,
           "w1": _np32(lins[0].weight), "b1": _np32(lins[0].bias),
           "w2": _np32(lins[1].weight), "b2": _np32(lins[1].bias),
           "w3": _np32(lins[2].weight), "b3": _np32(lins[2].bias)}
    out_dir = Path(job["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    sha = NC.write_net(out_dir / "net.bin", net)

    raw_calib = np.asarray(ca["feats"], np.float32)
    ref = NC.forward(net, raw_calib).astype(np.float64)
    with GT.numeric_mode(device.type), torch.no_grad():
        got = model(dev(z(raw_calib))).cpu().numpy().astype(np.float64)
        parity = float(np.max(np.abs(got - ref)))
        if not parity <= PARITY_TOL:
            raise ParityError(f"torch against numpy differs by {parity:.3g} on the calib rows, above {PARITY_TOL}")
        mean_t = dev(mean)
        std_t = dev(std)
        times: List[float] = []
        for i in range(TIMING_CALLS):
            row = raw_calib[i % raw_calib.shape[0]].reshape(1, N_IN)
            t0 = GT.synced_clock(device.type)
            x = (torch.as_tensor(np.ascontiguousarray(row), device=device) - mean_t) / std_t
            model(x).cpu()
            t1 = GT.synced_clock(device.type)
            times.append((t1 - t0) * 1e6)
    gpu_us = float(np.median(times))

    return {
        "device": "cuda",
        "device_name": str(info["device_name"]),
        "torch_build": str(info["torch_build"]),
        "params": int(NC.param_count(hidden[0], hidden[1], cells + 1)),
        "rows_fit": int(fit_idx.size),
        "rows_held": int(held_idx.size),
        "steps_run": int(es.steps_run.reshape(-1)[0].item()),
        "best_step": int(es.best_step.reshape(-1)[0].item()),
        "val_loss": float(es.best.reshape(-1)[0].item()),
        "seconds": float(seconds),
        "sha256": str(sha),
        "parity_max": parity,
        "gpu_forward_us_median": gpu_us,
    }


def main(argv: Optional[List[str]] = None) -> int:
    """Exit 0 when net.bin and the result are written; 4 without CUDA; 2 for a bad job or a missing input; 1 for a data
    or parity error."""
    ap = argparse.ArgumentParser(description="idea 231: train the onion network on the GPU (no CPU path)")
    ap.add_argument("--job", required=True, help="the job file written by run_flow.py")
    args = ap.parse_args(argv)
    try:
        job = json.loads(Path(args.job).read_text(encoding="utf-8"))
        result = train(job)
    except (NoCudaError, ImportError) as exc:
        print(f"train_net: {exc}", flush=True)
        return 4
    except JobError as exc:
        print(f"train_net: bad job: {exc}", flush=True)
        return 2
    except OSError as exc:
        print(f"train_net: missing input: {exc}", flush=True)
        return 2
    except (ParityError, ValueError) as exc:
        print(f"train_net: {exc}", flush=True)
        return 1
    out = Path(job["result"])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"train_net: cuda ({result['device_name']}), {result['steps_run']} steps, best step {result['best_step']}, "
          f"held loss {result['val_loss']:.6g}, parity {result['parity_max']:.3g}, sha256 {result['sha256'][:12]}",
          flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
