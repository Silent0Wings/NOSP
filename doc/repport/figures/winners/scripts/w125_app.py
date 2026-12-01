"""Real picture for idea 125: a crop of the app's own screenshot (no re-render).

Source image (read only): .ignore/package/smoke_stage/feature_125.png
  a GUI smoke run (menu -> 125 -> S10 -> mix_1, 150 frames), taken by the app at 1280 x 720.
  The log that wrote it: .ignore/package/smoke_stage/feature_125.log
The on-screen numbers are the app's live demo numbers (illustrative, not the gated record).
The gated numbers are in winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/10_score/scores.json.
Crop: the top 410 pixels (the info panel and the small scene at its foot).
Output: w125_app.png in winners/.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / ".ignore" / "package" / "smoke_stage" / "feature_125.png"
OUT = Path(__file__).resolve().parents[1] / "w125_app.png"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
DARK = "#1F2937"

img = Image.open(SRC).convert("RGB")
crop = img.crop((0, 0, img.width, 410))

fig, ax = plt.subplots(figsize=(7.0, 2.6))
ax.imshow(crop)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color("#94A3B8")
    s.set_linewidth(0.6)
fig.text(0.01, 0.02, "Real picture: the app's own screenshot (smoke run, 150 frames, cropped). "
         "On-screen numbers are illustrative; the gate numbers are in the record.",
         fontsize=6.8, color=DARK, va="bottom", ha="left")
fig.tight_layout(rect=(0, 0.06, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
