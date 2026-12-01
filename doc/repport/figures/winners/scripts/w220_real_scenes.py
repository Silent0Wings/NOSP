"""Real picture for winner 220: the median-quality view of each of the four real scenes, stop at 0.03.

Writes doc/repport/figures/winners/w220_real_scenes.png (paths built from this file's location).
Nothing is re-rendered. The four sheets are read with PIL and placed as they are; only the difference
column is multiplied by 8 and clipped to 0 to 255, for display (the title says so).
Each sheet is 1544 x 512 px: full sort (left), stop at 0.03 (middle), difference (right), as the run wrote it.

Sources (read only):
  playground/_output/220_opacity_stop_real_scenes/full/03_quality_bonsai/bonsai/screenshots/
      bonsai_stop_t03_median_view3006_full_arm_difference.png
  .../full/04_quality_truck/truck/screenshots/truck_stop_t03_median_view4040_full_arm_difference.png
  .../full/05_quality_garden/garden/screenshots/garden_stop_t03_median_view4034_full_arm_difference.png
  .../full/06_quality_stump/stump/screenshots/stump_stop_t03_median_view4037_full_arm_difference.png
  "median" is the view the run picked as the median quality (run_flow.py picks["median"]).
  playground/_output/220_opacity_stop_real_scenes/full/reports/summary.md: the 96 of 96 views at 35 dB per scene
  (quoted in the caption only; not drawn on the picture).
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUT = os.path.normpath(os.path.join(HERE, "..", "w220_real_scenes.png"))
SHOTS = os.path.join(REPO, "playground", "_output", "220_opacity_stop_real_scenes", "full")

ORANGE, DARK, SLATE = "#E8701A", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

SCENES = [
    ("Bonsai", "03_quality_bonsai/bonsai/screenshots/bonsai_stop_t03_median_view3006_full_arm_difference.png", "view 3006"),
    ("Truck", "04_quality_truck/truck/screenshots/truck_stop_t03_median_view4040_full_arm_difference.png", "view 4040"),
    ("Garden", "05_quality_garden/garden/screenshots/garden_stop_t03_median_view4034_full_arm_difference.png", "view 4034"),
    ("Stump", "06_quality_stump/stump/screenshots/stump_stop_t03_median_view4037_full_arm_difference.png", "view 4037"),
]
COLS = ["full sort (stop 0.0001)", "stop at 0.03 (method)", "difference x8 (brightened for display)"]
# the difference column is multiplied by a fixed factor for display only (same factor for all four scenes)
DIFF_GAIN = 8.0

fig, axes = plt.subplots(4, 3, figsize=(7.0, 6.9), gridspec_kw={"wspace": 0.03, "hspace": 0.12})
for r, (name, rel, view) in enumerate(SCENES):
    img = np.asarray(Image.open(os.path.join(SHOTS, rel)).convert("RGB"))
    h, w, _ = img.shape
    third = w // 3
    for c in range(3):
        ax = axes[r, c]
        part = img[:, c * third:(c + 1) * third]
        if c == 2:
            part = np.clip(part.astype(np.float32) * DIFF_GAIN, 0, 255).astype(np.uint8)
        ax.imshow(part)
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_visible(False)
        if r == 0:
            ax.set_title(COLS[c], fontsize=7.2, color=DARK, pad=3)
    axes[r, 0].set_ylabel(f"{name}\n{view}", fontsize=7.5, color=DARK, rotation=0, ha="right", va="center", labelpad=6)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
