"""Real picture for winner 231 (splat, single onion cache): screenshot sheets of four scenes.

Each sheet is one rendered frame of the reference and the onion arm, plus the difference,
side by side (1544 x 512 px). The sheet shown per scene is the onion arm's median view
(the file name carries "onion_median"). Panel order (full sort, onion, difference) is set by
playground/231_splat_single_onion_cache/scripts/run_flow.py, function that calls _three_panels
(FULL, arm, BAD_LEVEL) for each screenshot. The pictures are not re-rendered here.

Sources:
  playground/_output/231_splat_single_onion_cache/full/11_quality_bonsai/bonsai/screenshots/
      bonsai_onion_median_view7025_full_arm_difference.png
  playground/_output/231_splat_single_onion_cache/full/12_quality_truck/truck/screenshots/
      truck_onion_median_view7006_full_arm_difference.png
  playground/_output/231_splat_single_onion_cache/full/13_quality_garden/garden/screenshots/
      garden_onion_median_view8006_full_arm_difference.png
  playground/_output/231_splat_single_onion_cache/full/14_quality_stump/stump/screenshots/
      stump_onion_median_view8004_full_arm_difference.png
  The median view number is in the file name, as recorded by the quality pass.

Output: doc/repport/figures/winners/w231_real_sheets.png (relative to this script).
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUT = os.path.normpath(os.path.join(HERE, "..", "w231_real_sheets.png"))
SHOTS = os.path.join(ROOT, "playground", "_output", "231_splat_single_onion_cache", "full")

DARK, SLATE = "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

scenes = [
    ("bonsai", "11_quality_bonsai", "bonsai_onion_median_view7025_full_arm_difference.png", "view 7025"),
    ("truck", "12_quality_truck", "truck_onion_median_view7006_full_arm_difference.png", "view 7006"),
    ("garden", "13_quality_garden", "garden_onion_median_view8006_full_arm_difference.png", "view 8006"),
    ("stump", "14_quality_stump", "stump_onion_median_view8004_full_arm_difference.png", "view 8004"),
]

fig, axes = plt.subplots(2, 2, figsize=(7.0, 3.7))
for ax, (scene, folder, fname, view) in zip(axes.flat, scenes):
    path = os.path.join(SHOTS, folder, scene, "screenshots", fname)
    img = np.asarray(Image.open(path).convert("RGB"))
    ax.imshow(img)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"{scene} (onion, median {view})", fontsize=7.6, loc="left", color=DARK, pad=3)
    # panel labels inside the sheet, top of each third
    w = img.shape[1] / 3.0
    for k, lab in enumerate(["full sort", "onion (231)", "difference"]):
        ax.text(w * k + 6, img.shape[0] - 8, lab, fontsize=6.2, color="white", va="bottom", ha="left",
                bbox=dict(facecolor=DARK, alpha=0.55, edgecolor="none", pad=1.5))

fig.text(0.01, 0.005, "Recorded screenshots from the quality pass, shown at reduced size. "
         "Not re-rendered.", fontsize=5.8, color=SLATE, ha="left", va="bottom")
fig.tight_layout(rect=(0, 0.03, 1, 1), h_pad=0.4, w_pad=0.8)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
