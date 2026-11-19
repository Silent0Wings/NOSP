#!/usr/bin/env python3
"""Model 1 hyperparameter sweep with rule-4 selection hygiene (backlog
`model1-generalizer` -> `hparam-tuning`, owner unfreeze).

    python tools/training/model1_tune.py screen  [--out DIR]
    python tools/training/model1_tune.py confirm [--out DIR] [--top 3]

* The trial space is declared in TRIALS below and written to <out>/space.json
  before the first run, so it cannot be widened after results are seen.
* screen  : every trial, seed 1337, on bunny_dataset_5000 (interleaved split).
* confirm : the `--top` trials ranked by VALIDATION metrics only, on seeds
            1337 / 2024 / 7. The plan's gate (axis accuracy > 0.90 and offset
            MAE < 0.05 on the TEST split, every seed) is evaluated only here.
* Every (trial, seed) result is appended to <out>/results.jsonl; a rerun skips
  pairs already recorded (resume).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

TRAINING_DIR = Path(__file__).resolve().parent
REPO_ROOT = TRAINING_DIR.parent.parent
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train import model1  # noqa: E402
from nosp_train import train as train_mod  # noqa: E402
from nosp_train.experiment import ExperimentConfig  # noqa: E402
from nosp_train.sweep import apply_overrides  # noqa: E402

BASE_CONFIG = TRAINING_DIR / "configs" / "model1_generalizer.yaml"
DATASET = ".ignore/benchmark_results/bunny_dataset_5000.nospds"
SCREEN_SEEDS = [1337]
CONFIRM_SEEDS = [1337, 2024, 7]
DEFAULT_OUT = REPO_ROOT / ".ignore" / "training_runs" / "model1_tune"

# Declared before any result (rule 4). Each trial: a name and dotted overrides
# on top of configs/model1_generalizer.yaml (hidden 128, depth 4, L 6,
# expected_cost, lr 1e-3, wd 1e-4, lambda_offset 1.0, 100 epochs, patience 20).
def _bands(L: int) -> Dict[str, Any]:
    return {"model.fourier_L": L, "encoding.L": L}


TRIALS: List[Dict[str, Any]] = [
    # 1. Five loss functions at the default size.
    *({"name": f"loss_{k}", "overrides": {"loss.kind": k}} for k in model1.LOSS_KINDS),
    # 2. Capacity (width x depth) under the two label-fitting losses.
    *({"name": f"cap_{k}_w{w}_d{d}",
       "overrides": {"loss.kind": k, "model.hidden_width": w, "model.depth": d}}
      for k in ("hard_ce", "near_tie_ce") for w in (256, 512) for d in (2, 8)),
    # 3. Encoding bandwidth (Fourier bands).
    *({"name": f"bands_hard_ce_L{L}", "overrides": {"loss.kind": "hard_ce", **_bands(L)}}
      for L in (2, 3, 4, 8, 10)),
    # 4. Optimisation.
    *({"name": f"lr_hard_ce_{lr:g}", "overrides": {"loss.kind": "hard_ce", "optim.lr": lr}}
      for lr in (3e-4, 3e-3)),
    *({"name": f"wd_hard_ce_{wd:g}", "overrides": {"loss.kind": "hard_ce", "optim.weight_decay": wd}}
      for wd in (0.0, 1e-3)),
    # 5. Offset weighting (the MAE half of the gate).
    *({"name": f"lambda_off_expected_cost_{lo:g}",
       "overrides": {"loss.kind": "expected_cost", "loss.lambda_offset": lo}}
      for lo in (0.25, 4.0)),
    # 6. Longer training for the largest model.
    {"name": "long_hard_ce_w512_d8",
     "overrides": {"loss.kind": "hard_ce", "model.hidden_width": 512, "model.depth": 8,
                   "optim.epochs": 300, "optim.patience": 50}},
]


# Round 2, declared after round 1 showed that fewer Fourier bands generalize
# better (best: L = 2). Its own --out keeps round 1's declared space untouched.
TRIALS_ROUND2: List[Dict[str, Any]] = [
    *({"name": f"r2_{k}_L{L}_w{w}",
       "overrides": {"loss.kind": k, "model.hidden_width": w, **_bands(L),
                     "optim.epochs": 300, "optim.patience": 60}}
      for k in ("hard_ce", "expected_cost") for L in (1, 2) for w in (64, 128)),
    *({"name": f"r2_{k}_noenc_w{w}",
       "overrides": {"loss.kind": k, "model.hidden_width": w, "encoding.ablation": True,
                     "optim.epochs": 300, "optim.patience": 60}}
      for k in ("hard_ce", "expected_cost") for w in (64, 128)),
]
ROUNDS = {1: TRIALS, 2: TRIALS_ROUND2}


def val_score(row: Dict[str, Any]) -> tuple:
    """Selection key from VALIDATION metrics only: gates passed, then accuracy, then -MAE."""
    v = row["val"]
    passed = int(v["axis_accuracy"] > model1.GATE_AXIS_ACCURACY) + int(v["offset_mae"] < model1.GATE_OFFSET_MAE)
    return (passed, v["axis_accuracy"], -v["offset_mae"])


def run_trial(trial: Dict[str, Any], seed: int, out: Path) -> Dict[str, Any]:
    base = ExperimentConfig.load_yaml(str(BASE_CONFIG))
    over = {"data.dataset": DATASET, "seed": seed, "logging.out_dir": str(out / "runs"),
            **trial["overrides"]}
    raw = base.to_dict()
    raw["seed"] = seed
    cfg = apply_overrides(ExperimentConfig.from_dict(raw),
                          {k: v for k, v in over.items() if k != "seed"})
    t0 = time.perf_counter()
    session = model1.TrainingSession(cfg)
    summary = train_mod.run(cfg, epoch_fn=session.epoch_fn, payload_fn=session.payload_fn)
    val = session.evaluate_split("val")
    test = session.evaluate_test()
    gates = model1.check_acceptance(test)
    return {"trial": trial["name"], "seed": seed, "overrides": trial["overrides"],
            "epochs": summary.get("epochs_run"), "best_epoch": summary.get("best_epoch"),
            "seconds": round(time.perf_counter() - t0, 1), "val": val, "test": test,
            "test_gates_passed": gates.passed, "run_dir": summary.get("run_dir")}


def load_results(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def run_many(pairs, out: Path) -> None:
    results_path = out / "results.jsonl"
    done = {(r["trial"], r["seed"]) for r in load_results(results_path)}
    for trial, seed in pairs:
        if (trial["name"], seed) in done:
            continue
        row = run_trial(trial, seed, out)
        with results_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        v, t = row["val"], row["test"]
        print(f"[tune] {row['trial']:32s} seed {seed:4d} | val acc {v['axis_accuracy']:.4f} "
              f"mae {v['offset_mae']:.4f} | test acc {t['axis_accuracy']:.4f} "
              f"tie-acc {t['tie_aware_axis_accuracy']:.4f} mae {t['offset_mae']:.4f} "
              f"E[C]/C_best {t['expected_cost_ratio']:.4f} | {row['seconds']:.0f}s", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=("screen", "confirm"))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--round", type=int, default=1, choices=sorted(ROUNDS))
    args = ap.parse_args()
    trials = ROUNDS[args.round]
    if args.round != 1 and args.out == DEFAULT_OUT:
        args.out = DEFAULT_OUT.with_name(f"model1_tune_r{args.round}")
    args.out.mkdir(parents=True, exist_ok=True)

    space = args.out / "space.json"
    declared = {"dataset": DATASET, "base": str(BASE_CONFIG.relative_to(REPO_ROOT)),
                "screen_seeds": SCREEN_SEEDS, "confirm_seeds": CONFIRM_SEEDS,
                "selection": "validation split only: gates passed, then axis accuracy, then -MAE",
                "trials": trials}
    if space.is_file() and json.loads(space.read_text(encoding="utf-8")) != declared:
        print("[tune] space.json differs from TRIALS: the space may not change after results exist "
              "(rule 4). Use a new --out.", file=sys.stderr)
        return 2
    space.write_text(json.dumps(declared, indent=2), encoding="utf-8")

    if args.stage == "screen":
        run_many([(t, s) for t in trials for s in SCREEN_SEEDS], args.out)
        return 0

    screen = [r for r in load_results(args.out / "results.jsonl") if r["seed"] == SCREEN_SEEDS[0]]
    ranked = sorted(screen, key=val_score, reverse=True)[: args.top]
    chosen = [t for t in trials if t["name"] in {r["trial"] for r in ranked}]
    print("[tune] confirm (chosen on validation):", ", ".join(t["name"] for t in chosen))
    run_many([(t, s) for t in chosen for s in CONFIRM_SEEDS], args.out)
    rows = [r for r in load_results(args.out / "results.jsonl") if r["trial"] in {t["name"] for t in chosen}]
    for t in chosen:
        rs = [r for r in rows if r["trial"] == t["name"] and r["seed"] in CONFIRM_SEEDS]
        ok = all(r["test_gates_passed"] for r in rs) and len(rs) == len(CONFIRM_SEEDS)
        print(f"[tune] {t['name']}: gate {'PASS' if ok else 'FAIL'} on {sum(r['test_gates_passed'] for r in rs)}"
              f"/{len(rs)} seeds")
    return 0


if __name__ == "__main__":
    sys.exit(main())
