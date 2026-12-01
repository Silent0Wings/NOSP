"""Result plot for winner 146 (shadow casters from a light-pose table and the light frustum).

Shows the frame-cost ratio of the pose table to each baseline per size tier, with the 95 % bootstrap CI,
and the baseline as the line at ratio 1.0.

Sources (all numbers copied from the record, nothing estimated):
  winning_ideas/_output/146_shadow_caster_table_frustum/full/09_score/scores.json
      units.<tier>.gate (table / flat light-frustum test: median, ci_lower, ci_upper)
      units.<tier>.gate_tree (table / box-tree light-frustum test: median, ci_lower, ci_upper)
  winning_ideas/_output/146_shadow_caster_table_frustum/full/10_summary/gate_summary.md
      the "% faster" figures (48.7 / 50.7 / 54.7 flat; 67.3 / 70.8 / 81.0 box tree), table of ratios
  winning_ideas/146_shadow_caster_table_frustum/GRADUATION.md (verdict PASS 3/3)

Output: doc/repport/figures/winners/w146_result_ratio.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "w146_result_ratio.png"

ORANGE, GREY, GREEN, DARK, SLATE = "#E8701A", "#94A3B8", "#15803D", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

TIERS = ["T100k", "T250k", "T500k"]
# (median, ci_lower, ci_upper) of table / baseline, from scores.json units.<tier>.gate and gate_tree
FLAT = [(0.5133, 0.4777, 0.5478), (0.4931, 0.4686, 0.5195), (0.4535, 0.4393, 0.4672)]
TREE = [(0.3268, 0.3029, 0.3462), (0.2919, 0.2737, 0.3069), (0.1901, 0.1834, 0.1966)]
# "% faster" as printed in gate_summary.md
FLAT_PCT = ["48.7 %", "50.7 %", "54.7 %"]
TREE_PCT = ["67.3 %", "70.8 %", "81.0 %"]

x = np.arange(len(TIERS))
dx = 0.14


def draw_series(ax, data, offset, marker, filled, label, pcts):
    med = np.array([d[0] for d in data])
    lo = np.array([d[1] for d in data])
    hi = np.array([d[2] for d in data])
    xs = x + offset
    ax.errorbar(xs, med, yerr=[med - lo, hi - med], fmt="none", ecolor=DARK, elinewidth=1.0,
                capsize=3.5, capthick=1.0, zorder=2)
    ax.scatter(xs, med, s=46, marker=marker, zorder=3, edgecolor=ORANGE, linewidth=1.3,
               facecolor=ORANGE if filled else "white", label=label)
    for xx, mm, hh, p in zip(xs, med, hi, pcts):
        ax.text(xx + 0.05, hh + 0.035, p, ha="left", va="bottom", fontsize=7.5, color=DARK)


fig, ax = plt.subplots(figsize=(7.0, 3.6))
ax.axhspan(0.0, 1.0, color=GREEN, alpha=0.05, zorder=0)
ax.axhline(1.0, color=GREY, linewidth=1.6, zorder=1)
ax.text(2.55, 1.02, "baseline = 1.0 (its own frame time)", ha="right", va="bottom", fontsize=7.5,
        color=SLATE)

draw_series(ax, FLAT, -dx, "o", True, "vs flat light-frustum test", FLAT_PCT)
draw_series(ax, TREE, +dx, "s", False, "vs box-tree light-frustum test", TREE_PCT)

ax.set_xticks(x, [f"{t}\n(size tier)" for t in TIERS])
ax.set_xlim(-0.5, 2.6)
ax.set_ylim(0, 1.22)
ax.set_ylabel("frame cost, pose table / baseline")
ax.text(-0.42, 0.04, "below 1: the table is faster", fontsize=7.5, color=GREEN, ha="left", va="bottom")
ax.legend(loc="upper right", fontsize=7.5, frameon=False, ncol=1, handletextpad=0.5, borderaxespad=0.2)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
ax.set_title("146: pose table against the two light-frustum baselines, 9 meshes, 95 % CI bars",
             fontsize=8, color=DARK, loc="left")
fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
