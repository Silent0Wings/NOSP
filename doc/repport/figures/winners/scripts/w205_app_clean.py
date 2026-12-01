"""Clean app picture for winner 205: growth rule (5 % limit).

Source (read only, nothing re-rendered):
  doc/repport/figures/snapshots/app_scene/scene_205_plain.png   (the scene as the winner draws it; the wire boxes are faint)
The crop is the bounding box of the pixels that differ clearly from the background colour (title line left out),
plus a 20 % margin on each side. For display the picture is contrast-stretched: levels from 24 to 90 (of 255), then
gamma 0.75. This is stated in the footnote. The figures are app screenshots of a test run, not measurements; the
record numbers are in the other pictures of the section.

Writes doc/repport/figures/winners/w205_app_clean.png (300 dpi, white).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
SHOTS = REPO / "doc" / "repport" / "figures" / "snapshots" / "app_scene"
PLAIN = SHOTS / "scene_205_plain.png"
OUT = Path(__file__).resolve().parents[1] / "w205_app_clean.png"

TITLE_ROWS = 50
MARGIN = 0.20
LEVEL_LO, LEVEL_HI, GAMMA = 24.0, 90.0, 0.75
DARK, SLATE = "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.8})


def object_box(img):
    a = np.asarray(img.convert("RGB")).astype(int)
    body = a[: a.shape[0] - TITLE_ROWS]
    border = np.concatenate([body[0], body[-1], body[:, 0], body[:, -1]])
    vals, counts = np.unique(border, axis=0, return_counts=True)
    bg = vals[counts.argmax()]
    ys, xs = np.nonzero(np.abs(body - bg).sum(axis=2) > 30)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def stretch(img):
    a = np.asarray(img.convert("RGB")).astype(float)
    t = np.clip((a - LEVEL_LO) / (LEVEL_HI - LEVEL_LO), 0.0, 1.0) ** GAMMA
    return Image.fromarray((t * 255).round().astype(np.uint8))


plain = Image.open(PLAIN).convert("RGB")
W, H = plain.size
x0, y0, x1, y1 = object_box(plain)
px, py = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
box = (int(max(0, x0 - px)), int(max(0, y0 - py)), int(min(W, x1 + px)), int(min(H - TITLE_ROWS, y1 + py)))
crop = stretch(plain.crop(box))
cw, ch = crop.size

fw = 6.6
fh = fw * ch / cw + 0.62
fig = plt.figure(figsize=(fw, fh), facecolor="white")
ax = fig.add_axes([0.01, 0.2 / fh, 0.98, (fw * ch / cw * 0.98) / fh])
ax.imshow(crop, interpolation="bicubic", aspect="auto")
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color("#94A3B8")
fig.text(0.01, 1 - 0.1 / fh, "Winner 205: growth rule (5 % limit): the wire boxes and the mesh",
         fontsize=7.8, color=DARK, ha="left", va="top")
fig.text(0.01, 0.07 / fh, "App screenshot of a test run, frame 60. Not a measurement. Contrast raised for display.",
         fontsize=6.8, color=SLATE, ha="left", va="bottom")
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "crop", box)
