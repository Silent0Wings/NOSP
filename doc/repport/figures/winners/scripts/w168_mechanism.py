"""Mechanism schematic for winner 168 (scene stored tables). Schematic, not to scale.

Left: top view of a scene with one camera, its view cone, and copies of one mesh.
Copies outside the cone are culled by per-object frustum culling (grey dashed).
Each kept copy has its own group pattern and is looked up in its own table.
Right: one copy's stored table: distance band x direction cell, with the looked-up row.

Record facts used (no measured numbers are drawn):
  winning_ideas/168_scene_stored_tables/README.md: 96 cube cells of the view direction,
      3 distance bands, 288 keys per table (also gate_summary.md, table card)
  playground/_output/168_scene_stored_tables/... and winning_ideas/_output/168_scene_stored_tables/
      full/06_summary/gate_summary.md: rows beyond the last band (8 R) use the outer band
Writes doc/repport/figures/winners/w168_mechanism.png (300 dpi, Agg).
"""
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w168_mechanism.png"

ORANGE, LIGHT_OR, GREY, LGREY, DARK, SKY = "#E8701A", "#FDE2C8", "#94A3B8", "#E2E8F0", "#1F2937", "#38BDF8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.8})

fig = plt.figure(figsize=(7.0, 3.6))
ax = fig.add_axes([0.0, 0.02, 0.56, 0.90])
bx = fig.add_axes([0.60, 0.10, 0.40, 0.80])

# ---------------------------------------------------------------- (a) scene, top view
ax.set_xlim(-1.0, 10.6)
ax.set_ylim(-2.7, 7.1)
ax.set_aspect("equal")
ax.axis("off")
ax.set_title("(a) the scene, seen from above", fontsize=8, loc="left", color=DARK)

HALF = math.radians(22)
CAM = (0.0, 2.4)
L = 10.0
ax.add_patch(Polygon([CAM, (L, CAM[1] + L * math.tan(HALF)), (L, CAM[1] - L * math.tan(HALF))],
                     closed=True, fc=SKY, ec=SKY, alpha=0.16, lw=0.8, zorder=1))
ax.plot([CAM[0], L], [CAM[1] + L * math.tan(HALF)] * 2, color=SKY, lw=0.6, alpha=0.8, zorder=1)
ax.plot([CAM[0], L], [CAM[1] - L * math.tan(HALF)] * 2, color=SKY, lw=0.6, alpha=0.8, zorder=1)
ax.add_patch(Polygon([(-0.35, CAM[1] - 0.25), (0.35, CAM[1]), (-0.35, CAM[1] + 0.25)],
                     closed=True, fc=DARK, ec=DARK, zorder=5))
ax.text(-0.5, CAM[1] - 0.6, "camera", ha="left", va="top", fontsize=7.2, color=DARK)
ax.text(9.1, -1.95, "view cone", ha="right", va="top", fontsize=7.2, color="#0C7CA8")

# group pattern (2 rows x 3 groups) of one copy; True = drawn (kept), False = hidden for this copy
SQ, GAP = 0.44, 0.07


def copy_shape(cx, cy, pattern, culled=False):
    w = 3 * SQ + 2 * GAP
    h = 2 * SQ + GAP
    x0, y0 = cx - w / 2, cy - h / 2
    if culled:
        ax.add_patch(FancyBboxPatch((x0 - 0.08, y0 - 0.08), w + 0.16, h + 0.16,
                                    boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc="none", ec=GREY, lw=0.8, ls=(0, (3, 2)), zorder=2))
        return
    for k, kept in enumerate(pattern):
        r, c = divmod(k, 3)
        gx = x0 + c * (SQ + GAP)
        gy = y0 + (1 - r) * (SQ + GAP)
        if kept:
            ax.add_patch(Rectangle((gx, gy), SQ, SQ, fc=ORANGE, ec=DARK, lw=0.4, zorder=3))
        else:
            ax.add_patch(Rectangle((gx, gy), SQ, SQ, fc="#CBD5E1", ec=GREY, lw=0.4, zorder=3))


