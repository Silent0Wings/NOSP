"""Mechanism picture for winner 56: the classifier picks the root split plane per view.

Schematic, not to scale. No measured number is drawn. Numbers the caption cites come from:
  winning_ideas/_output/56_classifier_vs_sah/full/verdict.json  (constant_cell_cap_holdout = 73 candidate cells)
  winning_ideas/56_classifier_vs_sah/configs/classifier.json   (classifier hidden units 40)
  doc/repport/ideas_book/winners/56_classifier_vs_sah.tex       (the mechanism text)

Writes doc/repport/figures/winners/w56_mechanism.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Polygon, Rectangle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w56_mechanism.png"

ORANGE, GREY, SKY, DARK = "#E8701A", "#94A3B8", "#38BDF8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3))
for ax in (a, b):
    ax.set_xlim(-1.6, 3.4)
    ax.set_ylim(-1.2, 3.4)
    ax.set_aspect("equal")
    ax.axis("off")


def scene(ax, title):
    # mesh bounding box (top-down, x across, z up the page)
    ax.add_patch(Rectangle((0, 0), 2.6, 2.6, fc="#F8FAFC", ec=DARK, lw=0.8, zorder=1))
    # a rough mesh silhouette inside the box, shown as a grey blob (schematic)
    blob = [(0.5, 0.4), (1.3, 0.2), (2.2, 0.5), (2.4, 1.4), (2.1, 2.2), (1.2, 2.4), (0.4, 1.9), (0.3, 1.0)]
    ax.add_patch(Polygon(blob, closed=True, fc="#E2E8F0", ec=GREY, lw=0.8, zorder=2))
    # camera at the bottom left with its view cone (sky)
    cam = (-0.9, -0.2)
    cone = [cam, (2.9, -0.2 + 3.0), (2.9, -0.2 - 0.3)]
    ax.add_patch(Polygon(cone, closed=True, fc=SKY, ec="none", alpha=0.18, zorder=0))
    for ang in (-0.5, 0.0, 0.5):
        ax.plot([cam[0], cam[0] + 3.6], [cam[1], cam[1] + 3.6 * ang + 0.4], color=SKY, lw=0.6, alpha=0.7, zorder=0)
    ax.plot(*cam, marker="^", ms=7, color=DARK, zorder=5)
    ax.text(cam[0], cam[1] - 0.35, "camera", ha="center", va="top", fontsize=6.5, color=DARK)
    ax.set_title(title, loc="left", fontsize=8, color=DARK)


# ---- panel (a): candidate planes, classifier pick
scene(a, "(a) one view: candidate root planes")
for x in (0.35, 0.7, 1.05, 1.4, 1.75, 2.1, 2.45):
    a.plot([x, x], [-0.05, 2.65], color=GREY, lw=0.6, ls=":", zorder=3)
a.plot([1.4, 1.4], [-0.05, 2.65], color=ORANGE, lw=2.2, zorder=4)
a.text(1.5, 2.8, "chosen\nroot plane", ha="left", va="bottom", fontsize=6.8, color=ORANGE)
a.text(-1.5, 2.6, "dotted:\nother candidates", ha="left", va="bottom", fontsize=6.5, color=GREY)

# ---- panel (b): the SAH cut against the classifier cut
scene(b, "(b) the root cut: SAH against classifier")
b.plot([1.0, 1.0], [-0.05, 2.65], color=DARK, lw=1.1, ls="--", zorder=4)
b.plot([1.4, 1.4], [-0.05, 2.65], color=ORANGE, lw=2.2, zorder=4)
b.text(1.0, 2.8, "SAH root\n(fixed rule)", ha="right", va="bottom", fontsize=6.6, color=DARK)
b.text(1.4, 2.8, "classifier\nroot", ha="left", va="bottom", fontsize=6.6, color=ORANGE)
arr = FancyArrowPatch((2.5, 1.3), (2.0, 1.3), arrowstyle="-|>", mutation_scale=9, color=DARK, lw=0.8)
b.add_patch(arr)
b.text(2.55, 1.3, "same rays,\ncounted cost", fontsize=6.2, color=DARK, va="center", ha="left")

fig.text(0.5, 0.01,
         "Schematic, not to scale. The classifier scores each candidate plane (73 in the record); the largest score sets the root.",
         ha="center", fontsize=6.6, color=DARK)
fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
