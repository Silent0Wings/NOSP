"""GPU training helpers for the playground's small MLP trainers (owner 2026-11-16: training was 29 % of all run time and
ran on the CPU while the RTX 3080 sat idle).

  resolve_device()          cuda, or a loud RuntimeError; the CPU only with NOSP_ALLOW_CPU_TRAIN=1 (recorded)
  numeric_mode()            FP32 (TF32 off) and deterministic settings for the duration of a fit, restored afterwards
  train_seed_everything()   torch, torch.cuda and numpy seeds
  autocast()                BF16 autocast, only when a trainer's config asks for "precision": "bf16"
  DeviceEarlyStop           lowest held-out loss, patience and best-weight snapshots kept ON the device, so the training
                            loop needs no host sync per step (the trainer syncs once every `sync_every` steps)
  build_mlp()               the Linear/ReLU stack of idea 100's train_nodes.py (same layer order, same init draws)
  train_stacked_mlps()      S small MLPs in ONE process: stacked weights [S, in, out], batched matmuls (baddbmm), one
                            seed and one early stop per model; per-model weights come back as nn.Sequential state dicts

Equivalence of train_stacked_mlps to S separate runs (each run: build_mlp under torch.manual_seed(seed), full-batch Adam,
mean loss over its own fit rows, early stop on its own held rows):
  * Initial weights are identical: each model is built by build_mlp under its own torch.manual_seed, then stacked.
  * Gradients are identical in exact arithmetic: the summed loss sum_s L_s has dSum/dW_s = dL_s/dW_s because the models
    share no parameter, and Adam is element-wise, so one Adam over the stacked tensors makes each model's update exactly
    the update of its own Adam (same lr, betas, eps, step count).
  * Early stopping is per model (DeviceEarlyStop with S entries); a model that has stopped keeps receiving optimizer steps
    until every model stops, but its best snapshot is frozen, so its returned weights are those of its own stop.
  * NOT bit-identical: a batched matmul (baddbmm) may sum in a different order than nn.Linear's addmm, so weights differ
    in the last float bits; across hundreds of steps this can, rarely, flip a near-tie in the held-out loss and move
    best_step. Equivalent "up to float rounding"; the tests check S=1 and S=3 against separate runs on the CPU.
  * Requires every model to have the same number of fit rows and held rows (true for split_holdout of one data set:
    the held count is max(1, round(fraction x n)) whatever the seed), the same widths and the same learning rate.
  * Memory grows with S: the gathered targets and the logits are [S, rows, outputs].

Determinism (numeric_mode on CUDA): torch.use_deterministic_algorithms(True, warn_only=True), cudnn deterministic and no
benchmark, CUBLAS_WORKSPACE_CONFIG=:4096:8 set before the first CUDA use (resolve_device). The ops these trainers use
(Linear/addmm/baddbmm, ReLU, BCE-with-logits / MSE mean reductions, bias-gradient sums, Adam) are then run-to-run
deterministic on one GPU and driver. Known limits: (1) CUDA results are not bit-identical to CPU results; (2) if CUDA
was initialised before resolve_device set CUBLAS_WORKSPACE_CONFIG, cuBLAS may pick non-deterministic split-K kernels and
torch warns (warn_only); (3) torch.randperm on CUDA (the optional minibatch order) is deterministic for a seeded
generator, but differs from the CPU stream; (4) a different GPU, driver or torch build may change the last bits.

torch is imported inside the functions only, so this module imports with numpy alone. Random draws (seeding) happen in
functions named train_* only (repo rule 9).
"""
from __future__ import annotations

import contextlib
import os
import platform
import time
from typing import Any, Dict, Iterator, List, Optional, Sequence

import numpy as np

ALLOW_CPU_ENV = "NOSP_ALLOW_CPU_TRAIN"
DEVICE_ENV = "NOSP_TRAIN_DEVICE"
PRECISIONS = ("fp32", "bf16")


