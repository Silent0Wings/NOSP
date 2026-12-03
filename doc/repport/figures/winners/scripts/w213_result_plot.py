"""Result plot for winner 213 (batched shared cache on mixed scenes of nine meshes).

Writes doc/repport/figures/winners/w213_result_plot.png (300 dpi).

Numbers, all copied from the record:
  playground/_output/213_batched_cache_mixed_scenes/full/07_summary/summary.md
    section "Gate: frame time saved by shared_batch":
      S160 against shared 0.963 (95 % upper end 0.989); against live 0.497 (0.519);
      against tables_168 0.673 (0.700).
      S640 against shared 0.926 (0.990); against live 0.407 (0.471);
      against tables_168 0.563 (0.661).
    section "Reported: pooled mean and median frame time per arm" (microseconds, mean):
      S160: draw_all 3447.2, live_frustum 1482.6, tables_168 1098.4, shared 675.4, batch 637.8.
      S640: draw_all 13839.2, live_frustum 5587.6, tables_168 4165.7, shared 3320.2, batch 1927.8.
  playground/_output/213_batched_cache_mixed_scenes/full/verdict.json (gate limit 1.015 for the
  fixed shared cache, 1 for live culling and winner 168's tables; verdict PASS 2 of 2).
  winning_ideas/213_batched_cache_mixed_scenes/GRADUATION.md (same gate numbers).
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "w213_result_plot.png")

ORANGE = "#E8701A"
LIGHT = "#F4A261"
GREY = "#94A3B8"
SLATE = "#475569"
DARK = "#1F2937"
RED = "#DC2626"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

# ---- panel a: ratio of mean frame time, batch / baseline (below 1.0 = batch faster)
BASES = ["Live frustum\nculling", "Winner 168's\ntables", "Fixed shared\ncache"]
RATIO_160 = [0.497, 0.673, 0.963]
UPPER_160 = [0.519, 0.700, 0.989]
RATIO_640 = [0.407, 0.563, 0.926]
UPPER_640 = [0.471, 0.661, 0.990]

# ---- panel b: pooled mean frame time, microseconds (every timed sample of the size)
ARMS = ["Draw-everything", "Live frustum culling", "Winner 168's tables",
        "Fixed shared cache", "Batch (213)"]
MEAN_160 = [3447.2, 1482.6, 1098.4, 675.4, 637.8]
MEAN_640 = [13839.2, 5587.6, 4165.7, 3320.2, 1927.8]

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"width_ratios": [1.0, 1.05]})

# panel a
x = range(len(BASES))
w = 0.36
for i, (vals, uppers, col, lab) in enumerate(((RATIO_160, UPPER_160, LIGHT, "160 objects"),
                                              (RATIO_640, UPPER_640, ORANGE, "640 objects"))):
    xs = [xx + (i - 0.5) * w for xx in x]
    a.bar(xs, vals, w * 0.92, color=col, edgecolor=DARK, linewidth=0.5, zorder=2)
    for xx, v, u in zip(xs, vals, uppers):
        a.plot([xx - w * 0.36, xx + w * 0.36], [u, u], color=DARK, linewidth=1.1, zorder=3)
        a.text(xx, v - 0.035, f"{v:.2f}", ha="center", va="top", fontsize=6.6, color=DARK, zorder=4)
a.axhline(1.0, color=RED, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
a.text(-0.52, 1.015, "ratio 1.0 = baseline", fontsize=6.4, color=RED, va="bottom", ha="left")
a.set_xticks(list(x), BASES, fontsize=6.8)
a.set_ylim(0, 1.42)
a.set_ylabel("batch frame time / baseline (lower is faster)", fontsize=7.2)
a.set_title("(a) mean frame time, median over 27 paths", fontsize=7.6, loc="left", color=DARK)
handles = [Patch(facecolor=LIGHT, edgecolor=DARK, linewidth=0.5, label="160 objects"),
           Patch(facecolor=ORANGE, edgecolor=DARK, linewidth=0.5, label="640 objects"),
           Line2D([], [], color=DARK, linewidth=1.1, label="95 % upper end")]
a.legend(handles=handles, fontsize=6.2, frameon=False, loc="upper left", ncol=3,
         handlelength=1.4, columnspacing=1.0, bbox_to_anchor=(0.0, 1.0))

# panel b
y = list(range(len(ARMS)))[::-1]
h = 0.36
for i, (vals, col, lab) in enumerate(((MEAN_160, LIGHT, "160 objects"), (MEAN_640, ORANGE, "640 objects"))):
    ys = [yy + (0.5 - i) * h for yy in y]
    b.barh(ys, vals, h * 0.92, color=col, edgecolor=DARK, linewidth=0.5, zorder=2)
    for yy, v in zip(ys, vals):
        b.text(v + 150, yy, f"{v:,.0f}", va="center", ha="left", fontsize=6.2, color=DARK)
b.set_yticks(y, ARMS, fontsize=6.8)
b.get_yticklabels()[0].set_color(SLATE)
b.set_xlim(0, 17500)
b.set_xlabel("mean frame time (microseconds, pooled)", fontsize=7.2)
b.set_title("(b) pooled mean frame time per arm", fontsize=7.6, loc="left", color=DARK)
b.legend(handles=[Patch(facecolor=LIGHT, edgecolor=DARK, linewidth=0.5, label="160 objects"),
                  Patch(facecolor=ORANGE, edgecolor=DARK, linewidth=0.5, label="640 objects")],
         fontsize=6.2, frameon=False, loc="lower right", handlelength=1.4)

for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE, labelsize=6.8)

fig.tight_layout(w_pad=1.6)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
