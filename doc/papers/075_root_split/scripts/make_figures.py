"""Figures of the paper "Choosing the root split of a ray-tracing tree per view" (winners 75, 81, re-timed by 191).

Numbers copied from the record (read only):
  winning_ideas/_output/75_root_split_bvh_index/full/04_summary/gate_summary.md   counted cost, 9 meshes
  winning_ideas/_output/81_root_bvh_time_wider/full/05_summary/gate_summary.md      timed, 26 meshes; cost of the pick
  winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/gate_summary.md   the same 26 meshes in Turbo
  winning_ideas/75_root_split_bvh_index/GRADUATION.md (Evidence: idea 86's 8-wide BVH at 0.23 to 0.40 of the default SAH)
Writes doc/papers/075_root_split/figures/*.png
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

# 75: mesh, pick/SAH (counted), CI upper, plain bvh-index/SAH, pick/plain
C75 = [("high_depth_complexity", 0.944338, 0.951359, 1.017223, 0.928349), ("elongated_diagonal", 0.985280, 0.988701, 0.987927, 0.997321),
       ("ellipsoid_cluster", 0.981083, 0.983430, 0.996653, 0.984377), ("curved_torus", 0.953011, 0.954248, 0.954748, 0.998181),
       ("suzane_lvl_1", 0.943942, 0.950491, 0.961569, 0.981668), ("bunny", 0.974318, 0.976726, 0.993587, 0.980607),
       ("dragon_res4", 0.967223, 0.971255, 0.987183, 0.979781), ("dragon_res3", 0.976058, 0.979275, 0.987843, 0.988070),
       ("crytek_sponza", 0.845223, 0.849284, 0.883256, 0.956940)]
# 81 (Performance) and 191 (Turbo): mesh, category, triangles, 81 pick/SAH, 81 upper, pick/plain, 191 pick/SAH, 191 upper,
# picked trees MB, usable trees MB, break-even rays
T = [
 ("architecture_db92", "architecture", 82574, 0.1328, 0.1386, 0.9599, 0.1255, 0.1308, 14.68, 159.04, 34952),
 ("clutter_ddc4", "clutter", 20408, 0.7340, 0.7391, 0.9855, 0.7342, 0.7394, 7.06, 65.98, 128261),
 ("architecture_d541", "architecture", 10816, 0.7722, 0.7755, 0.9814, 0.7722, 0.7755, 1.26, 32.34, 105365),
 ("clutter_1736", "clutter", 51120, 0.8046, 0.8185, 0.9704, 0.8058, 0.8198, 4.13, 197.94, 598682),
 ("interior_8160", "interior", 25292, 0.8253, 0.8349, 0.8854, 0.8247, 0.8345, 5.46, 52.59, 848728),
 ("architecture_870f", "architecture", 32462, 0.9069, 0.9118, 0.9753, 0.9057, 0.9106, 18.04, 90.32, 1369727),
 ("clutter_1060", "clutter", 3008, 0.9123, 0.9197, 0.9230, 0.9119, 0.9184, 1.09, 11.07, 294354),
 ("interior_3791", "interior", 45114, 0.9136, 0.9243, 0.9246, 0.9128, 0.9236, 14.94, 125.85, 3131750),
 ("thin_de99", "thin", 2000, 0.9272, 0.9328, 0.9310, 0.9272, 0.9333, 0.33, 6.34, 352908),
 ("organic_fa01", "organic", 24148, 0.9351, 0.9398, 0.9800, 0.9360, 0.9407, 12.19, 77.04, 2141357),
 ("interior_e611", "interior", 13518, 0.9494, 0.9518, 0.9653, 0.9498, 0.9524, 0.75, 41.74, 957215),
 ("organic_ce56", "organic", 13332, 0.9518, 0.9542, 0.9941, 0.9520, 0.9549, 4.13, 38.97, 1448072),
 ("curved_torus", "test mesh", 768, 0.9523, 0.9540, 0.9982, 0.9531, 0.9550, 0.02, 2.71, 75955),
 ("uneven_detail_scene", "generated", 5776, 0.9541, 0.9561, 1.0015, 0.9452, 0.9478, 0.00, 6.54, 836776),
 ("high_depth_complexity", "test mesh", 192, 0.9574, 0.9636, 0.9477, 0.9552, 0.9625, 0.03, 0.83, 25572),
 ("organic_cefd", "organic", 86328, 0.9604, 0.9626, 0.9842, 0.9598, 0.9620, 88.04, 266.59, 8031291),
 ("interior_6456", "interior", 11757, 0.9606, 0.9685, 0.9806, 0.9593, 0.9668, 1.00, 26.91, 2091961),
 ("clutter_cbc1", "clutter", 16062, 0.9609, 0.9625, 0.9984, 0.9609, 0.9626, 2.24, 41.24, 1575630),
 ("architecture_c0fb", "architecture", 29561, 0.9616, 0.9634, 0.9973, 0.9604, 0.9625, 12.38, 96.63, 3810314),
 ("suzane_lvl_1", "test mesh", 1968, 0.9640, 0.9688, 0.9957, 0.9641, 0.9688, 1.23, 12.96, 555010),
 ("thin_5c83", "thin", 43420, 0.9706, 0.9729, 0.9850, 0.9707, 0.9734, 35.39, 145.37, 8559959),
 ("thin_718f", "thin", 6208, 0.9710, 0.9731, 0.9931, 0.9703, 0.9724, 2.40, 20.62, 1007308),
 ("thin_84d4", "thin", 73598, 0.9771, 0.9790, 0.9970, 0.9800, 0.9837, 35.57, 263.87, 16194227),
 ("lowpoly_9750", "lowpoly", 576, 0.9774, 0.9834, 0.9822, 0.9782, 0.9843, 0.15, 1.98, 279781),
 ("lowpoly_c789", "lowpoly", 2276, 0.9787, 0.9805, 0.9862, 0.9788, 0.9807, 0.71, 7.33, 634424),
 ("lowpoly_08f9", "lowpoly", 1864, 0.9855, 0.9899, 0.9982, 0.9856, 0.9905, 0.25, 5.30, 1239766),
]


def overview():
    fig, ax = three_panels(titles=("The problem", "A root per view", "What it gave"),
                           subs=("one tree for every view, though\nthe best first split depends on the view",
                                 "prebuild a tree per split plane;\npick one per view with a lookup",
                                 "counted on 9 meshes, timed on 26,\nre-timed in a second power mode"))
    # problem: a scene with a split plane, two cameras
    ax.add_patch(Rectangle((0.7, 2.6), 5.4, 4.2, fc=PALE, ec=SLATE, lw=1.2))
    for (x, y, w, h) in [(1.0, 3.0, 1.2, 1.0), (1.3, 5.2, 0.9, 1.1), (3.6, 3.3, 1.6, 0.7), (4.5, 5.0, 1.2, 1.3), (2.6, 4.4, 0.6, 0.6)]:
        ax.add_patch(Rectangle((x, y), w, h, fc=LIGHT, ec=ORANGE, lw=0.8))
    ax.plot([3.4, 3.4], [2.6, 6.8], color=RUST, lw=2); ax.text(3.4, 6.95, "one fixed split", ha="center", fontsize=7.2, color=RUST)
    ax.plot([0.7, 6.1], [4.75, 4.75], color=GREEN, lw=2, ls="--"); ax.text(6.05, 2.25, "dashed: better for this view", ha="right", fontsize=7, color=GREEN)
    box(ax, 0.35, 0.25, 6.2, 1.3, "Ray cost depends on which boxes a ray enters\nfirst; the root split decides most of that.", fc="white", ec=GREY, fs=7.2)
    # idea
    for i, y in enumerate([6.2, 5.3, 4.4]):
        box(ax, 7.4, y, 2.4, 0.7, "tree %d" % (i + 1) if i < 2 else "... tree 153", fc=PALE, ec=GREY, fs=7)
    ax.text(8.6, 3.75, "two subtrees joined\nunder each of 153\naxis planes, built once", ha="center", fontsize=7, color=SLATE, va="top")
    box(ax, 10.7, 5.2, 3.3, 1.0, "view direction\nand distance", fc=PEACH, ec=LIGHT, fs=7.3)
    box(ax, 10.7, 3.7, 3.3, 1.0, "nearest-neighbour\nlookup over costs", fc=PEACH, ec=ORANGE, fs=7.3)
    box(ax, 10.7, 2.2, 3.3, 1.0, "trace with the\npicked tree", fc=PEACH, ec=ORANGE, fs=7.3)
    arrow(ax, (12.35, 5.2), (12.35, 4.7)); arrow(ax, (12.35, 3.7), (12.35, 3.2)); arrow(ax, (9.8, 5.65), (10.7, 4.2))
    box(ax, 7.2, 0.25, 6.85, 1.3, "No network. The trees are prebuilt: their build\ntime and memory are not in the timed number.", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "1.4 to 87 % faster", "ray walk, 26 of 26 meshes, CPU, timed\n(median about 5 % in Turbo)",
                 "2 to 16 % cheaper (counted)", "9 of 9 meshes against the SAH tree",
                 ["- much of the gain is the subtree",
                  "  builder itself, not the pick",
                  "- up to 88 MB of picked trees,",
                  "  build time not counted",
                  "- an 8-wide tree is far faster still"])
    fig.savefig(os.path.join(OUT, "root_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def counted():
    fig, ax = plt.subplots(figsize=(7.4, 3.0))
    names = [c[0] for c in C75]
    y = np.arange(len(C75))[::-1]
    for yy, (n, r, u, p, pp) in zip(y, C75):
        ax.plot([r, u], [yy, yy], color=ORANGE, lw=1.6)
        ax.scatter([r], [yy], s=34, color=ORANGE, zorder=3)
        ax.scatter([p], [yy], s=30, marker="s", facecolor="white", edgecolor=SLATE, zorder=3)
    ax.scatter([], [], s=34, color=ORANGE, label="per-view pick (line: to the upper end)")
    ax.scatter([], [], s=30, marker="s", facecolor="white", edgecolor=SLATE, label="plain bvh-index tree, no pick")
    ax.axvline(1, color=SLATE, lw=1, ls="--")
    ax.set_yticks(y, names, fontsize=7); ax.set_xlim(0.83, 1.03)
    ax.set_xlabel("counted ray cost against the default SAH tree (left is cheaper)")
    ax.legend(fontsize=6.6, frameon=False, loc="center left", bbox_to_anchor=(0.0, 0.62)); ax.xaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "root_counted.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def timed():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 5.2), gridspec_kw={"width_ratios": [1.35, 1]})
    ax = axs[0]
    order = sorted(T, key=lambda t: t[3])
    y = np.arange(len(order))[::-1]
    for yy, t in zip(y, order):
        ax.scatter([100 * (1 - t[3])], [yy + 0.15], s=22, color=ORANGE, zorder=3)
        ax.scatter([100 * (1 - t[6])], [yy - 0.15], s=22, color=SLATE, marker="D", zorder=3)
        ax.plot([100 * (1 - t[4]), 100 * (1 - t[3])], [yy + 0.15, yy + 0.15], color=LIGHT, lw=1.4)
    ax.scatter([], [], s=22, color=ORANGE, label="record (Performance mode); line: to its least gain")
    ax.scatter([], [], s=22, color=SLATE, marker="D", label="re-timed in Turbo (idea 191)")
    ax.set_yticks(y, ["%s (%s)" % (t[0], format(t[2], ",")) for t in order], fontsize=6.2)
    ax.set_xscale("symlog", linthresh=10); ax.set_xlim(0, 100)
    ax.set_xticks([0, 2, 5, 10, 20, 50, 90], ["0", "2", "5", "10", "20", "50", "90"])
    ax.set_xlabel("% faster ray walk than the default SAH tree (timed, CPU, one thread)")
    ax.set_title("(a) 26 meshes, two power modes", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.4, frameon=False, loc="lower right"); ax.xaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    sah = [100 * (1 - t[3]) for t in T]
    plain = [100 * (1 - t[5]) for t in T]
    ax.scatter(sah, plain, s=26, color=ORANGE, zorder=3)
    ax.set_xscale("symlog", linthresh=10); ax.set_xlim(0, 100); ax.set_ylim(-1, 13)
    ax.set_xticks([0, 2, 5, 10, 20, 50, 90], ["0", "2", "5", "10", "20", "50", "90"])
    ax.axhline(0, color=SLATE, lw=1, ls="--")
    ax.set_xlabel("% faster than the default SAH tree")
    ax.set_ylabel("% faster than the plain bvh-index tree")
    ax.set_title("(b) how much is the pick's own", fontsize=8.5, loc="left", color=DARK)
    ax.annotate("87 % against SAH,\n4 % against bvh-index", xy=(86.7, 4.0), xytext=(18, 10.5), fontsize=6.8, color=SLATE,
                arrowprops=dict(arrowstyle="->", color=SLATE))
    ax.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "root_timed.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def cost():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.0))
    ax = axs[0]
    tri = [t[2] for t in T]
    ax.scatter(tri, [t[9] for t in T], s=22, color=GREY, label="all usable joined trees", zorder=3)
    ax.scatter(tri, [max(t[8], 0.005) for t in T], s=22, color=ORANGE, label="the trees the views picked", zorder=3)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("triangles"); ax.set_ylabel("MB of prebuilt trees (log)")
    ax.set_title("(a) memory the pick needs", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.6, frameon=False, loc="upper left"); ax.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    ax.scatter(tri, [t[10] for t in T], s=22, color=RUST, zorder=3)
    ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlabel("triangles")
    ax.set_ylabel("rays to pay back one joined tree (log)")
    ax.set_title("(b) break-even rays of building the picked tree", fontsize=8.5, loc="left", color=DARK)
    ax.axhline(64 * 64, color=SLATE, lw=1, ls="--"); ax.text(200, 64 * 64 * 1.3, "64 x 64 rays, the test's views", fontsize=6.6, color=SLATE)
    ax.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "root_cost.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); counted(); timed(); cost()
    print("written", sorted(os.listdir(OUT)))
