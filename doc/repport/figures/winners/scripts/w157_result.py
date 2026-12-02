"""Result plot for winner 157 (grid classifier with offset bins, counted split cost and decision time).

Numbers, all from the record:
  winning_ideas/157_grid_classifier_offset_bins/GRADUATION.md (per seed: AA-SAH and PCA ratios with 95 % upper
    ends; decision mean and p99 per seed; limits 100 and 20 us)
  winning_ideas/_output/157_grid_classifier_offset_bins/full/verdict.json key_metrics (reference values:
    grid_21x25_vs_aa_ratio 0.9905, exhaustive_vs_aa_ratio 0.9886, constant_most_common_vs_aa_ratio 1.0091)
The record gives upper ends of the 95 % CI only, so the lower end is not drawn.

Writes doc/repport/figures/winners/w157_result.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w157_result.png"

ORANGE, GREY, DARK, RED = "#E8701A", "#94A3B8", "#1F2937", "#DC2626"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

seeds = ["1337", "2024", "7"]
aa = [0.991002, 0.990852, 0.990979]
aa_up = [0.993398, 0.993263, 0.993391]
pca = [0.961245, 0.961100, 0.961223]
pca_up = [0.963176, 0.963037, 0.963165]
dec_mean = [1.2920, 1.5121, 1.2686]
dec_p99 = [1.5232, 1.9940, 1.6832]

fig, (a, b, c) = plt.subplots(1, 3, figsize=(7.0, 2.7), gridspec_kw={"width_ratios": [1.25, 1, 0.9]})
ys = [2, 1, 0]


def dots(ax, vals, ups, col, label_fmt="{:.4f}"):
    for y, v, u in zip(ys, vals, ups):
        ax.plot([v, u], [y, y], color=col, lw=2.2, alpha=0.35, solid_capstyle="butt")
        ax.scatter([v], [y], s=30, color=col, zorder=3)
        ax.text(v, y + 0.2, label_fmt.format(v), ha="center", va="bottom", fontsize=6.2, color=DARK)


# panel (a): against AA-SAH
dots(a, aa, aa_up, ORANGE)
a.axvline(1.0, color=DARK, lw=0.9, ls="--")
a.text(1.0005, 2.55, "AA-SAH = 1.0", fontsize=6.4, color=DARK, va="bottom")
a.set_yticks(ys, [f"seed {s}" for s in seeds])
a.set_ylim(-0.6, 2.9)
a.set_xlim(0.9835, 1.0125)
a.set_xticks([0.99, 1.0, 1.01])
a.set_xlabel("split cost, ratio to AA-SAH")
a.set_title("(a) against AA-SAH", loc="left", fontsize=7.6, color=DARK)
for v, lab, yy in ((0.9905, "grid", -0.45), (0.9886, "exhaustive", -0.45), (1.0091, "most common", -0.45)):
    a.scatter([v], [yy], s=20, facecolor="white", edgecolor=GREY, marker="o", zorder=3)
a.text(0.9886 - 0.0002, -0.45 + 0.2, "exhaustive", ha="right", va="bottom", fontsize=5.8, color=DARK)
a.text(0.9905 + 0.0003, -0.45 + 0.2, "grid, no bins", ha="left", va="bottom", fontsize=5.8, color=DARK)
a.text(1.0091, -0.45 + 0.2, "most common", ha="center", va="bottom", fontsize=5.8, color=DARK)

# panel (b): against PCA
dots(b, pca, pca_up, ORANGE)
b.axvline(1.0, color=DARK, lw=0.9, ls="--")
b.text(1.0005, 2.55, "PCA = 1.0", fontsize=6.4, color=DARK, va="bottom")
b.set_yticks(ys, [])
b.set_ylim(-0.6, 2.9)
b.set_xlim(0.9505, 1.0125)
b.set_xticks([0.96, 0.98, 1.0])
b.set_xlabel("split cost, ratio to PCA")
b.set_title("(b) against PCA", loc="left", fontsize=7.6, color=DARK)

# panel (c): decision time, mean and p99, limit 20 us
for y, m, p in zip(ys, dec_mean, dec_p99):
    c.plot([m, p], [y, y], color=ORANGE, lw=2.2, alpha=0.35, solid_capstyle="butt")
    c.scatter([m], [y], s=26, color=ORANGE, zorder=3)
    c.scatter([p], [y], s=26, facecolor="white", edgecolor=ORANGE, zorder=3)
c.axvline(20, color=RED, lw=0.9, ls="--")
c.text(19.4, 2.55, "limit 20 us (p99)", fontsize=6.2, color=RED, ha="right", va="bottom")
c.set_yticks([])
c.set_ylim(-0.6, 2.9)
c.set_xlim(0, 22)
c.set_xlabel("microseconds on the CPU\n(filled: mean, open: p99)")
c.set_title("(c) decision time", loc="left", fontsize=7.6, color=DARK)

for ax in (a, b, c):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
handles = [Line2D([], [], color=ORANGE, marker="o", ls="", ms=4, label="157, per seed (dot: pooled ratio or mean)"),
           Line2D([], [], color=GREY, marker="o", mfc="white", ls="", ms=4, label="reference (record key metrics)")]
fig.legend(handles=handles, fontsize=6.2, frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.02), ncol=2)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
