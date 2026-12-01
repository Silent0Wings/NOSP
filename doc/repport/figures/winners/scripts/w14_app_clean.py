"""Clean app picture for winner 14: per-view structure choice.

Source (read only, nothing re-rendered):
  doc/repport/figures/snapshots/app_scene/scene_14_plain.png   (the scene as the winner draws it; the frame is dark)
The cost box at the bottom right is the app's panel "Counted cost per structure, this view (work, not time)": one
bar per structure, bars capped at 300 %, the orange bar is the structure picked for this view. Its place in the
source shot was read by eye: about x 800-1260, y 441-700 (1280 x 720 frame). The left panel is the whole frame with
an orange box at that place; the right panel is the box enlarged, so its text stays readable in print.
For display the picture is contrast-stretched: levels from 24 to 110 (of 255), then gamma 0.75. This is stated in
the footnote. Nothing is measured here; the numbers in the box are the app's live view, not the record.

Writes doc/repport/figures/winners/w14_app_clean.png (300 dpi, white).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
SHOTS = REPO / "doc" / "repport" / "figures" / "snapshots" / "app_scene"
PLAIN = SHOTS / "scene_14_plain.png"
OUT = Path(__file__).resolve().parents[1] / "w14_app_clean.png"

BOX = (800, 441, 1260, 700)  # the cost box, read by eye from the source shot
PAD = 8
LEVEL_LO, LEVEL_HI, GAMMA = 24.0, 110.0, 0.75
ORANGE, SLATE, DARK = "#E8701A", "#475569", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.8})

W_IN = 7.0
WHOLE_W, BOX_W, GAP = 3.55, 3.2, 0.2
TOP = 0.62


def stretch(img):
    a = np.asarray(img.convert("RGB")).astype(float)
    t = np.clip((a - LEVEL_LO) / (LEVEL_HI - LEVEL_LO), 0.0, 1.0) ** GAMMA
    return Image.fromarray((t * 255).round().astype(np.uint8))


plain = Image.open(PLAIN).convert("RGB")
W, H = plain.size
whole = stretch(plain)
bx0, by0, bx1, by1 = BOX
box_img = stretch(plain.crop((bx0 - PAD, by0 - PAD, bx1 + PAD, by1 + PAD)))
bw, bh = box_img.size

whole_h = WHOLE_W * H / W
box_h = BOX_W * bh / bw
fig_h = TOP + max(whole_h, box_h) + 0.5
fig = plt.figure(figsize=(W_IN, fig_h), facecolor="white")


def add_panel(x_in, w_in, h_in, img):
    ax = fig.add_axes([x_in / W_IN, 1 - (TOP + h_in) / fig_h, w_in / W_IN, h_in / fig_h])
    ax.imshow(img, interpolation="bicubic" if img is box_img else "bilinear", aspect="auto")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#94A3B8")
        s.set_linewidth(0.6)
    return ax


x_whole = 0.05
x_box = x_whole + WHOLE_W + GAP
ax_w = add_panel(x_whole, WHOLE_W, whole_h, whole)
ax_w.add_patch(Rectangle((bx0 - PAD, by0 - PAD), bx1 - bx0 + 2 * PAD, by1 - by0 + 2 * PAD,
                         fill=False, edgecolor=ORANGE, linewidth=0.9))
add_panel(x_box, BOX_W, box_h, box_img)

fig.text(x_whole / W_IN, 1 - 0.40 / fig_h, "whole frame (orange box: the cost box)",
         fontsize=7.4, color=DARK, ha="left", va="top")
fig.text(x_box / W_IN, 1 - 0.40 / fig_h, "cost box, enlarged",
         fontsize=7.4, color=DARK, ha="left", va="top")
fig.suptitle("Winner 14: per-view structure choice", fontsize=8.2, x=0.01, ha="left", color=DARK, y=0.985)

note_y = TOP + max(whole_h, box_h) + 0.08
fig.text(0.01, 1 - note_y / fig_h,
         "Cost box: the counted cost of each structure on this view (work, not time), bars capped at 300 %; the highlighted (yellow) bar is the pick.",
         fontsize=6.8, color=DARK, ha="left", va="top")
fig.text(0.01, 1 - (note_y + 0.2) / fig_h,
         "App screenshot of a test run, view 4 of 600. Not a measurement. Contrast raised for display.",
         fontsize=6.8, color=SLATE, ha="left", va="top")
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "box", BOX)
