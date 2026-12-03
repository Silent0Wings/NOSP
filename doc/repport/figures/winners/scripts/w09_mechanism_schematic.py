"""Mechanism schematic for winner 09 (recursive node-wise predictor). Schematic, not to scale.

Writes doc/repport/figures/winners/w09_mechanism_schematic.png (relative to this script).

Left: a top-down plan of one view's scene box. The camera sits below the box and looks up
into it (sky cone). The heuristic splits the longest axis at its middle (grey, dashed). The
predicted split (orange) is placed by the shared node network for that node.
Right: the depth-2 tree this view builds. One shared step predicts each node's split, once per
tree level. The leaves are where the traversal cost is counted.

No number in this picture is measured. Nothing here is read from a file. The layout is drawn
by hand from the description in:
  winning_ideas/09_recursive_node_wise_predictor/GRADUATION.md  (gate: longest axis, t = 0.5, depth 2)
  winning_ideas/09_recursive_node_wise_predictor/CONTRACT.md    (split per node, one step per level)
  winning_ideas/09_recursive_node_wise_predictor/configs/flow.yaml (4 levels, max 15 nodes)
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle, Ellipse, FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w09_mechanism_schematic.png"))

ORANGE = "#E8701A"
GREY = "#94A3B8"
RED = "#DC2626"
GREEN = "#15803D"
SKY = "#38BDF8"
DARK = "#1F2937"
SLATE = "#475569"
DATA = "#CBD5E1"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"width_ratios": [1.15, 1]})

# ------------------------------------------------------------------ left: plan view of the scene
a.set_xlim(-0.2, 10.2)
a.set_ylim(-3.1, 9.2)
a.set_aspect("equal")
a.axis("off")
a.set_title("one view: the scene box and its split", fontsize=8, color=DARK, pad=4)

# camera and view cone (sky), drawn from below the box
cone = Polygon([(5.0, -2.2), (0.6, 0.0), (9.4, 0.0)], closed=True, facecolor=SKY, alpha=0.18,
               edgecolor=SKY, linewidth=0.8)
a.add_patch(cone)
a.add_patch(Polygon([(4.45, -2.7), (5.55, -2.7), (5.0, -2.05)], closed=True, facecolor=DARK,
                    edgecolor=DARK))
a.text(5.0, -3.0, "camera", ha="center", va="center", fontsize=6.8, color=DARK)

# scene box
a.add_patch(Rectangle((0.8, 0.6), 8.4, 7.2, fill=False, edgecolor=DARK, linewidth=1.0))

# mesh as simple shapes; the left blob is greyed as a part the view does not need here
a.add_patch(Ellipse((3.0, 5.4), 2.6, 2.0, facecolor=DATA, edgecolor=SLATE, linewidth=0.6))
a.add_patch(Ellipse((7.0, 2.8), 2.9, 2.2, facecolor=DATA, edgecolor=SLATE, linewidth=0.6))
a.add_patch(Ellipse((2.2, 2.0), 1.6, 1.3, facecolor="#E2E8F0", edgecolor=GREY, linewidth=0.6,
                    hatch="////"))
a.text(2.2, 2.0, "greyed\npart", ha="center", va="center", fontsize=5.6, color=SLATE)

# heuristic split: longest axis at its middle (grey, dashed)
a.plot([5.0, 5.0], [0.6, 7.8], color=GREY, linewidth=1.4, linestyle=(0, (4, 2)))
a.text(5.1, 8.05, "simple split rule: middle", ha="left", va="bottom", fontsize=6.6, color=SLATE)

# predicted split: the shared network places it (orange)
a.plot([3.5, 3.5], [0.6, 7.8], color=ORANGE, linewidth=1.6)
a.text(3.4, 8.05, "predicted split", ha="right", va="bottom", fontsize=6.6, color=ORANGE)

a.text(5.0, -1.3, "schematic, not to scale", ha="center", va="center", fontsize=6.6,
       color=DARK, style="italic")

# ------------------------------------------------------------------ right: the depth-2 tree
b.set_xlim(-0.2, 10.2)
b.set_ylim(-1.0, 9.2)
b.axis("off")
b.set_title("the tree it builds, one step per level", fontsize=8, color=DARK, pad=4)


def node(ax, x, y, text, color, w=2.3, h=0.9):
    box = FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.04,rounding_size=0.12",
                         facecolor=color, alpha=0.22, edgecolor=color, linewidth=0.9)
    ax.add_patch(box)
    ax.text(x, y, text, ha="center", va="center", fontsize=6.6, color=DARK)


node(b, 5.0, 7.8, "root: split", ORANGE, w=2.8)
node(b, 2.6, 4.9, "left child: split", ORANGE, w=2.8)
node(b, 7.4, 4.9, "right child: split", ORANGE, w=2.8)
b.plot([5.0, 2.6], [7.35, 5.35], color=SLATE, linewidth=0.8)
b.plot([5.0, 7.4], [7.35, 5.35], color=SLATE, linewidth=0.8)

leaves = [(1.4, "leaf"), (3.8, "leaf"), (6.2, "leaf"), (8.6, "leaf")]
for x, t in leaves:
    node(b, x, 1.6, t, GREEN, w=1.7, h=0.8)
for x, parent in ((1.4, 2.6), (3.8, 2.6), (6.2, 7.4), (8.6, 7.4)):
    b.plot([x, parent], [1.6 + 0.4, 4.9 - 0.45], color=SLATE, linewidth=0.8)

b.text(5.0, 0.2, "boxes tested along each leaf are counted (not timed)", ha="center",
       va="center", fontsize=6.4, color=SLATE)

# one shared step, drawn as a box next to the tree
b.text(9.5, 8.1, "one shared\nnetwork step\nper level", ha="right", va="center", fontsize=6.2,
       color=ORANGE)

fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
