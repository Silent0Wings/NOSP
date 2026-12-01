"""Result plot for winner 162: the table's frame cost against the two baselines, per size tier.

Numbers (all from the record, read at run time; nothing is typed in by hand):
- winning_ideas/_output/162_shadow_caster_table_tuned_baseline/full/09_score/scores.json
  units.<tier>.gate       : table / tuned flat light-frustum test, median, ci_lower, ci_upper,
                            per_mesh (worst of 3 seeds per mesh)
  units.<tier>.gate_full  : table / whole-mesh draw, the same fields
- winning_ideas/_output/162_shadow_caster_table_tuned_baseline/full/10_summary/gate_summary.md
  the same medians and CI upper ends are checked against this table; a mismatch stops the script.

Ratio = table frame cost / baseline frame cost (GPU pass + CPU decision + CPU hand-off).
Below 1 the table is faster. The dashed line at 1.0 is the baseline itself.
The bar is the 95 % bootstrap range (10000 resamples over light directions, from scores.json).

Writes doc/repport/figures/winners/w162_result_ratio.png (300 dpi, white).
"""
import json
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = Path(__file__).resolve()
REPO = HERE.parents[5]
REC = REPO / "winning_ideas" / "_output" / "162_shadow_caster_table_tuned_baseline" / "full"
SCORES = REC / "09_score" / "scores.json"
SUMMARY = REC / "10_summary" / "gate_summary.md"
OUT = HERE.parents[1] / "w162_result_ratio.png"

DARK = "#1F2937"
ORANGE = "#E8701A"
GREY = "#94A3B8"
GREEN = "#15803D"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

TIERS = ["T100k", "T250k", "T500k"]
scores = json.loads(SCORES.read_text(encoding="utf-8"))
summary = SUMMARY.read_text(encoding="utf-8")

# cross-check the record: the markdown table rows must match scores.json to 4 decimals
for t in TIERS:
    m = re.search(
        r"\|\s*%s\s*\|\s*\d+\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|" % t,
        summary)
    assert m, "row for %s not found in gate_summary.md" % t
    g, f = scores["units"][t]["gate"], scores["units"][t]["gate_full"]
    assert abs(round(g["median"], 4) - float(m.group(1))) < 1e-9, t
    assert abs(round(f["median"], 4) - float(m.group(2))) < 1e-9, t
    assert abs(round(g["ci_upper"], 4) - float(m.group(3))) < 1e-9, t
    assert abs(round(f["ci_upper"], 4) - float(m.group(4))) < 1e-9, t


def panel(ax, key, title, show_labels):
    ax.axvspan(0.0, 1.0, color=GREEN, alpha=0.06, lw=0)
    ax.axvline(1.0, color=GREY, ls="--", lw=1.1, zorder=1)
    for i, t in enumerate(TIERS):
        y = 2 - i
        g = scores["units"][t][key]
        med, lo, hi = g["median"], g["ci_lower"], g["ci_upper"]
        # 95 % range of the ratio
        ax.plot([lo, hi], [y, y], color=ORANGE, lw=5.0, alpha=0.35, solid_capstyle="butt", zorder=2)
        # worst seed of each mesh
        for v in g["per_mesh"].values():
            ax.plot(v, y - 0.24, "o", ms=3.2, color=DARK, alpha=0.75, zorder=3)
        # median
        ax.plot(med, y, "o", ms=7, mfc=ORANGE, mec="white", mew=0.8, zorder=4)
        ax.text(0.27, y + 0.30, "median %.2f, %.1f %% faster" % (med, (1 - med) * 100),
                ha="left", va="center", fontsize=7.5, color=DARK)
    ax.set_xlim(0.25, 1.12)
    ax.set_ylim(-0.6, 2.6)
    ax.set_yticks([2, 1, 0])
    ax.set_yticklabels(TIERS, fontsize=8, color=DARK)
    ax.tick_params(axis="y", length=0, labelleft=show_labels)
    ax.set_xticks([0.3, 0.5, 0.7, 0.9, 1.1])
    ax.set_xlabel("frame cost ratio, table / baseline (lower is better)", color=DARK, fontsize=7.5)
    ax.set_title(title, fontsize=8.5, fontweight="bold", color=DARK, pad=4)
    ax.text(0.98, -0.45, "baseline = 1.0", ha="right", va="center", fontsize=7, color="#475569")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.spines["left"].set_color(GREY)
    ax.spines["bottom"].set_color(GREY)


fig, axes = plt.subplots(1, 2, figsize=(7.0, 3.5), sharey=True)
fig.patch.set_facecolor("white")
panel(axes[0], "gate", "vs tuned flat light-frustum test", True)
panel(axes[1], "gate_full", "vs whole-mesh draw", False)

handles = [
    Line2D([0], [0], marker="o", ls="", ms=7, mfc=ORANGE, mec="white", label="median of the tier"),
    Patch(color=ORANGE, alpha=0.35, label="95 % range (bootstrap)"),
    Line2D([0], [0], marker="o", ls="", ms=3.2, color=DARK, label="one mesh (worst of 3 seeds)"),
    Patch(color=GREEN, alpha=0.12, label="table faster"),
]
fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=7.5,
           bbox_to_anchor=(0.5, -0.01))
fig.subplots_adjust(left=0.1, right=0.98, top=0.9, bottom=0.24, wspace=0.08)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
