"""Node network for idea 100 (a network that switches off tree nodes from the camera position).

A small MLP maps the 5 camera features of a pose to one logit per tree node (multi-label: a node is visible on a pose when
any group under it is). Trained with BCE and a positive weight from the label balance, Adam, full batch, early stop on a
held-out tenth of the training poses. Exported to ONNX (input "camera" (batch, 5), output "keep_prob" (batch, N), sigmoid)
and read back with onnxruntime.

Training device (owner 2026-11-16, training was 29 % of all run time on the CPU): CUDA. The trainer raises when
torch.cuda.is_available() is False unless the env NOSP_ALLOW_CPU_TRAIN=1 is set (NOSP_TRAIN_DEVICE=cpu forces the CPU,
also only with that env); the device, its name, the torch build, the precision and the seconds are in the result. The
data set is small, so it is moved to the device once; the default is full batch (as before), cfg "batch_size" switches to
minibatches indexed on the device (no DataLoader; one "step" is then one epoch). FP32 with TF32 off by default; cfg
"precision": "bf16" trains under BF16 autocast only after a quality check (bf16_check_steps steps of FP32 and BF16 from
the same start; BF16 is kept when its held-out loss is within bf16_tolerance of FP32's, else the FP32 run continues).
The loop holds no host sync per step: the early stop lives on the device (gpu_train.DeviceEarlyStop) and the host looks
once every cfg "sync_every" (50) steps; steps past the stop inside that window change nothing that is returned.
Determinism notes are in playground/_shared/gpu_train.py. On the CPU the arithmetic is the one of the earlier CPU trainer
(same init, same ops), so CPU results are unchanged.

The ONNX export is unchanged: on the CPU, from the best weights, same names, axes and opset.

Also here: NodeNetRun (one training run that can stop, checkpoint and resume), train_node_nets_stacked (several seeds in
one process, gpu_train.train_stacked_mlps) and fit_node_net_with_retries (pre-check, checkpoints, warm-started retries).

torch, torch.nn and onnxruntime are imported inside the functions only, so this module imports with numpy alone.
Random draws happen in split_holdout and in functions named train_* only (repo rule 9); torch.manual_seed(seed) fixes the
weights, as idea 79's train_masks.py does. In full-batch mode no minibatch order is drawn.
"""

import importlib.util
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

N_FEATURES = 5


POS_WEIGHT_MAX = 100.0

SYNC_EVERY = 50
BF16_CHECK_STEPS = 200
BF16_TOLERANCE = 0.02
CHECKPOINT_FORMAT = 1

_GPU_TRAIN_PATH = Path(__file__).resolve().parents[2] / "_shared" / "gpu_train.py"


def _gpu() -> Any:
    """playground/_shared/gpu_train.py, loaded by path under a private name (never copied)."""
    name = "nosp_shared_gpu_train"
    mod = sys.modules.get(name)
    if mod is None:
        spec = importlib.util.spec_from_file_location(name, _GPU_TRAIN_PATH)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def split_holdout(n_rows: int, seed: int, fraction: float = 0.1) -> Tuple[np.ndarray, np.ndarray]:
    """(fit rows, held-out rows), both sorted ascending: the held-out rows are the first max(1, round(fraction x n)) of a
    permutation drawn from np.random.default_rng(seed). The only random draw of this module. ValueError when n_rows is
    below 2 or the fraction leaves no fit row."""
    n = int(n_rows)
    if n < 2:
        raise ValueError(f"need at least 2 rows to hold out, got {n}")
    k = max(1, int(round(float(fraction) * n)))
    if k >= n:
        raise ValueError(f"fraction {fraction} holds out every one of {n} rows")
    perm = np.random.default_rng(int(seed)).permutation(n)
    held = np.sort(perm[:k]).astype(np.int64)
    fit = np.sort(perm[k:]).astype(np.int64)
    return fit, held


def _check_inputs(features: Any, node_labels: Any) -> Tuple[np.ndarray, np.ndarray]:
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(node_labels, bool)
    if x_np.ndim != 2 or x_np.shape[1] != N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"node_labels must be (P, N) with P = {x_np.shape[0]}, got {y_np.shape}")
    return x_np, y_np


