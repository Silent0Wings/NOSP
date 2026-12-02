"""Figures of the paper "A light-pose table of shadow casters" (winners 146 and 162).

Numbers copied from the record (read only):
  winning_ideas/_output/146_shadow_caster_table_frustum/full/10_summary/gate_summary.md
  winning_ideas/_output/162_shadow_caster_table_tuned_baseline/full/10_summary/gate_summary.md
  winning_ideas/146_shadow_caster_table_frustum/GRADUATION.md (holes 0.2 to 0.8 % of visible groups)
Writes doc/papers/146_caster_table/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Rectangle, Circle, Polygon  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
TIERS = ["T100k", "T250k", "T500k"]
# cost ratios against each baseline (lower is faster)
T_FLAT146 = [0.5133, 0.4931, 0.4535]; T_FLAT146_U = [0.5478, 0.5195, 0.4672]
T_TUNED = [0.6726, 0.6132, 0.5368]; T_TUNED_U = [0.7066, 0.6414, 0.5536]
T_WHOLE = [0.5419, 0.4936, 0.4167]
ORACLE_TUNED = [0.5204, 0.4571, 0.3944]
TUNED_WHOLE = [1 - 0.217, 1 - 0.144, 1 - 0.207]
SCALAR_TUNED = [1.3714, 1.3576, 1.3667]
TREE_TUNED = [2.295, 2.411, 3.255]


def overview():
    fig, ax = three_panels(titles=("The problem", "A table over light poses", "What it gave"),
                           subs=("a shadow map must draw every part\nthat can cast into the camera's view",
                                 "store, per light-pose cell, which\ngroups own a shadow texel",
                                 "9 meshes, held-out light poses,\n3 seeds, worst seed kept"))
    ax.add_patch(Circle((1.0, 6.4), 0.22, fc="#FACC15", ec="#CA8A04")); ax.text(1.0, 6.85, "light", ha="center", fontsize=7.3, color=SLATE)
    ax.add_patch(Polygon([[1.2, 6.3], [6.1, 7.0], [6.1, 3.0]], fc="#FEF9C3", ec="#CA8A04", alpha=0.5, lw=0.8))
    rng = np.random.default_rng(2)
    for _ in range(16):
        x, y = rng.uniform(2.6, 5.8), rng.uniform(3.4, 6.4)
        own = rng.uniform() < 0.45
        ax.add_patch(Rectangle((x, y), 0.32, 0.32, fc=ORANGE if own else PALE, ec=RUST if own else GREY, lw=0.6))
    ax.text(3.5, 2.55, "orange: groups that own a shadow texel", ha="center", fontsize=7, color=RUST)
    box(ax, 0.35, 0.25, 6.2, 1.6, "Baseline: test every group's box against\nthe light frustum each frame,\nand draw what passes.", fc="white", ec=GREY, fs=7.2)
    box(ax, 7.4, 5.75, 6.5, 1.0, "light pose -> cell\n(distance shell x 16 x 16 directions)", fc=PEACH, ec=LIGHT, fs=7.0)
    box(ax, 7.4, 4.55, 6.5, 0.95, "the cell's listed groups, then the light\nfrustum test on those only", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 7.4, 3.2, 6.5, 0.95, "draw them as merged ranges of one buffer;\na miss runs the frustum test alone", fc=PEACH, ec=ORANGE, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.6, "No network. 8,192 training light poses per\nseed fill the table; it is built once per mesh,\noutside the timing.", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "33 to 46 % faster", "than a tuned light-frustum test (162)",
                 "49 to 55 % vs first baseline", "which turned out to be slow (146)",
                 ["- the first baseline was a slow scalar",
                  "  loop; the tuned one is 37 to 40 % faster",
                  "- holes 0.2 to 0.8 % of visible groups,",
                  "  reported only",
                  "- an exact per-pose list would be cheaper"])
    fig.savefig(os.path.join(OUT, "caster_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.3), gridspec_kw={"width_ratios": [1.1, 1]})
    ax = axs[0]
    x = np.arange(3); w = 0.26
    sets = [("table vs scalar flat test (146's gate)", T_FLAT146, T_FLAT146_U, LIGHT),
            ("table vs tuned flat test (162's gate)", T_TUNED, T_TUNED_U, ORANGE),
            ("table vs whole mesh (162)", T_WHOLE, None, RUST)]
    for k, (lab, v, u, c) in enumerate(sets):
        g = [100 * (1 - r) for r in v]
        ax.bar(x + (k - 1) * w, g, w * 0.92, color=c, label=lab, zorder=2)
        for i, gg in enumerate(g):
            ax.text(x[i] + (k - 1) * w, gg + 1, "%.1f" % gg, ha="center", fontsize=6.3, color=DARK)
            if u:
                ax.plot([x[i] + (k - 1) * w - w * 0.4, x[i] + (k - 1) * w + w * 0.4], [100 * (1 - u[i])] * 2, color=DARK, lw=1.2, zorder=3)
    ax.set_xticks(x, TIERS); ax.set_ylim(0, 75); ax.set_ylabel("% faster (dash: least gain allowed)")
    ax.set_title("(a) the table against each baseline", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.3, frameon=False, loc="upper left"); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    arms = [("box tree", TREE_TUNED, SLATE), ("scalar flat (146's baseline)", SCALAR_TUNED, GREY),
            ("whole mesh", [1 / t for t in TUNED_WHOLE], "#CBD5E1"), ("table (gated)", T_TUNED, ORANGE),
            ("exact per pose (not a method)", ORACLE_TUNED, GREEN)]
    w = 0.16
    for k, (lab, v, c) in enumerate(arms):
        ax.bar(x + (k - 2) * w, v, w * 0.92, color=c, label=lab, zorder=2)
    ax.axhline(1, color=SLATE, lw=1, ls="--")
    ax.set_yscale("log"); ax.set_ylim(0.3, 4.5); ax.set_yticks([0.5, 1, 2, 4], ["0.5", "1", "2", "4"])
    ax.set_xticks(x, TIERS); ax.set_ylabel("cost against the tuned flat test (log)")
    ax.set_title("(b) every arm (tuned flat test = 1)", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.2, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "caster_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results()
    print("written", sorted(os.listdir(OUT)))
