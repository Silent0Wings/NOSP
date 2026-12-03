"""Result plot for winner 169 (scene shadow tables, one fixed sun).

Numbers are read at run time from the record file:
  winning_ideas/_output/169_scene_shadow_tables/full/06_score/scores.json
  keys used: cells[size][arm].per_seed[seed] = {median, lo, hi} (ratio of t_sun to the baseline,
  bootstrap 95 % range), cells[size][arm].worst_median (the gate uses the worst sun).
The gate summary with the same numbers: full/07_summary/gate_summary.md.
Nothing is typed in by hand. Output: figures/winners/w169_result_ratio.png
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
RECORD = REPO / "winning_ideas" / "_output" / "169_scene_shadow_tables" / "full" / "06_score" / "scores.json"
OUT = HERE.parent / "w169_result_ratio.png"

ORANGE = "#E8701A"
GREY = "#94A3B8"
DARK = "#1F2937"
GREEN = "#15803D"

with RECORD.open(encoding="utf-8") as fh:
    rec = json.load(fh)

SIZES = [("S10", "10 objects"), ("S40", "40 objects"), ("S160", "160 objects")]
ARMS = [("shadow_all", "vs draw-everything (shadow pass)"), ("grp_frustum_tuned", "vs tuned check")]

rows = []  # (y, label, seeds, worst_seed_data)
y = 0.0
positions = []
for key, size_label in SIZES:
    for arm, arm_label in ARMS:
        cell = rec["cells"][key][arm]
        seeds = cell["per_seed"]
        worst = max(seeds, key=lambda s: seeds[s]["median"])
        rows.append((y, f"{size_label}\n{arm_label}", seeds, worst))
        positions.append(y)
        y += 1.0
    y += 0.7  # gap between sizes

fig, ax = plt.subplots(figsize=(7.0, 3.9))

ax.axvline(1.0, color=GREY, lw=1.4, zorder=1)
ax.text(1.01, 2.5, "baseline = 1.0\n(no change)", ha="left", va="center", color=DARK, fontsize=7.5)

for ypos, label, seeds, worst in rows:
    for seed, v in seeds.items():
        if seed == worst:
            continue
        ax.scatter(v["median"], ypos, s=26, facecolor="white", edgecolor=GREY, lw=1.1, zorder=3)
    w = seeds[worst]
    ax.hlines(ypos, w["lo"], w["hi"], color=ORANGE, lw=4, zorder=4)
    ax.scatter(w["median"], ypos, s=52, marker="D", color=ORANGE, edgecolor=DARK, lw=0.6, zorder=5)
    ax.text(1.13, ypos, f"{w['median']:.4f}\n95 % range {w['lo']:.4f} to {w['hi']:.4f}",
            ha="left", va="center", fontsize=7.2, color=DARK, linespacing=1.25)

ax.set_yticks(positions)
ax.set_yticklabels([r[1] for r in rows], fontsize=7.5, color=DARK)
ax.invert_yaxis()
ax.set_xlim(0.45, 1.1)
ax.set_xticks([0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
ax.set_xlabel("median shadow-pass time ratio, winner t_sun / baseline (below 1 is faster)",
              color=DARK, fontsize=7.8)
ax.set_title("Idea 169: the sun table is faster than both baselines at every scene size",
             loc="left", fontsize=8.5, color=DARK, pad=16)
for side in ("top", "right"):
    ax.spines[side].set_visible(False)
for side in ("left", "bottom"):
    ax.spines[side].set_color(GREY)
ax.tick_params(colors=DARK, labelsize=7.5)

legend_items = [
    Line2D([0], [0], marker="D", color="w", markerfacecolor=ORANGE, markeredgecolor=DARK, markersize=6,
           label="worst of three suns (the gate value)"),
    Line2D([0], [0], marker="o", color="w", markerfacecolor="white", markeredgecolor=GREY, markersize=5,
           label="the other two suns"),
    Line2D([0], [0], color=ORANGE, lw=4, label="95 % range (bootstrap, worst sun)"),
]
ax.legend(handles=legend_items, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=3,
          frameon=False, fontsize=7.2, handletextpad=0.5, columnspacing=1.4)

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
