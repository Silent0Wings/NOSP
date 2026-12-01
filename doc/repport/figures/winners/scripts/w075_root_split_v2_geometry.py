"""Schematic, not to scale: how 75 picks a root plane for a new view.

Panel A: stored camera views (sphere around the mesh), the query view, its nearest
stored views, and the view ray. Panel B: the mesh's box with the picked root plane
(one of the 153 axis planes) and a few other candidate planes.

No measured number is drawn here. The count of 153 planes comes from
winning_ideas/75_root_split_bvh_index/configs/root.json ("planes": 153).
The sphere, the view positions and the chosen plane are illustrative.

Writes doc/repport/figures/winners/w075_root_split_v2_geometry.png (300 dpi).
"""
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w075_root_split_v2_geometry.png"

DARK, ORANGE, GREY, SLATE = "#1F2937", "#E8701A", "#94A3B8", "#475569"
GREEN, SKY = "#15803D", "#38BDF8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

# ---- stored views: a Fibonacci sphere of directions (illustrative positions)
N = 60
i = np.arange(N) + 0.5
phi = np.arccos(1 - 2 * i / N)
theta = np.pi * (1 + 5 ** 0.5) * i
P = np.stack([np.cos(theta) * np.sin(phi), np.sin(theta) * np.sin(phi), np.cos(phi)], axis=1)

Q_IDX = 7                      # query view (illustrative choice)
q = P[Q_IDX]
d = np.linalg.norm(P - q, axis=1)
d[Q_IDX] = np.inf
K = 3                          # nearest stored views shown (illustrative; the record sets k per mesh)
nn = np.argsort(d)[:K]
others = np.setdiff1d(np.arange(N), np.concatenate([[Q_IDX], nn]))

fig = plt.figure(figsize=(7.0, 3.5))

# ---------------- panel A: stored views around the mesh
ax = fig.add_subplot(1, 2, 1, projection="3d")
ax.set_box_aspect((1, 1, 1))
ax.set_axis_off()
u, v = np.meshgrid(np.linspace(0, 2 * np.pi, 36), np.linspace(0, np.pi, 18))
ax.plot_wireframe(np.cos(u) * np.sin(v), np.sin(u) * np.sin(v), np.cos(v),
                  color=GREY, linewidth=0.25, alpha=0.45)
# mesh stand-in at the centre (a simple blob, schematic)
ub, vb = np.meshgrid(np.linspace(0, 2 * np.pi, 20), np.linspace(0, np.pi, 12))
ax.plot_surface(0.28 * np.cos(ub) * np.sin(vb), 0.22 * np.sin(ub) * np.sin(vb),
                0.26 * np.cos(vb), color="#CBD5E1", alpha=0.95, linewidth=0)
ax.scatter(P[others, 0], P[others, 1], P[others, 2], s=7, color=GREY, depthshade=False)
for j in nn:
    ax.plot([q[0], P[j, 0]], [q[1], P[j, 1]], [q[2], P[j, 2]], color=GREEN, lw=0.8,
            ls="--", alpha=0.9)
ax.scatter(P[nn, 0], P[nn, 1], P[nn, 2], s=22, color=GREEN, edgecolor=DARK,
           linewidth=0.5, depthshade=False)
ax.plot([q[0], 0], [q[1], 0], [q[2], 0], color=SKY, lw=1.1)
ax.scatter([q[0]], [q[1]], [q[2]], s=60, marker="^", color=ORANGE, edgecolor=DARK,
           linewidth=0.6, depthshade=False)
ax.view_init(elev=18, azim=-62)
ax.set_xlim(-1.05, 1.05)
ax.set_ylim(-1.05, 1.05)
ax.set_zlim(-1.05, 1.05)
ax.set_title("A. stored views around the mesh", fontsize=8, color=DARK, pad=0)
handles_a = [
    Line2D([], [], marker="o", ls="", color=GREY, ms=4, label="stored view"),
    Line2D([], [], marker="o", ls="", color=GREEN, mec=DARK, ms=4.5,
           label="nearest stored views"),
    Line2D([], [], marker="^", ls="", color=ORANGE, mec=DARK, ms=5.5, label="query view"),
    Line2D([], [], color=SKY, lw=1.1, label="view ray to the mesh"),
]
ax.legend(handles=handles_a, loc="lower left", bbox_to_anchor=(-0.04, -0.02),
          fontsize=6.2, frameon=False, handlelength=1.4)

# ---------------- panel B: the picked root plane among candidates
bx = fig.add_subplot(1, 2, 2, projection="3d")
bx.set_box_aspect((1, 1, 1))
bx.set_axis_off()
c = np.array([[-0.5, -0.5, -0.5], [0.5, -0.5, -0.5], [0.5, 0.5, -0.5], [-0.5, 0.5, -0.5],
              [-0.5, -0.5, 0.5], [0.5, -0.5, 0.5], [0.5, 0.5, 0.5], [-0.5, 0.5, 0.5]])
edges = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
for a, b in edges:
    bx.plot([c[a, 0], c[b, 0]], [c[a, 1], c[b, 1]], [c[a, 2], c[b, 2]], color=DARK, lw=0.6,
            alpha=0.6)
bx.scatter(0, 0, 0, s=0)  # keeps the axes centred


def axis_plane(axis, pos, color, alpha):
    s = 0.5
    if axis == "x":
        pts = [[pos, -s, -s], [pos, s, -s], [pos, s, s], [pos, -s, s]]
    elif axis == "y":
        pts = [[-s, pos, -s], [s, pos, -s], [s, pos, s], [-s, pos, s]]
    else:
        pts = [[-s, -s, pos], [s, -s, pos], [s, s, pos], [-s, s, pos]]
    poly = Poly3DCollection([pts], facecolor=color, edgecolor=color, alpha=alpha, linewidths=0.4)
    bx.add_collection3d(poly)


axis_plane("x", -0.3, GREY, 0.10)
axis_plane("y", 0.22, GREY, 0.10)
axis_plane("z", -0.12, GREY, 0.10)
axis_plane("x", 0.3, GREY, 0.10)
axis_plane("z", 0.32, ORANGE, 0.50)  # the plane the lookup picks (schematic)
bx.view_init(elev=18, azim=-62)
bx.set_xlim(-0.7, 0.7)
bx.set_ylim(-0.7, 0.7)
bx.set_zlim(-0.7, 0.7)
bx.set_title("B. the picked root plane", fontsize=8, color=DARK, pad=0)
handles_b = [
    Line2D([], [], color=ORANGE, lw=5, alpha=0.6, label="picked root plane"),
    Line2D([], [], color=GREY, lw=5, alpha=0.5, label="other candidates (of 153)"),
]
bx.legend(handles=handles_b, loc="lower right", bbox_to_anchor=(1.02, -0.02),
          fontsize=6.2, frameon=False, handlelength=1.4)

fig.text(0.01, 0.01, "schematic, not to scale: positions and the picked plane are illustrative",
         fontsize=6.5, color=SLATE, ha="left", va="bottom")
fig.subplots_adjust(left=0.01, right=0.99, top=0.92, bottom=0.07, wspace=0.02)
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
