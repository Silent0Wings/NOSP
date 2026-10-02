"""
Model 1 training CLI (tools/training/model1_generalizer.py).

    python tools/training/model1_generalizer.py                     # default config
    python tools/training/model1_generalizer.py --dataset <file> --epochs 40
    python tools/training/model1_generalizer.py --strict            # non-zero on gate failure

Thin entry point over `nosp_train.model1` + `nosp_train.train`: the experiment
runner owns seeding, the run directory, per-epoch metric rows, best/last
checkpoints and early stopping, while `TrainingSession` supplies the epoch
callables and keeps the live model so the plan's acceptance gates can be
evaluated on the trained weights afterwards.

Gates (plan_model1_generalizer.md §3, measured on the TEST split):
    axis classification accuracy > 0.90
    offset mean absolute error   < 0.05
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for extra in (str(TRAINING_DIR), str(REPO_ROOT)):
    if extra not in sys.path:
        sys.path.insert(0, extra)

from nosp_train import model1  # noqa: E402
from nosp_train import train as train_mod  # noqa: E402
from nosp_train.experiment import ExperimentConfig  # noqa: E402

DEFAULT_CONFIG = TRAINING_DIR / "configs" / "model1_generalizer.yaml"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="model1_generalizer",
                                description="Train Model 1 (continuous split generalizer).")
    p.add_argument("--config", default=str(DEFAULT_CONFIG),
                   help="experiment YAML (default: tools/training/configs/model1_generalizer.yaml)")
    p.add_argument("--dataset", default=None,
                   help="override data.dataset (e.g. .ignore/benchmark_results/m1_dataset_5000.nospds)")
    p.add_argument("--epochs", type=int, default=None, help="override optim.epochs")
    p.add_argument("--seed", type=int, default=None, help="override seed")
    p.add_argument("--out-dir", default=None, help="override logging.out_dir")
    p.add_argument("--strategy", default=None, choices=("interleaved", "cap_holdout"),
                   help="override split.strategy")
    p.add_argument("--strict", action="store_true",
                   help="exit non-zero when an acceptance gate fails")
    return p


def apply_overrides(config: ExperimentConfig, args: argparse.Namespace) -> ExperimentConfig:
    raw = config.to_dict()
    if args.dataset:
        raw["data"]["dataset"] = args.dataset
    if args.epochs is not None:
        raw["optim"]["epochs"] = int(args.epochs)
    if args.seed is not None:
        raw["seed"] = int(args.seed)
    if args.out_dir:
        raw["logging"]["out_dir"] = args.out_dir
    if args.strategy:
        raw["split"]["strategy"] = args.strategy
    return ExperimentConfig.from_dict(raw)


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        config = ExperimentConfig.load_yaml(args.config)
    except (ValueError, OSError) as exc:
        print(f"[model1] config error: {exc}", file=sys.stderr)
        return 2
    config = apply_overrides(config, args)

    if not model1.TORCH_AVAILABLE:
        print("[model1] torch is not installed; install it to train "
              "(python -m pip install torch --index-url "
              "https://download.pytorch.org/whl/cpu)", file=sys.stderr)
        return 3

    try:
        session = model1.TrainingSession(config)
    except (ValueError, FileNotFoundError, OSError) as exc:
        print(f"[model1] data error: {exc}", file=sys.stderr)
        return 2

    n_train = len(session.bundle.datasets["train"])
    n_val = len(session.bundle.datasets["val"])
    n_test = len(session.bundle.datasets["test"])
    print(f"[model1] dataset={config.section('data')['dataset']} "
          f"strategy={config.section('split')['strategy']} "
          f"split train/val/test={n_train}/{n_val}/{n_test} "
          f"loss={session.loss_kind} device={session.device}")

    try:
        summary = train_mod.run(config,
                                epoch_fn=session.epoch_fn,
                                payload_fn=session.payload_fn)
    except (ValueError, RuntimeError) as exc:
        print(f"[model1] run error: {exc}", file=sys.stderr)
        return 1

    test = session.evaluate_test()
    gates = model1.check_acceptance(test)

    print(f"[model1] run dir: {summary['run_dir']}")
    print(f"[model1] epochs={summary.get('epochs_run')} "
          f"best_epoch={summary.get('best_epoch')} "
          f"best_{summary.get('monitor', 'monitor')}={summary.get('best_monitor_value')}")
    print("[model1] test split:")
    print(f"    axis accuracy : {test['axis_accuracy']:.4f}  (gate > "
          f"{model1.GATE_AXIS_ACCURACY:.2f})")
    print(f"    offset MAE    : {test['offset_mae']:.4f}  (gate < "
          f"{model1.GATE_OFFSET_MAE:.2f})")
    print(f"    expected cost : {test['expected_cost_ratio']:.4f} x C_best "
          f"(oracle {test['oracle_cost_ratio']:.4f})")
    print(f"[model1] gates: {'PASS' if gates.passed else 'FAIL'}")

    report = {"run_dir": summary["run_dir"], "summary": summary,
              "test": test, "gates": gates.as_dict()}
    out = Path(summary["run_dir"]) / "acceptance.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[model1] wrote {out}")

    if args.strict and not gates.passed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
