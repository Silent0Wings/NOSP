"""Real picture for winner 180: four rendered frames of the record, one camera view, T100k_1, own path.

Source files (read only, copied from the run; paths are the winning_ideas copies of playground/_output):
  winning_ideas/_output/180_two_layer_prefetch_onion/full/11_shots/screenshots.json (kept, visible, holes per frame)
  winning_ideas/_output/180_two_layer_prefetch_onion/full/11_shots/T100k_1/own/a_v924_whole_hit_f1.png
  .../own/a_v924_v2_hit_f1.png, .../own/a_v924_two160_hit_f1.png, .../own/a_v924_two160_change_f9.png
Counts per frame come from screenshots.json: groups kept / visible parts / visible parts wrongly hidden.
Writes: doc/repport/figures/winners/w180_screenshots.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "..", "winning_ideas", "_output",
                                    "180_two_layer_prefetch_onion", "full", "11_shots", "T100k_1", "own"))
OUT = os.path.normpath(os.path.join(HERE, "..", "w180_screenshots.png"))
DARK = "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

frames = [  # file, label, kept, visible, hidden
    ("a_v924_whole_hit_f1.png", "whole-mesh draw, frame 1 (hit)", 1464, 407, 0),
    ("a_v924_v2_hit_f1.png", "winner 160, V2, frame 1 (hit)", 742, 407, 5),
    ("a_v924_two160_hit_f1.png", "180 two-layer, frame 1 (hit)", 742, 407, 5),
    ("a_v924_two160_change_f9.png", "180 two-layer, frame 9 (zone change)", 735, 400, 3),
]

import numpy as np

# One crop box for all four frames (same box, so the frames stay comparable): the union of the
# bright pixels (the object) over the four frames, plus a fixed margin.
MARGIN = 60
boxes = []
images = []
for fn, _, _, _, _ in frames:
    img = Image.open(os.path.join(REC, fn)).convert("RGB")
    images.append(img)
    gray = np.asarray(img.convert("L"))
    ys, xs = np.where(gray > 25)
    boxes.append((xs.min(), ys.min(), xs.max(), ys.max()))
x0 = max(0, min(b[0] for b in boxes) - MARGIN)
y0 = max(0, min(b[1] for b in boxes) - MARGIN)
x1 = min(images[0].width, max(b[2] for b in boxes) + MARGIN)
y1 = min(images[0].height, max(b[3] for b in boxes) + MARGIN)

fig, axes = plt.subplots(2, 2, figsize=(7.0, 5.4))
for ax, img, (fn, label, kept, vis, hid) in zip(axes.flat, images, frames):
    ax.imshow(img.crop((x0, y0, x1, y1)))
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#94A3B8")
    ax.set_title(label, fontsize=8.2, loc="left", color=DARK)
    ax.set_xlabel(f"groups kept {kept} | visible parts {vis} | wrongly hidden {hid}", fontsize=7.6, color=DARK)
fig.text(0.5, 0.995,
         "Real frames from the record, the same view (924) on mesh T100k_1, own camera path. Shown, not re-rendered.",
         ha="center", va="top", fontsize=7.8, color=DARK)
fig.tight_layout(rect=(0, 0, 1, 0.96), h_pad=1.0, w_pad=0.8)
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
