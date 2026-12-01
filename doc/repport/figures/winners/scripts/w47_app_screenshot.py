"""Real picture for winner 47 (hybrid global-local split): one app screenshot, labelled.

Source picture (read only, not re-rendered):
  .ignore/package/smoke_stage/feature_47.png
  (its run log, feature_47.log, records a smoke run: menu, winner 47, scene own,
  150 frames, screenshot saved; the smoke run printed SMOKE OK)
The numbers printed on the screenshot come from that smoke run. This picture
does not use them as results; the result numbers are in the result plot.

Only one real picture exists for winner 47 in the record. It is shown as one
labelled panel. Nothing is re-rendered.

Writes doc/repport/figures/winners/w47_app_screenshot.png (300 dpi, white).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
SRC = REPO / ".ignore" / "package" / "smoke_stage" / "feature_47.png"
OUT = REPO / "doc" / "repport" / "figures" / "winners" / "w47_app_screenshot.png"

DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

img = Image.open(SRC).convert("RGB")

fig, ax = plt.subplots(figsize=(7.0, 4.1))
fig.patch.set_facecolor("white")
ax.imshow(img)
ax.set_axis_off()
ax.set_title("Real picture: the app showing winner 47 with idea 61, smoke run, scene own, frame 60 of 240",
             fontsize=8, color=DARK, pad=6)
fig.text(0.01, 0.01, "Source: .ignore/package/smoke_stage/feature_47.png (smoke run log: feature_47.log)",
         fontsize=6.5, color=SLATE, ha="left")

fig.subplots_adjust(left=0.01, right=0.99, top=0.92, bottom=0.06)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print(OUT)
