"""Winner 59 second data plot: every held-out view, not only the pooled ratio.

No real picture exists in the record for winner 59 (checked: winning_ideas/_output/59_*,
playground/_output/59_*, doc/repport/figures/snapshots/, .ignore/package/smoke_stage/feature_59*),
so this second data plot is used instead.

Each dot is one held-out view. Numbers come from the per-view rows of the full runs (read only):
  winning_ideas/_output/59_recursive_node_wise_confirm/full/05_eval/rows.json  (768 rows = 3 seeds x 256 views)
  winning_ideas/_output/09_recursive_node_wise_predictor/full/05_eval/rows.json (180 rows = 3 seeds x 60 views)
Per row fields used: cost_levels (model, depth 2), cost_heuristic (heuristic, depth 2),
cost_baseline (depth 1) and ratio (= cost_levels / cost_baseline, as recorded).
The panel A ratio per view (model / heuristic) is computed here from those two recorded costs.
Pooled per-seed ratios (black ticks) and the depth-2 / depth-1 mean are read from
verdict.json key_metrics (ratio_vs_heuristic_seed*, meanCostRatio_d2_d1) of both runs.
Counts of views below 1.0 are computed here from the same rows.

Output: doc/repport/figures/winners/w59_per_view.png
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
REC = ROOT / "winning_ideas" / "_output"
ROWS59 = REC / "59_recursive_node_wise_confirm" / "full" / "05_eval" / "rows.json"
ROWS09 = REC / "09_recursive_node_wise_predictor" / "full" / "05_eval" / "rows.json"
VERD59 = REC / "59_recursive_node_wise_confirm" / "full" / "verdict.json"
VERD09 = REC / "09_recursive_node_wise_predictor" / "full" / "verdict.json"
OUT_DIR = ROOT / "doc" / "repport" / "figures" / "winners"
OUT = OUT_DIR / "w59_per_view.png"

ORANGE = "#E8701A"
ORANGE_LIGHT = "#F4A261"
GREY = "#94A3B8"
DARK = "#1F2937"

SEEDS = [1337, 42, 7]

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def load_rows(path):
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    rows = data["rows"] if isinstance(data, dict) else data
    by_seed = {seed: [] for seed in SEEDS}
    for row in rows:
        run = row["run_dir"].replace("\\", "/")
        seed = int(run.split("seed")[-1])
        by_seed[seed].append(row)
    return by_seed


def load_metrics(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)["key_metrics"]


rows59 = load_rows(ROWS59)
rows09 = load_rows(ROWS09)
km59 = load_metrics(VERD59)
km09 = load_metrics(VERD09)

rng = np.random.default_rng(0)  # fixed seed: the jitter only spreads dots, it is not data


def strip(ax, x_center, values, color, hollow):
    jitter = rng.uniform(-0.09, 0.09, size=len(values))
    if hollow:
        ax.scatter(x_center + jitter, values, s=9, facecolor="white", edgecolor=color,
                   linewidth=0.7, alpha=0.9, zorder=2)
    else:
        ax.scatter(x_center + jitter, values, s=9, facecolor=color, edgecolor="none",
                   alpha=0.6, zorder=3)


fig, (axa, axb) = plt.subplots(1, 2, figsize=(7.0, 3.6))

# Panel A: model / heuristic per view (depth 2)
ratios_a09 = {}
ratios_a59 = {}
for i, seed in enumerate(SEEDS):
    r09 = np.array([r["cost_levels"] / r["cost_heuristic"] for r in rows09[seed]])
    r59 = np.array([r["cost_levels"] / r["cost_heuristic"] for r in rows59[seed]])
    ratios_a09[seed] = r09
    ratios_a59[seed] = r59
    strip(axa, i - 0.2, r09, ORANGE_LIGHT, hollow=True)
    strip(axa, i + 0.2, r59, ORANGE, hollow=False)
    pooled59 = float(km59[f"ratio_vs_heuristic_seed{seed}"])
    pooled09 = float(km09[f"ratio_vs_heuristic_seed{seed}"])
    axa.plot([i + 0.2 - 0.18, i + 0.2 + 0.18], [pooled59, pooled59], color=DARK, linewidth=1.6,
             zorder=4)
    axa.plot([i - 0.2 - 0.18, i - 0.2 + 0.18], [pooled09, pooled09], color=DARK, linewidth=1.6,
             zorder=4)
    below09 = int(np.sum(r09 < 1.0))
    below59 = int(np.sum(r59 < 1.0))
    axa.text(i - 0.2, 0.675, f"{below09}/{len(r09)}", ha="center", va="bottom",
             fontsize=6.4, color=DARK)
    axa.text(i + 0.2, 0.675, f"{below59}/{len(r59)}", ha="center", va="bottom",
             fontsize=6.4, color=DARK)

axa.axhline(1.0, color=GREY, linewidth=1.2, linestyle="--", zorder=1)
axa.set_xticks(range(len(SEEDS)))
axa.set_xticklabels([f"seed {s}" for s in SEEDS])
axa.set_xlim(-0.6, len(SEEDS) - 0.4)
axa.set_ylim(0.66, 1.16)
axa.set_ylabel("model / simple split rule cost, one view\n(below 1.0 = cheaper)")
axa.set_title("A. Gated comparison, per held-out view", fontsize=8, color=DARK, loc="left")
axa.spines["top"].set_visible(False)
axa.spines["right"].set_visible(False)
axa.grid(axis="y", color="#E2E8F0", linewidth=0.6, zorder=0)

# Panel B: model depth 2 / depth 1 per view (reported only)
for i, seed in enumerate(SEEDS):
    d09 = np.array([r["ratio"] for r in rows09[seed]])
    d59 = np.array([r["ratio"] for r in rows59[seed]])
    strip(axb, i - 0.2, d09, ORANGE_LIGHT, hollow=True)
    strip(axb, i + 0.2, d59, ORANGE, hollow=False)

axb.axhline(1.0, color=GREY, linewidth=1.2, linestyle="--", zorder=1)
axb.set_xticks(range(len(SEEDS)))
axb.set_xticklabels([f"seed {s}" for s in SEEDS])
axb.set_xlim(-0.6, len(SEEDS) - 0.4)
all_d = np.concatenate([np.array([r["ratio"] for r in rows59[s]]) for s in SEEDS] +
                       [np.array([r["ratio"] for r in rows09[s]]) for s in SEEDS])
axb.set_ylim(float(all_d.min()) - 0.05, 1.12)
axb.set_ylabel("depth-2 / depth-1 cost, one view\n(below 1.0 = depth 2 cheaper)")
axb.set_title("B. Reported, not gated: depth 2 vs depth 1", fontsize=8, color=DARK, loc="left")
axb.spines["top"].set_visible(False)
axb.spines["right"].set_visible(False)
axb.grid(axis="y", color="#E2E8F0", linewidth=0.6, zorder=0)

legend_handles = [
    Line2D([0], [0], marker="o", linestyle="none", markersize=5.5, markerfacecolor="white",
           markeredgecolor=ORANGE_LIGHT, label="idea 09 (60 views per seed)"),
    Line2D([0], [0], marker="o", linestyle="none", markersize=5.5, markerfacecolor=ORANGE,
           markeredgecolor="none", label="idea 59 (256 views per seed)"),
    Line2D([0], [0], color=DARK, linewidth=1.6, label="pooled ratio per seed (gated, panel A)"),
    Line2D([0], [0], color=GREY, linestyle="--", linewidth=1.2,
           label="baseline (1.0: simple split rule in A, depth 1 in B)"),
]
fig.legend(handles=legend_handles, loc="lower center", ncol=2, frameon=False, fontsize=6.9,
           bbox_to_anchor=(0.5, -0.02))

fig.subplots_adjust(left=0.12, right=0.985, top=0.9, bottom=0.27, wspace=0.28)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
