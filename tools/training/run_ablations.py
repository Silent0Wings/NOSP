#!/usr/bin/env python3
"""
Ablation Study Matrix Execution CLI (tools/training/run_ablations.py).

Runs all ablation experiments across Fourier bands, loss functions, and viewpoint counts,
then exports the publication matrix to .ignore/benchmark_results/ablation_study.md.

Usage:
    python tools/training/run_ablations.py [--dry-run] [--out-md path]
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

from nosp_train.ablations import AblationRunner

DEFAULT_REPORT_PATH = REPO_ROOT / ".ignore" / "benchmark_results" / "ablation_study.md"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run NOSP Model 1 Ablation Study Matrix")
    parser.add_argument("--dry-run", action="store_true", help="Run simulated quick sweep without PyTorch training")
    parser.add_argument("--out-md", type=str, default=str(DEFAULT_REPORT_PATH), help="Path for markdown export")
    args = parser.parse_args()

    print("==================================================================")
    print("           NOSP Model 1 Parametric Ablation Study Runner          ")
    print("==================================================================")
    print(f"Mode: {'DRY RUN (Fast)' if args.dry_run else 'FULL PYTORCH EXECUTION'}")
    print(f"Report Target: {args.out_md}\n")

    runner = AblationRunner()
    results = runner.run_all(dry_run=args.dry_run)

    out_path = Path(args.out_md)
    runner.export_report(results, out_path)

    md_table = runner.format_markdown_table(results)
    print(md_table)
    print(f"\nSuccessfully generated ablation matrix report: {out_path}")


if __name__ == "__main__":
    main()