def resolve_device(prefer: Optional[str] = None) -> Dict[str, Any]:
    """The training device record. Wanted device: `prefer`, else env NOSP_TRAIN_DEVICE, else "cuda".

    cuda wanted and available -> cuda (CUBLAS_WORKSPACE_CONFIG set first, for deterministic cuBLAS).
    cuda wanted, unavailable  -> RuntimeError, unless NOSP_ALLOW_CPU_TRAIN=1: then cpu, recorded as a fallback.
    cpu wanted                -> cpu only with NOSP_ALLOW_CPU_TRAIN=1 (tests, or an owner-approved CPU run), else error.
    Returns {"device", "device_name", "torch_build", "cuda_available", "cpu_fallback", "allow_cpu_env", "device_reason"}.
    """
    import torch

    want = str(prefer or os.environ.get(DEVICE_ENV, "") or "cuda").strip().lower()
    if want not in ("cuda", "cpu"):
        raise ValueError(f"training device must be 'cuda' or 'cpu', got {want!r}")
    allow_cpu = os.environ.get(ALLOW_CPU_ENV, "").strip() == "1"
    available = bool(torch.cuda.is_available())
    build = f"torch {torch.__version__} (cuda {torch.version.cuda or 'none'})"
    if want == "cuda" and available:
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        return {"device": "cuda", "device_name": str(torch.cuda.get_device_name(0)), "torch_build": build,
                "cuda_available": True, "cpu_fallback": False, "allow_cpu_env": allow_cpu, "device_reason": "cuda"}
    if not allow_cpu:
        why = ("CUDA is not available to " + build) if want == "cuda" else f"{DEVICE_ENV}=cpu was asked for"
        raise RuntimeError(f"{why}; training refuses to run on the CPU. Install the CUDA wheel (or fix the driver), or "
                           f"set {ALLOW_CPU_ENV}=1 to allow CPU training (it is recorded in the result).")
    reason = "cuda unavailable, CPU allowed by env" if want == "cuda" else "cpu asked for, CPU allowed by env"
    return {"device": "cpu", "device_name": platform.processor() or platform.machine() or "cpu", "torch_build": build,
            "cuda_available": available, "cpu_fallback": True, "allow_cpu_env": True, "device_reason": reason}


@contextlib.contextmanager
def numeric_mode(device_type: str, deterministic: bool = True) -> Iterator[None]:
    """FP32 matmuls (TF32 off, float32 matmul precision "highest") and, on CUDA, deterministic algorithms (warn only)
    for the duration of the block; every global flag is restored afterwards, so callers in the same process see no
    change."""
    import torch

    saved = (torch.backends.cuda.matmul.allow_tf32, torch.backends.cudnn.allow_tf32,
             torch.get_float32_matmul_precision(), torch.are_deterministic_algorithms_enabled(),
             torch.is_deterministic_algorithms_warn_only_enabled(), torch.backends.cudnn.deterministic,
             torch.backends.cudnn.benchmark)
    try:
        torch.backends.cuda.matmul.allow_tf32 = False
        torch.backends.cudnn.allow_tf32 = False
        torch.set_float32_matmul_precision("highest")
        if device_type == "cuda" and deterministic:
            torch.use_deterministic_algorithms(True, warn_only=True)
            torch.backends.cudnn.deterministic = True
            torch.backends.cudnn.benchmark = False
        yield
    finally:
        torch.backends.cuda.matmul.allow_tf32 = saved[0]
        torch.backends.cudnn.allow_tf32 = saved[1]
        torch.set_float32_matmul_precision(saved[2])
        torch.use_deterministic_algorithms(saved[3], warn_only=saved[4])
        torch.backends.cudnn.deterministic = saved[5]
        torch.backends.cudnn.benchmark = saved[6]


def train_seed_everything(seed: int) -> None:
    """torch (CPU and every CUDA device) and numpy's legacy global generator, from one seed."""
    import torch

    torch.manual_seed(int(seed))
    torch.cuda.manual_seed_all(int(seed))  # lazy: safe without CUDA
    np.random.seed(int(seed) % (2 ** 32))


def autocast(device_type: str, precision: str) -> Any:
    """torch.autocast to bfloat16 for "bf16", a null context for "fp32"."""
    import torch

    if precision not in PRECISIONS:
        raise ValueError(f"precision must be one of {PRECISIONS}, got {precision!r}")
    if precision == "bf16":
        return torch.autocast(device_type=device_type, dtype=torch.bfloat16)
    return contextlib.nullcontext()


def synced_clock(device_type: str) -> float:
    """perf_counter after the device has finished its queued work (CUDA launches are asynchronous)."""
    if device_type == "cuda":
        import torch

        torch.cuda.synchronize()
    return time.perf_counter()


def build_mlp(n_in: int, hidden: Sequence[int], n_out: int, device: Any = None) -> Any:
    """nn.Sequential(Linear, ReLU, ..., Linear): the layer order of idea 100's train_nodes.py, so the same
    torch.manual_seed gives the same initial weights. device="meta" builds it without drawing any random number
    (then .to_empty(device=...) and load_state_dict)."""
    from torch import nn

    layers: list = []
    prev = int(n_in)
    for width in hidden:
        layers += [nn.Linear(prev, int(width), device=device), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, int(n_out), device=device))
    return nn.Sequential(*layers)


