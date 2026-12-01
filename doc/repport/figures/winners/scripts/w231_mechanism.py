"""Mechanism schematic for winner 231 (splat, single onion cache).

Left: top-down sketch of the scene. Splat cells around the scene centre (orange = kept,
grey = hidden for the zone shown), camera positions on an orbit grouped into zones, one
zone with its stored view, and a camera inside that zone with its view cone pointing at
the centre. Right: the cache, one entry per zone with its two stored items, the 4096-bit
cell mask and the stop rung. The camera's zone entry is highlighted.

Schematic, not to scale. Numbers used only from the record:
  playground/231_splat_single_onion_cache/README.md
    "Key" (line 153 onward): five parts, azimuth 15 degree bins, elevation 10 degree bins,
    distance ln 1.2 steps, look 5 degree bins.
    "Entries": a 4096-bit cell mask, a rung of the stop ladder and a tag.
    "The ladder has 8 rungs" (line 156).
  The cell mask bits in the picture are illustrative, not a real view's mask.

Output: doc/repport/figures/winners/w231_mechanism.png (relative to this script).
"""
import os
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon, Ellipse, Circle, FancyBboxPatch
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w231_mechanism.png"))

ORANGE, LIGHT, GREY, DARK, SLATE, SKY, RUST = "#E8701A", "#FFF4EA", "#94A3B8", "#1F2937", "#475569", "#38BDF8", "#9A3412"
HIDDEN = "#E2E8F0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig = plt.figure(figsize=(7.0, 3.6))
ax = fig.add_axes([0.0, 0.0, 0.56, 0.9])
ax.set_xlim(-4.3, 4.3)
ax.set_ylim(-3.9, 3.9)
ax.set_aspect("equal")
ax.axis("off")
ax.set_title("(a) the scene as the cache sees it", fontsize=7.8, loc="left", color=DARK)

# splat cells: a grid of small blocks around the centre, kept (orange) or hidden (grey)
rng = np.random.default_rng(231)
cell = 0.30
for i in range(-6, 7):
    for j in range(-5, 6):
        x0, y0 = i * cell, j * cell
        r = math.hypot(x0, y0)
        if r > 2.2 or r < 0.25:
            continue
        # zone 2 (right) keeps the cells on the right side, others are hidden
        kept = (x0 > 0.2 and abs(y0) < 1.4) or rng.random() < 0.25
        col = ORANGE if kept else HIDDEN
        ax.add_patch(Rectangle((x0 - cell * 0.44, y0 - cell * 0.44), cell * 0.88, cell * 0.88,
                               facecolor=col, edgecolor="white", linewidth=0.4, alpha=0.95 if kept else 1.0))
ax.add_patch(Circle((0, 0), 0.22, facecolor=DARK, edgecolor="none", zorder=5))
ax.annotate("scene centre", xy=(0, -0.22), xytext=(-1.2, -2.35), ha="center", va="center",
            fontsize=6.3, color=SLATE, arrowprops=dict(arrowstyle="-", color=SLATE, lw=0.6))

# orbit and three zones: an angular band per zone, each with a stored view (dot)
R = 3.25
zone_angles = [(62, 100), (22, 58), (-38, 0)]
zone_names = ["zone A", "zone B", "zone C"]
zone_fill = ["#FDE6CF", "#F8C58F", "#FDE6CF"]
for (a0, a1), name, fill in zip(zone_angles, zone_names, zone_fill):
    th = np.radians(np.linspace(a0, a1, 40))
    band_x = np.concatenate([(R + 0.45) * np.cos(th), (R - 0.45) * np.cos(th[::-1])])
    band_y = np.concatenate([(R + 0.45) * np.sin(th), (R - 0.45) * np.sin(th[::-1])])
    ax.add_patch(Polygon(np.column_stack([band_x, band_y]), closed=True, facecolor=fill,
                         edgecolor=ORANGE, linewidth=0.8, alpha=0.9, zorder=2))
    mid = np.radians((a0 + a1) / 2)
    lx, ly = (-2.3, 3.1) if name == "zone A" else (1.05 * (R + 0.7) * math.cos(mid), 1.05 * (R + 0.7) * math.sin(mid))
    ax.text(lx, ly, name, ha="center", va="center", fontsize=6.8, color=DARK, zorder=6)
    for a in np.linspace(a0 + 8, a1 - 8, 3):
        t = np.radians(a)
        ax.add_patch(Circle((R * math.cos(t), R * math.sin(t)), 0.07, facecolor=SLATE,
                            edgecolor="none", zorder=4))
    # stored view: the view at the middle of the zone
    ax.add_patch(Circle((R * math.cos(mid), R * math.sin(mid)), 0.13, facecolor=DARK,
                        edgecolor="white", linewidth=0.8, zorder=7))

