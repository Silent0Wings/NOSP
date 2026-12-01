"""Clean app picture for winner 125: occlusion live cache.

Sources (read only, nothing re-rendered):
  doc/repport/figures/snapshots/app_scene/scene_125_plain.png   (the scene as the winner draws it; object at about x 605-667, y 338-385)
  doc/repport/figures/snapshots/app_scene/scene_125_debug.png   (the same frame with the debug view: a thin blue line and a label)
The debug line is a wire ring of a stored cache ball, drawn in the app's debug view (kBallLine in
src/features/Feature125LiveCache.cpp). The label reads "cache: hit (ball 0 of 512)".
Panels: the whole frame with a box marking the crop; the crop, enlarged 8 times with LANCZOS and shown without
smoothing; the debug frame, whole, with the same box. The crop box is the bounding box of the pixels that differ
clearly from the background colour (title line left out), plus a 20 % margin on each side.
The figures are app screenshots of a test run, not measurements; the record numbers are in the other pictures of
the section.

Writes doc/repport/figures/winners/w125_app_clean.png (300 dpi, white).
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
PLAIN = SHOTS / "scene_125_plain.png"
DEBUG = SHOTS / "scene_125_debug.png"
OUT = Path(__file__).resolve().parents[1] / "w125_app_clean.png"

TITLE_ROWS = 50
MARGIN = 0.20
UPSCALE = 8
ORANGE, SKY_EDGE, SLATE, DARK = "#E8701A", "#94A3B8", "#475569", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.8})

W_IN = 7.0
# Panel geometry in inches, measured from the top-left of the figure.
WHOLE_W, ENL_W, DEBUG_W, GAP = 2.25, 2.0, 2.25, 0.15
TOP = 0.62


def object_box(img):
    a = np.asarray(img.convert("RGB")).astype(int)
    body = a[: a.shape[0] - TITLE_ROWS]
    border = np.concatenate([body[0], body[-1], body[:, 0], body[:, -1]])
    vals, counts = np.unique(border, axis=0, return_counts=True)
    bg = vals[counts.argmax()]
    ys, xs = np.nonzero(np.abs(body - bg).sum(axis=2) > 30)
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


plain = Image.open(PLAIN).convert("RGB")
debug = Image.open(DEBUG).convert("RGB")
W, H = plain.size
frame_h = H - TITLE_ROWS

x0, y0, x1, y1 = object_box(plain)
px, py = (x1 - x0) * MARGIN, (y1 - y0) * MARGIN
box = (int(x0 - px), int(y0 - py), int(x1 + px + 0.5), int(y1 + py + 0.5))
crop = plain.crop(box)
cw, ch = crop.size
enlarged = crop.resize((cw * UPSCALE, ch * UPSCALE), Image.LANCZOS)

whole = plain.crop((0, 0, W, frame_h))
whole_debug = debug.crop((0, 0, W, frame_h))

whole_h = WHOLE_W * frame_h / W
enl_h = ENL_W * ch / cw
fig_h = TOP + max(whole_h, enl_h) + 0.52

fig = plt.figure(figsize=(W_IN, fig_h), facecolor="white")


def add_panel(x_in, w_in, h_in, img):
    ax = fig.add_axes([x_in / W_IN, 1 - (TOP + h_in) / fig_h, w_in / W_IN, h_in / fig_h])
    ax.imshow(img, interpolation="nearest", aspect="auto")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color(SKY_EDGE)
        s.set_linewidth(0.6)
    return ax


def mark_box(ax, scale_w, scale_h):
    ax.add_patch(Rectangle((box[0], box[1]), box[2] - box[0], box[3] - box[1],
                           fill=False, edgecolor=ORANGE, linewidth=0.9))


def label(x_in, text):
    fig.text(x_in / W_IN, 1 - 0.40 / fig_h, text, fontsize=7.4, color=DARK, ha="left", va="top")


x_whole = 0.05
x_enl = x_whole + WHOLE_W + GAP
x_dbg = x_enl + ENL_W + GAP

ax_w = add_panel(x_whole, WHOLE_W, whole_h, whole)
mark_box(ax_w, WHOLE_W, whole_h)
ax_e = add_panel(x_enl, ENL_W, enl_h, enlarged)
ax_d = add_panel(x_dbg, DEBUG_W, whole_h, whole_debug)
mark_box(ax_d, DEBUG_W, whole_h)

label(x_whole, "whole frame (orange box: crop)")
label(x_enl, "enlarged crop")
label(x_dbg, "debug view, whole frame")

fig.suptitle("Winner 125: occlusion live cache", fontsize=8.2, x=0.01, ha="left", color=DARK, y=0.985)
note_y = TOP + max(whole_h, enl_h) + 0.08
fig.text(0.01, 1 - note_y / fig_h,
         "Debug panel: the thin blue line is a wire ring of a stored cache ball (the camera zone answered from the cache).",
         fontsize=6.8, color=DARK, ha="left", va="top")
fig.text(0.01, 1 - (note_y + 0.2) / fig_h,
         "App screenshot of a test run, frame 60. Not a measurement.",
         fontsize=6.8, color=SLATE, ha="left", va="top")
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "crop", box, "whole frame", (W, frame_h))
