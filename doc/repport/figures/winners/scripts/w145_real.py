"""Real picture for winner 145: one app screenshot (smoke run, debug view), cropped, not re-rendered.

Source file: .ignore/package/smoke_stage/feature_145.png (the only real picture found for 145; no PNG
under winning_ideas/_output/145_*, playground/_output/145_*, or doc/repport/figures/snapshots/).
The on-screen text quotes the record: 145 is 15.5 to 28.6 % faster than drawing the whole mesh
(gate_summary.md). The frame timings on screen are from that one smoke frame, not the record.

Writes doc/repport/figures/winners/w145_real.png (300 dpi, white, bbox tight).
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SRC = os.path.join(REPO, ".ignore", "package", "smoke_stage", "feature_145.png")
OUT = os.path.normpath(os.path.join(HERE, "..", "w145_real.png"))

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
DARK = "#1F2937"
SLATE = "#475569"

img = Image.open(SRC).convert("RGB")
w, h = img.size
crop = img.crop((0, 0, w, min(h, 420)))  # HUD and the mesh; the empty lower part is left out

fig, ax = plt.subplots(figsize=(7.0, 2.6))
ax.imshow(crop)
ax.axis("off")
ax.set_title("app screenshot (smoke run): one mesh, T100k_1, debug view with the recorded numbers",
             fontsize=7.6, loc="left", color=DARK, pad=3)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