# a camera inside zone B, with its view cone pointing at the centre
ca = np.radians(40)
cx, cy = (R - 0.05) * math.cos(ca), (R - 0.05) * math.sin(ca)
heading = math.atan2(-cy, -cx)
half = math.radians(18)
L = 3.4
cone = [(cx, cy),
        (cx + L * math.cos(heading - half), cy + L * math.sin(heading - half)),
        (cx + L * math.cos(heading + half), cy + L * math.sin(heading + half))]
ax.add_patch(Polygon(cone, closed=True, facecolor=SKY, alpha=0.16, edgecolor=SKY, linewidth=0.8, zorder=3))
tri = []
for ang, rad in ((0, 0.20), (150, 0.14), (210, 0.14)):
    t = heading + math.radians(ang)
    tri.append((cx + rad * math.cos(t) * 1.4, cy + rad * math.sin(t) * 1.4))
ax.add_patch(Polygon(tri, closed=True, facecolor=RUST, edgecolor="white", linewidth=0.6, zorder=8))
ax.annotate("camera", xy=(cx + 0.12, cy + 0.12), xytext=(1.6, 3.55), fontsize=6.3, color=RUST, zorder=8,
            ha="center", va="center", arrowprops=dict(arrowstyle="-", color=RUST, lw=0.6))

ax.text(-4.2, -3.85, "schematic, not to scale", fontsize=6.6, color=SLATE, ha="left", va="bottom", style="italic")

# legend swatches (upper left, clear of the cells)
for k, (lab, col) in enumerate([("kept cells", ORANGE), ("hidden cells", HIDDEN), ("camera view cone", SKY)]):
    yy = 1.2 - 0.42 * k
    if k < 2:
        ax.add_patch(Rectangle((-4.2, yy - 0.09), 0.26, 0.18, facecolor=col, edgecolor="white", linewidth=0.4))
    else:
        ax.add_patch(Polygon([(-4.2, yy + 0.12), (-3.94, yy - 0.12), (-3.94, yy + 0.12)],
                             closed=True, facecolor=SKY, alpha=0.4, edgecolor=SKY))
    ax.text(-3.85, yy, lab, fontsize=6.3, color=DARK, va="center")

# right panel: the cache, one entry per zone
bx = fig.add_axes([0.60, 0.0, 0.40, 0.9])
bx.set_xlim(0, 10)
bx.set_ylim(0, 10)
bx.axis("off")
bx.set_title("(b) the cache: one entry per zone", fontsize=7.8, loc="left", color=DARK)

bx.text(0.2, 8.7, "zone", fontsize=6.6, color=SLATE, va="center")
bx.text(2.0, 8.7, "stored cell mask (4096 bits)", fontsize=6.6, color=SLATE, va="center")
bx.text(6.9, 8.7, "stored stop rung (1 of 8)", fontsize=6.6, color=SLATE, va="center")

rows = [("zone A", 6.8, False), ("zone B", 4.9, True), ("zone C", 3.0, False)]
for name, y, hit in rows:
    if hit:
        bx.add_patch(FancyBboxPatch((0.05, y - 0.85), 9.9, 1.7, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    facecolor="#FFF4EA", edgecolor=ORANGE, linewidth=1.2))
    bx.text(0.35, y, name, fontsize=7.0, color=DARK, va="center", fontweight="bold" if hit else "normal")
    # mini 8 x 8 mask (illustrative bits, not a real mask)
    mx, my, s = 2.0, y - 0.62, 0.155
    for i in range(8):
        for j in range(8):
            on = (i + j * 3 + (1 if hit else 0)) % 3 != 0 if hit else (i * j + int(y)) % 4 == 0
            bx.add_patch(Rectangle((mx + i * s, my + j * s), s * 0.86, s * 0.86,
                                   facecolor=ORANGE if on else HIDDEN, edgecolor="none"))
    # stop ladder: 8 ticks, one filled
    lx, ly = 6.9, y
    filled = 4 if name != "zone C" else 2
    for k in range(8):
        bx.add_patch(Rectangle((lx + k * 0.33, ly - 0.14), 0.26, 0.28,
                               facecolor=RUST if k == filled else HIDDEN, edgecolor="none"))
    bx.text(lx + 8 * 0.33 + 0.02, ly, "", fontsize=6)

bx.text(0.2, 1.95, "A hit uses the entry for the camera's zone.", fontsize=6.6, color=DARK, va="center")
bx.text(0.2, 1.35, "A miss: the trees answer for the zone, then it is written back.", fontsize=6.6, color=DARK, va="center")
bx.text(0.2, 0.75, "The camera's own zone (zone B) is highlighted.", fontsize=6.6, color=SLATE, va="center")

# arrow from the camera to its zone entry
con = matplotlib.patches.ConnectionPatch(
    xyA=(cx + 0.2, cy + 0.2), coordsA=ax.transData,
    xyB=(0.05, 4.9), coordsB=bx.transData,
    arrowstyle="-|>", mutation_scale=9, color=RUST, linewidth=0.9, linestyle="--",
    shrinkA=2, shrinkB=2)
fig.add_artist(con)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
