"""Mechanism schematic for winner 146 (shadow casters from a light-pose table and the light frustum).

Left: plan view of a scene of mesh groups. The light and its frustum (sky) and the camera's view cone
(dashed) are drawn. Groups the light-pose table keeps are orange; groups it drops are grey.
Right: the 16 by 16 direction grid of one distance shell. The highlighted cell is the one the light
position picks; its stored list of groups is drawn beside it.

The picture is a SCHEMATIC, NOT TO SCALE. It carries no measured number. The structural facts it shows
come from the record:
  winning_ideas/146_shadow_caster_table_frustum/README.md   (16 by 16 direction grid, cell lookup,
                                                              cells with fewer than 4 poses left empty)
  winning_ideas/146_shadow_caster_table_frustum/GRADUATION.md (kept groups tested against the light frustum,
                                                              then one depth-only multi-draw)
  winning_ideas/_output/146_shadow_caster_table_frustum/full/10_summary/gate_summary.md (per-mesh kept shares,
                                                              only as the reason groups are dropped; not printed)
The group layout and the cell list are illustrative.

Output: doc/repport/figures/winners/w146_mechanism_geometry.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Circle
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "w146_mechanism_geometry.png"

ORANGE, GREY, SKY, DARK, SLATE, YELLOW = "#E8701A", "#94A3B8", "#38BDF8", "#1F2937", "#475569", "#EAB308"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 3.6), gridspec_kw={"width_ratios": [1.45, 1]})

# ---- left: plan view of the scene
ax.set_aspect("equal")
ax.set_xlim(-4.6, 4.6)
ax.set_ylim(-5.0, 3.6)
ax.axis("off")

# light at a pose outside the mesh, pointing its frustum at the scene
light = np.array([-3.6, 2.5])
aim = np.array([0.0, -0.6])
d = (aim - light) / np.linalg.norm(aim - light)
perp = np.array([-d[1], d[0]])
half = 0.5 * np.radians(30) * 10  # fov 30 degrees, drawn wide enough to read
far = light + d * 6.0
frustum = [light, far + perp * 2.6, far - perp * 2.6]
ax.add_patch(Polygon(frustum, closed=True, facecolor=SKY, alpha=0.16, edgecolor=SKY, linewidth=1.0,
                     linestyle="--", zorder=1))

# camera and its view cone (dashed), from the bottom of the plan
cam = np.array([2.6, -2.6])
cdir = np.array([-0.35, 1.0])
cdir = cdir / np.linalg.norm(cdir)
cperp = np.array([-cdir[1], cdir[0]])
cfar = cam + cdir * 4.6
cone = [cam, cfar + cperp * 1.6, cfar - cperp * 1.6]
ax.add_patch(Polygon(cone, closed=True, facecolor="none", edgecolor=DARK, linewidth=0.9,
                     linestyle=(0, (3, 2)), zorder=1))
ax.add_patch(Rectangle((cam[0] - 0.26, cam[1] - 0.2), 0.52, 0.4, facecolor=DARK, edgecolor=DARK, zorder=4))
ax.text(cam[0] + 0.45, cam[1] - 0.25, "camera", fontsize=7.5, color=DARK, ha="left", va="top")
ax.text(cfar[0] + 1.75, cfar[1] - 0.2, "camera view cone", fontsize=7.5, color=DARK, ha="left", va="center")

# the light
ax.add_patch(Circle(light, 0.28, facecolor=YELLOW, edgecolor=DARK, linewidth=0.7, zorder=5))
ax.text(light[0], light[1] + 0.42, "light pose", fontsize=7.5, color=DARK, ha="center", va="bottom")
ax.text(light[0] + 2.0, light[1] - 0.35, "light frustum", fontsize=7.5, color="#0369A1", ha="left",
        va="top")

# mesh groups: kept (orange) and dropped (grey), spread over the middle of the scene
groups = [
    # x, y, w, h, kept
    (-1.6, 0.9, 1.0, 0.7, True),
    (-0.2, 0.5, 0.8, 0.6, False),
    (1.1, 0.8, 0.9, 0.7, True),
    (-2.1, -0.4, 0.8, 0.6, False),
    (-0.6, -0.4, 1.0, 0.7, True),
    (0.9, -0.3, 0.7, 0.6, False),
    (2.2, 0.1, 0.8, 0.6, False),
    (-1.5, -1.6, 0.9, 0.6, True),
    (0.1, -1.4, 0.9, 0.7, False),
    (1.6, -1.8, 0.7, 0.5, False),
]
for x, y, w, h, kept in groups:
    if kept:
        ax.add_patch(Rectangle((x, y), w, h, facecolor=ORANGE, alpha=0.55, edgecolor=ORANGE,
                               linewidth=1.0, zorder=3))
    else:
        ax.add_patch(Rectangle((x, y), w, h, facecolor="#E2E8F0", edgecolor=GREY, linewidth=0.8,
                               linestyle=":", zorder=2))

ax.text(4.5, -4.5, "schematic, not to scale", fontsize=7.5, color=SLATE, ha="right", va="bottom",
        style="italic")

# legend keys, below the scene
lx, ly = -4.5, -3.7
ax.add_patch(Rectangle((lx, ly - 0.16), 0.35, 0.3, facecolor=ORANGE, alpha=0.55, edgecolor=ORANGE))
ax.text(lx + 0.5, ly, "group kept (may cast a shadow)", fontsize=7.2, color=DARK, va="center")
ax.add_patch(Rectangle((lx, ly - 0.86), 0.35, 0.3, facecolor="#E2E8F0", edgecolor=GREY, linestyle=":"))
ax.text(lx + 0.5, ly - 0.7, "group dropped by the table", fontsize=7.2, color=DARK, va="center")
ax.set_title("Scene: one light pose", fontsize=8, color=DARK, loc="left")

# ---- right: the direction grid of one distance shell
n = 16
bx.set_xlim(-0.5, n + 0.5)
bx.set_ylim(-0.5, n + 0.5)
bx.set_aspect("equal")
bx.axis("off")
rng = np.random.default_rng(146)
pick = (9, 5)  # the cell the light position falls in
for i in range(n):
    for j in range(n):
        cell_fill = "#F1F5F9"
        if (i, j) == pick:
            cell_fill = ORANGE
        bx.add_patch(Rectangle((i, j), 1, 1, facecolor=cell_fill, edgecolor="white", linewidth=0.4,
                               alpha=0.9 if (i, j) == pick else 1.0))
bx.add_patch(Rectangle((0, 0), n, n, facecolor="none", edgecolor=GREY, linewidth=0.8))
bx.text(n / 2, n + 0.9, "16 by 16 direction grid, one distance shell", fontsize=7.5, color=DARK,
        ha="center", va="bottom")
bx.text(pick[0] + 0.5, pick[1] - 0.6, "light falls\nin this cell", fontsize=7.2, color=ORANGE,
        ha="center", va="top")
bx.text(n / 2, -2.0, "schematic, not to scale", fontsize=7.5, color=SLATE, ha="center", va="top",
        style="italic")
bx.text(n + 2.0, pick[1] + 0.5, "stored list:\ngroups that cast\na shadow from any\ntraining pose in\nthis cell",
        fontsize=7.2, color=DARK, ha="left", va="center")
bx.set_xlim(-0.5, n + 7.5)
bx.set_ylim(-3.0, n + 1.6)
bx.set_title("Table: the light picks one cell", fontsize=8, color=DARK, loc="left")

fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
