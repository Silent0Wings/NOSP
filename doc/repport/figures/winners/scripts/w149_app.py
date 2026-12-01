"""Real picture for winner 149: an app screenshot of its smoke run (feature_149.png).

Source file: .ignore/package/smoke_stage/feature_149.png (app HUD: "Shown, not recorded").
Its on-screen figures repeat the record (V3 36.5 / 37.2 / 51.8 % faster than the whole mesh; V2 15.4 / 28.9 / 44.5 %),
see winning_ideas/149_gpu_resident_visibility/GRADUATION.md. The picture is only read, never re-rendered.
Layout: the object region enlarged (top left), the chosen-line title crop (top right), and the readable
text panel (bottom, full width). All three are crops of the same screenshot, in pixel coordinates of the 1280 x 720 file.
Writes: doc/repport/figures/winners/w149_app.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", ".ignore", "package", "smoke_stage", "feature_149.png"))
OUT = os.path.normpath(os.path.join(HERE, "..", "w149_app.png"))
DARK = "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

img = Image.open(SRC).convert("RGB")
OBJ = (390, 372, 580, 462)        # the rendered object, lower part visible under the text panel
TITLE = (15, 688, 660, 716)       # the "CHOSEN: 149 ..." line at the bottom
PANEL = (15, 15, 1080, 368)       # the readable text panel (stops above the object)

fig = plt.figure(figsize=(7.0, 5.0))
gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 1.35], width_ratios=[1.0, 1.7], hspace=0.22, wspace=0.12)
ax_obj = fig.add_subplot(gs[0, 0])
ax_title = fig.add_subplot(gs[0, 1])
ax_panel = fig.add_subplot(gs[1, :])
for ax, box, ttl in ((ax_obj, OBJ, "object, enlarged"), (ax_title, TITLE, "chosen line, bottom of the screen"),
                     (ax_panel, PANEL, "text panel of the app (shown, not recorded)")):
    ax.imshow(img.crop(box), interpolation="nearest")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#94A3B8")
    ax.set_title(ttl, fontsize=7.6, loc="left", color=DARK)
fig.suptitle("App, winner 149 (V3) running on the scene 'own', T100k_1. Screenshot of a smoke run, shown not recorded.",
             fontsize=7.8, x=0.02, ha="left", color=DARK, y=0.995)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