def _pos_weight(y_fit: np.ndarray) -> np.ndarray:
    """neg / pos per node over the fit rows, clipped to [1, POS_WEIGHT_MAX]: a node seen on every fit pose (the root)
    would get weight 0 and an unconstrained logit, and a rare node would dominate the loss (audit S1)."""
    pos = y_fit.sum(axis=0)
    neg = float(y_fit.shape[0]) - pos
    return np.clip(neg / np.maximum(pos, 1.0), 1.0, POS_WEIGHT_MAX).astype(np.float32)


def _export_onnx(state: Dict[str, Any], hidden: Sequence[int], n_nodes: int, onnx_path: Path) -> None:
    """The ONNX graph of the earlier trainer: sigmoid(MLP), input "camera" (batch, N_FEATURES), output "keep_prob",
    opset 17, built on the CPU from `state` (nn.Sequential keys). The layers are made on the meta device and filled from
    `state`, so the export draws nothing from torch's random generator."""
    import torch
    from torch import nn

    class ExportWrapper(nn.Module):
        def __init__(self, inner: nn.Module) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, h):  # type: ignore[no-untyped-def]
            return torch.sigmoid(self.inner(h))

    net = _gpu().build_mlp(N_FEATURES, hidden, n_nodes, device="meta").to_empty(device="cpu")  # no init draws
    net.load_state_dict({k: v.detach().to("cpu", torch.float32) for k, v in state.items()})
    net.eval()
    wrapper = ExportWrapper(net)
    wrapper.eval()
    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    torch.onnx.export(wrapper, (torch.zeros(2, N_FEATURES),), str(onnx_path), input_names=["camera"],
                      output_names=["keep_prob"], dynamic_axes={"camera": {0: "batch"}, "keep_prob": {0: "batch"}},
                      opset_version=17, dynamo=False)


