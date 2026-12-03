"""Result plot for winner 222: the small 2 x 32 sine field against winner 183's atlas field and the whole draw.

Writes ../w222_result_plot.png (300 dpi, white background). Takes no arguments.

Numbers (all copied from the record; worst of seeds 1337, 2024 and 7, fresh views, per statue):
  winning_ideas/_output/222_sine_field_small_file/full/07_gate/summary.md   section 1 (the gate table):
      sine / field median and 95 % upper end, sine / whole median and 95 % upper end, and the result column
  winning_ideas/222_sine_field_small_file/GRADUATION.md                     Evidence line (same numbers)
  doc/ideas/catalog.json                                                    entry 222_sine_field_small_file, gate_note
  winning_ideas/_output/222_sine_field_small_file/full/verdict.json         gate: ratio <= 1.015, whole ratio < 1
The record gives a median and a 95 % upper end only (no lower end), so the bars run from the median to the upper end.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w222_result_plot.png"))

DARK = "#1F2937"
GREY = "#94A3B8"
SLATE = "#475569"
GREEN = "#15803D"
RED = "#DC2626"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

# statue, sine/field median, sine/field 95 % upper end, sine/whole median, sine/whole upper end, passes the gate
# source: 07_gate/summary.md section 1 (table "The gate"); result column as the record gives it
ROWS = [
    ("Happy Buddha", 0.9894, 0.9994, 0.7708, 0.7862, True),
    ("Lucy", 0.9577, 0.9732, 0.8161, 0.8300, True),
    ("Thai Statue", 0.9745, 0.9866, 0.8086, 0.8214, True),
    ("Stanford dragon", 0.9980, 1.0121, 0.8096, 0.8302, True),
    ("Armadillo", 1.0091, 1.0220, 0.8620, 0.8772, False),
]
N = len(ROWS)
YS = [N - 1 - i for i in range(N)]  # first statue on top

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.2), gridspec_kw={"wspace": 0.10})


def clean(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE, labelsize=7)


def draw(ax, med_idx, up_idx, xlim, text_dx):
    for y, r in zip(YS, ROWS):
        med, up, ok = r[med_idx], r[up_idx], r[5]
        col = GREEN if ok else RED
        ax.hlines(y, med, up, color=col, linewidth=2.4, zorder=2)
        ax.plot(med, y, "o", ms=5, color=col, mec="white", mew=0.6, zorder=3)
        ax.text(up + text_dx, y, f"{med:.4f} (upper {up:.4f})", va="center", ha="left",
                fontsize=6.2, color=DARK, zorder=5,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9))
    ax.set_xlim(*xlim)
    ax.set_ylim(-0.6, N + 0.35)
    ax.set_yticks(YS)
    clean(ax)


# (a) sine field against winner 183's atlas field, baseline 1.0, gate limit 1.015
draw(a, 1, 2, (0.94, 1.075), 0.003)
a.set_yticklabels([r[0] for r in ROWS])
a.axvline(1.0, color=GREY, linewidth=1.2, zorder=1)
a.axvline(1.015, color=DARK, linewidth=0.9, linestyle=(0, (4, 2)), zorder=1)
a.text(0.995, N - 0.25, "atlas = 1.0", ha="right", va="bottom", fontsize=6.2, color=SLATE)
a.text(1.02, N - 0.25, "gate limit 1.015", ha="left", va="bottom", fontsize=6.2, color=DARK)
a.set_title("(a) sine field / atlas field (frame time)", fontsize=7.8, loc="left", color=DARK)
a.set_xlabel("frame-time ratio, lower is faster", fontsize=7.2, color=SLATE)

# (b) sine field against the whole-statue draw, baseline 1.0, gate: below 1
draw(b, 3, 4, (0.72, 1.045), 0.003)
b.set_yticklabels([])
b.axvline(1.0, color=GREY, linewidth=1.2, zorder=1)
b.text(1.0, N - 0.25, "whole-mesh draw = 1.0", ha="right", va="bottom", fontsize=6.2, color=SLATE)
b.set_title("(b) sine field / whole-mesh draw (frame time)", fontsize=7.8, loc="left", color=DARK)
b.set_xlabel("frame-time ratio, lower is faster", fontsize=7.2, color=SLATE)

key = [
    Line2D([], [], color=GREEN, marker="o", linestyle="-", linewidth=2.4, markersize=4.5, mec="white",
           label="passes the gate"),
    Line2D([], [], color=RED, marker="o", linestyle="-", linewidth=2.4, markersize=4.5, mec="white",
           label="misses the gate (upper end over the limit)"),
    Line2D([], [], color=GREY, linewidth=1.2, label="baseline (1.0)"),
]
fig.legend(handles=key, loc="upper center", ncol=3, frameon=False, fontsize=6.8,
           bbox_to_anchor=(0.5, 0.02), handlelength=2.2)
fig.text(0.5, 1.0, "Idea 222: sine field against winner 183 (worst of 3 seeds, fresh views, median and 95 % upper end)",
         ha="center", va="top", fontsize=7.6, color=DARK, fontweight="bold")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
