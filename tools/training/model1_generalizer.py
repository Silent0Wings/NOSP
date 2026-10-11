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
from typing import Any, Dict, List, Mapping, Optional

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]  # tools/training/model1_generalizer.py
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
    p.add_argument("--loss-kind", default=None, choices=model1.LOSS_KINDS,
                   help="override loss.kind")
    p.add_argument("--tau", type=float, default=None,
                   help="override loss.tau (soft-label temperature)")
    p.add_argument("--monitor", default=None,
                   help="override optim.monitor (early-stopping metric)")
    p.add_argument("--seeds", default=None,
                   help="comma-separated seeds: train one run per seed and report "
                        "mean/std of the gate metrics. Single-seed gate verdicts on "
                        "the cap-holdout split are high-variance, so use this before "
                        "quoting a number.")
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
    if args.loss_kind:
        raw["loss"]["kind"] = args.loss_kind
    if args.tau is not None:
        raw["loss"]["tau"] = float(args.tau)
    if args.monitor:
        raw["optim"]["monitor"] = args.monitor
    return ExperimentConfig.from_dict(raw)


def run_one(config: ExperimentConfig):
    """Train once and score the test split. Returns (summary, test, gates)."""
    session = model1.TrainingSession(config)
    n_train = len(session.bundle.datasets["train"])
    n_val = len(session.bundle.datasets["val"])
    n_test = len(session.bundle.datasets["test"])
    print(f"[model1] dataset={config.section('data')['dataset']} "
          f"strategy={config.section('split')['strategy']} seed={config.seed} "
          f"split train/val/test={n_train}/{n_val}/{n_test} "
          f"loss={session.loss_kind} device={session.device}")

    # Label context is measured before training: `bestT` is the argmin of a
    # discrete sweep, so how peaked that landscape is (and how a trivial
    # constant predictor would score) decides whether the offset-MAE gate says
    # anything. Reporting it separates "the model is bad" from "the gate is
    # trivially passable".
    ambiguity = model1.offset_ambiguity_report(session.bundle, tau=session.tau)
    for split_name in ("train", "val", "test"):
        entry = ambiguity.get(split_name)
        if entry:
            print(f"[model1] {split_name}: bestT mean={entry['best_t_mean']:.3f} "
                  f"std={entry['best_t_std']:.3f} near-tie={entry['near_tie_fraction']:.1%} "
                  f"| MAE(constant)={entry['constant_mean_mae']:.4f} "
                  f"MAE(soft expectation)={entry['soft_expectation_mae']:.4f} "
                  f"| gate {model1.GATE_OFFSET_MAE:.2f} "
                  f"{'beats' if entry['gate_beats_trivial'] else 'is ABOVE'} the trivial predictor")

    summary = train_mod.run(config,
                            epoch_fn=session.epoch_fn,
                            payload_fn=session.payload_fn)
    test = session.evaluate_test()
    return summary, test, model1.check_acceptance(test)


def report_one(summary: Mapping[str, Any], test: Mapping[str, float],
               gates: model1.GateResult) -> None:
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
    if "cost_ratio_sah" in test:
        # Reported, not gated: near-ties make axis accuracy arbitrary on most views.
        print(f"    cost / C_SAH  : model {test['cost_ratio_sah']:.4f}, best constant cell "
              f"{test['best_constant_cost_ratio_sah']:.4f} (regret "
              f"{test['regret_vs_best_constant']:+.4f})")
    print(f"[model1] gates: {'PASS' if gates.passed else 'FAIL'}")


