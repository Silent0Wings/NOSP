"""Mechanism schematic for winner 169 (scene shadow tables, one fixed sun).

Schematic, not to scale. No measured number is drawn on it. The only record number in the
picture is the object count (10) and the group count (6 in the example row), which are the
example setup, not a measurement. The record context for the caption is in
winning_ideas/_output/169_scene_shadow_tables/full/07_summary/gate_summary.md
(the S10 fixed-sun row: 23115 of 35493 groups drawn by t_sun, 35493 by draw all casters).
Output: figures/winners/w169_mechanism.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, FancyArrowPatch

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "w169_mechanism.png"

ORANGE = "#E8701A"
ORANGE_LIGHT = "#FFF4EA"
GREY = "#94A3B8"
GREY_LIGHT = "#E2E8F0"
SKY = "#38BDF8"
AMBER = "#D97706"
DARK = "#1F2937"
SLATE = "#475569"

fig = plt.figure(figsize=(7.0, 3.9))
ax = fig.add_axes([0.02, 0.14, 0.60, 0.80])
ax2 = fig.add_axes([0.66, 0.14, 0.33, 0.80])

# ---- left: plan view of the scene ----
ax.add_patch(Rectangle((0, 0), 10, 8, facecolor="#F8FAFC", edgecolor=GREY, lw=1.0))

# camera and its view cone (sky) looking up the scene
cam = (5.0, -0.9)
cone = Polygon([cam, (0.6, 9.6), (9.4, 9.6)], closed=True, facecolor=SKY, alpha=0.18,
               edgecolor=SKY, lw=0.8)
ax.add_patch(cone)
ax.plot(*cam, marker="s", color=DARK, markersize=6)
ax.text(cam[0], cam[1] - 0.45, "camera", ha="center", va="top", fontsize=7.5, color=DARK)

# ten objects: kept (orange, a caster for this sun) or skipped (grey, dashed)
objects = [
    (1.2, 6.4, True), (3.0, 6.9, False), (5.2, 6.1, True), (7.6, 6.7, True), (9.0, 5.4, False),
    (1.6, 4.1, False), (3.7, 4.4, True), (6.1, 3.9, True), (8.2, 3.2, False), (4.6, 1.6, True),
]
# rule: a group is kept when its shadow (ray along the sun direction, down to the floor of the plan)
# reaches the camera view cone. Computed here, not chosen by hand.
SUN_D = (1.0, -1.4)


def _in_cone(px, py):
    if py < cam[1] or py > 9.6:
        return False
    half = 4.4 * (py - cam[1]) / (9.6 - cam[1])
    return abs(px - cam[0]) <= half


def _casts_into_view(x, y):
    t = 0.0
    while y + t * SUN_D[1] >= 0.0:
        if _in_cone(x + t * SUN_D[0], y + t * SUN_D[1]):
            return True
        t += 0.02
    return False


objects = [(x, yy, _casts_into_view(x, yy)) for x, yy, _ in objects]
print("kept:", [(x, yy) for x, yy, k in objects if k])
for x, yy, kept in objects:
    if kept:
        ax.add_patch(Rectangle((x - 0.45, yy - 0.45), 0.9, 0.9, facecolor=ORANGE, edgecolor=DARK, lw=0.6,
                               zorder=3))
    else:
        ax.add_patch(Rectangle((x - 0.45, yy - 0.45), 0.9, 0.9, facecolor=GREY_LIGHT, edgecolor=GREY,
                               lw=0.9, linestyle="--", zorder=3))

# sun: direction arrow from the upper left, with light rays across the plan
sun_from = (-0.8, 9.2)
ax.add_patch(FancyArrowPatch(sun_from, (sun_from[0] + 1.6 * SUN_D[0], sun_from[1] + 1.6 * SUN_D[1]), arrowstyle="-|>", mutation_scale=12,
                             color=AMBER, lw=1.6, zorder=4))
ax.text(-0.9, 9.5, "sun (one fixed direction)", fontsize=7.5, color=AMBER, va="bottom")
for x, yy, kept in objects:
    if kept:
        # shadow ray of a kept group, from the group to where it enters the view cone
        t = 0.0
        while not _in_cone(x + t * SUN_D[0], y_ := yy + t * SUN_D[1]):
            t += 0.02
        ax.plot([x, x + t * SUN_D[0]], [yy, yy + t * SUN_D[1]], color=AMBER, lw=0.6, alpha=0.6,
                zorder=2, linestyle=":")

ax.text(-0.9, -0.45, "schematic, not to scale", fontsize=7.2, color=SLATE, style="italic", va="top")
ax.set_title("A: the scene, seen from the sun's table (10 objects)", loc="left", fontsize=8,
             color=DARK)
ax.set_xlim(-1.2, 10.6)
ax.set_ylim(-1.5, 10.6)
ax.set_aspect("equal")
ax.axis("off")

# ---- right: one object's row and the shadow map ----
ax2.set_xlim(0, 10)
ax2.set_ylim(0, 10)
ax2.axis("off")
ax2.set_title("B: one object's row", loc="left", fontsize=8, color=DARK)

ax2.text(0.3, 8.9, "row for this sun direction\n(stored, in the object's frame)", fontsize=7.2,
         color=DARK, va="top")
row = [True, False, True, False, False, True]
for i, k in enumerate(row):
    x0 = 0.4 + i * 1.5
    if k:
        ax2.add_patch(Rectangle((x0, 6.1), 1.2, 1.1, facecolor=ORANGE, edgecolor=DARK, lw=0.6))
        ax2.text(x0 + 0.6, 6.65, "g%d" % (i + 1), ha="center", va="center", fontsize=7.2,
                 color="white")
    else:
        ax2.add_patch(Rectangle((x0, 6.1), 1.2, 1.1, facecolor=GREY_LIGHT, edgecolor=GREY, lw=0.9,
                                linestyle="--"))
        ax2.text(x0 + 0.6, 6.65, "g%d" % (i + 1), ha="center", va="center", fontsize=7.2, color=SLATE)

ax2.add_patch(FancyArrowPatch((4.0, 5.9), (4.0, 5.2), arrowstyle="-|>", mutation_scale=10,
                              color=SLATE, lw=1.0))
ax2.text(4.2, 5.55, "only the kept groups", fontsize=7, color=SLATE, va="center")

ax2.add_patch(Rectangle((0.4, 2.3), 9.2, 2.1, facecolor="white", edgecolor=DARK, lw=0.9))
ax2.text(0.4, 4.6, "sun shadow map (depth only)", fontsize=7.2, color=DARK, va="bottom")
for i, k in enumerate(row):
    if k:
        x0 = 0.6 + i * 1.5
        ax2.add_patch(Rectangle((x0, 2.6), 1.2, 1.1, facecolor=ORANGE, edgecolor=DARK, lw=0.6))

ax2.add_patch(FancyArrowPatch((0.3, 1.5), (0.8, 1.5), arrowstyle="-", color="white", lw=0))
ax2.text(0.3, 1.5, "schematic, not to scale", fontsize=7.2, color=SLATE, style="italic",
         va="center")

# ---- legend (visual keys) ----
leg_y = 0.02
ax_leg = fig.add_axes([0.02, leg_y, 0.96, 0.10])
ax_leg.set_xlim(0, 10)
ax_leg.set_ylim(0, 1)
ax_leg.axis("off")
ax_leg.add_patch(Rectangle((0.1, 0.3), 0.35, 0.4, facecolor=ORANGE, edgecolor=DARK, lw=0.6))
ax_leg.text(0.6, 0.5, "kept: drawn into the shadow map", fontsize=7.4, va="center",
            color=DARK)
ax_leg.add_patch(Rectangle((3.9, 0.3), 0.35, 0.4, facecolor=GREY_LIGHT, edgecolor=GREY, lw=0.9,
                           linestyle="--"))
ax_leg.text(4.4, 0.5, "skipped: not drawn for this sun", fontsize=7.4, va="center", color=DARK)
ax_leg.add_patch(Rectangle((7.7, 0.3), 0.35, 0.4, facecolor=SKY, alpha=0.18, edgecolor=SKY))
ax_leg.text(8.2, 0.5, "camera view cone", fontsize=7.4, va="center", color=DARK)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
