"""
Idea 177: Model 1 trained on the near-view split, on the GPU, with the early stop fixed.

The model and the loss are idea 22's, called from tools/training and never copied:
  * the network is `nosp_train.model1_architecture.Model1ResMLP` (128 x 4, 4 Fourier bands, offset head on the
    whole interval (0, 1)): the one network body behind idea 22's `model_from_config`;
  * the objective is `nosp_train.losses.composite_model1_loss` in the "expected_cost" configuration (offset
    SmoothL1 to bestT + E[C] / C_best + masked depth + split-mode cross-entropy): the one definition that idea
    22's `model1.compute_loss` maps onto.
`nosp_train.model1`, `nosp_train.experiment` and `nosp_train.model1_cli` are NOT imported: the integrity check
scans every tools module a flow imports, and those three hold random draws (seeding, a synthetic smoke set, the
export's random dummy input) outside its baseline. So three thin pieces of theirs are written out here, each
pinned to the original by a unit test (tests/test_train_near_view.py): the config reading, the split-mode label,
and the ONNX export contract. What is new is the loop:

  * GPU only. The device comes from playground/_shared/gpu_train.py `resolve_device()`; anything but CUDA is
    refused here (`require_cuda`), and NOSP_ALLOW_CPU_TRAIN (the shared helper's CPU switch) is refused too.
    There is no CPU fallback: the process exits 7 and the flow ends ERROR.
  * The whole dataset sits on the GPU as tensors (4,800 training views x 153 costs). Each epoch gathers its
    shuffled rows once; a batch is a slice of that (no per-step gather, nothing read from the host).
  * Every epoch's seconds are recorded (the device is already waited for by the validation value), so a quick
    run's full-run estimate can leave out the start-up of the first epoch (`steady_step_seconds`).
  * The idea's own training / validation views (split.json). Validation views come from the same near region as
    the test views, and are never tested.
  * Early stop (the fault found in idea 22: seed 7 kept epoch 1 of 31, seed 1337 kept epoch 11 of 41):
      - no epoch before `min_epochs` can be kept or can stop the run;
      - the signal is the mean of the last `window` validation values, not one value;
      - the run stops when that mean has not improved for `patience` epochs, or at `max_epochs`.
    The kept weights are those of the epoch whose smoothed value is the lowest (the last epoch of its window).
  * Beside it, from the same run: the weights after `max_epochs` with no selection at all (idea 56's way). The
    run therefore always trains to `max_epochs`; the early-stop arm is the snapshot it would have stopped with.

Both arms are exported to ONNX (the deployed format) bound to the dataset's sha256.

Random draws (seeds, epoch order) are in functions named train* only (repo rule 9). torch is imported inside the
functions, so the early-stop rule and the device check import with the standard library alone.

  python train_near_view.py --dataset D.nospds --split split.json --config model1_near_view.yaml \
         --seeds 1337,2024 --out-dir OUT [--min-epochs N --window N --patience N --max-epochs N]
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

_SCRIPTS = Path(__file__).resolve().parent
_PLAYGROUND = _SCRIPTS.parents[1]
_REPO = _PLAYGROUND.parent
for _p in (str(_PLAYGROUND / "_shared"), str(_REPO / "tools" / "training")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

ALLOW_CPU_ENV = "NOSP_ALLOW_CPU_TRAIN"
DEVICE_ENV = "NOSP_TRAIN_DEVICE"
EXIT_CPU_REFUSED = 7
ARM_EARLY, ARM_FIXED = "early", "fixed"
CPU_RULE = "no CPU training, ever (owner rule 2026-11-18)"


class CpuTrainingRefused(RuntimeError):
    """Training was asked to run anywhere but on CUDA."""


# -- the device rule -----------------------------------------------------------------------------------------

def refuse_cpu_env(environ: Optional[Mapping[str, str]] = None) -> None:
    """NOSP_ALLOW_CPU_TRAIN (non-empty, not 0) or NOSP_TRAIN_DEVICE=cpu ends the start: this idea never trains
    on the CPU, not even when the shared helper would allow it."""
    env = os.environ if environ is None else environ
    allow = str(env.get(ALLOW_CPU_ENV, "")).strip()
    if allow and allow != "0":
        raise CpuTrainingRefused(f"{ALLOW_CPU_ENV}={allow} is set; {CPU_RULE}. Unset it.")
    if str(env.get(DEVICE_ENV, "")).strip().lower() == "cpu":
        raise CpuTrainingRefused(f"{DEVICE_ENV}=cpu is set; {CPU_RULE}. Unset it.")


def require_cuda(record: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """A device record (gpu_train.resolve_device) must be CUDA with no CPU fallback; anything else is refused."""
    rec = dict(record or {})
    if rec.get("device") != "cuda" or rec.get("cpu_fallback"):
        raise CpuTrainingRefused(f"training device is {rec.get('device')!r} (cpu_fallback {bool(rec.get('cpu_fallback'))}); "
                                 f"{CPU_RULE}")
    return rec


def training_device(environ: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """The CUDA device record, or CpuTrainingRefused. gpu_train.resolve_device raises when CUDA is missing."""
    refuse_cpu_env(environ)
    import gpu_train as GT  # type: ignore

    try:
        record = GT.resolve_device("cuda")
    except RuntimeError as exc:
        raise CpuTrainingRefused(f"{exc} ({CPU_RULE})") from exc
    return require_cuda(record)


# -- the early-stop rule -------------------------------------------------------------------------------------

@dataclass(frozen=True)
class StopRule:
    min_epochs: int = 60
    window: int = 5
    patience: int = 30
    max_epochs: int = 200

    def problems(self) -> List[str]:
        out = []
        if self.window < 1:
            out.append("window must be at least 1")
        if self.min_epochs < 1:
            out.append("min_epochs must be at least 1 (an early stop with no minimum is idea 22's fault)")
        if self.patience < 1:
            out.append("patience must be at least 1")
        if self.max_epochs < max(self.min_epochs, self.window):
            out.append(f"max_epochs {self.max_epochs} is below min_epochs {self.min_epochs} or the window "
                       f"{self.window}: no epoch could ever be kept")
        return out


class SmoothedEarlyStop:
    """Feed one validation value per epoch with update(); lower is better.

    smoothed value of epoch e = mean of the validation values of epochs e-window+1 .. e.
    An epoch is eligible when e >= min_epochs and a full window exists. Among eligible epochs the lowest smoothed
    value is the best; `stale` counts eligible epochs since the best. The run stops after the epoch where
    stale >= patience, or at max_epochs. After the stop nothing changes (the caller may go on training for the
    fixed-epochs arm and keep calling update; it is ignored)."""

    def __init__(self, rule: StopRule):
        bad = rule.problems()
        if bad:
            raise ValueError("; ".join(bad))
        self.rule = rule
        self.values: List[float] = []
        self.smoothed: List[Optional[float]] = []
        self.best = math.inf
        self.best_epoch = 0
        self.stale = 0
        self.stop_epoch = 0

    @property
    def stopped(self) -> bool:
        return self.stop_epoch > 0

    def update(self, value: float) -> bool:
        """Record this epoch's validation value. True when this epoch is the new best (snapshot the weights)."""
        if self.stopped:
            return False
        self.values.append(float(value))
        epoch = len(self.values)
        r = self.rule
        window = self.values[-r.window:]
        smooth = sum(window) / len(window) if len(window) == r.window else None
        self.smoothed.append(smooth)
        improved = False
        if smooth is not None and epoch >= r.min_epochs:
            improved = math.isfinite(smooth) and smooth < self.best
            if improved:
                self.best, self.best_epoch, self.stale = smooth, epoch, 0
            else:
                self.stale += 1
        if self.stale >= r.patience or epoch >= r.max_epochs:
            self.stop_epoch = epoch
        return improved

    def describe(self) -> Dict[str, Any]:
        return {**asdict(self.rule), "best_epoch": self.best_epoch, "stop_epoch": self.stop_epoch,
                "best_smoothed": self.best if math.isfinite(self.best) else None}