def _aggregate(rows: List[Mapping[str, Any]]) -> Dict[str, Any]:
    """mean/std of the gate metrics + a verdict that requires every seed."""
    def stats(key: str) -> Dict[str, float]:
        values = [float(r[key]) for r in rows]
        return {"mean": float(np.mean(values)), "std": float(np.std(values)),
                "min": float(np.min(values)), "max": float(np.max(values))}

    return {
        "seeds": [int(r["seed"]) for r in rows],
        "axis_accuracy": stats("axis_accuracy"),
        "offset_mae": stats("offset_mae"),
        "expected_cost_ratio": stats("expected_cost_ratio"),
        **({"cost_ratio_sah": stats("cost_ratio_sah"),
            "regret_vs_best_constant": stats("regret_vs_best_constant")}
           if all("cost_ratio_sah" in r for r in rows) else {}),
        "passing_seeds": sum(1 for r in rows if r["passed"]),
        "runs": [dict(r) for r in rows],
    }


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        base = ExperimentConfig.load_yaml(args.config)
    except (ValueError, OSError) as exc:
        print(f"[model1] config error: {exc}", file=sys.stderr)
        return 2
    config = apply_overrides(base, args)

    if not model1.TORCH_AVAILABLE:
        print("[model1] torch is not installed; install it to train "
              "(python -m pip install torch --index-url "
              "https://download.pytorch.org/whl/cpu)", file=sys.stderr)
        return 3

    seeds = ([int(s) for s in str(args.seeds).split(",") if s.strip()]
             if args.seeds else [config.seed])

    rows: List[Dict[str, Any]] = []
    for seed in seeds:
        cfg = apply_overrides(base, args)
        raw = cfg.to_dict()
        raw["seed"] = seed
        cfg = ExperimentConfig.from_dict(raw)
        try:
            summary, test, gates = run_one(cfg)
        except (ValueError, FileNotFoundError, OSError, RuntimeError) as exc:
            print(f"[model1] run error (seed {seed}): {exc}", file=sys.stderr)
            return 1 if not isinstance(exc, (ValueError, FileNotFoundError, OSError)) else 2
        report_one(summary, test, gates)
        row = {"seed": seed, "run_dir": summary["run_dir"],
               "epochs": summary.get("epochs_run"),
               "best_epoch": summary.get("best_epoch"),
               "passed": gates.passed, "failures": list(gates.failures)}
        row.update({k: float(test[k]) for k in
                    ("axis_accuracy", "offset_mae", "expected_cost_ratio",
                     "oracle_cost_ratio")})
        row.update({k: float(test[k]) for k in
                    ("cost_ratio_sah", "best_constant_cost_ratio_sah", "regret_vs_best_constant")
                    if k in test})
        rows.append(row)
        (Path(summary["run_dir"]) / "acceptance.json").write_text(
            json.dumps({"run_dir": summary["run_dir"], "summary": summary,
                        "test": test, "gates": gates.as_dict()}, indent=2),
            encoding="utf-8")

    if len(rows) > 1:
        agg = _aggregate(rows)
        print("[model1] seed sweep (test split):")
        for name, key in (("axis accuracy", "axis_accuracy"),
                          ("offset MAE", "offset_mae"),
                          ("E[C]/C_best", "expected_cost_ratio"),
                          ("cost / C_SAH", "cost_ratio_sah"),
                          ("regret vs const", "regret_vs_best_constant")):
            if key not in agg:
                continue
            s = agg[key]
            print(f"    {name:14s} {s['mean']:.4f} +- {s['std']:.4f} "
                  f"(min {s['min']:.4f}, max {s['max']:.4f})")
        print(f"[model1] gates: {agg['passing_seeds']}/{len(rows)} seeds pass")
        sweep_path = (Path(config.section("logging")["out_dir"])
                      / f"model1_seed_sweep_{rows[0]['seed']}-{len(rows)}seeds.json")
        sweep_path.parent.mkdir(parents=True, exist_ok=True)
        sweep_path.write_text(json.dumps(agg, indent=2), encoding="utf-8")
        print(f"[model1] wrote {sweep_path}")
        if args.strict and agg["passing_seeds"] != len(rows):
            return 1
        return 0

    if args.strict and not rows[0]["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
