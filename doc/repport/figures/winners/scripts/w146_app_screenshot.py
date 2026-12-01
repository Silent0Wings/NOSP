"""Real picture for winner 146: the app's own debug/info panel from the smoke-stage screenshot.

The picture is not re-rendered. It is the existing screenshot, cropped to its top information panel
and framed with a plain label. The text inside the screenshot is the app's own label; the numbers
printed there are the app's recorded values for idea 146 (48.7 to 54.7 % faster than the flat test) and
for the tuned baseline of idea 162, which this section does not measure.

Source (read only): .ignore/package/smoke_stage/feature_146.png  (1280 x 720 app screenshot, smoke stage)

Output: doc/repport/figures/winners/w146_app_screenshot.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
SRC = REPO / ".ignore" / "package" / "smoke_stage" / "feature_146.png"
OUT = HERE.parent / "w146_app_screenshot.png"

DARK, SLATE, GREY = "#1F2937", "#475569", "#94A3B8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

img = Image.open(SRC).convert("RGB")
# info panel: x 15..1080, y 15..355 of the 1280 x 720 screenshot
crop = img.crop((15, 15, 1080, 355))

fig, ax = plt.subplots(figsize=(7.0, 2.75))
ax.imshow(crop, aspect="auto")
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color(GREY)
    s.set_linewidth(0.8)
ax.set_title("Real picture: the app's debug panel for 146 (smoke stage, one light, the shadow pass)",
             fontsize=8, color=DARK, loc="left")
fig.text(0.01, -0.01, "Source: .ignore/package/smoke_stage/feature_146.png (cropped, not re-rendered).",
         fontsize=6.8, color=SLATE, ha="left", va="top")
fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
