"""Winner 147 second data plot: what the bins skip, and where the frame time goes (v3).

Writes ../w147_data_split.png (300 dpi, white background). No arguments. No real render of 147 exists in the
repository, so this is the second data picture the brief asks for.

Source: winning_ideas/_output/147_one_mesh_table_normal_bins/full/06_summary/gate_summary.md, the table
"Per mesh: mean frame cost per view in microseconds" (columns: whole mesh, table_bins, triangles sent,
table_bins CPU / GPU us, views where the CPU bounds the frame). Values copied as printed there.
The triangles sent are the record's shares of each mesh's triangles, with the whole mesh at 100 %
(entry -1 of 04_timing/T100k_1/run_draw.csv lists 92507 triangles for the whole mesh and for table_bins).
Only the three arms table, table_bins and whole mesh are shown; the CPU back-face arm is left out here.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w147_data_split.png"))

ORANGE = "#E8701A"
GREY = "#94A3B8"
SLATE = "#475569"
DARK = "#1F2937"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

MESHES = ["1", "2", "3"] * 3
TIERS = ["T100k", "T250k", "T500k"]
# positions: tier block of 3 meshes, a gap of one slot between tiers
POS = [0, 1, 2, 4, 5, 6, 8, 9, 10]

# gate_summary.md, triangles sent (% of the mesh's triangles): table, table_bins
TRI_TABLE = [99, 73, 45, 80, 82, 82, 71, 80, 63]
TRI_BINS = [80, 67, 39, 65, 65, 66, 57, 66, 57]
# gate_summary.md, whole mesh frame cost (us per view)
WHOLE_US = [12.4, 16.1, 10.6, 29.6, 27.9, 27.4, 63.5, 65.0, 52.7]
# gate_summary.md, table_bins CPU and GPU time (us per view)
BINS_CPU = [12.1, 12.5, 6.8, 25.2, 21.3, 20.6, 40.3, 49.9, 34.5]
BINS_GPU = [10.9, 12.4, 4.8, 21.6, 20.3, 20.2, 36.5, 46.1, 33.8]

fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.0, 1.0]})
fig.patch.set_facecolor("white")

w = 0.38
ax.bar([p - w / 2 for p in POS], TRI_TABLE, width=w, color=GREY, zorder=2)
ax.bar([p + w / 2 for p in POS], TRI_BINS, width=w, color=ORANGE, zorder=2)
ax.axhline(100, color=DARK, lw=0.9, ls="--", zorder=1)
ax.text(-0.6, 101.5, "whole mesh = 100 %", fontsize=7, color=DARK, ha="left", va="bottom")
ax.set_ylim(0, 118)
ax.set_xticks(POS)
ax.set_xticklabels(MESHES, fontsize=7)
ax.set_ylabel("triangles sent (% of the mesh)")
ax.set_title("A. What the bins skip", fontsize=8, color=DARK, loc="left")

bx.bar([p - w / 2 for p in POS], BINS_CPU, width=w, color=ORANGE, zorder=2)
bx.bar([p + w / 2 for p in POS], BINS_GPU, width=w, color=SLATE, zorder=2)
bx.scatter(POS, WHOLE_US, marker="_", s=180, color=DARK, linewidths=1.6, zorder=4)
bx.set_xticks(POS)
bx.set_xticklabels(MESHES, fontsize=7)
bx.set_ylabel("time per view (us)")
bx.set_ylim(0, 80)
bx.set_title("B. Where the time goes (with bins)", fontsize=8, color=DARK, loc="left")

for a in (ax, bx):
    a.set_xlim(-0.8, 10.8)
    a.spines["top"].set_visible(False)
    a.spines["right"].set_visible(False)
    a.tick_params(length=2.5, labelsize=7.5)
    for t, x0 in zip(TIERS, [1, 5, 9]):
        a.text(x0, -0.2, t, transform=a.get_xaxis_transform(), ha="center", va="top", fontsize=7.5, color=DARK)

legend_a = [Patch(facecolor=GREY, label="idea 145 plain table"), Patch(facecolor=ORANGE, label="147: table with bins")]
ax.legend(handles=legend_a, loc="upper right", frameon=False, fontsize=6.5, ncol=1, bbox_to_anchor=(1.0, 0.98))
legend_b = [Patch(facecolor=ORANGE, label="147 CPU time (bin tests, lookup)"),
            Patch(facecolor=SLATE, label="147 GPU time"),
            Line2D([], [], color=DARK, lw=1.6, label="whole-mesh draw (frame)")]
bx.legend(handles=legend_b, loc="upper right", frameon=False, fontsize=6.5, ncol=1, bbox_to_anchor=(1.0, 1.0))

fig.subplots_adjust(left=0.08, right=0.99, top=0.9, bottom=0.22, wspace=0.28)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