def stop_rule_from(optim: Mapping[str, Any], overrides: Optional[Mapping[str, Optional[int]]] = None) -> StopRule:
    """The rule of a config's `optim` section (min_epochs, smooth_window, patience, epochs), with CLI overrides."""
    o = dict(overrides or {})
    def pick(name: str, key: str) -> int:
        return int(o[name]) if o.get(name) is not None else int(optim[key])
    return StopRule(min_epochs=pick("min_epochs", "min_epochs"), window=pick("window", "smooth_window"),
                    patience=pick("patience", "patience"), max_epochs=pick("max_epochs", "epochs"))


# -- data ----------------------------------------------------------------------------------------------------

VIEW_DEPTH_MODE = 3                 # nosp_train.model1.VIEW_DEPTH_MODE
EXPORT_INPUT_NAME = "camera_pose"   # nosp_train.model1_cli.EXPORT_INPUT_NAME
EXPORT_OUTPUT_NAMES = ("axis_logits", "split_offset", "view_depth_distance", "mode_logits")  # ...EXPORT_OUTPUT_NAMES
ONNX_OPSET_VERSION = 17             # nosp_train.model1_cli.ONNX_OPSET_VERSION
POSE_FEATURES_7 = "p_hat_quat7"     # nosp_train.model1_cli.POSE_FEATURES_7
LOSS_KIND = "expected_cost"         # the only objective this trainer configures (idea 22's)


