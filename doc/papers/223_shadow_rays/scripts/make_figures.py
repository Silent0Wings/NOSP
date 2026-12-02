"""Figures of the paper "Skipping shadow rays with a learned surface" (winner 223; the size limit from idea 216).

Every number is copied from the record (read only):
  winning_ideas/_output/223_shadow_rays_small_statues/full/11_summary/summary.md
      gate table (largest median and upper end over 3 seeds); time by part (seed 1337); every arm against any_hit
      (seed 1337 rows used for the arms figure); wrong shadows
  playground/216_shadow_ray_surface_timed/README.md (card note)
      the two 2.5-million statues: lucy 0.9777 (1.0251), thai_statue 0.9784 (1.0364); scoring pass 440 and 453 us,
      10.7 and 15.8 % of the frame
  winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/<statue>/v?_on_range_{any_hit,surface,surface_diff}.png
Writes doc/papers/223_shadow_rays/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Circle, Rectangle, Polygon  # noqa: E402
from PIL import Image  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
SHOTS = os.path.join(REPO, "winning_ideas", "_output", "223_shadow_rays_small_statues", "full", "09_shots")
os.makedirs(OUT, exist_ok=True)

MESH = ["armadillo", "dragon_res1", "happy_buddha", "lucy_1m", "thai_statue_1m"]
NAME = ["Armadillo", "Dragon", "Happy Buddha", "Lucy (1 M)", "Thai Statue (1 M)"]
SHORT = ["Armadillo", "Dragon", "Buddha", "Lucy", "Thai"]
TRIS = [345944, 871414, 1087474, 996938, 1018158]
MED = [0.9480, 0.8704, 0.8731, 0.9339, 0.9695]
UP = [0.9645, 0.8921, 0.9145, 0.9548, 0.9873]
ANY = [1944.6, 2849.8, 3420.2, 3128.3, 2213.9]          # shadow dispatch of any_hit, microseconds per frame
S_HOST = [9.7, 10.2, 10.4, 10.4, 10.1]
S_SCORE = [55.3, 97.3, 127.0, 109.6, 112.6]
S_DISP = [1736.7, 2420.2, 2750.0, 2495.0, 1979.9]
# arms, seed 1337: time ratio to any_hit, lit points wrongly shadowed (% of lit)
ARMS = {
    "learned surface (gated)": ([0.9480, 0.8704, 0.8718, 0.9261, 0.9695], [0.25, 0.42, 0.23, 0.31, 0.08], ORANGE, "o"),
    "learned surface, lights not moving": ([0.9134, 0.8190, 0.8354, 0.8819, 0.8987], [0.25, 0.42, 0.23, 0.31, 0.08], LIGHT, "o"),
    "stored mask": ([0.7940, 0.6295, 0.5786, 0.6194, 0.6633], [2.92, 6.61, 8.84, 14.77, 9.84], GREY, "s"),
    "shadow map 4096": ([0.5254, 0.4070, 0.3679, 0.3786, 0.5146], [0.23, 0.32, 0.49, 0.25, 0.26], RUST, "^"),
    "shadow map 2048": ([0.2626, 0.2588, 0.2475, 0.2744, 0.3611], [0.69, 0.97, 1.09, 0.78, 0.91], SLATE, "^"),
    "shadow map 1024": ([0.1986, 0.2213, 0.2418, 0.2540, 0.3363], [2.08, 2.87, 2.68, 2.28, 2.51], "#CBD5E1", "^"),
}
BEST = [0.8575, 0.7139, 0.7081, 0.7402, 0.7474]          # exact per-cell mask built outside timing (ceiling)


def overview():
    fig, ax = three_panels(titles=("The problem", "The learned surface", "What it gave"),
                           subs=("every lit pixel asks every light:\nam I in shadow?",
                                 "seen from the light, which cells\nare hidden?",
                                 "5 statues up to 1.1 million triangles,\n3 seeds, worst seed kept"))
    # --- problem: a light, a blob, rays walking a tree
    ax.add_patch(Circle((1.0, 6.3), 0.2, fc="#FACC15", ec="#CA8A04")); ax.text(1.0, 6.75, "light", ha="center", fontsize=7.5, color=SLATE)
    th = np.linspace(0, 2 * np.pi, 60)
    r = 1.45 + 0.2 * np.sin(4 * th) + 0.1 * np.sin(7 * th + 1)
    ax.add_patch(Polygon(np.c_[4.0 + r * np.cos(th) * 0.85, 4.5 + r * np.sin(th)], fc="#EEF2F7", ec=GREY, lw=1.2))
    rng = np.random.default_rng(5)
    for k in range(11):
        a = np.radians(rng.uniform(95, 265)); rr = rng.uniform(1.0, 1.35)
        px, py = 4.0 + rr * np.cos(a) * 0.85, 4.5 + rr * np.sin(a)
        ax.plot([1.2, px], [6.25, py], color=LIGHT, lw=0.8, alpha=0.9, zorder=1)
        ax.add_patch(Circle((px, py), 0.06, fc=ORANGE, ec="none", zorder=3))
    for k in range(7):
        a = np.radians(rng.uniform(-70, 60)); rr = rng.uniform(0.9, 1.3)
        px, py = 4.0 + rr * np.cos(a) * 0.85, 4.5 + rr * np.sin(a)
        ax.plot([1.2, px], [6.25, py], color=GREY, lw=0.8, ls=":", zorder=1)
        ax.add_patch(Circle((px, py), 0.06, fc=SLATE, ec="none", zorder=3))
    ax.add_patch(Circle((0.6, 1.85), 0.07, fc=ORANGE, ec="none")); ax.text(0.85, 1.85, "lit point: its ray reaches the light", va="center", fontsize=7.5, color=DARK)
    ax.add_patch(Circle((0.6, 1.45), 0.07, fc=SLATE, ec="none")); ax.text(0.85, 1.45, "shadowed point: the statue is in the way", va="center", fontsize=7.5, color=DARK)
    box(ax, 0.35, 0.25, 6.2, 0.82, "Each shadow ray walks the triangle tree\nuntil its first hit: about 2 to 3.4 ms per frame.", fc="white", ec=GREY, fs=7)
    # --- the idea
    ax.add_patch(Circle((7.75, 6.3), 0.2, fc="#FACC15", ec="#CA8A04"))
    r2 = 1.2 + 0.16 * np.sin(4 * th) + 0.08 * np.sin(7 * th + 1)
    ax.add_patch(Polygon(np.c_[9.3 + r2 * np.cos(th) * 0.85, 4.9 + r2 * np.sin(th)], fc="#EEF2F7", ec=GREY, lw=1.2))
    for k in range(34):
        a = rng.uniform(0, 2 * np.pi); rr = rng.uniform(0.1, 1.0)
        px, py = 9.3 + rr * np.cos(a) * 0.85, 4.9 + rr * np.sin(a)
        hid = np.cos(a - np.radians(140)) < -0.15
        ax.add_patch(Rectangle((px - 0.09, py - 0.09), 0.18, 0.18, fc=SLATE if hid else ORANGE, ec="white", lw=0.4, alpha=0.6 if hid else 1))
    ax.text(9.3, 3.15, "cells of 64 triangles:\ngrey = hidden from the light", ha="center", fontsize=7.5, color=RUST)
    box(ax, 11.3, 5.85, 2.75, 0.95, "one scoring pass for\nthe frame's 3 lights", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 11.3, 4.35, 2.75, 0.95, "hidden cell: declared\nin shadow, no walk", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 11.3, 2.85, 2.75, 0.95, "other cells: the plain\nany-hit walk", fc=PALE, ec=GREY, fs=7.2)
    arrow(ax, (10.75, 6.3), (11.3, 6.3)); arrow(ax, (12.67, 5.85), (12.67, 5.3)); arrow(ax, (12.67, 4.35), (12.67, 3.8))
    box(ax, 7.2, 0.25, 6.85, 1.55, "The surface is the one trained for camera culling.\nNothing new is trained for shadows; the lights move\nevery frame, so it is scored again every frame.",
        fc="white", ec=GREY, fs=7.5)
    # --- result
    result_panel(ax, "3 to 13 % faster", "than plain any-hit shadow rays,\nper frame of 3 moving lights",
                 "0.1 to 0.5 % of lit points", "wrongly shadowed (reported only)",
                 ["- a 4096 shadow map is 47 to 63 %",
                  "  faster than shadow rays, same test",
                  "- no sure gain above 1.1 million triangles",
                  "- point lights 3 to 12 radii away,",
                  "  one statue, self-shadowing only"])
    fig.savefig(os.path.join(OUT, "shadow_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.1), gridspec_kw={"width_ratios": [1.5, 1]})
    ax = axs[0]
    x = np.arange(5)
    v = [100 * (1 - m) for m in MED]
    ax.bar(x, v, 0.55, color=ORANGE, zorder=2, label="median, worst of 3 seeds")
    for xx, vv, u in zip(x, v, UP):
        ax.text(xx, vv + 0.35, "%.1f" % vv, ha="center", fontsize=7, color=DARK)
        l = 100 * (1 - u)
        ax.plot([xx - 0.25, xx + 0.25], [l, l], color=DARK, lw=1.3, zorder=3)
    ax.plot([], [], color=DARK, lw=1.3, label="least gain the 95 % interval allows")
    ax.set_xticks(x, ["%s\n%s tri." % (n, format(t, ",")) for n, t in zip(NAME, TRIS)], fontsize=7)
    ax.set_ylabel("% faster than plain any-hit rays"); ax.set_ylim(0, 17)
    ax.yaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True)
    ax.set_title("(a) the gated result: statues up to 1.1 million triangles", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.8, frameon=False, loc="upper right"); clean(ax)
    ax = axs[1]
    pts = [("Lucy", 1.0, 0.9339, 0.9548, 2.45, 0.9777, 1.0251, RUST), ("Thai Statue", 1.02, 0.9695, 0.9873, 2.48, 0.9784, 1.0364, SLATE)]
    for name, s1, m1, u1, s2, m2, u2, c in pts:
        off = -0.03 if name == "Lucy" else 0.03
        ax.plot([s1 + off, s2 + off], [m1, m2], "-o", color=c, ms=5, label=name)
        for s, m, u in ((s1, m1, u1), (s2, m2, u2)):
            ax.plot([s + off, s + off], [m, u], color=c, lw=1.2)
            ax.plot([s + off - 0.04, s + off + 0.04], [u, u], color=c, lw=1.2)
    ax.axhline(1, color=RED, lw=1.1, ls="--"); ax.text(0.75, 1.004, "above the line: no gain", ha="left", fontsize=6.8, color=RED)
    ax.set_xticks([1.0, 2.47], ["1 million\n(this run)", "2.5 million\n(earlier run, failed)"], fontsize=7)
    ax.set_xlim(0.7, 2.8); ax.set_ylim(0.9, 1.06)
    ax.set_ylabel("frame time / plain rays, with upper end")
    ax.set_title("(b) the same two shapes at two sizes", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.8, frameon=False, loc="lower right"); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "shadow_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def parts():
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    y = np.arange(5)[::-1] * 1.0
    h = 0.34
    for yy, a, ho, sc, di in zip(y, ANY, S_HOST, S_SCORE, S_DISP):
        ax.barh(yy + h / 2 + 0.02, a, h, color=GREY, zorder=2)
        ax.text(a + 30, yy + h / 2 + 0.02, "%.0f" % a, va="center", fontsize=6.8, color=DARK)
        ax.barh(yy - h / 2 - 0.02, di, h, color=ORANGE, zorder=2)
        ax.barh(yy - h / 2 - 0.02, sc + ho, h, left=di, color=RUST, zorder=2)
        ax.text(di + sc + ho + 30, yy - h / 2 - 0.02, "%.0f  (scoring %.0f)" % (di + sc + ho, sc), va="center", fontsize=6.8, color=DARK)
    from matplotlib.patches import Patch
    handles = [Patch(color=GREY, label="plain any-hit rays: shadow dispatch"),
               Patch(color=ORANGE, label="learned surface: shadow dispatch"),
               Patch(color=RUST, label="learned surface: scoring pass and host step")]
    ax.set_yticks(y, NAME, fontsize=7.5); ax.set_xlabel("GPU microseconds per frame of 3 lights (seed 1337, median)")
    ax.set_xlim(0, 4300); ax.xaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True)
    ax.legend(handles=handles, fontsize=6.6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "shadow_parts.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def arms():
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for lab, (t, w, c, mk) in ARMS.items():
        ax.scatter(t, w, s=34, color=c, marker=mk, label=lab, zorder=3, edgecolor="white", linewidth=0.5)
    ax.scatter(BEST, [0.03] * 5, s=30, facecolor="none", edgecolor=GREEN, marker="D", label="exact mask, built outside timing (ceiling, 0 wrong)", zorder=3)
    ax.axvline(1, color=SLATE, lw=1, ls="--"); ax.text(0.995, 17, "plain rays = 1", ha="right", fontsize=6.8, color=SLATE)
    ax.set_yscale("log"); ax.set_ylim(0.025, 25); ax.set_xlim(0.1, 1.05)
    ax.set_xlabel("frame time against plain any-hit shadow rays (left is faster)")
    ax.set_ylabel("lit points wrongly shadowed, % (log)")
    ax.annotate("better", xy=(0.16, 0.045), xytext=(0.3, 0.09), fontsize=7.5, color=SLATE,
                arrowprops=dict(arrowstyle="->", color=SLATE))
    ax.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True)
    ax.legend(fontsize=6.4, frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1.0)); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "shadow_arms.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def renders():
    view = {"armadillo": "v2", "dragon_res1": "v2", "happy_buddha": "v2", "lucy_1m": "v1", "thai_statue_1m": "v0"}
    rows = [("any_hit", "plain shadow rays"), ("surface", "learned surface"), ("surface_diff", "difference")]
    fig, axs = plt.subplots(3, 5, figsize=(9.6, 4.6))
    crop = {}
    for m in MESH:
        im = np.asarray(Image.open(os.path.join(SHOTS, m, "%s_on_range_surface_diff.png" % view[m])).convert("L"))
        ys, xs = np.where(im > 12)
        cy, cx = (ys.min() + ys.max()) // 2, (xs.min() + xs.max()) // 2
        hh = int(max(ys.max() - ys.min(), xs.max() - xs.min()) * 0.54) + 6
        hh = min(hh, im.shape[0] // 2)                      # a square that fits the frame's height
        cy = im.shape[0] // 2 if hh == im.shape[0] // 2 else min(max(cy, hh), im.shape[0] - hh)
        cx = min(max(cx, hh), im.shape[1] - hh)
        crop[m] = (cx - hh, cy - hh, cx + hh, cy + hh)
    for i, (arm, lab) in enumerate(rows):
        for j, m in enumerate(MESH):
            ax = axs[i, j]
            ax.imshow(Image.open(os.path.join(SHOTS, m, "%s_on_range_%s.png" % (view[m], arm))).convert("RGB").crop(crop[m]))
            ax.set_xticks([]); ax.set_yticks([])
            for s in ax.spines.values():
                s.set_color(ORANGE if arm == "surface" else GREY); s.set_linewidth(1.6 if arm == "surface" else 0.8)
            if i == 0:
                ax.set_title(NAME[j], fontsize=8, color=DARK)
            if j == 0:
                ax.set_ylabel(lab, fontsize=8, color=DARK)
    fig.tight_layout(pad=0.4)
    fig.savefig(os.path.join(OUT, "shadow_renders.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); parts(); arms(); renders()
    print("written", sorted(os.listdir(OUT)))
