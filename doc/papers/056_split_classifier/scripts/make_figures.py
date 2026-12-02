"""Figures of the paper "A root-cell classifier against SAH, and its re-jittered check" (winners 56 and 62).

Numbers copied from the record (read only):
  winning_ideas/_output/56_classifier_vs_sah/full/07_summary/gate_summary.md  (per seed with CI; oracle; constant; shells)
  winning_ideas/_output/62_classifier_rejittered_rays/full/04_summary/gate_summary.md (re-jittered, per seed with CI)
Writes doc/papers/056_split_classifier/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
SEEDS = ["1337", "7", "42"]
C56 = [(0.99459, 0.99370, 0.99543), (0.99641, 0.99549, 0.99730), (0.99773, 0.99664, 0.99890)]
C62 = [(0.99467, 0.99381, 0.99549), (0.99637, 0.99548, 0.99723), (0.99777, 0.99671, 0.99893)]
ORACLE = (0.98644, 0.98519, 0.98765)
CONST = (0.99958, 0.99935, 0.99983)
SHELL_SHARE = [0.495, 0.313, 0.119, 0.039, 0.020, 0.015]
SHELL_C = {"seed 1337": [0.9942, 0.9943, 0.9952, 0.9972, 0.9979, 0.9982], "seed 7": [0.9958, 0.9974, 0.9955, 0.9969, 0.9983, 0.9998],
           "seed 42": [0.9982, 0.9976, 0.9958, 0.9975, 0.9984, 0.9992]}
SHELL_CONST = [0.9986, 1.0005, 1.0007, 1.0004, 1.0000, 1.0003]


def overview():
    fig, ax = three_panels(titles=("The problem", "A root-cell classifier", "What it gave"),
                           subs=("which first split serves a view best\ndepends on where the camera is",
                                 "from the view direction and distance,\npick the root cell of the tree",
                                 "bunny, 972 unseen views, 3 seeds;\nre-checked on other ray grids"))
    th = np.linspace(0, 2 * np.pi, 50)
    r = 1.6 + 0.25 * np.sin(3 * th) + 0.1 * np.sin(7 * th)
    ax.add_patch(Polygon(np.c_[3.4 + r * np.cos(th), 4.6 + r * np.sin(th) * 0.85], fc="#EEF2F7", ec=GREY))
    for i in range(4):
        for j in range(3):
            ax.add_patch(Rectangle((1.6 + i * 0.9, 3.2 + j * 0.95), 0.9, 0.95, fc="none", ec=GREY, lw=0.6, ls=":"))
    ax.add_patch(Rectangle((1.6 + 2 * 0.9, 3.2 + 0.95), 0.9, 0.95, fc=LIGHT, ec=ORANGE, lw=1.2, alpha=0.8))
    ax.text(3.4, 6.65, "candidate root cells; one picked (orange)", ha="center", fontsize=7.1, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 1.5, "Baseline: the SAH tree. Every pick is rebuilt and\nits rays traced; cost is counted\n(box and triangle tests), not timed.", fc="white", ec=GREY, fs=7.0)
    box(ax, 7.4, 5.9, 6.5, 0.85, "view direction and distance -> classifier", fc=PEACH, ec=LIGHT, fs=7.2)
    box(ax, 7.4, 4.55, 6.5, 0.95, "largest score picks the root cell; the tree is\nbuilt below it", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 7.4, 3.2, 6.5, 0.95, "62: the same picks, counted on four other\njitter seeds of the rays (nothing retrained)", fc=PALE, ec=GREY, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.5, "Trained on 1,080 directions over 6 shells;\njudged on directions it never saw. Inference\ntime is not charged in the counted cost.", fc="white", ec=GREY, fs=7.2)
    result_panel(ax, "0.2 to 0.5 %", "cheaper counted cost than SAH, 3 of 3 seeds",
                 "held on re-jittered rays (62)", "0.99467 to 0.99777 of SAH",
                 ["- a very small gain, counted, not timed",
                  "- one mesh; inference not charged",
                  "- the best fixed cell is already 0.04 %",
                  "  below SAH; the oracle is 1.4 % below"])
    fig.savefig(os.path.join(OUT, "cls_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.3), gridspec_kw={"width_ratios": [1.2, 1]})
    ax = axs[0]
    x = np.arange(3)
    for k, (lab, data, c, mk) in enumerate((("label ray grid (56)", C56, ORANGE, "o"), ("other jitter seeds (62)", C62, SLATE, "s"))):
        xs = x + (k - 0.5) * 0.22
        for xx, (m, lo, hi) in zip(xs, data):
            ax.plot([xx, xx], [lo, hi], color=c, lw=1.6)
            ax.scatter([xx], [m], s=34, color=c, marker=mk, zorder=3)
        ax.scatter([], [], s=34, color=c, marker=mk, label=lab)
    ax.axhspan(CONST[1], CONST[2], color=GREY, alpha=0.25, lw=0); ax.axhline(CONST[0], color=GREY, lw=1, ls="--")
    ax.text(-0.3, CONST[0] - 0.0005, "best fixed cell (band: its interval)", ha="left", fontsize=6.6, color=SLATE)
    ax.axhline(1, color=DARK, lw=1)
    ax.set_xticks(x, ["seed " + s for s in SEEDS]); ax.set_ylim(0.9925, 1.001)
    ax.set_ylabel("counted cost / SAH (with 95 % interval)")
    ax.set_title("(a) per seed, two ray grids", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.6, frameon=False, loc="lower right"); ax.yaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    sx = np.arange(6)
    for (lab, v), c in zip(SHELL_C.items(), [ORANGE, LIGHT, RUST]):
        ax.plot(sx, v, "-o", color=c, ms=4, label="classifier, " + lab)
    ax.plot(sx, SHELL_CONST, "--", color=GREY, label="best fixed cell")
    ax.axhline(1, color=DARK, lw=1)
    ax.set_xticks(sx, ["%d\n(%.0f %%)" % (i, 100 * s) for i, s in enumerate(SHELL_SHARE)], fontsize=6.8)
    ax.set_xlabel("distance shell (share of the SAH cost)")
    ax.set_ylabel("counted cost / SAH")
    ax.set_title("(b) by camera distance (56)", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.2, frameon=False, loc="lower right"); ax.yaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "cls_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results()
    print("written", sorted(os.listdir(OUT)))
