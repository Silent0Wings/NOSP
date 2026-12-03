"""Result plot for winner 238: the two picture floors side by side.

Panel (a) is the 28 dB floor, the gate of idea 238 (decides). Panel (b) is the 30 dB floor,
winner 232's floor, reported and not a criterion. Each point is the median per-view frame
time ratio of arm frustum_level against a baseline (1.0 = the baseline's own time).
Lower is faster. Hollow squares in (a) are arm level (stop level alone).

Numbers, all copied from the record (none derived here):
  playground/_output/238_splat_view_stop_floor_28/full/reports/summary.md
    "Deciding numbers": median ratio, 95 % range and worst judged view of frustum_level per scene (28 dB)
    "Against the best constant of the 30 dB floor": median ratio of frustum_level per scene (30 dB)
    per-scene arm tables: ratio vs const_best and 95 % range of level (28 dB), worst view dB
  playground/_output/238_splat_view_stop_floor_28/full/reported_arms.json (ratio_vs_gated, cross-check)
  winning_ideas/238_splat_view_stop_floor_28/GRADUATION.md (gate: at or below 1.015)
  doc/ideas/catalog.json (entry 238, gate note)
The record gives no 95 % range for the 30 dB comparison, so panel (b) shows medians only.

Writes doc/repport/figures/winners/w238_result_floors.png (300 dpi, white background).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w238_result_floors.png"

ORANGE, GREY, DARK, SLATE = "#E8701A", "#94A3B8", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

SCENES = ["bonsai", "truck", "garden", "stump"]

# 28 dB floor, arm frustum_level against const_best (summary.md, "Deciding numbers")
F28_MED = np.array([0.9501, 0.9620, 0.9506, 0.9292])
F28_LO = np.array([0.9427, 0.9536, 0.9413, 0.9201])
F28_HI = np.array([0.9556, 0.9678, 0.9604, 0.9338])
F28_PCT = ["4.99 %", "3.80 %", "4.94 %", "7.08 %"]
WORST28 = ["28.44 dB", "29.17 dB", "28.41 dB", "28.19 dB"]

# 28 dB floor, arm level (stop level alone) against const_best (summary.md, arm table rows "level")
L28_MED = np.array([0.9685, 0.9982, 0.9983, 0.9999])
L28_LO = np.array([0.9661, 0.9954, 0.9955, 0.9947])
L28_HI = np.array([0.9726, 1.0008, 1.0015, 1.0036])

# 30 dB floor, arm frustum_level against the best constant of the 30 dB floor
# (summary.md, "Against the best constant of the 30 dB floor"; reported, not a criterion)
F30_MED = np.array([0.9230, 0.9333, 0.9270, 0.8757])
F30_PCT = ["7.70 %", "6.67 %", "7.30 %", "12.43 %"]

YLIM = (0.84, 1.11)

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.35), sharey=True,
                           gridspec_kw={"wspace": 0.08})
x = np.arange(4)

# ---- (a) 28 dB floor: the gate
err_l = np.vstack([L28_MED - L28_LO, L28_HI - L28_MED])
err_f = np.vstack([F28_MED - F28_LO, F28_HI - F28_MED])
a.errorbar(x - 0.13, L28_MED, yerr=err_l, fmt="s", ms=4.2, mfc="white", mec=SLATE,
           ecolor=GREY, elinewidth=1.0, capsize=2.2, zorder=2)
a.errorbar(x + 0.13, F28_MED, yerr=err_f, fmt="o", ms=5.0, color=ORANGE,
           ecolor=ORANGE, elinewidth=1.2, capsize=2.5, zorder=3)
for xi, m, lo, pct in zip(x, F28_MED, F28_LO, F28_PCT):
    a.text(xi + 0.13, lo - 0.004, pct, ha="center", va="top", fontsize=6.6, color=DARK)
a.axhline(1.0, color=SLATE, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
a.text(3.45, 1.0 + 0.004, "baseline = 1.0", ha="right", va="bottom", fontsize=6.4, color=SLATE)
a.set_xticks(x, SCENES, fontsize=6.6)
for xi, w in zip(x, WORST28):
    a.text(xi, 0.852, f"worst view\n{w}", ha="center", va="bottom", fontsize=6.0, color=SLATE)
a.set_ylim(*YLIM)
a.set_xlim(-0.55, 3.55)
a.set_ylabel("frame time ratio vs baseline (lower is faster)")
a.set_title("(a) 28 dB floor: the gate, decides", fontsize=8, loc="left", color=DARK)

# ---- (b) 30 dB floor: reported
b.scatter(x, F30_MED, s=30, color=ORANGE, zorder=3)
for xi, m, pct in zip(x, F30_MED, F30_PCT):
    b.text(xi, m - 0.006, pct, ha="center", va="top", fontsize=6.6, color=DARK)
b.axhline(1.0, color=SLATE, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
b.text(3.45, 1.0 + 0.004, "baseline = 1.0", ha="right", va="bottom", fontsize=6.4, color=SLATE)
b.set_xticks(x, SCENES, fontsize=6.6)
b.set_xlim(-0.55, 3.55)
b.set_title("(b) 30 dB floor: winner 232's floor, reported", fontsize=8, loc="left", color=DARK)

for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE, labelsize=6.6)

handles = [
    Line2D([], [], color=ORANGE, marker="o", linestyle="-", ms=5, label="frustum_level, the idea (95 % range)"),
    Line2D([], [], color=GREY, marker="s", mfc="white", mec=SLATE, linestyle="-", ms=4.2,
           label="level alone (95 % range)"),
    Line2D([], [], color=SLATE, linestyle=(0, (4, 2)), label="baseline: best fixed setting (panel b: of the 30 dB floor)"),
]
a.legend(handles=handles, loc="upper left", ncol=1, frameon=False, fontsize=6.4,
         handlelength=2.0, borderaxespad=0.2)
fig.text(0.5, 0.99, "Percent faster is in the label of each point. Panel (b) has no 95 % range in the record.",
         ha="center", va="top", fontsize=6.3, color=SLATE)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
