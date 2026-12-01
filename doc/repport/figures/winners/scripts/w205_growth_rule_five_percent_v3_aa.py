"""Trust check for idea 205: the A/A control per test mesh, against its limits.

Replaces the app crop: the cropped screenshot did not show the scene, so this data plot is used
instead (as the brief allows when no usable real picture exists).

Numbers read at run time from the record (read only):
  winning_ideas/_output/205_growth_rule_five_percent/full/09_summary/gate_summary.md
    test-mesh table: A/A ratio and A/A half-width per mesh (last two columns)
Limits from winning_ideas/205_growth_rule_five_percent/GRADUATION.md: ratio within 1.5 % of 1,
CI half-width at most 1.5 %.

Writes doc/repport/figures/winners/w205_growth_rule_five_percent_v3_aa.png (300 dpi).
"""
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w205_growth_rule_five_percent_v3_aa.png"
SUMMARY = ROOT / "winning_ideas" / "_output" / "205_growth_rule_five_percent" / "full" / "09_summary" / "gate_summary.md"

DARK, GREEN, RED, GREY, SLATE = "#1F2937", "#15803D", "#DC2626", "#94A3B8", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

pts = []
for line in SUMMARY.read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) >= 6 and cells[0].startswith(("F1_", "F2_", "F3_", "F4_")):
        pts.append((abs(float(cells[4]) - 1.0) * 100.0, float(cells[5]) * 100.0))
assert len(pts) == 12, len(pts)

fig, ax = plt.subplots(figsize=(7.0, 3.4))
ax.add_patch(Rectangle((0, 0), 1.5, 1.5, facecolor=GREEN, alpha=0.08, lw=0))
ax.axvline(1.5, color=RED, lw=0.9, ls="--")
ax.axhline(1.5, color=RED, lw=0.9, ls="--")
for err, hw in pts:
    ok = err <= 1.5 and hw <= 1.5
    ax.plot(err, hw, "o", ms=4.2, color=GREEN if ok else RED, mec=DARK, mew=0.4, zorder=3)
ax.text(1.52, 1.55, "half-width limit 1.5 %", fontsize=7.0, color=RED, va="bottom")
ax.text(1.52, 0.05, "ratio limit\n1.5 %", fontsize=7.0, color=RED, va="bottom")
ax.set_xlim(0, 2.2)
ax.set_ylim(0, 2.0)
ax.set_xlabel("A/A ratio: error from 1 (%)", fontsize=8.0, color=DARK)
ax.set_ylabel("CI half-width (%)", fontsize=8.0, color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
inside = sum(1 for e, h in pts if e <= 1.5 and h <= 1.5)
ax.legend(handles=[Line2D([], [], marker="o", ls="", color=GREEN, mec=DARK, ms=4.2,
                          label=f"test mesh inside the limits ({inside} of {len(pts)})")],
          loc="upper left", fontsize=7.5, frameon=False, handlelength=1.2)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "inside", inside, "of", len(pts))
