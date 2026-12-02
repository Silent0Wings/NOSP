"""Figures of the paper "Does the best acceleration structure change with the view?" (winner 14, a measurement).

Numbers copied from the record (read only):
  winning_ideas/_output/14_per_view_structure_selection/full/03_report/structure_selection_bunny.md
      entrants (paired ratio vs flatbvh-sah), winner histogram, view-dependence index, oracle gain
  playground/_output/182_gpu_tracer_remeasure/full/10_summary/gate_summary.md (Family structure)
Writes doc/papers/014_structure_choice/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Rectangle, Circle  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
ENTR = [("tinybvh", 0.941), ("NOSP oracle root", 0.984), ("bvh-index", 0.987), ("flat BVH, SAH", 1.000),
        ("PCA-oriented", 1.432), ("R-tree", 5.549), ("brute force", 165.448)]
WINS = [("tinybvh", 60.45, ORANGE), ("uniform grid", 35.48, LIGHT), ("bvh-index", 2.13, RUST), ("flat BVH, SAH", 1.93, SLATE)]
GPU = [("bvh-index / SAH", 0.9852, 0.9856, 0.9819, 0.9894), ("tinybvh / SAH", 0.9410, 0.9713, 0.9640, 0.9776),
       ("per-view pick / SAH", 0.9410, 0.9748, 0.9678, 0.9807)]


def overview():
    fig, ax = three_panels(titles=("The question", "Count every structure", "What it found"),
                           subs=("is one acceleration structure best for\nevery view, or does the best one change?",
                                 "trace the same rays through each\nstructure with one counting kernel",
                                 "bunny, 6,000 views (1,000 directions,\n6 distances), 4,096 rays each"))
    for i, (n, c) in enumerate([("BVH", ORANGE), ("grid", LIGHT), ("R-tree", GREY), ("k-d", "#CBD5E1")]):
        ax.add_patch(Rectangle((0.8 + i * 1.45, 4.4), 1.2, 1.2, fc=c, ec="white", alpha=0.9))
        ax.text(1.4 + i * 1.45, 5.0, n, ha="center", va="center", fontsize=7.5, color=DARK)
    ax.text(3.4, 6.2, "structures entered", ha="center", fontsize=7.2, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 1.5, "Cost is counted: box tests plus 1.2 times\ntriangle tests over each view's ray grid.\nNothing is timed.", fc="white", ec=GREY, fs=7.2)
    box(ax, 7.4, 5.9, 6.5, 0.85, "export each built tree to one common format", fc=PALE, ec=GREY, fs=7.2)
    box(ax, 7.4, 4.55, 6.5, 0.95, "count every tree on every view's rays\nwith the same kernel", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 7.4, 3.2, 6.5, 0.95, "per view: the cheapest structure; overall:\nhow often it is not the global best", fc=PEACH, ec=ORANGE, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.5, "A measurement, not a method: its gate asked\nonly that at least 7 of the 10 entrants count\nand that the report is written.", fc="white", ec=GREY, fs=7.2)
    result_panel(ax, "40 % of views", "have another best structure than the global best",
                 "5.7 % cheaper if chosen per view", "in-sample, an upper bound",
                 ["- the gain picks the best AFTER counting",
                  "  all of them: no method reaches it",
                  "- on a GPU tracer the per-view pick is",
                  "  no faster than tinybvh everywhere",
                  "- one mesh; octree and k-d tree",
                  "  could not be exported"])
    fig.savefig(os.path.join(OUT, "struct_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 3, figsize=(10.4, 3.1), gridspec_kw={"width_ratios": [1.1, 0.9, 1.1]})
    ax = axs[0]
    y = np.arange(len(ENTR))[::-1]
    ax.barh(y, [v for _, v in ENTR], 0.6, color=[ORANGE if v < 1 else GREY for _, v in ENTR], zorder=2)
    for yy, (_, v) in zip(y, ENTR):
        ax.text(v * 1.1, yy, "%.3f" % v, va="center", fontsize=6.6, color=DARK)
    ax.axvline(1, color=DARK, lw=1); ax.set_xscale("log"); ax.set_xlim(0.5, 900)
    ax.set_yticks(y, [n for n, _ in ENTR], fontsize=7.2); ax.set_xlabel("counted cost / flat BVH SAH (log)")
    ax.set_title("(a) each structure, paired over 6,000 views", fontsize=8, loc="left", color=DARK); clean(ax)
    ax = axs[1]
    ax.pie([w for _, w, _ in WINS], colors=[c for _, _, c in WINS], startangle=90, counterclock=False,
           wedgeprops=dict(width=0.42, edgecolor="white"))
    ax.legend(["%s %.1f %%" % (n, w) for n, w, _ in WINS], fontsize=6.6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, 0.02))
    ax.set_title("(b) which structure is cheapest, per view", fontsize=8, loc="left", color=DARK)
    ax = axs[2]
    y = np.arange(len(GPU))[::-1]
    for yy, (n, rec, g, lo, hi) in zip(y, GPU):
        ax.scatter([rec], [yy + 0.13], s=30, color=GREY, zorder=3)
        ax.plot([lo, hi], [yy - 0.13, yy - 0.13], color=ORANGE, lw=1.6)
        ax.scatter([g], [yy - 0.13], s=30, color=ORANGE, zorder=3)
    ax.scatter([], [], s=30, color=GREY, label="counted"); ax.scatter([], [], s=30, color=ORANGE, label="GPU, 1920 x 1080")
    ax.axvline(1, color=DARK, lw=1); ax.set_xlim(0.93, 1.005)
    ax.set_yticks(y, [g[0] for g in GPU], fontsize=7)
    ax.set_xlabel("ratio to the SAH tree")
    ax.set_title("(c) re-measured on a GPU tracer (182)", fontsize=8, loc="left", color=DARK)
    ax.legend(fontsize=6.4, frameon=False, loc="upper left", bbox_to_anchor=(0.0, 1.0)); ax.xaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "struct_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results()
    print("written", sorted(os.listdir(OUT)))
