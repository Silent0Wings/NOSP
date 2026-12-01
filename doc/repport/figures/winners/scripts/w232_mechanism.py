"""Mechanism schematic for winner 232 (exact cell frustum test and a per-view stop level).

Top-down schematic, not to scale: a camera with its view cone (sky colour), splats as dots,
3D cells drawn as boxes (top-down squares). Cells whose box lies outside the view cone are
greyed and skipped; cells inside the cone are kept. The stop level is shown for the view.
Red is reserved for wrongly hidden parts. The record reports zero holes, so nothing is red.

No measured number is drawn here. The layout is a drawing, not data.
Mechanism text the picture follows: winner 232 section (doc/repport/ideas_book/winners/
232_splat_frustum_cells_view_stop.tex, "Mechanism" and "How it works"), which cites
playground/232_splat_frustum_cells_view_stop/README.md and
playground/_output/232_splat_frustum_cells_view_stop/full/reports/summary.md.

The keep/skip test is an exact box-against-cone test: a cell is kept when any part of its box
lies inside the cone. Here the test is done by corner points and by sampling the two cone
edges, which is exact for this layout.

Writes doc/repport/figures/winners/w232_mechanism.png (relative to this script's location).
"""
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "w232_mechanism.png"

ORANGE = "#E8701A"
LIGHT = "#FDE2C8"
GREY = "#94A3B8"
GREY_FILL = "#E2E8F0"
SKY = "#38BDF8"
SKY_FILL = "#BAE6FD"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

HALF_ANGLE = math.radians(26.0)
REACH = 10.5
CELL = 1.6
COLS = range(-4, 4)      # x from -6.4 to 6.4
ROWS = range(2, 7)       # y from 3.2 to 12.0 (cone reach)
N_DOTS = 7


def in_cone(px, py):
    if py <= 0:
        return False
    ang = math.atan2(px, py)
    return abs(ang) <= HALF_ANGLE and math.hypot(px, py) <= REACH


def ray_hits_box(x0, y0, x1, y1, bx, by, size):
    """Sample an edge of the cone (camera to REACH) and test whether it enters the cell box."""
    for t in np.linspace(0.0, 1.0, 400):
        x = x0 + t * (x1 - x0)
        y = y0 + t * (y1 - y0)
        if bx <= x <= bx + size and by <= y <= by + size:
            return True
    return False


def box_in_cone(bx, by, size):
    corners = [(bx, by), (bx + size, by), (bx, by + size), (bx + size, by + size)]
    if any(in_cone(px, py) for px, py in corners):
        return True
    for side in (-1, 1):
        ex = REACH * math.sin(side * HALF_ANGLE)
        ey = REACH * math.cos(HALF_ANGLE)
        if ray_hits_box(0.0, 0.0, ex, ey, bx, by, size):
            return True
    return False


rng = np.random.default_rng(7)

fig, ax = plt.subplots(figsize=(7.0, 3.6))

# Camera view cone (sky colour)
cone = Polygon([(0, 0),
                (REACH * math.sin(-HALF_ANGLE), REACH * math.cos(HALF_ANGLE)),
                (REACH * math.sin(HALF_ANGLE), REACH * math.cos(HALF_ANGLE))],
               closed=True, fc=SKY, alpha=0.13, ec=SKY, lw=1.0, zorder=2.5)
ax.add_patch(cone)

kept = 0
skipped = 0
for c in COLS:
    for r in ROWS:
        bx = c * CELL + 0.1
        by = r * CELL * 0.8 + 1.3
        size = CELL * 0.92
        inside = box_in_cone(bx, by, size)
        if inside:
            kept += 1
            ax.add_patch(Rectangle((bx, by), size, size, fc=LIGHT, ec=ORANGE, lw=0.9, zorder=2,
                                   alpha=0.85))
            color = DARK
        else:
            skipped += 1
            ax.add_patch(Rectangle((bx, by), size, size, fc=GREY_FILL, ec=GREY, lw=0.7,
                                   ls=(0, (3, 2)), zorder=1, alpha=0.85))
            color = GREY
        pts = rng.uniform(0.15, 0.85, size=(N_DOTS, 2)) * size
        ax.scatter(bx + pts[:, 0], by + pts[:, 1], s=5, color=color, zorder=3, linewidths=0)

# Camera
ax.plot(0, 0, marker="^", ms=8, color=DARK, mec=DARK, zorder=5)
ax.text(-0.45, -0.55, "camera", ha="right", va="center", fontsize=7.5, color=DARK)

# Stop level label for the view
ax.annotate("one stop level for this view:\nfrom the cache, or the tree on a miss",
            xy=(0.25, 1.6), xytext=(1.6, -0.45), fontsize=7.2, color=DARK,
            arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=0.9, mutation_scale=8),
            ha="left", va="center", zorder=6)
ax.text(-6.4, 12.1, "schematic, not to scale", ha="left", va="center",
        fontsize=7.2, color=SLATE, style="italic")

ax.set_xlim(-6.6, 6.6)
ax.set_ylim(-1.2, 12.6)
ax.set_aspect("equal")
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_visible(False)

handles = [
    Rectangle((0, 0), 1, 1, fc=SKY_FILL, ec=SKY, alpha=0.8, label="camera view cone"),
    Rectangle((0, 0), 1, 1, fc=LIGHT, ec=ORANGE, label="cell inside the view: kept"),
    Rectangle((0, 0), 1, 1, fc=GREY_FILL, ec=GREY, ls=(0, (3, 2)), label="cell outside: skipped"),
    Line2D([], [], marker="o", ls="none", color=DARK, ms=3.5, label="splat"),
]
ax.legend(handles=handles, fontsize=7, frameon=False, loc="center left",
          bbox_to_anchor=(1.0, 0.5), handlelength=1.6)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "kept", kept, "skipped", skipped)
