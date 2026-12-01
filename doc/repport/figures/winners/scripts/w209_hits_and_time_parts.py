"""Second data plot for winner 209 (no real picture exists for 209 in the record).

Left: cache hit rate and network answers per frame, shared cache against one cache per copy,
at 160 and 640 copies (median over the timed rounds, from the summary).
Right: time by part of the shared cache's host time at 160 and 640 copies
(decision, draw, network answers; shares of the host parts as the summary gives them).

Sources (all numbers copied from the record, read only):
  playground/_output/209_many_copies_shared_cache_timed/full/09_summary/summary.md
    section "Stats per frame" (hit rate, network answers per frame, drawn whole),
    section "Time by part per frame" (rows S160|shared and S640|shared).

Writes doc/repport/figures/winners/w209_hits_and_time_parts.png (300 dpi).
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w209_hits_and_time_parts.png"))

ORANGE = "#E8701A"
LIGHT = "#F4A261"
GREY = "#94A3B8"
RED = "#DC2626"
DARK = "#1F2937"
SLATE = "#475569"
DEEP = "#9A3412"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

SIZES = ["160 copies", "640 copies"]

# summary.md, "Stats per frame": hit rate (%), network answers per frame
HIT_SHARED = [87.054, 82.424]
HIT_PERCOPY = [78.571, 37.178]
ANS_SHARED = [3.62, 8.62]
ANS_PERCOPY = [5.12, 16.00]

# summary.md, "Time by part per frame": shares of the host parts (%), arm shared
DECIDE = [76.3, 79.3]
DRAW = [12.5, 13.3]
ANSWERS = [0.5, 0.2]

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1.15, 1]})

x = np.arange(2)
w = 0.34
a.bar(x - w / 2, HIT_SHARED, w, color=ORANGE, label="shared cache (this idea)", zorder=2)
a.bar(x + w / 2, HIT_PERCOPY, w, color=GREY, label="one cache per copy", zorder=2)
for xx, v, n in zip(x - w / 2, HIT_SHARED, ANS_SHARED):
    a.text(xx, v + 1.5, f"{v:.0f} %\n{n:.1f} answers", ha="center", va="bottom", fontsize=6.2, color=DARK)
for xx, v, n in zip(x + w / 2, HIT_PERCOPY, ANS_PERCOPY):
    a.text(xx, v + 1.5, f"{v:.0f} %\n{n:.1f} answers", ha="center", va="bottom", fontsize=6.2, color=DARK)
a.set_xticks(x, SIZES)
a.set_ylim(0, 128)
a.set_yticks([0, 25, 50, 75, 100])
a.set_ylabel("cache hit rate (%), warm, median", color=DARK)
a.set_title("(a) hits and network answers per frame", fontsize=7.6, loc="left", color=DARK)
a.legend(fontsize=6.2, frameon=False, loc="upper left", ncol=1, bbox_to_anchor=(0.0, 1.0))

bw = 0.26
b.bar(x - bw, DECIDE, bw, color=DEEP, label="decision (lookup, ranking, camera)", zorder=2)
b.bar(x, DRAW, bw, color=ORANGE, label="draw", zorder=2)
b.bar(x + bw, ANSWERS, bw, color=LIGHT, label="network answers (batch)", zorder=2)
for xs, vals in ((x - bw, DECIDE), (x, DRAW), (x + bw, ANSWERS)):
    for xx, v in zip(xs, vals):
        b.text(xx, v + 1.2, f"{v:.1f}", ha="center", va="bottom", fontsize=6.2, color=DARK)
b.set_xticks(x, SIZES)
b.set_ylim(0, 100)
b.set_ylabel("share of the host parts (%)", color=DARK)
b.set_title("(b) time by part, shared cache", fontsize=7.6, loc="left", color=DARK)
b.legend(fontsize=6.0, frameon=False, loc="upper right", ncol=1)

for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE)

fig.tight_layout(w_pad=2.2)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
