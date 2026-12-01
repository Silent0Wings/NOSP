"""Result plot for winner 165 (configurable onion cache: K = 4 anchors, 4-degree zone, tuned).

Numbers (all from the record):
  winning_ideas/_output/165_configurable_onion_cache/full/08_summary/gate_summary.md
    (rows per_view and tour; columns vs V2 median / CI upper, vs whole median / CI upper)
  winning_ideas/165_configurable_onion_cache/GRADUATION.md (Evidence line, same numbers)
Bar = median % faster. Dash = least gain the 95 % interval allows, i.e. 1 - CI upper ratio.
Baseline 0 % = ratio 1.0: left, winner 160's V2 setting timed in the same tool; right, the plain whole-mesh draw.
Writes: doc/repport/figures/winners/w165_results.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w165_results.png"))
ORANGE, LIGHT, GREY, DARK = "#E8701A", "#F4A261", "#94A3B8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
TIERS = ["T100k", "T250k", "T500k"]

V2 = [("per view (gated protocol)", [31.1, 14.7, 12.1], [0.6976, 0.8556, 0.8823], ORANGE),
      ("tour (cache kept while moving)", [35.8, 17.8, 13.6], [0.6500, 0.8250, 0.8668], LIGHT)]
WHOLE = [("per view (gated protocol)", [42.0, 40.3, 51.7], [0.5969, 0.6070, 0.4963], ORANGE),
         ("tour (cache kept while moving)", [46.7, 42.6, 53.1], [0.5497, 0.5844, 0.4846], LIGHT)]


def panel(ax, series, title, ylabel):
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
    ax.set_xticks(x, TIERS)
    ax.set_ylim(0, 100)
    ax.set_ylabel(ylabel)
    ax.set_title(title, fontsize=8, loc="left", color=DARK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#E2E8F0", lw=0.6, zorder=0)


fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.0))
panel(a, V2, "(a) against winner 160's V2 setting", "% faster")
panel(b, WHOLE, "(b) against the whole-mesh draw", "% faster")
handles, labels = a.get_legend_handles_labels()
fig.legend(handles, labels, loc="lower center", ncol=2, frameon=False, fontsize=7, bbox_to_anchor=(0.5, -0.02))
fig.text(0.5, 0.99,
         "Winner 165: bar = median; 0 % = baseline (ratio 1.0); black dash = least gain the 95 % interval allows.\n"
         "9 meshes, 108 held-out views, anchors tuned on separate views.",
         ha="center", va="top", fontsize=6.8, color=DARK)
fig.tight_layout(rect=(0, 0.08, 1, 0.9))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
