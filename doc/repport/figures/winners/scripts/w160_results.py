"""Result plot for winner 160 (onion cache on the GPU, gated variant V2).

Numbers (all from the record):
  winning_ideas/_output/160_gpu_visibility_onion_cache/full/10_summary/gate_summary.md
    (rows V2 = gated, V3 = reported beside it; columns vs live median / CI upper, vs whole median / CI upper)
  winning_ideas/160_gpu_visibility_onion_cache/GRADUATION.md (Evidence line, same numbers)
Bar = median % faster. Dash = least gain the 95 % interval allows, i.e. 1 - CI upper ratio.
Writes: doc/repport/figures/winners/w160_results.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w160_results.png"))
ORANGE, LIGHT, GREY, DARK = "#E8701A", "#F4A261", "#94A3B8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
TIERS = ["T100k", "T250k", "T500k"]

LIVE = [("V2, gated (this winner)", [77.3, 64.1, 62.3], [0.2307, 0.3612, 0.3820], ORANGE),
        ("V3, reported only (149's best)", [83.0, 68.3, 67.2], [0.1760, 0.3222, 0.3355], LIGHT)]
WHOLE = [("V2, gated (this winner)", [15.4, 28.9, 44.5], [0.8612, 0.7176, 0.5650], ORANGE),
         ("V3, reported only (149's best)", [36.7, 37.1, 51.6], [0.6569, 0.6406, 0.4973], LIGHT)]


def panel(ax, series, title, ylabel):
    x = np.arange(len(TIERS))
    w = 0.36
    for i, (lab, med, ci, c) in enumerate(series):
        xs = x + (i - 0.5) * w
        hatch = "//" if i == 1 else None
        ax.bar(xs, med, w * 0.92, color=c, label=lab, zorder=2, hatch=hatch,
               edgecolor=GREY if hatch else c, lw=0.5)
        least = [100 * (1 - u) for u in ci]
        for xx, m, l in zip(xs, med, least):
            ax.text(xx, m + 1.2, f"{m:.1f}", ha="center", va="bottom", fontsize=6.5, color=DARK)
            ax.plot([xx - w * 0.42, xx + w * 0.42], [l, l], color=DARK, lw=1.1, zorder=3)
    ax.axhline(0, color=GREY, lw=1.2, zorder=1)
    ax.set_xticks(x, TIERS)
    ax.set_ylim(0, 100)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=8, loc="left", color=DARK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#E2E8F0", lw=0.6, zorder=0)


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.0))
panel(a, LIVE, "(a) against the live GPU culls", "% faster")
panel(b, WHOLE, "(b) against the whole-mesh draw", "% faster")
handles, labels = a.get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.02))
fig.text(0.5, 0.99,
         "Winner 160 (V2): bar = median; 0 % = baseline (ratio 1.0); black dash = least gain the 95 % interval allows.\n"
         "9 meshes, 108 views. V3 is faster than V2 and is shown only as a reported variant.",
         ha="center", va="top", fontsize=6.8, color=DARK)
fig.tight_layout(rect=(0, 0.08, 1, 0.9))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
