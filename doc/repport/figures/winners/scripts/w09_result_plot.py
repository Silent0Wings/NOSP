"""Result plot for winner 09 (recursive node-wise predictor).

Writes doc/repport/figures/winners/w09_result_plot.png (relative to this script).

Each dot is one seed's pooled depth-2 cost ratio on held-out views (model / heuristic
tree, longest axis, t = 0.5). Ratio 1.0 is the baseline. Below 1.0 the model's tree is
cheaper. Hollow grey squares are the model against the labeler's own depth-2 trees:
reported in the record, not gated.

Sources (every number is copied from these files, none estimated):
  winning_ideas/_output/09_recursive_node_wise_predictor/full/verdict.json
      key_metrics.ratio_vs_heuristic_seed1337 / _seed42 / _seed7  (0.93673, 0.93441, 0.93216)
      key_metrics.ratio_vs_label_seed1337 / _seed42 / _seed7      (0.95557, 0.95320, 0.95092)
      key_metrics.heldout_views_seed1337 / _seed42 / _seed7        (60 each)
  winning_ideas/_output/09_recursive_node_wise_predictor/full/06_summary/gate_summary.md
      (same per-seed ratios, rounded to four decimals; cross-check)
  winning_ideas/_output/59_recursive_node_wise_confirm/full/verdict.json
      key_metrics.ratio_vs_heuristic_seed1337 / _seed42 / _seed7  (0.93939, 0.93856, 0.93248)
      key_metrics.ratio_vs_label_seed1337 / _seed42 / _seed7      (0.94644, 0.94560, 0.93948)
      key_metrics.heldout_views_seed1337 / _seed42 / _seed7        (256 each)
  winning_ideas/09_recursive_node_wise_predictor/GRADUATION.md  (gate text, PASS 3/3)
The record gives no 95 % range for these ratios, so none is drawn.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w09_result_plot.png"))

ORANGE = "#E8701A"
GREY = "#94A3B8"
GREEN = "#15803D"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

# (row label, ratio vs heuristic, ratio vs labeler's own tree)
ROWS_FULL = [
    ("seed 1337", 0.93673, 0.95557),
    ("seed 42", 0.93441, 0.95320),
    ("seed 7", 0.93216, 0.95092),
]
ROWS_CONF = [
    ("seed 1337", 0.93939, 0.94644),
    ("seed 42", 0.93856, 0.94560),
    ("seed 7", 0.93248, 0.93948),
]

fig, ax = plt.subplots(figsize=(7.0, 3.6))

y_pos = []
y_labels = []
y = 0.0
groups = [
    ("Full run: 60 held-out views per seed", ROWS_FULL),
    ("Confirmation (idea 59): 256 held-out views per seed", ROWS_CONF),
]
for g_index, (title, rows) in enumerate(groups):
    if g_index > 0:
        y -= 0.9
    ax.text(0.9005, y + 0.62, title, fontsize=7.5, color=DARK, weight="bold", ha="left", va="center")
    y -= 0.2
    for label, r_heur, r_label in rows:
        y_pos.append(y)
        y_labels.append(label)
        ax.plot([r_heur, r_label], [y, y], color=GREY, linewidth=0.8, zorder=1)
        ax.scatter([r_label], [y], s=26, marker="s", facecolor="white", edgecolor=SLATE,
                   linewidth=0.9, zorder=3)
        ax.scatter([r_heur], [y], s=44, marker="o", color=ORANGE, zorder=4)
        ax.text(r_heur - 0.0015, y + 0.13, f"{r_heur:.4f}", ha="right", va="bottom",
                fontsize=6.8, color=DARK)
        ax.text(1.0165, y, "PASS", ha="right", va="center", fontsize=6.8, color=GREEN, weight="bold")
        y -= 1.0

ax.axvline(1.0, color=DARK, linewidth=1.0, linestyle=(0, (4, 2)), zorder=2)
ax.text(0.993, min(y_pos) - 0.62, "baseline: simple split rule = 1.0", ha="right", va="bottom",
        fontsize=6.8, color=DARK)

ax.set_yticks(y_pos, y_labels)
ax.set_ylim(min(y_pos) - 1.0, 1.0)
ax.set_xlim(0.90, 1.03)
ax.set_xticks([0.90, 0.92, 0.94, 0.96, 0.98, 1.00])
ax.set_xlabel("pooled depth-2 cost, model / simple split rule (lower is cheaper; axis starts at 0.90)")
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
for s in ("left", "bottom"):
    ax.spines[s].set_color(GREY)
ax.tick_params(colors=SLATE)

keys = [
    Line2D([], [], marker="o", linestyle="none", color=ORANGE, markersize=5,
           label="model vs simple split rule (gated, every seed below 1.0)"),
    Line2D([], [], marker="s", linestyle="none", markerfacecolor="white", markeredgecolor=SLATE,
           markersize=4.5, label="model vs labeler's own depth-2 tree (reported, not gated)"),
]
ax.legend(handles=keys, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=1,
          frameon=False, fontsize=6.8)

fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
