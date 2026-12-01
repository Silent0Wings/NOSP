"""Real picture for winner 171: an app screenshot of its smoke run (feature_171.png), a recorded camera path.

Source file: .ignore/package/smoke_stage/feature_171.png (app HUD: "Shown, not recorded").
The HUD repeats record numbers: 35 % faster than per-object frustum culling at the worst size, 54 to 58 % faster than
drawing everything (winning_ideas/171_scene_visibility_caches_fixed/GRADUATION.md, Evidence line).
The picture is only read, never re-rendered.
Writes: doc/repport/figures/winners/w171_app.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", ".ignore", "package", "smoke_stage", "feature_171.png"))
OUT = os.path.normpath(os.path.join(HERE, "..", "w171_app.png"))
DARK = "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

img = Image.open(SRC).convert("RGB")
fig, ax = plt.subplots(figsize=(7.0, 4.0))
ax.imshow(img)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color("#94A3B8")
ax.set_title("App, winner 171: 6 of 10 objects kept, recorded camera path mix_1. Screenshot of a smoke run, shown not recorded.",
             fontsize=7.2, loc="left", color=DARK)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
