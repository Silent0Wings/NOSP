"""Real picture for winner 232: median-view screenshot sheets of four scenes in one panel.

Each sheet has three panels, left to right: the full sort (reference), the method
(arm frustum_level: cell test and per-view stop level), and the difference image.
Nothing is re-rendered here; the four sheets are read and placed side by side.

Sheets (read only):
  playground/_output/232_splat_frustum_cells_view_stop/full/11_quality_bonsai/bonsai/screenshots/
      bonsai_frustum_level_median_view9025_full_arm_difference.png
  playground/_output/232_splat_frustum_cells_view_stop/full/12_quality_truck/truck/screenshots/
      truck_frustum_level_median_view9010_full_arm_difference.png
  playground/_output/232_splat_frustum_cells_view_stop/full/13_quality_garden/garden/screenshots/
      garden_frustum_level_median_view11028_full_arm_difference.png
  playground/_output/232_splat_frustum_cells_view_stop/full/14_quality_stump/stump/screenshots/
      stump_frustum_level_median_view11040_full_arm_difference.png

Numbers in the scene labels (copied from the record, not from the pictures):
  playground/_output/232_splat_frustum_cells_view_stop/full/reports/summary.md
    "Deciding numbers" list: saving vs best constant (6.30, 6.38, 4.14, 6.85 %) and
    worst judged view (30.64, 30.36, 30.45, 30.63 dB) per scene.

Writes doc/repport/figures/winners/w232_real.png (relative to this script's location).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.image import imread  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
SRC = REPO / "playground" / "_output" / "232_splat_frustum_cells_view_stop" / "full"
OUT = HERE.parent / "w232_real.png"

DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7})

SCENES = [
    ("bonsai", "11_quality_bonsai/bonsai/screenshots/bonsai_frustum_level_median_view9025_full_arm_difference.png",
     "bonsai: 6.30 % faster, worst view 30.64 dB"),
    ("truck", "12_quality_truck/truck/screenshots/truck_frustum_level_median_view9010_full_arm_difference.png",
     "truck: 6.38 % faster, worst view 30.36 dB"),
    ("garden", "13_quality_garden/garden/screenshots/garden_frustum_level_median_view11028_full_arm_difference.png",
     "garden: 4.14 % faster, worst view 30.45 dB"),
    ("stump", "14_quality_stump/stump/screenshots/stump_frustum_level_median_view11040_full_arm_difference.png",
     "stump: 6.85 % faster, worst view 30.63 dB"),
]

fig, axes = plt.subplots(2, 2, figsize=(7.0, 3.9))
fig.subplots_adjust(left=0.01, right=0.99, top=0.93, bottom=0.01, wspace=0.06, hspace=0.30)

for ax, (name, rel, label) in zip(axes.ravel(), SCENES):
    img = imread(SRC / rel)
    ax.imshow(img, aspect="auto")
    # thin separators between the three panels of the sheet
    h, w = img.shape[0], img.shape[1]
    for frac in (1 / 3, 2 / 3):
        ax.axvline(w * frac, color="white", lw=0.8)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(label + "\nleft: full sort, middle: frustum_level, right: difference",
                 fontsize=6.6, loc="left", color=DARK, pad=2, linespacing=1.25)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
