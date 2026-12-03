"""Result plot for winner 211 (shared cache with one batched network call per frame).

Writes doc/repport/figures/winners/w211_result_gate.png.

Every number is copied from the record:
  winning_ideas/_output/211_shared_cache_non_blocking_batch/full/06_summary/summary.md
    section "Gate baselines": ratio and 95 % bootstrap upper end, per scene size
      against shared (idea 209's cache): S160 0.971 (1.002), S640 0.998 (1.001)
      against live (faster of live_frustum, live_hiz): S160 0.361 (0.404), S640 0.300 (0.336)
      against tables_168 (winner 168): S160 0.459 (0.566), S640 0.389 (0.439)
  winning_ideas/211_shared_cache_non_blocking_batch/GRADUATION.md
    verdict: FAIL 0 of 2 under the gate fixed before the run; PASS 2 of 2 under the owner's
    changed first leg (limit 1.015, decision 321). The 1.015 tolerance band is that limit.

Schematic only where stated; the bars are the record's numbers, nothing else.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, os.pardir, "w211_result_gate.png")
OUT = os.path.normpath(OUT)

DARK = "#1F2937"
ORANGE = "#E8701A"
LIGHT = "#F4A261"
GREY = "#94A3B8"
RED = "#DC2626"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

BASELINES = ["against idea 209's\nshared cache", "against live\nfrustum culling", "against winner 168's\nstored tables"]
# (ratio, 95 % upper end) per scene size, from summary.md "Gate baselines"
RATIO_160 = [(0.971, 1.002), (0.361, 0.404), (0.459, 0.566)]
RATIO_640 = [(0.998, 1.001), (0.300, 0.336), (0.389, 0.439)]

x = np.arange(3)
w = 0.34
fig, ax = plt.subplots(figsize=(7.0, 3.3))

ax.axhspan(1.0, 1.015, color=RED, alpha=0.10, lw=0, zorder=0)
ax.axhline(1.0, color=DARK, lw=0.9, ls=(0, (4, 2)), zorder=1)
ax.text(2.52, 1.02, "baseline = 1", ha="right", va="bottom", fontsize=7.2, color=DARK)

for k, (vals, col, off) in enumerate(((RATIO_160, ORANGE, -w / 2), (RATIO_640, LIGHT, w / 2))):
    r = np.array([v[0] for v in vals])
    hi = np.array([v[1] for v in vals])
    xs = x + off
    ax.bar(xs, r, w * 0.9, color=col, edgecolor="white", linewidth=0.5, zorder=2)
    # line from the median ratio to the 95 % upper end
    ax.vlines(xs, r, hi, color=DARK, lw=1.0, zorder=3)
    ax.hlines(hi, xs - w * 0.18, xs + w * 0.18, color=DARK, lw=1.0, zorder=3)
    for xx, rr, hh in zip(xs, r, hi):
        ax.text(xx, hh + 0.035, f"{rr:.3f}", ha="center", va="bottom", fontsize=7, color=DARK)

ax.set_xticks(x, BASELINES)
ax.set_ylim(0, 1.32)
ax.set_xlim(-0.6, 2.6)
ax.set_ylabel("batch frame time / baseline\n(median of 27 paths)")

handles = [
    Patch(facecolor=ORANGE, label="160 copies (bar = median ratio)"),
    Patch(facecolor=LIGHT, label="640 copies (bar = median ratio)"),
    Patch(facecolor="white", edgecolor=DARK, label="black line: up to the 95 % upper end"),
    Patch(facecolor=RED, alpha=0.25, edgecolor="none", label="1.015 tolerance (equal)"),
]
ax.legend(handles=handles, fontsize=6.8, frameon=False, loc="upper right", ncol=2,
          handlelength=1.4, columnspacing=1.0)

for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)

fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
