"""Real picture panel for winner 174: two existing app screenshots side by side (not re-rendered).

Inputs (read only):
  doc/repport/ideas_book/assets/renders/174.jpg   app debug view, scene of 40 objects (poster render, 900 x 515)
      (its label is set in doc/repport/ideas_book/winner_poster.tex: renderlabel for id 174)
  .ignore/package/smoke_stage/feature_174.png     app screen, recorded path mix_1, 10 objects (1280 x 720)
      The on-screen numbers in this image are the app's recorded values (items 203, 204) and
      live values, which the app marks as "shown, not recorded".
Writes doc/repport/figures/winners/w174_real.png at 300 dpi.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUT = os.path.join(os.path.dirname(HERE), "w174_real.png")
POSTER = os.path.join(REPO, "doc", "repport", "ideas_book", "assets", "renders", "174.jpg")
SMOKE = os.path.join(REPO, ".ignore", "package", "smoke_stage", "feature_174.png")

DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

a_img = Image.open(POSTER).convert("RGB")
a_img = a_img.crop((0, 14, a_img.width, a_img.height))  # drop the light sliver at the top edge
b_img = Image.open(SMOKE).convert("RGB")

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [900, 1280]})
a.imshow(a_img)
b.imshow(b_img)
for ax in (a, b):
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)

a.set_title("(a) app debug view, 40 objects", loc="left", fontsize=7.8, color=DARK, fontweight="bold")
a.set_xlabel("magenta: groups the table skips or facing away\nyellow: the camera's cell and band",
             fontsize=6.8, color=SLATE, linespacing=1.25)
b.set_title("(b) app screen, recorded path, 10 objects", loc="left", fontsize=7.8, color=DARK,
            fontweight="bold")
b.set_xlabel("chosen method (174) against plain pipeline; HUD numbers as shown in the app",
             fontsize=6.8, color=SLATE, linespacing=1.25)

fig.tight_layout(w_pad=1.0)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
