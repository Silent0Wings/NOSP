"""Figures of the paper "Stored per-tile light lists by camera pose" (winner 164).

Numbers copied from the record (read only):
  winning_ideas/_output/164_tiled_lights_wide_pose_table/full/08_summary/gate_summary.md
      gate table per tier; reported arms per tier; per mesh microseconds per call, hits, list growth, memory
Writes doc/papers/164_tiled_lights/figures/*.png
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

TIERS = ["T100k", "T250k", "T500k"]
WB = [0.5620, 0.5754, 0.5798]; WBU = [0.6098, 0.6213, 0.6317]
COLD = [0.7951, 0.8377, 0.7803]
ARMS = {"wide table (gated)": [0.5620, 0.5754, 0.5798], "16 x 4 x 4 table": [0.6109, 0.6043, 0.6419],
        "narrow table (idea 148)": [0.8545, 0.8524, 0.8728], "exact lists (oracle)": [0.3525, 0.3552, 0.3490],
        "plain, no tiling": [4.3532, 4.3552, 4.3232]}
GROW = [359.38, 374.48, 378.51]; MIB = [400.6, 412.5, 431.3]; HITS = [98.46, 98.46, 97.84]
# per mesh: name, binned, plain, wide, oracle microseconds per call
PM = [("T100k_1", 2.97, 12.88, 1.67, 1.03), ("T100k_2", 2.94, 12.83, 1.57, 1.03), ("T100k_3", 2.95, 12.80, 1.73, 1.04),
      ("T250k_1", 2.98, 12.85, 1.71, 1.07), ("T250k_2", 2.96, 12.83, 1.63, 1.03), ("T250k_3", 2.94, 12.87, 1.77, 1.04),
      ("T500k_1", 2.99, 12.89, 1.72, 1.04), ("T500k_2", 2.97, 12.86, 1.72, 1.04), ("T500k_3", 2.97, 12.81, 1.76, 1.04)]


def overview():
    fig, ax = three_panels(titles=("The problem", "A table by camera pose", "What it gave"),
                           subs=("each frame, every screen tile needs\nthe list of lights that touch it",
                                 "store the lists per pose cell;\ncopy them out on a hit",
                                 "9 meshes, 128 point lights,\n108 held-out views, worst of 3 seeds"))
    for i in range(6):
        for j in range(4):
            ax.add_patch(Rectangle((0.8 + i * 0.85, 3.0 + j * 0.85), 0.85, 0.85, fc=PALE, ec=GREY, lw=0.6))
    rng = np.random.default_rng(4)
    for _ in range(9):
        x, y = rng.uniform(1.1, 5.6), rng.uniform(3.2, 6.1)
        ax.add_patch(Circle((x, y), rng.uniform(0.35, 0.8), fc=LIGHT, ec=ORANGE, alpha=0.35, lw=0.8))
        ax.add_patch(Circle((x, y), 0.07, fc=ORANGE, ec="none"))
    ax.text(3.35, 6.75, "screen tiles and point lights with their reach", ha="center", fontsize=7.2, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 1.6, "Binned build: test every light against the\nview's tile planes and write each tile's list,\nevery frame (about 3 microseconds here).", fc="white", ec=GREY, fs=7.2)
    box(ax, 7.4, 5.9, 6.5, 0.85, "camera pose -> cell of a 12 x 6 x 6 pose table", fc=PEACH, ec=LIGHT, fs=7.2)
    box(ax, 7.4, 4.55, 6.5, 0.95, "hit: copy the cell's conservative tile lists\nmiss: fall back to the binned build", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 7.4, 3.2, 6.5, 0.95, "loop over each tile's lights, upload the grid\n(timed in every arm)", fc=PALE, ec=GREY, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.6, "Lists are conservative: no light-tile pair may be\nmissed. No network. The table is built once\nper mesh, outside the timing.", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "42 to 44 % faster", "than the binned build, every tier",
                 "0 missed light-tile pairs", "98 % of views served from the table",
                 ["- unearned: lists hold 3.6 to 3.8 times",
                  "  the exact pairs",
                  "- 401 to 431 MiB of table per mesh",
                  "- about 1.3 us saved per call; the light",
                  "  loop stands in for real shading"])
    fig.savefig(os.path.join(OUT, "tiles_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.3), gridspec_kw={"width_ratios": [1, 1.3]})
    ax = axs[0]
    x = np.arange(3)
    v = [100 * (1 - m) for m in WB]
    ax.bar(x, v, 0.55, color=ORANGE, zorder=2)
    for i, (vv, u) in enumerate(zip(v, WBU)):
        ax.text(i, vv + 0.8, "%.1f" % vv, ha="center", fontsize=7, color=DARK)
        ax.plot([i - 0.25, i + 0.25], [100 * (1 - u)] * 2, color=DARK, lw=1.3, zorder=3)
    ax.set_xticks(x, TIERS); ax.set_ylim(0, 55); ax.set_ylabel("% faster than the binned build")
    ax.set_title("(a) the gated result (dash: least gain allowed)", fontsize=8.3, loc="left", color=DARK)
    ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    cols = [ORANGE, LIGHT, GREY, GREEN, SLATE]
    names = list(ARMS)
    w = 0.16
    for k, (n, c) in enumerate(zip(names, cols)):
        ax.bar(x + (k - 2) * w, ARMS[n], w * 0.92, color=c, label=n, zorder=2)
    ax.axhline(1, color=SLATE, lw=1, ls="--")
    ax.set_yscale("log"); ax.set_ylim(0.2, 7)
    ax.set_yticks([0.25, 0.5, 1, 2, 4], ["0.25", "0.5", "1", "2", "4"])
    ax.set_xticks(x, TIERS); ax.set_ylabel("cost against the binned build (log)")
    ax.set_title("(b) every arm (binned build = 1)", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.4, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "tiles_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def permesh():
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    y = np.arange(len(PM))[::-1]
    for yy, (n, b, p, wv, o) in zip(y, PM):
        ax.plot([o, b], [yy, yy], color=LINE, lw=5, solid_capstyle="round", zorder=1)
        ax.scatter([b], [yy], s=34, color=GREY, zorder=3)
        ax.scatter([wv], [yy], s=34, color=ORANGE, zorder=3)
        ax.scatter([o], [yy], s=30, marker="D", facecolor="white", edgecolor=GREEN, zorder=3)
    ax.scatter([], [], s=34, color=GREY, label="binned build")
    ax.scatter([], [], s=34, color=ORANGE, label="wide table")
    ax.scatter([], [], s=30, marker="D", facecolor="white", edgecolor=GREEN, label="exact lists (oracle)")
    ax.set_yticks(y, [p[0] for p in PM], fontsize=7.2); ax.set_xlim(0.8, 3.2)
    ax.set_xlabel("microseconds per call (list build or lookup, light loop and upload)")
    ax.set_title("plain arm (no tiling): 12.8 to 12.9 us per call, off this scale", fontsize=7.5, loc="right", color=SLATE)
    ax.legend(fontsize=6.6, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    ax.xaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "tiles_permesh.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def costs():
    fig, axs = plt.subplots(1, 3, figsize=(10.4, 2.8))
    x = np.arange(3)
    for ax, vals, ttl, yl, c, fmt in ((axs[0], GROW, "(a) extra pairs in the lists", "% more than the exact pairs", RED, "%.0f"),
                                      (axs[1], MIB, "(b) table memory per mesh", "MiB (limit 512)", SLATE, "%.0f"),
                                      (axs[2], [100 * (1 - c) for c in COLD], "(c) one cold call (cell not cached)", "% faster than binned", ORANGE, "%.1f")):
        ax.bar(x, vals, 0.55, color=c, zorder=2)
        for i, v in enumerate(vals):
            ax.text(i, v * 1.02 + 1, fmt % v, ha="center", fontsize=6.8, color=DARK)
        ax.set_xticks(x, TIERS, fontsize=7.5); ax.set_ylabel(yl, fontsize=7.5)
        ax.set_title(ttl, fontsize=8.3, loc="left", color=DARK); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    axs[1].axhline(512, color=RED, lw=1, ls="--"); axs[1].set_ylim(0, 580)
    axs[0].set_ylim(0, 450); axs[2].set_ylim(0, 30)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "tiles_costs.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); permesh(); costs()
    print("written", sorted(os.listdir(OUT)))
