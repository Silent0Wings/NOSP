#!/usr/bin/env python3
"""
Plots for the path-specialized partition (tools/training/plot_path_tree.py).

    python tools/training/plot_path_tree.py DIR [--out DIR/plots]

DIR holds one subfolder per path, each with the CSVs of `nosp_path_tree build`:
report.csv, per_frame.csv and leaf_depth.csv. Writes PNGs (default DIR/plots/):

  per_frame_ratio.png  per path: path-tree cost / SAH cost per frame, one line per alpha.
  alpha_sweep.png      per path: cost ratio vs alpha on train and held-out rays, with the
                       best-root-plane tree as a dashed reference on held-out rays.
  leaf_depth.png       per path: triangles per leaf depth, SAH vs the alpha = 1 tree.

The depth-vs-density scatter of the backlog entry is not produced: `nosp_path_tree` writes
no per-leaf or per-triangle ray density, so there is no such data to plot, and leaf_depth.png
is not a substitute for it.

A panel whose CSV is missing or has other columns is skipped with a printed note. Exit 0
when at least one PNG was written, 2 when DIR is missing or nothing could be plotted.
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPORT_COLS = ("tree", "alpha", "raySet", "costRatioVsSah")
FRAME_COLS = ("tree", "alpha", "frame", "costRatio")
DEPTH_COLS = ("tree", "alpha", "depth", "primCount")
# Fixed order, so one alpha keeps its colour on every panel.
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300")
MUTED = "#52514e"
GRID = "#e4e3df"


def read_rows(path: Path, needed: Sequence[str]) -> Optional[List[Dict[str, str]]]:
    if not path.is_file():
        print(f"skip: {path} is missing")
        return None
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if not reader.fieldnames or any(c not in reader.fieldnames for c in needed):
            print(f"skip: {path} does not have the columns {list(needed)}")
            return None
        rows = list(reader)
    if not rows:
        print(f"skip: {path} has no rows")
        return None
    return rows


def path_dirs(root: Path) -> List[Path]:
    return sorted(d for d in root.iterdir() if d.is_dir() and d.name != "plots")


def style(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=10, loc="left")
    ax.set_xlabel(xlabel, fontsize=9, color=MUTED)
    ax.set_ylabel(ylabel, fontsize=9, color=MUTED)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(labelsize=8, colors=MUTED)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def panels(count: int):
    fig, axes = plt.subplots(1, count, figsize=(4.6 * count, 3.6), squeeze=False, sharey=True)
    return fig, list(axes[0])


def finish(fig, out: Path) -> Path:
    fig.tight_layout()
    fig.savefig(out, dpi=140)
    plt.close(fig)
    print(f"wrote {out}")
    return out


def plot_per_frame(dirs: Sequence[Path], out: Path) -> Optional[Path]:
    data = {d.name: read_rows(d / "per_frame.csv", FRAME_COLS) for d in dirs}
    # per_frame.csv also carries root_plane rows, which have no alpha.
    data = {k: [r for r in v if r["tree"] == "path"] for k, v in data.items() if v}
    data = {k: v for k, v in data.items() if v}
    if not data:
        return None
    alphas = sorted({r["alpha"] for rows in data.values() for r in rows}, key=float)
    if len(alphas) > len(SERIES):
        print(f"skip: {len(alphas)} alphas in per_frame.csv, more than {len(SERIES)} series")
        return None
    fig, axes = panels(len(data))
    for ax, (name, rows) in zip(axes, data.items()):
        for i, alpha in enumerate(alphas):
            frames = sorted((int(r["frame"]), float(r["costRatio"])) for r in rows if r["alpha"] == alpha)
            ax.plot([f for f, _ in frames], [v for _, v in frames], color=SERIES[i], linewidth=1.5,
                    label=f"alpha {alpha}")
        ax.axhline(1.0, color=MUTED, linewidth=1.0, linestyle="--")
        style(ax, name, "path frame (train rays)", "path-tree cost / SAH cost")
    axes[0].legend(fontsize=8, frameon=False)
    return finish(fig, out)


def plot_alpha_sweep(dirs: Sequence[Path], out: Path) -> Optional[Path]:
    data = {d.name: read_rows(d / "report.csv", REPORT_COLS) for d in dirs}
    data = {k: v for k, v in data.items() if v}
    if not data:
        return None
    fig, axes = panels(len(data))
    for ax, (name, rows) in zip(axes, data.items()):
        for i, (ray_set, label) in enumerate((("train", "train rays"), ("heldout", "held-out rays"))):
            points = sorted((float(r["alpha"]), float(r["costRatioVsSah"]))
                            for r in rows if r["tree"] == "path" and r["raySet"] == ray_set)
            ax.plot([a for a, _ in points], [v for _, v in points], color=SERIES[i], linewidth=2.0,
                    marker="o", markersize=5, label=label)
        for r in rows:
            if r["tree"] == "root_plane" and r["raySet"] == "heldout":
                ax.axhline(float(r["costRatioVsSah"]), color=SERIES[2], linewidth=1.2, linestyle="--",
                           label="best root plane, held-out")
        ax.axhline(1.0, color=MUTED, linewidth=1.0, linestyle=":", label="static SAH")
        style(ax, name, "alpha", "cost / SAH cost")
    axes[0].legend(fontsize=8, frameon=False)
    return finish(fig, out)


def plot_leaf_depth(dirs: Sequence[Path], out: Path) -> Optional[Path]:
    data = {d.name: read_rows(d / "leaf_depth.csv", DEPTH_COLS) for d in dirs}
    data = {k: v for k, v in data.items() if v}
    if not data:
        return None
    fig, axes = panels(len(data))
    for ax, (name, rows) in zip(axes, data.items()):
        for i, (label, pick) in enumerate((
            ("static SAH", lambda r: r["tree"] == "sah"),
            ("path tree, alpha 1", lambda r: r["tree"] == "path" and r["alpha"] and float(r["alpha"]) == 1.0),
        )):
            points = sorted((int(r["depth"]), int(r["primCount"])) for r in rows if pick(r))
            ax.plot([d for d, _ in points], [c for _, c in points], color=SERIES[i], linewidth=2.0,
                    marker="o", markersize=5, label=label)
        style(ax, name, "leaf depth", "triangles at this depth")
    axes[0].legend(fontsize=8, frameon=False)
    return finish(fig, out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Plots for the path-specialized partition")
    parser.add_argument("dir", type=Path)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    if not args.dir.is_dir():
        print(f"error: {args.dir} is not a directory", file=sys.stderr)
        return 2
    dirs = path_dirs(args.dir)
    out = args.out if args.out is not None else args.dir / "plots"
    out.mkdir(parents=True, exist_ok=True)
    written = [
        plot_per_frame(dirs, out / "per_frame_ratio.png"),
        plot_alpha_sweep(dirs, out / "alpha_sweep.png"),
        plot_leaf_depth(dirs, out / "leaf_depth.png"),
    ]
    if not any(written):
        print(f"error: nothing to plot under {args.dir}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
