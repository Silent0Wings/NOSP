"""Result plot for winner 174 (scene table + GPU bin pass), full run PASS 3 of 3.

Numbers (all copied from the record, no other source):
  winning_ideas/_output/174_scene_table_gpu_bins_pass/full/06_summary/gate_summary.md
    "Gate: t147_gpu per scene size" table: vs draw_all median and 95 % upper end,
    vs obj_frustum median and 95 % upper end, for S10, S40, S160.
    "Is the GPU bin test worth it?" table: vs t145 (winner 168's stored table alone)
    median and 95 % upper end for S10, S40, S160.
  winning_ideas/_output/174_scene_table_gpu_bins_pass/full/verdict.json (key_metrics; same medians).

Ratios below 1.0 are faster. The whisker runs from the median up to the 95 % upper end.
Writes doc/repport/figures/winners/w174_result.png at 300 dpi.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "w174_result.png")

ORANGE = "#E8701A"
SLATE = "#475569"
GREY = "#94A3B8"
DARK = "#1F2937"
GREEN = "#15803D"
RED = "#DC2626"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

SIZES = ["10 objects", "40 objects", "160 objects"]
# gate_summary.md, "Gate" table: median, 95 % upper end
DRAW_ALL = ([0.5856, 0.4252, 0.2913], [0.6316, 0.5632, 0.3775])
FRUSTUM = ([0.8995, 0.7804, 0.7649], [0.9440, 0.7885, 0.7855])
# gate_summary.md, "Is the GPU bin test worth it?" table, vs t145 (winner 168 table alone)
TABLE = ([1.1176, 0.9861, 0.9522], [1.1508, 1.0143, 0.9592])


def panel(ax, series, title, ylim=(0, 1.3)):
    x = [0, 1, 2]
    w = 0.34
    for i, (lab, (med, up), col) in enumerate(series):
        xs = [v + (i - (len(series) - 1) / 2) * w for v in x]
        ax.bar(xs, med, w * 0.9, color=col, zorder=2)
        for xx, m, u in zip(xs, med, up):
            ax.plot([xx, xx], [m, u], color=DARK, lw=0.9, zorder=3)
            ax.plot([xx - 0.05, xx + 0.05], [u, u], color=DARK, lw=0.9, zorder=3)
            ax.text(xx, m - 0.05, f"{m:.2f}", ha="center", va="top", fontsize=6.8,
                    color="white", fontweight="bold", zorder=4)
    ax.axhline(1.0, color=DARK, lw=1.0, ls=(0, (4, 2)), zorder=1)
    ax.text(2.55, 1.015, "baseline = 1.0", ha="right", va="bottom", fontsize=6.8, color=DARK)
    ax.set_xticks(x, SIZES)
    ax.set_ylim(*ylim)
    ax.set_ylabel("frame time ratio (below 1 is faster)")
    ax.set_title(title, loc="left", fontsize=8.2, color=DARK, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE, labelsize=7.5)


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.0, 1.0]})

panel(a, [("vs per-object frustum culling", FRUSTUM, SLATE),
          ("vs draw-everything", DRAW_ALL, ORANGE)],
      "(a) gate: against both baselines")
a.legend(handles=[Patch(color=SLATE, label="vs per-object frustum culling"),
                  Patch(color=ORANGE, label="vs draw-everything")],
         fontsize=6.6, frameon=False, loc="upper right", bbox_to_anchor=(1.0, 1.02),
         handlelength=1.1)

panel(b, [("vs winner 168 table alone", TABLE, RED)],
      "(b) against winner 168's table alone")
# colour the two bars that do not beat the table green where they do
for patch, val in zip(b.patches, TABLE[0]):
    patch.set_color(GREEN if val < 1.0 else RED)
b.legend(handles=[Patch(color=GREEN, label="faster than the table (median)"),
                  Patch(color=RED, label="slower than the table (median)"),
                  Line2D([], [], color=DARK, lw=0.9, label="median to 95 % upper end")],
         fontsize=6.6, frameon=False, loc="upper right", bbox_to_anchor=(1.0, 1.02),
         handlelength=1.1)

fig.tight_layout(w_pad=1.6)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
