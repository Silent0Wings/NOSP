"""
Unit tests for the training experiment infrastructure
(tools/training/tests/test_experiment_infra.py).

Covers yaml-configs, full-seeding, checkpointing, metric-logging and the
sweep-runner — including the done-when: every reported number can be
regenerated from its run directory alone.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
CONFIGS_DIR = TRAINING_DIR / "configs"
if str(TRAINING_DIR) not in sys.path:
    sys.path.insert(0, str(TRAINING_DIR))

from nosp_train import sweep as sweep_mod
from nosp_train import train as train_mod
from nosp_train.experiment import (
    CheckpointStore,
    ExperimentConfig,
    MetricsLogger,
    RunDirectory,
    dataset_manifest,
    seed_everything,
    sha256_file,
)
from nosp_schema import DATASET_RECORD_DTYPE, write_nosp_dataset


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture()
def small_dataset(tmp_path) -> Path:
    records = np.zeros(3, dtype=DATASET_RECORD_DTYPE)
    records["pose"]["viewpointId"] = [0, 1, 2]
    records["pose"]["posY"] = [5.0, 0.0, -5.0]
    records["bestAxis"] = [0, 1, 2]
    records["bestCost"] = [100.0, 110.0, 120.0]
    path = tmp_path / "fixture.nospds"
    write_nosp_dataset(path, records)
    return path


def base_config(tmp_path: Path, dataset: Path = None) -> ExperimentConfig:
    return ExperimentConfig.from_dict({
        "name": "unit",
        "seed": 123,
        "data": {"dataset": str(dataset) if dataset else "",
                 "batch_size": 8},
        "optim": {"epochs": 10, "patience": 100},
        "logging": {"out_dir": str(tmp_path / "runs")},
    })


# ---------------------------------------------------------------------------
# yaml-configs
# ---------------------------------------------------------------------------

def test_shipped_configs_load_and_validate():
    for name in ("model1_soft_ce.yaml", "model1_cost_aware.yaml"):
        cfg = ExperimentConfig.load_yaml(CONFIGS_DIR / name)
        assert cfg.name
        assert cfg.section("loss")["kind"] in ("soft_ce", "expected_cost")
        assert cfg.section("split")["strategy"] in ("interleaved", "cap_holdout")


def test_config_yaml_roundtrip_is_lossless(tmp_path):
    cfg = ExperimentConfig.load_yaml(CONFIGS_DIR / "model1_soft_ce.yaml")
    echo = tmp_path / "echo.yaml"
    cfg.save_yaml(echo)
    reloaded = ExperimentConfig.load_yaml(echo)
    assert reloaded.to_dict() == cfg.to_dict()


def test_config_validation_rejects_bad_values(tmp_path):
    with pytest.raises(ValueError, match="model.kind"):
        ExperimentConfig.from_dict({"model": {"kind": "mlp"}})
    with pytest.raises(ValueError, match="optim.lr"):
        ExperimentConfig.from_dict({"optim": {"lr": 0.0}})
    with pytest.raises(ValueError, match="loss.tau"):
        ExperimentConfig.from_dict({"loss": {"tau": 0.0}})
    with pytest.raises(ValueError, match="split.strategy"):
        ExperimentConfig.from_dict({"split": {"strategy": "random"}})
    with pytest.raises(ValueError, match="optim.monitor"):
        ExperimentConfig.from_dict({"optim": {"monitor": "val_nothing"}})
    with pytest.raises(ValueError, match="unknown config key"):
        ExperimentConfig.from_dict({"not_a_section": 1})


# ---------------------------------------------------------------------------
# full-seeding
# ---------------------------------------------------------------------------

def test_seed_everything_numpy_and_python():
    seed_everything(42)
    a = (np.random.rand(4), np.random.rand(3))
    prev_hash = os.environ.get("PYTHONHASHSEED")
    try:
        seed_everything(42)
        b = (np.random.rand(4), np.random.rand(3))
        assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1])
        assert os.environ["PYTHONHASHSEED"] == "42"

        seed_everything(43)
        c = np.random.rand(4)
        assert not np.array_equal(a[0], c)  # different seed -> different stream
    finally:
        if prev_hash is None:
            os.environ.pop("PYTHONHASHSEED", None)
        else:
            os.environ["PYTHONHASHSEED"] = prev_hash

    report = seed_everything(7)
    assert report["python"] and report["numpy"]
    assert report["seed"] == 7


def test_seed_everything_torch_and_cudnn():
    torch = pytest.importorskip("torch")
    seed_everything(11)
    a = torch.rand(4)
    seed_everything(11)
    b = torch.rand(4)
    assert torch.equal(a, b)
    report = seed_everything(11, deterministic=True)
    assert report["torch"] is True
    if torch.backends.cudnn.is_available():
        assert torch.backends.cudnn.deterministic is True
        assert torch.backends.cudnn.benchmark is False


# ---------------------------------------------------------------------------
# dataset manifest hash
# ---------------------------------------------------------------------------

def test_dataset_manifest_hash(small_dataset):
    info = dataset_manifest(small_dataset)
    assert info["exists"] is True
    assert info["sha256"] == hashlib.sha256(small_dataset.read_bytes()).hexdigest()
    assert info["record_count"] == 3
    assert info["version"] == 2
    assert sha256_file(small_dataset) == info["sha256"]

    missing = dataset_manifest(small_dataset.parent / "nope.nospds")
    assert missing["exists"] is False
    assert "sha256" not in missing


# ---------------------------------------------------------------------------
# Run directory
# ---------------------------------------------------------------------------

def test_run_directory_contents_and_uniqueness(tmp_path, small_dataset):
    cfg = base_config(tmp_path, small_dataset)
    manifest = dataset_manifest(small_dataset)
    report = seed_everything(cfg.seed)

    run1 = RunDirectory.create(cfg.section("logging")["out_dir"],
                               cfg.name, cfg, manifest, report)
    run2 = RunDirectory.create(cfg.section("logging")["out_dir"],
                               cfg.name, cfg, manifest, report)
    assert run1.path != run2.path            # collision-proof naming
    assert run1.config_path.exists()
    assert run1.manifest_path.exists()
    assert run1.checkpoints_dir.is_dir()

    # The echo reproduces the run config exactly.
    assert run1.config().to_dict() == cfg.to_dict()
    man = run1.manifest()
    assert man["dataset"]["sha256"] == manifest["sha256"]
    assert man["seed"]["seed"] == cfg.seed


# ---------------------------------------------------------------------------
# metric-logging
# ---------------------------------------------------------------------------

def test_metrics_logger_header_once_and_append(tmp_path):
    csv_path = tmp_path / "metrics.csv"
    log1 = MetricsLogger(csv_path)
    log1.log({"epoch": 1, "train_loss": 2.5, "val_loss": 2.0,
              "val_axis_accuracy": 0.5, "val_expected_cost_ratio": 1.4})
    # A second logger instance (resume) must not rewrite the header.
    log2 = MetricsLogger(csv_path)
    log2.log({"epoch": 2, "train_loss": 1.5, "val_loss": 1.2,
              "val_axis_accuracy": 0.7, "val_expected_cost_ratio": 1.1})

    text = csv_path.read_text()
    assert text.count("epoch,train_loss") == 1

    rows = MetricsLogger.read(csv_path)
    assert [r["epoch"] for r in rows] == [1, 2]
    assert isinstance(rows[0]["epoch"], int)
    assert rows[0]["val_expected_cost_ratio"] == pytest.approx(1.4)

    with pytest.raises(ValueError, match="unknown metric fields"):
        log2.log({"epoch": 3, "mystery": 1.0})


def test_tensorboard_writer_gated(tmp_path):
    from nosp_train.experiment import make_tensorboard_writer, TORCH_AVAILABLE
    assert make_tensorboard_writer(tmp_path, enabled=False) is None
    if not TORCH_AVAILABLE:
        assert make_tensorboard_writer(tmp_path, enabled=True) is None


# ---------------------------------------------------------------------------
# checkpointing
# ---------------------------------------------------------------------------

def test_checkpoint_roundtrip_and_best_tracking(tmp_path):
    store = CheckpointStore(tmp_path / "ckpts")
    store.attach("cfg-hash", "manifest-hash")

    path = store.save("last", {"w": np.arange(6.0), "b": np.zeros(3)},
                      {"epoch": 1})
    assert path.exists()

    arrays, meta = store.load("last")
    assert np.array_equal(arrays["w"], np.arange(6.0))
    assert meta["config_sha256"] == "cfg-hash"      # bound to config echo
    assert meta["manifest_sha256"] == "manifest-hash"  # bound to dataset
    assert meta["epoch"] == 1

    # Best tracking: only improvements are saved (mode=min).
    payload = {"w": np.array([1.0])}
    assert store.update_best(1.5, payload, {"epoch": 1}) is True
    assert store.update_best(1.7, payload, {"epoch": 2}) is False  # worse
    assert store.update_best(1.2, payload, {"epoch": 3}) is True   # better
    state = store.best_state()
    assert state["value"] == pytest.approx(1.2)
    assert state["epoch"] == 3
    best_arrays, best_meta = store.load("best")
    assert best_meta["monitor_value"] == pytest.approx(1.2)

    with pytest.raises(FileNotFoundError):
        store.load("nope")


def test_checkpoint_accepts_torch_tensors(tmp_path):
    torch = pytest.importorskip("torch")
    store = CheckpointStore(tmp_path / "ckpts_t")
    store.save("last", {"w": torch.tensor([1.0, 2.0, 3.0])})
    arrays, _ = store.load("last")
    assert np.allclose(arrays["w"], [1.0, 2.0, 3.0])


# ---------------------------------------------------------------------------
# Full run: logging + early stopping + summary
# ---------------------------------------------------------------------------

def _epoch_fn(values):
    """epoch_fn factory producing a deterministic metric curve."""
    def fn(epoch, ctx):
        v = values[epoch - 1] if epoch <= len(values) else values[-1]
        return {"train_loss": v * 1.1, "val_loss": v,
                "val_axis_accuracy": 1.0 / v,
                "val_expected_cost_ratio": v}
    return fn


def test_full_run_with_epoch_fn(tmp_path, small_dataset):
    cfg = base_config(tmp_path, small_dataset)
    cfg.raw["optim"]["epochs"] = 4
    payload = {"w": np.zeros(2)}

    summary = train_mod.run(cfg, epoch_fn=_epoch_fn([2.0, 1.5, 1.6, 1.7]),
                            payload_fn=lambda: payload)

    assert summary["status"] == "complete"
    assert summary["epochs_run"] == 4
    assert summary["best_epoch"] == 2
    assert summary["best_monitor_value"] == pytest.approx(1.5)

    run_dir = Path(summary["run_dir"])
    rows = MetricsLogger.read(run_dir / "metrics.csv")
    assert [r["epoch"] for r in rows] == [1, 2, 3, 4]
    assert (run_dir / "checkpoints" / "best.npz").exists()
    assert (run_dir / "checkpoints" / "last.npz").exists()
    assert (run_dir / "summary.json").exists()


def test_early_stopping(tmp_path, small_dataset):
    cfg = base_config(tmp_path, small_dataset)
    cfg.raw["optim"]["epochs"] = 50
    cfg.raw["optim"]["patience"] = 3
    payload = {"w": np.zeros(1)}

    # Improves for 2 epochs, then plateaus -> stop at epoch 2 + 3 = 5.
    summary = train_mod.run(cfg, epoch_fn=_epoch_fn([2.0, 1.0, 1.5, 1.5, 1.5,
                                                     1.5, 1.5]),
                            payload_fn=lambda: payload)
    assert summary["early_stopped"] is True
    assert summary["epochs_run"] == 5
    assert summary["best_epoch"] == 2
    assert summary["best_monitor_value"] == pytest.approx(1.0)


def test_run_requires_epoch_fn_without_torch(tmp_path, small_dataset):
    cfg = base_config(tmp_path, small_dataset)
    import nosp_train.experiment as exp
    if exp.TORCH_AVAILABLE:
        pytest.skip("torch installed; model1-missing path differs")
    with pytest.raises(RuntimeError, match="torch is not installed"):
        train_mod.run(cfg)


def test_dry_run_works_without_dataset(tmp_path):
    cfg = base_config(tmp_path)  # empty dataset path
    summary = train_mod.run(cfg, dry_run=True)
    assert summary["status"] == "dry_run"
    assert summary["epochs_run"] == 0
    run_dir = Path(summary["run_dir"])
    assert (run_dir / "config.yaml").exists()
    assert (run_dir / "manifest.json").exists()
    assert summary["dataset_manifest"]["exists"] is False


# ---------------------------------------------------------------------------
# Done-when: regenerate every reported number from the run directory alone
# ---------------------------------------------------------------------------

def test_regeneration_from_run_dir_alone(tmp_path, small_dataset):
    cfg = base_config(tmp_path, small_dataset)
    cfg.raw["optim"]["epochs"] = 6
    payload = {"w": np.array([3.0])}
    summary = train_mod.run(cfg, epoch_fn=_epoch_fn([2.0, 1.0, 1.5, 1.2, 1.3, 1.4]),
                            payload_fn=lambda: payload)

    run_dir = Path(summary["run_dir"])

    # 1. Config echo reproduces the config (and its hash).
    reloaded_cfg = ExperimentConfig.load_yaml(run_dir / "config.yaml")
    assert reloaded_cfg.to_dict() == cfg.to_dict()
    assert sha256_file(run_dir / "config.yaml") == summary["config_sha256"]

    # 2. Manifest hash reproduces the dataset hash.
    manifest = (run_dir / "manifest.json").read_text()
    import json
    man = json.loads(manifest)
    assert man["dataset"]["sha256"] == hashlib.sha256(
        small_dataset.read_bytes()).hexdigest()
    assert man["seed"]["seed"] == cfg.seed

    # 3. Metrics CSV alone reproduces the best-epoch claim.
    rows = MetricsLogger.read(run_dir / "metrics.csv")
    monitor = summary["monitor"]
    best = min(rows, key=lambda r: r[monitor])
    assert best["epoch"] == summary["best_epoch"]
    assert best[monitor] == pytest.approx(summary["best_monitor_value"])

    # 4. Checkpoints echo the config/manifest binding.
    _, meta = CheckpointStore(run_dir / "checkpoints").load("best")
    assert meta["config_sha256"] == summary["config_sha256"]
    assert meta["manifest_sha256"] == man["dataset"]["sha256"]


# ---------------------------------------------------------------------------
# CLI entry points (in-process)
# ---------------------------------------------------------------------------

def test_train_cli_dry_run(tmp_path, capsys):
    cfg_path = tmp_path / "cli.yaml"
    cfg_path.write_text(yaml.safe_dump({
        "name": "cli_dry",
        "seed": 5,
        "data": {"dataset": ""},
        "logging": {"out_dir": str(tmp_path / "cli_runs")},
    }), encoding="utf-8")

    rc = train_mod.main(["--config", str(cfg_path), "--dry-run"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "dry_run" in out
    runs = list((tmp_path / "cli_runs").glob("cli_dry_*"))
    assert len(runs) == 1
    assert (runs[0] / "summary.json").exists()


def test_train_cli_bad_config(tmp_path):
    cfg_path = tmp_path / "bad.yaml"
    cfg_path.write_text(yaml.safe_dump({"name": "bad",
                                        "optim": {"lr": -1.0}}),
                        encoding="utf-8")
    rc = train_mod.main(["--config", str(cfg_path), "--dry-run"])
    assert rc == 2


# ---------------------------------------------------------------------------
# sweep-runner
# ---------------------------------------------------------------------------

def test_expand_grid_and_overrides():
    grid = {"model.depth": [2, 4], "encoding.L": [4, 6, 8]}
    combos = sweep_mod.expand_grid(grid)
    assert len(combos) == 6
    assert combos[0] == {"model.depth": 2, "encoding.L": 4}

    with pytest.raises(ValueError, match="non-empty"):
        sweep_mod.expand_grid({"a": []})

    cfg = ExperimentConfig.from_dict({"name": "s"})
    over = sweep_mod.apply_overrides(cfg, {"model.depth": 7,
                                           "loss.lambda_offset": 0.25})
    assert over.section("model")["depth"] == 7
    assert over.section("loss")["lambda_offset"] == 0.25

    with pytest.raises(ValueError, match="unknown config key"):
        sweep_mod.apply_overrides(cfg, {"model.nope": 1})
    with pytest.raises(ValueError, match="unknown config section"):
        sweep_mod.apply_overrides(cfg, {"nope.x": 1})


def test_run_sweep_writes_summary_csv(tmp_path, small_dataset):
    cfg = base_config(tmp_path, small_dataset)
    grid = {"model.hidden_width": [32, 64], "loss.lambda_offset": [0.5, 1.0]}
    calls = []

    def dummy_run_fn(c: ExperimentConfig):
        calls.append(c)
        return {"status": "complete", "best_monitor_value": float(len(calls)),
                "best_epoch": 1, "epochs_run": 3,
                "run_dir": f"run{len(calls)}"}

    out = tmp_path / "sweep"
    rows = sweep_mod.run_sweep(cfg, grid, out, run_fn=dummy_run_fn)

    assert len(rows) == 4                       # 2 x 2 cartesian product
    assert len(calls) == 4
    assert calls[0].name.endswith("_s000")
    assert all(c.section("logging")["out_dir"].startswith(str(out)) for c in calls)

    import csv as csv_mod
    with (out / "sweep_summary.csv").open(newline="") as f:
        table = list(csv_mod.DictReader(f))
    assert len(table) == 4
    assert "model.hidden_width" in table[0]
    assert "loss.lambda_offset" in table[0]
    assert "best_monitor_value" in table[0]

    md = sweep_mod.format_markdown_table(rows)
    assert md.startswith("| sweep_index")
    assert md.count("\n") == 1 + len(rows)      # header + separator + rows


def test_sweep_cli_dry_run(tmp_path, capsys):
    base = tmp_path / "base.yaml"
    base.write_text(yaml.safe_dump({
        "name": "sweepbase",
        "seed": 9,
        "data": {"dataset": ""},
        "logging": {"out_dir": str(tmp_path / "unused")},
    }), encoding="utf-8")
    grid = tmp_path / "grid.yaml"
    grid.write_text(yaml.safe_dump({"model.depth": [2, 4]}), encoding="utf-8")
    out = tmp_path / "sweep_out"

    rc = sweep_mod.main(["--base", str(base), "--grid", str(grid),
                         "--out", str(out), "--dry-run"])
    assert rc == 0
    assert (out / "sweep_summary.csv").exists()
    assert len(list((out / "runs").glob("sweepbase_*"))) == 2
    assert "sweep_summary.csv" in capsys.readouterr().out
