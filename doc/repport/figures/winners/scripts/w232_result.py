"""Result plot for winner 232 (splat cell frustum culling and a per-view stop level).

Left panel: median per-view time ratio against the best constant stop level of each scene
(1.0 = the baseline), with the 95 % range, for the deciding arm frustum_level and for the
level-only arm. Right panel: worst judged view in dB against the 30 dB floor.

Numbers (all copied from the record, none derived except the labels taken from the record's
saving column):
  playground/_output/232_splat_frustum_cells_view_stop/full/reports/summary.md
    "Arms (per scene)" tables: time ratio vs const_best, 95 % range, saving, worst view dB
    for arms frustum_level, level, frustum_level_model.
  playground/_output/232_splat_frustum_cells_view_stop/full/verdict.json
    verdict PASS 4 of 4, gate threshold 1.015.
  Gate threshold 1.015 and the 30 dB floor: verdict.json "gate" text.

Writes doc/repport/figures/winners/w232_result.png (relative to this script's location).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "w232_result.png"

ORANGE = "#E8701A"
GREY = "#94A3B8"
SLATE = "#475569"
RED = "#DC2626"
DARK = "#1F2937"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

SCENES = ["bonsai", "truck", "garden", "stump"]

# frustum_level (deciding arm): ratio, 95 % low, 95 % high, saving %, worst view dB
FL_RATIO = [0.9370, 0.9362, 0.9586, 0.9315]
FL_LO = [0.9321, 0.9224, 0.9523, 0.8984]
FL_HI = [0.9480, 0.9434, 0.9611, 0.9383]
FL_SAVE = [6.30, 6.38, 4.14, 6.85]
FL_WORST = [30.64, 30.36, 30.45, 30.63]

# level (arm alone): ratio, 95 % low, 95 % high
LV_RATIO = [0.9509, 0.9667, 1.0005, 0.9923]
LV_LO = [0.9464, 0.9603, 0.9981, 0.9698]
LV_HI = [0.9719, 0.9745, 1.0022, 1.0005]

GATE = 1.015

fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 3.2),
                             gridspec_kw={"width_ratios": [1.35, 1.0], "wspace": 0.42})

x = list(range(len(SCENES)))

# Left: time ratio
ax.axhline(1.0, color=GREY, lw=1.2, zorder=1)
ax.axhline(GATE, color=RED, lw=0.8, ls=(0, (4, 2)), zorder=1)
ax.text(-0.45, GATE + 0.002, "gate 1.015", ha="left", va="bottom", fontsize=6.5, color=RED)
ax.text(-0.45, 1.0 + 0.002, "best fixed setting = 1.0", ha="left", va="bottom", fontsize=6.5, color=SLATE)

for i in x:
    ax.errorbar(i - 0.12, LV_RATIO[i],
                yerr=[[LV_RATIO[i] - LV_LO[i]], [LV_HI[i] - LV_RATIO[i]]],
                fmt="s", ms=4.5, mfc="white", mec=SLATE, ecolor=SLATE, elinewidth=1.0,
                capsize=2.5, zorder=3)
    ax.errorbar(i + 0.12, FL_RATIO[i],
                yerr=[[FL_RATIO[i] - FL_LO[i]], [FL_HI[i] - FL_RATIO[i]]],
                fmt="o", ms=5.5, color=ORANGE, ecolor=ORANGE, elinewidth=1.2,
                capsize=2.5, zorder=4)
    ax.text(i + 0.12, FL_LO[i] - 0.006, f"{FL_SAVE[i]:.2f} %\nfaster", ha="center", va="top",
            fontsize=6.8, color=DARK, linespacing=1.1)

ax.set_xticks(x, SCENES)
ax.set_xlim(-0.5, 3.5)
ax.set_ylim(0.87, 1.03)
ax.set_ylabel("time ratio vs best fixed setting (lower is faster)")
ax.set_title("(a) frame time against the baseline, 95 % range", fontsize=8, loc="left", color=DARK)
handles = [
    Line2D([], [], color=ORANGE, marker="o", ls="none", ms=5, label="frustum_level (deciding arm)"),
    Line2D([], [], color=SLATE, marker="s", mfc="white", ls="none", ms=4.5, label="level alone"),
]
ax.legend(handles=handles, fontsize=6.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)

# Right: worst judged view against the 30 dB floor
bx.axhspan(29.0, 30.0, color=RED, alpha=0.07, zorder=0)
bx.axhline(30.0, color=RED, lw=0.9, ls=(0, (4, 2)), zorder=1)
bx.text(-0.45, 29.85, "30 dB floor", ha="left", va="top", fontsize=6.5, color=RED)
bx.plot(x, FL_WORST, "o", ms=6, color=ORANGE, zorder=3)
for i in x:
    bx.text(i, FL_WORST[i] + 0.08, f"{FL_WORST[i]:.2f}", ha="center", va="bottom",
            fontsize=6.5, color=DARK)
bx.set_xticks(x, SCENES, rotation=0)
bx.set_xlim(-0.5, 3.5)
bx.set_ylim(29.0, 31.0)
bx.set_ylabel("worst judged view (dB)")
bx.set_title("(b) worst of 96 judged views, frustum_level", fontsize=8, loc="left", color=DARK)

for a in (ax, bx):
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        a.spines[s].set_color(GREY)
    a.tick_params(colors=SLATE, labelsize=7.5)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
