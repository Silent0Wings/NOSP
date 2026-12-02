"""Mechanism picture for winner 149 (V3, cell table). SCHEMATIC, NOT TO SCALE; no measured number is drawn.

What it shows: left, a top-down view of parts of a mesh, with the camera and its view cone; parts inside the cone
are kept (green), parts outside are skipped (grey). Right, the grid of camera cells: a cell's first view runs the
network and stores the answer (orange, miss); later views in the same cell read the stored answer (blue, hit).
Behaviour as described in doc/repport/ideas_book/winners/149_gpu_resident_visibility.tex (Mechanism and How it works).
Writes: doc/repport/figures/winners/w149_mechanism.png
"""
import os
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Polygon

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w149_mechanism.png"))
ORANGE, GREEN, GREY, SKY, DARK, SLATE, BLUE = "#E8701A", "#15803D", "#94A3B8", "#38BDF8", "#1F2937", "#475569", "#2563EB"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"width_ratios": [1.15, 1]})

# ---- left: plan view of parts and a camera cone
a.set_xlim(-1, 13)
a.set_ylim(-1.5, 11)
a.set_aspect("equal")
a.set_xticks([])
a.set_yticks([])
for s in a.spines.values():
    s.set_color(GREY)
parts = [(1.0, 1.0, 1.6, 1.0), (3.4, 2.4, 1.2, 1.8), (6.2, 0.8, 1.8, 1.2), (9.6, 1.8, 1.2, 1.4),
         (1.4, 5.4, 1.4, 1.2), (4.8, 5.8, 1.8, 1.0), (8.6, 5.2, 1.6, 1.8), (2.2, 8.4, 1.6, 1.0),
         (5.8, 8.6, 1.2, 1.4), (9.8, 8.2, 1.4, 1.0)]
cam = (5.6, 3.6)
heading = 80  # degrees
half = 26
reach = 7.6


def in_cone(px, py):
    dx, dy = px - cam[0], py - cam[1]
    d = math.hypot(dx, dy)
    if d == 0 or d > reach:
        return False
    ang = math.degrees(math.atan2(dy, dx))
    diff = (ang - heading + 180) % 360 - 180
    return abs(diff) <= half


cone = [cam,
        (cam[0] + reach * math.cos(math.radians(heading - half)), cam[1] + reach * math.sin(math.radians(heading - half))),
        (cam[0] + reach * math.cos(math.radians(heading + half)), cam[1] + reach * math.sin(math.radians(heading + half)))]
a.add_patch(Polygon(cone, closed=True, fc=SKY, ec=SKY, alpha=0.18, lw=0.8, zorder=1))
for x, y, w, h in parts:
    cx, cy = x + w / 2, y + h / 2
    inside = in_cone(cx, cy)
    a.add_patch(Rectangle((x, y), w, h, fc=GREEN if inside else "#E2E8F0", ec=DARK if inside else GREY, lw=0.6,
                          alpha=0.9 if inside else 0.85, zorder=3))
a.plot(cam[0], cam[1], marker="^", ms=6, color=DARK, zorder=5)
a.text(cam[0] + 0.3, cam[1] - 0.9, "camera", fontsize=6.5, color=DARK)
a.set_title("(a) the scene from above", fontsize=8, loc="left", color=DARK)
a.add_patch(Rectangle((-0.6, -1.3), 0.5, 0.5, fc=GREEN, ec=DARK, lw=0.5))
a.text(0.1, -1.05, "kept: in the view", fontsize=6.3, color=DARK, va="center")
a.add_patch(Rectangle((4.2, -1.3), 0.5, 0.5, fc="#E2E8F0", ec=GREY, lw=0.5))
a.text(4.9, -1.05, "skipped (grey)", fontsize=6.3, color=DARK, va="center")

# ---- right: the camera cells and the stored answer
b.set_xlim(-0.6, 4.6)
b.set_ylim(-0.6, 4.6)
b.set_aspect("equal")
b.set_xticks([])
b.set_yticks([])
for s in b.spines.values():
    s.set_color(GREY)
views = [(0.3, 0.4), (0.7, 0.7), (1.3, 1.2), (1.7, 1.5), (2.3, 1.4), (2.6, 1.8),
         (2.5, 2.3), (3.2, 2.6), (3.6, 3.2), (3.8, 3.6)]
seen = []
kinds = []
for x, y in views:
    c = (int(x), int(y))
    kinds.append("hit" if c in seen else "miss")
    if c not in seen:
        seen.append(c)
for i in range(4):
    for j in range(4):
        fc = "#FDE2C8" if (i, j) in seen else "#FFFFFF"  # shaded = answer stored after the first view
        b.add_patch(Rectangle((i, j), 1, 1, fc=fc, ec=GREY, lw=0.6, zorder=1))
xs, ys = zip(*views)
b.plot(xs, ys, color=SLATE, lw=0.8, ls="--", zorder=2)
for (x, y), k in zip(views, kinds):
    b.add_patch(plt.Circle((x, y), 0.11, color=ORANGE if k == "miss" else BLUE, zorder=3))
b.plot(xs[-1] + 0.05, ys[-1] + 0.25, marker="^", ms=5, color=DARK, zorder=5)
b.set_title("(b) the table of camera cells", fontsize=8, loc="left", color=DARK)
b.add_patch(plt.Circle((0.3, -0.25), 0.1, color=ORANGE, clip_on=False))
b.text(0.45, -0.25, "miss: first view in a cell, network runs", fontsize=6.3, color=DARK, va="center")
b.add_patch(plt.Circle((0.3, -0.5), 0.1, color=BLUE, clip_on=False))
b.text(0.45, -0.5, "hit: cell already stored, answer reused", fontsize=6.3, color=DARK, va="center")
b.add_patch(Rectangle((0.2, -0.85), 0.2, 0.2, fc="#FDE2C8", ec=GREY, lw=0.5, clip_on=False))
b.text(0.45, -0.75, "shaded cell: its answer is stored", fontsize=6.3, color=DARK, va="center")

fig.text(0.5, 0.01, "Schematic, not to scale. Winner 149 (V3): the network runs only on a miss.",
         ha="center", fontsize=7, color=DARK)
fig.tight_layout(rect=(0, 0.1, 1, 1))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
