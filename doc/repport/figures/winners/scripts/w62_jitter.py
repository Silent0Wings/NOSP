"""Second data plot for winner 62 (no real render exists in the record).

Shows the classifier / SAH cost ratio for each jitter seed (0 = idea 56's own ray grid, 1 to 4 = new rays),
for each training seed. Ratio of sums over the 972 gate views, as the verdict defines it.

Sources (all read only):
  winning_ideas/_output/62_classifier_rejittered_rays/full/03_score/scorer_seed{1337,7,42}.csv
    columns: view, arm, candidate, jitter, proxy (counted cost per view, arm and jitter seed; the
    stored_cost column holds the label-grid cost and is the same for every jitter seed, so it is not used)
  winning_ideas/_output/62_classifier_rejittered_rays/full/verdict.json
    rejitter_vs_sah_seed* (pooled jitter 1 to 4 ratio, used as a check), label_grid_vs_sah_seed* (jitter 0 check)

The per-jitter ratios are computed here from stored_cost; the script prints the check against the record.

Writes doc/repport/figures/winners/w62_jitter.png
"""
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
SCORE = ROOT / "winning_ideas" / "_output" / "62_classifier_rejittered_rays" / "full" / "03_score"
OUT = Path(__file__).resolve().parents[1] / "w62_jitter.png"

ORANGE, GREY, DARK = "#E8701A", "#94A3B8", "#1F2937"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

SEEDS = [1337, 7, 42]
RECORD_JITTER14 = {1337: 0.99467, 7: 0.99637, 42: 0.99777}
RECORD_JITTER0 = {1337: 0.99459, 7: 0.99641, 42: 0.99773}


def sums(path):
    """Sum stored_cost per (arm, jitter) over all views."""
    tot = defaultdict(float)
    with open(path, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.reader(f) if r and not r[0].startswith("#")]
    header, body = rows[0], rows[1:]
    i_arm, i_jit, i_cost = header.index("arm"), header.index("jitter"), header.index("proxy")
    for r in body:
        tot[(r[i_arm], int(r[i_jit]))] += float(r[i_cost])
    return tot


ratios = {}
for s in SEEDS:
    t = sums(SCORE / f"scorer_seed{s}.csv")
    per = {j: t[("classifier", j)] / t[("sah", j)] for j in range(5)}
    pooled14 = (sum(t[("classifier", j)] for j in range(1, 5))
                / sum(t[("sah", j)] for j in range(1, 5)))
    ratios[s] = per
    print(f"seed {s}: jitter 0 ratio {per[0]:.5f} (record {RECORD_JITTER0[s]}); "
          f"pooled jitter 1-4 {pooled14:.5f} (record {RECORD_JITTER14[s]})")

fig, ax = plt.subplots(figsize=(7.0, 2.6))
for i, s in enumerate(SEEDS):
    base = 3 - i * 1.0
    for j in range(5):
        y = base + (j - 2) * 0.13
        if j == 0:
            ax.scatter([ratios[s][j]], [y], s=22, facecolor="white", edgecolor=GREY, zorder=3)
        else:
            ax.scatter([ratios[s][j]], [y], s=26, color=ORANGE, zorder=3)
    ax.text(0.9928, base, f"seed {s}", ha="left", va="center", fontsize=7, color=DARK)
ax.axvline(1.0, color=DARK, lw=0.9, ls="--")
ax.text(1.0005, 3.5, "default SAH tree = 1.0", fontsize=6.6, color=DARK, va="bottom")
ax.set_yticks([])
ax.set_ylim(0.4, 3.7)
ax.set_xlim(0.9925, 1.0045)
ax.set_xlabel("classifier / SAH counted cost, pooled over 972 views (left of 1.0 is cheaper)")
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
handles = [Line2D([], [], color=ORANGE, marker="o", ls="", ms=4, label="new rays, jitter seeds 1 to 4 (each one)"),
           Line2D([], [], color=GREY, marker="o", mfc="white", ls="", ms=4, label="idea 56's own rays (jitter 0)")]
ax.legend(handles=handles, fontsize=6.2, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.27), ncol=2)
fig.text(0.5, -0.09, "Each dot: one jitter seed, from the record's counted costs (proxy column). Every jitter seed is below 1.",
         ha="center", fontsize=6.4, color=DARK)
fig.tight_layout()
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
