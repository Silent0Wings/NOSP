"""Mechanism picture for winner 212: what a frame's hits and misses look like, and the one batched call.

Panel a is a top-down schematic of the camera view: copies inside a stored zone are hits (the answer is held,
no call); copies outside every zone are misses. Panel b is a schematic timeline: idea 209 waits for each separate
call; idea 212 sends the frame's misses as one batched call and draws the frame.
The picture carries no measured number. It is labelled "schematic, not to scale".

Sources for the mechanism (read only):
  doc/repport/ideas_book/winners/212_batched_cache_mean_frame.tex (Mechanism: 209 sends each miss as its own
    call and the host waits; 212 collects the frame's misses into one batched GPU call, masks used in the frame)
  doc/repport/ideas_book/winners/212_batched_cache_mean_frame.tex (Mechanism figure, fig:w212-1)
  The "at most 16" answers per frame is the app's own rule, shown on the app HUD line
    "answers: 0 this frame (at most 16)" (.ignore/package/smoke_stage/feature_212.png). Only the word "several"
    and a count of four drawn blocks are used here; no number is taken from it.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "w212_mechanism.png")

ORANGE = "#E8701A"
FILL = "#FDE2C8"
RED = "#DC2626"
GREEN = "#15803D"
SKY = "#38BDF8"
GREY = "#94A3B8"
SLATE = "#475569"
DARK = "#1F2937"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.7), gridspec_kw={"width_ratios": [1.0, 1.05]})

# ---------------------------------------------------------------- panel a: view, zones, copies
a.set_xlim(-0.3, 10.2)
a.set_ylim(-0.4, 8.6)
a.set_aspect("equal")
a.axis("off")
a.set_title("(a) one frame, seen from above", loc="left", fontsize=8, color=DARK)

cam = (0.8, 4.0)
apex_far = [(9.7, 7.9), (9.7, 0.1)]
a.add_patch(Polygon([cam, apex_far[0], apex_far[1]], closed=True, fc=SKY, ec=SKY, alpha=0.16, lw=0.6, zorder=0))
a.plot([cam[0], apex_far[0][0]], [cam[1], apex_far[0][1]], color=SKY, lw=0.7, alpha=0.7, zorder=1)
a.plot([cam[0], apex_far[1][0]], [cam[1], apex_far[1][1]], color=SKY, lw=0.7, alpha=0.7, zorder=1)
a.add_patch(Polygon([(cam[0] - 0.28, cam[1] - 0.22), (cam[0] - 0.28, cam[1] + 0.22), (cam[0] + 0.34, cam[1])],
                    closed=True, fc=DARK, ec=DARK, zorder=5))
a.text(cam[0] - 0.3, cam[1] - 0.75, "camera", ha="center", va="top", fontsize=7, color=DARK)
a.text(9.0, -0.2, "view cone", ha="center", va="top", fontsize=7, color=SKY)

# stored zones (dashed) around the hits: a copy inside one is answered from the cache
hits = [(3.4, 5.7), (4.0, 2.5), (6.2, 4.6), (7.8, 6.3)]
misses = [(5.2, 6.8), (6.4, 1.9), (8.6, 3.2)]
hidden = [(1.9, 0.8), (2.6, 7.4)]  # outside the view cone: not drawn

for (x, y) in hits:
    a.add_patch(Circle((x, y), 1.05, fc="none", ec=ORANGE, lw=0.9, ls=(0, (3, 2)), zorder=2))
    a.add_patch(Circle((x, y), 0.26, fc=ORANGE, ec=DARK, lw=0.4, zorder=4))
for (x, y) in misses:
    a.add_patch(Circle((x, y), 0.26, fc="white", ec=RED, lw=1.6, zorder=4))
for (x, y) in hidden:
    a.add_patch(Circle((x, y), 0.26, fc="#E2E8F0", ec=GREY, lw=0.8, zorder=3))

a.text(2.8, 2.6, "stored zone:\nanswer held", ha="right", va="center", fontsize=6.4, color=ORANGE, linespacing=1.05)
a.text(4.9, 8.1, "miss: outside every zone", ha="left", va="center", fontsize=6.4, color=RED)
a.text(1.9, 0.0, "not in view", ha="center", va="top", fontsize=6.2, color=SLATE)

legend_a = [
    Circle((0, 0), 0.2, fc=ORANGE, ec=DARK, lw=0.4),
    Circle((0, 0), 0.2, fc="white", ec=RED, lw=1.4),
    Circle((0, 0), 0.2, fc="#E2E8F0", ec=GREY, lw=0.8),
]
a.legend(handles=legend_a + [plt.Line2D([], [], color=ORANGE, ls=(0, (3, 2)), lw=0.9)],
         labels=["hit: copy in a stored zone, no call", "miss: needs one answer",
                 "outside the view: not drawn", "stored zone"],
         fontsize=6.2, frameon=False, loc="upper left", bbox_to_anchor=(-0.02, -0.02), ncol=2,
         handlelength=1.1, columnspacing=0.8)

# ---------------------------------------------------------------- panel b: calls on a timeline
b.set_xlim(-0.2, 10.4)
b.set_ylim(-0.1, 3.4)
b.axis("off")
b.set_title("(b) the calls in one frame", loc="left", fontsize=8, color=DARK)

# row 1: idea 209, one separate call per miss, the host waits for each
row1 = 2.35
x = 0.0
for i in range(4):
    b.add_patch(Rectangle((x, row1 - 0.33), 1.25, 0.66, fc=GREY, ec=SLATE, lw=0.6, zorder=2))
    b.text(x + 0.62, row1, "call", ha="center", va="center", fontsize=6.5, color="white")
    x += 1.25
    b.add_patch(Rectangle((x, row1 - 0.33), 0.75, 0.66, fc="white", ec=RED, lw=0.8, ls=(0, (3, 2)), zorder=2))
    b.text(x + 0.375, row1, "host\nwaits", ha="center", va="center", fontsize=5.6, color=RED, linespacing=1.0)
    x += 0.75
b.add_patch(Rectangle((x + 0.1, row1 - 0.33), 1.6, 0.66, fc="white", ec=SLATE, lw=0.7, zorder=2))
b.text(x + 0.9, row1, "draw", ha="center", va="center", fontsize=6.5, color=DARK)
b.text(-0.15, row1 + 0.62, "Idea 209: one separate call per miss", ha="left", va="bottom", fontsize=6.8, color=DARK)

# row 2: idea 212, one batched call, then the draw
row2 = 0.75
b.add_patch(Rectangle((0.0, row2 - 0.33), 3.4, 0.66, fc=ORANGE, ec=DARK, lw=0.5, zorder=2))
b.text(1.7, row2, "one batched call", ha="center", va="center", fontsize=6.8, color="white")
b.add_patch(Rectangle((3.5, row2 - 0.33), 1.6, 0.66, fc="white", ec=SLATE, lw=0.7, zorder=2))
b.text(4.3, row2, "draw", ha="center", va="center", fontsize=6.5, color=DARK)
b.text(-0.15, row2 + 0.62, "Idea 212: one batched call per frame", ha="left", va="bottom", fontsize=6.8, color=DARK)

b.text(-0.15, -0.05, "The masks are used in the same frame. Nothing is read back later.",
       ha="left", va="top", fontsize=6.3, color=SLATE)

fig.text(0.01, 0.005, "Schematic, not to scale. No measured value is shown on this picture.",
         fontsize=6.8, color=DARK, ha="left", va="bottom", weight="bold")
fig.tight_layout(rect=(0, 0.05, 1, 1), w_pad=1.2)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