class DeviceEarlyStop:
    """Lowest held-out loss with patience for S models, kept on the device.

    update(val) follows the sequential rule exactly: a model still running improves when val < best (best loss, best
    step and a snapshot of its weights are taken, stale = 0), else stale += 1; it stops after the step where
    stale >= patience. After it stops nothing of it changes. steps_run is the last step a model ran before stopping.
    params: the live parameter tensors; with stacked=True their first dimension is the model index. On the CPU the
    snapshot is skipped when nothing improved (a free host check); on CUDA it is a masked copy (no sync).
    """

    def __init__(self, params: List[Any], n_models: int, patience: int, stacked: bool, device: Any) -> None:
        import torch

        self.params = list(params)
        self.stacked = bool(stacked)
        self.patience = int(patience)
        self.host_check = str(getattr(device, "type", device)) == "cpu"
        s = int(n_models)
        self.best = torch.full((s,), float("inf"), dtype=torch.float32, device=device)
        self.best_step = torch.zeros(s, dtype=torch.long, device=device)
        self.steps_run = torch.zeros(s, dtype=torch.long, device=device)
        self.stale = torch.zeros(s, dtype=torch.long, device=device)
        self.done = torch.zeros(s, dtype=torch.bool, device=device)
        self.step = torch.zeros((), dtype=torch.long, device=device)
        self.snap = [p.detach().clone() for p in self.params]

    def update(self, val: Any) -> None:
        import torch

        val = val.detach().float().reshape(-1)
        self.step += 1
        active = ~self.done
        improved = (val < self.best) & active
        self.best = torch.where(improved, val, self.best)
        self.best_step = torch.where(improved, self.step, self.best_step)
        self.steps_run = torch.where(active, self.step, self.steps_run)
        self.stale = torch.where(improved, torch.zeros_like(self.stale),
                                 torch.where(active, self.stale + 1, self.stale))
        self.done = self.done | (self.stale >= self.patience)
        if self.host_check and not bool(improved.any()):
            return
        with torch.no_grad():
            for snap, p in zip(self.snap, self.params):
                if self.stacked:
                    mask = improved.view(-1, *([1] * (p.dim() - 1)))
                else:
                    mask = improved[0]
                snap.copy_(torch.where(mask, p.detach(), snap))

    def all_done(self) -> bool:
        """Host sync: True when every model has stopped."""
        return bool(self.done.all())

    def state_dict(self) -> Dict[str, Any]:
        return {"best": self.best.clone(), "best_step": self.best_step.clone(), "steps_run": self.steps_run.clone(),
                "stale": self.stale.clone(), "done": self.done.clone(), "step": self.step.clone(),
                "snap": [t.clone() for t in self.snap], "patience": self.patience}

    def load_state_dict(self, state: Dict[str, Any]) -> None:
        dev = self.best.device
        for key in ("best", "best_step", "steps_run", "stale", "done", "step"):
            setattr(self, key, state[key].to(dev))
        for snap, saved in zip(self.snap, state["snap"]):
            snap.copy_(saved.to(dev))


def _stacked_loss(logits: Any, target: Any, loss: str, pos_weight: Any) -> Any:
    """Per-model mean loss [S] over rows and outputs."""
    from torch.nn import functional as F

    if loss == "bce":
        per = F.binary_cross_entropy_with_logits(logits, target, pos_weight=pos_weight, reduction="none")
    elif loss == "mse":
        per = (logits - target) ** 2
    else:
        raise ValueError(f"loss must be 'bce' or 'mse', got {loss!r}")
    return per.float().mean(dim=(1, 2))


