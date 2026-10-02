"""
Grid-sweep CLI (tools/training/nosp_train/sweep.py).

    python -m nosp_train.sweep --base configs/model1_soft_ce.yaml \
        --grid configs/sweep_grid.yaml --out sweeps/ [--dry-run]

Expands the grid file (dotted keys -> value lists) as a Cartesian product,
deep-overrides the base config per point, runs each experiment through the
same runner as `train.py`, and writes `sweep_summary.csv` plus a Markdown
summary table to stdout (tracker `sweep-runner`).
"""

from __future__ import annotations

import argparse
import csv
import itertools
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import yaml

from nosp_train.experiment import ExperimentConfig, RunDirectory
from nosp_train import train as train_mod


def expand_grid(grid: Mapping[str, Sequence[Any]]) -> List[Dict[str, Any]]:
    """Cartesian product over {dotted.key: [values...]} in stable key order."""
    if not grid:
        raise ValueError("grid must contain at least one parameter")
    keys = list(grid.keys())
    for key in keys:
        values = grid[key]
        if not isinstance(values, (list, tuple)) or len(values) == 0:
            raise ValueError(f"grid entry {key!r} must be a non-empty list")
    combos: List[Dict[str, Any]] = []
    for values in itertools.product(*(grid[k] for k in keys)):
        combos.append(dict(zip(keys, values)))
    return combos


def apply_overrides(config: ExperimentConfig,
                    overrides: Mapping[str, Any]) -> ExperimentConfig:
    """Apply dotted-key overrides (e.g. model.hidden_width) to a config."""
    raw = config.to_dict()
    for dotted, value in overrides.items():
        node = raw
        parts = dotted.split(".")
        for part in parts[:-1]:
            if part not in node or not isinstance(node[part], dict):
                raise ValueError(f"unknown config section in override {dotted!r}")
            node = node[part]
        if parts[-1] not in node:
            raise ValueError(f"unknown config key in override {dotted!r}")
        node[parts[-1]] = value
    return ExperimentConfig.from_dict(raw)


def run_sweep(base: ExperimentConfig,
              grid: Mapping[str, Sequence[Any]],
              out_dir: Path,
              run_fn: Optional[Callable[[ExperimentConfig], Mapping[str, Any]]] = None,
              dry_run: bool = False) -> List[Dict[str, Any]]:
    """
    Run every grid point and write sweep_summary.csv (params + reported
    metrics). `run_fn` defaults to the train runner (dry-run aware).
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    combos = expand_grid(grid)

    if run_fn is None:
        run_fn = lambda cfg: train_mod.run(cfg, dry_run=dry_run)  # noqa: E731

    rows: List[Dict[str, Any]] = []
    for i, overrides in enumerate(combos):
        cfg = apply_overrides(base, overrides)
        cfg.raw["name"] = f"{base.name}_s{i:03d}"
        cfg.raw["logging"]["out_dir"] = str(out_dir / "runs")
        cfg.validate()

        summary = dict(run_fn(cfg))
        row: Dict[str, Any] = {"sweep_index": i,
                               "status": summary.get("status", "?")}
        for dotted, value in sorted(overrides.items()):
            row[dotted] = value
        row["best_monitor_value"] = summary.get("best_monitor_value")
        row["best_epoch"] = summary.get("best_epoch")
        row["epochs_run"] = summary.get("epochs_run")
        row["run_dir"] = summary.get("run_dir")
        rows.append(row)

    fields: List[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with (out_dir / "sweep_summary.csv").open("w", newline="",
                                              encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def format_markdown_table(rows: List[Mapping[str, Any]]) -> str:
    """Render the sweep results as a Markdown table (stdout summary)."""
    if not rows:
        return "(no sweep results)"
    fields: List[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    lines = ["| " + " | ".join(fields) + " |",
             "|" + "|".join([" --- "] * len(fields)) + "|"]
    for row in rows:
        cells = []
        for key in fields:
            value = row.get(key)
            if isinstance(value, float):
                cells.append(f"{value:.6g}")
            else:
                cells.append("" if value is None else str(value))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv: Optional[list] = None) -> int:
    parser = argparse.ArgumentParser(prog="nosp_train.sweep",
                                     description="Grid sweep over experiment configs.")
    parser.add_argument("--base", required=True, help="base experiment YAML")
    parser.add_argument("--grid", required=True, help="grid YAML (dotted keys -> lists)")
    parser.add_argument("--out", required=True, help="sweep output directory")
    parser.add_argument("--dry-run", action="store_true",
                        help="run every point through the dry-run path")
    args = parser.parse_args(argv)

    try:
        base = ExperimentConfig.load_yaml(args.base)
        grid = yaml.safe_load(Path(args.grid).read_text(encoding="utf-8"))
        if not isinstance(grid, Mapping):
            raise ValueError("grid file must contain a YAML mapping")
        rows = run_sweep(base, grid, Path(args.out), dry_run=args.dry_run)
    except (ValueError, OSError) as exc:
        print(f"[sweep] error: {exc}", file=sys.stderr)
        return 2

    print(format_markdown_table(rows))
    print(f"[sweep] {len(rows)} runs -> {Path(args.out) / 'sweep_summary.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
