"""Trust check for idea 191: the A/A control in Turbo, per mesh, against its limits.

Numbers read at run time from the record (read only):
  winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/gate_summary.md
    table "A/A control (sah_b against sah)": ratio, error from 1, half-width per mesh
Limits from winning_ideas/191_root_bvh_time_wider_turbo_confirm/GRADUATION.md: ratio within 0.25 % of 1,
CI half-width at most 0.5 %.

Writes doc/repport/figures/winners/w191_root_bvh_time_wider_turbo_v3_aa.png (300 dpi).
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
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w191_root_bvh_time_wider_turbo_v3_aa.png"
TABLE = ROOT / "winning_ideas" / "_output" / "191_root_bvh_time_wider_turbo_confirm" / "full" / "gate_summary.md"

DARK, GREEN, RED, GREY, SLATE = "#1F2937", "#15803D", "#DC2626", "#94A3B8", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

pts = []
in_aa = False
for line in TABLE.read_text(encoding="utf-8").splitlines():
    if line.startswith("## A/A control"):
        in_aa = True
        continue
    if in_aa and line.startswith("## "):
        break
    if in_aa:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and re.fullmatch(r"[\d.]+", cells[2] or "") and re.fullmatch(r"[\d.]+", cells[3] or ""):
            pts.append((float(cells[2]) * 100.0, float(cells[3]) * 100.0))
assert len(pts) == 26, len(pts)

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
                  label=f"mesh inside the limits ({sum(1 for e, h in pts if e <= 0.25 and h <= 0.5)} of {len(pts)})")]
ax.legend(handles=handles, loc="upper left", fontsize=7.5, frameon=False, handlelength=1.2)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "max err", round(max(p[0] for p in pts), 3), "max hw", round(max(p[1] for p in pts), 3))
