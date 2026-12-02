"""Figures of the paper "A blended occlusion field for self-hiding statues" (winner 183, confirmed by 190).

Every number is copied from the record (read only):
  winning_ideas/_output/183_curved_occlusion_statues/full/gate_summary.md
      per mesh: ratio worst seed, upper end; masks beside the field (skipped, wrong px); reported arms
  winning_ideas/_output/190_curved_statues_turbo_confirm/full/gate_summary.md
      Turbo worst-seed median and 95 % upper end
  winning_ideas/183_curved_occlusion_statues/README.md
      step 1 table (seed 1337): field skips median (lowest to highest view), break-even, sizes on disk and at run time
  winning_ideas/222_sine_field_small_file/GRADUATION.md
      model file 5448 bytes against 1879140
  winning_ideas/_output/183_curved_occlusion_statues/full/pictures/<mesh>_seed1337_timed_{whole,field,stored_mask}_v0.png
Writes doc/papers/183_occlusion_field/figures/*.png
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Circle, Polygon, FancyArrowPatch, Rectangle, Wedge
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
PICS = os.path.join(REPO, "winning_ideas", "_output", "183_curved_occlusion_statues", "full", "pictures")
os.makedirs(OUT, exist_ok=True)
ORANGE, LIGHT, RUST, SLATE, GREY, DARK = "#E8701A", "#F4A261", "#9A3412", "#475569", "#94A3B8", "#1F2937"
PALE, PEACH, GREEN, RED = "#F1F5F9", "#FFF4EA", "#15803D", "#DC2626"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

MESH = ["armadillo", "happy_buddha", "lucy_2m5", "thai_statue_2m5", "dragon_res1"]
NAME = ["Armadillo", "Happy Buddha", "Lucy (2.5 M)", "Thai Statue (2.5 M)", "Dragon"]
TRIS = [345944, 1087474, 2449662, 2479962, 871414]
SILENT = [0.800, 0.756, 0.834, 0.807, 0.799]
SILENT_HI = [0.817, 0.777, 0.852, 0.822, 0.819]
TURBO = [0.8645, 0.7821, 0.8599, 0.8318, 0.8223]
TURBO_HI = [0.8847, 0.8035, 0.8826, 0.8487, 0.8456]
F_SKIP = [31.286, 35.477, 26.466, 30.462, 31.144]
F_WRONG = [0.090, 0.097, 0.091, 0.138, 0.087]
M_SKIP = [55.804, 68.047, 74.422, 75.354, 65.742]
M_WRONG = [0.595, 1.217, 5.110, 3.844, 0.966]
W_SKIP = [52.446, 60.079, 56.861, 61.930, 59.816]
W_WRONG = [0.330, 0.171, 0.065, 0.144, 0.237]
R_MASK = [0.579, 0.457, 0.446, 0.425, 0.482]      # stored mask / whole, worst seed
R_WIDE = [0.631, 0.534, 0.589, 0.561, 0.553]      # widened mask / whole


def clean(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE)


def box(ax, x, y, w, h, text, fc=PALE, ec=GREY, fs=8, bold=False, tc=DARK, lw=1.2, ha="center"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=lw))
    tx = x + w / 2 if ha == "center" else x + 0.12
    ax.text(tx, y + h / 2, text, ha=ha, va="center", fontsize=fs, color=tc, fontweight="bold" if bold else "normal",
            linespacing=1.25)


def arrow(ax, a, b, c=SLATE, lw=1.4, style="-|>", rad=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=11, color=c, lw=lw, linestyle=ls,
                                 connectionstyle="arc3,rad=%g" % rad))


def camera(ax, x, y, ang, c=DARK, s=0.22):
    a = np.radians(ang)
    d = np.array([np.cos(a), np.sin(a)]); n = np.array([-d[1], d[0]])
    p = np.array([x, y])
    ax.add_patch(Polygon([p + d * s, p - d * s * 0.6 + n * s * 0.55, p - d * s * 0.6 - n * s * 0.55], fc=c, ec="none", zorder=5))


# ------------------------------------------------------------------ 1. overview
def overview():
    fig, ax = plt.subplots(figsize=(10.4, 4.5))
    ax.set_xlim(0, 20.8); ax.set_ylim(0, 9); ax.axis("off")
    for x in (6.9, 14.3):
        ax.plot([x, x], [0.3, 8.5], color="#E2E8F0", lw=1.5)
    # --- problem
    ax.text(3.4, 8.45, "The problem", ha="center", fontsize=13, fontweight="bold", color=DARK)
    ax.text(3.4, 7.85, "a statue hides much of itself", ha="center", fontsize=9, color=SLATE)
    rng = np.random.default_rng(3)
    cx, cy = 3.6, 4.6
    th = np.linspace(0, 2 * np.pi, 60)
    r = 1.75 + 0.22 * np.sin(5 * th) + 0.12 * np.sin(9 * th + 1)
    ax.add_patch(Polygon(np.c_[cx + r * np.cos(th) * 0.8, cy + r * np.sin(th)], fc="#EEF2F7", ec=GREY, lw=1.2))
    for _ in range(46):
        a = rng.uniform(0, 2 * np.pi); rr = rng.uniform(0.15, 1.45)
        px, py = cx + rr * np.cos(a) * 0.8, cy + rr * np.sin(a)
        hidden = np.cos(a - np.pi) < 0.25 and rng.uniform() < 0.75 or rng.uniform() < 0.12
        ax.add_patch(Rectangle((px - 0.11, py - 0.11), 0.22, 0.22, fc=GREY if hidden else ORANGE,
                               ec="white", lw=0.4, alpha=0.55 if hidden else 1))
    camera(ax, 0.75, 4.6, 0)
    ax.add_patch(Polygon([[0.95, 4.6], [2.3, 5.75], [2.3, 3.45]], fc="#E0F2FE", ec="none", alpha=0.8, zorder=0))
    ax.text(0.75, 3.95, "camera", ha="center", fontsize=7.5, color=SLATE)
    ax.add_patch(Rectangle((0.5, 1.72), 0.22, 0.22, fc=ORANGE, ec="white")); ax.text(0.85, 1.83, "unit of 64 triangles the camera sees", va="center", fontsize=7.5, color=DARK)
    ax.add_patch(Rectangle((0.5, 1.32), 0.22, 0.22, fc=GREY, ec="white", alpha=0.55)); ax.text(0.85, 1.43, "unit hidden by the statue itself", va="center", fontsize=7.5, color=DARK)
    box(ax, 0.35, 0.25, 6.2, 0.82, "The whole-mesh draw sends every unit.\nAbout a quarter to a third could be skipped.", fc="white", ec=GREY, fs=7)
    # --- the field
    ax.text(10.6, 8.45, "The blended field", ha="center", fontsize=13, fontweight="bold", color=DARK)
    ax.text(10.6, 8.05, "one weight set per anchor view,\nblended for the camera", ha="center", va="top", fontsize=8.5, color=SLATE)
    ox, oy = 9.0, 5.1
    ax.add_patch(Circle((ox, oy), 1.55, fc="none", ec="#CBD5E1", lw=1, ls="--"))
    ax.add_patch(Circle((ox, oy), 0.33, fc="#EEF2F7", ec=GREY)); ax.text(ox, oy, "mesh", ha="center", va="center", fontsize=6.5, color=SLATE)
    angs = np.linspace(0, 360, 14, endpoint=False) + 8
    near = [1, 2, 3]
    for i, a in enumerate(angs):
        px, py = ox + 1.55 * np.cos(np.radians(a)), oy + 1.55 * np.sin(np.radians(a))
        ax.add_patch(Circle((px, py), 0.11, fc=RUST if i in near else "#CBD5E1", ec="white", lw=0.6, zorder=4))
    ca = np.radians(angs[2] + 6)
    cxp, cyp = ox + 2.15 * np.cos(ca), oy + 2.15 * np.sin(ca)
    camera(ax, cxp, cyp, np.degrees(ca) + 180)
    for i in near:
        a = np.radians(angs[i])
        ax.plot([cxp, ox + 1.55 * np.cos(a)], [cyp, oy + 1.55 * np.sin(a)], color=RUST, lw=1, alpha=0.8)
    ax.text(ox + 0.1, oy - 2.0, "1,792 anchor views (dots);\nthe 3 nearest are blended", ha="center", fontsize=7.5, color=RUST)
    box(ax, 11.3, 5.85, 2.75, 0.95, "516 coefficients\n(2 KB, one uniform)", fc=PEACH, ec=LIGHT, fs=7.2)
    box(ax, 11.3, 4.35, 2.75, 0.95, "one GPU pass\nscores every unit", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 11.3, 2.85, 2.75, 0.95, "one indirect draw\nof the kept units", fc=PEACH, ec=ORANGE, fs=7.2)
    arrow(ax, (10.75, 6.3), (11.3, 6.3)); arrow(ax, (12.67, 5.85), (12.67, 5.3)); arrow(ax, (12.67, 4.35), (12.67, 3.8))
    box(ax, 7.2, 0.25, 6.85, 1.55, "No network runs in the frame.\nInside a 2-degree zone the last list is drawn\nagain; the field is scored only when\nthe camera leaves it.",
        fc="white", ec=GREY, fs=7.5)
    # --- result
    ax.text(17.55, 8.45, "What it gave", ha="center", fontsize=13, fontweight="bold", color=DARK)
    ax.text(17.55, 8.05, "5 statues, 108 held-out views,\n3 seeds, worst seed kept", ha="center", va="top", fontsize=8.5, color=SLATE)
    box(ax, 14.7, 5.75, 5.7, 1.6, "", fc=PEACH, ec=LIGHT)
    ax.text(17.55, 6.78, "17 to 24 % faster", ha="center", fontsize=15, fontweight="bold", color=RUST)
    ax.text(17.55, 6.12, "than the whole-mesh draw (Silent);\n14 to 22 % in Turbo, re-timed", ha="center", fontsize=8, color=DARK)
    box(ax, 14.7, 3.85, 5.7, 1.5, "", fc=PALE, ec="#CBD5E1")
    ax.text(17.55, 4.85, "26 to 35 % of triangles skipped", ha="center", fontsize=8.6, fontweight="bold", color=DARK)
    ax.text(17.55, 4.25, "wrongly hidden pixels 0.09 to 0.14 %", ha="center", fontsize=8, color=DARK)
    box(ax, 14.7, 0.25, 5.7, 3.2, "", fc="white", ec=RED, lw=1.3)
    ax.text(14.95, 3.05, "Limits, stated first", fontsize=9.5, fontweight="bold", color=RED)
    ax.text(14.95, 1.45, "- a stored mask widened to similar\n  wrong pixels is faster than the\n  field on all five statues\n- helps only where the mesh hides itself\n- Lucy and the Thai Statue ran as\n  2.5-million-triangle copies",
            fontsize=7.2, color=DARK, va="center", linespacing=1.35)
    fig.savefig(os.path.join(OUT, "field_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 2. one frame
def frame():
    fig, ax = plt.subplots(figsize=(10.4, 3.9))
    ax.set_xlim(0, 20.8); ax.set_ylim(0, 7.8); ax.axis("off")
    ax.text(0.2, 7.35, "One frame of the field", fontsize=13, fontweight="bold", color=DARK)
    ax.text(7.0, 7.35, "what runs where, and what crosses from the CPU to the GPU", fontsize=9, color=SLATE, va="baseline")
    ax.plot([0.2, 20.6], [6.95, 6.95], color="#E2E8F0", lw=1.5)
    ax.add_patch(FancyBboxPatch((0.2, 3.55), 20.4, 3.0, boxstyle="round,pad=0.02,rounding_size=0.1", fc="#F8FAFC", ec="#CBD5E1"))
    ax.add_patch(FancyBboxPatch((0.2, 0.25), 20.4, 2.85, boxstyle="round,pad=0.02,rounding_size=0.1", fc=PEACH, ec=LIGHT))
    ax.text(0.5, 6.15, "CPU (host)", fontsize=9.5, fontweight="bold", color=SLATE)
    ax.text(0.5, 2.7, "GPU", fontsize=9.5, fontweight="bold", color=RUST)
    ax.text(2.6, 6.15, "its time is the decide time, counted in the frame", fontsize=7.5, color=SLATE)
    ax.text(3.45, 2.7, "inside the timer query; nothing is read back", fontsize=7.5, color=SLATE)
    camera(ax, 0.9, 4.75, 0)
    box(ax, 1.5, 4.2, 3.2, 1.1, "zone test:\nstill within 2 degrees?", fc="white", ec=SLATE, fs=7.3)
    box(ax, 6.2, 4.2, 3.3, 1.1, "find the 3 nearest\nanchors, blend weights", fc="white", ec=SLATE, fs=7.3)
    box(ax, 10.6, 4.2, 3.6, 1.1, "516 coefficients\n(256 sin, 256 cos; AVX2)", fc="white", ec=SLATE, fs=7.3)
    arrow(ax, (1.1, 4.75), (1.5, 4.75)); arrow(ax, (4.7, 4.75), (6.2, 4.75)); arrow(ax, (9.5, 4.75), (10.6, 4.75))
    ax.text(5.45, 4.95, "left", ha="center", fontsize=7.5, color=SLATE)
    box(ax, 10.6, 0.85, 3.6, 1.35, "scoring pass:\none vertex per unit,\nrasterizer off", fc="white", ec=ORANGE, fs=7.3)
    box(ax, 15.6, 0.85, 4.5, 1.35, "one multi-draw indirect:\none command per unit,\ncount 0 = skipped", fc="white", ec=ORANGE, fs=7.3)
    box(ax, 5.0, 0.85, 4.2, 1.35, "per-unit table of\ncos / sin features (FP16),\nbuilt once", fc="white", ec=LIGHT, fs=7.3)
    arrow(ax, (12.4, 4.2), (12.4, 2.2), c=RUST)
    ax.text(12.6, 3.3, "2 KB, one uniform array;\nno buffer upload", fontsize=7.5, color=RUST, va="center")
    arrow(ax, (9.2, 1.52), (10.6, 1.52), c=RUST); arrow(ax, (14.2, 1.52), (15.6, 1.52), c=RUST)
    ax.plot([3.1, 3.1, 17.85], [4.2, 0.52, 0.52], color=GREY, lw=1.4, ls="--")
    arrow(ax, (17.85, 0.52), (17.85, 0.85), c=GREY)
    ax.text(3.3, 3.75, "inside the zone:", fontsize=7.5, color=SLATE)
    ax.text(5.0, 0.6, "the last command list is drawn again, nothing is scored", fontsize=7.2, color=SLATE)
    fig.savefig(os.path.join(OUT, "field_frame.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 3. results
def results():
    fig, ax = plt.subplots(figsize=(6.6, 3.1))
    x = np.arange(5); w = 0.36
    for i, (lab, med, hi, c) in enumerate([("Silent power mode (the record, winner 183)", SILENT, SILENT_HI, ORANGE),
                                           ("Turbo power mode (re-timed, idea 190)", TURBO, TURBO_HI, SLATE)]):
        xs = x + (i - 0.5) * w
        v = [100 * (1 - m) for m in med]
        ax.bar(xs, v, w * 0.92, color=c, label=lab, zorder=2)
        for xx, vv, h in zip(xs, v, hi):
            ax.text(xx, vv + 0.7, "%.1f" % vv, ha="center", fontsize=6.8, color=DARK)
            l = 100 * (1 - h)
            ax.plot([xx - w * 0.4, xx + w * 0.4], [l, l], color=DARK, lw=1.2, zorder=3)
    ax.plot([], [], color=DARK, lw=1.2, label="least gain the 95 % interval allows")
    ax.set_xticks(x, ["%s\n%s tri." % (n, format(t, ",")) for n, t in zip(NAME, TRIS)], fontsize=7)
    ax.set_ylabel("% faster than the whole-mesh draw")
    ax.set_ylim(0, 32); ax.yaxis.grid(True, color="#E2E8F0", zorder=0); ax.set_axisbelow(True)
    ax.legend(fontsize=6.8, frameon=False, loc="upper right")
    clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "field_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 4. field against the stored masks
def masks():
    fig, axs = plt.subplots(1, 3, figsize=(10.4, 3.0))
    x = np.arange(5); w = 0.27
    short = ["Armadillo", "Buddha", "Lucy", "Thai", "Dragon"]
    arms = [("field (gated)", ORANGE, F_SKIP, F_WRONG, SILENT),
            ("stored mask, widened", RUST, W_SKIP, W_WRONG, R_WIDE),
            ("stored mask, plain", GREY, M_SKIP, M_WRONG, R_MASK)]
    for k, (ttl, yl, idx, fmt) in enumerate([("(a) triangles not drawn", "% of the mesh", 2, "%.0f"),
                                             ("(b) wrongly hidden pixels", "% of pixels (log scale)", 3, None),
                                             ("(c) frame time against the whole mesh", "ratio (below 1 is faster)", 4, "%.2f")]):
        ax = axs[k]
        for i, arm in enumerate(arms):
            xs = x + (i - 1) * w
            ax.bar(xs, arm[idx], w * 0.92, color=arm[1], label=arm[0], zorder=2)
            if fmt:
                for xx, vv in zip(xs, arm[idx]):
                    ax.text(xx, vv + (1.2 if idx == 2 else 0.012), fmt % vv, ha="center", fontsize=5.2, color=DARK)
        ax.set_xticks(x, short, fontsize=7); ax.set_ylabel(yl, fontsize=7.5)
        ax.set_title(ttl, fontsize=8.5, loc="left", color=DARK)
        if idx == 3:
            ax.set_yscale("log"); ax.set_ylim(0.04, 9)
        if idx == 4:
            ax.axhline(1, color=SLATE, lw=1, ls="--"); ax.set_ylim(0, 1.12); ax.text(4.45, 1.02, "whole mesh = 1", ha="right", fontsize=6.5, color=SLATE)
        if idx == 2:
            ax.set_ylim(0, 88)
        clean(ax)
    axs[0].legend(fontsize=6.3, frameon=False, loc="upper left", ncol=1)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "field_vs_masks.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 5. real frames
def renders():
    rows = [("whole", "whole mesh"), ("field", "field"), ("stored_mask", "plain stored mask")]
    fig, axs = plt.subplots(3, 5, figsize=(8.6, 5.4))
    boxes = {}
    for j, m in enumerate(MESH):
        im = np.asarray(Image.open(os.path.join(PICS, "%s_seed1337_timed_whole_v0.png" % m)).convert("L"))
        ys, xs = np.where(im > 8)
        c = (ys.min() + ys.max()) // 2, (xs.min() + xs.max()) // 2
        h = int(max(ys.max() - ys.min(), xs.max() - xs.min()) * 0.56) + 6
        boxes[m] = (max(c[1] - h, 0), max(c[0] - h, 0), min(c[1] + h, im.shape[1]), min(c[0] + h, im.shape[0]))
    for i, (arm, lab) in enumerate(rows):
        for j, m in enumerate(MESH):
            ax = axs[i, j]
            im = Image.open(os.path.join(PICS, "%s_seed1337_timed_%s_v0.png" % (m, arm))).convert("RGB").crop(boxes[m])
            ax.imshow(im); ax.set_xticks([]); ax.set_yticks([])
            for s in ax.spines.values():
                s.set_color(ORANGE if arm == "field" else GREY); s.set_linewidth(1.6 if arm == "field" else 0.8)
            if i == 0:
                ax.set_title(NAME[j], fontsize=8, color=DARK)
            if j == 0:
                ax.set_ylabel(lab, fontsize=8, color=DARK)
    fig.tight_layout(pad=0.4)
    fig.savefig(os.path.join(OUT, "field_renders.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


# ------------------------------------------------------------------ 6. per-view spread, size and storage
def spread():
    fig, axs = plt.subplots(1, 3, figsize=(10.4, 3.0), gridspec_kw={"width_ratios": [1.25, 0.9, 1.1]})
    ax = axs[0]
    names = ["Armadillo", "Buddha", "Lucy 2.5 M", "Thai 2.5 M", "Dragon"]
    med = [30.9, 35.1, 25.7, 27.4, 30.5]; lo = [14.8, 16.4, 9.6, 9.3, 11.0]; hi = [49.2, 80.0, 73.8, 66.1, 53.5]
    be = [4.3, 1.4, 0.6, 0.6, 1.7]
    y = np.arange(5)[::-1]
    for yy, l, m, h, b in zip(y, lo, med, hi, be):
        ax.plot([l, h], [yy, yy], color=LIGHT, lw=5, solid_capstyle="round", zorder=1)
        ax.scatter([m], [yy], s=34, color=RUST, zorder=3)
        ax.plot([b, b], [yy - 0.3, yy + 0.3], color=RED, lw=1.6, zorder=2)
        ax.text(m, yy + 0.27, "%.1f" % m, ha="center", fontsize=6.5, color=DARK)
    ax.set_yticks(y, names, fontsize=7.5); ax.set_xlabel("triangles the field skips, % (108 held-out views)", fontsize=7.5)
    ax.set_xlim(0, 85); ax.set_title("(a) per view: median, lowest to highest", fontsize=8.5, loc="left", color=DARK)
    ax.plot([], [], color=RED, lw=1.6, label="break-even share"); ax.legend(fontsize=6.5, frameon=False, loc="lower right")
    clean(ax)
    ax = axs[1]
    ax.plot([1.018, 2.480, 10.0], [28.6, 27.4, 25.4], "-o", color=RUST, ms=5, label="Thai Statue")
    ax.plot([0.997, 2.450], [26.5, 25.7], "-s", color=SLATE, ms=5, label="Lucy")
    for xx, yy in ((1.018, 28.6), (2.480, 27.4), (10.0, 25.4)):
        ax.text(xx, yy + 1.0, "%.1f" % yy, ha="center", fontsize=6.5, color=DARK)
    ax.set_xscale("log"); ax.set_xticks([1, 2.5, 10], ["1", "2.5", "10"]); ax.set_ylim(0, 40)
    ax.set_xlabel("million triangles", fontsize=7.5); ax.set_ylabel("skipped, % (median view)", fontsize=7.5)
    ax.set_title("(b) the same statue at three sizes", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.5, frameon=False, loc="lower left"); clean(ax)
    ax = axs[2]
    nm = ["Armadillo", "Buddha", "Thai 2.5 M", "Lucy 2.5 M"]
    table = [5.5, 17.4, 39.7, 39.2]; mask = [1.2, 3.8, 8.7, 8.6]
    x = np.arange(4); w = 0.26
    ax.bar(x - w, [1.9] * 4, w * 0.92, color=ORANGE, label="field: model file (1.9 MB)")
    ax.bar(x, table, w * 0.92, color=LIGHT, label="field: per-unit table at run time")
    ax.bar(x + w, mask, w * 0.92, color=GREY, label="stored mask file")
    for xx, a, b in zip(x, table, mask):
        ax.text(xx, a * 1.12, "%.1f" % a, ha="center", fontsize=6, color=DARK)
        ax.text(xx + w, b * 1.12, "%.1f" % b, ha="center", fontsize=6, color=DARK)
    ax.axhline(5448 / 1e6, color=RUST, lw=1.2, ls="--")
    ax.text(3.45, 0.03, "dashed: the sine field of\nidea 222, 5,448 bytes", ha="right", fontsize=6.3, color=RUST, bbox=dict(fc="white", ec="none", pad=1.5))
    ax.set_yscale("log"); ax.set_ylim(0.003, 400); ax.set_xticks(x, nm, fontsize=7); ax.set_ylabel("MB (log scale)", fontsize=7.5)
    ax.set_title("(c) what is stored", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6, frameon=False, loc="upper left"); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "field_spread_size.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); frame(); results(); masks(); renders(); spread()
    print("written to", OUT, sorted(os.listdir(OUT)))
