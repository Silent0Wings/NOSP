"""Real picture for winner 168: crops of the app's smoke-test screenshot, stacked in one panel.

Source (read only, no re-render): .ignore/package/smoke_stage/feature_168.png (1280 x 720).
Top crop: the info panel. Its numbers are the record's: "18 % faster than per-object frustum
culling (16 % at the careful end), 47 % faster than drawing everything (item 185)". The live
timings on the panel (decide and GPU microseconds, live comparison) are illustrative only, not
the record.
Bottom crop: the scene with the kept groups drawn.

Writes doc/repport/figures/winners/w168_app_screenshot.png (300 dpi, Agg).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
SRC = REPO / ".ignore" / "package" / "smoke_stage" / "feature_168.png"
OUT = Path(__file__).resolve().parents[1] / "w168_app_screenshot.png"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
DARK = "#1F2937"

img = Image.open(SRC).convert("RGB")
top = img.crop((15, 15, 1080, 335))
bottom = img.crop((0, 335, 1280, 720))

h_top = top.height / top.width
h_bot = bottom.height / bottom.width
fig, (a, b) = plt.subplots(2, 1, figsize=(7.0, 4.4),
                           gridspec_kw={"height_ratios": [h_top, h_bot]})
a.imshow(top, interpolation="antialiased")
a.set_title("(a) the app's info panel, smoke test on scene 510, camera path mix_1", fontsize=7.5,
            loc="left", color=DARK)
b.imshow(bottom, interpolation="antialiased")
b.set_title("(b) the scene with winner 168 chosen (normal view, not the debug view)", fontsize=7.5,
            loc="left", color=DARK)
for ax in (a, b):
    ax.axis("off")
fig.subplots_adjust(hspace=0.12, left=0.0, right=1.0, top=0.95, bottom=0.0)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
