"""Mechanism schematic for winner 211 (one batched network call for a frame's cache misses).

Writes doc/repport/figures/winners/w211_mechanism.png.

Schematic, not to scale. No measured number is drawn. The only figures in the picture are
words from the record:
  winning_ideas/211_shared_cache_non_blocking_batch/GRADUATION.md, section "Mechanism":
    the frame's misses are collected, at most 16, and sent as one batched GPU call; the answers
    become new cache entries and the masks are used in the same frame.
  winning_ideas/211_shared_cache_non_blocking_batch/configs/many_copies_timed.json: batch budget 16
    (the "at most 16" limit).
  Before (idea 209): one GPU call per answer (GRADUATION.md, Mechanism, "A miss used to cost
    its own GPU call").
Panel (a) geometry is drawn by hand: a camera, a view cone, copies as circles, a stored zone.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Polygon  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, os.pardir, "w211_mechanism.png"))

DARK = "#1F2937"
ORANGE = "#E8701A"
LIGHT_OR = "#FDE2C8"
GREY = "#94A3B8"
LIGHT_GREY = "#E2E8F0"
RED = "#DC2626"
SKY = "#38BDF8"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.4), gridspec_kw={"width_ratios": [1.0, 1.15]})

# ---------------- panel (a): one frame as the method sees it (top view, schematic)
a.set_xlim(-0.5, 10.8)
a.set_ylim(-3.6, 10.2)
a.set_aspect("equal")
a.axis("off")
a.set_title("(a) one frame, top view", fontsize=8, loc="left", color=DARK)

cam = (0.5, 5.0)
a.add_patch(Polygon([cam, (10.4, 9.2), (10.4, 0.8)], closed=True, fc=SKY, alpha=0.18, ec=SKY, lw=0.8, zorder=1))
a.plot(cam[0], cam[1], marker="^", ms=7, color=DARK, zorder=5)
a.text(0.5, 4.2, "camera", ha="center", va="top", fontsize=6.8, color=DARK)

# copies outside the view cone: not looked at, greyed
for (x, y) in [(1.6, 8.9), (2.6, 1.2), (9.6, 9.3), (8.6, 0.3), (5.4, 9.6), (5.0, 0.4)]:
    a.add_patch(Circle((x, y), 0.36, fc=LIGHT_GREY, ec=GREY, lw=0.6, zorder=2))

# misses: no stored zone covers the copy (red)
for (x, y) in [(3.8, 4.1), (6.9, 2.8), (8.8, 7.5), (4.8, 6.6)]:
    a.add_patch(Circle((x, y), 0.36, fc=RED, ec="white", lw=0.5, zorder=3))

# hits: a stored zone covers the copy (orange), zone drawn dashed
for (x, y) in [(3.6, 5.6), (8.0, 6.2), (5.8, 3.9)]:
    a.add_patch(Circle((x, y), 1.25, fc=LIGHT_OR, ec=ORANGE, lw=0.8, ls=(0, (3, 2)), zorder=1.5))
    a.add_patch(Circle((x, y), 0.36, fc=ORANGE, ec="white", lw=0.5, zorder=3))

keys = [
    (ORANGE, "hit: a stored zone covers the eye"),
    (RED, "miss: no entry covers it, sent to the batch"),
    (LIGHT_GREY, "outside the view cone: not looked at"),
]
for i, (c, lab) in enumerate(keys):
    y = -1.0 - i * 1.1
    a.add_patch(Circle((0.2, y), 0.25, fc=c, ec=GREY if c == LIGHT_GREY else "white", lw=0.5))
    a.text(0.7, y, lab, va="center", fontsize=6.6, color=DARK)
a.text(10.6, 10.0, "schematic, not to scale", ha="right", va="center", fontsize=6.6, color=DARK,
       style="italic")

# ---------------- panel (b): the frame's misses, before and now (schematic)
b.set_xlim(0, 10)
b.set_ylim(0, 10)
b.axis("off")
b.set_title("(b) the misses: one call per miss, now one call", fontsize=8, loc="left", color=DARK)


def box(ax, x, y, w, h, text, fc, ec, tc=DARK, fs=6.9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=0.9, zorder=2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc, zorder=3)


# before (209): one call per miss, drawn in sequence
b.text(0.2, 9.1, "before (idea 209): one GPU call per miss", fontsize=6.9, color=DARK, va="center")
for i in range(4):
    box(b, 0.3 + i * 2.1, 7.1, 1.6, 1.2, "call", LIGHT_GREY, GREY)
b.text(8.9, 7.7, "...", fontsize=8, color=DARK, va="center")

# now (211): the frame's misses collected, one batched call
b.text(0.2, 6.0, "now (idea 211): the frame's misses, at most 16", fontsize=6.9, color=DARK, va="center")
b.scatter([0.7 + i * 0.85 for i in range(4)], [4.45] * 4, s=260, color=RED, edgecolor="white",
          linewidth=0.5, zorder=3)
box(b, 3.9, 3.9, 3.5, 1.1, "one batched network\ncall on the GPU", ORANGE, ORANGE, tc="white")
b.annotate("", xy=(3.85, 4.45), xytext=(3.45, 4.45), arrowprops=dict(arrowstyle="-|>", color=DARK, lw=0.9))

box(b, 0.3, 1.9, 3.7, 1.3, "new cache entries", LIGHT_OR, ORANGE)
box(b, 5.6, 1.9, 4.1, 1.3, "same frame: masks used", LIGHT_OR, ORANGE)
b.annotate("", xy=(5.55, 2.55), xytext=(4.05, 2.55), arrowprops=dict(arrowstyle="-|>", color=DARK, lw=0.9))
b.annotate("", xy=(1.5, 3.25), xytext=(1.5, 4.0), arrowprops=dict(arrowstyle="-|>", color=DARK, lw=0.9))
b.annotate("", xy=(7.6, 3.25), xytext=(5.7, 3.9), arrowprops=dict(arrowstyle="-|>", color=DARK, lw=0.9))
b.text(0.2, 0.5, "schematic, not to scale", fontsize=6.6, color=DARK, style="italic", va="center")

fig.tight_layout(w_pad=1.5)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
