"""Result plot for winner 212 (batched shared cache, judged on mean frame time).

Panel a: the gate ratio of the batched arm against each baseline (below 1 is faster), median over the 27 new
paths, worst of 3 model seeds. The whisker reaches the 95 % bootstrap upper end. The percentage is 1 minus the ratio.
Panel b: pooled mean frame time per arm in microseconds (every timed sample of the size, all paths and seeds).

Sources (numbers copied from the record, read only):
  winning_ideas/_output/212_batched_cache_mean_frame/full/07_summary/summary.md
    section "Gate: frame time saved by shared_batch": the four gate lines per size
      S160 against shared 0.312 (upper 0.487, 68.8 % less); live 0.395 (0.423, 60.5 % less);
           tables_168 0.536 (0.559, 46.4 % less)
      S640 against shared 0.326 (upper 0.488, 67.4 % less); live 0.333 (0.350, 66.7 % less);
           tables_168 0.445 (0.479, 55.5 % less)
    section "Reported: pooled mean and median frame time per arm" (mean values, microseconds)
  winning_ideas/_output/212_batched_cache_mean_frame/full/verdict.json (PASS 2 of 2)
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "w212_result_plot.png")

ORANGE = "#E8701A"
LIGHT = "#F4A261"
GREY = "#94A3B8"
LGREY = "#CBD5E1"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

# (ratio, upper end, percent less) per baseline: idea 209's shared arm, live culling, winner 168's tables
R160 = [(0.312, 0.487, 68.8), (0.395, 0.423, 60.5), (0.536, 0.559, 46.4)]
R640 = [(0.326, 0.488, 67.4), (0.333, 0.350, 66.7), (0.445, 0.479, 55.5)]

# pooled mean frame time, microseconds (summary.md, "pooled mean and median frame time per arm")
ARMS = ["Draw-\neverything", "Live frustum\nculling", "Winner 168's\ntables",
        "One cache\nper copy", "Idea 209's\nshared arm", "Batched shared\ncache (this idea)"]
M160 = [1207.1, 394.5, 298.7, 553.1, 513.3, 149.4]
M640 = [4770.8, 1640.6, 1258.9, 2516.7, 1600.5, 503.9]

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.6), gridspec_kw={"width_ratios": [1.0, 1.15]})

# ---------------------------------------------------------------- panel a: gate ratios
x = np.arange(3)
w = 0.36
for k, (rows, col, lab) in enumerate(((R160, ORANGE, "160 copies"), (R640, LIGHT, "640 copies"))):
    xs = x + (k - 0.5) * w
    r = np.array([t[0] for t in rows])
    up = np.array([t[1] for t in rows])
    pct = [t[2] for t in rows]
    a.bar(xs, r, w * 0.92, color=col, zorder=2, label=lab)
    a.errorbar(xs, r, yerr=[np.zeros(3), up - r], fmt="none", ecolor=DARK, elinewidth=0.8,
               capsize=2.5, zorder=3)
    for xx, rr, uu, pp in zip(xs, r, up, pct):
        a.text(xx, uu + 0.02, f"{rr:.2f}\n-{pp:.0f} %", ha="center", va="bottom",
               fontsize=5.8, color=DARK, linespacing=1.05)

a.axhline(1.0, color=SLATE, lw=0.9, ls=(0, (4, 2)), zorder=1)
a.text(2.6, 1.02, "baseline = 1.0", ha="right", va="bottom", fontsize=6.5, color=SLATE)
a.set_xticks(x, ["Idea 209's\narm", "Live frustum\nculling", "Winner 168's\ntables"], fontsize=7)
a.set_ylim(0, 1.32)
a.set_ylabel("batched cache / baseline\n(mean frame time, lower is faster)", fontsize=7.5)
a.set_title("(a) gate ratio, median over 27 paths", loc="left", fontsize=8, color=DARK)
a.legend(handles=[Patch(color=ORANGE, label="160 copies"), Patch(color=LIGHT, label="640 copies")],
         fontsize=6.5, frameon=False, loc="upper left", ncol=2, handlelength=1.2)
for s in ("top", "right"):
    a.spines[s].set_visible(False)
for s in ("left", "bottom"):
    a.spines[s].set_color(GREY)
a.tick_params(colors=SLATE, labelsize=7)

# ---------------------------------------------------------------- panel b: pooled mean frame time
y = np.arange(len(ARMS))[::-1]
h = 0.36
for vals, dy, base_col, batch_col, hatch in ((M160, h / 2, GREY, ORANGE, None),
                                              (M640, -h / 2, LGREY, LIGHT, "///")):
    colors = [batch_col if i == len(ARMS) - 1 else base_col for i in range(len(ARMS))]
    b.barh(y + dy, vals, h * 0.9, color=colors, hatch=hatch,
           edgecolor=SLATE if hatch else "none", linewidth=0.4, zorder=2)
    for yy, vv in zip(y + dy, vals):
        b.text(vv + 60, yy, f"{vv:,.0f}", va="center", ha="left", fontsize=6.2, color=DARK)

b.set_yticks(y, ARMS, fontsize=6.6)
b.set_xlim(0, 6300)
b.set_xlabel("pooled mean frame time (microseconds)", fontsize=7.5)
b.set_title("(b) mean frame time per arm", loc="left", fontsize=8, color=DARK)
b.legend(handles=[Patch(facecolor=GREY, label="160 copies"),
                  Patch(facecolor="white", edgecolor=SLATE, hatch="///", label="640 copies")],
         fontsize=6.5, frameon=False, loc="lower right")
for s in ("top", "right"):
    b.spines[s].set_visible(False)
for s in ("left", "bottom"):
    b.spines[s].set_color(GREY)
b.tick_params(colors=SLATE, labelsize=7)

fig.text(0.01, 0.005, "Orange: this idea. Grey: baselines. Values from the record (full run, 07_summary/summary.md).",
         fontsize=6.3, color=SLATE, ha="left", va="bottom")
fig.tight_layout(rect=(0, 0.035, 1, 1), w_pad=1.6)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
