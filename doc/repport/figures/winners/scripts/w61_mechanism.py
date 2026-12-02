"""Mechanism picture for winner 61 (hybrid root confirm): a schematic, not to scale.

The only numbers in it come from the record:
  winning_ideas/61_hybrid_root_confirm/configs/hybrid.json (levels 2, label depth 3, gate arm H1)
  winning_ideas/_output/61_hybrid_root_confirm/full/10_summary/gate_summary.md (fixed root: axis 1, t 0.4400)
  winning_ideas/_output/61_hybrid_root_confirm/full/state.json (fixed_root axis 1.0, t 0.44)
The blob, camera and split positions are drawn by hand and carry no measured value.

Writes doc/repport/figures/winners/w61_mechanism.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Ellipse, Circle, Rectangle, Polygon, Patch
from matplotlib.lines import Line2D

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
OUT = HERE.parent / "w61_mechanism.png"

cfg = json.loads((REPO / "winning_ideas" / "61_hybrid_root_confirm" / "configs" / "hybrid.json").read_text(encoding="utf-8"))
state = json.loads((REPO / "winning_ideas" / "_output" / "61_hybrid_root_confirm" / "full" / "state.json").read_text(encoding="utf-8"))
root = state["stages"]["choose_root"]["outputs"]["root"]
assert cfg["levels"] == 2 and cfg["label_depth"] == 3 and cfg["gate_arm"] == "H1"
assert root["axis"] == 1 and abs(root["t"] - 0.44) < 1e-6
T_TXT = "t = 0.44"

ORANGE, LIGHT, GREY, DARK, SLATE, SKY, RUST = "#E8701A", "#F4A261", "#94A3B8", "#1F2937", "#475569", "#38BDF8", "#9A3412"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.3, 1]})

# ---------------- (a) the scene as the method sees it (side view, schematic)
a.set_xlim(-0.55, 1.15)
a.set_ylim(-0.42, 1.2)
a.set_aspect("equal")
a.axis("off")
a.set_title("(a) one view, the scene cut by the fixed root", fontsize=7.5, loc="left", color=DARK)

# view cone from the camera (sky), drawn first
cam = (-0.36, 0.62)
cone = Polygon([(cam[0] + 0.08, cam[1] + 0.05), (1.12, 1.18), (1.12, -0.1)], closed=True,
               facecolor=SKY, alpha=0.18, edgecolor="none", zorder=0)
a.add_patch(cone)
a.add_patch(Rectangle((cam[0] - 0.09, cam[1] - 0.05), 0.16, 0.12, facecolor=DARK, edgecolor=DARK, zorder=5))
a.add_patch(Polygon([(cam[0] + 0.07, cam[1] - 0.04), (cam[0] + 0.07, cam[1] + 0.14), (cam[0] + 0.17, cam[1] + 0.05)],
                    closed=True, facecolor=DARK, edgecolor=DARK, zorder=5))
a.text(cam[0] - 0.02, cam[1] + 0.2, "view", fontsize=6.2, ha="center", color=DARK)

# scene box (one view's cell)
a.add_patch(Rectangle((0, 0), 1, 1, fill=False, edgecolor=DARK, linewidth=0.8, zorder=2))

# schematic blob: body and head, the same shape clipped above and below the root
body = Ellipse((0.5, 0.38), 0.72, 0.5, facecolor="#E2E8F0", edgecolor=GREY, linewidth=0.7, zorder=1)
head = Circle((0.44, 0.72), 0.19, facecolor="#E2E8F0", edgecolor=GREY, linewidth=0.7, zorder=1)
for shape in (body, head):
    a.add_patch(shape)
below = Rectangle((-0.1, -0.1), 1.2, 0.54, transform=a.transData)   # y below the root
above = Rectangle((-0.1, 0.44), 1.2, 0.8, transform=a.transData)    # y above the root
body.set_clip_path(below)
head.set_clip_path(above)
body2 = Ellipse((0.5, 0.38), 0.72, 0.5, facecolor=LIGHT, alpha=0.45, edgecolor="none", zorder=1.2)
a.add_patch(body2)
body2.set_clip_path(below)
head2 = Circle((0.44, 0.72), 0.19, facecolor=LIGHT, alpha=0.45, edgecolor="none", zorder=1.2)
a.add_patch(head2)
head2.set_clip_path(above)
body3 = Ellipse((0.5, 0.38), 0.72, 0.5, facecolor=LIGHT, alpha=0.45, edgecolor="none", zorder=1.2)
a.add_patch(body3)
body3.set_clip_path(above)

# fixed root plane: the same for every view (axis 1 is taken as the vertical here)
a.plot([0, 1], [0.44, 0.44], color=RUST, linewidth=1.4, zorder=4)
a.text(1.02, 0.44, "fixed root\n" + T_TXT, fontsize=6.2, va="center", color=RUST)

# splits below the root, predicted by the node network (drawn as dashed cuts)
a.plot([0.66, 0.66], [0.44, 1.0], color=ORANGE, linewidth=1.1, linestyle=(0, (3, 2)), zorder=4)
a.plot([0.3, 0.3], [0.0, 0.44], color=ORANGE, linewidth=1.1, linestyle=(0, (3, 2)), zorder=4)

a.text(0.5, -0.2, "schematic, not to scale", fontsize=6.4, style="italic", ha="center", color=SLATE)
legend_a = [Patch(facecolor=LIGHT, alpha=0.45, label="each side of the root: one split from the network"),
            Patch(facecolor=SKY, alpha=0.3, label="view cone (camera)"),
            Line2D([], [], color=RUST, linewidth=1.4, label="fixed root, same for every view")]
a.legend(handles=legend_a, fontsize=5.6, frameon=False, loc="upper left", bbox_to_anchor=(-0.02, 0.02),
         handlelength=1.4)

# ---------------- (b) the depth-2 tree, root on top
b.set_xlim(-0.05, 1.05)
b.set_ylim(-0.42, 1.2)
b.axis("off")
b.set_title("(b) H1: the depth-2 tree", fontsize=7.5, loc="left", color=DARK)
root_xy, left_xy, right_xy = (0.5, 0.92), (0.25, 0.55), (0.75, 0.55)
for child in (left_xy, right_xy):
    b.plot([root_xy[0], child[0]], [root_xy[1], child[1]], color=SLATE, linewidth=0.8, zorder=1)
leaf_x = [0.12, 0.38, 0.62, 0.88]
for lx, parent in zip(leaf_x, [left_xy, left_xy, right_xy, right_xy]):
    b.plot([parent[0], lx], [parent[1], 0.12], color=SLATE, linewidth=0.8, zorder=1)
b.add_patch(Circle(root_xy, 0.085, facecolor=RUST, edgecolor=RUST, zorder=3))
b.text(root_xy[0] + 0.12, root_xy[1], "fixed root\n" + T_TXT + ", axis 1", fontsize=6.2, va="center", color=RUST)
for cxy in (left_xy, right_xy):
    b.add_patch(Circle(cxy, 0.085, facecolor=LIGHT, edgecolor=ORANGE, linewidth=0.9, zorder=3))
b.text(right_xy[0] + 0.1, right_xy[1] - 0.02, "split from\nthe network", fontsize=6.0, va="center", color=ORANGE)
for lx in leaf_x:
    b.add_patch(Rectangle((lx - 0.05, 0.07), 0.1, 0.1, facecolor="white", edgecolor=DARK, linewidth=0.8, zorder=3))
b.text(0.5, -0.02, "4 leaves: cost counted for each view", fontsize=6.2, ha="center", color=DARK)

b.text(0.5, -0.3, "H0 (control): every split from the network,\nno fixed root", fontsize=6.2,
       ha="center", va="top", color=SLATE)
b.text(0.5, 1.12, "schematic, not to scale", fontsize=6.4, style="italic", ha="center", color=SLATE)

fig.tight_layout(w_pad=1.5)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
