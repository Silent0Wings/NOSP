"""Result plot for idea 75: counted cost per mesh against the default SAH tree.

Numbers are read at run time from the record (read only):
  winning_ideas/_output/75_root_split_bvh_index/full/verdict.json
    key_metrics: ratio_vs_sah_<mesh> (gated tree / default SAH, counted, cap directions)
                 ci_upper_vs_sah_<mesh> (upper end of the 95 % bootstrap CI over whole directions)
  winning_ideas/_output/75_root_split_bvh_index/full/03_score/scores.json
    <mesh>.bar.arms.ratio_vs_sah["plain-bvh-index"] (plain bvh-index / default SAH, same views)

Counted cost, not timed. The baseline is the default SAH tree at 1.0.
Writes doc/repport/figures/winners/w075_root_split_v1_result.png (300 dpi).
"""
import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w075_root_split_v1_result.png"
VERDICT = ROOT / "winning_ideas" / "_output" / "75_root_split_bvh_index" / "full" / "verdict.json"
SCORES = ROOT / "winning_ideas" / "_output" / "75_root_split_bvh_index" / "full" / "03_score" / "scores.json"

DARK, ORANGE, GREY, SLATE, LIGHT = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#F4A261"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

LABEL = {
    "high_depth_complexity": "high depth complexity",
    "elongated_diagonal": "elongated diagonal",
    "ellipsoid_cluster": "ellipsoid cluster",
    "curved_torus": "curved torus",
    "suzane_lvl_1": "suzane level 1",
    "bunny": "bunny",
    "dragon_res4": "dragon res4",
    "dragon_res3": "dragon res3",
    "crytek_sponza": "crytek sponza",
}

verdict = json.loads(VERDICT.read_text(encoding="utf-8"))["key_metrics"]
scores = json.loads(SCORES.read_text(encoding="utf-8"))

rows = []
for mesh in LABEL:
    ratio = verdict["ratio_vs_sah_" + mesh]
    upper = verdict["ci_upper_" + mesh]
    plain = scores[mesh]["arms"]["ratio_vs_sah"]["plain-bvh-index"]
    rows.append((mesh, ratio, upper, plain))
rows.sort(key=lambda r: r[1], reverse=True)  # biggest gain at the bottom

fig, ax = plt.subplots(figsize=(7.0, 3.6))
for k, (mesh, ratio, upper, plain) in enumerate(rows):
    ax.plot([ratio, upper], [k, k], color=LIGHT, lw=3.0, solid_capstyle="butt", zorder=2)
    ax.plot(ratio, k, "o", color=ORANGE, ms=5.0, zorder=4)
    ax.plot(plain, k, "D", mfc="white", mec=GREY, mew=1.0, ms=4.2, zorder=3)
    ax.text(min(ratio, plain) - 0.005, k, f"{ratio:.3f}", va="center", ha="right",
            fontsize=6.5, color=DARK)

ax.axvline(1.0, color=SLATE, lw=0.9, ls="--", zorder=1)
ax.text(1.0, len(rows) - 0.35, "default SAH tree = 1.0", ha="center", va="bottom",
        fontsize=6.8, color=SLATE, bbox=dict(fc="white", ec="none", pad=1.5))
ax.set_yticks(range(len(rows)), [LABEL[r[0]] for r in rows])
ax.set_xlim(0.80, 1.06)
ax.set_ylim(-0.6, len(rows) - 0.1)
ax.set_xlabel("counted cost against the default SAH tree (left is cheaper)", color=DARK)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)
handles = [
    Line2D([], [], marker="o", ls="", color=ORANGE, ms=5, label="gated tree (idea 75)"),
    Line2D([], [], color=LIGHT, lw=3, label="95 % CI, upper end"),
    Line2D([], [], marker="D", ls="", mfc="white", mec=GREY, ms=4.2, label="plain bvh-index"),
]
ax.legend(handles=handles, loc="lower left", fontsize=6.3, frameon=False, handlelength=1.6)
fig.tight_layout()
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