class NodeNetRun:
    """One training run of the node network that can be advanced in pieces, checkpointed and resumed.

    Same model, loss, optimizer and early-stop rule as train_node_net. advance(until) runs steps up to `until` (or
    cfg["max_steps"]) unless the early stop fired; run.advance(a); run.advance() gives the same result as run.advance(),
    and so does a run resumed from a checkpoint (from_checkpoint) on the same device. seed: init weights (and the
    minibatch order); split_seed: the held-out split (default: seed); init_state: warm-start weights (nn.Sequential keys);
    learning_rate: overrides cfg["learning_rate"]; checkpoint_path / checkpoint_every: a checkpoint is written at the
    first sync point at least checkpoint_every steps after the last one, and at the end of every advance().
    """

    def __init__(self, features: Any, node_labels: Any, *, seed: int, cfg: Dict[str, Any],
                 split_seed: Optional[int] = None, init_state: Optional[Dict[str, Any]] = None,
                 learning_rate: Optional[float] = None, device: Optional[Dict[str, Any]] = None,
                 precision: Optional[str] = None, checkpoint_path: Any = None, checkpoint_every: Optional[int] = None):
        x_np, y_np = _check_inputs(features, node_labels)
        self.seed = int(seed)
        self.split_seed = int(self.seed if split_seed is None else split_seed)
        self.cfg = dict(cfg)
        self.fit, self.held = split_holdout(x_np.shape[0], self.split_seed, float(cfg["val_fraction"]))

        import torch

        G = _gpu()
        torch.set_num_threads(int(cfg["threads"]))
        self.dev_info = device or G.resolve_device(cfg.get("device"))
        self.dev = torch.device(self.dev_info["device"])
        self.precision = str(precision or cfg.get("precision", "fp32"))
        if self.precision not in G.PRECISIONS:
            raise ValueError(f"precision must be one of {G.PRECISIONS}, got {self.precision!r}")
        self.deterministic = bool(cfg.get("deterministic", True))
        self.sync_every = max(1, int(cfg.get("sync_every", SYNC_EVERY)))
        bs = cfg.get("batch_size")
        self.batch_size = None if bs is None or int(bs) <= 0 or int(bs) >= self.fit.size else int(bs)
        self.max_steps, self.patience = int(cfg["max_steps"]), int(cfg["patience"])
        self.hidden = [int(w) for w in cfg["hidden"]]
        self.lr = float(cfg["learning_rate"] if learning_rate is None else learning_rate)
        self.n_nodes = int(y_np.shape[1])

        G.train_seed_everything(self.seed)
        net = G.build_mlp(N_FEATURES, self.hidden, self.n_nodes)  # built on the CPU: the same draws on every device
        if init_state is not None:
            net.load_state_dict({k: v.detach().to("cpu", torch.float32) for k, v in init_state.items()})
        self.parameters = int(sum(int(p.numel()) for p in net.parameters()))
        self.net = net.to(self.dev)
        self.names = [n for n, _ in self.net.named_parameters()]

        y_fit = y_np[self.fit].astype(np.float32)
        # The whole (small) data set goes to the device once; batches are indexed there.
        self.pos_weight = torch.from_numpy(_pos_weight(y_fit)).to(self.dev)
        self.x_fit = torch.from_numpy(x_np[self.fit]).to(self.dev)
        self.x_held = torch.from_numpy(x_np[self.held]).to(self.dev)
        self.y_fit = torch.from_numpy(y_fit).to(self.dev)
        self.y_held = torch.from_numpy(y_np[self.held].astype(np.float32)).to(self.dev)

        self.optimizer = torch.optim.Adam(self.net.parameters(), lr=self.lr)
        self.stop = G.DeviceEarlyStop(list(self.net.parameters()), 1, self.patience, stacked=False, device=self.dev)
        self.fit_losses = torch.zeros(max(1, self.max_steps), dtype=torch.float32, device=self.dev)
        self.val_losses = torch.zeros(max(1, self.max_steps), dtype=torch.float32, device=self.dev)
        self.generator = None
        if self.batch_size is not None:
            self.generator = torch.Generator(device=self.dev)
            self.generator.manual_seed(self.seed)
        self.step = 0
        self.done = False
        self.seconds = 0.0
        self.checkpoint_path = None if checkpoint_path is None else Path(checkpoint_path)
        self.checkpoint_every = None if checkpoint_every is None else max(1, int(checkpoint_every))
        self.checkpoints_written = 0
        self._last_checkpoint = 0

    # --- training -----------------------------------------------------------------------------------------------
    def _loss(self, x: Any, y: Any) -> Any:
        from torch.nn import functional as F

        return F.binary_cross_entropy_with_logits(self.net(x), y, pos_weight=self.pos_weight)

    def train_step(self) -> None:
        """One optimizer step (full batch) or one epoch of minibatches, then the held-out loss (FP32) and the early
        stop update. No host sync."""
        import torch

        G = _gpu()
        self.net.train()
        if self.batch_size is None:
            with G.autocast(self.dev.type, self.precision):
                loss = self._loss(self.x_fit, self.y_fit)
            self.optimizer.zero_grad()
            loss.backward()
            self.optimizer.step()
            fit_loss = loss.detach().float()
        else:
            n = int(self.x_fit.shape[0])
            perm = torch.randperm(n, generator=self.generator, device=self.dev)
            fit_loss = torch.zeros((), dtype=torch.float32, device=self.dev)
            for start in range(0, n, self.batch_size):
                idx = perm[start:start + self.batch_size]
                with G.autocast(self.dev.type, self.precision):
                    loss = self._loss(self.x_fit[idx], self.y_fit[idx])
                self.optimizer.zero_grad()
                loss.backward()
                self.optimizer.step()
                fit_loss = fit_loss + loss.detach().float() * float(idx.numel())
            fit_loss = fit_loss / float(n)
        self.fit_losses[self.step] = fit_loss
        self.net.eval()
        with torch.no_grad():
            val = self._loss(self.x_held, self.y_held)
        self.val_losses[self.step] = val.detach().float()
        self.stop.update(val)
        self.step += 1

    def advance(self, until: Optional[int] = None) -> bool:
        """Runs steps until `until` (capped at max_steps) or the early stop. True when the run is finished (stopped
        early or at max_steps)."""
        G = _gpu()
        end = self.max_steps if until is None else min(self.max_steps, int(until))
        with G.numeric_mode(self.dev.type, self.deterministic):
            t0 = G.synced_clock(self.dev.type)
            while self.step < end and not self.done:
                chunk_end = min(end, self.step + self.sync_every)
                while self.step < chunk_end:
                    self.train_step()
                self.done = self.stop.all_done()
                if self.checkpoint_path is not None and self.checkpoint_every is not None \
                        and self.step - self._last_checkpoint >= self.checkpoint_every:
                    self.save_checkpoint(self.checkpoint_path)
            self.seconds += G.synced_clock(self.dev.type) - t0
        if self.checkpoint_path is not None and self._last_checkpoint != self.step:
            self.save_checkpoint(self.checkpoint_path)
        return self.finished()

    def finished(self) -> bool:
        return bool(self.done or self.step >= self.max_steps)

    # --- results ------------------------------------------------------------------------------------------------
    def best_step(self) -> int:
        return int(self.stop.best_step[0])

    def steps_run(self) -> int:
        return int(self.stop.steps_run[0])

    def best_val(self) -> float:
        return float(self.stop.best[0])

    def best_state(self) -> Dict[str, Any]:
        """CPU weights of the lowest held-out loss (nn.Sequential keys); the live weights when no step improved (all
        held-out losses NaN), as the earlier trainer kept them."""
        if self.best_step() > 0:
            tensors = self.stop.snap
        else:
            tensors = [p.detach() for p in self.net.parameters()]
        return {n: t.detach().to("cpu").clone() for n, t in zip(self.names, tensors)}

    def export(self, out_dir: Any, name: Optional[str] = None) -> Path:
        onnx_path = Path(out_dir) / (name or f"node_net_seed{self.seed}.onnx")
        _export_onnx(self.best_state(), self.hidden, self.n_nodes, onnx_path)
        return onnx_path

    def result(self, onnx_path: Any) -> Dict[str, Any]:
        import torch

        run = self.steps_run()
        losses = self.fit_losses[:max(run, 1)].to("cpu")
        return {"onnx": str(onnx_path), "parameters": self.parameters, "first_loss": float(losses[0]),
                "final_loss": float(losses[max(run, 1) - 1]), "best_step": self.best_step(), "steps_run": run,
                "val_loss": self.best_val(), "fit_rows": int(self.fit.size), "held_rows": int(self.held.size),
                "threads": int(torch.get_num_threads()), "torch_version": str(torch.__version__),
                "seed": self.seed, "split_seed": self.split_seed, "learning_rate": self.lr,
                "device": self.dev_info["device"], "device_name": self.dev_info["device_name"],
                "torch_build": self.dev_info["torch_build"], "cpu_fallback": bool(self.dev_info["cpu_fallback"]),
                "allow_cpu_env": bool(self.dev_info["allow_cpu_env"]), "precision": self.precision, "tf32": False,
                "deterministic": self.deterministic and self.dev.type == "cuda", "sync_every": self.sync_every,
                "batch_size": self.batch_size, "seconds": float(self.seconds),
                "checkpoints_written": self.checkpoints_written}

    # --- checkpoints --------------------------------------------------------------------------------------------
    def save_checkpoint(self, path: Any) -> Path:
        """Everything needed to resume: weights, Adam state, early-stop state (best weights included), step, fit
        losses, the minibatch generator. Written to a temporary file and renamed, so a crash leaves the previous one."""
        import torch

        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        stop = self.stop.state_dict()
        state = {"format": CHECKPOINT_FORMAT, "seed": self.seed, "split_seed": self.split_seed, "step": self.step,
                 "done": self.done, "learning_rate": self.lr, "precision": self.precision, "seconds": self.seconds,
                 "hidden": list(self.hidden), "n_nodes": self.n_nodes, "rows": int(self.fit.size + self.held.size),
                 "net": {n: p.detach().to("cpu") for n, p in self.net.named_parameters()},
                 "best_net": self.best_state(), "optimizer": self.optimizer.state_dict(),
                 "stop": {k: ([t.to("cpu") for t in v] if isinstance(v, list) else
                              (v.to("cpu") if hasattr(v, "to") else v)) for k, v in stop.items()},
                 "fit_losses": self.fit_losses[:self.step].to("cpu"),
                 "val_losses": self.val_losses[:self.step].to("cpu"),
                 "generator": None if self.generator is None else self.generator.get_state()}
        tmp = path.with_name(path.name + ".tmp")
        torch.save(state, tmp)
        os.replace(tmp, path)
        self.checkpoints_written += 1
        self._last_checkpoint = self.step
        return path

    @classmethod
    def from_checkpoint(cls, path: Any, features: Any, node_labels: Any, *, cfg: Dict[str, Any],
                        device: Optional[Dict[str, Any]] = None, checkpoint_path: Any = None,
                        checkpoint_every: Optional[int] = None) -> "NodeNetRun":
        """Resumes the run saved at `path` (same data, same cfg). Continuing it gives the result of the uninterrupted
        run on the same device."""
        import torch

        state = torch.load(str(path), map_location="cpu", weights_only=True)
        if int(state.get("format", 0)) != CHECKPOINT_FORMAT:
            raise ValueError(f"{path}: checkpoint format {state.get('format')} is not {CHECKPOINT_FORMAT}")
        x_np, y_np = _check_inputs(features, node_labels)
        if int(state["n_nodes"]) != int(y_np.shape[1]) or list(state["hidden"]) != [int(w) for w in cfg["hidden"]] \
                or int(state["rows"]) != int(x_np.shape[0]):
            raise ValueError(f"{path}: checkpoint shape does not match the data or cfg")
        run = cls(features, node_labels, seed=int(state["seed"]), cfg=cfg, split_seed=int(state["split_seed"]),
                  init_state=state["net"], learning_rate=float(state["learning_rate"]), device=device,
                  precision=str(state["precision"]), checkpoint_path=checkpoint_path, checkpoint_every=checkpoint_every)
        run.optimizer.load_state_dict(state["optimizer"])
        run.stop.load_state_dict(state["stop"])
        run.step, run.done, run.seconds = int(state["step"]), bool(state["done"]), float(state["seconds"])
        run.fit_losses[:run.step] = state["fit_losses"].to(run.dev)
        run.val_losses[:run.step] = state["val_losses"].to(run.dev)
        if run.generator is not None and state["generator"] is not None:
            run.generator.set_state(state["generator"])
        run._last_checkpoint = run.step
        return run


