"""Result plot for winner 175 (scene winners combined, one shaded frame).

Numbers, all from the full run of 175 (read only), typed here from these files:
- playground/_output/175_scene_combined/full/06_summary/gate_summary.md
  * table "walk_through" (paths mix_1 to mix_4), rows "frame us" and "vs plain"
    - plain frame us:        482.4 (10 objects), 1763.2 (40), 6531.4 (160)
    - all_all frame us:      567.1, 2162.9, 8673.5
    - comb_a frame us:       337.1, 1210.9, 4524.1
    - comb_b frame us:       365.8, 1325.4, 4883.5
    - comb_a vs plain:       0.6932, 0.6804, 0.6852
    - comb_b vs plain:       0.7600, 0.7518, 0.7485
  * table "Gate: one verdict per combined arm", worst size, median and
    95 % upper end of the pair ratio against plain:
    - comb_a: median 0.6998, upper 0.7261
    - comb_b: median 0.7629, upper 0.7681
  The record gives a 95 % upper end only for the gate's worst size, so the
  per-size bars have no range drawn.
Output: doc/repport/figures/winners/w175_result_plot.png
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w175_result_plot.png"

ORANGE = "#E8701A"
ORANGE_LIGHT = "#F4B183"
GREY = "#94A3B8"
GREY_LIGHT = "#E2E8F0"
GREY_DARK = "#475569"
TEXT = "#1F2937"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.edgecolor": TEXT,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "text.color": TEXT,
})

SIZES = ["10 objects", "40 objects", "160 objects"]
X = np.arange(3)

FRAME_US = {
    "plain pipeline (baseline)": [482.4, 1763.2, 6531.4],
    "draw-everything (both passes)": [567.1, 2162.9, 8673.5],
    "comb_a (caches + sun table)": [337.1, 1210.9, 4524.1],
    "comb_b (stored table + sun table)": [365.8, 1325.4, 4883.5],
}
RATIO_A = [0.6932, 0.6804, 0.6852]
RATIO_B = [0.7600, 0.7518, 0.7485]
GATE_A = (0.6998, 0.7261)  # median, 95 % upper end, worst size
GATE_B = (0.7629, 0.7681)

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.5))

# Panel A: whole frame time, microseconds.
w = 0.2
labels = list(FRAME_US.keys())
styles = [
    dict(color=GREY, edgecolor=GREY_DARK, lw=0.5),
    dict(color=GREY_LIGHT, edgecolor=GREY_DARK, lw=0.5, hatch="///"),
    dict(color=ORANGE, edgecolor=ORANGE, lw=0.5),
    dict(color=ORANGE_LIGHT, edgecolor=ORANGE, lw=0.5),
]
offsets = [-1.5, -0.5, 0.5, 1.5]
for lab, st, off in zip(labels, styles, offsets):
    ax1.bar(X + off * w, FRAME_US[lab], w, label=lab, **st)
ax1.set_xticks(X)
ax1.set_xticklabels(SIZES)
ax1.set_ylabel("whole shaded frame, microseconds")
ax1.set_ylim(0, 11500)
ax1.set_title("A. Frame time, walk-through mix\n(shorter is faster)", loc="left",
              fontsize=8.5, fontweight="bold")
ax1.legend(fontsize=6.3, frameon=False, loc="upper left")
ax1.spines[["top", "right"]].set_visible(False)

# Panel B: ratio to plain (plain = 1.0).
xs = np.array([0.0, 1.0, 2.0, 3.25])
bw = 0.34
ax2.axhline(1.0, color=TEXT, lw=0.9, ls="--", zorder=1)
ax2.text(3.95, 1.015, "plain pipeline = 1.0", ha="right", va="bottom", fontsize=6.5)

vals_a = RATIO_A + [GATE_A[0]]
vals_b = RATIO_B + [GATE_B[0]]
uppers_a = GATE_A[1]
uppers_b = GATE_B[1]

ax2.bar(xs - bw / 2, vals_a, bw, color=ORANGE, label="comb_a (caches + sun table)", zorder=2)
ax2.bar(xs + bw / 2, vals_b, bw, color=ORANGE_LIGHT, edgecolor=ORANGE, lw=0.5,
        label="comb_b (stored table + sun table)", zorder=2)

# 95 % upper end only exists for the gate (last group).
ax2.errorbar([xs[3] - bw / 2], [vals_a[3]], yerr=[[0], [uppers_a - vals_a[3]]],
             fmt="none", ecolor=TEXT, capsize=2.5, lw=0.8, zorder=3)
ax2.errorbar([xs[3] + bw / 2], [vals_b[3]], yerr=[[0], [uppers_b - vals_b[3]]],
             fmt="none", ecolor=TEXT, capsize=2.5, lw=0.8, zorder=3)

for i, (va, vb) in enumerate(zip(vals_a, vals_b)):
    top_a = va if i < 3 else uppers_a
    top_b = vb if i < 3 else uppers_b
    ax2.text(xs[i] - bw / 2, top_a + 0.018, f"{va:.2f}", ha="center", va="bottom", fontsize=6.8)
    ax2.text(xs[i] + bw / 2, top_b + 0.018, f"{vb:.2f}", ha="center", va="bottom", fontsize=6.8)

ax2.set_xticks(xs)
ax2.set_xticklabels(["10 objects", "40 objects", "160 objects", "gate, worst\nsize (upper)"],
                    fontsize=7.2)
ax2.set_ylim(0, 1.32)
ax2.set_ylabel("frame time against the plain pipeline (ratio)")
ax2.set_title("B. Against the plain pipeline\n(below 1.0 = faster)", loc="left",
              fontsize=8.5, fontweight="bold")
ax2.legend(fontsize=6.3, frameon=False, loc="upper center", ncol=1, bbox_to_anchor=(0.45, 1.0))
ax2.spines[["top", "right"]].set_visible(False)

fig.text(0.01, 0.01,
         "Source: winning_ideas/_output/175_scene_combined/full/06_summary/gate_summary.md. "
         "Whisker: 95 % upper end, gate worst size only (no per-size range in the record).",
         fontsize=5.8, ha="left", va="bottom", color=GREY_DARK)

fig.tight_layout(rect=(0, 0.04, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print(f"wrote {OUT}")
