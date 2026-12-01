"""Result plot for winner 180 (two-layer prefetch onion: layer 2 computes the next zone ahead of time).

Numbers (all from the record):
  winning_ideas/_output/180_two_layer_prefetch_onion/full/13_summary/gate_summary.md
    (gate table: own path vs V2, own path vs whole mesh, 0.5 deg path vs V2, with CI upper ends)
  winning_ideas/180_two_layer_prefetch_onion/GRADUATION.md (Evidence line, same numbers)
Bar = median % faster. Dash = least gain the 95 % interval allows, i.e. 1 - CI upper ratio.
Left: against the plain whole-mesh draw. Right: against winner 160's V2 setting, on two camera paths.
Writes: doc/repport/figures/winners/w180_results.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w180_results.png"))
ORANGE, LIGHT, SLATE, GREY, DARK = "#E8701A", "#F4A261", "#475569", "#94A3B8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
TIERS = ["T100k", "T250k", "T500k"]

WHOLE = [("own path (this winner's gate)", [40.5, 39.9, 52.0], [0.6116, 0.6105, 0.4931], ORANGE)]
V2 = [("own path (gate)", [29.8, 14.2, 11.5], [0.7099, 0.8601, 0.8862], ORANGE),
      ("0.5 degrees per frame path", [52.3, 27.9, 25.3], [0.4814, 0.7244, 0.7531], LIGHT)]


def panel(ax, series, title, ylabel):
    x = np.arange(len(TIERS))
    n = len(series)
    w = 0.7 / n
    for i, (lab, med, ci, c) in enumerate(series):
        xs = x + (i - (n - 1) / 2) * w
        ax.bar(xs, med, w * 0.92, color=c, label=lab, zorder=2)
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


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.1))
panel(a, WHOLE, "(a) against the whole-mesh draw", "% faster")
panel(b, V2, "(b) against winner 160's V2 setting", "% faster")
handles, labels = b.get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.02))
fig.text(0.5, 0.99,
         "Winner 180: bar = median; 0 % = baseline (ratio 1.0); black dash = least gain the 95 % interval allows.\n"
         "9 meshes, 108 held-out views, 3 seeds. Prefetch work is inside the timed frame.",
         ha="center", va="top", fontsize=6.8, color=DARK)
fig.tight_layout(rect=(0, 0.08, 1, 0.9))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
