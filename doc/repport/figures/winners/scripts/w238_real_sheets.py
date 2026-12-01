"""Real picture for winner 238: the median judged view of each of the four scenes.

Each sheet is a screenshot made by the full run (not re-rendered here). Left to right in each
sheet: the full sort (reference), the method (arm frustum_level, 28 dB floor), and the
difference between them. The sheets are 1544 by 512 px.

Sources (screenshot files, read only):
  playground/_output/238_splat_view_stop_floor_28/full/11_quality_bonsai/bonsai/screenshots/
      bonsai_frustum_level_median_view11010_full_arm_difference.png
  playground/_output/238_splat_view_stop_floor_28/full/12_quality_truck/truck/screenshots/
      truck_frustum_level_median_view11023_full_arm_difference.png
  playground/_output/238_splat_view_stop_floor_28/full/13_quality_garden/garden/screenshots/
      garden_frustum_level_median_view9004_full_arm_difference.png
  playground/_output/238_splat_view_stop_floor_28/full/14_quality_stump/stump/screenshots/
      stump_frustum_level_median_view9018_full_arm_difference.png
Median view PSNR of frustum_level (dB), from the record:
  playground/_output/238_splat_view_stop_floor_28/full/reports/summary.md
  (section "Quality given up and memory used", row "bonsai frustum_level", "truck frustum_level",
   "garden frustum_level", "stump frustum_level": median view 31.18, 32.04, 29.51, 30.36 dB)
The run's own review sheets are listed in the same summary.md ("Pictures to read before any result
is accepted"). They are not used here.

Writes doc/repport/figures/winners/w238_real_sheets.png (300 dpi, white background).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
SHOTS = ROOT / "playground" / "_output" / "238_splat_view_stop_floor_28" / "full"
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w238_real_sheets.png"

DARK, SLATE = "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

SHEETS = [  # scene, median PSNR of frustum_level (dB, summary.md), file
    ("bonsai", "31.18",
     SHOTS / "11_quality_bonsai" / "bonsai" / "screenshots"
     / "bonsai_frustum_level_median_view11010_full_arm_difference.png"),
    ("truck", "32.04",
     SHOTS / "12_quality_truck" / "truck" / "screenshots"
     / "truck_frustum_level_median_view11023_full_arm_difference.png"),
    ("garden", "29.51",
     SHOTS / "13_quality_garden" / "garden" / "screenshots"
     / "garden_frustum_level_median_view9004_full_arm_difference.png"),
    ("stump", "30.36",
     SHOTS / "14_quality_stump" / "stump" / "screenshots"
     / "stump_frustum_level_median_view9018_full_arm_difference.png"),
]

fig, axes = plt.subplots(2, 2, figsize=(7.0, 2.75), gridspec_kw={"hspace": 0.36, "wspace": 0.06})
PANEL_LABELS = ["full", "method", "difference"]
for ax, (scene, psnr, path) in zip(axes.ravel(), SHEETS):
    img = np.asarray(Image.open(path).convert("RGB"))
    h, w = img.shape[:2]
    ax.imshow(img)
    third = w / 3.0
    for k, lab in enumerate(PANEL_LABELS):
        ax.text(third * k + 6, 14, lab, fontsize=6.0, color=DARK, ha="left", va="top",
                bbox=dict(fc="white", ec="none", alpha=0.8, pad=1.2))
    ax.set_title(f"{scene}: median judged view, {psnr} dB", fontsize=7.4, loc="left", color=DARK, pad=2)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#94A3B8")
        s.set_linewidth(0.6)

fig.text(0.5, 0.005,
         "Screenshots from the full run, not re-rendered. Each sheet: one view, three panels (full sort, "
         "method frustum_level, difference). PSNR: median judged view of frustum_level.",
         ha="center", va="bottom", fontsize=6.0, color=SLATE)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
