"""Mechanism picture for winner 162: which groups of a mesh a light pose keeps.

SCHEMATIC, NOT TO SCALE. No number in this picture is measured. The only figures used are
the design facts from the record:
- winning_ideas/162_shadow_caster_table_tuned_baseline/README.md: the tuned test is a light
  frustum test over the groups' boxes; the table lists the groups per light cell; the
  miss path tests every group.
- winning_ideas/_output/162_shadow_caster_table_tuned_baseline/full/10_summary/gate_summary.md:
  field of view 30 degrees (held-out light poses).
The group layout is invented for the drawing; it is not a real mesh.

Writes doc/repport/figures/winners/w162_mechanism_geometry.png (300 dpi, white).
"""
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Polygon, Rectangle  # noqa: E402

HERE = Path(__file__).resolve()
OUT = HERE.parents[1] / "w162_mechanism_geometry.png"

DARK = "#1F2937"
ORANGE = "#E8701A"
GREY = "#94A3B8"
SKY = "#38BDF8"
AMBER = "#F59E0B"
RED = "#DC2626"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

FOV_DEG = 30.0          # light field of view, from gate_summary.md
LIGHT = (-6.0, 0.0)     # light position in the schematic plan
CAM = (6.2, 0.0)        # camera position in the schematic plan

# groups as axis-aligned boxes (x0, y0, x1, y1), invented layout for the drawing
BOXES = [
    (-2.6, 2.4, -1.2, 3.4), (-0.9, 2.0, 0.4, 2.8), (0.8, 2.5, 2.3, 3.6), (2.6, 1.6, 3.8, 2.6),
    (-2.8, 0.6, -1.5, 1.5), (-1.2, 0.5, 0.2, 1.4), (0.5, 0.7, 1.6, 1.6), (2.0, 0.4, 3.0, 1.2),
    (-2.4, -1.0, -1.4, -0.1), (-1.0, -0.9, 0.4, -0.2), (0.8, -0.6, 1.9, 0.1), (2.5, -0.8, 3.6, -0.1),
    (-2.2, -2.8, -1.0, -2.0), (-0.6, -2.6, 0.9, -1.8), (1.3, -2.9, 2.8, -2.0), (3.2, -2.6, 4.2, -1.9),
    (-3.6, 3.8, -2.9, 4.4), (3.6, 3.2, 4.4, 3.9), (-4.2, -3.6, -3.4, -3.0), (4.4, -3.8, 5.2, -3.2),
]


def cone_polygon(origin, direction_deg, half_deg, length):
    a0 = math.radians(direction_deg - half_deg)
    a1 = math.radians(direction_deg + half_deg)
    ox, oy = origin
    return [(ox, oy),
            (ox + length * math.cos(a0), oy + length * math.sin(a0)),
            (ox + length * math.cos(a1), oy + length * math.sin(a1))]


def box_in_light_cone(box):
    """True when the box overlaps the light cone (tested on a fine grid of points over the box)."""
    x0, y0, x1, y1 = box
    pts = [(x0 + (x1 - x0) * i / 12, y0 + (y1 - y0) * j / 12) for i in range(13) for j in range(13)]
    half = math.radians(FOV_DEG / 2)
    for px, py in pts:
        dx, dy = px - LIGHT[0], py - LIGHT[1]
        if dx <= 0:
            continue
        if abs(math.atan2(dy, dx)) <= half:
            return True
    return False


fig, ax = plt.subplots(figsize=(7.0, 3.6))
fig.patch.set_facecolor("white")
ax.set_aspect("equal")
ax.set_xlim(-7.4, 7.8)
ax.set_ylim(-4.4, 5.8)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_visible(False)

# light cone (sky, solid) reaching past the mesh
light_cone = cone_polygon(LIGHT, 0.0, FOV_DEG / 2, 13.2)
ax.add_patch(Polygon(light_cone, closed=True, fc=SKY, ec=SKY, alpha=0.16, lw=0.8, zorder=1))
ax.add_patch(Polygon(light_cone, closed=True, fill=False, ec=SKY, alpha=0.6, lw=0.9, zorder=2))

# camera view cone (sky, dashed outline) looking back at the mesh
cam_cone = cone_polygon(CAM, 180.0, 20.0, 11.0)
ax.add_patch(Polygon(cam_cone, closed=True, fill=False, ec=SKY, lw=1.1, ls="--", zorder=2))

# groups: kept (in the light cone) orange, the rest greyed
kept = 0
for box in BOXES:
    x0, y0, x1, y1 = box
    if box_in_light_cone(box):
        kept += 1
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=ORANGE, ec="#9A3412",
                               lw=0.7, alpha=0.9, zorder=4))
    else:
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc="#E2E8F0", ec=GREY,
                               lw=0.7, zorder=3))

# light and camera markers
ax.plot(LIGHT[0], LIGHT[1], marker="*", ms=12, mfc=AMBER, mec=DARK, mew=0.6, zorder=6)
ax.text(LIGHT[0], LIGHT[1] - 0.75, "light pose", ha="center", va="top", fontsize=7.5, color=DARK)
ax.plot(CAM[0], CAM[1], marker="^", ms=7, mfc="white", mec=DARK, mew=0.8, zorder=6)
ax.text(CAM[0], CAM[1] - 0.6, "camera", ha="center", va="top", fontsize=7.5, color=DARK)

ax.text(-7.2, 5.7, "Plan view of one mesh. SCHEMATIC, NOT TO SCALE.", ha="left", va="top",
        fontsize=7.5, color=DARK, fontweight="bold")

legend = [
    Line2D([0], [0], marker="*", ls="", ms=9, mfc=AMBER, mec=DARK, mew=0.5, label="light pose"),
    Patch(fc=SKY, alpha=0.3, ec=SKY, label="light cone (field of view 30 degrees)"),
    Line2D([0], [0], color=SKY, ls="--", lw=1.1, label="camera view cone"),
    Patch(fc=ORANGE, ec="#9A3412", label="kept: overlaps the light cone"),
    Patch(fc="#E2E8F0", ec=GREY, label="greyed: outside the light cone, dropped"),
]
ax.legend(handles=legend, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=3,
          frameon=False, fontsize=7.2, handlelength=2.0, columnspacing=1.2)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT, "kept groups:", kept, "of", len(BOXES))
