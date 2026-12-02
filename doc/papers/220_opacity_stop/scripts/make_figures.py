"""Figures of the paper "Stopping a splat pixel at 97 percent opacity" (winner 220).

Numbers copied from the record (read only):
  playground/_output/220_opacity_stop_real_scenes/full/reports/summary.md
      arms tables per scene (time ratio, 95 % range, saving, worst view dB, views at 35 dB); time by part
  playground/_output/220_opacity_stop_real_scenes/full/0?_quality_<scene>/<scene>/quality.csv
      per-view PSNR and blend operations of every arm (read when the script runs)
  playground/_output/220_opacity_stop_real_scenes/full/0?_quality_<scene>/<scene>/screenshots/*_full_arm_difference.png
      full | arm | difference strips written by the run (difference brightened here for display, stated in the caption)
Writes doc/papers/220_opacity_stop/figures/*.png
"""
import csv
import glob
import math
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Circle, Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
RUN = os.path.join(REPO, "playground", "_output", "220_opacity_stop_real_scenes", "full")
os.makedirs(OUT, exist_ok=True)

SCENES = ["bonsai", "truck", "garden", "stump"]
QDIR = {"bonsai": "03_quality_bonsai", "truck": "04_quality_truck", "garden": "05_quality_garden", "stump": "06_quality_stump"}
LEVELS = [0.01, 0.02, 0.03, 0.05, 0.10]
ARM = {0.01: "stop_t01", 0.02: "stop_t02", 0.03: "stop_t03", 0.05: "stop_t05", 0.10: "stop_t10"}
# summary.md, arms tables: saving %, worst view dB, views at 35 dB (of 96)
SAVE = {"bonsai": [18.92, 22.93, 25.46, 29.56, 35.56], "truck": [24.91, 29.46, 32.25, 36.09, 41.06],
        "garden": [22.82, 27.21, 30.40, 33.52, 38.89], "stump": [20.94, 25.55, 28.61, 32.25, 37.90]}
WORST = {"bonsai": [50.18, 43.40, 39.51, 34.74, 28.39], "truck": [47.19, 40.77, 37.00, 32.28, 25.89],
         "garden": [49.39, 43.17, 39.51, 34.88, 28.56], "stump": [54.38, 47.77, 43.93, 39.08, 32.50]}
AT35 = {"bonsai": [96, 96, 96, 93, 3], "truck": [96, 96, 96, 26, 0], "garden": [96, 96, 96, 93, 0], "stump": [96, 96, 96, 96, 27]}
MED = [0.7454, 0.6775, 0.6960, 0.7139]
HI = [0.7486, 0.6898, 0.7061, 0.7220]
LO = [0.7317, 0.6707, 0.6916, 0.7001]
# time by part, ms per frame = frame ms x share (summary.md)
PARTS = {  # scene: (full ms, [frustum, projection, sort, blend] %), (stop_t03 ms, [...])
    "bonsai": ((680.48, [2.75, 3.52, 2.55, 91.17]), (502.62, [3.73, 4.77, 3.47, 88.04])),
    "truck": ((718.45, [3.19, 2.44, 3.47, 90.90]), (487.52, [4.71, 3.60, 5.10, 86.59])),
    "garden": ((1379.77, [4.46, 4.10, 2.94, 88.50]), (955.92, [6.41, 5.91, 4.22, 83.46])),
    "stump": ((939.90, [5.77, 3.67, 2.76, 87.80]), (670.27, [8.11, 5.16, 3.88, 82.85])),
}
SC_COL = {"bonsai": ORANGE, "truck": SLATE, "garden": GREEN, "stump": RUST}


def quality(scene):
    rows = list(csv.DictReader(open(os.path.join(RUN, QDIR[scene], scene, "quality.csv"), encoding="utf-8")))
    full = {r["view_id"]: float(r["blend_ops"]) for r in rows if r["arm"] == "full"}
    out = {}
    for lv, arm in ARM.items():
        ps, ops = [], []
        for r in rows:
            if r["arm"] == arm:
                ps.append(float(r["psnr_vs_full"]))
                ops.append(100 * (1 - float(r["blend_ops"]) / full[r["view_id"]]))
        out[lv] = (np.array(ps), np.array(ops))
    return out


