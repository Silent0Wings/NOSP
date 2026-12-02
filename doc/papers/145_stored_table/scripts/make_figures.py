"""Figures of the paper "A stored visibility table against live occlusion culling" (winners 145 and 147).

Numbers copied from the record (read only):
  winning_ideas/_output/145_table_vs_live_occlusion/full/06_summary/gate_summary.md   gate, reported arms, per mesh
  winning_ideas/_output/147_one_mesh_table_normal_bins/full/06_summary/gate_summary.md  gate, reported arms, per mesh
  winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md (Evidence: with GPU and host time added, 51.8 / 47.9 / 29.3 % slower)
Writes doc/papers/145_stored_table/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)
TIERS = ["T100k", "T250k", "T500k"]
T145_LIVE = [98.9, 99.0, 99.0]
T145_WHOLE = [17.9, 15.5, 28.6]
WHOLE_LIVE = [98.7, 98.8, 98.7]
B147_WHOLE = [18.2, 22.4, 33.4]; B147_UP = [0.8318, 0.7877, 0.6710]
B147_VS_TABLE = [-0.5, 7.4, 4.3]
ADDED = [-51.8, -47.9, -29.3]
# per mesh, microseconds: whole, live16, table (worst of seeds), table_bins (worst of seeds)
PM = [("T100k_1", 12.4, 980.1, 12.4, 12.2), ("T100k_2", 16.0, 1248.6, 13.2, 13.1), ("T100k_3", 10.6, 561.0, 5.5, 7.2),
      ("T250k_1", 29.6, 2421.3, 25.0, 25.5), ("T250k_2", 27.9, 2343.9, 23.5, 21.6), ("T250k_3", 27.4, 2294.5, 23.3, 21.1),
      ("T500k_1", 63.7, 4679.2, 45.5, 40.7), ("T500k_2", 64.8, 5297.3, 53.8, 50.5), ("T500k_3", 52.7, 4158.3, 36.8, 35.1)]


def overview():
    fig, ax = three_panels(titles=("The problem", "A stored table", "What it gave"),
                           subs=("live occlusion culling asks the GPU,\nevery frame, which groups are hidden",
                                 "look up which groups a view keeps;\ndraw them as merged ranges",
                                 "9 meshes, 108 held-out views,\n3 seeds, worst seed kept"))
    for i in range(7):
        for j in range(4):
            on = (i + j) % 3 != 0
            ax.add_patch(Rectangle((0.8 + i * 0.72, 3.2 + j * 0.78), 0.62, 0.66, fc=LIGHT if on else PALE, ec=ORANGE if on else GREY, lw=0.6))
    ax.text(3.35, 6.6, "groups of 64 triangles: kept (orange) or hidden", ha="center", fontsize=7.1, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 1.8, "Live culler: a depth pre-pass, then one box\nocclusion query per group (or per 16 groups),\neach draw waits on its query: about 0.5 to 5 ms\nper view here.", fc="white", ec=GREY, fs=7.0)
    box(ax, 7.4, 5.9, 6.5, 0.85, "view direction and distance -> table bucket", fc=PEACH, ec=LIGHT, fs=7.2)
    box(ax, 7.4, 4.55, 6.5, 0.95, "the bucket's group mask, built once from\ntraining views (a group kept if any view saw it)", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 7.4, 3.2, 6.5, 0.95, "one multi-draw of merged ranges; 147 also skips\nnormal bins that face away", fc=PEACH, ec=ORANGE, fs=7.2)
    arrow(ax, (10.65, 5.9), (10.65, 5.5)); arrow(ax, (10.65, 4.55), (10.65, 4.15))
    box(ax, 7.2, 0.25, 6.85, 1.6, "No network in the frame: the lookup time is\nthe one recorded when the table was made.\nHardware back-face culling stays on in every arm.", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "16 to 33 % faster", "than drawing the whole mesh",
                 "99 % faster than live culling", "yet the whole mesh is 98.7 % faster too",
                 ["- the live culler is a slow baseline",
                  "- frame = max(GPU, host); added up,",
                  "  147 is 29 to 52 % slower",
                  "- normal bins add 4 to 7 % on two tiers,",
                  "  none on the smallest; holes reported"])
    fig.savefig(os.path.join(OUT, "table_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.3), gridspec_kw={"width_ratios": [1.3, 1]})
    ax = axs[0]
    x = np.arange(3); w = 0.26
    ax.bar(x - w, T145_WHOLE, w * 0.92, color=ORANGE, label="stored table (145) vs whole mesh", zorder=2)
    ax.bar(x, B147_WHOLE, w * 0.92, color=RUST, label="table + normal bins (147) vs whole mesh", zorder=2)
    ax.bar(x + w, ADDED, w * 0.92, color=GREY, label="147 with GPU and host time added (reported)", zorder=2)
    for xs, vals in ((x - w, T145_WHOLE), (x, B147_WHOLE), (x + w, ADDED)):
        for xx, v in zip(xs, vals):
            ax.text(xx, v + (1 if v >= 0 else -4), "%.1f" % v, ha="center", fontsize=6.4, color=DARK)
    for xx, u in zip(x, B147_UP):
        ax.plot([xx - w * 0.4, xx + w * 0.4], [100 * (1 - u)] * 2, color=DARK, lw=1.2, zorder=3)
    ax.axhline(0, color=SLATE, lw=1)
    ax.set_xticks(x, TIERS); ax.set_ylim(-60, 45); ax.set_ylabel("% faster than the whole mesh")
    ax.set_title("(a) against drawing the whole mesh", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.3, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=2); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    ax.bar(x - 0.18, T145_LIVE, 0.34, color=ORANGE, label="stored table vs live culling", zorder=2)
    ax.bar(x + 0.18, WHOLE_LIVE, 0.34, color=GREY, label="whole mesh vs live culling", zorder=2)
    for xs, vals in ((x - 0.18, T145_LIVE), (x + 0.18, WHOLE_LIVE)):
        for xx, v in zip(xs, vals):
            ax.text(xx, v + 1.5, "%.1f" % v, ha="center", fontsize=6.4, color=DARK)
    ax.set_xticks(x, TIERS); ax.set_ylim(0, 118); ax.set_ylabel("% faster than live occlusion culling")
    ax.set_title("(b) the gated baseline, and why it is weak", fontsize=8.3, loc="left", color=DARK)
    ax.legend(fontsize=6.3, frameon=False, loc="upper center", ncol=2); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "table_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def permesh():
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    y = np.arange(len(PM))[::-1]
    for yy, (n, wh, lv, tb, tbb) in zip(y, PM):
        ax.scatter([wh], [yy], s=34, color=GREY, zorder=3)
        ax.scatter([tb], [yy + 0.12], s=30, color=ORANGE, zorder=3)
        ax.scatter([tbb], [yy - 0.12], s=30, color=RUST, marker="s", zorder=3)
    ax.scatter([], [], s=34, color=GREY, label="whole mesh")
    ax.scatter([], [], s=30, color=ORANGE, label="stored table (145)")
    ax.scatter([], [], s=30, color=RUST, marker="s", label="table + normal bins (147)")
    ax.set_yticks(y, [p[0] for p in PM], fontsize=7.2)
    ax.set_xlabel("microseconds per view: max(GPU, host) + lookup (worst seed)")
    ax.set_title("live culling: 561 to 5,297 us per view, off this scale", fontsize=7.5, loc="right", color=SLATE)
    ax.legend(fontsize=6.6, frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    ax.xaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "table_permesh.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); permesh()
    print("written", sorted(os.listdir(OUT)))
