"""Mechanism picture for idea 183: a curved occlusion field on one statue.

Schematic, not to scale. No measured number is drawn. The geometry is a made-up
two-dimensional statue (body, head and a front arm) that is not any mesh in the
record. What it shows follows the run-time description in
winning_ideas/183_curved_occlusion_statues/README.md and GRADUATION.md: the field
reads the camera view, and the draw skips the units the camera cannot see, while
the visible units are kept. The visibility test here is a plain ray test in 2D,
done by this script; it is not the field.
Writes: doc/repport/figures/winners/w183_mechanism.png (next to the scripts folder).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Polygon

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

ORANGE = "#E8701A"
GREY = "#94A3B8"
SKY = "#38BDF8"
DARK = "#1F2937"

HERE = Path(__file__).resolve()
OUT = HERE.parents[1] / "w183_mechanism.png"

CAM = np.array([-3.3, 0.15])
# (centre, radius, number of sample points, units per circle)
PARTS = [
    (np.array([0.0, 0.0]), 1.0, 240, 20),     # body
    (np.array([0.12, 1.22]), 0.40, 96, 8),    # head
    (np.array([-0.78, -0.52]), 0.42, 96, 8),  # front arm, nearest the camera
]


def circle_edges(c, r, n):
    t = np.linspace(0.0, 2.0 * np.pi, n, endpoint=False)
    pts = np.stack([c[0] + r * np.cos(t), c[1] + r * np.sin(t)], axis=1)
    a = pts
    b = np.roll(pts, -1, axis=0)
    mid = 0.5 * (a + b)
    return a, b, mid


def inside(p, c, r):
    return np.linalg.norm(p - c, axis=-1) < r - 1e-9


# gather the union outline: edges of each part that are not inside another part
segs_a, segs_b, segs_mid, segs_normal, segs_unit = [], [], [], [], []
unit_offset = 0
for pi, (c, r, n, units) in enumerate(PARTS):
    a, b, mid = circle_edges(c, r, n)
    keep = np.ones(n, dtype=bool)
    for qi, (c2, r2, _, _) in enumerate(PARTS):
        if qi != pi:
            keep &= ~inside(mid, c2, r2)
    idx = np.arange(n)
    unit = unit_offset + (idx * units) // n
    unit_offset += units
    normal = (mid - c) / np.linalg.norm(mid - c, axis=1, keepdims=True)
    segs_a.append(a[keep])
    segs_b.append(b[keep])
    segs_mid.append(mid[keep])
    segs_normal.append(normal[keep])
    segs_unit.append(unit[keep])

A = np.vstack(segs_a)
B = np.vstack(segs_b)
M = np.vstack(segs_mid)
N = np.vstack(segs_normal)
U = np.concatenate(segs_unit)


def visible_edges(A, B, M, N, cam):
    vis = np.zeros(len(M), dtype=bool)
    d = M - cam  # ray from camera to the edge midpoint
    for i in range(len(M)):
        facing = np.dot(N[i], cam - M[i]) > 0
        if not facing:
            continue
        p = cam
        q = M[i]
        dv = q - p
        f = B - A
        denom = dv[0] * f[:, 1] - dv[1] * f[:, 0]
        ap = A - p
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (ap[:, 0] * f[:, 1] - ap[:, 1] * f[:, 0]) / denom
            s = (ap[:, 0] * dv[1] - ap[:, 1] * dv[0]) / denom
        hit = (np.abs(denom) > 1e-12) & (t > 1e-6) & (t < 0.985) & (s >= 0.0) & (s <= 1.0)
        if not hit.any():
            vis[i] = True
    return vis


vis = visible_edges(A, B, M, N, CAM)

# a unit is drawn when most of its edges are visible
unit_ids = np.unique(U)
unit_visible = {}
for uid in unit_ids:
    sel = U == uid
    unit_visible[uid] = vis[sel].mean() >= 0.5
edge_unit_visible = np.array([unit_visible[u] for u in U])

fig, ax = plt.subplots(figsize=(7.0, 3.5))

# view cone from the camera
cone = Polygon([CAM, (1.9, 2.05), (1.9, -1.75)], closed=True,
               facecolor=SKY, alpha=0.16, edgecolor=SKY, linewidth=0.8, linestyle="--")
ax.add_patch(cone)

# silhouette fill (union of the three parts)
for c, r, n, _ in PARTS:
    t = np.linspace(0, 2 * np.pi, 200)
    ax.fill(c[0] + r * np.cos(t), c[1] + r * np.sin(t), color="#F1F5F9", zorder=1)

# outline edges: kept (orange) and skipped (grey, dashed)
for i in range(len(A)):
    if edge_unit_visible[i]:
        ax.plot([A[i, 0], B[i, 0]], [A[i, 1], B[i, 1]], color=ORANGE,
                linewidth=2.6, solid_capstyle="butt", zorder=3)
    else:
        ax.plot([A[i, 0], B[i, 0]], [A[i, 1], B[i, 1]], color=GREY,
                linewidth=1.6, linestyle=(0, (2, 1.2)), zorder=2)

# camera glyph
ax.plot(CAM[0], CAM[1], marker="s", markersize=7, color=DARK, zorder=4)
ax.text(CAM[0] - 0.12, CAM[1] + 0.2, "camera", ha="left", va="bottom", fontsize=7.6, color=DARK)

ax.text(0.0, -0.05, "statue", ha="center", va="center", fontsize=7.6, color=DARK, zorder=5)
ax.text(-0.78, -0.52, "front arm", ha="center", va="center", fontsize=7.2, color=DARK, zorder=5)
ax.text(1.55, -1.0, "behind the arm:\nnot seen, skipped", ha="left", va="center",
        fontsize=7.2, color="#475569", zorder=5)
ax.text(1.55, 1.45, "view cone", ha="left", va="center", fontsize=7.4, color="#0369A1")

handles = [
    Line2D([0], [0], color=ORANGE, linewidth=2.6, label="visible unit: kept (drawn)"),
    Line2D([0], [0], color=GREY, linewidth=1.6, linestyle=(0, (2, 1.2)),
           label="hidden unit: greyed, skipped"),
    Patch(facecolor=SKY, alpha=0.3, edgecolor=SKY, label="view cone"),
]
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=3,
          frameon=False, fontsize=7.4)

ax.text(-3.55, -1.55, "schematic, not to scale", ha="left", va="bottom",
        fontsize=7.4, style="italic", color="#475569")

ax.set_xlim(-3.6, 2.9)
ax.set_ylim(-1.6, 1.9)
ax.set_aspect("equal")
ax.axis("off")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT, "visible units", int(sum(unit_visible.values())), "of", len(unit_visible))
