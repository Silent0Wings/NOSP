"""Real picture for winner 169: one app frame of the scene, cropped to the 3D scene.

Source image (read only): .ignore/package/smoke_stage/feature_169.png (smoke test frame, scene 510,
recorded camera path mix_1, frame 60 of 500). The text box at the top of that frame shows live
app numbers; those are NOT used here, so only the scene area is cropped. This is the plain view,
not the debug view that colours kept and skipped groups.
Output: figures/winners/w169_real_frame.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
SRC = REPO / ".ignore" / "package" / "smoke_stage" / "feature_169.png"
OUT = HERE.parent / "w169_real_frame.png"

DARK = "#1F2937"
SLATE = "#475569"

img = Image.open(SRC).convert("RGB")
w, h = img.size
crop = img.crop((0, int(h * 0.56), w, h))  # the lower part with the scene only

fig, ax = plt.subplots(figsize=(7.0, 2.3))
ax.imshow(crop)
ax.axis("off")
ax.set_title("Real frame: the scene of 10 objects under one sun, as the app draws it",
             loc="left", fontsize=8.5, color=DARK)
fig.text(0.01, 0.01, "App frame (smoke test, scene 510, recorded camera path). Plain view, not the debug "
         "view. Live numbers in the top box are not shown.",
         fontsize=7.2, color=SLATE, style="italic")
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
