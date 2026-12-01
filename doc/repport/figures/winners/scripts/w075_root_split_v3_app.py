"""Real picture for idea 75: app screenshot from the smoke test (feature_75.png).

The screenshot is read as is. Its overlay text (percentages, times) is the app's own
live text, illustrative and not the record; the record numbers are in the result plot.
Source: .ignore/package/smoke_stage/feature_75.png (app, 1280 x 720).

Writes doc/repport/figures/winners/w075_root_split_v3_app.png (300 dpi).
"""
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / ".ignore" / "package" / "smoke_stage" / "feature_75.png"
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w075_root_split_v3_app.png"

DARK, SLATE = "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

img = Image.open(SRC).convert("RGB")
fig, ax = plt.subplots(figsize=(7.0, 3.9))
ax.imshow(img)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_visible(False)
ax.set_title("App screenshot: 75 root split with 81 as the timer, frame 60 of 216",
             fontsize=7.5, color=DARK, loc="left")
fig.text(0.01, 0.01,
         "Real render from the app. Overlay numbers are the app's own live text, not the record.",
         fontsize=6.3, color=SLATE, ha="left", va="bottom")
fig.subplots_adjust(left=0.01, right=0.99, top=0.93, bottom=0.06)
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