def train_bf16_checked(features: Any, node_labels: Any, *, seed: int, cfg: Dict[str, Any],
                       device: Dict[str, Any]) -> Tuple[NodeNetRun, Dict[str, Any]]:
    """The BF16 quality check: FP32 and BF16 runs from the same init for bf16_check_steps steps; BF16 is kept when
    its best held-out loss is finite and at most bf16_tolerance (relative) above FP32's; otherwise the FP32 run is kept.
    The kept run continues from where it is (nothing is retrained); the other run's seconds are reported."""
    steps = int(cfg.get("bf16_check_steps", BF16_CHECK_STEPS))
    tol = float(cfg.get("bf16_tolerance", BF16_TOLERANCE))
    ref = NodeNetRun(features, node_labels, seed=seed, cfg=cfg, device=device, precision="fp32")
    ref.advance(steps)
    low = NodeNetRun(features, node_labels, seed=seed, cfg=cfg, device=device, precision="bf16")
    low.advance(steps)
    r, b = ref.best_val(), low.best_val()
    gap = (b - r) / max(abs(r), 1e-12) if math.isfinite(b) and math.isfinite(r) else float("inf")
    accepted = bool(math.isfinite(b) and gap <= tol)
    kept, other = (low, ref) if accepted else (ref, low)
    check = {"steps": steps, "tolerance": tol, "fp32_val_loss": r, "bf16_val_loss": b, "relative_gap": float(gap),
             "accepted": accepted, "discarded_seconds": float(other.seconds)}
    return kept, check


