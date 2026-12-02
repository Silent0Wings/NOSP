"""Mechanism picture for winner 180 (two-layer prefetch onion). SCHEMATIC, NOT TO SCALE; no measured number is drawn.

What it shows: a camera moves along a path through a row of zones. Layer 1 is winner 160's cache: the zone the camera
is in holds a stored answer (filled orange). Layer 2 watches the camera's motion (the dashed arrow is the predicted
direction) and computes the next zone's answer before the camera enters it (dashed zone, prefetched).
Behaviour as in doc/repport/ideas_book/winners/180_two_layer_prefetch_onion.tex (Mechanism, Visual).
Writes: doc/repport/figures/winners/w180_mechanism.png
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w180_mechanism.png"))
ORANGE, LIGHT, GREEN, RED, GREY, DARK, SLATE, BLUE = "#E8701A", "#FDE2C8", "#15803D", "#DC2626", "#94A3B8", "#1F2937", "#475569", "#2563EB"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, ax = plt.subplots(figsize=(7.0, 3.2))
ax.set_aspect("equal")
ax.set_xlim(-1, 15.5)
ax.set_ylim(-2.4, 5.6)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color(GREY)

zone_centres = [(1.8, 1.6), (6.6, 1.6), (11.4, 1.6)]
for k, (cx, cy) in enumerate(zone_centres):
    if k == 0:
        ax.add_patch(Circle((cx, cy), 2.0, fc="#F9C38F", ec=ORANGE, lw=1.1, zorder=1))
        ax.text(cx, cy - 0.1, "layer 1:\nzone now", ha="center", va="center", fontsize=6.4, color=DARK, zorder=5)
    elif k == 1:
        ax.add_patch(Circle((cx, cy), 2.0, fc="white", ec=ORANGE, lw=1.0, ls="--", zorder=1))
        ax.text(cx, cy - 0.1, "layer 2:\nprefetched", ha="center", va="center", fontsize=6.4, color=DARK, zorder=5)
    else:
        ax.add_patch(Circle((cx, cy), 2.0, fc="white", ec=GREY, lw=0.8, ls=":", zorder=1))
        ax.text(cx, cy - 0.1, "later", ha="center", va="center", fontsize=6.4, color=SLATE, zorder=5)
    ax.plot(cx, cy + 0.35, "o", ms=4, color=DARK, zorder=6)

t = np.linspace(0, 1, 120)
px = 0.2 + 11.6 * t
py = 3.2 - 1.8 * t + 0.5 * np.sin(2.4 * t)
ax.plot(px, py, color=SLATE, lw=1.0, ls="--", zorder=3)
ax.plot(px[-1], py[-1], marker="^", ms=6, color=DARK, zorder=7)
ax.text(px[-1] + 0.25, py[-1] + 0.1, "camera later", fontsize=6.4, color=DARK, va="center")

cam_now = (px[24], py[24])
ax.text(cam_now[0] + 0.25, cam_now[1] - 0.45, "camera now", fontsize=6.4, color=DARK, va="center")
ax.plot(cam_now[0], cam_now[1], marker="^", ms=6, color=DARK, zorder=7)
arrow = FancyArrowPatch((cam_now[0] + 0.3, cam_now[1] + 0.25), (cam_now[0] + 2.8, cam_now[1] + 0.05),
                        arrowstyle="-|>", mutation_scale=9, color=GREEN, lw=1.2, zorder=8)
ax.add_patch(arrow)
ax.text(cam_now[0] + 0.1, cam_now[1] + 0.7, "predicted motion", fontsize=6.2, color=GREEN)

ax.set_title("Schematic, not to scale. Winner 180: layer 2 computes the next zone while the camera is still in this one.",
             fontsize=6.8, loc="left", color=DARK)
ax.plot(-0.6, -1.7, "o", ms=5, color=ORANGE)
ax.text(-0.3, -1.7, "layer 1: stored answer for the zone now", fontsize=6.3, color=DARK, va="center")
ax.plot(7.6, -1.7, "o", ms=5, color="white", mec=ORANGE)
ax.text(7.9, -1.7, "layer 2: answer ready before entry (dashed)", fontsize=6.3, color=DARK, va="center")
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
