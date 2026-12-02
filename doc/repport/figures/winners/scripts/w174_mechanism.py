"""Schematic (not to scale) of winner 174: stored table bucket lookup and one GPU bin pass.

No measured numbers are drawn. The picture shows the mechanism described in
  winning_ideas/174_scene_table_gpu_bins_pass/README.md (compute pass, visibility rule: a group's bins
  in order, then its tail) and the stored table of winner 168 (table lookup per object).
  Source for the mechanism text: winning_ideas/174_scene_table_gpu_bins_pass/GRADUATION.md and README.md.
Writes doc/repport/figures/winners/w174_mechanism.png at 300 dpi.
"""
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle, Wedge, FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "w174_mechanism.png")

ORANGE = "#E8701A"
DARK = "#1F2937"
SLATE = "#475569"
GREY = "#94A3B8"
LIGHTGREY = "#E2E8F0"
SKY = "#38BDF8"
GREEN = "#15803D"
RED = "#DC2626"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig = plt.figure(figsize=(7.0, 4.6))
gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 0.78], hspace=0.28, wspace=0.12)
ax_top = fig.add_subplot(gs[0, 0])
ax_tab = fig.add_subplot(gs[0, 1])
ax_gpu = fig.add_subplot(gs[1, :])

# ---------------------------------------------------------------- A: scene from above
ax = ax_top
ax.set_xlim(-0.2, 10.2)
ax.set_ylim(-0.9, 10.6)
ax.set_aspect("equal")
ax.axis("off")
ax.set_title("(a) scene from above, camera view cone", loc="left", fontsize=7.8,
             color=DARK, fontweight="bold")

# camera and view cone (sky)
cam = (5.0, 0.6)
heading = 90
ax.add_patch(Wedge(cam, 9.6, heading - 22, heading + 22, fc=SKY, alpha=0.14, ec=SKY, lw=0.8, zorder=1))
ax.plot([cam[0], cam[0] - 4.1], [cam[1], 9.9], color=SKY, lw=0.7, ls="--", zorder=2)
ax.plot([cam[0], cam[0] + 4.1], [cam[1], 9.9], color=SKY, lw=0.7, ls="--", zorder=2)
ax.plot(*cam, marker="^", ms=7, color=DARK, zorder=6)
ax.text(cam[0] + 0.35, cam[1] - 0.25, "camera", fontsize=6.8, color=DARK, va="center")

# groups of objects in bands, some facing the camera (kept), some away (skipped, grey)
groups = [
    # x, y, kept
    (2.0, 3.0, False), (3.2, 2.7, False), (7.9, 2.9, False),
    (4.6, 4.2, True), (5.9, 4.6, True), (3.8, 6.1, True),
    (6.6, 6.6, True), (2.2, 7.4, False), (8.2, 7.9, True),
    (5.0, 8.7, True),
]
for x, y, kept in groups:
    if kept:
        ax.add_patch(Rectangle((x - 0.45, y - 0.3), 0.9, 0.6, fc=ORANGE, ec=DARK, lw=0.6, zorder=4))
        # a little normal arrow pointing toward the camera
        ax.annotate("", xy=(x, y - 0.55), xytext=(x, y - 0.1),
                    arrowprops=dict(arrowstyle="-|>", color=GREEN, lw=0.9, mutation_scale=6), zorder=5)
    else:
        ax.add_patch(Rectangle((x - 0.45, y - 0.3), 0.9, 0.6, fc=LIGHTGREY, ec=GREY, lw=0.6,
                               ls="--", zorder=3))
        ax.annotate("", xy=(x, y + 0.55), xytext=(x, y + 0.1),
                    arrowprops=dict(arrowstyle="-|>", color=GREY, lw=0.9, mutation_scale=6), zorder=5)

ax.text(2.0, 1.9, "facing away:\ngreyed, skipped", fontsize=6.6, color=SLATE, ha="center", va="center")
ax.text(5.0, 9.9, "inside the view cone:\nkept for the bin test", fontsize=6.6, color=DARK,
        ha="center", va="center")
ax.text(0.0, -0.6, "schematic, not to scale", fontsize=6.4, color=SLATE, style="italic", ha="left")

# ---------------------------------------------------------------- B: table bucket lookup
ax = ax_tab
ax.set_xlim(-0.2, 10.2)
ax.set_ylim(-1.2, 10.6)
ax.set_aspect("equal")
ax.axis("off")
ax.set_title("(b) stored table: bucket lookup", loc="left", fontsize=7.8,
             color=DARK, fontweight="bold")

