"""Mechanism picture for winner 145 (schematic, not to scale).

Left: the mesh cut into groups (3 x 3 shown of many), the camera in one direction cell at the far
distance band, and the groups its bucket keeps (orange) and hides (grey). Right: the table, one row per
bucket, with the camera's row outlined. The masks are illustrative; no measured number is drawn.

Record facts used (only as text, no measured number on the picture):
  playground/132_bucket_answer_table/README.md: 288 buckets = direction cell x distance band; empty
    buckets take the nearest filled bucket; the table stores any-view-keeps group masks.
  winning_ideas/145_table_vs_live_occlusion/README.md: lookup about 55 ns; one multi-draw per frame.
  Distance bands 0, 1, 2 (near to far): playground/132_bucket_answer_table/README.md (band mapping).

Writes doc/repport/figures/winners/w145_geometry.png (300 dpi, white, bbox tight).
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, Wedge, Polygon, Circle, Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
import math  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w145_geometry.png"))

ORANGE = "#E8701A"
LIGHT_ORANGE = "#FDE2C8"
GREY = "#94A3B8"
LIGHT_GREY = "#E2E8F0"
SKY = "#38BDF8"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

# 3 x 3 groups, row 0 at the top. 1 = kept by the camera's bucket (drawn), 0 = hidden (greyed).
CAM_MASK = [[1, 1, 1],
            [0, 1, 1],
            [0, 0, 1]]
OTHER_ROWS = {
    "bucket A": [[1, 0, 0], [1, 1, 0], [0, 0, 0]],
    "bucket B": [[0, 0, 1], [0, 1, 1], [1, 1, 1]],
    "bucket D": [[1, 1, 0], [1, 0, 0], [1, 0, 0]],
}

fig = plt.figure(figsize=(7.0, 3.9))
ax = fig.add_axes([0.0, 0.16, 0.50, 0.76])
ax2 = fig.add_axes([0.53, 0.16, 0.46, 0.76])

# ---------------- left: the scene as the method sees it
ax.set_xlim(-9.6, 9.6)
ax.set_ylim(-9.0, 9.8)
ax.set_aspect("equal")
ax.axis("off")

# distance bands (rings): band 0 near, band 1 middle, band 2 far
for r, lab in ((4.6, None), (6.2, None), (8.2, None)):
    ax.add_patch(Circle((0, 0), r, fill=False, ec=GREY, lw=0.7, ls="--", zorder=1))
ax.text(0, -4.45, "band 0", fontsize=6.5, color=SLATE, ha="center", va="top")
ax.text(0, -6.05, "band 1", fontsize=6.5, color=SLATE, ha="center", va="top")
ax.text(0, -8.05, "band 2 (far)", fontsize=6.5, color=SLATE, ha="center", va="top")

# direction cells: radial lines; the camera's cell is shaded
for ang in range(0, 360, 45):
    a = math.radians(ang)
    ax.plot([0, 8.2 * math.cos(a)], [0, 8.2 * math.sin(a)], color=GREY, lw=0.5, ls=":", zorder=1)
ax.add_patch(Wedge((0, 0), 8.2, 45, 90, fc=SKY, alpha=0.12, ec="none", zorder=0))
ax.text(6.9, 6.9, "camera's\ndirection cell", fontsize=6.5, color=SLATE, ha="left", va="center")

# mesh: 3 x 3 groups of size 2 (schematic)
g = 2.0
for i in range(3):
    for j in range(3):
        x0 = -3.0 + j * g
        y0 = 3.0 - (i + 1) * g
        kept = CAM_MASK[i][j] == 1
        fc = LIGHT_ORANGE if kept else LIGHT_GREY
        ec = ORANGE if kept else GREY
        ax.add_patch(Rectangle((x0 + 0.05, y0 + 0.05), g - 0.1, g - 0.1, fc=fc, ec=ec, lw=0.9, zorder=3,
                               hatch=None if kept else "///"))
ax.text(-3.0, 3.35, "mesh: groups (9 of many)", fontsize=6.8, color=DARK, ha="left", va="bottom")

# camera in band 2, direction cell 45 to 90 degrees, looking at the mesh
cam_ang = math.radians(60)
cx, cy = 7.8 * math.cos(cam_ang), 7.8 * math.sin(cam_ang)
dx, dy = -cx, -cy
norm = math.hypot(dx, dy)
dx, dy = dx / norm, dy / norm
L = 6.2
half = math.radians(11)
p1 = (cx + L * (dx * math.cos(half) - dy * math.sin(half)), cy + L * (dx * math.sin(half) + dy * math.cos(half)))
p2 = (cx + L * (dx * math.cos(-half) - dy * math.sin(-half)), cy + L * (dx * math.sin(-half) + dy * math.cos(-half)))
ax.add_patch(Polygon([(cx, cy), p1, p2], closed=True, fc=SKY, alpha=0.22, ec=SKY, lw=0.6, zorder=2))
ax.plot(cx, cy, marker="^", ms=7, color=DARK, mec="white", mew=0.5, zorder=6)
ax.text(cx + 0.35, cy + 0.35, "camera", fontsize=6.8, color=DARK, ha="left", va="bottom")

# bucket label next to the camera
ax.text(4.9, 2.2, "this bucket:\nits table row", fontsize=6.8, color=ORANGE, ha="left", va="top",
        fontweight="bold", bbox=dict(fc="white", ec="none", pad=1.0), zorder=7)
ax.text(-9.4, -8.9, "schematic, not to scale", fontsize=7, color=SLATE, ha="left", va="bottom", style="italic")
ax.set_title("(a) the scene as the method sees it", fontsize=8, loc="left", color=DARK, pad=2)

# ---------------- right: the table, one row per bucket
ax2.set_xlim(-4.2, 6.6)
ax2.set_ylim(-3.4, 5.6)
ax2.axis("off")
ax2.set_title("(b) the table: one row per bucket", fontsize=8, loc="left", color=DARK, pad=2)

rows = [("bucket A", OTHER_ROWS["bucket A"]),
        ("bucket B", OTHER_ROWS["bucket B"]),
        ("bucket C (camera)", CAM_MASK),
        ("bucket D", OTHER_ROWS["bucket D"])]
cell = 0.36
gap = 0.12
row_h = 1.0
x_start = 0.0
y_top = 4.0
for r, (name, mask) in enumerate(rows):
    y = y_top - r * row_h
    is_cam = "camera" in name
    ax2.text(-0.3, y, name, fontsize=7, color=ORANGE if is_cam else DARK, ha="right", va="center",
             fontweight="bold" if is_cam else "normal")
    flat = [mask[i][j] for i in range(3) for j in range(3)]
    for k, v in enumerate(flat):
        xk = x_start + k * (cell + gap)
        ax2.add_patch(Rectangle((xk, y - cell / 2), cell, cell, fc=LIGHT_ORANGE if v else LIGHT_GREY,
                                ec=ORANGE if v else GREY, lw=0.8, zorder=3))
    if is_cam:
        ax2.add_patch(Rectangle((-4.1, y - 0.5), 10.2, 1.0, fill=False, ec=ORANGE, lw=1.4, zorder=5))

ax2.text(-0.3, y_top - 3 * row_h - 0.9, "...  288 buckets in all", fontsize=6.8, color=SLATE, ha="right",
         va="center")
ax2.text(4 * (cell + gap) - gap / 2, y_top + 0.85, "9 of the mesh's groups, same order as (a)",
         fontsize=6.6, color=SLATE, ha="center", va="bottom")

# the chain at run time, as words in the right panel
ax2.text(-4.0, -1.55, "camera -> its bucket -> one row (lookup about 55 ns)\n"
                      "-> orange groups in one multi-draw; grey groups are not sent.",
         fontsize=6.8, color=DARK, ha="left", va="top", linespacing=1.4)
ax2.text(-4.0, -2.9, "Holes (visible groups the table removes) are reported, not shown here.",
         fontsize=6.4, color=SLATE, ha="left", va="top", style="italic")

# shared legend
handles = [Patch(fc=LIGHT_ORANGE, ec=ORANGE, label="kept: drawn"),
           Patch(fc=LIGHT_GREY, ec=GREY, hatch="///", label="hidden: greyed, not sent"),
           Patch(fc=SKY, alpha=0.4, ec=SKY, label="camera's view cone"),
           Line2D([], [], color=GREY, lw=0.8, ls="--", label="distance band edge")]
fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=6.8, frameon=False,
           bbox_to_anchor=(0.5, -0.02), handlelength=1.6, columnspacing=1.2)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
