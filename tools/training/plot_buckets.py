"""Plots for cached partition buckets (backlog `cached-partition-buckets`, sub-task `regions-and-plots`).

Reads the outputs of `nosp_bucket_select --out DIR` (curve.csv, assignment.csv, buckets.csv,
suggestion.json) and writes, next to them (or into --out):

- coverage_curve.png: selection coverage and mean best rho versus the bucket count n, the held-out
  coverage when the run had a held-out split, the knee and the smallest full-coverage n marked.
- regions_n<k>.png: equirectangular map (azimuth x elevation of the camera direction from the look
  centre), one categorical colour per bucket slot, held-out poses as hollow markers, poses no bucket
  covers as grey crosses (the valleys). k is the chosen n of the run.
- landscape_n<k>.png: the landscape L(p) = best rho over the buckets, sequential palette (peaks bright,
  valleys dark), with the retention-threshold contour (0.90 by default) drawn through the poses;
  flat poses (L undefined) are hollow grey.

The look centre is not stored in the CSVs: it defaults to the centroid of the pose positions (the
orbit shells are symmetric about the mesh centre) and can be given with --center X,Y,Z.
Elevation = asin(y / |d|), azimuth = atan2(z, x) in degrees (the replay's Y-up orbit convention).

    python tools/training/plot_buckets.py DIR [--out OUTDIR] [--center X,Y,Z]
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # headless backend
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.tri as mtri  # noqa: E402
import numpy as np  # noqa: E402

# Okabe-Ito colour-blind-safe categorical colours; slots beyond 8 reuse the colours with another marker.
CATEGORICAL = ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442", "#999999"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "h"]
BG = "#121216"
PANEL = "#1e1e24"
FG = "#e0e0e0"
GRID = "#333340"
UNCOVERED = "#8a8a94"


def _float(text: str) -> float:
    """CSV number: nan / inf / -inf are spelled the way nosp_bucket_select writes them."""
    t = text.strip().lower()
    if t in ("", "null", "none"):
        return math.nan
    return float(t)


def read_curve(path: Path) -> list[dict]:
    """curve.csv: one row per n (selection figures, plus held-out figures when present)."""
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            held = row.get("heldout_coverage", "")
            rows.append({
                "n": int(row["n"]),
                "coverage": _float(row["coverage"]),
                "nonflat_coverage": _float(row["nonflat_coverage"]),
                "mean_best_rho": _float(row["mean_best_rho"]),
                "heldout_coverage": _float(held) if held.strip() else math.nan,
            })
    if not rows:
        raise ValueError(f"{path}: no rows")
    return rows


def read_assignment(path: Path) -> list[dict]:
    """assignment.csv: one row per pose."""
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rows.append({
                "pose_index": int(row["pose_index"]),
                "pos": (_float(row["pos_x"]), _float(row["pos_y"]), _float(row["pos_z"])),
                "heldout": int(row["heldout"]),
                "flat": int(row["flat"]),
                "covered": int(row["covered"]),
                "slot": int(row["bucket_slot"]),
                "rho": _float(row["rho_best"]),
            })
    if not rows:
        raise ValueError(f"{path}: no rows")
    return rows


def read_buckets(path: Path) -> list[dict]:
    """buckets.csv: one row per chosen bucket."""
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rows.append({
                "slot": int(row["slot"]),
                "candidate": int(row["candidate"]),
                "axis": int(row["axis"]),
                "offset": _float(row["offset"]),
                "region_share": _float(row["region_share"]),
                "mean_rho_inside": _float(row["mean_rho_inside"]),
            })
    return rows


def read_suggestion(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def direction_angles(pos: tuple[float, float, float], center: tuple[float, float, float]) -> tuple[float, float]:
    """(azimuth, elevation) in degrees of the direction from `center` to `pos` (Y up)."""
    dx, dy, dz = pos[0] - center[0], pos[1] - center[1], pos[2] - center[2]
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length == 0.0:
        return 0.0, 0.0
    az = math.degrees(math.atan2(dz, dx)) % 360.0
    el = math.degrees(math.asin(max(-1.0, min(1.0, dy / length))))
    return az, el


def pose_center(assignment: list[dict]) -> tuple[float, float, float]:
    n = len(assignment)
    return (
        sum(a["pos"][0] for a in assignment) / n,
        sum(a["pos"][1] for a in assignment) / n,
        sum(a["pos"][2] for a in assignment) / n,
    )


def _style_axes(ax, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_facecolor(PANEL)
    ax.set_title(title, color="#ffffff", fontsize=12, pad=10)
    ax.set_xlabel(xlabel, color=FG, fontsize=10)
    ax.set_ylabel(ylabel, color=FG, fontsize=10)
    ax.tick_params(colors="#a0a0a0")
    ax.grid(color=GRID, linestyle=":", linewidth=0.8)
    for spine in ax.spines.values():
        spine.set_color(GRID)


def _legend(ax, **kwargs):
    return ax.legend(facecolor="#2a2a32", edgecolor="#444450", labelcolor="#ffffff", fontsize=8, **kwargs)


def _save(fig, out: Path) -> None:
    fig.patch.set_facecolor(BG)
    fig.tight_layout()
    fig.savefig(out, facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)


def plot_coverage_curve(curve: list[dict], suggestion: dict, out: Path) -> None:
    ns = [r["n"] for r in curve]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    ax.plot(ns, [r["coverage"] for r in curve], color="#56B4E9", marker="o", ms=3, label="coverage (selection poses)")
    ax.plot(ns, [r["mean_best_rho"] for r in curve], color="#E69F00", marker="s", ms=3, label="mean best rho (selection)")
    held = [r["heldout_coverage"] for r in curve]
    if any(not math.isnan(h) for h in held):
        ax.plot(ns, held, color="#009E73", marker="^", ms=3, linestyle="--", label="coverage (held-out poses)")
    knee = suggestion.get("knee_n")
    full = suggestion.get("full_coverage_n")
    if knee is not None:
        ax.axvline(knee, color="#D55E00", linestyle="--", linewidth=1.2, label=f"knee n = {knee}")
    if full is not None:
        ax.axvline(full, color="#CC79A7", linestyle=":", linewidth=1.4, label=f"smallest full-coverage n = {full}")
    else:
        ax.text(0.98, 0.04, "no full coverage within the curve (valleys remain)", transform=ax.transAxes,
                ha="right", color=FG, fontsize=8)
    ax.set_ylim(0.0, 1.05)
    _style_axes(ax, "Bucket coverage curve", "number of buckets n", "fraction")
    _legend(ax, loc="lower right")
    _save(fig, out)


def _angles(assignment: list[dict], center: tuple[float, float, float]):
    az = np.array([direction_angles(a["pos"], center)[0] for a in assignment])
    el = np.array([direction_angles(a["pos"], center)[1] for a in assignment])
    return az, el


def plot_regions(assignment: list[dict], n_buckets: int, center, out: Path) -> None:
    az, el = _angles(assignment, center)
    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    covered = np.array([a["covered"] == 1 and a["slot"] >= 0 for a in assignment])
    held = np.array([a["heldout"] == 1 for a in assignment])
    slots = np.array([a["slot"] for a in assignment])
    for slot in range(n_buckets):
        sel = covered & (slots == slot)
        if not sel.any():
            continue
        color = CATEGORICAL[slot % len(CATEGORICAL)]
        marker = MARKERS[(slot // len(CATEGORICAL)) % len(MARKERS)]
        train = sel & ~held
        test = sel & held
        if train.any():
            ax.scatter(az[train], el[train], s=34, c=color, marker=marker, edgecolors="#ffffff", linewidths=0.3,
                       label=f"bucket {slot}")
        if test.any():
            ax.scatter(az[test], el[test], s=40, facecolors="none", edgecolors=color, marker=marker, linewidths=1.2,
                       label=None if train.any() else f"bucket {slot} (held-out)")
    valley = ~covered
    if valley.any():
        ax.scatter(az[valley], el[valley], s=36, c=UNCOVERED, marker="x", linewidths=1.2,
                   label=f"uncovered ({int(valley.sum())})")
    ax.set_xlim(-5, 365)
    ax.set_ylim(-95, 95)
    _style_axes(ax, f"Bucket regions (n = {n_buckets}; hollow = held-out)", "azimuth (deg)", "elevation (deg)")
    if n_buckets <= 12:
        _legend(ax, loc="center left", bbox_to_anchor=(1.01, 0.5))
    _save(fig, out)


def plot_landscape(assignment: list[dict], threshold: float, center, out: Path) -> None:
    az, el = _angles(assignment, center)
    rho = np.array([a["rho"] for a in assignment], dtype=float)
    finite = np.isfinite(rho)
    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    if finite.any():
        sc = ax.scatter(az[finite], el[finite], c=rho[finite], cmap="viridis", s=36, edgecolors="#ffffff",
                        linewidths=0.3, vmin=min(0.0, float(rho[finite].min())), vmax=1.0)
        cbar = fig.colorbar(sc, ax=ax, pad=0.02)
        cbar.set_label("L(p) = best rho over the buckets", color=FG, fontsize=10)
        cbar.ax.yaxis.set_tick_params(color=FG, labelcolor=FG)
        # The threshold contour needs a triangulation of at least 3 distinct, non-collinear points.
        pts = np.unique(np.round(np.column_stack([az[finite], el[finite]]), 6), axis=0)
        if len(pts) >= 3:
            try:
                tri = mtri.Triangulation(az[finite], el[finite])
                if rho[finite].min() < threshold < rho[finite].max():
                    ax.tricontour(tri, rho[finite], levels=[threshold], colors=["#ff5555"], linewidths=1.4)
                    ax.plot([], [], color="#ff5555", linewidth=1.4, label=f"rho = {threshold:g} contour")
            except (ValueError, RuntimeError):
                pass  # collinear or degenerate pose set: scatter only
    flat = ~finite
    if flat.any():
        ax.scatter(az[flat], el[flat], s=40, facecolors="none", edgecolors=UNCOVERED, linewidths=1.0,
                   label=f"flat / undefined ({int(flat.sum())})")
    ax.set_xlim(-5, 365)
    ax.set_ylim(-95, 95)
    _style_axes(ax, "Landscape L(p): peaks bright, valleys dark", "azimuth (deg)", "elevation (deg)")
    if flat.any() or ax.get_legend_handles_labels()[0]:
        _legend(ax, loc="lower left")
    _save(fig, out)


def generate_all_plots(input_dir: Path, output_dir: Path, center: tuple[float, float, float] | None = None) -> list[Path]:
    """Write the three plots; returns the files written."""
    for name in ("curve.csv", "assignment.csv", "suggestion.json"):
        if not (input_dir / name).exists():
            raise FileNotFoundError(f"Missing {input_dir / name}")
    output_dir.mkdir(parents=True, exist_ok=True)
    curve = read_curve(input_dir / "curve.csv")
    assignment = read_assignment(input_dir / "assignment.csv")
    suggestion = read_suggestion(input_dir / "suggestion.json")
    chosen = int(suggestion.get("chosen_n", 0)) or (max(a["slot"] for a in assignment) + 1)
    threshold = float(suggestion.get("retention_threshold") or 0.9)
    centre = center if center is not None else pose_center(assignment)

    written = []
    out = output_dir / "coverage_curve.png"
    plot_coverage_curve(curve, suggestion, out)
    written.append(out)
    out = output_dir / f"regions_n{chosen}.png"
    plot_regions(assignment, chosen, centre, out)
    written.append(out)
    out = output_dir / f"landscape_n{chosen}.png"
    plot_landscape(assignment, threshold, centre, out)
    written.append(out)
    return written


def _parse_center(text: str) -> tuple[float, float, float]:
    parts = [float(p) for p in text.split(",")]
    if len(parts) != 3:
        raise argparse.ArgumentTypeError("--center needs X,Y,Z")
    return parts[0], parts[1], parts[2]


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot nosp_bucket_select outputs.")
    parser.add_argument("dir", help="nosp_bucket_select --out directory")
    parser.add_argument("--out", "-o", default=None, help="output directory (default: DIR)")
    parser.add_argument("--center", type=_parse_center, default=None, help="look centre X,Y,Z (default: pose centroid)")
    args = parser.parse_args()
    in_dir = Path(args.dir)
    out_dir = Path(args.out) if args.out else in_dir
    try:
        written = generate_all_plots(in_dir, out_dir, args.center)
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(f"plot_buckets: {exc}")
        return 2
    for p in written:
        print(f"wrote {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
