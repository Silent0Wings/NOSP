"""Winner 59 mechanism picture: a schematic of the depth-2 tree the method builds for one view.

This is a SCHEMATIC, not to scale. It contains no measured number.
The geometry follows the record's description (not a measurement):
  - heuristic (baseline): split the longest axis of the box at t = 0.5, then split each
    child's longest axis at its middle
    (source: winning_ideas/59_recursive_node_wise_confirm/GRADUATION.md and
     winning_ideas/59_recursive_node_wise_confirm/configs/flow.yaml, baseline rule)
  - model: a shared node network predicts, for each node, the split axis, position and a
    leaf flag, one tree level at a time (source: winning_ideas/59_recursive_node_wise_confirm/README.md)
The split positions drawn for the model are illustrative only, not output of the network.
The camera feature count (12 values) and node feature count (24 values) come from the
record's CONTRACT and README and are written as text only.

Output: doc/repport/figures/winners/w59_mechanism.png
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Ellipse, Polygon, Patch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT_DIR = ROOT / "doc" / "repport" / "figures" / "winners"
OUT = OUT_DIR / "w59_mechanism.png"

ORANGE = "#E8701A"
GREY = "#94A3B8"
SKY = "#38BDF8"
SLATE = "#475569"
DARK = "#1F2937"
MESH_FILL = "#E2E8F0"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

BOX = (2.2, 1.0, 9.4, 6.2)  # x0, y0, x1, y1 of the scene box (longest axis: x)
MID_X = (BOX[0] + BOX[2]) / 2  # 5.8
MID_Y_LEFT = (BOX[1] + BOX[3]) / 2  # 3.6


def draw_scene(ax):
    # view cone from the camera, drawn first (behind the mesh)
    cam = (1.3, 3.6)
    cone = Polygon([cam, (9.9, 6.9), (9.9, 0.3)], closed=True,
                   facecolor=SKY, alpha=0.14, edgecolor=SKY, linewidth=0.8, zorder=0)
    ax.add_patch(cone)
    # camera glyph
    ax.add_patch(Rectangle((0.6, 3.3), 0.7, 0.6, facecolor=SLATE, edgecolor=SLATE, zorder=3))
    ax.add_patch(Polygon([(1.3, 3.45), (1.3, 4.05), (1.6, 4.25), (1.6, 3.25)], closed=True,
                         facecolor=SLATE, edgecolor=SLATE, zorder=3))
    ax.text(0.95, 2.85, "camera", ha="center", va="top", fontsize=6.8, color=SLATE)
    ax.text(6.2, 6.85, "view cone", ha="center", va="bottom", fontsize=6.8, color="#0369A1")
    # scene box (bounding box of the mesh)
    ax.add_patch(Rectangle((BOX[0], BOX[1]), BOX[2] - BOX[0], BOX[3] - BOX[1],
                           facecolor="none", edgecolor=SLATE, linestyle=":", linewidth=0.8,
                           zorder=1))
    # mesh as simple shapes: a body and a head
    ax.add_patch(Ellipse((5.2, 3.4), 5.4, 3.6, facecolor=MESH_FILL, edgecolor=SLATE,
                         linewidth=0.8, zorder=2))
    ax.add_patch(Ellipse((8.0, 5.3), 1.8, 1.6, facecolor=MESH_FILL, edgecolor=SLATE,
                         linewidth=0.8, zorder=2))


def draw_heuristic(ax):
    ax.plot([MID_X, MID_X], [BOX[1], BOX[3]], color=GREY, linestyle="--", linewidth=1.6,
            zorder=4)
    ax.plot([BOX[0], MID_X], [MID_Y_LEFT, MID_Y_LEFT], color=GREY, linestyle="--",
            linewidth=1.6, zorder=4)
    ax.plot([MID_X, BOX[2]], [MID_Y_LEFT, MID_Y_LEFT], color=GREY, linestyle="--",
            linewidth=1.6, zorder=4)


def draw_model(ax):
    # illustrative split positions (not model output)
    split_y = 4.4
    ax.plot([BOX[0], BOX[2]], [split_y, split_y], color=ORANGE, linewidth=1.8, zorder=5)
    ax.plot([4.6, 4.6], [BOX[1], split_y], color=ORANGE, linewidth=1.8, zorder=5)
    ax.plot([7.4, 7.4], [split_y, BOX[3]], color=ORANGE, linewidth=1.8, zorder=5)


def draw_panel(ax, title, splitter):
    draw_scene(ax)
    splitter(ax)
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.1, 7.3)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=7.8, color=DARK, loc="left", pad=4)
    ax.text(5.0, 0.15, "schematic, not to scale", ha="center", va="bottom", fontsize=6.8,
            color=SLATE, style="italic")


fig, (axl, axr) = plt.subplots(1, 2, figsize=(7.0, 3.5))
draw_panel(axl, "heuristic (baseline)\nsplit the longest axis at the middle", draw_heuristic)
draw_panel(axr, "model\nsplit predicted per node: axis, position, leaf flag", draw_model)

legend_handles = [
    Patch(facecolor=SKY, alpha=0.3, edgecolor=SKY, label="camera view cone"),
    Patch(facecolor=MESH_FILL, edgecolor=SLATE, label="mesh as simple shapes"),
    Line2D([0], [0], color=GREY, linestyle="--", linewidth=1.6, label="heuristic split"),
    Line2D([0], [0], color=ORANGE, linewidth=1.8, label="model split (illustrative)"),
]
fig.legend(handles=legend_handles, loc="lower center", ncol=4, frameon=False,
           fontsize=7.0, bbox_to_anchor=(0.5, -0.01))

fig.subplots_adjust(left=0.01, right=0.99, top=0.86, bottom=0.12, wspace=0.06)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