# 4 x 4 grid of camera-direction buckets (left part of the panel)
cell = 1.75
x0, y0 = 0.6, 2.2
for i in range(4):
    for j in range(4):
        hit = (i == 2 and j == 1)
        ax.add_patch(Rectangle((x0 + i * cell, y0 + j * cell), cell, cell,
                               fc=ORANGE if hit else "#FFF7ED", ec=GREY, lw=0.6, zorder=2))
ax.text(x0 + 4 * cell / 2, y0 + 4 * cell + 0.35, "camera direction buckets", ha="center",
        fontsize=6.8, color=DARK)
bx, by = x0 + 2.5 * cell, y0 + 1.5 * cell
ax.plot(bx, by, marker="o", ms=4, color=DARK, zorder=6)
ax.text(x0 + 4 * cell + 0.25, by, "camera's\nbucket", fontsize=6.4, color=DARK, ha="left", va="center")

# arrow from the bucket down to the stored row of the object
ax.annotate("", xy=(bx, 1.45), xytext=(bx, y0 + 1.5 * cell - 0.15),
            arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=0.9, mutation_scale=8), zorder=5)
# the stored row: one cell per bin of the group, the orange ones are the bins to test on the GPU
for k in range(6):
    ax.add_patch(Rectangle((0.6 + k * 1.05, 0.55), 0.85, 0.7,
                           fc=ORANGE if k in (0, 2, 3, 5) else LIGHTGREY,
                           ec=DARK if k in (0, 2, 3, 5) else GREY, lw=0.5, zorder=4))
ax.text(0.6, -0.45, "stored row for this object: one entry per bin", fontsize=6.4, color=SLATE, ha="left")

# ---------------------------------------------------------------- C: GPU pass band
ax = ax_gpu
ax.set_xlim(0, 20)
ax.set_ylim(-0.4, 6.6)
ax.axis("off")
ax.set_title("(c) one GPU pass: each group's bins tested in order, one draw command written per kept entry",
             loc="left", fontsize=7.8, color=DARK, fontweight="bold")

labels = ["group 1", "group 2", "group 3", "group 4"]
# 1 = bin faces the camera (kept, green); 0 = faces away (grey, skipped)
bins = [
    [1, 1, 0, 0, 0, 1, 0, 0],
    [0, 0, 0, 1, 1, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [1, 0, 1, 1, 0, 0, 1, 1],
]
for r, (lab, row) in enumerate(zip(labels, bins)):
    y = 4.4 - r * 1.05
    ax.text(0.3, y + 0.25, lab, fontsize=6.8, color=DARK, va="center")
    for c, v in enumerate(row):
        xx = 2.6 + c * 0.95
        if v:
            ax.add_patch(FancyBboxPatch((xx, y), 0.75, 0.5, boxstyle="round,pad=0.0,rounding_size=0.06",
                                        fc=GREEN, ec=DARK, lw=0.5, zorder=3))
        else:
            ax.add_patch(FancyBboxPatch((xx, y), 0.75, 0.5, boxstyle="round,pad=0.0,rounding_size=0.06",
                                        fc=LIGHTGREY, ec=GREY, lw=0.5, ls="--", zorder=3))

# arrow to command strip
ax.annotate("", xy=(11.4, 2.65), xytext=(10.4, 2.65),
            arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=1.0, mutation_scale=9))
ax.text(11.7, 3.5, "one GPU pass", fontsize=6.6, color=DARK, ha="left", va="bottom")
# draw command strip: one written command per green bin; skipped bins write nothing
cmd = [1] * sum(sum(r) for r in bins)  # one command per kept (green) bin, in order: 10 here
for k, v in enumerate(cmd):
    xx = 11.7 + k * 0.56
    if v:
        ax.add_patch(Rectangle((xx, 2.4), 0.46, 0.8, fc=GREEN, ec=DARK, lw=0.5, zorder=3))
    else:
        ax.add_patch(Rectangle((xx, 2.4), 0.46, 0.8, fc="white", ec=GREY, lw=0.5, ls="--", zorder=3))
ax.text(11.7, 2.25, "one command per green bin, in order;\ngrey bins write nothing",
        fontsize=6.4, color=DARK, ha="left", va="top")
ax.text(0.3, 0.0, "schematic, not to scale; green = bin faces the camera, grey = facing away",
        fontsize=6.4, color=SLATE, style="italic", ha="left")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
