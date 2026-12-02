"""Result plot for winner 209 (many copies, one shared cache of hide masks).

Shows the frame-time ratio of the shared cache over each baseline, at 160 and 640 copies.
A ratio below 1 means the shared cache is faster. The dashed line at 1.0 is the baseline.
A tick marks the 95 % bootstrap upper end. The record gives only the upper end, not the lower end.

Sources (all numbers copied from the record, read only):
  playground/_output/209_many_copies_shared_cache_timed/full/09_summary/summary.md
    section "The four baselines" (ratio and CI upper per baseline and size),
    and section "Reported arms" (none used here).
  Gated arms: whole and live (the faster live arm, live_frustum at both sizes).
  Reported arms: live_hiz, tables_168 (winner 168), per_copy (one cache per copy).

Writes doc/repport/figures/winners/w209_result_ratio.png (300 dpi).
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w209_result_ratio.png"))

ORANGE = "#E8701A"
LIGHT = "#F4A261"
GREY = "#94A3B8"
RED = "#DC2626"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

# label, gated?, (ratio 160, upper 160), (ratio 640, upper 640)
# numbers: summary.md, "The four baselines"
ROWS = [
    ("Draw every copy whole", True, (0.193, 0.241), (0.126, 0.161)),
    ("Live culling (gated, CPU frustum test)", True, (0.483, 0.624), (0.348, 0.462)),
    ("Live culling + depth pyramid (GPU)", False, (0.334, 0.546), (0.322, 0.447)),
    ("Winner 168's stored tables", False, (0.620, 0.844), (0.449, 0.598)),
    ("One cache per copy", False, (1.003, 1.014), (1.010, 1.013)),
]

fig, ax = plt.subplots(figsize=(7.0, 3.6))
n = len(ROWS)
h = 0.34
for i, (label, gated, r160, r640) in enumerate(ROWS):
    y = n - 1 - i
    for (ratio, upper), off, base_col in ((r160, +h / 2 + 0.02, LIGHT), (r640, -h / 2 - 0.02, ORANGE)):
        beaten = ratio < 1.0
        col = base_col if beaten else RED
        ax.barh(y + off, ratio, height=h, color=col, edgecolor="none", zorder=2)
        ax.plot([upper, upper], [y + off - h * 0.35, y + off + h * 0.35], color=DARK, lw=1.0, zorder=3)
        ax.text(max(ratio, upper) + 0.02, y + off, f"{ratio:.2f} (upper {upper:.2f})",
                va="center", ha="left", fontsize=6.4, color=DARK)

ax.axvline(1.0, color=SLATE, lw=1.0, ls=(0, (4, 2)), zorder=1)
ax.text(0.985, n - 0.15, "baseline = 1.0", ha="right", va="top", fontsize=6.8, color=SLATE)

ax.set_yticks([n - 1 - i for i in range(n)])
labels = []
for label, gated, _, _ in ROWS:
    labels.append(label + ("  [gated]" if gated else "  [reported]"))
ax.set_yticklabels(labels, fontsize=7.2, color=DARK)
ax.set_xlim(0, 1.62)
ax.set_ylim(-0.6, n - 0.1)
ax.set_xlabel("Shared cache frame time / baseline frame time (below 1: shared cache faster)", color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)

handles = [
    Patch(color=LIGHT, label="160 copies, shared faster"),
    Patch(color=ORANGE, label="640 copies, shared faster"),
    Patch(color=RED, label="not faster (not beaten)"),
    Line2D([], [], color=DARK, lw=1.0, label="95 % bootstrap upper end"),
]
ax.legend(handles=handles, fontsize=6.4, frameon=False, loc="upper right", ncol=1,
          bbox_to_anchor=(1.0, 1.0))

fig.text(0.01, 0.005, "Median over 27 camera paths, run 2, primed caches. Values from the record. "
         "Source: full/09_summary/summary.md.", fontsize=5.8, color=SLATE, ha="left", va="bottom")
fig.tight_layout(rect=(0, 0.03, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
