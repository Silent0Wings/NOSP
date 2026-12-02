"""Figures of the paper "Predicting the root split plane of a BVH per view" (winner 157).

Numbers copied from the record (read only):
  winning_ideas/_output/157_grid_classifier_offset_bins/full/12_eval/{offset_bins,grid_21x25,pca,constant_most_common}.md
  winning_ideas/_output/157_grid_classifier_offset_bins/full/12_eval/{offset_bins,grid_21x25}_s{1337,2024,7}.md (costRatio)
  winning_ideas/_output/157_grid_classifier_offset_bins/full/breakdown.json (oracle, gap split, hit rates)
  winning_ideas/157_grid_classifier_offset_bins/GRADUATION.md (latency 1.5 us mean, 2.0 us p99; vs PCA 0.9612)
Writes doc/papers/157_grid_classifier/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Polygon, Circle  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
ARMS = [("PCA plane", 1.030956, GREY), ("one constant plane", 1.009115, "#CBD5E1"),
        ("AA-SAH (baseline)", 1.0, SLATE), ("offset bins (gated)", 0.991002, ORANGE),
        ("plain 21 x 25 grid (ablation)", 0.990399, LIGHT), ("exhaustive search (labels)", 0.988581, GREEN)]
SEEDS = ["1337", "2024", "7"]
BINS = [0.991002, 0.990852, 0.990979]
GRID = [0.990399, 0.990533, 0.990542]


def overview():
    fig, ax = three_panels(titles=("The problem", "A classifier per view", "What it gave"),
                           subs=("the first split of a BVH sets most\nof a ray's cost, and it depends on the view",
                                 "pick one of 21 normals and one of\n25 offsets for the root plane",
                                 "bunny, 600 held-out views,\n3 seeds, worst seed kept"))
    th = np.linspace(0, 2 * np.pi, 50)
    r = 1.6 + 0.25 * np.sin(3 * th) + 0.1 * np.sin(7 * th)
    ax.add_patch(Polygon(np.c_[3.4 + r * np.cos(th), 4.6 + r * np.sin(th) * 0.85], fc="#EEF2F7", ec=GREY))
    ax.plot([2.0, 4.9], [2.9, 6.3], color=ORANGE, lw=2.2); ax.text(5.0, 6.35, "chosen plane", fontsize=7.2, color=RUST)
    ax.plot([3.4, 3.4], [2.6, 6.6], color=GREY, lw=1.2, ls="--"); ax.text(3.45, 2.4, "axis-aligned SAH plane", fontsize=7, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 1.5, "Baseline: the axis-aligned SAH root split.\nAn exhaustive search over 21 x 25 planes per\nview is the label, too slow to run per view.", fc="white", ec=GREY, fs=7.0)
    box(ax, 7.4, 5.9, 6.5, 0.85, "view and mesh features -> small network", fc=PEACH, ec=LIGHT, fs=7.2)
    box(ax, 7.4, 4.55, 6.5, 0.95, "21 normal logits and 21 x 25 offset-bin logits;\ntake the best normal and its best bin", fc=PEACH, ec=ORANGE, fs=7.1)
    box(ax, 7.4, 3.2, 6.5, 0.95, "the CPU tree builder splits the root there,\nonce per view rebuild", fc=PEACH, ec=ORANGE, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.6, "Trained on the GPU; run as hand-written AVX2\ncode on the CPU, where the answer is used:\n1.5 us mean, 2.0 us at the 99th percentile.", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "0.9 % cheaper", "counted ray cost than the AA-SAH split",
                 "3.9 % cheaper than PCA", "every seed; 0.24 % short of the label",
                 ["- the gain is counted cost, not frame time",
                  "- one mesh (the bunny), 600 views",
                  "- the plain grid it was meant to improve",
                  "  is 0.05 points cheaper on every seed",
                  "- 278 of 600 views cost more than SAH"])
    fig.savefig(os.path.join(OUT, "grid_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.2), gridspec_kw={"width_ratios": [1.35, 1]})
    ax = axs[0]
    y = np.arange(len(ARMS))[::-1]
    for yy, (n, v, c) in zip(y, ARMS):
        ax.barh(yy, v - 1, 0.6, left=1, color=c, zorder=2)
        ax.text(v + (0.0008 if v >= 1 else -0.0008), yy, "%.4f" % v, va="center", ha="left" if v >= 1 else "right", fontsize=6.8, color=DARK)
    ax.axvline(1, color=SLATE, lw=1)
    ax.set_yticks(y, [a[0] for a in ARMS], fontsize=7.3); ax.set_xlim(0.982, 1.037)
    ax.set_xlabel("counted ray cost against the AA-SAH split (worst seed, 600 views)")
    ax.set_title("(a) every arm (left of 1 is cheaper)", fontsize=8.3, loc="left", color=DARK)
    ax.xaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    x = np.arange(3)
    ax.plot(x, BINS, "-o", color=ORANGE, label="offset bins (gated)")
    ax.plot(x, GRID, "-s", color=LIGHT, label="plain 21 x 25 grid (ablation)")
    for xx, b, g in zip(x, BINS, GRID):
        ax.text(xx + 0.05, b + 0.00004, "%.4f" % b, fontsize=6.4, color=DARK)
        ax.text(xx + 0.05, g - 0.00009, "%.4f" % g, fontsize=6.4, color=DARK)
    ax.set_xticks(x, ["seed " + s for s in SEEDS]); ax.set_ylim(0.9900, 0.9914)
    ax.set_ylabel("cost against AA-SAH")
    ax.set_title("(b) the gated arm against its ablation", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.6, frameon=False, loc="upper right"); ax.yaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "grid_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results()
    print("written", sorted(os.listdir(OUT)))