def overview():
    fig, ax = three_panels(titles=("The problem", "The opacity stop", "What it gave"),
                           subs=("a splat pixel blends every splat\nbehind it, front to back",
                                 "stop a pixel once it is\n97 % opaque",
                                 "4 real scenes, 32 timed and\n96 judged fresh views each"))
    # problem: a ray through stacked splats, opacity rising
    ax.add_patch(Rectangle((0.5, 3.3), 0.35, 2.6, fc=DARK, ec="none")); ax.text(0.67, 2.95, "pixel", ha="center", fontsize=7.5, color=SLATE)
    ax.plot([0.85, 6.3], [4.6, 4.6], color=SLATE, lw=1, ls="--")
    T = 1.0
    for k, x in enumerate(np.linspace(1.4, 6.0, 9)):
        a = [0.45, 0.5, 0.55, 0.6, 0.5, 0.4, 0.5, 0.5, 0.5][k]
        ax.add_patch(Circle((x, 4.6), 0.26, fc=ORANGE if T > 0.03 else GREY, ec="white", alpha=0.25 + 0.6 * a))
        T *= (1 - a)
    ax.text(3.6, 5.35, "each splat adds its colour and\ntakes away some of the light left", ha="center", fontsize=7.5, color=DARK)
    ax.text(5.15, 3.75, "after a few splats\nalmost nothing is left", ha="center", fontsize=7.2, color=SLATE)
    box(ax, 0.35, 0.25, 6.2, 0.95, "On this CPU renderer the blend is 88 to 91 % of\nthe frame: 0.7 to 1.4 s per 512 x 512 picture.", fc="white", ec=GREY, fs=7)
    # idea: light left over the splats, with the stop line
    xs = np.arange(0, 12); Tl = [1.0]
    for a in [0.45, 0.5, 0.55, 0.6, 0.5, 0.4, 0.5, 0.5, 0.5, 0.5, 0.5]:
        Tl.append(Tl[-1] * (1 - a))
    x0, y0, w, h = 7.6, 3.0, 4.6, 3.6
    ax.plot([x0, x0], [y0, y0 + h], color=GREY, lw=1); ax.plot([x0, x0 + w], [y0, y0], color=GREY, lw=1)
    px = x0 + xs / 11 * w; py = y0 + np.array(Tl) * h
    ax.step(px, py, where="post", color=ORANGE, lw=2)
    ax.plot([x0, x0 + w], [y0 + 0.03 * h * 4, y0 + 0.03 * h * 4], color=RED, lw=1.2, ls="--")
    ax.text(x0 + w, y0 + 0.03 * h * 4 + 0.12, "stop at 0.03 (drawn x4)", ha="right", fontsize=7, color=RED)
    ax.text(x0 - 0.15, y0 + h, "light\nleft", ha="right", va="top", fontsize=7, color=SLATE)
    ax.text(x0 + w / 2, y0 - 0.35, "splats along the pixel, front to back", ha="center", fontsize=7, color=SLATE)
    box(ax, 12.55, 5.55, 1.6, 1.0, "full sort:\nstop at\n0.0001", fc=PALE, ec=GREY, fs=6.6)
    box(ax, 12.55, 4.05, 1.6, 1.15, "this paper:\nstop at\n0.03", fc=PEACH, ec=ORANGE, fs=6.6)
    box(ax, 7.2, 0.25, 6.85, 1.55, "A known knob of splat renderers, not a new method:\nwhat is new is a measured, gated setting on real\nscenes. No network, no training.", fc="white", ec=GREY, fs=7.5)
    result_panel(ax, "25 to 32 % faster", "than the full sort, every scene",
                 "worst judged view 37.00 dB", "384 of 384 views at 35 dB or more",
                 ["- CPU reference renderer, one thread;",
                  "  no GPU renderer measured",
                  "- one level for all scenes, not tuned",
                  "- at 0.05 and 0.10 quality drops",
                  "  under 35 dB on some views"])
    fig.savefig(os.path.join(OUT, "stop_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.3), gridspec_kw={"width_ratios": [1, 1.35]})
    ax = axs[0]
    x = np.arange(4)
    v = [100 * (1 - m) for m in MED]
    ax.bar(x, v, 0.55, color=ORANGE, zorder=2, label="median per-view saving")
    for xx, vv, h in zip(x, v, HI):
        ax.text(xx, vv + 0.6, "%.2f" % vv, ha="center", fontsize=7, color=DARK)
        l = 100 * (1 - h)
        ax.plot([xx - 0.25, xx + 0.25], [l, l], color=DARK, lw=1.3, zorder=3)
    ax.plot([], [], color=DARK, lw=1.3, label="least saving the 95 % range allows")
    ax.set_xticks(x, SCENES); ax.set_ylabel("% faster than the full sort"); ax.set_ylim(0, 40)
    ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True)
    ax.set_title("(a) the gated level, stop at 0.03", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.8, frameon=False, loc="upper left"); clean(ax)
    ax = axs[1]
    for s in SCENES:
        ax.plot(SAVE[s], WORST[s], "-o", color=SC_COL[s], ms=4.5, lw=1.4, label=s)
        i = LEVELS.index(0.03)
        ax.scatter([SAVE[s][i]], [WORST[s][i]], s=110, facecolor="none", edgecolor=DARK, lw=1.3, zorder=4)
    for lv, xx, yy in ((0.01, 18.3, 55), (0.03, 25.8, 46.5), (0.10, 35.0, 24.0)):
        ax.text(xx, yy, "stop %.2f" % lv, fontsize=6.8, color=SLATE)
    ax.axhline(35, color=RED, lw=1.1, ls="--"); ax.text(42, 35.6, "35 dB, the gate's floor", ha="right", fontsize=6.8, color=RED)
    ax.set_xlabel("% faster than the full sort (median per view)"); ax.set_ylabel("worst of 96 judged views, PSNR dB")
    ax.set_xlim(17, 43); ax.set_ylim(22, 57)
    ax.set_title("(b) five stop levels: speed against the worst view (circle: gated)", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.8, frameon=False, loc="upper right"); ax.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "stop_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def perview():
    fig, axs = plt.subplots(1, 4, figsize=(10.4, 3.0), sharey=True)
    for ax, s in zip(axs, SCENES):
        q = quality(s)
        for i, lv in enumerate(LEVELS):
            ps, ops = q[lv]
            jit = np.random.default_rng(i).uniform(-0.18, 0.18, len(ps))
            c = ORANGE if lv == 0.03 else (GREY if lv < 0.03 else SLATE)
            ax.scatter(np.full(len(ps), i) + jit, ps, s=5, color=c, alpha=0.7, lw=0)
        ax.axhline(35, color=RED, lw=1, ls="--")
        ax.set_xticks(range(5), ["0.01", "0.02", "0.03", "0.05", "0.10"], fontsize=6.8)
        ax.set_title(s, fontsize=8.5, color=DARK); ax.set_ylim(20, 80)
        ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
        ax.set_xlabel("stop level", fontsize=7.5)
    axs[0].set_ylabel("PSNR of each judged view, dB")
    axs[0].text(4.4, 36, "35 dB", fontsize=6.8, color=RED, ha="right")
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "stop_perview.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def parts():
    fig, ax = plt.subplots(figsize=(7.4, 3.0))
    names = ["frustum", "projection and emit", "sort", "blend"]
    cols = ["#CBD5E1", GREY, SLATE, ORANGE]
    y = 0
    ticks, labs = [], []
    for s in SCENES:
        for k, (ms, sh) in enumerate(PARTS[s]):
            left = 0
            for j, p in enumerate(sh):
                w = ms * p / 100
                ax.barh(y, w, 0.75, left=left, color=cols[j] if k == 0 or j < 3 else RUST, zorder=2)
                left += w
            ax.text(left + 15, y, "%.0f ms" % ms, va="center", fontsize=6.8, color=DARK)
            ticks.append(y); labs.append("%s, %s" % (s, "full sort" if k == 0 else "stop 0.03"))
            y -= 1
        y -= 0.6
    from matplotlib.patches import Patch
    h = [Patch(color=c, label=n) for c, n in zip(cols, names)] + [Patch(color=RUST, label="blend, stop 0.03")]
    ax.set_yticks(ticks, labs, fontsize=7); ax.set_xlabel("ms per frame (median), CPU, one thread")
    ax.set_xlim(0, 1550); ax.xaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True)
    ax.legend(handles=h, fontsize=6.6, frameon=False, loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=5); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "stop_parts.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def frames():
    """Worst judged view of each scene at the gated level 0.03, and at 0.10 for contrast: full | stop | difference."""
    cols = [("stop_t03", "worst_psnr"), ("stop_t10", "worst_psnr")]
    fig, axs = plt.subplots(4, 5, figsize=(10.0, 8.3), gridspec_kw={"width_ratios": [1, 1, 1, 1, 1]})
    for i, s in enumerate(SCENES):
        sd = os.path.join(RUN, QDIR[s], s, "screenshots")
        strips = [Image.open(glob.glob(os.path.join(sd, "%s_%s_%s_view*_full_arm_difference.png" % (s, a, w)))[0]).convert("RGB") for a, w in cols]
        def panel(im, k):
            return im.crop((k * 516, 0, k * 516 + 512, 512))
        def bright(im):
            a = np.asarray(im).astype(np.float32) * 4
            return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        pics = [panel(strips[0], 0), panel(strips[0], 1), bright(panel(strips[0], 2)), panel(strips[1], 1), bright(panel(strips[1], 2))]
        for j, im in enumerate(pics):
            ax = axs[i, j]; ax.imshow(im); ax.set_xticks([]); ax.set_yticks([])
            for sp in ax.spines.values():
                sp.set_color(ORANGE if j in (1, 2) else (RED if j in (3, 4) else GREY)); sp.set_linewidth(1.4 if j else 0.8)
            if j == 0:
                ax.set_ylabel(s, fontsize=9, color=DARK)
    db03 = [39.51, 37.00, 39.51, 43.93]
    tops = ["full sort", "stop 0.03", "difference x4", "stop 0.10", "difference x4"]
    for j, t in enumerate(tops):
        axs[0, j].set_title(t, fontsize=8.5, color=DARK)
    for i, s in enumerate(SCENES):
        axs[i, 1].text(8, 500, "%.2f dB" % db03[i], color="white", fontsize=7, va="bottom", bbox=dict(fc=DARK, ec="none", pad=1.5, alpha=0.8))
        axs[i, 3].text(8, 500, "%.2f dB" % WORST[s][4], color="white", fontsize=7, va="bottom", bbox=dict(fc=RED, ec="none", pad=1.5, alpha=0.8))
    fig.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT, "stop_frames.png"), dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); perview(); parts(); frames()
    print("written", sorted(os.listdir(OUT)))
