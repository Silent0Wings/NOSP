"""Result plot for idea 81: timed traversal per mesh against the default SAH tree (Performance).

Numbers read at run time from the record (read only):
  winning_ideas/_output/81_root_bvh_time_wider/full/verdict.json
    key_metrics: ratio_vs_sah_<mesh> (pick / default SAH, median traversal time, cap directions)
                 ci_upper_vs_sah_<mesh> (upper end of the 95 % bootstrap CI over whole directions)
  winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/gate_summary.md
    table "Turbo against 81's record": triangles per mesh (only the triangle column is used here)

Timed in the Performance power plan, one thread. The baseline is the default SAH tree at 1.0.
Writes doc/repport/figures/winners/w081_root_bvh_time_wider_v1_result.png (300 dpi).
"""
import json
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w081_root_bvh_time_wider_v1_result.png"
VERDICT = ROOT / "winning_ideas" / "_output" / "81_root_bvh_time_wider" / "full" / "verdict.json"
TABLE = ROOT / "winning_ideas" / "_output" / "191_root_bvh_time_wider_turbo_confirm" / "full" / "gate_summary.md"

DARK, ORANGE, GREY, SLATE, LIGHT = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#F4A261"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

verdict = json.loads(VERDICT.read_text(encoding="utf-8"))["key_metrics"]
names = [k[len("ratio_vs_sah_"):] for k in verdict if k.startswith("ratio_vs_sah_")]

tri = {}
for line in TABLE.read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) >= 2 and re.fullmatch(r"\d+", cells[1] or ""):
        tri[cells[0]] = int(cells[1])


def label(name):
    fam = re.sub(r"_[0-9a-f]{32}$", "", name).replace("_", " ")
    return f"{fam} ({tri[name]:,})"


rows = [(n, verdict["ratio_vs_sah_" + n], verdict["ci_upper_vs_sah_" + n]) for n in names]
rows.sort(key=lambda r: tri[r[0]], reverse=True)  # largest mesh at the top

fig, ax = plt.subplots(figsize=(7.0, 4.9))
for k, (n, ratio, upper) in enumerate(rows):
    ax.plot([ratio, upper], [k, k], color=LIGHT, lw=2.6, solid_capstyle="butt", zorder=2)
    ax.plot(ratio, k, "o", color=ORANGE, ms=4.4, zorder=3)
    ax.text(ratio - 0.014, k, f"{ratio:.3f}", va="center", ha="right", fontsize=5.8, color=DARK)

ax.axvline(1.0, color=SLATE, lw=0.9, ls="--", zorder=1)
ax.text(1.0, len(rows) - 0.3, "default SAH tree = 1.0", ha="center", va="bottom",
        fontsize=6.6, color=SLATE, bbox=dict(fc="white", ec="none", pad=1.5))
ax.set_yticks(range(len(rows)), [label(r[0]) for r in rows], fontsize=6.2)
ax.set_xlim(0.0, 1.12)
ax.set_ylim(-0.6, len(rows) + 0.3)
ax.set_xlabel("timed traversal against the default SAH tree (left is faster)", color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
handles = [
    Line2D([], [], marker="o", ls="", color=ORANGE, ms=4.4, label="pick, Performance (81)"),
    Line2D([], [], color=LIGHT, lw=2.6, label="95 % CI, upper end"),
]
ax.legend(handles=handles, loc="upper left", fontsize=6.3, frameon=False, handlelength=1.6)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