def load_config(path: Path) -> Dict[str, Any]:
    """The idea's YAML (the shared experiment format, idea 22's keys). Only what this trainer supports is
    accepted: a resmlp, the expected_cost objective, the in-graph Fourier lift."""
    import yaml

    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path} must hold a YAML mapping")
    for section in ("model", "loss", "encoding", "data", "optim"):
        if not isinstance(raw.get(section), dict):
            raise ValueError(f"{path}: section {section!r} is missing")
    if raw["model"].get("kind") != "resmlp":
        raise ValueError(f"model.kind must be resmlp, got {raw['model'].get('kind')!r}")
    if raw["loss"].get("kind") != LOSS_KIND:
        raise ValueError(f"loss.kind must be {LOSS_KIND} (idea 22's objective), got {raw['loss'].get('kind')!r}")
    if raw["optim"].get("monitor") != "val_expected_cost_ratio":
        raise ValueError("optim.monitor must be val_expected_cost_ratio (the stop signal this trainer computes)")
    return raw


def fourier_bands(config: Mapping[str, Any]) -> int:
    """The Fourier band count of the graph, as nosp_train.model1.model_from_config reads it."""
    enc = config["encoding"]
    return int(enc["L"]) if bool(enc["enabled"]) and not bool(enc.get("ablation", False)) else 0


def build_model(config: Mapping[str, Any]) -> Any:
    """The network of nosp_train.model1.model_from_config (SplitResMLP is this class with these arguments)."""
    from nosp_train.model1_architecture import Model1ResMLP  # type: ignore

    m = config["model"]
    return Model1ResMLP(input_dim=7, hidden_width=int(m["hidden_width"]), depth=int(m["depth"]),
                        fourier_bands=fourier_bands(config), include_raw=True, num_axes=3, offset_min=0.0, offset_max=1.0)


def view_depth_mode_label(records: Any) -> Any:
    """Which family won each view: 3 when the view-aligned family's headroom beats the axis family's (both
    finite, strictly), else bestAxis. The rule of nosp_train.model1.view_depth_mode_label, pinned by a test."""
    import numpy as np

    out = np.asarray(records["bestAxis"], dtype=np.int64).copy()
    view_room = np.asarray(records["viewDepthHeadroomPct"], dtype=np.float64)
    axis_room = np.asarray(records["headroomPct"], dtype=np.float64)
    out[np.isfinite(view_room) & np.isfinite(axis_room) & (view_room > axis_room)] = VIEW_DEPTH_MODE
    return out