def train_node_net(features: Any, node_labels: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """Trains on the fit rows of split_holdout(P, seed, cfg["val_fraction"]) and stops early on the held-out rows.

    features (P, 5) float32 (camera_features), node_labels (P, N) bool (node_labels of the group labels). cfg keys: hidden
    (list of widths), learning_rate, max_steps, patience (steps without a better held-out loss), val_fraction, threads;
    optional: precision ("fp32" default, "bf16" with bf16_check_steps / bf16_tolerance), batch_size (None: full batch),
    sync_every (50), deterministic (True), device ("cuda" default; see gpu_train.resolve_device).
    The state with the lowest held-out loss is kept and exported to out_dir/node_net_seed{seed}.onnx.
    Returns {"onnx", "parameters", "first_loss", "final_loss", "best_step", "steps_run", "val_loss", "fit_rows",
    "held_rows", "threads", "torch_version"} plus the run record: "seed", "split_seed", "learning_rate", "device",
    "device_name", "torch_build", "cpu_fallback", "allow_cpu_env", "precision", "tf32", "deterministic", "sync_every",
    "batch_size", "seconds" (training, device-synced), "export_seconds", "checkpoints_written", "bf16_check".
    """
    _check_inputs(features, node_labels)
    G = _gpu()
    device = G.resolve_device(cfg.get("device"))
    check = None
    if str(cfg.get("precision", "fp32")) == "bf16":
        run, check = train_bf16_checked(features, node_labels, seed=int(seed), cfg=cfg, device=device)
    else:
        run = NodeNetRun(features, node_labels, seed=int(seed), cfg=cfg, device=device)
    run.advance()
    t0 = G.synced_clock("cpu")
    onnx_path = run.export(out_dir)
    res = run.result(onnx_path)
    res["export_seconds"] = float(G.synced_clock("cpu") - t0)
    res["bf16_check"] = check
    return res


def train_node_nets_stacked(features: Any, node_labels: Any, *, seeds: Sequence[int], cfg: Dict[str, Any],
                            out_dir: Any) -> List[Dict[str, Any]]:
    """train_node_net for several seeds in one process and one stacked network pass (gpu_train.train_stacked_mlps).

    Each seed keeps its own split (split_holdout(P, seed)), positive weights, init and early stop; its network is
    exported to out_dir/node_net_seed{seed}.onnx and its result has train_node_net's keys ("seconds" is the shared
    wall time of the whole pass, also in "stacked_seconds", with "stacked_models"). Full batch, FP32 or BF16 autocast
    (no BF16 check here: use train_node_net for that). Equal to separate train_node_net runs up to float rounding
    (see gpu_train's docstring)."""
    import torch

    x_np, y_np = _check_inputs(features, node_labels)
    seeds = [int(s) for s in seeds]
    if not seeds:
        raise ValueError("seeds must not be empty")
    G = _gpu()
    torch.set_num_threads(int(cfg["threads"]))
    device = G.resolve_device(cfg.get("device"))
    vf = float(cfg["val_fraction"])
    splits = [split_holdout(x_np.shape[0], s, vf) for s in seeds]
    fit_rows = np.stack([f for f, _ in splits])
    held_rows = np.stack([h for _, h in splits])
    y_f = y_np.astype(np.float32)
    pos_weight = np.stack([_pos_weight(y_f[f]) for f, _ in splits])
    precision = str(cfg.get("precision", "fp32"))
    hidden = [int(w) for w in cfg["hidden"]]
    out = G.train_stacked_mlps(x_np, y_f, fit_rows, held_rows, seeds=seeds, hidden=hidden,
                               learning_rate=float(cfg["learning_rate"]), max_steps=int(cfg["max_steps"]),
                               patience=int(cfg["patience"]), loss="bce", pos_weight=pos_weight, device=device,
                               sync_every=int(cfg.get("sync_every", SYNC_EVERY)), precision=precision,
                               deterministic=bool(cfg.get("deterministic", True)))
    results = []
    n_nodes = int(y_np.shape[1])
    for (fit, held), model in zip(splits, out["models"]):
        onnx_path = Path(out_dir) / f"node_net_seed{model['seed']}.onnx"
        _export_onnx(model["state_dict"], hidden, n_nodes, onnx_path)
        parameters = int(sum(int(t.numel()) for t in model["state_dict"].values()))
        results.append({"onnx": str(onnx_path), "parameters": parameters, "first_loss": model["first_loss"],
                        "final_loss": model["final_loss"], "best_step": model["best_step"],
                        "steps_run": model["steps_run"], "val_loss": model["val_loss"], "fit_rows": int(fit.size),
                        "held_rows": int(held.size), "threads": int(torch.get_num_threads()),
                        "torch_version": str(torch.__version__), "seed": model["seed"], "split_seed": model["seed"],
                        "learning_rate": float(cfg["learning_rate"]), "device": out["device"],
                        "device_name": out["device_name"], "torch_build": out["torch_build"],
                        "cpu_fallback": out["cpu_fallback"], "allow_cpu_env": bool(device["allow_cpu_env"]),
                        "precision": precision, "tf32": False,
                        "deterministic": bool(cfg.get("deterministic", True)) and out["device"] == "cuda",
                        "sync_every": out["sync_every"], "batch_size": None, "seconds": out["seconds"],
                        "stacked_seconds": out["seconds"], "stacked_models": len(seeds), "bf16_check": None})
    return results


RETRY_DEFAULTS: Dict[str, Any] = {
    "precheck_steps": 300,      # steps of the cheap pre-check before the full train
    "precheck_min_gain": 0.0,   # pre-check fails when (first held-out loss - best) / first is below this
    "precheck_usable": False,   # also call usable() on the pre-check's best network (exported to precheck/)
    "warm_start": "lower_lr",   # "lower_lr" | "next_seed" | "fresh" (see fit_node_net_with_retries)
    "lr_factor": 0.5,           # lower_lr: learning rate x lr_factor per retry
    "max_retries": None,        # None: len(attempt_seeds) - 1; never more than that, never more than MAX_RETRIES_CAP
    "checkpoint_every": 100,    # steps between checkpoints (rounded up to sync_every)
}
MAX_RETRIES_CAP = 10


def _precheck_reason(run: NodeNetRun, min_gain: float) -> str:
    """'' when the pre-check passes: finite held-out loss that improved after the first step by at least min_gain."""
    best = run.best_val()
    if not math.isfinite(best):
        return "pre-check: held-out loss is not finite"
    if run.best_step() <= 1:
        return "pre-check: held-out loss never improved after the first step"
    first = float(run.val_losses[0].to("cpu"))
    if min_gain > 0 and math.isfinite(first) and first > 0 and (first - best) / first < min_gain:
        return f"pre-check: held-out loss gain below {min_gain:g} of the first step's"
    return ""


def fit_node_net_with_retries(features: Any, node_labels: Any, *, attempt_seeds: Sequence[int], cfg: Dict[str, Any],
                            out_dir: Any, usable: Optional[Callable[[Dict[str, Any]], str]] = None,
                            retry: Optional[Dict[str, Any]] = None,
                            log: Optional[Callable[[str], None]] = print) -> Dict[str, Any]:
    """train_node_net with a cheap pre-check, per-step-window checkpoints and warm-started retries (no restart from
    scratch). For flows that retry a network that is not usable (ideas 134-136); no flow calls it yet.

    attempt_seeds: the caller's fixed list (first = the seed itself); usable(res) -> '' when usable, else the reason
    (res has train_node_net's keys; held rows for a check are split_holdout(P, res["split_seed"], val_fraction) - NOT
    res["seed"], which differs in next_seed mode). retry: RETRY_DEFAULTS overrides.
    Each attempt: (1) pre-check: precheck_steps steps, then finite / improving held-out loss (and usable() on the
    pre-check network when precheck_usable); a failed pre-check ends the attempt there; (2) the full train CONTINUES the
    same run (no restart; identical to an uninterrupted train_node_net), checkpointed to attempt*/checkpoint.pt;
    (3) usable(res). A failed attempt hands its checkpoint's best weights to the next attempt:
      lower_lr  (default) same seed and split, learning rate x lr_factor per retry, Adam restarted at the best weights;
      next_seed next seed of the list for the init-independent draws (minibatch order), the FIRST attempt's split kept,
                Adam restarted at the best weights. In full-batch mode this only differs from lower_lr by the rate;
                the first split is kept because a new split's held rows were fit rows of the warm-start weights
                (the held-out loss and tau would be optimistic);
      fresh     the next seed's init and split from scratch (today's 134-136 retries, plus the pre-check).
    Retries are capped by max_retries, len(attempt_seeds) - 1 and MAX_RETRIES_CAP. Every attempt is logged (log() and
    out_dir/retry_log.jsonl). Returns {"usable", "result" (the kept res or None), "kept_attempt", "attempts", "log"}.
    """
    opts = dict(RETRY_DEFAULTS)
    opts.update(retry or {})
    seeds = [int(a) for a in attempt_seeds]
    if not seeds:
        raise ValueError("attempt_seeds must not be empty")
    mode = str(opts["warm_start"])
    if mode not in ("lower_lr", "next_seed", "fresh"):
        raise ValueError(f"warm_start must be lower_lr, next_seed or fresh, got {mode!r}")
    cap = len(seeds) - 1 if opts["max_retries"] is None else min(int(opts["max_retries"]), len(seeds) - 1)
    cap = max(0, min(cap, MAX_RETRIES_CAP))
    _check_inputs(features, node_labels)
    import torch

    G = _gpu()
    device = G.resolve_device(cfg.get("device"))
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "retry_log.jsonl"
    lr0 = float(cfg["learning_rate"])
    attempts: List[Dict[str, Any]] = []
    prev_ckpt: Optional[Path] = None

    def note(rec: Dict[str, Any]) -> None:
        attempts.append(rec)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
        if log is not None:
            log(f"  attempt {rec['attempt']} (seed {rec['seed']}, split {rec['split_seed']}, lr {rec['learning_rate']:g}, "
                f"{rec['warm_start']}): {rec['stage']} {'usable' if not rec['reason'] else rec['reason']}")

    for i in range(cap + 1):
        seed_i = seeds[i]
        warm = "none"
        init_state = None
        split_i, lr_i = seed_i, lr0
        if i > 0 and mode != "fresh" and prev_ckpt is not None and prev_ckpt.is_file():
            init_state = torch.load(str(prev_ckpt), map_location="cpu", weights_only=True)["best_net"]
            warm = f"{mode} from {prev_ckpt.parent.name}"
            split_i = seeds[0]
            if mode == "lower_lr":
                seed_i, lr_i = seeds[0], lr0 * float(opts["lr_factor"]) ** i
        folder = out / f"attempt{i}_seed{seed_i}"
        ckpt = folder / "checkpoint.pt"
        run = NodeNetRun(features, node_labels, seed=seed_i, cfg=cfg, split_seed=split_i, init_state=init_state,
                         learning_rate=lr_i, device=device, checkpoint_path=ckpt,
                         checkpoint_every=int(opts["checkpoint_every"]))
        base = {"attempt": i, "seed": seed_i, "split_seed": split_i, "learning_rate": lr_i, "warm_start": warm,
                "checkpoint": str(ckpt)}
        run.advance(int(opts["precheck_steps"]))
        reason = _precheck_reason(run, float(opts["precheck_min_gain"]))
        if not reason and opts["precheck_usable"] and usable is not None and not run.finished():
            pre_onnx = run.export(folder / "precheck")
            reason = usable(run.result(pre_onnx))
            reason = f"pre-check: {reason}" if reason else ""
        if reason:
            note({**base, "stage": "precheck", "reason": reason, "steps_run": run.steps_run(),
                  "val_loss": run.best_val(), "seconds": run.seconds})
            prev_ckpt = ckpt
            continue
        run.advance()
        t0 = G.synced_clock("cpu")
        res = run.result(run.export(folder))
        res["export_seconds"] = float(G.synced_clock("cpu") - t0)
        res["bf16_check"] = None
        reason = usable(res) if usable is not None else ""
        note({**base, "stage": "full", "reason": reason, "steps_run": res["steps_run"], "val_loss": res["val_loss"],
              "seconds": res["seconds"], "onnx": res["onnx"]})
        if not reason:
            return {"usable": True, "result": res, "kept_attempt": i, "attempts": attempts, "log": str(log_path)}
        prev_ckpt = ckpt
    return {"usable": False, "result": None, "kept_attempt": None, "attempts": attempts, "log": str(log_path)}


_SESSIONS: Dict[str, Any] = {}


def _session(onnx_path: Any) -> Any:
    """One inference session per file, built on first use, so a timed call holds no session setup."""
    key = str(onnx_path)
    if key not in _SESSIONS:
        import onnxruntime as ort

        options = ort.SessionOptions()
        # Owner 2026-11-16 (runs must be faster): the intra-op thread count is NOSP_ORT_THREADS (default 1, the
        # recorded runs' setting). The main session sets it for untimed stages; a timed per-view call keeps 1 unless
        # the run's record says otherwise. Logged in owner_decisions item 61.
        options.intra_op_num_threads = max(1, int(os.environ.get("NOSP_ORT_THREADS", "1") or "1"))
        options.inter_op_num_threads = 1
        _SESSIONS[key] = ort.InferenceSession(key, options, providers=["CPUExecutionProvider"])
    return _SESSIONS[key]


def predict_keep(onnx_path: Any, features: Any) -> np.ndarray:
    """float32 (V, N) keep probabilities from the exported graph, CPU provider, one thread, in input order. The session is
    built once per file (_session), so the flow's perf_counter around a single-view call times the inference only."""
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {N_FEATURES}) array, got {x.shape}")
    out = _session(onnx_path).run(["keep_prob"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1)
