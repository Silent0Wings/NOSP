"""Trust check for idea 81: the A/A control per mesh against its limits.

Numbers read at run time from the record (read only):
  winning_ideas/_output/81_root_bvh_time_wider/full/verdict.json
    key_metrics: aa_ratio_<mesh> (the default SAH tree timed against a second copy of itself)
                 aa_half_width_<mesh> (CI half-width of that A/A ratio)
Limits from winning_ideas/81_root_bvh_time_wider/GRADUATION.md: ratio within 0.25 % of 1,
half-width at most 0.5 %.

Each point is one mesh. Green inside the allowed corner, red outside.
Writes doc/repport/figures/winners/w081_root_bvh_time_wider_v3_aa.png (300 dpi).
"""
import json
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w081_root_bvh_time_wider_v3_aa.png"
VERDICT = ROOT / "winning_ideas" / "_output" / "81_root_bvh_time_wider" / "full" / "verdict.json"

DARK, GREEN, RED, GREY, SLATE = "#1F2937", "#15803D", "#DC2626", "#94A3B8", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

km = json.loads(VERDICT.read_text(encoding="utf-8"))["key_metrics"]
names = [k[len("aa_ratio_"):] for k in km if k.startswith("aa_ratio_")]
pts = []
for n in names:
    err = abs(km["aa_ratio_" + n] - 1.0) * 100.0
    hw = km["aa_half_width_" + n] * 100.0
    pts.append((err, hw))

fig, ax = plt.subplots(figsize=(7.0, 3.4))
ax.add_patch(Rectangle((0, 0), 0.25, 0.5, facecolor=GREEN, alpha=0.08, lw=0))
ax.axvline(0.25, color=RED, lw=0.9, ls="--")
ax.axhline(0.5, color=RED, lw=0.9, ls="--")
for err, hw in pts:
    ok = err <= 0.25 and hw <= 0.5
    ax.plot(err, hw, "o", ms=4.2, color=GREEN if ok else RED, mec=DARK, mew=0.4, zorder=3)
ax.text(0.26, 0.515, "half-width limit 0.5 %", fontsize=7.0, color=RED, va="bottom")
ax.text(0.255, 0.02, "ratio limit\n0.25 %", fontsize=7.0, color=RED, va="bottom")
ax.set_xlim(0, 0.35)
ax.set_ylim(0, 0.6)
ax.set_xlabel("A/A ratio: error from 1 (%)", fontsize=8.0, color=DARK)
ax.set_ylabel("CI half-width (%)", fontsize=8.0, color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
handles = [Line2D([], [], marker="o", ls="", color=GREEN, mec=DARK, ms=4.2,
                  label=f"mesh inside the limits ({len(pts)} of {len(pts)})")]
ax.legend(handles=handles, loc="upper left", fontsize=7.5, frameon=False, handlelength=1.2)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "points", len(pts), "max err", max(p[0] for p in pts), "max hw", max(p[1] for p in pts))
