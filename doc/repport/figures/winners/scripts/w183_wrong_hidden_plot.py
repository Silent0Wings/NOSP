"""Second data plot for idea 183: triangles not drawn, and wrongly hidden pixels.

Numbers, first seed, Silent, read only from:
  winning_ideas/_output/183_curved_occlusion_statues/full/gate_summary.md
  section "Masks beside the field": field skipped, field wrong px, stored mask
  skipped and wrong px, widened k and widened mask skipped and wrong px.
The same values are in doc/repport/ideas_book/winners/183_curved_occlusion_statues.tex
(tab:w183-2). Wrongly hidden pixels are reported only, never gated.
Left: share of triangles not drawn (higher = more skipped). Right: wrongly
hidden pixels, log scale (lower is better).
Writes: doc/repport/figures/winners/w183_wrong_hidden.png (next to the scripts folder).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

ORANGE = "#E8701A"
GREY = "#94A3B8"
LIGHT_GREY = "#CBD5E1"
RED = "#DC2626"
DARK = "#1F2937"

HERE = Path(__file__).resolve()
OUT = HERE.parents[1] / "w183_wrong_hidden.png"

MESHES = ["Armadillo", "Happy\nBuddha", "Lucy\n(2.5 M)", "Thai Statue\n(2.5 M)", "Stanford\ndragon"]

# gate_summary.md, "Masks beside the field", first seed, Silent
FIELD_SKIP = np.array([31.286, 35.477, 26.466, 30.462, 31.144])
STORED_SKIP = np.array([55.804, 68.047, 74.422, 75.354, 65.742])
WIDE_SKIP = np.array([52.446, 60.079, 56.861, 61.930, 59.816])

FIELD_WRONG = np.array([0.090, 0.097, 0.091, 0.138, 0.087])
STORED_WRONG = np.array([0.595, 1.217, 5.110, 3.844, 0.966])
WIDE_WRONG = np.array([0.330, 0.171, 0.065, 0.144, 0.237])

x = np.arange(len(MESHES))
w = 0.26

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.4))

# left: triangles not drawn
ax1.bar(x - w, STORED_SKIP, w, color=LIGHT_GREY, edgecolor=GREY, linewidth=0.6)
ax1.bar(x, WIDE_SKIP, w, color=GREY, edgecolor=GREY, linewidth=0.6)
ax1.bar(x + w, FIELD_SKIP, w, color=ORANGE, edgecolor=ORANGE, linewidth=0.6)
for xi, v in zip(x + w, FIELD_SKIP):
    ax1.text(xi, v + 1.2, f"{v:.1f}", ha="center", va="bottom", fontsize=6.6, color=DARK)
ax1.set_title("triangles not drawn (%)", fontsize=8.2, color=DARK)
ax1.set_ylim(0, 92)
ax1.set_xticks(x)
ax1.set_xticklabels(MESHES, fontsize=6.6)
ax1.spines[["top", "right"]].set_visible(False)
ax1.grid(axis="y", color="#E2E8F0", linewidth=0.6)
ax1.set_axisbelow(True)

# right: wrongly hidden pixels (log scale)
ax2.bar(x - w, STORED_WRONG, w, color=LIGHT_GREY, edgecolor=GREY, linewidth=0.6)
ax2.bar(x, WIDE_WRONG, w, color=GREY, edgecolor=GREY, linewidth=0.6)
ax2.bar(x + w, FIELD_WRONG, w, color=ORANGE, edgecolor=ORANGE, linewidth=0.6)
ax2.set_yscale("log")
ax2.set_ylim(0.03, 9)
for xi, v in zip(x + w, FIELD_WRONG):
    ax2.text(xi, v * 1.12, f"{v:.3f}", ha="center", va="bottom", fontsize=6.0, color=DARK)
ax2.set_title("wrongly hidden pixels (%), log scale", fontsize=8.2, color=RED)
ax2.set_xticks(x)
ax2.set_xticklabels(MESHES, fontsize=6.6)
ax2.set_yticks([0.03, 0.1, 0.3, 1, 3])
ax2.set_yticklabels(["0.03", "0.1", "0.3", "1", "3"])
ax2.spines[["top", "right"]].set_visible(False)
ax2.grid(axis="y", color="#E2E8F0", linewidth=0.6)
ax2.set_axisbelow(True)

handles = [
    Patch(facecolor=ORANGE, edgecolor=ORANGE, label="field (gated arm)"),
    Patch(facecolor=GREY, edgecolor=GREY, label="widened stored mask (reported)"),
    Patch(facecolor=LIGHT_GREY, edgecolor=GREY, label="stored mask (reported)"),
]
fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, -0.02), ncol=3,
           frameon=False, fontsize=7.4)

fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
