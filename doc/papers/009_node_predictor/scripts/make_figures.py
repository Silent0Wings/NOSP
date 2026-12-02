"""Figures of the paper "A recursive node-wise split predictor" (winners 09 and 59).

Numbers copied from the record (read only):
  winning_ideas/_output/09_recursive_node_wise_predictor/full/verdict.json (key_metrics: ratio vs heuristic and vs label, per seed)
  winning_ideas/_output/59_recursive_node_wise_confirm/full/verdict.json (the same at 256 held-out views)
  playground/_output/182_gpu_tracer_remeasure/full/10_summary/gate_summary.md (Family hybrid47 and hybrid61: heuristic / SAH)
Writes doc/papers/009_node_predictor/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Circle  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
SEEDS = ["1337", "42", "7"]
H09 = [0.93673, 0.93441, 0.93216]; L09 = [0.95557, 0.95320, 0.95092]
H59 = [0.93939, 0.93856, 0.93248]; L59 = [0.94644, 0.94560, 0.93948]
HEUR_SAH = [("counted, 47's run", 1.0272), ("counted, 61's run", 1.0299), ("GPU, 47's trees", 1.0141), ("GPU, 61's trees", 1.0196)]


def overview():
    fig, ax = three_panels(titles=("The problem", "One step per level", "What it gave"),
                           subs=("a tree builder decides a split at every\nnode; the best split depends on the view",
                                 "a shared network runs once per level\non all nodes of that level",
                                 "bunny, depth 2, 3 seeds; confirmed\non 1,024 views, 256 held out (59)"))
    for lvl, n in enumerate([1, 2, 4]):
        for k in range(n):
            x = 3.4 + (k - (n - 1) / 2) * 1.5 / max(1, n / 2)
            ax.add_patch(Circle((x, 6.2 - lvl * 1.3), 0.28, fc=ORANGE if lvl < 2 else PALE, ec=RUST if lvl < 2 else GREY, lw=0.8))
    ax.text(5.6, 6.2, "level 0", fontsize=7, color=SLATE); ax.text(5.6, 4.9, "level 1", fontsize=7, color=SLATE)
    ax.text(5.6, 3.6, "leaves", fontsize=7, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 1.5, "Baseline: a depth-2 tree that splits the longest\naxis at its middle. Cost is counted (box and\ntriangle tests) over each view's ray grid.", fc="white", ec=GREY, fs=7.0)
    box(ax, 7.4, 5.9, 6.5, 0.85, "camera features (12) + node features (24)", fc=PEACH, ec=LIGHT, fs=7.2)
    box(ax, 7.4, 4.55, 6.5, 0.95, "one shared step per level, on the whole batch:\naxis, position and leaf flag per node", fc=PEACH, ec=ORANGE, fs=7.1)
    box(ax, 7.4, 3.2, 6.5, 0.95, "unrolled to a fixed depth: a static ONNX graph", fc=PALE, ec=GREY, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.5, "Labels come from an exhaustive labeller per\nnode; the network is trained for 120 epochs\non 3 seeds.", fc="white", ec=GREY, fs=7.2)
    result_panel(ax, "6.1 to 6.8 %", "cheaper than the depth-2 heuristic tree",
                 "5 to 6 % cheaper than its labels", "at depth 2",
                 ["- the baseline is a weak heuristic,",
                  "  1.4 to 3 % worse than SAH elsewhere",
                  "- depth 2 only, one mesh, counted cost",
                  "- inference time not charged"])
    fig.savefig(os.path.join(OUT, "node_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.2), gridspec_kw={"width_ratios": [1.3, 1]})
    ax = axs[0]
    x = np.arange(3)
    for vals, c, mk, lab in ((H09, ORANGE, "o", "model / heuristic, 60 held-out views (09)"),
                             (H59, RUST, "s", "model / heuristic, 256 held-out views (59)"),
                             (L09, LIGHT, "o", "model / labeller's tree (09)"),
                             (L59, GREY, "s", "model / labeller's tree (59)")):
        ax.plot(x, vals, mk + "-", color=c, ms=6, label=lab)
    ax.axhline(1, color=DARK, lw=1)
    ax.set_xticks(x, ["seed " + s for s in SEEDS]); ax.set_ylim(0.92, 1.005)
    ax.set_ylabel("counted cost ratio (below 1 is cheaper)")
    ax.set_title("(a) the depth-2 tree, per seed", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.4, frameon=False, loc="upper center", ncol=2); ax.yaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    y = np.arange(len(HEUR_SAH))[::-1]
    ax.barh(y, [v - 1 for _, v in HEUR_SAH], 0.55, left=1, color=RED, alpha=0.85, zorder=2)
    for yy, (_, v) in zip(y, HEUR_SAH):
        ax.text(v + 0.0006, yy, "%.4f" % v, va="center", fontsize=6.8, color=DARK)
    ax.axvline(1, color=DARK, lw=1)
    ax.set_yticks(y, [n for n, _ in HEUR_SAH], fontsize=7.2); ax.set_xlim(0.995, 1.04)
    ax.set_xlabel("heuristic tree / SAH (above 1 is worse)")
    ax.set_title("(b) the baseline against SAH (other runs)", fontsize=8.3, loc="left", color=DARK)
    ax.xaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "node_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results()
    print("written", sorted(os.listdir(OUT)))
