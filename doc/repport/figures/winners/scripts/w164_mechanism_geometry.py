"""Mechanism picture for idea 164 (tiled lights with a wide pose table). Schematic, not to scale.

Left panel: the scene seen from above. A mesh in the middle, 128 point lights around it (the light count
is from the record: winning_ideas/164_tiled_lights_wide_pose_table/README.md and the tex configuration;
the positions are drawn here, not measured), and one camera with its view cone.
Right panel: the screen cut into tiles of the same size. Each light is drawn as a disc on the screen.
The tile list is the set of discs that touch one tile. Discs that do not touch it are left out.

Sources:
  playground/_output/164_tiled_lights_wide_pose_table/full/08_summary/gate_summary.md
      (9 meshes, 128 lights; the table is keyed by the camera pose)
  playground/164_tiled_lights_wide_pose_table/README.md (idea card: 128 point lights, 64-pixel tiles)
  playground/164_tiled_lights_wide_pose_table/configs/tiled_wide_pose_table.json (tile size 64, lights 128)
No number in this picture is a measurement. The light positions and disc sizes are drawn for the picture only.
Output: doc/repport/figures/winners/w164_mechanism_geometry.png
"""
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w164_mechanism_geometry.png"

ORANGE, GREY, DARK, SLATE = "#E8701A", "#94A3B8", "#1F2937", "#475569"
SKY, AMBER = "#38BDF8", "#FACC15"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

N_LIGHTS = 128
rng = np.random.default_rng(164)  # only to place the drawn lights; no record value depends on it


def clean_axes(ax):
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(GREY)


# ------------------------------------------------------------------ left: the scene from above
fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.7), gridspec_kw={"width_ratios": [1.0, 1.0], "wspace": 0.10})

ang = np.linspace(0, 2 * np.pi, N_LIGHTS, endpoint=False) + rng.uniform(-0.02, 0.02, N_LIGHTS)
rad = 1.35 + rng.uniform(-0.12, 0.12, N_LIGHTS)
lx, ly = rad * np.cos(ang), rad * np.sin(ang)
a.scatter(lx, ly, s=7, color=AMBER, edgecolor=DARK, linewidth=0.25, zorder=4)

# mesh as a rough blob of grey discs (schematic)
blob = [(0.0, 0.0, 0.55), (-0.3, 0.2, 0.3), (0.3, -0.15, 0.3), (0.15, 0.35, 0.22), (-0.25, -0.3, 0.25)]
for cx, cy, r in blob:
    a.add_patch(Circle((cx, cy), r, facecolor="#CBD5E1", edgecolor=SLATE, linewidth=0.6, zorder=2))

# camera at the bottom, view cone pointing at the mesh
cam = np.array([0.0, -2.05])
half = np.radians(20)
length = 3.1
cone = [cam, cam + length * np.array([np.sin(-half), np.cos(-half)]),
        cam + length * np.array([np.sin(half), np.cos(half)])]
a.add_patch(Polygon(cone, closed=True, facecolor=SKY, alpha=0.22, edgecolor=SKY, linewidth=0.8, zorder=1))
a.add_patch(Polygon([cam + [-0.12, -0.10], cam + [0.12, -0.10], cam + [0.0, 0.16]], closed=True,
                    facecolor=DARK, edgecolor=DARK, zorder=6))
a.text(cam[0] + 0.22, cam[1] - 0.12, "camera pose", fontsize=7.4, color=DARK, va="center")

a.set_xlim(-2.0, 2.0)
a.set_ylim(-2.45, 2.0)
clean_axes(a)
a.set_title("(a) the scene from above: 128 lights", fontsize=8.5, loc="left", color=DARK)
a.text(-1.95, 1.9, "schematic, not to scale", fontsize=7, color=SLATE, va="top")

# ------------------------------------------------------------------ right: screen tiles and one tile list
cols, rows = 8, 5
ax = b
for i in range(cols):
    for j in range(rows):
        ax.add_patch(Rectangle((i, j), 1, 1, facecolor="white", edgecolor=GREY, linewidth=0.6, zorder=1))

target = (3, 2)  # the tile whose list is shown
ax.add_patch(Rectangle(target, 1, 1, facecolor=ORANGE, alpha=0.30, edgecolor=ORANGE, linewidth=1.4, zorder=2))

# schematic light discs on the screen: (centre x, centre y, radius in tiles)
discs = [(2.6, 3.4, 0.6), (4.5, 1.7, 0.7), (4.6, 3.3, 0.8),  # these three reach the shown tile
         (1.7, 3.6, 1.1), (5.9, 0.6, 0.5), (1.5, 0.9, 1.0), (6.5, 4.1, 0.75), (6.9, 1.0, 0.6)]


def touches(c, r, box):
    x0, y0, x1, y1 = box
    nx = min(max(c[0], x0), x1)
    ny = min(max(c[1], y0), y1)
    return (c[0] - nx) ** 2 + (c[1] - ny) ** 2 <= r * r


box = (target[0], target[1], target[0] + 1, target[1] + 1)
in_list = [touches((x, y), r, box) for x, y, r in discs]
for (x, y, r), hit in zip(discs, in_list):
    if hit:
        ax.add_patch(Circle((x, y), r, facecolor=AMBER, alpha=0.55, edgecolor=DARK, linewidth=0.9, zorder=4))
    else:
        ax.add_patch(Circle((x, y), r, facecolor="none", edgecolor=SLATE, linestyle=(0, (3, 2)),
                            linewidth=0.8, zorder=3))
        ax.plot([x], [y], marker="x", color=SLATE, markersize=4, zorder=5)

ax.set_xlim(-0.2, cols + 0.2)
ax.set_ylim(-0.2, rows + 0.6)
clean_axes(ax)
ax.set_title("(b) the screen cut into tiles: one tile's list", fontsize=8.5, loc="left", color=DARK, pad=12)
ax.text(-0.1, rows + 0.5, "schematic, not to scale", fontsize=7, color=SLATE, va="top")

legend = [
    Line2D([], [], marker="o", linestyle="none", markersize=6, markerfacecolor=AMBER, markeredgecolor=DARK,
           label="point light (drawn as a stand-in disc in (b))"),
    Line2D([], [], marker="s", linestyle="none", markersize=7, markerfacecolor=ORANGE, alpha=0.35,
           markeredgecolor=ORANGE, label="the tile whose list is shown"),
    Line2D([], [], marker="o", linestyle="none", markersize=6, markerfacecolor="none", markeredgecolor=SLATE,
           label="light left out of this tile's list"),
]
fig.legend(handles=legend, loc="lower center", ncol=3, frameon=False, fontsize=7.4,
           bbox_to_anchor=(0.5, -0.04), handletextpad=0.5, columnspacing=1.6)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "lights touching the shown tile:", sum(in_list), "of", len(discs), "drawn discs")
