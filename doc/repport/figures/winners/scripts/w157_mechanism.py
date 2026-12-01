"""Mechanism picture for winner 157: the root plane is one cell of a 21 x 25 table.

Schematic, not to scale. The outline is a simple polygon, not the bunny, and no measured number is drawn.
Numbers the caption cites come from:
  winning_ideas/157_grid_classifier_offset_bins/configs/offset_bins.json   (bin heads, 21 normals, 25 bins)
  winning_ideas/_output/157_grid_classifier_offset_bins/full/verdict.json   (gate text, 21 family-3 normals)

Writes doc/repport/figures/winners/w157_mechanism.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w157_mechanism.png"

ORANGE, GREY, SKY, DARK = "#E8701A", "#94A3B8", "#38BDF8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"width_ratios": [1.1, 1]})

# ---- panel (a): 21 direction normals fanned over the outline, one bin line along the chosen normal
blob = np.array([(0.5, 0.4), (1.3, 0.2), (2.2, 0.5), (2.4, 1.4), (2.1, 2.2), (1.2, 2.4), (0.4, 1.9), (0.3, 1.0)])
a.add_patch(Polygon(blob, closed=True, fc="#E2E8F0", ec=GREY, lw=0.8, zorder=1))
centre = np.array([1.3, 1.3])
angles = np.linspace(-80, 80, 21)  # 21 directions in a 160 degree fan (schematic spacing)
for ang in angles:
    t = np.deg2rad(ang)
    d = np.array([np.cos(t), np.sin(t)])
    a.plot([centre[0], centre[0] + 1.85 * d[0]], [centre[1], centre[1] + 1.85 * d[1]],
           color=GREY, lw=0.5, alpha=0.7, zorder=2)
chosen = angles[13]
t = np.deg2rad(chosen)
d = np.array([np.cos(t), np.sin(t)])
a.plot([centre[0], centre[0] + 1.85 * d[0]], [centre[1], centre[1] + 1.85 * d[1]], color=ORANGE, lw=2.0, zorder=4)
# 25 offset bins along the chosen direction: tick marks
for k in range(25):
    s = -0.9 + k * 0.075
    p = centre + s * d
    perp = np.array([-d[1], d[0]])
    a.plot([p[0] - 0.05 * perp[0], p[0] + 0.05 * perp[0]], [p[1] - 0.05 * perp[1], p[1] + 0.05 * perp[1]],
           color=DARK if k != 12 else ORANGE, lw=0.6 if k != 12 else 1.6, zorder=5)
a.add_patch(plt.Circle(tuple(centre), 0.05, color=DARK, zorder=6))
a.text(centre[0] + 1.95 * d[0], centre[1] + 1.95 * d[1], "chosen\nnormal", fontsize=6.6, color=ORANGE,
       ha="left", va="center")
a.text(-1.0, -0.7, "21 normals (fan)\n25 offset bins along each (ticks)", fontsize=6.4, color=DARK, va="bottom")
a.set_xlim(-1.2, 3.6)
a.set_ylim(-1.2, 3.2)
a.set_aspect("equal")
a.axis("off")
a.set_title("(a) one view: a direction and an offset", loc="left", fontsize=7.8, color=DARK)

# ---- panel (b): the table of cells, one chosen
for r in range(21):
    for c in range(25):
        b.add_patch(Rectangle((c, r), 1, 1, fc="#F8FAFC", ec=GREY, lw=0.25))
b.add_patch(Rectangle((12, 13), 1, 1, fc=ORANGE, ec=DARK, lw=0.8, zorder=3))
b.text(12.5, 11.2, "orange: the chosen\nnormal and bin", ha="center", va="top", fontsize=6.2, color=ORANGE)
b.set_xlim(-2.2, 26)
b.set_ylim(-2.2, 22)
b.set_aspect("equal")
b.axis("off")
b.text(12.5, -1.0, "25 offset bins", ha="center", va="top", fontsize=6.6, color=DARK)
b.text(-0.8, 10.5, "21 normals", ha="right", va="center", rotation=90, fontsize=6.6, color=DARK)
b.set_title("(b) the table the network scores", loc="left", fontsize=7.8, color=DARK)

fig.text(0.5, 0.01,
         "Schematic, not to scale. The outline is a simple shape, not the bunny. The network scores every cell; "
         "the decision picks one.",
         ha="center", fontsize=6.6, color=DARK)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
