"""Figures of the paper "A fixed root with learned splits below it" (winners 47 and 61, re-measured on a GPU by idea 182).

Numbers copied from the record (read only):
  winning_ideas/_output/47_hybrid_global_local_split/full/<summary>/gate_summary.md
  winning_ideas/_output/61_hybrid_root_confirm/full/10_summary/gate_summary.md
  playground/_output/182_gpu_tracer_remeasure/full/10_summary/gate_summary.md (Family hybrid61, hybrid47)
Writes doc/papers/047_hybrid_split/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
SEEDS = ["1337", "7", "42"]
R47 = {"H1 / H0": [0.99001, 0.99198, 0.98935], "H1 / heuristic": [0.98431, 0.98224, 0.98170], "H1 / SAH": [1.01112, 1.00899, 1.00844]}
R61 = {"H1 / H0": [0.98987, 0.99177, 0.99081], "H1 / heuristic": [0.98103, 0.98193, 0.98197], "H1 / SAH": [1.01020, 1.01114, 1.01117]}
# GPU re-measure (182): recorded counted, GPU 1920x1080, range
GPU = [("61: H1 / heuristic", 0.9813, 0.9909, 0.9873, 0.9946), ("61: H0 / heuristic", 0.9916, 0.9949, 0.9913, 0.9985),
       ("47: H1 / heuristic", 0.9843, 0.9969, 0.9908, 1.0029), ("47: H0 / heuristic", 0.9942, 1.0032, 0.9960, 1.0108),
       ("61: heuristic / SAH", 1.0299, 1.0196, 1.0158, 1.0233)]


def overview():
    fig, ax = three_panels(titles=("The problem", "Fixed root, learned below", "What it gave"),
                           subs=("predicting every split per view\nmeans running a network per node",
                                 "one root split fixed for all views;\nnode-wise prediction only below it",
                                 "bunny, 3 seeds; confirmed on\n1,024 views, 256 held out (61)"))
    for lvl, n in enumerate([1, 2, 4]):
        for k in range(n):
            x = 3.4 + (k - (n - 1) / 2) * (2.6 / max(n, 1)) * (1.4 if lvl == 2 else 1)
            y = 6.2 - lvl * 1.3
            from matplotlib.patches import Circle
            ax.add_patch(Circle((x, y), 0.28, fc=ORANGE if lvl == 0 else LIGHT, ec=RUST, lw=0.8))
    ax.text(3.4, 6.85, "root", ha="center", fontsize=7.2, color=RUST)
    box(ax, 0.35, 0.25, 6.2, 1.6, "Idea 09 predicts every node per view (H0).\nThe heuristic tree splits the longest axis\nat the middle; SAH is the usual builder.", fc="white", ec=GREY, fs=7.0)
    box(ax, 7.4, 5.9, 6.5, 0.85, "root: one split, chosen on training views", fc=PALE, ec=GREY, fs=7.0)
    box(ax, 7.4, 4.55, 6.5, 0.95, "below the root: the node-wise network of idea 09\npredicts each split for this view (H1)", fc=PEACH, ec=ORANGE, fs=7.1)
    box(ax, 7.4, 3.2, 6.5, 0.95, "deeper levels: an SAH build", fc=PALE, ec=GREY, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.5, "Cost is counted (box and triangle tests) on\nheld-out views; the root no longer needs\ninference per view.", fc="white", ec=GREY, fs=7.2)
    result_panel(ax, "1 to 2 % cheaper", "than H0 and the heuristic tree",
                 "no worse than a predicted root", "every seed, both runs",
                 ["- about 1 % WORSE than a plain SAH tree",
                  "- on a GPU tracer the gain over the",
                  "  heuristic shrinks (61) or is gone (47)",
                  "- counted cost, one mesh"])
    fig.savefig(os.path.join(OUT, "hybrid_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.3), gridspec_kw={"width_ratios": [1, 1.15]})
    ax = axs[0]
    x = np.arange(3)
    cols = {"H1 / H0": ORANGE, "H1 / heuristic": RUST, "H1 / SAH": RED}
    for name, c in cols.items():
        ax.plot(x - 0.06, R47[name], "o", color=c, ms=6)
        ax.plot(x + 0.06, R61[name], "s", color=c, ms=6, label=name)
    ax.axhline(1, color=DARK, lw=1)
    ax.set_xticks(x, ["seed " + s for s in SEEDS]); ax.set_ylim(0.975, 1.016)
    ax.set_ylabel("counted cost ratio (below 1 is cheaper)")
    ax.set_title("(a) per seed: circles 47, squares 61", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.6, frameon=False, loc="center right"); ax.yaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    y = np.arange(len(GPU))[::-1]
    for yy, (n, rec, g, lo, hi) in zip(y, GPU):
        ax.scatter([rec], [yy + 0.13], s=30, color=GREY, zorder=3)
        ax.plot([lo, hi], [yy - 0.13, yy - 0.13], color=ORANGE, lw=1.6)
        ax.scatter([g], [yy - 0.13], s=30, color=ORANGE, zorder=3)
    ax.scatter([], [], s=30, color=GREY, label="counted (the records)")
    ax.scatter([], [], s=30, color=ORANGE, label="GPU tracer, 1920 x 1080, with range")
    ax.axvline(1, color=DARK, lw=1)
    ax.set_yticks(y, [g[0] for g in GPU], fontsize=7.2); ax.set_xlim(0.975, 1.035)
    ax.set_xlabel("ratio (below 1 is cheaper)")
    ax.set_title("(b) re-measured on a GPU tracer (idea 182)", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.4, frameon=False, loc="upper right"); ax.xaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "hybrid_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results()
    print("written", sorted(os.listdir(OUT)))
