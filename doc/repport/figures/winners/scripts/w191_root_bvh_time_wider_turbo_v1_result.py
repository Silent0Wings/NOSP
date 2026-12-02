"""Result plot for idea 191: the same picker timed in Turbo, per mesh, against the default SAH tree.

Numbers read at run time from the record (read only):
  winning_ideas/_output/191_root_bvh_time_wider_turbo_confirm/full/gate_summary.md
    table "Turbo against 81's record, per mesh": columns
      triangles, Turbo pick / SAH, Turbo 95 % upper end, record pick / SAH (Performance),
      record 95 % upper end.

Filled points: Turbo (this idea). Hollow points: the Performance record of idea 81, same meshes.
The baseline is the default SAH tree at 1.0. Timed, one thread.
Writes doc/repport/figures/winners/w191_root_bvh_time_wider_turbo_v1_result.png (300 dpi).
"""
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w191_root_bvh_time_wider_turbo_v1_result.png"
TABLE = ROOT / "winning_ideas" / "_output" / "191_root_bvh_time_wider_turbo_confirm" / "full" / "gate_summary.md"

DARK, ORANGE, GREY, SLATE, LIGHT = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#F4A261"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

rows = []
for line in TABLE.read_text(encoding="utf-8").splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) >= 8 and re.fullmatch(r"\d+", cells[1] or "") and re.fullmatch(r"[\d.]+", cells[2] or ""):
        rows.append({
            "name": cells[0], "tri": int(cells[1]), "turbo": float(cells[2]),
            "turbo_up": float(cells[4]), "perf": float(cells[6]), "perf_up": float(cells[7]),
        })
assert len(rows) == 26, len(rows)


def label(name, tri):
    fam = re.sub(r"_[0-9a-f]{32}$", "", name).replace("_", " ")
    return f"{fam} ({tri:,})"


rows.sort(key=lambda r: r["tri"], reverse=True)
fig, ax = plt.subplots(figsize=(7.0, 4.9))
for k, r in enumerate(rows):
    ax.plot([r["turbo"], r["turbo_up"]], [k, k], color=LIGHT, lw=2.6, solid_capstyle="butt", zorder=2)
    ax.plot(r["perf"], k, "D", mfc="white", mec=GREY, mew=1.0, ms=3.8, zorder=3)
    ax.plot(r["turbo"], k, "o", color=ORANGE, ms=4.4, zorder=4)
    ax.text(max(r["turbo_up"], r["perf_up"]) + 0.012, k, f"{r['turbo']:.3f}", va="center",
            ha="left", fontsize=5.8, color=DARK,
            bbox=dict(facecolor="white", edgecolor="none", pad=0.6), zorder=5)

ax.axvline(1.0, color=SLATE, lw=0.9, ls="--", zorder=1)
ax.text(1.0, len(rows) - 0.3, "default SAH tree = 1.0", ha="center", va="bottom", fontsize=6.6, color=SLATE,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.2), zorder=6)
ax.set_yticks(range(len(rows)), [label(r["name"], r["tri"]) for r in rows], fontsize=6.2)
ax.set_xlim(0.05, 1.12)
ax.set_ylim(-0.6, len(rows) + 0.3)
ax.set_xlabel("timed traversal against the default SAH tree (left is faster)", color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
handles = [
    Line2D([], [], marker="o", ls="", color=ORANGE, ms=4.4, label="pick, Turbo (191)"),
    Line2D([], [], marker="D", ls="", mfc="white", mec=GREY, ms=3.8, label="record, Performance (81)"),
    Line2D([], [], color=LIGHT, lw=2.6, label="95 % CI, upper end (Turbo)"),
]
ax.legend(handles=handles, loc="upper left", fontsize=6.1, frameon=False, handlelength=1.6)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
