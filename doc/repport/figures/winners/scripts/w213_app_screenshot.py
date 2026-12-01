"""Real picture for winner 213: a screenshot of the NOSP app running idea 213 (not a record render).

Writes doc/repport/figures/winners/w213_app_screenshot.png (300 dpi).

Source picture: .ignore/package/smoke_stage/feature_213.png (1280 x 720, app screenshot, read with PIL
and shown as it is; not re-rendered). The app's on-screen text (the overlay) is the app's live readout and
is labelled "shown, not recorded" by the app itself. The record numbers in the book are not taken from it.
Source log next to it: .ignore/package/smoke_stage/feature_213.log.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SRC = os.path.join(REPO, ".ignore", "package", "smoke_stage", "feature_213.png")
OUT = os.path.join(os.path.dirname(HERE), "w213_app_screenshot.png")

DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

img = Image.open(SRC).convert("RGB")
w, h = img.size

fig, ax = plt.subplots(figsize=(7.0, 7.0 * h / w + 0.45))
ax.imshow(img)
ax.set_axis_off()
ax.set_title("App screenshot: idea 213 running in the NOSP app (160 copies, nine meshes)",
             fontsize=7.8, loc="left", color=DARK, pad=4)
ax.text(0, h + 18,
        "Own camera path, frame 60. The text on the picture is the app's own readout, shown and not "
        "recorded.", fontsize=6.6, color=SLATE, ha="left", va="top")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