KEPT = [
    ((3.2, 3.3), [1, 1, 0, 0, 1, 0]),
    ((6.0, 1.6), [0, 1, 1, 1, 0, 0]),
    ((8.2, 4.6), [1, 0, 1, 0, 1, 1]),
    ((8.6, 0.2), [0, 0, 1, 1, 1, 0]),
]
CULLED = [(3.7, 6.2), (5.0, -1.5)]
for (x, y), pat in KEPT:
    copy_shape(x, y, pat)
for (x, y) in CULLED:
    copy_shape(x, y, [0] * 6, culled=True)
    ax.text(x, y - 0.75, "culled", ha="center", va="center", fontsize=6.8, color="#64748B")

# direction and distance of one copy (dashed line to the camera)
ax.plot([3.2, CAM[0]], [3.3, CAM[1]], color=DARK, lw=0.6, ls=(0, (2, 2)), zorder=4)
ax.text(1.35, 4.6, "its own direction\nand distance", ha="center", va="center", fontsize=6.8, color=DARK,
        linespacing=1.1)
ax.text(5.7, 4.5, "its own table row", ha="center", va="bottom", fontsize=6.8, color="#9A3412")
ax.annotate("", xy=(4.95, 3.9), xytext=(5.7, 4.3),
            arrowprops=dict(arrowstyle="->", color="#9A3412", lw=0.7))
ax.text(0.0, -2.6, "schematic, not to scale", ha="left", va="center", fontsize=6.8, color="#64748B",
        style="italic")

# ---------------------------------------------------------------- (b) one copy's table
bx.set_xlim(-0.2, 9.4)
bx.set_ylim(-3.0, 4.9)
bx.axis("off")
bx.set_title("(b) one copy's stored table", fontsize=8, loc="left", color=DARK)

BANDS = ["near", "middle", "far"]
COLS = 8
CW, CH = 0.9, 1.0
top_y = 3.0
for r, name in enumerate(BANDS):
    yy = top_y - r * (CH + 0.12)
    bx.text(-0.15, yy + CH / 2, name, ha="right", va="center", fontsize=6.8, color=DARK)
    for c in range(COLS):
        xx = c * (CW + 0.08)
        hit = (r == 1 and c == 4)
        bx.add_patch(Rectangle((xx, yy), CW, CH, fc=LIGHT_OR if hit else "#F8FAFC",
                               ec=ORANGE if hit else GREY, lw=1.4 if hit else 0.5, zorder=2))
bx.text(3.6, 3.0 + CH + 0.45, "direction cells (8 of 96 drawn)", ha="center", va="bottom",
        fontsize=6.8, color=DARK)

# the camera's cell (middle band, column 4) and its arrow to the row
hit_x = 4 * (CW + 0.08) + CW / 2
hit_y = top_y - 1 * (CH + 0.12)
bx.scatter([hit_x], [hit_y + CH * 0.5], s=18, color=DARK, zorder=5)
bx.text(hit_x + 0.2, 0.35, "camera now: this cell", ha="left", va="center",
        fontsize=6.8, color=DARK)
bx.annotate("", xy=(hit_x, -0.62), xytext=(hit_x, hit_y - 0.02),
            arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.1, mutation_scale=8))

# the looked-up row: groups to draw (orange) and skipped (grey)
ROW = [1, 0, 1, 1, 0, 1]
bx.text(-0.15, -1.25, "row", ha="right", va="center", fontsize=6.8, color=DARK)
for k, kept in enumerate(ROW):
    xx = k * 1.1
    bx.add_patch(Rectangle((xx, -2.0), 0.9, 0.7,
                           fc=ORANGE if kept else "#CBD5E1", ec=DARK if kept else GREY, lw=0.5, zorder=2))
bx.text(3.3, -2.75, "orange: drawn   grey: skipped", ha="center", va="center", fontsize=6.8, color=DARK)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
