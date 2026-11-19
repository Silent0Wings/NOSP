"""
Training experiment infrastructure (tools/training/nosp_train/experiment.py).

Config-driven, seeded, checkpointed training runs with structured metric
logs (tracker `training-experiment-infrastructure`):

  - yaml-configs      : one YAML file per experiment (model, loss, encoding,
                        split strategy, seed) -> ExperimentConfig.
  - full-seeding      : seeds Python, NumPy and Torch (+ deterministic cuDNN
                        flags) via seed_everything().
  - checkpointing     : best + last checkpoints carrying the config echo hash
                        and the dataset manifest hash (CheckpointStore).
  - metric-logging    : per-epoch CSV via MetricsLogger (optional TensorBoard
                        writer when torch + tensorboard are installed).

Done-when: any reported number can be regenerated from its run directory
alone — the run directory holds the resolved config echo (config.yaml), the
dataset manifest (manifest.json: sha256 + size + record count), every epoch
row (metrics.csv) and the checkpoint metadata.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import random
import struct
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import yaml

try:
    import torch
    TORCH_AVAILABLE = True
except ImportError:
    TORCH_AVAILABLE = False

MONITORS = ("val_expected_cost_ratio", "val_loss", "train_loss", "val_axis_accuracy")
LOSS_KINDS = ("soft_ce", "expected_cost", "hard_ce", "multi_task", "near_tie_ce")
MODEL_KINDS = ("resmlp", "lut")
SPLIT_STRATEGIES = ("interleaved", "cap_holdout")


# ---------------------------------------------------------------------------
# Config (yaml-configs)
# ---------------------------------------------------------------------------

def _defaults() -> Dict[str, Any]:
    return {
        "name": "experiment",
        "seed": 1337,
        "model": {"kind": "resmlp", "hidden_width": 128, "depth": 4, "fourier_L": 6},
        "loss": {"kind": "soft_ce", "tau": 0.5, "lambda_offset": 1.0},
        "encoding": {"enabled": True, "L": 6, "ablation": False},
        "split": {"strategy": "interleaved", "cap_threshold": 0.7},
        "data": {"dataset": "", "batch_size": 64, "distance_multiplier": 1.0,
                 "soft_label_tau": 0.5},
        "optim": {"lr": 1e-3, "weight_decay": 1e-4, "epochs": 100,
                  "patience": 20, "monitor": "val_expected_cost_ratio"},
        "logging": {"out_dir": "runs", "tensorboard": False},
    }


@dataclass
class ExperimentConfig:
    """Resolved experiment configuration (nested sections, validated)."""
    raw: Dict[str, Any] = field(default_factory=_defaults)

    # -- construction ------------------------------------------------------
    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "ExperimentConfig":
        cfg = _defaults()
        for key, value in d.items():
            if key in cfg and isinstance(cfg[key], dict) and isinstance(value, Mapping):
                cfg[key].update(value)
            elif key in cfg:
                cfg[key] = value
            else:
                raise ValueError(f"unknown config key: {key!r}")
        cfg["seed"] = int(cfg["seed"])
        obj = cls(raw=cfg)
        obj.validate()
        return obj

    @classmethod
    def load_yaml(cls, path: Union_str) -> "ExperimentConfig":
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, Mapping):
            raise ValueError(f"config file {path} must contain a YAML mapping")
        return cls.from_dict(data)

    def to_dict(self) -> Dict[str, Any]:
        return json.loads(json.dumps(self.raw))  # deep copy, JSON-safe

    def save_yaml(self, path: Union_str) -> None:
        Path(path).write_text(
            yaml.safe_dump(self.to_dict(), sort_keys=False), encoding="utf-8")

    # -- section access ----------------------------------------------------
    @property
    def name(self) -> str: return str(self.raw["name"])
    @property
    def seed(self) -> int: return int(self.raw["seed"])

    def section(self, name: str) -> Dict[str, Any]:
        return self.raw[name]

    # -- validation --------------------------------------------------------
    def validate(self) -> None:
        errors: List[str] = []
        r = self.raw
        if not str(r["name"]).strip():
            errors.append("name must be a non-empty string")
        if not isinstance(r["seed"], int) or r["seed"] < 0:
            errors.append("seed must be a non-negative integer")

        m = r["model"]
        if m["kind"] not in MODEL_KINDS:
            errors.append(f"model.kind must be one of {MODEL_KINDS}")
        if int(m["hidden_width"]) < 8:
            errors.append("model.hidden_width must be >= 8")
        if int(m["depth"]) < 1:
            errors.append("model.depth must be >= 1")
        if int(m["fourier_L"]) < 0:
            errors.append("model.fourier_L must be >= 0")

        loss = r["loss"]
        if loss["kind"] not in LOSS_KINDS:
            errors.append(f"loss.kind must be one of {LOSS_KINDS}")
        if not (float(loss["tau"]) > 0.0):
            errors.append("loss.tau must be > 0")
        if float(loss["lambda_offset"]) < 0.0:
            errors.append("loss.lambda_offset must be >= 0")

        enc = r["encoding"]
        if int(enc["L"]) < 0:
            errors.append("encoding.L must be >= 0")

        sp = r["split"]
        if sp["strategy"] not in SPLIT_STRATEGIES:
            errors.append(f"split.strategy must be one of {SPLIT_STRATEGIES}")
        if not (-1.0 <= float(sp["cap_threshold"]) <= 1.0):
            errors.append("split.cap_threshold must be in [-1, 1]")

        data = r["data"]
        if not isinstance(data["dataset"], str):
            errors.append("data.dataset must be a string path")
        if int(data["batch_size"]) < 1:
            errors.append("data.batch_size must be >= 1")
        if not (float(data["distance_multiplier"]) > 0.0):
            errors.append("data.distance_multiplier must be > 0")
        if not (float(data["soft_label_tau"]) > 0.0):
            errors.append("data.soft_label_tau must be > 0")

        opt = r["optim"]
        if not (float(opt["lr"]) > 0.0):
            errors.append("optim.lr must be > 0")
        if float(opt["weight_decay"]) < 0.0:
            errors.append("optim.weight_decay must be >= 0")
        if int(opt["epochs"]) < 1:
            errors.append("optim.epochs must be >= 1")
        if int(opt["patience"]) < 0:
            errors.append("optim.patience must be >= 0")
        if opt["monitor"] not in MONITORS:
            errors.append(f"optim.monitor must be one of {MONITORS}")

        log = r["logging"]
        if not isinstance(log["out_dir"], str) or not log["out_dir"].strip():
            errors.append("logging.out_dir must be a non-empty string path")

        if errors:
            raise ValueError("invalid experiment config:\n  - " + "\n  - ".join(errors))


# Late import alias kept tiny for type hints without circulars.
Union_str = Any  # str | Path (py3.9-safe alias)


# ---------------------------------------------------------------------------
# Seeding (full-seeding)
# ---------------------------------------------------------------------------

def seed_everything(seed: int, deterministic: bool = True) -> Dict[str, Any]:
    """
    Seed Python's `random`, NumPy's global RNG and (when installed) Torch —
    including deterministic cuDNN flags. Returns a report of what was
    seeded (echoed into the run manifest).
    """
    seed = int(seed)
    report: Dict[str, Any] = {"seed": seed, "python": True, "numpy": True,
                              "torch": False, "cudnn_deterministic": False}
    random.seed(seed)
    np.random.seed(seed)
    os.environ["PYTHONHASHSEED"] = str(seed)

    if TORCH_AVAILABLE:
        torch.manual_seed(seed)
        if torch.cuda.is_available():
            torch.cuda.manual_seed_all(seed)
        if deterministic:
            torch.backends.cudnn.deterministic = True
            torch.backends.cudnn.benchmark = False
            try:
                torch.use_deterministic_algorithms(True, warn_only=True)
            except (TypeError, AttributeError):
                pass
        report["torch"] = True
        report["cudnn_deterministic"] = deterministic
    return report


# ---------------------------------------------------------------------------
# Dataset manifest (hash)
# ---------------------------------------------------------------------------

#: Repository root (tools/training/nosp_train/experiment.py -> parents[3]).
REPO_ROOT = Path(__file__).resolve().parents[3]


def resolve_repo_path(path: Union_str) -> Path:
    """
    Resolve a config/CLI path the ONE way every training component must agree on
    (dataset-fingerprint-chain): absolute paths as given; relative paths against
    the repository root first, then the current directory.

    Before this helper, the data loader resolved `data.dataset` against the repo
    root while the manifest resolved it against the cwd -- so a run launched from
    tools/training trained on the dataset but recorded `"exists": false` and no
    hash, which is how a checkpoint trained on one dataset was graded on another.
    """
    p = Path(path)
    if p.is_absolute():
        return p
    repo_relative = REPO_ROOT / p
    if repo_relative.exists():
        return repo_relative
    cwd_relative = Path.cwd() / p
    if cwd_relative.exists():
        return cwd_relative
    return repo_relative  # canonical spelling for the "not found" report


def dataset_manifest(path: Union_str) -> Dict[str, Any]:
    """
    Dataset manifest: sha256 + byte size + record count + payload crc32 parsed
    from the 64-byte .nospds header, plus the provenance sidecar's identity
    fields when one exists (mesh_sha256, scene_geometry_sha256, scene_source).
    Missing files are reported, not raised -- `run()` refuses to TRAIN on one.
    """
    p = resolve_repo_path(path)
    info: Dict[str, Any] = {"path": str(path), "resolved_path": str(p), "exists": p.is_file()}
    if not info["exists"]:
        return info
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    info["sha256"] = h.hexdigest()
    info["bytes"] = p.stat().st_size
    try:
        with p.open("rb") as f:
            header = f.read(64)
        if len(header) == 64 and header[:6] == b"NOSPDS":
            version, _reserved, count = struct.unpack_from("<HHI", header, 8)
            info["version"] = version
            info["record_count"] = count
            (crc,) = struct.unpack_from("<I", header, 48)
            info["crc32"] = f"0x{crc:08X}"
    except OSError:
        pass

    # Provenance sidecar (bunny-ground-truth-dataset): geometry identity.
    side = Path(str(p) + ".provenance.json")
    if side.is_file():
        try:
            prov = json.loads(side.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            prov = None
        info["provenance"] = {
            "present": True,
            "sha256": sha256_file(side),
            "mesh_sha256": (prov or {}).get("mesh_sha256"),
            "scene_geometry_sha256": (prov or {}).get("scene_geometry_sha256"),
            "scene_source": (prov or {}).get("scene_source"),
            "triangle_count": (prov or {}).get("triangle_count"),
            "parse_ok": prov is not None,
        }
    else:
        info["provenance"] = {"present": False}
    return info


def sha256_file(path: Union_str) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Metrics logging (metric-logging)
# ---------------------------------------------------------------------------

class MetricsLogger:
    """Append-only per-epoch CSV. Header is written exactly once."""

    DEFAULT_FIELDS = ("epoch", "train_loss", "val_loss",
                      "val_axis_accuracy", "val_expected_cost_ratio")

    def __init__(self, csv_path: Union_str,
                 fields: Sequence[str] = DEFAULT_FIELDS):
        self.path = Path(csv_path)
        self.fields = tuple(fields)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if not self.path.exists():
            with self.path.open("w", newline="", encoding="utf-8") as f:
                csv.writer(f).writerow(self.fields)

    def log(self, row: Mapping[str, Any]) -> None:
        unknown = set(row) - set(self.fields)
        if unknown:
            raise ValueError(f"unknown metric fields: {sorted(unknown)}")
        with self.path.open("a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([row.get(k, "") for k in self.fields])

    @staticmethod
    def read(csv_path: Union_str) -> List[Dict[str, Any]]:
        """Read metrics.csv back with typed values (epoch int, rest float)."""
        out: List[Dict[str, Any]] = []
        with Path(csv_path).open(newline="", encoding="utf-8") as f:
            for i, row in enumerate(csv.DictReader(f)):
                typed: Dict[str, Any] = {}
                for k, v in row.items():
                    if v == "":
                        typed[k] = None
                    elif k == "epoch":
                        typed[k] = int(v)
                    else:
                        typed[k] = float(v)
                out.append(typed)
        return out


def make_tensorboard_writer(log_dir: Union_str, enabled: bool = False):
    """Optional TensorBoard writer; returns None unless enabled AND usable."""
    if not enabled:
        return None
    if not TORCH_AVAILABLE:
        return None
    try:
        from torch.utils.tensorboard import SummaryWriter
        return SummaryWriter(log_dir=str(log_dir))
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Checkpointing (checkpointing)
# ---------------------------------------------------------------------------

class CheckpointStore:
    """
    Best/last checkpoints as portable .npz + .meta.json sidecars. Every
    checkpoint meta carries the run's config-echo hash and dataset manifest
    hash, so a checkpoint is traceable without the surrounding directory.
    Torch tensors are detached and stored as numpy arrays.
    """

    def __init__(self, directory: Union_str):
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._config_sha: Optional[str] = None
        self._manifest_sha: Optional[str] = None
        self._monitor_state_path = self.dir / "monitor.json"

    def attach(self, config_sha256: Optional[str],
               manifest_sha256: Optional[str]) -> None:
        self._config_sha = config_sha256
        self._manifest_sha = manifest_sha256

    @staticmethod
    def _to_numpy(payload: Mapping[str, Any]) -> Dict[str, np.ndarray]:
        arrays: Dict[str, np.ndarray] = {}
        for key, value in payload.items():
            if hasattr(value, "detach"):  # torch tensor / nn.Parameter
                value = value.detach().cpu().numpy()
            arrays[key] = np.asarray(value)
        return arrays

    def _meta(self, extra: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
        meta = {"config_sha256": self._config_sha,
                "manifest_sha256": self._manifest_sha,
                "saved_utc": datetime.now(timezone.utc).isoformat()}
        if extra:
            meta.update(dict(extra))
        return meta

    def save(self, name: str, payload: Mapping[str, Any],
             meta: Optional[Mapping[str, Any]] = None) -> Path:
        npz_path = self.dir / f"{name}.npz"
        np.savez(npz_path, **self._to_numpy(payload))
        (self.dir / f"{name}.meta.json").write_text(
            json.dumps(self._meta(meta), indent=2), encoding="utf-8")
        return npz_path

    def load(self, name: str) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
        npz_path = self.dir / f"{name}.npz"
        if not npz_path.exists():
            raise FileNotFoundError(f"checkpoint not found: {npz_path}")
        with np.load(npz_path) as npz:
            arrays = {k: npz[k] for k in npz.files}
        meta_path = self.dir / f"{name}.meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        return arrays, meta

    def update_best(self, monitor_value: float, payload: Mapping[str, Any],
                    meta: Optional[Mapping[str, Any]] = None,
                    mode: str = "min") -> bool:
        """Save `best` when `monitor_value` improves. Returns True if saved."""
        if mode not in ("min", "max"):
            raise ValueError("mode must be 'min' or 'max'")
        state = {"value": None, "epoch": None}
        if self._monitor_state_path.exists():
            state = json.loads(self._monitor_state_path.read_text(encoding="utf-8"))
        better = (state["value"] is None or
                  (monitor_value < state["value"] if mode == "min"
                   else monitor_value > state["value"]))
        if better:
            self.save("best", payload, {**(meta or {}), "monitor_value": monitor_value,
                                        "monitor_mode": mode})
            self._monitor_state_path.write_text(
                json.dumps({"value": monitor_value, "epoch": (meta or {}).get("epoch")}),
                encoding="utf-8")
            return True
        return False

    def best_state(self) -> Dict[str, Any]:
        if self._monitor_state_path.exists():
            return json.loads(self._monitor_state_path.read_text(encoding="utf-8"))
        return {"value": None, "epoch": None}


# ---------------------------------------------------------------------------
# Run directory
# ---------------------------------------------------------------------------

class RunDirectory:
    """One run = config echo + manifest + metrics.csv + checkpoints + summary."""

    def __init__(self, path: Path):
        self.path = path
        self.checkpoints_dir = path / "checkpoints"

    @staticmethod
    def create(out_dir: Union_str, name: str, config: ExperimentConfig,
               manifest: Mapping[str, Any], seed_report: Mapping[str, Any],
               timestamp: bool = True) -> "RunDirectory":
        root = Path(out_dir)
        root.mkdir(parents=True, exist_ok=True)
        base = name
        if timestamp:
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
            base = f"{name}_{stamp}"
        path = root / base
        suffix = 1
        while path.exists():  # collision-proof within the same second
            suffix += 1
            path = root / f"{base}_{suffix}"
        path.mkdir(parents=True)
        run = RunDirectory(path)
        run.checkpoints_dir.mkdir(exist_ok=True)

        # Resolved config echo: reloading it reproduces the run exactly.
        config.save_yaml(path / "config.yaml")
        (path / "manifest.json").write_text(
            json.dumps({"dataset": dict(manifest), "seed": dict(seed_report),
                        "created_utc": datetime.now(timezone.utc).isoformat()},
                       indent=2), encoding="utf-8")
        return run

    @property
    def config_path(self) -> Path:
        return self.path / "config.yaml"

    @property
    def manifest_path(self) -> Path:
        return self.path / "manifest.json"

    @property
    def metrics_path(self) -> Path:
        return self.path / "metrics.csv"

    @property
    def summary_path(self) -> Path:
        return self.path / "summary.json"

    def config(self) -> ExperimentConfig:
        return ExperimentConfig.load_yaml(self.config_path)

    def manifest(self) -> Dict[str, Any]:
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def write_summary(self, summary: Mapping[str, Any]) -> None:
        self.summary_path.write_text(json.dumps(dict(summary), indent=2),
                                     encoding="utf-8")

    def summary(self) -> Dict[str, Any]:
        return json.loads(self.summary_path.read_text(encoding="utf-8"))
