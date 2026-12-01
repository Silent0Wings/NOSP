"""Result plot for idea 183 (curved occlusion field on large statues), Silent.

Every number is from the record, read only:
  winning_ideas/_output/183_curved_occlusion_statues/full/gate_summary.md
    - "per mesh" table: triangles; ratio field / whole (worst seed, median over
      108 held-out views); 95 % bootstrap upper end of that ratio.
    - "Reported arms" table: stored mask / whole and widened stored mask / whole
      (worst seed). These arms are timed and reported, never gated.
  The "faster by" figures in the paper table are 100 minus these ratios (idea 183
  GRADUATION.md and the gate summary agree).
The whole-mesh draw is the baseline, ratio 1.0. Lower is faster.
Writes: doc/repport/figures/winners/w183_result.png (next to the scripts folder).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

ORANGE = "#E8701A"
GREY = "#94A3B8"
LIGHT_GREY = "#CBD5E1"
DARK = "#1F2937"

HERE = Path(__file__).resolve()
OUT = HERE.parents[1] / "w183_result.png"

MESHES = [
    "Armadillo\n345,944 tris",
    "Happy Buddha\n1,087,474 tris",
    "Lucy copy\n2,449,662 tris",
    "Thai Statue copy\n2,479,962 tris",
    "Dragon\n871,414 tris",
]
# gate_summary.md, per mesh table, column "ratio (worst seed)" and "upper end"
FIELD = np.array([0.800, 0.756, 0.834, 0.807, 0.799])
FIELD_UPPER = np.array([0.817, 0.777, 0.852, 0.822, 0.819])
# gate_summary.md, "Reported arms" table, worst seed
WIDENED = np.array([0.631, 0.534, 0.589, 0.561, 0.553])
STORED = np.array([0.579, 0.457, 0.446, 0.425, 0.482])

fig, ax = plt.subplots(figsize=(7.0, 3.6))
x = np.arange(len(MESHES))
w = 0.26

b_stored = ax.bar(x - w, STORED, w, color=LIGHT_GREY, edgecolor=GREY, linewidth=0.6)
b_wide = ax.bar(x, WIDENED, w, color=GREY, edgecolor=GREY, linewidth=0.6)
b_field = ax.bar(x + w, FIELD, w, color=ORANGE, edgecolor=ORANGE, linewidth=0.6)

# 95 % upper end of the field ratio: short dark tick at the top of the field bar
for xi, up in zip(x + w, FIELD_UPPER):
    ax.plot([xi - w * 0.35, xi + w * 0.35], [up, up], color=DARK, linewidth=1.2)

for xi, v, up in zip(x + w, FIELD, FIELD_UPPER):
    ax.text(xi, up + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=6.8,
            color=ORANGE, fontweight="bold")
for xi, v in zip(x, WIDENED):
    ax.text(xi, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=6.8, color=DARK)
for xi, v in zip(x - w, STORED):
    ax.text(xi, v + 0.012, f"{v:.3f}", ha="center", va="bottom", fontsize=6.8, color=DARK)

# baseline: the whole-mesh draw, ratio 1.0
ax.axhline(1.0, color=DARK, linestyle="--", linewidth=1.1)
ax.text(len(MESHES) - 0.45, 1.015, "whole-mesh draw = 1.0 (baseline)",
        ha="right", va="bottom", fontsize=7.5, color=DARK)

ax.set_ylim(0, 1.16)
ax.set_xlim(-0.6, len(MESHES) - 0.4)
ax.set_xticks(x)
ax.set_xticklabels(MESHES, fontsize=7.2)
ax.set_ylabel("frame time / whole-mesh draw\n(lower is faster)", fontsize=7.8)
ax.spines[["top", "right"]].set_visible(False)
ax.grid(axis="y", color="#E2E8F0", linewidth=0.6)
ax.set_axisbelow(True)

handles = [
    Patch(facecolor=ORANGE, edgecolor=ORANGE, label="field (gated arm)"),
    Line2D([0], [0], color=DARK, linewidth=1.2, label="95 % bootstrap upper end (field)"),
    Patch(facecolor=GREY, edgecolor=GREY, label="widened stored mask (reported)"),
    Patch(facecolor=LIGHT_GREY, edgecolor=GREY, label="stored mask (reported)"),
]
ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.26), ncol=2,
          frameon=False, fontsize=7.4)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
