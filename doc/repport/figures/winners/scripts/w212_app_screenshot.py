"""Real picture for winner 212: the app's own screenshot of the 212 mode, 160 copies, one scene.

The screenshot is copied into one labelled panel, not re-rendered. The numbers printed on the app panel are the
app's live readings and are illustrative (the record numbers are in the tables of the section).

Source (read only): .ignore/package/smoke_stage/feature_212.png (1280 x 720, RGBA, app screen).
The record numbers for this winner come from
  winning_ideas/_output/212_batched_cache_mean_frame/full/07_summary/summary.md
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SRC = os.path.join(REPO, ".ignore", "package", "smoke_stage", "feature_212.png")
OUT = os.path.join(os.path.dirname(HERE), "w212_app_screenshot.png")

DARK = "#1F2937"
SLATE = "#475569"
ORANGE = "#E8701A"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

img = Image.open(SRC).convert("RGB")
w, h = img.size

fig = plt.figure(figsize=(7.0, 4.25))
ax = fig.add_axes([0.0, 0.085, 1.0, 0.83])
ax.imshow(img, interpolation="lanczos")
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color(SLATE)
    s.set_linewidth(0.6)
ax.set_title("App screenshot: the 212 mode, 160 copies, one scene (not a render of the record run)",
             loc="left", fontsize=7.8, color=DARK, pad=4)

fig.text(0.01, 0.03, "The numbers on the panel are the app's live readings and are illustrative. "
                     "Record numbers: the tables of this section.",
         fontsize=6.4, color=SLATE, ha="left", va="bottom")
fig.text(0.01, 0.005, "Orange text on the panel names the chosen method.", fontsize=6.4, color=ORANGE,
         ha="left", va="bottom")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "from", w, "x", h)
