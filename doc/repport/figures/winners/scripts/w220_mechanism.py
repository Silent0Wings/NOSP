"""Mechanism schematic for winner 220 (a pixel stops blending once its remaining light is below 0.03).

Writes doc/repport/figures/winners/w220_mechanism.png (paths built from this file's location).

Left: one pixel's ray through splats sorted front to back. Splats the blend reaches are orange;
splats after the stop point are grey (never blended). Right: accumulated opacity along the ray, the
97 % line, and the stop point.

Sources for the numbers that are from the record (read only):
  winning_ideas/220_opacity_stop_real_scenes/GRADUATION.md and README.md: the stop level 0.03 (remaining light),
      which is 97 % opaque; the blend is the only part that shrinks.
  winning_ideas/220_opacity_stop_real_scenes/configs/opacity_stop.json: arm stop_t03 = stop:0.03.
The per-splat opacities below are ILLUSTRATIVE values chosen for the picture. They are not measured and
are not in the record. The picture is a schematic, not to scale, and it carries no measured number.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Ellipse, Polygon  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w220_mechanism.png"))

ORANGE, GREY, DARK, SLATE, RED, SKY = "#E8701A", "#94A3B8", "#1F2937", "#475569", "#DC2626", "#38BDF8"
FILL_OFF = "#E2E8F0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

STOP_REMAINING = 0.03  # record: stop level 0.03 = remaining light below 0.03 (97 % opaque)

# illustrative splats on this pixel's ray, front to back: (depth x, offset y, opacity)
SPLATS = [
    (2.6, 0.25, 0.10),
    (3.4, -0.35, 0.20),
    (4.2, 0.30, 0.35),
    (5.0, -0.20, 0.15),
    (5.8, 0.35, 0.45),
    (6.6, -0.30, 0.50),
    (7.3, 0.20, 0.30),
    (8.0, -0.25, 0.65),
    (8.7, 0.25, 0.70),
    (9.4, -0.20, 0.55),
]

# accumulated opacity and the stop point
remaining = 1.0
acc = []
stop_idx = None
for i, (_, _, a) in enumerate(SPLATS):
    remaining *= (1 - a)
    acc.append(1 - remaining)
    if stop_idx is None and remaining < STOP_REMAINING:
        stop_idx = i
assert stop_idx is not None, "the illustrative splats must reach the stop"

fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1.25, 1]})

# ---------------------------------------------------------------- left: the scene as the pixel sees it
ax.set_xlim(-0.4, 10.4)
ax.set_ylim(-2.1, 2.3)
ax.set_aspect("equal")
ax.axis("off")
cam = (0.4, 0.0)
cone = Polygon([(0.4, 0.0), (10.0, 1.9), (10.0, -1.9)], closed=True, fc=SKY, alpha=0.12, ec=SKY, lw=0.6, zorder=0)
ax.add_patch(cone)
ax.plot([cam[0], 10.0], [0, 0], color=SKY, lw=0.6, alpha=0.7, zorder=1)

# splats that do not cover this pixel (context, light grey)
for x, y, r in ((2.0, 1.25, 0.28), (3.0, -1.1, 0.3), (5.2, 1.3, 0.32), (7.0, -1.25, 0.28), (9.0, 1.2, 0.3)):
    ax.add_patch(Ellipse((x, y), 2 * r * 1.6, 2 * r, fc=FILL_OFF, ec=GREY, lw=0.5, zorder=1))

for i, (x, y, a) in enumerate(SPLATS):
    before_stop = i <= stop_idx
    fc = ORANGE if before_stop else FILL_OFF
    ec = DARK if before_stop else GREY
    ax.add_patch(Ellipse((x, y), 0.85, 0.62, fc=fc, ec=ec, lw=0.6, alpha=0.55 + 0.4 * a if before_stop else 0.9, zorder=3))
    ax.text(x, y, f"{i + 1}", ha="center", va="center", fontsize=6.5, color="white" if before_stop else SLATE, zorder=4)

ax.plot([cam[0], 9.9], [0, 0], color=DARK, lw=1.0, zorder=4)
ax.plot(cam[0], 0, marker="^", ms=6, color=DARK, zorder=5)
ax.text(0.4, -0.45, "camera", ha="center", va="top", fontsize=6.5, color=DARK)
ax.text(1.2, -0.12, "pixel ray", ha="left", va="top", fontsize=6.5, color=DARK)

stop_x = SPLATS[stop_idx][0]
ax.plot([stop_x + 0.52, stop_x + 0.52], [-1.3, 1.45], color=RED, lw=1.0, ls=(0, (3, 2)), zorder=6)
ax.text(stop_x + 0.52, 1.55, "stop", ha="center", va="bottom", fontsize=6.8, color=RED, fontweight="bold")
ax.text(5.2, -1.95, "front to back: blended (orange), after the stop (grey)",
        ha="center", va="bottom", fontsize=6.3, color=DARK)
ax.set_title("(a) one pixel's ray through sorted splats", fontsize=7.8, loc="left", color=DARK)
ax.text(10.35, 2.2, "schematic, not to scale", ha="right", va="top", fontsize=6.6, color=SLATE, style="italic")

# ---------------------------------------------------------------- right: accumulated opacity
xs = list(range(1, len(SPLATS) + 1))
bx.bar(xs, [a for _, _, a in SPLATS], width=0.55, color=FILL_OFF, edgecolor=GREY, lw=0.5, zorder=1,
       label="own opacity of each splat (illustrative)")
bx.plot(xs, acc, color=ORANGE, marker="o", ms=3.5, lw=1.4, zorder=3, label="accumulated opacity")
bx.axhline(1 - STOP_REMAINING, color=RED, lw=0.9, ls=(0, (4, 2)), zorder=2)
bx.text(0.6, 1 - STOP_REMAINING + 0.01, "97 % opaque (remaining light 0.03)",
        ha="left", va="bottom", fontsize=6.2, color=RED)
sx = stop_idx + 1
bx.scatter([sx], [acc[stop_idx]], s=46, color=RED, zorder=5, edgecolor="white", lw=0.6,
           label="stop: blending ends for this pixel")
bx.set_xlim(0.4, len(SPLATS) + 0.6)
bx.set_ylim(0, 1.05)
bx.set_xticks(xs)
bx.set_xlabel("splat, front to back")
bx.set_ylabel("opacity")
bx.set_title("(b) accumulated opacity and the stop", fontsize=7.8, loc="left", color=DARK)
bx.spines["top"].set_visible(False)
bx.spines["right"].set_visible(False)
bx.legend(fontsize=5.9, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)

fig.tight_layout(w_pad=1.2)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "stop after splat", stop_idx + 1, "accumulated", round(acc[stop_idx], 4))
