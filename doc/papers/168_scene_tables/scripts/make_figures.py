"""Figures of the paper "Per-object stored tables in a scene of many objects" (winners 168, 169, 174).

Numbers copied from the record (read only):
  winning_ideas/_output/168_scene_stored_tables/full/06_summary/gate_summary.md   (gate per arm, worst size; first path table)
  winning_ideas/_output/169_scene_shadow_tables/full/07_summary/gate_summary.md   (gate per scene size)
  winning_ideas/_output/174_scene_table_gpu_bins_pass/full/06_summary/gate_summary.md (gate per size; against t145 and t147)
Writes doc/papers/168_scene_tables/figures/*.png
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
SIZES = ["10 objects", "40 objects", "160 objects"]
S169_ALL = [0.7148, 0.7330, 0.7339]; S169_TUNED = [0.5667, 0.5802, 0.5801]
S174_ALL = [0.5856, 0.4252, 0.2913]; S174_FR = [0.8995, 0.7804, 0.7649]
S174_T145 = [1.1176, 0.9861, 0.9522]; S174_T145U = [1.1508, 1.0143, 0.9592]
S174_T147 = [0.5625, 0.4507, 0.4217]
# 168 gate (worst size): t145 and t147 against draw_all and obj_frustum
G168 = {"t145 (stored table)": (0.5307, 0.8242), "t147 (table + bins on the CPU)": (1.0660, 1.9861)}


def overview():
    fig, ax = three_panels(titles=("The problem", "One table per mesh", "What it gave"),
                           subs=("scenes of 10 to 160 copies of nine meshes;\nculling each object is not enough",
                                 "each object reads its mesh's table with\nthe camera in the object's own frame",
                                 "three experiments, 10 / 40 / 160 objects,\nworst size kept"))
    rng = np.random.default_rng(6)
    for _ in range(26):
        x, y, s = rng.uniform(0.7, 5.8), rng.uniform(2.6, 6.6), rng.uniform(0.25, 0.55)
        ax.add_patch(Rectangle((x, y), s, s * 0.8, fc=LIGHT, ec=ORANGE, lw=0.6, alpha=0.8))
    box(ax, 0.35, 0.25, 6.2, 1.6, "Per-object frustum culling drops whole objects\noff screen, but every object on screen is drawn\nin full, its hidden parts too.", fc="white", ec=GREY, fs=7.0)
    box(ax, 7.4, 5.9, 6.5, 0.85, "camera in the object's frame -> table row", fc=PEACH, ec=LIGHT, fs=7.0)
    box(ax, 7.4, 4.55, 6.5, 0.95, "168: draw the kept groups; 174: a GPU pass also\nskips back-facing normal bins", fc=PEACH, ec=ORANGE, fs=7.0)
    box(ax, 7.4, 3.2, 6.5, 0.95, "169: the same for the sun's shadow pass,\nwith a table of casters per sun direction", fc=PEACH, ec=ORANGE, fs=7.0)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.6, "The tables are the single-mesh winners' tables\n(145, 147, 146/162), refilled where needed,\nbuilt before use. No network.", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "10 to 24 % faster", "than per-object culling (174)",
                 "27 to 29 % faster shadow pass", "than drawing every caster (169)",
                 ["- 0.3 to 5.1 % of visible groups missing",
                  "  (holes, reported only)",
                  "- bins on the CPU lost (147 arm of 168);",
                  "  on the GPU (174) they beat the plain",
                  "  table only at 160 objects"])
    fig.savefig(os.path.join(OUT, "scene_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 3, figsize=(10.4, 3.2))
    x = np.arange(3)
    ax = axs[0]
    ax.bar(x - 0.18, [100 * (1 - r) for r in S174_FR], 0.34, color=ORANGE, label="vs per-object frustum culling", zorder=2)
    ax.bar(x + 0.18, [100 * (1 - r) for r in S174_ALL], 0.34, color=RUST, label="vs drawing everything", zorder=2)
    for i in range(3):
        ax.text(i - 0.18, 100 * (1 - S174_FR[i]) + 1.2, "%.0f" % (100 * (1 - S174_FR[i])), ha="center", fontsize=6.5, color=DARK)
        ax.text(i + 0.18, 100 * (1 - S174_ALL[i]) + 1.2, "%.0f" % (100 * (1 - S174_ALL[i])), ha="center", fontsize=6.5, color=DARK)
    ax.set_xticks(x, SIZES, fontsize=7); ax.set_ylim(0, 85); ax.set_ylabel("% faster (median)")
    ax.set_title("(a) table + GPU bins (174), camera pass", fontsize=8, loc="left", color=DARK)
    ax.legend(fontsize=6.2, frameon=False, loc="upper left"); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    for i, (m, u) in enumerate(zip(S174_T145, S174_T145U)):
        c = ORANGE if u < 1 else (GREY if m < 1 else RED)
        ax.plot([i, i], [m, u], color=c, lw=1.6); ax.scatter([i], [m], s=30, color=c, zorder=3)
        ax.text(i + 0.1, m, "%.3f" % m, fontsize=6.4, va="center", color=DARK)
    ax.axhline(1, color=SLATE, lw=1, ls="--")
    ax.set_xticks(x, SIZES, fontsize=7); ax.set_ylim(0.9, 1.2); ax.set_ylabel("frame time, 174 / plain table")
    ax.set_title("(b) do the GPU bins beat the plain table?", fontsize=8, loc="left", color=DARK); clean(ax)
    ax = axs[2]
    ax.bar(x - 0.18, [100 * (1 - r) for r in S169_ALL], 0.34, color=ORANGE, label="vs drawing every caster", zorder=2)
    ax.bar(x + 0.18, [100 * (1 - r) for r in S169_TUNED], 0.34, color=RUST, label="vs tuned light-frustum test", zorder=2)
    for i in range(3):
        ax.text(i - 0.18, 100 * (1 - S169_ALL[i]) + 1, "%.0f" % (100 * (1 - S169_ALL[i])), ha="center", fontsize=6.5, color=DARK)
        ax.text(i + 0.18, 100 * (1 - S169_TUNED[i]) + 1, "%.0f" % (100 * (1 - S169_TUNED[i])), ha="center", fontsize=6.5, color=DARK)
    ax.set_xticks(x, SIZES, fontsize=7); ax.set_ylim(0, 58); ax.set_ylabel("% faster (median)")
    ax.set_title("(c) sun shadow tables (169), shadow pass", fontsize=8, loc="left", color=DARK)
    ax.legend(fontsize=6.2, frameon=False, loc="upper left"); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "scene_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def arms168():
    fig, ax = plt.subplots(figsize=(6.4, 2.4))
    names = list(G168)
    y = np.arange(2)[::-1]
    for yy, n in zip(y, names):
        a, f = G168[n]
        ax.barh(yy + 0.18, a, 0.34, color=GREY, zorder=2)
        ax.barh(yy - 0.18, f, 0.34, color=ORANGE if f < 1 else RED, zorder=2)
        ax.text(a + 0.03, yy + 0.18, "%.3f vs drawing everything" % a, va="center", fontsize=6.6, color=DARK)
        ax.text(f + 0.03, yy - 0.18, "%.3f vs per-object frustum" % f, va="center", fontsize=6.6, color=DARK)
    ax.axvline(1, color=SLATE, lw=1, ls="--")
    ax.set_yticks(y, names, fontsize=7.5); ax.set_xlim(0, 2.9)
    ax.set_xlabel("median frame time against the baseline, worst scene size (168)")
    ax.xaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "scene_arms168.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); arms168()
    print("written", sorted(os.listdir(OUT)))
