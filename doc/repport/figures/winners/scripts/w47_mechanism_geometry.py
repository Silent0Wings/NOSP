"""Mechanism picture for winner 47 (hybrid global-local split). Schematic, not to scale.

Top row: the fully node-wise control (H0). The root plane is picked per view.
Bottom row: the hybrid (H1). One root plane, axis 1 at t = 0.44, is stored once and
used for every view; the node-wise network picks the splits below it.

Numbers from the record (no other number is shown):
- root axis 1 and split position t = 0.44:
  winning_ideas/_output/47_hybrid_global_local_split/full/verdict.json (fixed_root_axis, fixed_root_t)
  and winning_ideas/47_hybrid_global_local_split/configs/hybrid.json
- the H1 root is chosen on the training views only: winning_ideas/47_hybrid_global_local_split/GRADUATION.md
The shapes, the view positions and the split positions are drawn for illustration only.
They carry no measured value.

Writes doc/repport/figures/winners/w47_mechanism_geometry.png (300 dpi, white).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Polygon  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
OUT = REPO / "doc" / "repport" / "figures" / "winners" / "w47_mechanism_geometry.png"

ORANGE = "#E8701A"
GREY = "#94A3B8"
DARK = "#1F2937"
SLATE = "#475569"
SKY = "#38BDF8"
MESH = "#E2E8F0"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

ROOT_T = 0.44  # from the record: axis 1, t = 0.44
CELL = 10.0
ROOT_X = ROOT_T * CELL  # 4.4 in the picture's units

# Illustrative only: per-view positions of the H0 root and the lower splits.
H0_ROOT = [3.1, 5.9, 4.5]
H0_LOW_L = [2.2, 6.6, 4.0]
H0_LOW_R = [7.6, 3.4, 5.6]
H1_LOW_L = [3.0, 6.8, 4.4]
H1_LOW_R = [2.2, 5.5, 7.5]


def blob():
    """A simple closed shape standing in for the mesh (not the bunny's real outline)."""
    th = np.linspace(0, 2 * np.pi, 60, endpoint=False)
    r = 2.6 + 0.45 * np.sin(3 * th) + 0.25 * np.cos(5 * th)
    x = 5.2 + 1.25 * r * np.cos(th)
    y = 4.8 + 0.9 * r * np.sin(th)
    return np.column_stack([x, y])


def draw_cell(ax, root_x, low_l, low_r, hybrid):
    # camera and view cone, from outside the cell on the left
    cam = (-1.4, 5.0)
    ax.add_patch(Polygon([cam, (11.0, 10.8), (11.0, -0.8)], closed=True, facecolor=SKY,
                         alpha=0.18, edgecolor="none", zorder=1))
    ax.add_patch(Polygon(blob(), closed=True, facecolor=MESH, edgecolor=SLATE, lw=0.7, zorder=2))
    ax.add_patch(Polygon([(cam[0] - 0.5, cam[1] - 0.4), (cam[0] - 0.5, cam[1] + 0.4),
                          (cam[0] + 0.2, cam[1])], closed=True, facecolor=DARK, edgecolor=DARK, zorder=5))
    # cell outline
    ax.add_patch(plt.Rectangle((0, 0), CELL, CELL, fill=False, ec=GREY, lw=0.9, zorder=3))
    # lower splits below the root, one per side
    lo_col = ORANGE if hybrid else GREY
    ax.plot([0, root_x], [low_l, low_l], color=lo_col, lw=1.2, ls="--", zorder=4)
    ax.plot([root_x, CELL], [low_r, low_r], color=lo_col, lw=1.2, ls="--", zorder=4)
    # root plane
    if hybrid:
        ax.plot([root_x, root_x], [-0.25, CELL + 0.25], color=ORANGE, lw=2.0, zorder=5)
    else:
        ax.plot([root_x, root_x], [-0.25, CELL + 0.25], color=DARK, lw=1.4, zorder=5)
    ax.set_xlim(-2.6, 11.4)
    ax.set_ylim(-1.2, 11.2)
    ax.set_aspect("equal")
    ax.axis("off")


fig, axes = plt.subplots(2, 3, figsize=(7.0, 4.7))
fig.patch.set_facecolor("white")

for v in range(3):
    draw_cell(axes[0, v], H0_ROOT[v], H0_LOW_L[v], H0_LOW_R[v], hybrid=False)
    draw_cell(axes[1, v], ROOT_X, H1_LOW_L[v], H1_LOW_R[v], hybrid=True)
    axes[0, v].set_title(f"view {v + 1}", fontsize=8, color=DARK, pad=2)

fig.text(0.01, 0.955, "H0, fully node-wise: the root is picked for each view",
         fontsize=8.5, color=DARK, fontweight="bold", ha="left")
fig.text(0.01, 0.485, "H1, hybrid: the same root for every view; the network picks the splits below it",
         fontsize=8.5, color=ORANGE, fontweight="bold", ha="left")
fig.text(0.99, 0.955, "schematic, not to scale", fontsize=7, color=SLATE, ha="right", style="italic")

handles = [
    Line2D([], [], color=ORANGE, lw=2.0, label="fixed root, stored once (H1)"),
    Line2D([], [], color=ORANGE, lw=1.2, ls="--", label="split picked by the network (H1)"),
    Line2D([], [], color=DARK, lw=1.4, label="root picked per view (H0)"),
    Line2D([], [], color=GREY, lw=1.2, ls="--", label="split picked per view (H0)"),
    Patch(facecolor=SKY, alpha=0.3, label="camera view cone"),
    Patch(facecolor=MESH, edgecolor=SLATE, label="mesh (simple stand-in shape)"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7,
           bbox_to_anchor=(0.5, -0.01))

fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.2, hspace=0.42, wspace=0.08)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print(OUT)
