"""Winner 147 mechanism picture: groups facing away are skipped, bins inside one mixed group (v2).

Writes ../w147_mechanism_geometry.png (300 dpi, white background). No arguments.

Schematic, not to scale. No measured number is drawn here. The rule drawn is the one the record gives:
- winning_ideas/147_one_mesh_table_normal_bins/README.md: each group's triangles are sorted into 6 normal bins at
  build time; per frame a group (or bin) is skipped when its whole normal cone faces away from the camera
  (conservative: a bin is skipped only when all its normals face away).
- winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md: the same rule in the gate text.
The shapes, camera position and normal angles are chosen for the drawing only.
"""
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch, Polygon, Wedge  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w147_mechanism_geometry.png"))

ORANGE = "#E8701A"
ORANGE_LIGHT = "#F4A261"
GREY = "#94A3B8"
GREY_LIGHT = "#E2E8F0"
SKY = "#38BDF8"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def unit(deg):
    a = math.radians(deg)
    return math.cos(a), math.sin(a)


def angle_between(a_deg, b_deg):
    d = abs((a_deg - b_deg) % 360.0)
    return min(d, 360.0 - d)


def cone(ax, cam, aim_deg, half_deg, length):
    pts = [cam]
    for ang in (aim_deg - half_deg, aim_deg + half_deg):
        ux, uy = unit(ang)
        pts.append((cam[0] + length * ux, cam[1] + length * uy))
    ax.add_patch(Polygon(pts, closed=True, fc=SKY, ec=SKY, alpha=0.22, lw=0.6, zorder=1))


def draw_camera(ax, cam, aim_deg):
    ux, uy = unit(aim_deg)
    px, py = -uy, ux
    s = 0.22
    tip = (cam[0] + 1.4 * s * ux, cam[1] + 1.4 * s * uy)
    left = (cam[0] - s * ux + s * px, cam[1] - s * uy + s * py)
    right = (cam[0] - s * ux - s * px, cam[1] - s * uy - s * py)
    ax.add_patch(Polygon([tip, left, right], closed=True, fc=DARK, ec=DARK, lw=0.4, zorder=7))
    ax.text(cam[0], cam[1] - 0.42, "camera", ha="center", va="top", fontsize=7, color=DARK)


def draw_normal(ax, base, deg, length, color=SLATE):
    ux, uy = unit(deg)
    ax.annotate("", xy=(base[0] + length * ux, base[1] + length * uy), xytext=base,
                arrowprops=dict(arrowstyle="-|>", color=color, lw=0.9, mutation_scale=7), zorder=8)


fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.7), gridspec_kw={"width_ratios": [1.1, 1.0]})
fig.patch.set_facecolor("white")

# ---------- left: one mesh, 8 groups (one flat group per facet of a top-view octagon) ----------
R = 1.0
verts = [(R * math.cos(math.radians(45 * k)), R * math.sin(math.radians(45 * k))) for k in range(8)]
CAM_DIST = 3.3
CAM_ANG = 205.0
cam = (CAM_DIST * unit(CAM_ANG)[0], CAM_DIST * unit(CAM_ANG)[1])
AIM = CAM_ANG + 180.0
cone(ax1, cam, AIM, 17, 4.6)
ax1.add_patch(Polygon([(0, 0)] + [], closed=False, fc="none", ec="none"))  # keeps axes stable
body = Polygon(verts, closed=True, fc=GREY_LIGHT, ec="none", zorder=2)
ax1.add_patch(body)
kept_count = 0
for k in range(8):
    p, q = verts[k], verts[(k + 1) % 8]
    phi = 22.5 + 45 * k  # facet normal direction (outward)
    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
    # the group's normal cone is a single direction; it faces the camera when the angle to the camera is < 90
    to_cam = angle_between(phi, math.degrees(math.atan2(cam[1] - mid[1], cam[0] - mid[0])))
    facing = to_cam < 90
    kept_count += facing
    inner = [(0.80 * x, 0.80 * y) for (x, y) in (p, q)]
    band = Polygon([p, q, inner[1], inner[0]], closed=True, zorder=3,
                   fc=ORANGE if facing else GREY, ec="white", lw=0.8,
                   alpha=0.9 if facing else 0.55)
    ax1.add_patch(band)
    if not facing:
        ax1.add_patch(Polygon([p, q, inner[1], inner[0]], closed=True, fc="none", ec=DARK, ls="--", lw=0.6,
                              zorder=4))
    draw_normal(ax1, mid, phi, 0.42, color=DARK if facing else SLATE)
