"""Real picture for winner 56: one app render, labelled.

Source picture (read only, not re-rendered):
  .ignore/package/smoke_stage/feature_157.png  (app smoke run, frame 60 of 6480)
Figures quoted in the picture's own text come from the record:
  winning_ideas/157_*/GRADUATION.md

Writes doc/repport/figures/winners/w157_app.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / ".ignore" / "package" / "smoke_stage" / "feature_157.png"
OUT = Path(__file__).resolve().parents[1] / "w157_app.png"

DARK = "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

img = Image.open(SRC).convert("RGB")
fig, ax = plt.subplots(figsize=(7.0, 4.0))
ax.imshow(img)
ax.set_axis_off()
ax.set_title("Real render: the app with the chosen method (157), smoke run, frame 60 of 6480. "
             "Not a timing.", loc="left", fontsize=7.2, color=DARK)
fig.tight_layout(pad=0.4)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT, img.size)
