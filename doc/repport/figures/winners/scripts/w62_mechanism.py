"""Mechanism picture for winner 62: idea 56's classifier is read, not retrained; the rays move.

Schematic, not to scale. No measured number is drawn. Numbers the caption cites come from:
  winning_ideas/_output/62_classifier_rejittered_rays/full/verdict.json  (jitter seeds 1 to 4; 972 gate views)
  winning_ideas/62_classifier_rejittered_rays/configs/rejitter.json      (jitter seeds)

Writes doc/repport/figures/winners/w62_mechanism.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w62_mechanism.png"

ORANGE, GREY, SKY, DARK = "#E8701A", "#94A3B8", "#38BDF8", "#1F2937"
JIT_COLS = ["#15803D", "#38BDF8", "#9A3412", "#A855F7"]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

rng = np.random.default_rng(7)  # only sets where the schematic dots fall; no record value


def scene(ax, title):
    ax.set_xlim(-1.6, 3.4)
    ax.set_ylim(-1.2, 3.4)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((0, 0), 2.6, 2.6, fc="#F8FAFC", ec=DARK, lw=0.8, zorder=1))
    blob = [(0.5, 0.4), (1.3, 0.2), (2.2, 0.5), (2.4, 1.4), (2.1, 2.2), (1.2, 2.4), (0.4, 1.9), (0.3, 1.0)]
    ax.add_patch(Polygon(blob, closed=True, fc="#E2E8F0", ec=GREY, lw=0.8, zorder=2))
    cam = (-1.3, 1.3)
    ax.add_patch(Polygon([cam, (2.9, 3.6), (2.9, -1.0)], closed=True, fc=SKY, ec="none", alpha=0.16, zorder=3))
    ax.plot(*cam, marker="^", ms=7, color=DARK, zorder=5)
    ax.text(cam[0], cam[1] - 0.35, "camera", ha="center", va="top", fontsize=6.5, color=DARK)
    ax.set_title(title, loc="left", fontsize=8, color=DARK)


# panel (a): the label grid and the four moved ray sets, over the same pick
a = plt.subplot(1, 2, 1)
scene(a, "(a) the rays move, the pick does not")
a.plot([1.4, 1.4], [-0.05, 2.65], color=ORANGE, lw=2.2, zorder=4)
a.text(1.5, 2.75, "pick of idea 56\n(read, not retrained)", ha="left", va="bottom", fontsize=6.6, color=ORANGE)
# idea 56's label grid: grey ring dots
gx = np.linspace(0.25, 2.3, 6)
gy = np.linspace(0.3, 2.3, 5)
for x in gx:
    for y in gy:
        a.add_patch(plt.Circle((x, y), 0.045, fc="none", ec=GREY, lw=0.6, zorder=3))
# four jitter seeds: small offsets of the same grid
for k, col in enumerate(JIT_COLS):
    dx, dy = rng.uniform(-0.1, 0.1, 2)
    for x in gx:
        for y in gy:
            a.plot(x + dx + 0.02 * k, y + dy, "o", ms=2.2, color=col, zorder=4)
a.text(-1.5, -1.0, "grey rings: idea 56's own rays (jitter 0)\ncoloured: new rays, jitter seeds 1 to 4",
       fontsize=6.2, color=DARK, va="bottom", ha="left")

# panel (b): the three trees counted on the same new rays
b = plt.subplot(1, 2, 2)
scene(b, "(b) three trees, counted on the same rays")
b.plot([1.4, 1.4], [-0.05, 2.65], color=ORANGE, lw=2.2, zorder=4, label="classifier")
b.plot([1.0, 1.0], [-0.05, 2.65], color=DARK, lw=1.1, ls="--", zorder=4, label="SAH")
b.plot([0.7, 0.7], [-0.05, 2.65], color=GREY, lw=1.1, ls=":", zorder=4, label="best fixed cell")
b.text(0.45, 2.75, "fixed\ncell", ha="right", va="bottom", fontsize=6.4, color=DARK)
b.text(1.0, 2.75, "SAH", ha="center", va="bottom", fontsize=6.4, color=DARK)
b.text(1.5, 2.75, "classifier", ha="left", va="bottom", fontsize=6.4, color=ORANGE)
b.text(-1.5, -1.0, "gated: the classifier tree against\nSAH and the best fixed cell, per seed",
       fontsize=6.2, color=DARK, va="bottom", ha="left")

fig = plt.gcf()
fig.text(0.5, 0.01,
         "Schematic, not to scale. Nothing is retrained: the same root picks are counted on rays idea 56 never used.",
         ha="center", fontsize=6.6, color=DARK)
fig.set_size_inches(7.0, 3.3)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
