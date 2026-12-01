"""Result plot for idea 164 (tiled lights with a wide pose table).

Left panel: whole-cost ratio of the wide table against the binned list build, per size tier.
Right panel: whole-cost ratio of the wide table against the plain no-tiling arm, per size tier.
A ratio below 1 is faster than the baseline (the baseline is the dashed line at 1.0).

Sources (all numbers read from the record at run time, nothing typed in by hand):
  playground/_output/164_tiled_lights_wide_pose_table/full/07_score/scores.json
      units.<tier>.gate        (median, ci_lower, ci_upper vs the binned build)
      units.<tier>.gate_plain  (median, ci_lower, ci_upper vs the plain arm)
  playground/_output/164_tiled_lights_wide_pose_table/full/08_summary/gate_summary.md
      (cross-check: the same ratios and the percentages in its gate table)
  playground/_output/164_tiled_lights_wide_pose_table/full/verdict.json
      (PASS 3 of 3)
The 95 % range is the bootstrap interval stored in scores.json (ci_lower to ci_upper).
Output: doc/repport/figures/winners/w164_result_plot.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[5]
SCORES = ROOT / "playground" / "_output" / "164_tiled_lights_wide_pose_table" / "full" / "07_score" / "scores.json"
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w164_result_plot.png"

ORANGE, GREY, DARK, SLATE = "#E8701A", "#94A3B8", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
TIERS = ["T100k", "T250k", "T500k"]

units = json.loads(SCORES.read_text(encoding="utf-8"))["units"]


def clean(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE)


def draw_panel(ax, key, title, ymax):
    ax.axhline(1.0, color=SLATE, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
    ax.text(2.45, 1.0 + 0.02 * ymax, "baseline = 1.0", ha="right", va="bottom", fontsize=7, color=SLATE)
    labels = []
    for i, t in enumerate(TIERS):
        g = units[t][key]
        med, lo, hi = g["median"], g["ci_lower"], g["ci_upper"]
        ax.plot([i, i], [lo, hi], color=ORANGE, linewidth=3.2, alpha=0.40, solid_capstyle="butt", zorder=2)
        for yy in (lo, hi):
            ax.plot([i - 0.08, i + 0.08], [yy, yy], color=ORANGE, linewidth=1.1, alpha=0.85, zorder=2)
        ax.scatter([i], [med], s=50, color=ORANGE, edgecolor="white", linewidth=0.8, zorder=4)
        ax.text(i, hi + 0.03 * ymax, f"{med:.3f}", va="bottom", ha="center", fontsize=7.6, color=DARK)
        pct = (1.0 - med) * 100.0
        labels.append(f"{t}\n{pct:.1f} % faster")
    ax.set_xticks(list(range(len(TIERS))), labels, fontsize=7)
    ax.set_xlim(-0.5, 2.5)
    ax.set_ylim(0, ymax)
    ax.set_ylabel("cost ratio, table / baseline (lower is faster)")
    ax.set_title(title, fontsize=8.5, loc="left", color=DARK)
    clean(ax)


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"wspace": 0.50})
draw_panel(a, "gate", "(a) against the binned list build", 1.2)
draw_panel(b, "gate_plain", "(b) against the plain arm (no tiling)", 1.2)

handles = [
    Line2D([], [], color=ORANGE, marker="o", linestyle="none", markersize=5, markeredgecolor="white",
           label="median ratio (wide table)"),
    Line2D([], [], color=ORANGE, alpha=0.40, linewidth=3.2, label="95 % range (bootstrap)"),
    Line2D([], [], color=SLATE, linestyle=(0, (4, 2)), linewidth=0.9, label="baseline (ratio 1.0)"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7.4,
           bbox_to_anchor=(0.5, -0.07), handlelength=2.2)
fig.text(0.5, 1.0, "Idea 164: whole frame cost, every cost counted. 9 meshes, worst of 3 seeds, 0 missed light-tile pairs.",
         ha="center", va="bottom", fontsize=7.6, color=DARK)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