def train_stacked_mlps(features: Any, targets: Any, fit_rows: Any, held_rows: Any, *, seeds: Sequence[int],
                       hidden: Sequence[int], learning_rate: float, max_steps: int, patience: int,
                       loss: str = "bce", pos_weight: Any = None, device: Optional[Dict[str, Any]] = None,
                       sync_every: int = 50, precision: str = "fp32", deterministic: bool = True) -> Dict[str, Any]:
    """S MLPs trained at once, full batch, Adam, early stop per model on its held rows (see the module docstring for
    when this equals S separate runs).

    features (P, F) float32, targets (P, O) float (0/1 for "bce"); fit_rows (S, n_fit) and held_rows (S, n_held) int row
    indices, one row of indices per model; seeds (S,) the init seed of each model; pos_weight None or (S, O) for "bce".
    device: a resolve_device() record (resolved here when None). The whole data set is moved to the device once and
    gathered per model there. Validation is FP32 even with precision "bf16".
    Returns {"models": [{"seed", "state_dict" (CPU, nn.Sequential keys of build_mlp), "best_step", "steps_run",
    "val_loss", "first_loss", "final_loss"} per model], "device", "device_name", "torch_build", "precision",
    "seconds", "models_per_pass"}.
    """
    import torch

    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(targets, np.float32)
    fit_np = np.asarray(fit_rows, np.int64)
    held_np = np.asarray(held_rows, np.int64)
    s_count = len(seeds)
    if x_np.ndim != 2 or y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0]:
        raise ValueError(f"features (P, F) and targets (P, O) expected, got {x_np.shape} and {y_np.shape}")
    if s_count == 0 or fit_np.shape[0] != s_count or held_np.shape[0] != s_count or fit_np.ndim != 2 \
            or held_np.ndim != 2:
        raise ValueError(f"fit_rows and held_rows must be (S, n) with S = {s_count}, got {fit_np.shape}, "
                         f"{held_np.shape}")
    dev_info = device or resolve_device()
    dev = torch.device(dev_info["device"])
    n_out = int(y_np.shape[1])

    with numeric_mode(dev.type, deterministic):
        weights: List[Any] = []
        biases: List[Any] = []
        n_layers = len(hidden) + 1
        per_model = []
        for seed in seeds:
            train_seed_everything(int(seed))
            per_model.append(build_mlp(x_np.shape[1], hidden, n_out))
        for li in range(n_layers):
            lin = [m[2 * li] for m in per_model]
            weights.append(torch.nn.Parameter(torch.stack([l.weight.detach().t() for l in lin]).contiguous().to(dev)))
            biases.append(torch.nn.Parameter(torch.stack([l.bias.detach()[None, :] for l in lin]).contiguous().to(dev)))
        params = [p for pair in zip(weights, biases) for p in pair]

        x_all = torch.from_numpy(x_np).to(dev)
        y_all = torch.from_numpy(y_np).to(dev)
        fit_t = torch.from_numpy(fit_np).to(dev)
        held_t = torch.from_numpy(held_np).to(dev)
        x_fit, y_fit = x_all[fit_t], y_all[fit_t]          # (S, n_fit, F), (S, n_fit, O)
        x_held, y_held = x_all[held_t], y_all[held_t]
        pw = None
        if pos_weight is not None:
            pw = torch.from_numpy(np.asarray(pos_weight, np.float32).reshape(s_count, 1, n_out)).to(dev)

        def forward(x: Any) -> Any:
            h = x
            for li in range(n_layers):
                h = torch.baddbmm(biases[li], h, weights[li])
                if li < n_layers - 1:
                    h = torch.relu(h)
            return h

        optimizer = torch.optim.Adam(params, lr=float(learning_rate))
        stop = DeviceEarlyStop(params, s_count, int(patience), stacked=True, device=dev)
        fit_losses = torch.empty((int(max_steps), s_count), dtype=torch.float32, device=dev)
        t0 = synced_clock(dev.type)
        step = 0
        while step < int(max_steps):
            chunk_end = min(int(max_steps), step + max(1, int(sync_every)))
            while step < chunk_end:
                with autocast(dev.type, precision):
                    per = _stacked_loss(forward(x_fit), y_fit, loss, pw)
                optimizer.zero_grad(set_to_none=True)
                per.sum().backward()
                optimizer.step()
                fit_losses[step] = per.detach()
                with torch.no_grad():
                    val = _stacked_loss(forward(x_held), y_held, loss, pw)
                stop.update(val)
                step += 1
            if stop.all_done():
                break
        seconds = synced_clock(dev.type) - t0

    best_step = stop.best_step.cpu().numpy()
    steps_run = stop.steps_run.cpu().numpy()
    best = stop.best.cpu().numpy()
    losses = fit_losses[:step].cpu().numpy()
    snaps = [t.detach().cpu() for t in stop.snap]
    live = [p.detach().cpu() for p in params]
    models = []
    for i, seed in enumerate(seeds):
        src = snaps if int(best_step[i]) > 0 else live  # no improving step at all (NaN losses): last weights
        state = {}
        for li in range(n_layers):
            state[f"{2 * li}.weight"] = src[2 * li][i].t().contiguous().clone()
            state[f"{2 * li}.bias"] = src[2 * li + 1][i, 0].contiguous().clone()
        run = int(steps_run[i])
        models.append({"seed": int(seed), "state_dict": state, "best_step": int(best_step[i]), "steps_run": run,
                       "val_loss": float(best[i]), "first_loss": float(losses[0, i]),
                       "final_loss": float(losses[max(run, 1) - 1, i])})
    return {"models": models, "device": dev_info["device"], "device_name": dev_info["device_name"],
            "torch_build": dev_info["torch_build"], "cpu_fallback": bool(dev_info["cpu_fallback"]),
            "precision": precision, "seconds": float(seconds), "models_per_pass": s_count,
            "sync_every": int(sync_every)}
