#!/usr/bin/env python3
"""
Ablation Study Matrix Execution CLI (tools/training/run_ablations.py).

Runs every ablation (Fourier bands, loss formulation, viewpoint count) on the real
config-driven training pipeline (see nosp_train/ablations.py), once per seed, then
exports the measured matrix to .ignore/benchmark_results/ablation_study.md.

--plan resolves and prints the configs without training or writing a report. A
full run needs torch and the dataset named by the base config; it refuses
otherwise rather than producing numbers.

Usage:
    python tools/training/run_ablations.py --plan
    python tools/training/run_ablations.py [--seeds 1337,2024,7] [--config path] [--out-md path]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINING_DIR = REPO_ROOT / "tools" / "training"
for p in (str(TRAINING_DIR), str(REPO_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from nosp_train.ablations import (
    DEFAULT_BASE_CONFIG,
    DEFAULT_OUT_DIR,
    DEFAULT_REPORT_PATH,
    AblationRunner,
)


def _parse_seeds(text: str) -> tuple:
    seeds = tuple(int(s) for s in text.split(",") if s.strip())
    if not seeds:
        raise argparse.ArgumentTypeError("--seeds needs at least one integer")
    return seeds


def main() -> int:
    parser = argparse.ArgumentParser(description="Run NOSP Model 1 Ablation Study Matrix")
    parser.add_argument("--config", type=Path, default=DEFAULT_BASE_CONFIG,
                        help="base experiment YAML the ablations are applied to")
    parser.add_argument("--seeds", type=_parse_seeds, default=(1337,),
                        help="comma-separated seeds; more than one gives mean +- std")
    parser.add_argument("--out-dir", type=str, default=DEFAULT_OUT_DIR,
                        help="run-directory root for the training runs")
    parser.add_argument("--out-md", type=str, default=str(DEFAULT_REPORT_PATH),
                        help="path for markdown export")
    parser.add_argument("--plan", action="store_true",
                        help="print the resolved configs only; no training, nothing written")
    args = parser.parse_args()

    runner = AblationRunner()

    if args.plan:
        print("PLAN ONLY: no training is run and no metrics are produced.")
        for ablation, cfg in runner.plan(args.config, args.seeds, args.out_dir):
            loss = cfg.section("loss")["kind"]
            enc = cfg.section("encoding")
            n = ablation.sample_count or "full"
            print(f"  {ablation.exp_id:<16} seed={cfg.seed:<6} loss={loss:<14} "
                  f"L={enc['L']} ablation={enc['ablation']!s:<5} N={n}  run={cfg.name}")
        return 0

    print("==================================================================")
    print("           NOSP Model 1 Parametric Ablation Study Runner          ")
    print("==================================================================")
    print(f"Base config: {args.config}")
    print(f"Seeds: {', '.join(str(s) for s in args.seeds)}")
    print(f"Report Target: {args.out_md}\n")

    try:
        results = runner.run_all(args.config, args.seeds, args.out_dir)
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"[ablations] {exc}", file=sys.stderr)
        return 1

    out_path = Path(args.out_md)
    runner.export_report(results, out_path)

    md_table = runner.format_markdown_table(results)
    print(md_table)
    print(f"\nSuccessfully generated ablation matrix report: {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
