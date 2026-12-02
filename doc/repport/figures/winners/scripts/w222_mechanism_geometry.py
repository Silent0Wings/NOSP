"""Mechanism picture for winner 222: the stored atlas grid against the small 2 x 32 sine network.

Writes ../w222_mechanism_geometry.png (300 dpi, white background). Takes no arguments.
Schematic, not to scale, except the two file sizes at the bottom, which are drawn to scale.

Numbers (all copied from the record or derived from its file layout):
  winning_ideas/_output/222_sine_field_small_file/full/07_gate/summary.md   section 1: the sine file 5448 bytes,
      the atlas file 1879140 bytes, 345 times smaller
  winning_ideas/222_sine_field_small_file/README.md                          the 2 x 32 network, the file sizes
  playground/218_sine_field_timed/configs/timed.json                         "hidden": [32, 32]
  playground/218_sine_field_timed/scripts/export_sine.py                     the forward pass (h1, h2, o, f, tau),
      inputs 7, the file header (68 bytes) and the parameter layout: W0 7 x 32, b0 32, W1 32 x 32, b1 32, W2 32,
      b2 1 = 1345 numbers; 68 + 1345 x 4 = 5448 bytes, which matches the record's sine file size.
The atlas is drawn as a stored grid of values (owner's description); its grid size is not in the record, so no
count of its cells is drawn.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, Polygon, Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w222_mechanism_geometry.png"))

ORANGE = "#E8701A"
LIGHT = "#FDE2C8"
GREY = "#94A3B8"
LIGHT_GREY = "#E2E8F0"
SLATE = "#475569"
DARK = "#1F2937"
RED = "#DC2626"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

# file sizes from 07_gate/summary.md (section 1); the sine size also matches the header and layout (see docstring)
ATLAS_BYTES = 1879140
SINE_BYTES = 5448
HEADER_BYTES = 68
SINE_NUMBERS = 224 + 32 + 1024 + 32 + 32 + 1  # W0, b0, W1, b1, W2, b2 for H = 32, 7 inputs
assert HEADER_BYTES + 4 * SINE_NUMBERS == SINE_BYTES

fig = plt.figure(figsize=(7.0, 5.6))
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, 100)
ax.set_ylim(0, 80)
ax.set_aspect("equal")
ax.axis("off")

# ---- panel 1: the statue as simple shapes, cut into cells (x 6..26, y 38..72)
ax.text(16, 78, "1. the statue, cut into cells", ha="center", fontsize=7.6, color=DARK, fontweight="bold")
ax.add_patch(Rectangle((6, 38), 20, 34, fill=False, ec=GREY, lw=0.6, zorder=0))
for k in range(1, 5):
    ax.plot([6 + 4 * k, 6 + 4 * k], [38, 72], color=GREY, lw=0.4, zorder=0)
for k in range(1, 5):
    ax.plot([6, 26], [38 + 6.8 * k, 38 + 6.8 * k], color=GREY, lw=0.4, zorder=0)
# cells of a stick statue: V visible (drawn), H hidden (skipped by the draw), . empty (no statue)
CELLS = [
    ". . V . .",
    ". . V . .",
    ". V V V .",
    ". V V H .",
    ". V H V .",
]
for r, row in enumerate(CELLS):
    for c, k in enumerate(row.split()):
        if k == ".":
            continue
        fc, ec = (LIGHT, ORANGE) if k == "V" else (GREY, GREY)
        ax.add_patch(Rectangle((6 + 4 * c, 72 - 6.8 * (r + 1)), 4, 6.8, fc=fc, ec=ec, lw=0.8,
                               alpha=1.0 if k == "V" else 0.7, zorder=2))
ax.text(16, 33.2, "each cell: visible or hidden (schematic)", ha="center", fontsize=6.6, color=DARK)

# ---- panel 2: the atlas, a stored grid of values (x 38..65.6, y 42.4..70)
ax.text(51.8, 78, "2. atlas: a stored grid", ha="center", fontsize=7.6, color=DARK, fontweight="bold")
for r in range(6):
    for c in range(6):
        x0 = 38 + 4.6 * c
        y0 = 65.4 - 4.6 * r
        ax.add_patch(Rectangle((x0, y0), 4.6, 4.6, fc="white", ec=ORANGE, lw=0.6, zorder=2))
        ax.text(x0 + 2.3, y0 + 2.3, "v", ha="center", va="center", fontsize=5.5, color=SLATE, zorder=3)
ax.text(51.8, 37.2, "one stored value per cell", ha="center", fontsize=6.6, color=DARK)
ax.text(51.8, 34.0, f"file: {ATLAS_BYTES} bytes", ha="center", fontsize=6.9, color=SLATE)

# ---- panel 3: the sine network, a formula with its numbers (x 70..99)
ax.text(84.5, 78, "3. sine network 2 x 32", ha="center", fontsize=7.6, color=DARK, fontweight="bold")
lines = [
    "inputs: 7 numbers",
    "h1 = sin(w0 (W0 x + b0))",
    "h2 = sin(w0 (W1 h1 + b1))",
    "o = W2 h2 + b2",
    "f = a (omega . x) + b - o",
    "cell drawn when f >= tau",
    "(w0, a, b, tau: header numbers)",
    "",
    "parameters:",
    "224 + 32 + 1024 + 32 + 32 + 1",
    f"= {SINE_NUMBERS} numbers",
]
y = 70.0
for t in lines:
    ax.text(70.5, y, t, ha="left", va="center", fontsize=6.3, color=DARK, family="DejaVu Sans Mono")
    y -= 3.2
ax.text(84.5, 33.0, "replaces the atlas, same cells", ha="center", fontsize=6.6, color=DARK)

# arrow from the statue cells to the stored grid
ax.add_patch(FancyArrowPatch((27.5, 55), (36.5, 55), arrowstyle="-|>", mutation_scale=9, color=SLATE, lw=0.9))

# key (visual swatches), placed under panel 3
ax.add_patch(Rectangle((6, 27.0), 2.6, 1.8, fc=LIGHT, ec=ORANGE, lw=0.6))
ax.text(9.5, 27.9, "visible cell", va="center", fontsize=6.3, color=DARK)
ax.add_patch(Rectangle((6, 23.6), 2.6, 1.8, fc=GREY, ec=GREY, lw=0.6, alpha=0.7))
ax.text(9.5, 24.5, "hidden, skipped by the draw", va="center", fontsize=6.3, color=DARK)

# ---- bottom: file sizes, drawn to scale
ax.text(6, 14.6, "file size, drawn to scale", ha="left", fontsize=7.4, color=DARK, fontweight="bold")
BAR_X0, BAR_W = 30, 66
ax.add_patch(Rectangle((BAR_X0, 8.6), BAR_W, 3.0, fc=GREY, ec="none", zorder=2))
ax.text(BAR_X0 - 1.0, 10.1, f"atlas {ATLAS_BYTES} bytes", ha="right", va="center", fontsize=6.8, color=DARK)
sine_w = BAR_W * SINE_BYTES / ATLAS_BYTES
ax.add_patch(Rectangle((BAR_X0, 3.4), sine_w, 3.0, fc=ORANGE, ec="none", zorder=2))
ax.text(BAR_X0 - 1.0, 4.9, f"sine {SINE_BYTES} bytes", ha="right", va="center", fontsize=6.8, color=DARK)
ax.text(BAR_X0 + sine_w + 1.2, 4.9, "345 times smaller", ha="left", va="center",
        fontsize=6.8, color=ORANGE, fontweight="bold")
ax.text(6, 0.9, f"sine file = {HEADER_BYTES}-byte header + {SINE_NUMBERS} numbers x 4 bytes = {SINE_BYTES} bytes",
        ha="left", va="center", fontsize=6.2, color=SLATE)

ax.text(99, 74.6, "schematic, not to scale (except the file sizes)", ha="right", va="center",
        fontsize=6.4, color=RED, fontweight="bold")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
