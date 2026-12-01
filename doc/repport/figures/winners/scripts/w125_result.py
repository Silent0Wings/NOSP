"""Result plot for idea 125 (occlusion live cache rebuilt): frame cost per size tier.

Numbers come only from the record (no other source):
  winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/10_score/scores.json
    speeds["0"].units[tier].gate: median, ci_lower, ci_upper (live arm / whole-mesh GPU draw)
    speeds["0"].units[tier].gate.per_mesh: each mesh at its worst of 3 seeds
    speeds["0"].units[tier].reported.constant.median: constant-mask ablation (unearned)
  winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/11_summary/gate_summary.md
    (the same values; the table "gate" and "reported" sections)
Output: w125_result.png next to this scripts folder (in winners/).
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parents[5]
SRC = ROOT / "winning_ideas" / "_output" / "125_occlusion_live_cache_rebuilt" / "full" / "10_score" / "scores.json"
OUT = Path(__file__).resolve().parents[1] / "w125_result.png"

ORANGE, GREY, DARK, SLATE = "#E8701A", "#94A3B8", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

units = json.loads(SRC.read_text(encoding="utf-8"))["speeds"]["0"]["units"]
TIERS = ["T100k", "T250k", "T500k"]

fig, ax = plt.subplots(figsize=(7.0, 3.6))
ax.axhline(1.0, color=SLATE, lw=0.9, ls=(0, (4, 2)), zorder=1)
ax.text(2.45, 1.015, "whole mesh's GPU draw = 1.0", ha="right", va="bottom", fontsize=7.5, color=SLATE)

offsets = [-0.06, 0.0, 0.06]
for i, t in enumerate(TIERS):
    g = units[t]["gate"]
    c = units[t]["reported"]["constant"]["median"]
    med = g["median"]
    # 95 % range of the median over the bootstrap
    ax.errorbar(i, med, yerr=[[med - g["ci_lower"]], [g["ci_upper"] - med]], fmt="none",
                ecolor=ORANGE, elinewidth=1.4, capsize=5, zorder=3)
    ax.plot(i, med, "D", color=ORANGE, ms=7, zorder=4)
    ax.text(i + 0.1, med - 0.005, f"{med:.3f}\n{(1 - med) * 100:.1f} % faster",
            ha="left", va="top", fontsize=7.2, color=DARK, zorder=5)
    # one dot per mesh, worst of 3 seeds
    names = sorted(g["per_mesh"])
    for k, name in enumerate(names):
        v = g["per_mesh"][name]
        ax.plot(i - 0.28 + offsets[k], v, "o", ms=4.2, mfc="white", mec=ORANGE, mew=1.0, zorder=3)
    # constant mask ablation
    ax.plot(i + 0.36, c, "s", ms=6, color=GREY, zorder=4)
    ax.text(i + 0.42, c, f"{c:.2f}", ha="left", va="center", fontsize=7.2, color=SLATE)

ax.set_xticks(range(3), TIERS)
ax.set_xlim(-0.55, 2.6)
ax.set_ylim(0, 1.25)
ax.set_ylabel("frame cost / whole-mesh GPU draw\n(lower is faster)")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)

handles = [
    Line2D([], [], marker="D", ls="none", color=ORANGE, ms=6, label="live cache: median of the tier's 3 meshes, 95 % range"),
    Line2D([], [], marker="o", ls="none", mfc="white", mec=ORANGE, ms=4.5, label="one mesh (worst of 3 seeds)"),
    Line2D([], [], marker="s", ls="none", color=GREY, ms=5.5, label="constant mask, no network (unearned)"),
]
fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7.2,
           bbox_to_anchor=(0.5, -0.02), handletextpad=0.4, columnspacing=1.4)
fig.tight_layout(rect=(0, 0.07, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
