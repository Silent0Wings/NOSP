"""Winner 147 result plot: frame cost of the table with normal bins against the whole mesh (v1).

Writes ../w147_result_plot.png (300 dpi, white background). No arguments.

Numbers (all from the record of winner 147; nothing else is used):
- Left panel, bars and whiskers: winning_ideas/_output/147_one_mesh_table_normal_bins/full/05_score/scores.json,
  units[T].gate: median, ci_lower, ci_upper (table_bins / whole mesh, worst seed, 95 % bootstrap CI);
  per-mesh values from units[T].gate.per_mesh. Rounded to 4 decimals.
- Left panel, grey diamonds: scores.json units[T].reported.table_vs_full.median (idea 145's plain table / whole mesh).
- Left panel labels: the same medians in plain words, as in winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md
  (18.2 / 22.4 / 33.4 % faster) and 06_summary/gate_summary.md.
- Right panel: scores.json units[T].reported.bins_vs_table (table_bins / idea 145 plain table, worst seed),
  median and ci_lower / ci_upper, rounded to 4 decimals; gate_summary.md gives 0.5 % slower, 7.4 % faster, 4.3 % faster.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w147_result_plot.png"))

ORANGE = "#E8701A"
GREY = "#94A3B8"
RED = "#DC2626"
GREEN = "#15803D"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

TIERS = ["T100k", "T250k", "T500k"]
X = [0, 1, 2]

# scores.json, units[T].gate (table_bins / whole mesh)
GATE_MED = [0.8180, 0.7760, 0.6664]
GATE_LO = [0.8068, 0.7643, 0.6618]
GATE_HI = [0.8318, 0.7877, 0.6710]
GATE_MESHES = [[0.9821, 0.8180, 0.6733], [0.8614, 0.7760, 0.7692], [0.6414, 0.7763, 0.6664]]
# scores.json, units[T].reported.table_vs_full.median (idea 145 plain table / whole mesh)
PLAIN_TABLE = [0.8213, 0.8453, 0.7159]
# scores.json, units[T].reported.bins_vs_table (table_bins / plain table)
BINS_MED = [1.0052, 0.9263, 0.9570]
BINS_LO = [0.9947, 0.9179, 0.9474]
BINS_HI = [1.0189, 0.9349, 0.9637]

fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.25, 1.0]})
fig.patch.set_facecolor("white")

# ---- left: frame cost against the whole mesh ----
ax.axhline(1.0, color=DARK, lw=0.9, ls="--", zorder=1)
ax.text(-0.46, 1.02, "whole-mesh draw = 1.00 (baseline)", fontsize=7, color=DARK, ha="left", va="bottom")
ax.bar(X, GATE_MED, width=0.5, color=ORANGE, zorder=2)
ax.errorbar(X, GATE_MED, yerr=[[m - l for m, l in zip(GATE_MED, GATE_LO)],
                               [h - m for m, h in zip(GATE_MED, GATE_HI)]],
            fmt="none", ecolor=DARK, elinewidth=1.0, capsize=3, zorder=4)
for i, meshes in enumerate(GATE_MESHES):
    ax.scatter([X[i] - 0.1, X[i], X[i] + 0.1], meshes, s=9, color="white", edgecolor=DARK, lw=0.6, zorder=5)
ax.scatter(X, PLAIN_TABLE, marker="D", s=22, color=GREY, edgecolor=SLATE, lw=0.6, zorder=6)
for i in range(3):
    pct = round((1 - GATE_MED[i]) * 100, 1)
    ax.text(X[i] + 0.27, GATE_MED[i] - 0.10, f"{pct:.1f} %\nfaster", fontsize=7, color=DARK, ha="left",
            va="center", linespacing=1.1)
ax.set_xticks(X)
ax.set_xticklabels(TIERS)
ax.set_ylim(0, 1.22)
ax.set_xlim(-0.5, 2.85)
ax.set_ylabel("frame cost / whole-mesh draw (lower is better)")
ax.set_title("A. Table with normal bins against the whole-mesh draw", fontsize=8, color=DARK, loc="left")

# ---- right: the bins against idea 145's plain table ----
bx.axhline(1.0, color=GREY, lw=1.1, ls="--", zorder=1)
bx.text(2.55, 0.9975, "plain table\n(145) = 1.00", fontsize=6.5, color=SLATE, ha="right", va="top")
for i in range(3):
    col = RED if BINS_MED[i] > 1.0 else ORANGE
    bx.errorbar([X[i]], [BINS_MED[i]], yerr=[[BINS_MED[i] - BINS_LO[i]], [BINS_HI[i] - BINS_MED[i]]],
                fmt="o", ms=5.5, color=col, mec=DARK, mew=0.5, ecolor=DARK, elinewidth=1.0, capsize=3, zorder=4)
labels = ["0.5 % slower", "7.4 % faster", "4.3 % faster"]
for i in range(3):
    bx.text(X[i] + 0.12, BINS_MED[i], labels[i], fontsize=7, color=DARK, ha="left", va="center")
bx.set_xticks(X)
bx.set_xticklabels(TIERS)
bx.set_xlim(-0.5, 2.6)
bx.set_ylim(0.88, 1.06)
bx.set_ylabel("bins / plain table (145)")
bx.set_title("B. Normal bins against idea 145's table", fontsize=8, color=DARK, loc="left")

for a in (ax, bx):
    a.spines["top"].set_visible(False)
    a.spines["right"].set_visible(False)
    a.tick_params(length=2.5, labelsize=7.5)

legend_items = [
    Patch(facecolor=ORANGE, edgecolor=DARK, lw=0.4, label="147, median of 3 meshes (bar); whisker: 95 % CI"),
    Line2D([], [], marker="o", ls="", ms=3.5, mfc="white", mec=DARK, label="single mesh (A)"),
    Line2D([], [], marker="D", ls="", ms=4, mfc=GREY, mec=SLATE, label="idea 145 plain table, reported (A)"),
]
fig.legend(handles=legend_items, loc="lower center", ncol=3, frameon=False, fontsize=7, bbox_to_anchor=(0.5, 0.0),
           handletextpad=0.4, columnspacing=1.2)
fig.subplots_adjust(left=0.09, right=0.99, top=0.9, bottom=0.2, wspace=0.28)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
