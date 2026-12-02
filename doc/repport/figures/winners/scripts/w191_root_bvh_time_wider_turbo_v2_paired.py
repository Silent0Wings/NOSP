"""Paired picture for idea 191: the same scene timed twice, in Performance and in Turbo.

Each line is one mesh: left point = Performance (the record of idea 81), right point = Turbo
(this idea). The lines show how much the two power modes agree per mesh. Both are the pick
against the default SAH tree in the same run design; the baseline is 1.0.

Numbers read at run time from the record (read only):
  winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/gate_summary.md
    table "Turbo against 81's record, per mesh": Turbo pick / SAH and record pick / SAH (Performance)
The stated agreement limit (within 1 point) is from winning_ideas/191_root_bvh_time_wider_turbo_confirm/GRADUATION.md.

Writes doc/repport/figures/winners/w191_root_bvh_time_wider_turbo_v2_paired.png (300 dpi).
"""
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w191_root_bvh_time_wider_turbo_v2_paired.png"
TABLE = ROOT / "winning_ideas" / "_output" / "191_root_bvh_time_wider_turbo_confirm" / "full" / "gate_summary.md"

DARK, ORANGE, GREY, SLATE, GREEN = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#15803D"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

rows = []
for line in TABLE.read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) >= 8 and re.fullmatch(r"\d+", cells[1] or "") and re.fullmatch(r"[\d.]+", cells[2] or ""):
        rows.append((cells[0], int(cells[1]), float(cells[6]), float(cells[2])))  # name, tri, perf, turbo
assert len(rows) == 26, len(rows)
rows.sort(key=lambda r: r[1], reverse=True)

fig, ax = plt.subplots(figsize=(7.0, 4.9))
for k, (name, tri, perf, turbo) in enumerate(rows):
    ax.plot([perf, turbo], [k, k], color=GREY, lw=1.0, zorder=2)
    ax.plot(perf, k, "D", mfc="white", mec=SLATE, mew=1.0, ms=3.8, zorder=3)
    ax.plot(turbo, k, "o", color=ORANGE, ms=4.2, zorder=4)
ax.axvline(1.0, color=SLATE, lw=0.9, ls="--", zorder=1)
ax.text(1.0, len(rows) - 0.3, "default SAH tree = 1.0", ha="center", va="bottom", fontsize=6.6, color=SLATE,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.2), zorder=6)
labels = [re.sub(r"_[0-9a-f]{32}$", "", n).replace("_", " ") + f" ({t:,})" for n, t, _, _ in rows]
ax.set_yticks(range(len(rows)), labels, fontsize=6.2)
ax.set_xlim(0.05, 1.12)
ax.set_ylim(-0.6, len(rows) + 0.3)
ax.set_xlabel("timed traversal against the default SAH tree (left is faster)", color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
handles = [
    Line2D([], [], marker="D", ls="", mfc="white", mec=SLATE, ms=3.8, label="Performance (81 record)"),
    Line2D([], [], marker="o", ls="", color=ORANGE, ms=4.2, label="Turbo (191)"),
]
ax.legend(handles=handles, loc="upper left", fontsize=6.3, frameon=False, handlelength=1.6)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "max gap points", round(max(abs(p - t) for _, _, p, t in rows) * 100, 2))
