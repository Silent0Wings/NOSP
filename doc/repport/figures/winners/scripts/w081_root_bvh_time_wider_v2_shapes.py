"""Schematic, not to scale: what 81 adds, the same picker timed on meshes of different shapes.

Six small multiples. Each panel: a simple outline of the mesh (illustrative, not a real mesh),
the default SAH plane (grey, dashed) and the root plane the picker chooses (orange). Below each
outline, a timeline: the lookup first (a small extra cost, drawn to scale against the traversal
only as the record's own number), then the traversal of the chosen tree.

The per-view lookup times are read at run time from the record (read only):
  winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/gate_summary.md
    column "kNN fit and predict per view, ms (81's record, Performance)" for each mesh
  triangle counts from the same table. Mesh names match the 81 record.

The outlines and the plane positions are illustrative. Only the lookup milliseconds are numbers.
Writes doc/repport/figures/winners/w081_root_bvh_time_wider_v2_shapes.png (300 dpi).
"""
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w081_root_bvh_time_wider_v2_shapes.png"
TABLE = ROOT / "winning_ideas" / "_output" / "191_root_bvh_time_wider_turbo_confirm" / "full" / "gate_summary.md"

DARK, ORANGE, GREY, SLATE, LIGHT = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#FFF4EA"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.2})

rec = {}
for line in TABLE.read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) >= 9 and re.fullmatch(r"\d+", cells[1] or "") and re.fullmatch(r"[\d.]+", cells[8] or ""):
        rec[cells[0]] = (int(cells[1]), float(cells[8]))

PICK = [
    ("architecture_db92d31d66a24188a6ce2edf806f36a8", "architecture", "blocky"),
    ("high_depth_complexity", "high depth complexity", "dense"),
    ("clutter_ddc4513b011945ca996952bd1ff3204a", "clutter", "scattered"),
    ("curved_torus", "curved torus", "ring"),
    ("thin_de99909c8ede482dbd0e081936c97247", "thin", "plate"),
    ("lowpoly_9750bf6006a340988972e718f2c262f7", "lowpoly", "faceted"),
]

SHAPES = {
    "blocky": [(0.1, 0.1), (0.9, 0.1), (0.9, 0.55), (0.6, 0.55), (0.6, 0.9), (0.1, 0.9)],
    "dense": [(0.15, 0.2), (0.5, 0.05), (0.85, 0.25), (0.8, 0.8), (0.4, 0.95), (0.1, 0.7)],
    "scattered": [(0.05, 0.6), (0.2, 0.3), (0.45, 0.45), (0.5, 0.15), (0.75, 0.2), (0.95, 0.65), (0.6, 0.9), (0.3, 0.85)],
    "ring": [(0.1, 0.5), (0.3, 0.75), (0.7, 0.75), (0.9, 0.5), (0.7, 0.25), (0.3, 0.25)],
    "plate": [(0.05, 0.4), (0.95, 0.3), (0.95, 0.55), (0.05, 0.65)],
    "faceted": [(0.2, 0.1), (0.85, 0.2), (0.95, 0.7), (0.5, 0.95), (0.1, 0.6)],
}

PICK_X = {"blocky": 0.62, "dense": 0.36, "scattered": 0.28, "ring": 0.68, "plate": 0.72, "faceted": 0.34}

fig, axes = plt.subplots(2, 3, figsize=(7.0, 4.6))
for ax, (key, title, shape) in zip(axes.ravel(), PICK):
    tri, knn = rec[key]
    ax.add_patch(Polygon(SHAPES[shape], closed=True, fc="#F1F5F9", ec=DARK, lw=0.8, zorder=2))
    ax.plot([0.5, 0.5], [0.02, 0.98], color=GREY, lw=0.9, ls="--", zorder=3)
    px = PICK_X[shape]  # illustrative: a different picked plane for each shape, inside the mesh
    ax.plot([px, px], [0.02, 0.98], color=ORANGE, lw=1.6, zorder=4)
    ax.text(0.5, 1.03, "SAH plane", fontsize=5.6, color=SLATE, ha="center")
    ax.text(px, -0.06, "picked", fontsize=5.6, color=ORANGE, ha="center")
    ax.set_xlim(-0.05, 1.05)
    ax.set_ylim(-0.12, 1.12)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_title(f"{title} ({tri:,} triangles)", fontsize=6.6, color=DARK, pad=6)
    # lookup then traversal timeline (not to scale)
    ax.add_patch(Rectangle((0.05, -0.27), 0.14, 0.07, fc=LIGHT, ec=ORANGE, lw=0.7, clip_on=False))
    ax.add_patch(Rectangle((0.19, -0.27), 0.76, 0.07, fc="#E2E8F0", ec=SLATE, lw=0.5, clip_on=False))
    ax.text(0.05, -0.36, f"lookup, {knn:.2f} ms per view", fontsize=4.9, color=ORANGE,
            ha="left", va="center", clip_on=False)
    ax.text(0.57, -0.235, "traversal", fontsize=4.9, color=DARK,
            ha="center", va="center", clip_on=False)

fig.text(0.01, 0.005, "schematic, not to scale: outlines and planes are illustrative; "
         "lookup times are the record's per-view values (Performance)", fontsize=5.8, color=SLATE)
fig.subplots_adjust(left=0.01, right=0.99, top=0.9, bottom=0.2, hspace=0.9, wspace=0.12)
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
