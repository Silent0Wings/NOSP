"""Result plot for winner 62 (idea 56's classifier counted on re-jittered rays).

Numbers, all from the record:
  winning_ideas/_output/62_classifier_rejittered_rays/full/verdict.json
    rejitter_vs_sah_seed{1337,7,42}, rejitter_vs_sah_ci_upper_seed*,
    rejitter_vs_constant_seed*, rejitter_vs_constant_ci_upper_seed*,
    label_grid_vs_sah_seed* (jitter 0, idea 56's own grid, reference)
  winning_ideas/62_classifier_rejittered_rays/GRADUATION.md (gate text)
The record gives upper ends of the 95 % CI only, so the lower end is not drawn.
Counted cost only: the clock result of idea 58 is not in this picture.

Layout: one block per seed, with three sub-rows in fixed spacing:
  top sub-row: classifier on new rays (orange, bar to the 95 % CI upper end),
  middle sub-row: the same trees on idea 56's rays (open circle, jitter 0),
  bottom sub-row: classifier over the best fixed cell (grey square, bar to its CI upper end).

Writes doc/repport/figures/winners/w62_result.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w62_result.png"

ORANGE, GREY, SKY, DARK = "#E8701A", "#94A3B8", "#38BDF8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

seeds = [1337, 7, 42]
new_ratio = [0.99467, 0.99637, 0.99777]        # classifier / SAH, jitter 1 to 4 pooled
new_up = [0.99549, 0.99723, 0.99893]           # 95 % CI upper end
label_ratio = [0.99459, 0.99641, 0.99773]      # jitter 0 (idea 56's own grid)
const_ratio = [0.99511, 0.99681, 0.99821]      # classifier / best constant cell
const_up = [0.99605, 0.99777, 0.99943]

SUB = 0.6          # spacing between the three sub-rows of one seed
BLOCK = 3.2        # spacing between seed blocks
fig, ax = plt.subplots(figsize=(7.0, 4.0))
yticks, ylabels = [], []
for i, s in enumerate(seeds):
    top = 1.6 + BLOCK * (len(seeds) - 1 - i)     # seed 1337 at the top
    y_new, y_lab, y_const = top, top - SUB, top - 2 * SUB
    # classifier on new rays
    ax.plot([new_ratio[i], new_up[i]], [y_new, y_new], color=ORANGE, lw=2.4, alpha=0.35, solid_capstyle="butt")
    ax.scatter([new_ratio[i]], [y_new], s=34, color=ORANGE, zorder=3)
    ax.text(new_ratio[i] - 0.00025, y_new, f"{new_ratio[i]:.4f}", ha="right", va="center", fontsize=6.6, color=DARK)
    # same trees on idea 56's rays (jitter 0)
    ax.scatter([label_ratio[i]], [y_lab], s=24, facecolor="white", edgecolor=GREY, marker="o", zorder=3)
    ax.text(label_ratio[i] - 0.00025, y_lab, f"{label_ratio[i]:.4f}", ha="right", va="center", fontsize=6.6, color=DARK)
    # classifier over the best fixed cell
    ax.plot([const_ratio[i], const_up[i]], [y_const, y_const], color=GREY, lw=2.0, alpha=0.5, solid_capstyle="butt")
    ax.scatter([const_ratio[i]], [y_const], s=24, color=GREY, marker="s", zorder=3)
    ax.text(const_ratio[i] - 0.00025, y_const, f"{const_ratio[i]:.4f}", ha="right", va="center", fontsize=6.6, color=DARK)
    # seed name above its block
    ax.text(0.99262, top + 0.42, f"seed {s}", ha="left", va="bottom", fontsize=7.5, color=DARK, fontweight="bold")
    yticks += [y_new, y_lab, y_const]
    ylabels += ["classifier / SAH, new rays", "same trees / SAH, idea 56 rays", "classifier / best fixed cell"]

ax.set_yticks(yticks, ylabels)
ax.tick_params(axis="y", length=0)
ax.axvline(1.0, color=DARK, lw=0.9, ls="--")
ax.text(1.0005, 9.1, "baseline = 1.0", fontsize=7.0, color=DARK, va="bottom")
ax.set_ylim(0.2, 9.3)
ax.set_xlim(0.9925, 1.0012)
ax.set_xlabel("counted cost ratio, left of 1.0 is cheaper (row names give the baseline)", fontsize=8.0)
handles = [Line2D([], [], color=ORANGE, marker="o", ls="", ms=4.5, label="classifier, new rays (jitter 1 to 4)"),
           Line2D([], [], color=GREY, marker="o", mfc="white", ls="", ms=4.5, label="same trees, idea 56's rays (jitter 0)"),
           Line2D([], [], color=GREY, marker="s", ls="", ms=4.5, label="classifier / best fixed cell")]
ax.legend(handles=handles, fontsize=7.0, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
fig.text(0.5, -0.02, "Bars: up to the 95 % CI upper end (lower end not in record). 972 gate views, bunny, counted, not timed.",
         ha="center", fontsize=7.0, color=DARK)
fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
