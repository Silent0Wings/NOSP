"""Mechanism picture for winner 160 (onion cache on the GPU). SCHEMATIC, NOT TO SCALE; no measured number is drawn.

What it shows: a camera path from above. The blue zones are the validity zones of two stored answers. While the
camera is inside a zone, the stored visible list is drawn with no network run (green hit dots). When the camera
leaves the zone, the network runs again at that point (red miss) and a new zone is stored around the new view.
Behaviour as in doc/repport/ideas_book/winners/160_gpu_visibility_onion_cache.tex (Mechanism, Visual).
Writes: doc/repport/figures/winners/w160_mechanism.png
"""
import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w160_mechanism.png"))
ORANGE, GREEN, RED, GREY, DARK, SLATE, BLUE = "#E8701A", "#15803D", "#DC2626", "#94A3B8", "#1F2937", "#475569", "#2563EB"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, ax = plt.subplots(figsize=(7.0, 3.4))
ax.set_aspect("equal")
ax.set_xlim(-1, 13.5)
ax.set_ylim(-2.2, 6.8)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color(GREY)

zones = [((2.2, 2.6), 2.6), ((8.6, 2.2), 2.4)]
for (cx, cy), r in zones:
    ax.add_patch(Circle((cx, cy), r, fc="#DBEAFE", ec=BLUE, lw=1.0, alpha=0.9, zorder=1))
    ax.plot(cx, cy, "o", ms=4, color=DARK, zorder=4)
ax.text(2.2, 2.0, "stored view A", ha="center", va="center", fontsize=6.6, color=DARK, zorder=5)
ax.text(8.6, 1.6, "stored view B", ha="center", va="center", fontsize=6.6, color=DARK, zorder=5)

t = np.linspace(0, 1, 160)
px = -0.4 + 12.4 * t
py = 2.8 - 0.5 * np.sin(np.pi * t * 1.2) + 0.9 * t
ax.plot(px, py, color=SLATE, lw=1.1, ls="--", zorder=3)

for x, y in [(0.2, 2.5), (1.1, 2.9), (2.2, 3.1), (3.0, 2.7)]:
    ax.plot(x, y, "o", ms=5, color=GREEN, zorder=6, mec="white", mew=0.5)
miss = (4.7, 2.4)
ax.plot(miss[0], miss[1], "X", ms=7, color=RED, zorder=7, mec="white", mew=0.5)
ax.plot(8.0, 2.4, "o", ms=5, color=GREEN, zorder=6, mec="white", mew=0.5)
ax.plot(9.2, 2.8, "o", ms=5, color=GREEN, zorder=6, mec="white", mew=0.5)

ax.annotate("camera leaves zone A: network runs,\nzone B is stored", xy=miss, xytext=(4.6, -0.7),
            fontsize=6.6, color=DARK, ha="center", arrowprops=dict(arrowstyle="-", color=SLATE, lw=0.6))
ax.text(2.2, 5.8, "inside a zone: stored list drawn, no network run", fontsize=6.6, color=DARK, ha="center")

ax.plot(-0.5, -1.7, "o", ms=5, color=GREEN)
ax.text(-0.2, -1.7, "hit: reuse the stored list", fontsize=6.4, color=DARK, va="center")
ax.plot(4.0, -1.7, "X", ms=6.5, color=RED)
ax.text(4.3, -1.7, "miss: the network runs here", fontsize=6.4, color=DARK, va="center")
ax.plot(8.6, -1.7, "s", ms=6, color="#DBEAFE", mec=BLUE)
ax.text(8.9, -1.7, "stored zone", fontsize=6.4, color=DARK, va="center")
ax.set_title("Schematic, not to scale. Winner 160: one stored list per zone, reused while the camera stays inside it.",
             fontsize=7, loc="left", color=DARK)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
