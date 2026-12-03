"""Result plot for winner 145 (table against live occlusion culling).

Numbers, all from the record (nothing else):
  winning_ideas/_output/145_table_vs_live_occlusion/full/06_summary/gate_summary.md
    (same text in playground/_output/145_table_vs_live_occlusion/full/06_summary/gate_summary.md)
    - table vs live, % faster (gate table, "table 98.9 % faster" etc.): 98.9, 99.0, 99.0 (T100k, T250k, T500k)
    - table vs whole mesh with back-face culling, % faster (reported table): 17.9, 15.5, 28.6
    - table / whole mesh, CI upper end (per-tier note): 0.8259, 0.8521, 0.7207
    - whole mesh with back-face culling only vs live, % faster (reported table): 98.7, 98.8, 98.7
  winning_ideas/145_table_vs_live_occlusion/verdict.json is playground/_output/.../full/verdict.json:
    PASS, 3 of 3 tiers.
  The 95 % bound drawn in panel (a) is 1 minus the record's CI upper end, computed here:
    17.4, 14.8, 27.9 % (a bound: the gain is at least this with 95 % confidence).

Writes doc/repport/figures/winners/w145_result.png (300 dpi, white, bbox tight).
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w145_result.png"))

ORANGE = "#E8701A"
GREY = "#94A3B8"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

TIERS = ["T100k", "T250k", "T500k"]

# panel (a): table vs whole mesh (back-face culling on both)
gain_whole = [17.9, 15.5, 28.6]
ci_ratio_upper = [0.8259, 0.8521, 0.7207]
bound_whole = [round((1.0 - r) * 100.0, 1) for r in ci_ratio_upper]  # 17.4, 14.8, 27.9

# panel (b): against live GPU occlusion culling (the gate baseline)
gain_live = [98.9, 99.0, 99.0]
gain_whole_backface_vs_live = [98.7, 98.8, 98.7]

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1.0, 1.0]})

# ---- panel (a)
y = list(range(len(TIERS)))
a.axvline(0, color=DARK, linewidth=1.0)
a.text(0.4, -0.75, "whole-mesh draw = 0 %", fontsize=6.8, color=DARK, va="bottom", ha="left")
a.barh(y, gain_whole, height=0.5, color=ORANGE, zorder=2)
for yy, g, bnd in zip(y, gain_whole, bound_whole):
    a.plot([bnd, bnd], [yy - 0.27, yy + 0.27], color=DARK, linewidth=1.4, zorder=3)
    a.text(g + 0.8, yy, f"{g:.1f} %", va="center", ha="left", fontsize=7.5, color=DARK)
a.set_yticks(y, TIERS)
a.set_xlim(0, 38)
a.set_ylim(len(TIERS) - 0.4, -1.0)
a.set_xlabel("% faster than the whole-mesh draw")
a.set_title("(a) table against the whole-mesh draw", fontsize=7.8, loc="left", color=DARK)
a.legend(handles=[Patch(color=ORANGE, label="table, median of 9 meshes"),
                  Line2D([], [], color=DARK, linewidth=1.4, label="95 % bound (at least)")],
         fontsize=6.4, frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, -0.27),
         handlelength=1.2, columnspacing=1.0)

# ---- panel (b)
x = list(range(len(TIERS)))
w = 0.36
bars_t = b.bar([xx - w / 2 for xx in x], gain_live, w, color=ORANGE, label="table")
bars_w = b.bar([xx + w / 2 for xx in x], gain_whole_backface_vs_live, w, color=GREY,
               label="whole-mesh draw")
for bars in (bars_t, bars_w):
    for rect in bars:
        b.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 1.0, f"{rect.get_height():.1f}",
               ha="center", va="bottom", fontsize=6.6, color=DARK)
b.set_xticks(x, TIERS)
b.set_ylim(0, 130)
b.set_yticks([0, 25, 50, 75, 100])
b.set_ylabel("% faster than live GPU culling")
b.set_title("(b) against live GPU culling (baseline of the gate)", fontsize=7.8, loc="left", color=DARK)
b.legend(fontsize=6.4, frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(0.5, 1.0),
         handlelength=1.0, columnspacing=0.8)

for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE, labelsize=7.5)

fig.text(0.5, -0.02, "Gate PASS 3 of 3. Live GPU culling is a weak baseline (slower than the whole-mesh draw), so both bars sit near 99 %; the "
                     "gain that counts is panel (a).", ha="center", va="top", fontsize=7.0, color=SLATE)

fig.tight_layout(w_pad=2.0)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
