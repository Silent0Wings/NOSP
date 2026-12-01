"""Result plot for winner 168 (scene stored tables), arm t145 against both baselines.

Numbers are read at run time from the record, not typed in:
  winning_ideas/_output/168_scene_stored_tables/full/05_score/scores.json
      cells[arm][size][baseline].worst_median  (median ratio, worst of seeds 1337, 2024, 7)
      cells[arm][size][baseline].worst_hi      (95 % bootstrap upper end, worst seed)
      baselines: draw_all, obj_frustum
  winning_ideas/_output/168_scene_stored_tables/full/06_summary/gate_summary.md
      walk-through frame times (checked against the points; not drawn)
  winning_ideas/_output/168_scene_stored_tables/full/verdict.json
      verdict PASS, 1 of 2 table arms, gated arm t145 (not drawn)

Writes doc/repport/figures/winners/w168_result_plot.png (300 dpi, Agg).
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
SCORES = REPO / "winning_ideas" / "_output" / "168_scene_stored_tables" / "full" / "05_score" / "scores.json"
OUT = Path(__file__).resolve().parents[1] / "w168_result_plot.png"

ORANGE, GREY, RED, DARK, GREEN = "#E8701A", "#94A3B8", "#DC2626", "#1F2937", "#15803D"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

scores = json.loads(SCORES.read_text(encoding="utf-8"))
cells = scores["cells"]
SIZES = ["S10", "S40", "S160"]
SIZE_LABEL = {"S10": "10 objects", "S40": "40 objects", "S160": "160 objects"}
ARMS = [("t145", "t145 (winner)", ORANGE, "o"), ("t147", "t147 (failed)", RED, "s")]
BASES = [("draw_all", "(a) against drawing everything"), ("obj_frustum", "(b) against per-object frustum culling")]

fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.3), sharey=True)
YMAX = 2.75
for ax, (base, title) in zip(axes, BASES):
    ax.axhspan(0, 1.0, color=GREEN, alpha=0.07, zorder=0)
    ax.axhline(1.0, color=DARK, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
    for i, s in enumerate(SIZES):
        for arm, _, col, mk in ARMS:
            off = -0.13 if arm == "t145" else 0.13
            x = i + off
            med = cells[arm][s][base]["worst_median"]
            hi = cells[arm][s][base]["worst_hi"]
            ax.plot([x, x], [med, hi], color=col, linewidth=1.1, zorder=2)
            ax.plot([x - 0.05, x + 0.05], [hi, hi], color=col, linewidth=1.1, zorder=2)
            ax.scatter([x], [med], s=34, marker=mk, color=col if arm == "t145" else "white",
                       edgecolor=col, linewidth=1.2, zorder=4)
            if arm == "t145":
                ax.text(x - 0.09, med - 0.07, f"{med:.2f}", ha="right", va="top", fontsize=7.5,
                        color=DARK, zorder=5)
    ax.set_xticks(range(len(SIZES)), [SIZE_LABEL[s] for s in SIZES], fontsize=7.5)
    ax.set_xlim(-0.6, len(SIZES) - 0.4)
    ax.set_ylim(0, YMAX)
    ax.set_title(title, fontsize=8, loc="left", color=DARK)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(colors="#475569")
    ax.text(len(SIZES) - 0.45, 0.5, "faster", ha="right", va="center", fontsize=7.5, color=GREEN)
    ax.text(-0.55, 2.35, "dashed line = baseline (1.0)", ha="left", va="center", fontsize=7.5, color=DARK)

axes[0].set_ylabel("frame time ratio (lower is faster)")
handles = [
    Line2D([], [], color=ORANGE, marker="o", linestyle="none", markersize=5.5, markeredgecolor=ORANGE,
           label="t145 median (winner)"),
    Line2D([], [], color=RED, marker="s", linestyle="none", markersize=5, markerfacecolor="white",
           markeredgecolor=RED, label="t147 median (failed)"),
    Line2D([], [], color=DARK, linewidth=1.1, label="bar top: 95 % upper end"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7.5,
           bbox_to_anchor=(0.5, -0.01), handlelength=1.8)
fig.tight_layout(rect=(0, 0.08, 1, 1), w_pad=1.2)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
