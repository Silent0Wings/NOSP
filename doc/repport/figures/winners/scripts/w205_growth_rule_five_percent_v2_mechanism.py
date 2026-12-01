"""Schematic, not to scale: the growth rule of idea 205 over time.

Left: a top view of moving boxes at two frames; one box grows (orange) as it moves.
Right: the grown box's area over frames (relative, no scale). A dashed line is tau times the area
the box had at its last rebuild. When the area crosses it, the subtree is rebuilt (orange triangle)
and the line resets; otherwise the box is only refitted (grey dots).

Numbers taken from the record and used as text only:
  winning_ideas/205_growth_rule_five_percent/GRADUATION.md: tau 2.5 (the interior value of the
  grid), rebuilds limited to the top five tree levels, engine rule rebuilds the whole tree past
  1.2 times its SAH sum. The motion curve and the frame count are illustrative, not measured.
Writes doc/repport/figures/winners/w205_growth_rule_five_percent_v2_mechanism.png (300 dpi).
"""
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w205_growth_rule_five_percent_v2_mechanism.png"

DARK, ORANGE, GREY, SLATE, LIGHT, RED = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#FFF4EA", "#DC2626"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.2})
TAU = 2.5

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.2), gridspec_kw={"width_ratios": [1.1, 1]})

# ---- left: moving boxes at frame 0 (grey) and frame 20 (dark); one box grows (orange)
starts = [(0.08, 0.6, 0.18, 0.16), (0.42, 0.66, 0.14, 0.14), (0.7, 0.55, 0.18, 0.16),
          (0.18, 0.18, 0.14, 0.14), (0.56, 0.16, 0.16, 0.16)]
ends = [(0.22, 0.52, 0.18, 0.16), (0.36, 0.7, 0.14, 0.14), (0.62, 0.4, 0.18, 0.16),
        (0.3, 0.1, 0.14, 0.14), (0.7, 0.28, 0.16, 0.16)]
for (x, y, w, h) in starts:
    a.add_patch(Rectangle((x, y), w, h, fc="none", ec=GREY, lw=0.8, ls="--", zorder=1))
for (x, y, w, h) in ends[:2] + ends[3:]:
    a.add_patch(Rectangle((x, y), w, h, fc="#F1F5F9", ec=DARK, lw=0.8, zorder=2))
# the box that grows: frame 20 is larger than frame 0
gx, gy, gw, gh = ends[2]
a.add_patch(Rectangle((gx - 0.06, gy - 0.06), gw + 0.12, gh + 0.12, fc=LIGHT, ec=ORANGE,
                      lw=1.4, zorder=3))
a.add_patch(Rectangle((gx, gy), gw, gh, fc="none", ec=GREY, lw=0.8, ls="--", zorder=4))
a.annotate("", xy=(gx + gw / 2, gy + gh / 2), xytext=(starts[2][0] + starts[2][2] / 2, starts[2][1] + starts[2][3] / 2),
           arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=0.9), zorder=5)
a.text(gx + gw / 2, gy + gh + 0.1, "grown box", fontsize=6.2, color=ORANGE, ha="center")
a.text(0.02, 0.97, "frame 0 (dashed) and frame 20 (solid)", fontsize=6.4, color=DARK, va="top")
a.set_xlim(-0.02, 1.02)
a.set_ylim(-0.05, 1.0)
a.set_aspect("equal")
a.set_xticks([])
a.set_yticks([])
for s in a.spines.values():
    s.set_visible(False)
a.set_title("(a) moving boxes, top view", fontsize=7.4, loc="left", color=DARK)

# ---- right: area of the grown box over frames, with its rebuild threshold
frames = np.arange(0, 33)
area = 1.0 + 0.09 * frames + 0.004 * frames ** 2
area = area / area[0]
last_rebuild = area[0]
rebuild_frames = []
refit_frames = []
threshold = TAU * last_rebuild
traj = []
for f in frames:
    traj.append(area[f])
    if area[f] > threshold:
        rebuild_frames.append((f, area[f]))
        last_rebuild = area[f]
        threshold = TAU * last_rebuild
    else:
        refit_frames.append((f, area[f]))
traj = np.array(traj)
b.plot(frames, traj, color=DARK, lw=1.1, zorder=3)
thr_line = []
th = TAU * area[0]
lr = area[0]
for f in frames:
    thr_line.append(th)
    if area[f] > th:
        lr = area[f]
        th = TAU * lr
b.step(frames, thr_line, where="post", color=ORANGE, lw=1.0, ls="--", zorder=2)
for f, v in refit_frames:
    b.plot(f, v, "o", ms=2.6, color=GREY, zorder=4)
for f, v in rebuild_frames:
    b.plot(f, v, "^", ms=5.0, color=ORANGE, mec=DARK, mew=0.4, zorder=5)
b.text(20.5, TAU * area[0] + 0.08, f"tau = {TAU} times the area at the last rebuild",
       fontsize=6.0, color=ORANGE)
b.legend(handles=[
    Line2D([], [], marker="o", ls="", color=GREY, ms=3, label="refit only"),
    Line2D([], [], marker="^", ls="", color=ORANGE, mec=DARK, ms=5, label="subtree rebuilt"),
], loc="upper left", fontsize=6.0, frameon=False, handlelength=1.2)
b.set_xlabel("frame", color=DARK)
b.set_ylabel("box area (relative, no scale)", color=DARK)
b.set_yticks([])
for s in ("top", "right"):
    b.spines[s].set_visible(False)
for s in ("left", "bottom"):
    b.spines[s].set_color(GREY)
b.tick_params(colors=SLATE)
b.set_title("(b) when the grown box is rebuilt", fontsize=7.4, loc="left", color=DARK)

fig.text(0.01, 0.01, "schematic, not to scale: box motion and the area curve are illustrative; "
         "tau = 2.5 is the record's value", fontsize=5.9, color=SLATE)
fig.tight_layout(w_pad=1.5, rect=(0, 0.04, 1, 1))
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "rebuilds", [f for f, _ in rebuild_frames])
