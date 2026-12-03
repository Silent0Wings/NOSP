"""Result plot for winner 56 (classifier root against SAH, counted cost).

Numbers, all from the record:
  winning_ideas/_output/56_classifier_vs_sah/full/verdict.json
    classifier_vs_sah_cap_holdout_seed{1337,7,42}, classifier_vs_sah_ci_upper_cap_holdout_seed*,
    constant_vs_sah_cap_holdout, constant_vs_sah_ci_upper_cap_holdout, oracle_vs_sah_cap_holdout,
    classifier_vs_sah_interleaved_seed*, classifier_vs_sah_ci_upper_interleaved_seed*
  winning_ideas/56_classifier_vs_sah/GRADUATION.md (gate text)
  doc/repport/ideas_book/winners/56_classifier_vs_sah.tex, the idea 58 timed range
    (0.99427 to 1.00458, FAIL), as the section already cites it.
The record gives upper ends of the 95 % CI only, so the lower end is not drawn.

Writes doc/repport/figures/winners/w56_result.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w56_result.png"

ORANGE, GREY, RED, GREEN, DARK, SKY = "#E8701A", "#94A3B8", "#DC2626", "#15803D", "#1F2937", "#38BDF8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

rows = [  # label, pooled ratio, CI upper, colour, marker
    ("Classifier, seed 1337", 0.99459, 0.99543, ORANGE, "o"),
    ("Classifier, seed 7", 0.99641, 0.99730, ORANGE, "o"),
    ("Classifier, seed 42", 0.99773, 0.99890, ORANGE, "o"),
    ("Best fixed root cell", 0.99958, 0.99983, GREY, "s"),
    ("Per-view oracle", 0.98644, None, GREY, "D"),
]
inter = [  # reported only, 648 views
    ("Interleaved, seed 1337", 0.98916, 0.99167),
    ("Interleaved, seed 7", 0.98937, 0.99189),
    ("Interleaved, seed 42", 0.98919, 0.99168),
]

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1.9, 1]})

ys = list(range(len(rows) + len(inter) + 1))[::-1]
ylabels = []
for i, (lab, r, up, c, m) in enumerate(rows):
    y = ys[i]
    if up is not None:
        a.plot([r, up], [y, y], color=c, lw=2.2, alpha=0.35, solid_capstyle="butt")
    a.scatter([r], [y], s=32, color=c, marker=m, zorder=3)
    a.text(r - 0.00025, y + 0.22, f"{r:.4f}", ha="right", va="bottom", fontsize=6.4, color=DARK)
    ylabels.append((y, lab))
y_sep = ys[len(rows)] - 0.5
a.axhline(y_sep, color=GREY, lw=0.6)
for j, (lab, r, up) in enumerate(inter):
    y = ys[len(rows) + 1 + j]
    a.plot([r, up], [y, y], color=SKY, lw=2.2, alpha=0.45, solid_capstyle="butt")
    a.scatter([r], [y], s=26, color=SKY, marker="^", zorder=3)
    a.text(r - 0.00025, y + 0.22, f"{r:.4f}", ha="right", va="bottom", fontsize=6.4, color=DARK)
    ylabels.append((y, lab + " (reported)"))

a.axvline(1.0, color=DARK, lw=0.9, ls="--")
a.text(1.0005, ys[0] + 0.75, "default SAH tree = 1.0", fontsize=6.6, color=DARK, va="bottom")
a.set_yticks([y for y, _ in ylabels], [l for _, l in ylabels])
a.set_xlim(0.977, 1.004)
a.set_ylim(-0.6, ys[0] + 1.3)
a.set_xlabel("counted cost, ratio to the default SAH tree (left of 1.0 is cheaper)")
a.set_title("(a) 972 unseen directions, counted cost", loc="left", fontsize=7.8, color=DARK)
handles = [Line2D([], [], color=ORANGE, marker="o", ls="", ms=4, label="gated classifier"),
           Line2D([], [], color=GREY, marker="s", ls="", ms=4, label="fixed root cell / oracle"),
           Line2D([], [], color=SKY, marker="^", ls="", ms=4, label="interleaved split, 648 views"),
           Line2D([], [], color=GREY, lw=2.2, alpha=0.5, label="faint bar: to the 95 % CI upper end")]
a.legend(handles=handles, fontsize=6, frameon=False, loc="upper left", bbox_to_anchor=(-0.1, -0.2), ncol=2)

# panel (b): timed, from the section's idea 58 range
b.axvspan(0.99427, 1.00458, color=RED, alpha=0.12)
b.axvline(1.0, color=DARK, lw=0.9, ls="--")
b.text(0.9935, 0.55, "0.9943", ha="right", fontsize=6.4, color=DARK)
b.text(1.0055, 0.55, "1.0046", ha="left", fontsize=6.4, color=DARK)
b.text(0.9985, -0.05, "range of\n3 seeds\nFAIL 0 of 3", ha="center", fontsize=6.4, color=RED, va="center",
       bbox=dict(fc="white", ec="none", pad=0.5))
b.set_ylim(-0.8, 0.8)
b.set_yticks([])
b.set_xlim(0.985, 1.012)
b.set_xticks([0.99, 1.0, 1.01])
b.set_xlabel("wall-clock ratio to the default SAH tree")
b.set_title("(b) timed on the clock (idea 58)", loc="left", fontsize=7.8, color=DARK)
for s in ("top", "right", "left"):
    b.spines[s].set_visible(False)

fig.text(0.5, -0.02, "All values are recorded. The gain is counted, not timed: the clock range contains 1.0.",
         ha="center", fontsize=6.4, color=DARK)
fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
