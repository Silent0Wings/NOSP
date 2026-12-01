"""Winner 59 result plot: the confirmation (idea 59) next to its first result (idea 09).

Every number is read at run time from these record files (read only):
  winning_ideas/_output/59_recursive_node_wise_confirm/full/verdict.json
      key_metrics: ratio_vs_heuristic_seed{1337,42,7}, ratio_vs_label_seed{1337,42,7},
                   heldout_views_seed{1337,42,7} (256 each)
  winning_ideas/_output/09_recursive_node_wise_predictor/full/verdict.json
      key_metrics: the same keys (idea 09, first result: 240 generated views, 60 held out per seed)

Gate (both ideas, as recorded): for every seed, pooled depth-2 model cost / pooled depth-2
heuristic cost (longest axis, t = 0.5) on the held-out views < 1.0.
Panel B is reported only (not gated): model cost / labeler's own depth-2 trees.
The record gives no 95 % range for these numbers, so none is drawn.

Output: doc/repport/figures/winners/w59_result.png
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
REC = ROOT / "winning_ideas" / "_output"
V59 = REC / "59_recursive_node_wise_confirm" / "full" / "verdict.json"
V09 = REC / "09_recursive_node_wise_predictor" / "full" / "verdict.json"
OUT_DIR = ROOT / "doc" / "repport" / "figures" / "winners"
OUT = OUT_DIR / "w59_result.png"

ORANGE = "#E8701A"
ORANGE_LIGHT = "#F4A261"
GREY = "#94A3B8"
DARK = "#1F2937"

SEEDS = [1337, 42, 7]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def load_metrics(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["key_metrics"]


def values(metrics, prefix):
    return [float(metrics[f"{prefix}_seed{seed}"]) for seed in SEEDS]


km09 = load_metrics(V09)
km59 = load_metrics(V59)
views09 = [int(km09[f"heldout_views_seed{s}"]) for s in SEEDS]
views59 = [int(km59[f"heldout_views_seed{s}"]) for s in SEEDS]

gated09 = values(km09, "ratio_vs_heuristic")
gated59 = values(km59, "ratio_vs_heuristic")
label09 = values(km09, "ratio_vs_label")
label59 = values(km59, "ratio_vs_label")

OFFSET = 0.14


def draw_arm(ax, v09, v59, baseline_text):
    for i in range(len(SEEDS)):
        x09 = i - OFFSET
        x59 = i + OFFSET
        ax.scatter([x09], [v09[i]], s=46, facecolor="white", edgecolor=ORANGE_LIGHT,
                   linewidth=1.6, zorder=3)
        ax.scatter([x59], [v59[i]], s=46, facecolor=ORANGE, edgecolor=ORANGE,
                   linewidth=1.0, zorder=4)
        ax.text(x09, v09[i] + 0.008, f"{v09[i]:.5f}", ha="center", va="bottom",
                fontsize=6.8, color=DARK)
        ax.text(x59, v59[i] - 0.008, f"{v59[i]:.5f}", ha="center", va="top",
                fontsize=6.8, color=DARK)
    ax.axhline(1.0, color=GREY, linewidth=1.3, linestyle="--", zorder=1)
    ax.text(len(SEEDS) - 0.55, 1.012, baseline_text, ha="right", va="bottom",
            fontsize=6.8, color=SLATE)
    ax.set_xticks(range(len(SEEDS)))
    ax.set_xticklabels([f"seed {s}" for s in SEEDS])
    ax.set_xlim(-0.6, len(SEEDS) - 0.4)
    ax.set_ylim(0.90, 1.07)
    ax.set_yticks([0.90, 0.95, 1.00])
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis="y", color="#E2E8F0", linewidth=0.6, zorder=0)


SLATE = "#475569"

fig, (axa, axb) = plt.subplots(1, 2, figsize=(7.0, 3.5), sharey=True)

draw_arm(axa, gated09, gated59, "heuristic = 1.0")
axa.set_ylabel("model cost / heuristic cost\n(below 1.0 = cheaper; axis starts at 0.90)")
axa.set_title("A. Gated: depth-2 model vs heuristic tree", fontsize=8, color=DARK,
              loc="left")

draw_arm(axb, label09, label59, "labeler's trees = 1.0")
axb.set_title("B. Reported, not gated: model vs labeler's trees", fontsize=8,
              color=DARK, loc="left")

legend_handles = [
    Line2D([0], [0], marker="o", linestyle="none", markersize=6.5, markerfacecolor="white",
           markeredgecolor=ORANGE_LIGHT, markeredgewidth=1.6,
           label=f"idea 09, first result ({views09[0]} held out per seed)"),
    Line2D([0], [0], marker="o", linestyle="none", markersize=6.5, markerfacecolor=ORANGE,
           markeredgecolor=ORANGE,
           label=f"idea 59, confirmation ({views59[0]} held out per seed)"),
    Line2D([0], [0], color=GREY, linestyle="--", linewidth=1.3,
           label="baseline (ratio 1.0)"),
]
fig.legend(handles=legend_handles, loc="lower center", ncol=3, frameon=False,
           fontsize=7.2, bbox_to_anchor=(0.5, -0.01))

fig.subplots_adjust(left=0.14, right=0.985, top=0.9, bottom=0.2, wspace=0.12)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
