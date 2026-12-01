"""Result plot for winner 149 (GPU resident visibility, variant V3 = cell table).

Numbers (all from the record):
  winning_ideas/_output/149_gpu_resident_visibility/full/10_summary/gate_summary.md
    (table: vs live median, vs live CI upper, vs whole median, vs whole CI upper; rows V2 and V3)
  winning_ideas/149_gpu_resident_visibility/GRADUATION.md (Evidence line, the same numbers)
Bar = median % faster. Dash = least gain the 95 % interval allows, i.e. 1 - CI upper ratio.
Schematic labels only; not a new measurement.
Writes: doc/repport/figures/winners/w149_results.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w149_results.png"))
ORANGE, LIGHT, GREY, GREEN, DARK, SLATE = "#E8701A", "#F4A261", "#94A3B8", "#15803D", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
TIERS = ["T100k", "T250k", "T500k"]

# (label, median % faster, CI upper as ratio), per tier
LIVE = [("V3, cell table (149, gated)", [82.9, 68.7, 67.3], [0.1790, 0.3185, 0.3341], ORANGE),
        ("V2, network with cache (160)", [77.2, 65.1, 62.5], [0.2319, 0.3519, 0.3791], LIGHT)]
WHOLE = [("V3, cell table (149, gated)", [36.5, 37.2, 51.8], [0.6636, 0.6402, 0.4937], ORANGE),
         ("V2, network with cache (160)", [15.5, 29.9, 45.0], [0.8599, 0.7073, 0.5585], LIGHT)]


def panel(ax, series, title, xlabel_base):
    x = np.arange(len(TIERS))
    w = 0.36
    for i, (lab, med, ci, c) in enumerate(series):
        xs = x + (i - 0.5) * w
        ax.bar(xs, med, w * 0.92, color=c, label=lab, zorder=2)
        least = [100 * (1 - u) for u in ci]
        for xx, m, l in zip(xs, med, least):
            ax.text(xx, m + 1.2, f"{m:.1f}", ha="center", va="bottom", fontsize=6.5, color=DARK)
            ax.plot([xx - w * 0.42, xx + w * 0.42], [l, l], color=DARK, lw=1.1, zorder=3)
    ax.axhline(0, color=GREY, lw=1.2, zorder=1)
    ax.text(2.62, 1.2, "baseline\n(ratio 1.0)", ha="right", va="bottom", fontsize=6.2, color=SLATE)
    ax.set_xticks(x, TIERS)
    ax.set_ylim(0, 100)
    ax.set_ylabel(xlabel_base)
    ax.set_title(title, fontsize=8, loc="left", color=DARK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#E2E8F0", lw=0.6, zorder=0)


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.0))
panel(a, LIVE, "(a) against the live GPU culls", "% faster")
panel(b, WHOLE, "(b) against the whole-mesh draw", "% faster")
handles, labels = a.get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.02))
fig.text(0.5, 1.0, "Winner 149 (V3): bar = median; 0 % = baseline (ratio 1.0); black dash = least gain the 95 % interval allows.\n9 meshes, 108 views.",
         ha="center", va="bottom", fontsize=7, color=DARK)
fig.tight_layout(rect=(0, 0.08, 1, 0.92))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
