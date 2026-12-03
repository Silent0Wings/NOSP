"""Result plot for winner 231 (splat, single onion cache).

Shows the median per-view frame time ratio per scene against the best constant
stop level of that scene (ratio 1.0 = baseline), with the 95 % range, and the
reported arm winner 220 (base_t03) against the same baseline.

Sources (all numbers copied from the record, nothing estimated):
  winning_ideas/_output/231_splat_single_onion_cache/full/reports/summary.md
    lines 5 to 16: ratio vs const_best (gated) with 95 % range, the saving,
    ratio vs base_t03 (reported, no criterion) with 95 % range, worst judged view;
    line 5 also gives the gate limit 1.015.
  doc/ideas/catalog.json (entry 231) for the idea name only.

Output: doc/repport/figures/winners/w231_result_plot.png (relative to this script).
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w231_result_plot.png"))

ORANGE, GREY, DARK, SLATE, RED, GREEN = "#E8701A", "#94A3B8", "#1F2937", "#475569", "#DC2626", "#15803D"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

scenes = ["bonsai", "truck", "garden", "stump"]
# gated: onion vs const_best  (summary.md lines 5, 8, 11, 14)
g_ratio = [0.9669, 0.9803, 1.0027, 0.9765]
g_lo = [0.9656, 0.9763, 0.9980, 0.9507]
g_hi = [0.9709, 0.9908, 1.0045, 0.9788]
g_save = ["3.31 %", "1.97 %", "-0.27 %", "2.35 %"]
# reported: onion vs winner 220's arm (base_t03): onion time / base_t03 time  (summary.md lines 6, 9, 12, 15)
r_ratio = [0.8904, 0.9316, 0.8909, 0.8442]
r_lo = [0.8867, 0.9261, 0.8845, 0.8289]
r_hi = [0.8943, 0.9411, 0.9042, 0.8580]
GATE = 1.015  # summary.md line 5

fig, ax = plt.subplots(figsize=(7.0, 3.4))
x = np.arange(len(scenes))
dx = 0.14

ax.axhline(1.0, color=SLATE, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
ax.axhline(GATE, color=RED, linewidth=0.7, linestyle=":", zorder=1)
ax.text(-0.45, 1.035, "baseline = 1.0 (best fixed setting for orange, winner 220's arm for grey)", ha="left", va="top", fontsize=6.8, color=SLATE)
ax.text(3.62, GATE + 0.003, "gate limit 1.015", ha="right", va="bottom", fontsize=6.8, color=RED)

ax.errorbar(x - dx, r_ratio, yerr=[np.array(r_ratio) - np.array(r_lo), np.array(r_hi) - np.array(r_ratio)],
            fmt="s", color=GREY, ecolor=GREY, markersize=5, capsize=3, linewidth=1.0, zorder=3)
ax.errorbar(x + dx, g_ratio, yerr=[np.array(g_ratio) - np.array(g_lo), np.array(g_hi) - np.array(g_ratio)],
            fmt="o", color=ORANGE, ecolor=ORANGE, markersize=6, capsize=3, linewidth=1.2, zorder=4)

for xi, v, s in zip(x, g_ratio, g_save):
    ax.text(xi + dx + 0.10, v + 0.004, f"{s} faster" if not s.startswith("-") else f"{s[1:]} slower",
            fontsize=6.9, color=DARK, ha="left", va="bottom")
for xi, v in zip(x, r_ratio):
    ax.text(xi - dx - 0.10, v - 0.006, f"{v:.4f}", fontsize=6.2, color=SLATE, ha="right", va="top")

ax.set_xticks(x, scenes)
ax.set_xlim(-0.5, 3.6)
ax.set_ylim(0.80, 1.05)
ax.set_ylabel("median frame time, onion / baseline\n(lower is faster)")

handles = [
    plt.Line2D([], [], color=ORANGE, marker="o", linestyle="none", markersize=6,
               label="Two-answer onion (231), gated: 95 % range"),
    plt.Line2D([], [], color=GREY, marker="s", linestyle="none", markersize=5,
               label="onion against winner 220's arm (onion / 220), reported only"),
]
ax.legend(handles=handles, fontsize=6.9, frameon=False, loc="lower left")

for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)

fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
