"""Mechanism picture for winner 14: the cheapest spatial structure is chosen per camera view.

Schematic, not to scale. The objects are simple shapes, not the bunny, and no measured number is drawn.
Numbers the caption cites come from:
  winning_ideas/_output/14_per_view_structure_selection/full/03_report/structure_selection_bunny.md
    (winner histogram: tinybvh 60.45 %, uniform-grid 35.48 %; 6000 views; 5.693 % per-view gain)

Writes doc/repport/figures/winners/w14_mechanism.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w14_mechanism.png"

ORANGE, GREY, SKY, DARK = "#E8701A", "#94A3B8", "#38BDF8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

objects = [(0.3, 0.4, 0.7, 0.6), (1.4, 0.3, 0.6, 0.9), (0.2, 1.5, 0.9, 0.5), (2.1, 1.4, 0.5, 0.7)]
fig, axes = plt.subplots(1, 3, figsize=(7.0, 3.1))
titles = ["(a) BVH-style boxes", "(b) uniform grid", "(c) SAH-split boxes"]


def draw_objects(ax):
    for x, y, w, h in objects:
        ax.add_patch(Rectangle((x, y), w, h, fc="#CBD5E1", ec=DARK, lw=0.6, zorder=2))


for ax, title in zip(axes, titles):
    ax.set_xlim(-0.2, 3.0)
    ax.set_ylim(-0.2, 2.6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=7.6, color=DARK, loc="left")
    draw_objects(ax)

# (a) BVH-style: nested boxes around pairs
axes[0].add_patch(Rectangle((0.2, 0.25), 1.9, 1.05, fill=False, ec=DARK, lw=0.9, zorder=3))
axes[0].add_patch(Rectangle((0.1, 1.4), 2.6, 0.8, fill=False, ec=DARK, lw=0.9, zorder=3))
axes[0].add_patch(Rectangle((0.05, 0.15), 2.75, 2.15, fill=False, ec=GREY, lw=0.8, ls="--", zorder=3))

# (b) uniform grid: equal cells
for i in range(4):
    for j in range(3):
        axes[1].add_patch(Rectangle((-0.05 + i * 0.75, -0.05 + j * 0.9), 0.75, 0.9, fill=False, ec=GREY,
                                    lw=0.6, zorder=3))

# (c) SAH split: boxes cut where the surface area rule says
axes[2].plot([1.28, 1.28], [0.0, 2.5], color=ORANGE, lw=1.4, zorder=3)
axes[2].add_patch(Rectangle((0.15, 0.25), 1.05, 2.1, fill=False, ec=DARK, lw=0.9, zorder=3))
axes[2].add_patch(Rectangle((1.35, 0.25), 1.45, 2.1, fill=False, ec=DARK, lw=0.9, zorder=3))

# camera views: view A (left) and view B (right), drawn on the top structure row only as sky cones
for ax in axes:
    ax.add_patch(Polygon([(-0.15, 1.2), (3.0, 2.5), (3.0, -0.1)], closed=True, fc=SKY, ec="none", alpha=0.10,
                         zorder=0))
    ax.plot(-0.15, 1.2, marker="^", ms=6, color=DARK, zorder=5)

fig.text(0.5, 0.075, "Record: the BVH-style tree (tinybvh) wins 60.45 % of views, the uniform grid 35.48 %.",
         ha="center", fontsize=6.9, color=DARK)
fig.text(0.5, 0.02,
         "Schematic, not to scale. The same objects, three structures; each camera view keeps the cheapest one.",
         ha="center", fontsize=6.4, color=DARK)
fig.tight_layout(rect=(0, 0.1, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
