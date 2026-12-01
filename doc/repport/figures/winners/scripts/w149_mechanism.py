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
visits = {(0, 0): "miss", (0, 1): "hit", (1, 1): "miss", (2, 1): "hit", (2, 2): "miss", (3, 2): "hit",
          (1, 2): "hit", (3, 3): "miss", (2, 3): "hit"}
for i in range(4):
    for j in range(4):
        v = visits.get((i, j))
        fc = "#FFFFFF"
        if v == "miss":
            fc = "#FDE2C8"
        elif v == "hit":
            fc = "#DBEAFE"
        b.add_patch(Rectangle((i, j), 1, 1, fc=fc, ec=GREY, lw=0.6, zorder=1))
        if v:
            b.add_patch(plt.Circle((i + 0.5, j + 0.5), 0.2, color=ORANGE if v == "miss" else BLUE, zorder=3))
path = [(0.35, 0.35), (1.6, 1.3), (2.5, 2.0), (2.85, 2.6), (3.5, 3.3)]
xs, ys = zip(*path)
b.plot(xs, ys, color=SLATE, lw=0.9, ls="--", zorder=4)
b.plot(xs[-1], ys[-1], marker="^", ms=5, color=DARK, zorder=5)
b.set_title("(b) the table of camera cells", fontsize=8, loc="left", color=DARK)
b.add_patch(plt.Circle((0.3, -0.25), 0.1, color=ORANGE, clip_on=False))
b.text(0.45, -0.25, "miss: network runs, answer stored", fontsize=6.3, color=DARK, va="center")
b.add_patch(plt.Circle((0.3, -0.5), 0.1, color=BLUE, clip_on=False))
b.text(0.45, -0.5, "hit: stored answer reused", fontsize=6.3, color=DARK, va="center")

fig.text(0.5, 0.01, "Schematic, not to scale. Winner 149 (V3): the network runs only on a miss.",
         ha="center", fontsize=7, color=DARK)
fig.tight_layout(rect=(0, 0.06, 1, 1))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