draw_camera(ax1, cam, AIM)
ax1.text(0.0, 0.0, "one mesh\n(8 groups)", ha="center", va="center", fontsize=7, color=DARK, zorder=9)
ax1.set_title("a) one mesh: groups facing away are skipped", fontsize=8, color=DARK, loc="left")
ax1.set_aspect("equal")
ax1.set_xlim(-4.2, 2.6)
ax1.set_ylim(-2.4, 2.5)
ax1.axis("off")

# ---------- right: one mixed group, 6 normal bins along a curved face ----------
CAM2_DIST = 3.2
CAM2_ANG = 40.0
cam2 = (CAM2_DIST * unit(CAM2_ANG)[0], CAM2_DIST * unit(CAM2_ANG)[1])
cone(ax2, cam2, CAM2_ANG + 180.0, 25, 4.0)
bin_edges = [20, 50, 80, 110, 140, 170, 200]
for i in range(6):
    a0, a1 = bin_edges[i], bin_edges[i + 1]
    mid = (a0 + a1) / 2
    base = unit(mid)
    # conservative per-bin test: the bin's normal cone spans mid +- 15 degrees
    p = base
    dir_to_cam = math.degrees(math.atan2(cam2[1] - p[1], cam2[0] - p[0]))
    skip = (angle_between(mid, dir_to_cam) - 15.0) >= 90.0
    # kept only because of the spread: the middle normal faces away, one end of the spread does not
    edge_only = (not skip) and angle_between(mid, dir_to_cam) >= 90.0
    ax2.add_patch(Wedge((0, 0), 1.0, a0, a1, width=0.24, zorder=3,
                        fc=GREY if skip else (ORANGE_LIGHT if edge_only else ORANGE), ec="white", lw=0.8,
                        alpha=0.55 if skip else 0.9))
    # the bin's spread of normals (middle +- 15 degrees), drawn as a fan at the arrow's foot
    ax2.add_patch(Wedge(base, 0.5, mid - 15.0, mid + 15.0, zorder=6, fc=SLATE, ec="none", alpha=0.16))
    if skip:
        ax2.add_patch(Wedge((0, 0), 1.0, a0, a1, width=0.24, zorder=4, fc="none", ec=DARK, ls="--", lw=0.6))
    draw_normal(ax2, (1.0 * base[0], 1.0 * base[1]), mid, 0.5, color=DARK if not skip else SLATE)
draw_camera(ax2, cam2, CAM2_ANG + 180.0)
ax2.text(0.15, 0.0, "one group,\n6 bins", ha="center", va="center", fontsize=7, color=DARK, zorder=9)
ax2.set_title("b) inside one mixed group: 6 normal bins", fontsize=8, color=DARK, loc="left")
ax2.set_aspect("equal")
ax2.set_xlim(-1.6, 3.0)
ax2.set_ylim(-1.9, 2.6)
ax2.axis("off")

legend_items = [
    Patch(facecolor=ORANGE, alpha=0.9, edgecolor="white", label="kept (drawn)"),
    Patch(facecolor=ORANGE_LIGHT, alpha=0.9, edgecolor="white", label="kept: part of its spread faces the camera"),
    Patch(facecolor=SLATE, alpha=0.16, edgecolor="none", label="spread of normals in a bin"),
    Patch(facecolor=GREY, alpha=0.55, edgecolor=DARK, ls="--", label="skipped: wholly facing away"),
    Patch(facecolor=SKY, alpha=0.22, edgecolor=SKY, label="camera view cone"),
    Line2D([], [], color=SLATE, marker=r"$\rightarrow$", ls="", ms=7, label="surface normal"),
]
fig.legend(handles=legend_items, loc="lower center", ncol=3, frameon=False, fontsize=7,
           bbox_to_anchor=(0.5, -0.01), handletextpad=0.4, columnspacing=1.2)
fig.text(0.5, 0.15, "schematic, not to scale", ha="center", va="bottom", fontsize=7, color=SLATE, style="italic")
fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.28, wspace=0.05)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT, "kept facets:", kept_count)
