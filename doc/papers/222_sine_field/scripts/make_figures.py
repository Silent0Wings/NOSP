"""Figures of the paper "A 5 KB sine network in place of a 1.9 MB occlusion atlas" (winner 222).

Numbers copied from the record (read only):
  winning_ideas/_output/222_sine_field_small_file/full/07_gate/summary.md
      section 1 (gate, worst seed), section 3 (skipped, wrong px), section 4 (time by part, seed 1337)
  winning_ideas/222_sine_field_small_file/README.md (Question: idea 218 failed on skipped triangles)
  winning_ideas/_output/222_sine_field_small_file/full/06_shots/shots/<statue>_seed1337_{whole,sine}_v?.png
Writes doc/papers/222_sine_field/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Rectangle, Circle  # noqa: E402
from PIL import Image  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
SHOTS = os.path.join(REPO, "winning_ideas", "_output", "222_sine_field_small_file", "full", "06_shots", "shots")
os.makedirs(OUT, exist_ok=True)

MESH = ["armadillo", "happy_buddha", "lucy_2m5", "thai_statue_2m5", "dragon_res1"]
NAME = ["Armadillo", "Happy Buddha", "Lucy (2.5 M)", "Thai Statue (2.5 M)", "Dragon"]
SF = [1.0091, 0.9894, 0.9577, 0.9745, 0.9980]
SFU = [1.0220, 0.9994, 0.9732, 0.9866, 1.0121]
SW = [0.8620, 0.7708, 0.8161, 0.8086, 0.8096]
SWU = [0.8772, 0.7862, 0.8300, 0.8214, 0.8302]
# seed 1337: skipped % atlas, sine; wrong px median atlas, sine (%)
SKA = [31.4, 35.5, 25.2, 28.7, 30.2]
SKS = [29.1, 32.9, 26.5, 26.5, 28.5]
DIFF_ALL = [[-2.35, -3.35, -3.28], [-2.56, -0.92, -2.34], [1.29, 1.37, 1.93], [-2.17, 0.40, -0.60], [-1.70, -2.11, -1.74]]
# time by part, seed 1337: frame microseconds of whole, field, sine
FR = [(46.1, 38.8, 39.2), (134.1, 103.7, 103.4), (319.9, 276.6, 260.5), (315.0, 261.3, 256.3), (107.2, 86.3, 87.2)]


def overview():
    fig, ax = three_panels(titles=("The problem", "A small sine network", "What it gave"),
                           subs=("the occlusion atlas works, but its\nmodel file is 1.9 MB per mesh",
                                 "2 layers of 32 sine units answer\nthe same question from the camera",
                                 "5 statues, fresh views, 3 seeds,\nworst seed kept"))
    # problem: a big file of many weight sets
    for i in range(6):
        for j in range(5):
            ax.add_patch(Rectangle((0.8 + i * 0.85, 3.0 + j * 0.75), 0.7, 0.6, fc=LIGHT, ec=ORANGE, lw=0.6, alpha=0.85))
    ax.text(3.35, 6.95, "one weight set per anchor view (1,792)", ha="center", fontsize=7.3, color=RUST)
    box(ax, 0.35, 0.25, 6.2, 1.6, "Winner 183's atlas skips hidden parts of a\nstatue, 17 to 24 % faster than the whole\ndraw, but ships 1,879,140 bytes per mesh.", fc="white", ec=GREY, fs=7.2)
    # idea: tiny network
    xs = [7.9, 9.4, 10.9, 12.4]
    for k, x in enumerate(xs):
        n = [5, 6, 6, 1][k]
        for i in range(n):
            y = 4.7 + (i - (n - 1) / 2) * 0.55
            ax.add_patch(Circle((x, y), 0.15, fc=ORANGE if k in (1, 2) else PALE, ec=SLATE if k in (0, 3) else RUST, lw=0.8, zorder=3))
            if k < 3:
                n2 = [5, 6, 6, 1][k + 1]
                for i2 in range(n2):
                    ax.plot([x, xs[k + 1]], [y, 4.7 + (i2 - (n2 - 1) / 2) * 0.55], color=GREY, lw=0.3, zorder=1)
    ax.text(7.9, 3.0, "camera and\ncell", ha="center", fontsize=7, color=SLATE, va="top")
    ax.text(10.15, 2.75, "sin(.) layers\n2 x 32", ha="center", fontsize=7, color=RUST, va="top")
    ax.text(12.4, 3.0, "draw or\nskip", ha="center", fontsize=7, color=SLATE, va="top")
    box(ax, 7.2, 0.25, 6.85, 1.3, "Scored on the GPU inside the timed frame.\nNothing is trained here: the networks\nare those of an earlier run (idea 218).", fc="white", ec=GREY, fs=7.3)
    result_panel(ax, "345 times smaller", "5,448 bytes against 1,879,140",
                 "as fast as the atlas on 4 of 5", "14 to 23 % faster than the whole draw",
                 ["- the gate was set after an earlier run",
                  "  failed on triangles skipped",
                  "- skips up to 3.4 points fewer triangles",
                  "- armadillo: slower than the atlas",
                  "- in winner 183's run a stored mask",
                  "  was faster than the atlas"])
    fig.savefig(os.path.join(OUT, "sine_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 3, figsize=(10.4, 3.2), gridspec_kw={"width_ratios": [1.2, 1.2, 0.8]})
    x = np.arange(5)
    ax = axs[0]
    for i, (m, u) in enumerate(zip(SF, SFU)):
        c = ORANGE if u <= 1.015 else RED
        ax.plot([i, i], [m, u], color=c, lw=1.6); ax.scatter([i], [m], s=34, color=c, zorder=3)
        ax.text(i + 0.12, m, "%.4f" % m, fontsize=6.4, color=DARK, va="center")
    ax.axhline(1.0, color=SLATE, lw=1, ls="--"); ax.axhline(1.015, color=RED, lw=1, ls=":")
    ax.text(4.45, 1.0165, "limit 1.015", ha="right", fontsize=6.5, color=RED)
    ax.set_xticks(x, ["Armadillo", "Buddha", "Lucy", "Thai", "Dragon"], fontsize=7); ax.set_ylim(0.94, 1.03)
    ax.set_ylabel("frame time, sine / atlas")
    ax.set_title("(a) against the atlas (worst seed, to upper end)", fontsize=8.3, loc="left", color=DARK); clean(ax)
    ax = axs[1]
    v = [100 * (1 - m) for m in SW]
    ax.bar(x, v, 0.55, color=ORANGE, zorder=2)
    for i, (vv, u) in enumerate(zip(v, SWU)):
        ax.text(i, vv + 0.5, "%.1f" % vv, ha="center", fontsize=6.8, color=DARK)
        ax.plot([i - 0.25, i + 0.25], [100 * (1 - u)] * 2, color=DARK, lw=1.3, zorder=3)
    ax.set_xticks(x, ["Armadillo", "Buddha", "Lucy", "Thai", "Dragon"], fontsize=7); ax.set_ylim(0, 28)
    ax.set_ylabel("% faster than the whole draw")
    ax.set_title("(b) against the whole draw", fontsize=8.3, loc="left", color=DARK)
    ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[2]
    ax.bar([0, 1], [1879140, 5448], 0.55, color=[GREY, ORANGE], zorder=2)
    ax.set_yscale("log"); ax.set_ylim(1e3, 1e7)
    ax.set_xticks([0, 1], ["atlas\n(winner 183)", "sine\n(2 x 32)"], fontsize=7)
    for i, b in enumerate([1879140, 5448]):
        ax.text(i, b * 1.35, format(b, ","), ha="center", fontsize=6.8, color=DARK)
    ax.set_ylabel("model file, bytes (log)")
    ax.set_title("(c) file size", fontsize=8.3, loc="left", color=DARK); ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "sine_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def skipped():
    fig, ax = plt.subplots(figsize=(7.0, 2.8))
    for i, d in enumerate(DIFF_ALL):
        ax.scatter([i] * 3, d, s=30, color=[ORANGE if v < 0 else GREEN for v in d], zorder=3)
    ax.axhline(0, color=SLATE, lw=1, ls="--")
    ax.set_xticks(range(5), NAME, fontsize=7.5)
    ax.set_ylabel("triangles skipped, sine minus atlas\n(points, one dot per seed)", fontsize=7.5)
    ax.text(4.4, 0.25, "the sine skips more", ha="right", fontsize=6.8, color=GREEN)
    ax.text(4.4, -0.45, "the sine skips fewer", ha="right", fontsize=6.8, color=ORANGE)
    ax.set_ylim(-3.8, 2.4); ax.yaxis.grid(True, color=LINE); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "sine_skipped.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def renders():
    view = {m: "v0" for m in MESH}
    fig, axs = plt.subplots(3, 5, figsize=(8.6, 5.4))
    for j, m in enumerate(MESH):
        w = np.asarray(Image.open(os.path.join(SHOTS, "%s_seed1337_whole_%s.png" % (m, view[m]))).convert("RGB")).astype(np.int16)
        s = np.asarray(Image.open(os.path.join(SHOTS, "%s_seed1337_sine_%s.png" % (m, view[m]))).convert("RGB")).astype(np.int16)
        g = np.abs(w - s).max(axis=2)
        ys, xs = np.where(w.max(axis=2) > 8)
        cy, cx = (ys.min() + ys.max()) // 2, (xs.min() + xs.max()) // 2
        hh = min(int(max(ys.max() - ys.min(), xs.max() - xs.min()) * 0.56) + 6, w.shape[0] // 2)
        cy = min(max(cy, hh), w.shape[0] - hh); cx = min(max(cx, hh), w.shape[1] - hh)
        crop = (slice(cy - hh, cy + hh), slice(cx - hh, cx + hh))
        diff = np.zeros_like(w, dtype=np.uint8)
        diff[..., 0] = np.where(g > 24, 230, (w.max(axis=2) > 8) * 40).astype(np.uint8)
        diff[..., 1] = np.where(g > 24, 40, (w.max(axis=2) > 8) * 40).astype(np.uint8)
        diff[..., 2] = np.where(g > 24, 40, (w.max(axis=2) > 8) * 40).astype(np.uint8)
        share = 100.0 * (g > 24).sum() / max(1, (w.max(axis=2) > 8).sum())
        for i, im in enumerate([w.astype(np.uint8), s.astype(np.uint8), diff]):
            ax = axs[i, j]; ax.imshow(im[crop]); ax.set_xticks([]); ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_color(ORANGE if i == 1 else GREY); sp.set_linewidth(1.6 if i == 1 else 0.8)
        axs[2, j].text(0.03, 0.04, "%.2f %% of covered px" % share, transform=axs[2, j].transAxes, fontsize=6.2, color="white")
        axs[0, j].set_title(NAME[j], fontsize=8, color=DARK)
    for i, lab in enumerate(["whole mesh", "sine network", "difference (red)"]):
        axs[i, 0].set_ylabel(lab, fontsize=8, color=DARK)
    fig.tight_layout(pad=0.4)
    fig.savefig(os.path.join(OUT, "sine_renders.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); skipped(); renders()
    print("written", sorted(os.listdir(OUT)))
