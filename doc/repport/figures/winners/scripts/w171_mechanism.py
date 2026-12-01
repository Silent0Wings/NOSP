"""Mechanism picture for winner 171 (one cache per object in a scene of many objects). SCHEMATIC, NOT TO SCALE.

What it shows: a top-down scene of six objects, each with its own stored view zone (dashed outline). The camera
cone shows what is in view. Objects outside the cone are skipped (grey). An object in view whose own zone holds the
camera is a hit (green): its stored list is reused. An object whose zone the camera has left is a miss (red): the
shared network runs and that object's cache is updated. The network is one shared read-only table for all objects.
Behaviour as in doc/repport/ideas_book/winners/171_scene_visibility_caches_fixed.tex (Mechanism, Architecture).
Writes: doc/repport/figures/winners/w171_mechanism.png
"""
import os
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w171_mechanism.png"))
ORANGE, GREEN, RED, GREY, DARK, SLATE, SKY = "#E8701A", "#15803D", "#DC2626", "#94A3B8", "#1F2937", "#475569", "#38BDF8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, ax = plt.subplots(figsize=(7.0, 3.6))
ax.set_aspect("equal")
ax.set_xlim(-1, 13)
ax.set_ylim(-2.4, 9.4)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color(GREY)

cam = (6.0, 1.2)
heading, half, reach = 90, 30, 9.0
tip = [cam,
       (cam[0] + reach * math.cos(math.radians(heading - half)), cam[1] + reach * math.sin(math.radians(heading - half))),
       (cam[0] + reach * math.cos(math.radians(heading + half)), cam[1] + reach * math.sin(math.radians(heading + half)))]
ax.add_patch(Polygon(tip, closed=True, fc=SKY, ec=SKY, alpha=0.16, lw=0.8, zorder=1))

objects = [  # centre, zone radius, state
    ((2.0, 6.6), 1.5, "skip"),
    ((4.6, 4.6), 1.3, "hit"),
    ((7.6, 6.2), 1.4, "miss"),
    ((10.2, 4.0), 1.3, "skip"),
    ((4.2, 1.8), 1.0, "hit"),
    ((8.6, 2.4), 1.1, "hit"),
]
for (cx, cy), r, state in objects:
    col = {"skip": GREY, "hit": GREEN, "miss": RED}[state]
    ax.add_patch(Rectangle((cx - 0.55, cy - 0.45), 1.1, 0.9, fc=col if state != "skip" else "#E2E8F0",
                           ec=DARK if state != "skip" else GREY, lw=0.6, zorder=4))
    ax.add_patch(Circle((cx, cy), r, fill=False, ec=ORANGE, lw=0.9, ls="--", zorder=3))
ax.plot(cam[0], cam[1], marker="^", ms=6, color=DARK, zorder=6)
ax.text(cam[0] + 0.35, cam[1] - 0.6, "camera", fontsize=6.6, color=DARK)

ax.set_title("Schematic, not to scale. Winner 171: one stored zone per object; the network table is shared.",
             fontsize=7, loc="left", color=DARK)
ax.plot(-0.5, -1.6, "s", ms=6, color=GREEN)
ax.text(-0.2, -1.6, "hit: stored list reused", fontsize=6.3, color=DARK, va="center")
ax.plot(4.0, -1.6, "s", ms=6, color=RED)
ax.text(4.3, -1.6, "miss: network runs", fontsize=6.3, color=DARK, va="center")
ax.plot(7.9, -1.6, "s", ms=6, color="#E2E8F0", mec=GREY)
ax.text(8.2, -1.6, "skipped: outside view", fontsize=6.3, color=DARK, va="center")
ax.add_patch(Circle((1.0, -2.2), 0.001, color=ORANGE))
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
