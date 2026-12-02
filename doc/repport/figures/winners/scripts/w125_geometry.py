"""Mechanism schematic for idea 125 (occlusion live cache rebuilt). SCHEMATIC, NOT TO SCALE.

No measured number is drawn. The picture shows the rule the record describes:
  winning_ideas/125_occlusion_live_cache_rebuilt/GRADUATION.md and README.md
  (a hit: camera inside a stored ball, saved draw list reused; a miss: camera outside every ball,
  one network call, keep mask over mesh cells, one multi-draw list; mesh stays on the GPU).
Cells that the mask drops are drawn grey; the pattern of kept cells is illustrative only.
Output: w125_geometry.png in winners/.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch, Polygon, Rectangle

OUT = Path(__file__).resolve().parents[1] / "w125_geometry.png"

ORANGE, LIGHT, GREY, DARK, SKY, RED = "#E8701A", "#F4A261", "#94A3B8", "#1F2937", "#38BDF8", "#DC2626"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

NX, NY = 6, 4  # mesh drawn as a 6 x 4 block of cells (simple shape, not the real mesh)
BALLS = [((1.6, 2.6), 1.2), ((4.6, 1.0), 1.0)]  # stored camera positions with their zones
KEPT = {(x, y) for x in range(NX) for y in range(NY) if (x + 2 * y) % 3 != 0}


def cone(ax, x, y, heading, half=24, length=2.1):
    a = np.radians([heading - half, heading + half])
    pts = [(x, y)] + [(x + length * np.cos(t), y + length * np.sin(t)) for t in a]
    ax.add_patch(Polygon(pts, closed=True, facecolor=SKY, alpha=0.30, edgecolor=SKY, lw=0.8, zorder=2))


KEPT_NEW = {(x, y) for x in range(NX) for y in range(NY) if (2 * x + y) % 3 != 1}  # the rewritten mask after a miss (illustrative)


def panel(ax, title, cam, heading, inside, note):
    kept = KEPT if inside else KEPT_NEW
    for ix in range(NX):
        for iy in range(NY):
            on = (ix, iy) in kept
            ax.add_patch(Rectangle((ix, iy), 1, 1, facecolor=LIGHT if on else "#E2E8F0",
                                   edgecolor="white", lw=1.0, alpha=0.85 if on else 1.0, zorder=1))
    for (cx, cy), r in BALLS:
        ax.add_patch(Circle((cx, cy), r, facecolor=ORANGE, alpha=0.12, edgecolor=ORANGE, lw=1.1,
                            ls=(0, (3, 2)), zorder=1.5))
        ax.plot(cx, cy, "o", color=DARK, ms=3.5, zorder=4)
    cone(ax, cam[0], cam[1], heading)
    colour = DARK if inside else RED
    ax.plot(cam[0], cam[1], "o", color=colour, ms=6, zorder=5)
    ax.annotate("", xy=(cam[0] + 0.55 * np.cos(np.radians(heading)), cam[1] + 0.55 * np.sin(np.radians(heading))),
                xytext=cam[:2], arrowprops=dict(arrowstyle="-|>", color=colour, lw=1.2), zorder=6)
    ax.set_title(title, fontsize=8, loc="left", color=DARK)
    ax.set_xlim(-0.4, 6.5)
    ax.set_ylim(-0.4, 4.5)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.text(0.0, -0.3, note, fontsize=7.2, color=DARK, va="top")


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.7))
panel(a, "(a) hit: camera inside a stored ball", (1.9, 2.2), 40, True,
      "saved draw list reused (same kept\ncells); one multi-draw")
panel(b, "(b) miss: camera outside every ball", (3.0, 3.9), 300, False,
      "network runs once; a new keep mask\nreplaces the old one; list rewritten")
b.text(4.35, 3.95, "network\n(once)", fontsize=7, color=RED, ha="left", va="center",
       bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=RED, lw=0.8), zorder=7)

handles = [
    Patch(facecolor=LIGHT, edgecolor="white", label="kept cell (in the draw list)"),
    Patch(facecolor="#E2E8F0", edgecolor="white", label="dropped cell (hidden, greyed)"),
    Patch(facecolor=ORANGE, alpha=0.2, edgecolor=ORANGE, ls=(0, (3, 2)), label="stored zone (ball)"),
    Line2D([], [], marker="o", ls="none", color=DARK, ms=4, label="stored camera position"),
    Patch(facecolor=SKY, alpha=0.4, edgecolor=SKY, label="view cone"),
    Line2D([], [], marker="o", ls="none", color=RED, ms=5, label="camera on a miss"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7.2,
           bbox_to_anchor=(0.5, 0.03), handletextpad=0.4, columnspacing=1.2)
fig.text(0.99, 0.01, "schematic, not to scale", ha="right", va="bottom", fontsize=7.5,
         color=DARK, style="italic")
fig.tight_layout(rect=(0, 0.2, 1, 1), w_pad=2.0)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