def batch_loss(config: Mapping[str, Any], outputs: Sequence[Any], batch: Mapping[str, Any]) -> Any:
    """The training objective of one batch: the shared composite in idea 22's "expected_cost" configuration,
    exactly the arguments nosp_train.model1.compute_loss passes for that kind (pinned by a test)."""
    from nosp_train import losses as L  # type: ignore

    logits, offset, depth_t, mode_logits = outputs
    loss_cfg = config["loss"]
    total, _terms = L.composite_model1_loss(
        logits, offset, axis_hard_target=None, axis_soft_target=None, offset_target=batch["offset"].reshape(-1, 1),
        depth_pred=depth_t, depth_target=batch["depth"].reshape(-1), mode_logits=mode_logits,
        mode_target=batch["mode"].reshape(-1).long(), costs=batch["costs"], c_best=batch["best_cost"].reshape(-1),
        lambda_offset=float(loss_cfg["lambda_offset"]), lambda_depth=float(loss_cfg.get("lambda_depth", 1.0)),
        lambda_mode=float(loss_cfg.get("lambda_mode", 1.0)))
    return total


def load_arrays(dataset: Path, train_views: Sequence[int]) -> Dict[str, Any]:
    """The dataset as numpy arrays in view order, with the pose normalization of the TRAINING views only.
    Checked: view ids are row numbers, 153 costs per view."""
    import numpy as np
    from dataset_preprocessor import CANDIDATE_COUNT, compute_norm_stats, normalize_poses, read_dataset  # type: ignore

    _header, records = read_dataset(Path(dataset))
    if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
        raise ValueError("the dataset's view ids are not its row numbers")
    costs = np.asarray(records["costVector"], np.float32)
    if costs.shape[1] != CANDIDATE_COUNT:
        raise ValueError(f"the cost vector has {costs.shape[1]} cells, expected {CANDIDATE_COUNT}")
    rows = np.asarray(train_views, np.int64)
    if not len(rows) or rows.min() < 0 or rows.max() >= len(records):
        raise ValueError(f"{len(rows)} training views for a dataset of {len(records)} views")
    stats = compute_norm_stats(records[rows])
    return {"pose": normalize_poses(records, stats), "costs": costs,
            "axis": np.asarray(records["bestAxis"], np.int64),
            "offset": np.asarray(records["bestT"], np.float32).reshape(-1, 1),
            "best_cost": np.asarray(records["bestCost"], np.float32),
            "depth": np.asarray(records["viewDepthBestT"], np.float32),
            "mode": view_depth_mode_label(records), "stats": stats, "views": len(records)}


BATCH_KEYS = ("pose", "costs", "axis", "offset", "best_cost", "depth", "mode")
LOSS_KEYS = ("pose", "costs", "offset", "best_cost", "depth", "mode")  # what batch_loss reads; "axis" is not used


def steps_per_epoch(train_views: int, batch_size: int) -> int:
    return max(1, math.ceil(int(train_views) / max(1, int(batch_size))))


def steady_step_seconds(runs: Sequence[Mapping[str, Any]], batch_size: int) -> Dict[str, Any]:
    """Seconds of one training step once the process is warm, from the trainer's records (result.json rows).

    With per-epoch seconds: the median over every seed's epochs but its first (the first epoch of a seed holds
    the start-up: lazy imports, CUDA kernels, the first allocations), each divided by its steps. A record without
    per-epoch seconds, or with one epoch only, falls back to the fastest seed's whole time per step, which still
    holds start-up: an upper figure, and marked so. An epoch's validation pass is counted into its steps' time."""
    steady: List[float] = []
    whole: List[float] = []
    for run in runs:
        steps = int(run.get("steps_per_epoch") or steps_per_epoch(run["train_views"], batch_size))
        epochs = max(1, int(run["epochs_run"]))
        whole.append(float(run["seconds"]) / (epochs * steps))
        steady += [float(sec) / steps for sec in list(run.get("epoch_seconds") or [])[1:]]
    if steady:
        steady.sort()
        mid = len(steady) // 2
        value = steady[mid] if len(steady) % 2 else 0.5 * (steady[mid - 1] + steady[mid])
        return {"step_seconds": value, "basis": "steady", "epochs_used": len(steady)}
    if not whole:
        raise ValueError("no training run to take a step time from")
    return {"step_seconds": min(whole), "basis": "whole_run_upper", "epochs_used": 0}


