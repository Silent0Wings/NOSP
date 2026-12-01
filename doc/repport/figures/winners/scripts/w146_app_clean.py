"""Clean app picture for winner 146: shadow-caster table, one light (with 162).

Source (read only, nothing re-rendered):
  doc/repport/figures/snapshots/app_scene/scene_146_plain.png   (the scene as the winner draws it, no text panel)
  doc/repport/figures/snapshots/app_scene/scene_146_debug.png   (the same scene with the method's debug view)
The crop box is the bounding box of the pixels that differ from the background colour (the bottom 50 rows,
where the title line sits, are left out), plus a margin of 8 %, and at least 240 x 180 pixels. The same box is
used for both panels when a debug view is shown. The figures are app screenshots of a test run, not measurements;
the record numbers are in the other pictures of the section.

Writes doc/repport/figures/winners/w146_app_clean.png (300 dpi, white).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
SHOTS = REPO / "doc" / "repport" / "figures" / "snapshots" / "app_scene"
PLAIN = SHOTS / "scene_146_plain.png"
DEBUG = SHOTS / "scene_146_debug.png"
OUT = Path(__file__).resolve().parents[1] / "w146_app_clean.png"

TITLE_ROWS = 50
MARGIN = 0.15
MIN_W, MIN_H = 240, 180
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


def crop_box(boxes, size):
    W, H = size[0], size[1] - TITLE_ROWS  # keep the title line out
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes)
    y1 = max(b[3] for b in boxes)
    mx, my = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
    x0, x1, y0, y1 = x0 - mx, x1 + mx, y0 - my, y1 + my
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w = min(max(x1 - x0, MIN_W), W)
    h = min(max(y1 - y0, MIN_H), H)
    left = int(round(max(0, min(cx - w / 2, W - w))))
    top = int(round(max(0, min(cy - h / 2, H - h))))
    return (left, top, left + int(round(w)), top + int(round(h)))


plain = Image.open(PLAIN).convert("RGB")
shots = [plain]
boxes = [object_box(plain)]
if DEBUG is not None:
    dbg = Image.open(DEBUG).convert("RGB")
    shots.append(dbg)
    boxes.append(object_box(dbg))
box = crop_box(boxes, plain.size)
crops = [s.crop(box) for s in shots]
cw, ch = crops[0].size
aspect = ch / cw

if len(crops) == 1:
    fw = 4.2
    fh = fw * aspect + 0.7
    fig, ax = plt.subplots(figsize=(fw, fh))
    ax.imshow(crops[0], interpolation="bicubic", aspect="auto")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#94A3B8")
    ax.set_title("Winner 146: shadow-caster table, one light (with 162)", fontsize=7.8, loc="left", color=DARK, pad=3)
    fig.subplots_adjust(left=0.02, right=0.98, top=1 - 0.38 / fh, bottom=0.3 / fh)
else:
    fw = 7.0
    fh = 0.75 + (fw / 2 - 0.15) * aspect
    fig, axes = plt.subplots(1, 2, figsize=(fw, fh))
    titles = ["as drawn", "debug view: what the method keeps or skips"]
    for ax, img, t in zip(axes, crops, titles):
        ax.imshow(img, interpolation="bicubic", aspect="auto")
        ax.set_xticks([])
        ax.set_yticks([])
        for s in ax.spines.values():
            s.set_color("#94A3B8")
        ax.set_title(t, fontsize=7.6, loc="left", color=DARK, pad=3)
    fig.suptitle("Winner 146: shadow-caster table, one light (with 162)", fontsize=8.2, x=0.01, ha="left", color=DARK, y=0.995)
    fig.subplots_adjust(left=0.01, right=0.99, top=1 - 0.6 / fh, bottom=0.3 / fh, wspace=0.08)

fig.text(0.01, 0.01, "App screenshot of a test run, frame 60. Not a measurement.",
         fontsize=6.8, color=SLATE, ha="left", va="bottom")
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "crop", box)
