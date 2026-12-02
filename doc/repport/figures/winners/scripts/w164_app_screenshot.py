"""Real picture for idea 164: a screenshot of the app showing the method on one view (not re-rendered).

The screenshot is cropped and shown twice: (a) the text panel of the app, (b) the screen tiles with the
per-tile colours. Nothing is drawn over the screenshot. The numbers printed in it are the app's own
live numbers for one view of one smoke scene: they are illustrative and are NOT the record. The record
numbers are in w164_result_plot.png.

Sources:
  .ignore/package/smoke_stage/feature_164.png (app screenshot, scene "own", frame 60 of 108)
  The record numbers quoted in the text of the screenshot match
  playground/_output/164_tiled_lights_wide_pose_table/full/verdict.json (42 to 44 % and 87 % faster).
Output: doc/repport/figures/winners/w164_app_screenshot.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[5]
SHOT = ROOT / ".ignore" / "package" / "smoke_stage" / "feature_164.png"
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w164_app_screenshot.png"

DARK, SLATE, GREY = "#1F2937", "#475569", "#94A3B8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

img = Image.open(SHOT).convert("RGB")
W, H = img.size  # 1280 x 720 expected

text_panel = img.crop((20, 20, 1075, 375))
tiles = img.crop((270, 378, 1010, 720))

fig = plt.figure(figsize=(7.0, 4.9))
ax_a = fig.add_axes([0.0, 0.53, 1.0, 0.42])
ax_b = fig.add_axes([0.0, 0.0, 1.0, 0.43])
ax_a.imshow(text_panel)
ax_b.imshow(tiles)
for ax in (ax_a, ax_b):
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(GREY)
ax_a.set_title("(a) the app's text panel, one view of the smoke scene (app numbers, illustrative)",
               fontsize=8.2, loc="left", color=DARK)
ax_b.set_title("(b) the screen tiles below the panel, same view (tinted tiles: reached by lights;\nthe panel hides the top of the view, the whole view is in the next figure)",
               fontsize=8.2, loc="left", color=DARK)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "from", SHOT, "size", W, H)