# -- training ------------------------------------------------------------------------------------------------

def train_one_seed(arrays: Mapping[str, Any], train_views: Sequence[int], val_views: Sequence[int], config: Any,
                   rule: StopRule, seed: int, device: Mapping[str, Any], *, fixed_arm: bool = True,
                   log: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """One seed, on CUDA. `config` is load_config()'s mapping (model, loss, encoding, data.batch_size, optim.lr,
    optim.weight_decay). Returns the two arms' weights (CPU state dicts) and the per-epoch history."""
    import numpy as np
    import torch
    import gpu_train as GT  # type: ignore  # resolve_device is called by training_device(); `device` is its record
    from nosp_train import losses as L  # type: ignore  # imported before the clock starts

    rec = require_cuda(device)
    dev = torch.device(rec["device"])
    say = log or (lambda text: print(text, flush=True))
    optim_cfg = config["optim"]
    batch_size = int(config["data"]["batch_size"])
    train_rows = torch.as_tensor(np.asarray(train_views, np.int64), device=dev)
    val_rows = torch.as_tensor(np.asarray(val_views, np.int64), device=dev)
    if not len(train_rows) or not len(val_rows):
        raise ValueError(f"{len(train_rows)} training and {len(val_rows)} validation views")
    if bool(torch.isin(val_rows, train_rows).any()):
        raise ValueError("a validation view is also a training view")

    with GT.numeric_mode(dev.type):
        # np.array copies: the dataset's arrays are read-only views, which torch warns about.
        data = {k: torch.as_tensor(np.array(arrays[k]), device=dev) for k in LOSS_KEYS}
        val = {k: v[val_rows] for k, v in data.items()}

        GT.train_seed_everything(int(seed))  # before the weights are drawn, as TrainingSession does
        model = build_model(config).to(dev)
        optimizer = torch.optim.AdamW(model.parameters(), lr=float(optim_cfg["lr"]),
                                      weight_decay=float(optim_cfg["weight_decay"]))
        scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(1, rule.max_epochs))
        order_gen = torch.Generator(device=dev)
        order_gen.manual_seed(int(seed))
        stopper = SmoothedEarlyStop(rule)
        best_state: Optional[Dict[str, Any]] = None
        history: List[Dict[str, Any]] = []
        n = int(len(train_rows))
        t0 = GT.synced_clock(dev.type)
        epoch_t0 = t0
        for epoch in range(1, rule.max_epochs + 1):
            model.train()
            order = train_rows[torch.randperm(n, generator=order_gen, device=dev)]
            shuffled = {k: v[order] for k, v in data.items()}  # one gather per epoch; batches are slices of it
            loss_sum = torch.zeros((), device=dev)
            for start in range(0, n, batch_size):
                batch = {k: v[start:start + batch_size] for k, v in shuffled.items()}
                optimizer.zero_grad(set_to_none=True)
                total = batch_loss(config, model.forward_with_mode(batch["pose"]), batch)
                total.backward()
                optimizer.step()
                loss_sum += total.detach() * len(batch["pose"])
            lr = float(optimizer.param_groups[0]["lr"])
            scheduler.step()

            # The stop signal: mean E[C] / C_best over the validation views (evaluate()'s expected_cost_ratio).
            model.eval()
            with torch.no_grad():
                logits, offset, _depth, _mode = model.forward_with_mode(val["pose"])
                per_axis = L.interpolated_offset_cost(val["costs"], offset, axis=None)
                expected = (torch.softmax(logits, dim=1) * per_axis).sum(dim=1) / val["best_cost"].clamp_min(1e-6)
                val_value = float(expected.mean())
            was_stopped = stopper.stopped
            if stopper.update(val_value):
                best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            smooth = stopper.smoothed[epoch - 1] if not was_stopped else None
            train_loss = float(loss_sum) / n  # reads the device: its queued work of this epoch is done here
            now = time.perf_counter()
            history.append({"epoch": epoch, "lr": lr, "train_loss": train_loss, "val_expected_cost_ratio": val_value,
                            "val_smoothed": smooth, "kept_epoch": stopper.best_epoch, "seconds": now - epoch_t0})
            epoch_t0 = now
            say(f"[train] seed {seed} epoch {epoch}/{rule.max_epochs} loss {history[-1]['train_loss']:.5f} "
                f"val {val_value:.5f} smoothed {'-' if smooth is None else format(smooth, '.5f')} "
                f"kept {stopper.best_epoch}" + (" (early stop reached)" if stopper.stopped and not was_stopped else ""))
            if stopper.stopped and not fixed_arm:
                break
        seconds = GT.synced_clock(dev.type) - t0

    if best_state is None or stopper.best_epoch < rule.min_epochs:
        raise RuntimeError(f"seed {seed}: no eligible epoch was ever kept (non-finite validation values?)")
    result = {"seed": int(seed), "state_early": {k: v.cpu() for k, v in best_state.items()},
              "state_fixed": ({k: v.detach().cpu() for k, v in model.state_dict().items()} if fixed_arm else None),
              "history": history, "stop": stopper.describe(), "epochs_run": len(history), "seconds": float(seconds),
              "device": rec["device"], "device_name": rec.get("device_name"), "torch_build": rec.get("torch_build"),
              "parameters": int(sum(p.numel() for p in model.parameters())),
              "model": {"hidden_width": int(model.hidden_width), "depth": int(model.depth),
                        "fourier_bands": int(model.fourier_bands), "include_raw": bool(model.encoder.include_raw),
                        "offset_min": float(model.offset_min), "offset_max": float(model.offset_max)},
              "train_views": n, "val_views": int(len(val_rows)), "batch_size": batch_size,
              "steps_per_epoch": steps_per_epoch(n, batch_size),
              "epoch_seconds": [round(float(h["seconds"]), 6) for h in history]}
    return result


