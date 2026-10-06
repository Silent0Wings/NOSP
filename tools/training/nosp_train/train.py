"""
Training runner CLI (tools/training/nosp_train/train.py).

    python -m nosp_train.train --config configs/model1_soft_ce.yaml [--dry-run]

Flow: load + validate YAML -> seed everything (Python/NumPy/Torch + cuDNN)
-> create the run directory (resolved config echo, dataset manifest with
sha256/record count) -> per-epoch metric rows into metrics.csv -> best/last
checkpoints bound to config+manifest hashes -> early stopping on the
configured monitor -> summary.json.

The epoch body is injectable (`epoch_fn` / `payload_fn`) so the full
machinery — logging, checkpointing, early stopping, summary — is testable
without torch; the CLI falls back to that path with --dry-run (no torch
needed) and otherwise requires `nosp_train.model1` (model1-generalizer) to
be present. Done-when: every reported number regenerates from the run
directory alone.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from nosp_train.experiment import (
    CheckpointStore,
    ExperimentConfig,
    MetricsLogger,
    RunDirectory,
    TORCH_AVAILABLE,
    dataset_manifest,
    resolve_repo_path,
    seed_everything,
    sha256_file,
)

EpochFn = Callable[[int, Dict[str, Any]], Dict[str, float]]
PayloadFn = Callable[[], Mapping[str, Any]]


def run(config: ExperimentConfig,
        dry_run: bool = False,
        epoch_fn: Optional[EpochFn] = None,
        payload_fn: Optional[PayloadFn] = None,
        run_dir: Optional[RunDirectory] = None) -> Dict[str, Any]:
    """
    Execute one experiment. Returns the summary dict (also written to
    summary.json in the run directory).

    epoch_fn(epoch, ctx) -> metrics dict including the configured monitor;
    payload_fn() -> mapping for best/last checkpoint payloads. Both are
    required unless dry_run is set. The CLI supplies neither and relies on
    the model1 training loop (or --dry-run).
    """
    # -- seeding (full-seeding) ------------------------------------------
    seed_report = seed_everything(config.seed)

    # -- dataset manifest (hash) ------------------------------------------
    manifest = dataset_manifest(config.section("data")["dataset"])
    if not dry_run and not manifest.get("exists"):
        # dataset-fingerprint-chain: a training run must record the hash of
        # the data it trains on. Refuse BEFORE creating a run directory, so no
        # unbound checkpoint can ever be produced.
        raise FileNotFoundError(
            f"dataset not found at resolved path {manifest.get('resolved_path')} "
            f"(data.dataset={manifest.get('path')!r}); refusing to train an unbound run")

    # -- run directory: config echo + manifest ----------------------------
    if run_dir is None:
        # Same resolver as the dataset path (dataset-fingerprint-chain): a
        # repo-relative out_dir lands under the repo root whatever the cwd,
        # instead of a stray tools/training/<out_dir>/ tree.
        run_dir = RunDirectory.create(
            resolve_repo_path(config.section("logging")["out_dir"]), config.name, config,
            manifest, seed_report)
    config_sha = sha256_file(run_dir.config_path)
    manifest_sha = (manifest.get("sha256")
                    if manifest.get("exists") else None)

    summary: Dict[str, Any] = {
        "status": "dry_run" if dry_run else "running",
        "run_dir": str(run_dir.path),
        "config_sha256": config_sha,
        "dataset_manifest": manifest,
        "seed": seed_report,
        "monitor": config.section("optim")["monitor"],
    }

    if dry_run:
        summary["status"] = "dry_run"
        summary["epochs_run"] = 0
        run_dir.write_summary(summary)
        return summary

    # -- full training path ------------------------------------------------
    if epoch_fn is None or payload_fn is None:
        if not TORCH_AVAILABLE:
            raise RuntimeError(
                "torch is not installed: training runs require torch "
                "(use --dry-run to validate the experiment infrastructure)")
        try:
            from nosp_train import model1  # (model1-generalizer)
        except ImportError as exc:
            raise RuntimeError(
                "nosp_train.model1 is not available yet "
                "(model1-generalizer pending); use --dry-run") from exc
        epoch_fn, payload_fn, _session = model1.make_epoch_functions(config)

    # -- metrics + checkpoints bound to config/manifest hashes -------------
    logger = MetricsLogger(run_dir.metrics_path)
    store = CheckpointStore(run_dir.checkpoints_dir)
    store.attach(config_sha, manifest_sha)

    optim = config.section("optim")
    monitor = optim["monitor"]
    mode = "max" if monitor == "val_axis_accuracy" else "min"
    patience = int(optim["patience"])

    best_value: Optional[float] = None
    best_epoch = 0
    since_best = 0
    epochs_run = 0

    ctx = {"config": config, "run_dir": run_dir, "seed": config.seed}
    for epoch in range(1, int(optim["epochs"]) + 1):
        metrics = epoch_fn(epoch, ctx)
        if monitor not in metrics:
            raise ValueError(
                f"epoch_fn must return the monitored metric {monitor!r}; "
                f"got keys {sorted(metrics)}")
        logger.log({"epoch": epoch, **metrics})

        value = float(metrics[monitor])
        if mode == "max":
            improved = best_value is None or value > best_value
        else:
            improved = best_value is None or value < best_value
        if improved:
            best_value, best_epoch, since_best = value, epoch, 0
            store.update_best(value, payload_fn(),
                              {"epoch": epoch, "monitor": monitor}, mode=mode)
        else:
            since_best += 1

        store.save("last", payload_fn(),
                   {"epoch": epoch, "monitor": monitor, "monitor_value": value})
        epochs_run = epoch
        if patience > 0 and since_best >= patience:
            summary["early_stopped"] = True
            break

    summary.update({
        "status": "complete",
        "epochs_run": epochs_run,
        "best_epoch": best_epoch,
        "best_monitor_value": best_value,
        "early_stopped": summary.get("early_stopped", False),
    })
    run_dir.write_summary(summary)
    return summary


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="nosp_train.train",
                                     description="Run one NOSP training experiment.")
    parser.add_argument("--config", required=True, help="experiment YAML path")
    parser.add_argument("--dry-run", action="store_true",
                        help="validate config, seed, manifest and run dir only")
    args = parser.parse_args(argv)

    try:
        config = ExperimentConfig.load_yaml(args.config)
    except (ValueError, OSError) as exc:
        print(f"[train] config error: {exc}", file=sys.stderr)
        return 2

    try:
        summary = run(config, dry_run=args.dry_run)
    except (ValueError, RuntimeError) as exc:
        print(f"[train] run error: {exc}", file=sys.stderr)
        return 1

    print(f"[train] {summary['status']}: {summary['run_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
