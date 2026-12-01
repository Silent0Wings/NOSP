"""Real picture for winner 09: one app screenshot, in a labelled panel.

Writes doc/repport/figures/winners/w09_app_screenshot.png (relative to this script).

Source image (read only, not re-rendered):
  .ignore/package/smoke_stage/feature_09.png   (app screenshot, scene "own", frame 60 of 240,
                                                 the chosen tree drawn as boxes, level by level)
  .ignore/package/smoke_stage/feature_09.log   (the smoke run that wrote it)
The numbers printed on the screenshot are the app's own live text, not the gate. This picture
adds no number. The gate numbers are in w09_result_plot.png and its record files
(winning_ideas/_output/09_recursive_node_wise_predictor/full/verdict.json and
winning_ideas/_output/59_recursive_node_wise_confirm/full/verdict.json).
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SRC = os.path.join(REPO, ".ignore", "package", "smoke_stage", "feature_09.png")
OUT = os.path.normpath(os.path.join(HERE, "..", "w09_app_screenshot.png"))

DARK = "#1F2937"
SLATE = "#475569"
GREY = "#94A3B8"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

img = Image.open(SRC).convert("RGB")
w, h = img.size

fig, ax = plt.subplots(figsize=(7.0, 4.0))
ax.imshow(img)
ax.set_axis_off()
ax.set_title("Winner 09 in the app: the chosen tree drawn as boxes (app screenshot, not a gate result)",
             fontsize=7.5, color=DARK, loc="left", pad=4)
ax.text(0.0, -0.03, "The text on the screen is the app's live text. Its numbers are illustrative; "
        "the gate numbers are in the other pictures.",
        transform=ax.transAxes, fontsize=6.4, color=SLATE, ha="left", va="top")
for s in ax.spines.values():
    s.set_visible(True)
    s.set_edgecolor(GREY)

fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "from", w, "x", h)