def export_arm(state: Mapping[str, Any], shape: Mapping[str, Any], path: Path, dataset: Path, stats: Any,
               extra: Mapping[str, str]) -> str:
    """One arm's weights as an ONNX file under the Model 1 export contract (nosp_train.model1_cli.export_model1_onnx:
    input camera_pose (N, 7), outputs axis_logits, split_offset, view_depth_distance, mode_logits, opset 17,
    dynamic batch), bound to the dataset, checked by onnx.checker and the runtime's op whitelist. The tracing input
    is zeros (the original draws a random one; the graph does not depend on it). Returns the file's sha256."""
    import hashlib

    import onnx
    import torch
    from nosp_train.model1_architecture import Model1ResMLP  # type: ignore
    from onnx_provenance import identity_props, provenance_for_dataset, stamp_onnx  # type: ignore
    from onnx_validation import check_ops_supported  # type: ignore

    model = Model1ResMLP(input_dim=7, hidden_width=int(shape["hidden_width"]), depth=int(shape["depth"]),
                         fourier_bands=int(shape["fourier_bands"]), include_raw=bool(shape["include_raw"]),
                         offset_min=float(shape["offset_min"]), offset_max=float(shape["offset_max"]))
    model.load_state_dict(dict(state), strict=True)
    model.eval()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    axes = {name: {0: "batch_size"} for name in (EXPORT_INPUT_NAME, *EXPORT_OUTPUT_NAMES)}
    torch.onnx.export(model, torch.zeros(1, 7), str(path), input_names=[EXPORT_INPUT_NAME],
                      output_names=list(EXPORT_OUTPUT_NAMES), dynamic_axes=axes, opset_version=ONNX_OPSET_VERSION,
                      dynamo=False)
    pose_norm = {"nosp.pose_features": POSE_FEATURES_7,
                 "nosp.pose_norm_center": ",".join(repr(float(c)) for c in stats.center),
                 "nosp.pose_norm_radius": repr(float(stats.radius))}
    stamp_onnx(path, {**identity_props(), **provenance_for_dataset(dataset), **pose_norm,
                      **{k: str(v) for k, v in extra.items()}})
    onnx.checker.check_model(onnx.load(str(path)))
    check_ops_supported(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_history(path: Path, history: Sequence[Mapping[str, Any]]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(history[0].keys()))
        writer.writeheader()
        writer.writerows(history)


def train_all(dataset: Path, split_path: Path, config_path: Path, seeds: Sequence[int], out_dir: Path,
              overrides: Optional[Mapping[str, Optional[int]]] = None, fixed_arm: bool = True) -> Dict[str, Any]:
    """Every seed in one process (the dataset goes to the GPU once per seed, from host arrays read once)."""
    device = training_device()
    config = load_config(config_path)
    rule = stop_rule_from(config["optim"], overrides)
    bad = rule.problems()
    if bad:
        raise ValueError("; ".join(bad))
    split = json.loads(Path(split_path).read_text(encoding="utf-8"))
    arrays = load_arrays(dataset, split["train_views"])
    print(f"[train] device={device['device']} ({device.get('device_name')}) {device.get('torch_build')} "
          f"train views {len(split['train_views'])} val views {len(split['val_views'])} rule {asdict(rule)}", flush=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    arrays["stats"].save(out_dir / "norm_stats.json")
    runs = []
    for seed in seeds:
        got = train_one_seed(arrays, split["train_views"], split["val_views"], config, rule, int(seed), device,
                             fixed_arm=fixed_arm)
        seed_dir = out_dir / f"seed{seed}"
        seed_dir.mkdir(parents=True, exist_ok=True)
        write_history(seed_dir / "train_log.csv", got["history"])
        onnx: Dict[str, Dict[str, str]] = {}
        for arm, state in ((ARM_EARLY, got["state_early"]), (ARM_FIXED, got["state_fixed"])):
            if state is None:
                continue
            path = seed_dir / f"model_{arm}.onnx"
            sha = export_arm(state, got["model"], path, dataset, arrays["stats"],
                             {"nosp.idea177_arm": arm, "nosp.idea177_seed": str(seed)})
            onnx[arm] = {"onnx": str(path), "sha256": sha}
        record = {k: got[k] for k in ("seed", "stop", "epochs_run", "seconds", "device", "device_name", "torch_build",
                                      "parameters", "model", "train_views", "val_views", "batch_size",
                                      "steps_per_epoch", "epoch_seconds")}
        record["onnx"] = onnx
        (seed_dir / "result.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
        print(f"[train] seed {seed} done in {got['seconds']:.1f} s on {got['device']}: kept epoch "
              f"{got['stop']['best_epoch']}, early stop at epoch {got['stop']['stop_epoch']}, "
              f"{got['epochs_run']} epochs run", flush=True)
        runs.append(record)
    summary = {"device": device, "rule": asdict(rule), "norm_stats": str(out_dir / "norm_stats.json"), "runs": runs}
    (out_dir / "train_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="idea 177: train Model 1 on the near-view split (GPU only)")
    ap.add_argument("--dataset", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--seeds", required=True, help="comma-separated")
    ap.add_argument("--out-dir", type=Path, required=True)
    for name in ("min-epochs", "window", "patience", "max-epochs"):
        ap.add_argument(f"--{name}", type=int, default=None, help="override the config (quick runs)")
    ap.add_argument("--no-fixed-arm", action="store_true", help="stop at the early stop; no fixed-epochs arm")
    a = ap.parse_args(argv)
    seeds = [int(s) for s in str(a.seeds).split(",") if s.strip()]
    overrides = {"min_epochs": a.min_epochs, "window": a.window, "patience": a.patience, "max_epochs": a.max_epochs}
    started = time.time()
    try:
        train_all(a.dataset, a.split, a.config, seeds, a.out_dir, overrides, fixed_arm=not a.no_fixed_arm)
    except CpuTrainingRefused as exc:
        print(f"[train] REFUSED: {exc}", file=sys.stderr, flush=True)
        return EXIT_CPU_REFUSED
    except (ValueError, FileNotFoundError) as exc:
        print(f"[train] config or data error: {exc}", file=sys.stderr, flush=True)
        return 2
    print(f"[train] all {len(seeds)} seeds done in {time.time() - started:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
