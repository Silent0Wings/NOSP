"""Result plot for winner 47 (hybrid global-local split).

Left: counted traversal cost of the hybrid (H1) against the fully node-wise
control (H0) and the depth-2 heuristic, one dot per seed, full run (CPU record).
Right: the same two ratios timed on the GPU (bunny, 1920 x 1080), pooled, with
the 95 % range, from the idea 182 remeasure.

Numbers and their source files:
- per-seed ratios, H1 / H0 and H1 / heuristic, seeds 1337, 7, 42:
  winning_ideas/_output/47_hybrid_global_local_split/full/10_summary/gate_summary.md
  (same values in winning_ideas/_output/47_hybrid_global_local_split/full/verdict.json)
  H1 / H0:        0.99001, 0.99198, 0.98935
  H1 / heuristic: 0.98431, 0.98224, 0.98170
- GPU ratios, bunny row, pooled (the record's point value and 95 % range):
  playground/_output/182_gpu_tracer_remeasure/full/10_summary/gate_summary.md
  H1 / heuristic: 0.9969, range 0.9908 to 1.0029
  H1 / H0:        0.9937, range 0.9866 to 1.0007
- baseline 1.0 is the ratio of the baseline to itself.

Writes doc/repport/figures/winners/w47_result_plot.png (300 dpi, white).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

REPO = Path(__file__).resolve().parents[5]
OUT = REPO / "doc" / "repport" / "figures" / "winners" / "w47_result_plot.png"

ORANGE = "#E8701A"
GREY = "#94A3B8"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

SEEDS = ["1337", "7", "42"]
MARKERS = ["o", "s", "^"]
CPU = {  # counted cost ratios, full run, per seed
    "vs H0": [0.99001, 0.99198, 0.98935],
    "vs simple split rule": [0.98431, 0.98224, 0.98170],
}
GPU = {  # timed on the GPU, pooled: point, range low, range high
    "vs H0": (0.9937, 0.9866, 1.0007),
    "vs simple split rule": (0.9969, 0.9908, 1.0029),
}
ROWS = ["vs H0", "vs simple split rule"]
XLIM = (0.975, 1.012)

fig, (axl, axr) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"wspace": 0.12})
fig.patch.set_facecolor("white")

# Left: counted cost, one dot per seed
for i, row in enumerate(ROWS):
    y = len(ROWS) - 1 - i
    for seed, val, mk in zip(SEEDS, CPU[row], MARKERS):
        axl.plot(val, y, marker=mk, ms=6, color=ORANGE, mec=DARK, mew=0.5, ls="none", zorder=4)
axl.axvline(1.0, color=GREY, ls="--", lw=1.2, zorder=1)
axl.set_yticks([1, 0])
axl.set_yticklabels(ROWS)
axl.set_ylim(-0.6, 1.6)
axl.set_xlim(*XLIM)
axl.set_title("Counted cost, per seed (CPU record)", fontsize=8.5, color=DARK, pad=6)

# Right: GPU timed, pooled, with 95 % range
for i, row in enumerate(ROWS):
    y = len(ROWS) - 1 - i
    pt, lo, hi = GPU[row]
    axr.plot([lo, hi], [y, y], color=ORANGE, lw=2.2, solid_capstyle="butt", zorder=3)
    axr.plot([lo, lo], [y - 0.12, y + 0.12], color=ORANGE, lw=1.6, zorder=3)
    axr.plot([hi, hi], [y - 0.12, y + 0.12], color=ORANGE, lw=1.6, zorder=3)
    axr.plot(pt, y, marker="D", ms=6, color=ORANGE, mec=DARK, mew=0.5, zorder=4)
    axr.text(pt, y + 0.2, f"{pt:.4f}", ha="center", va="bottom", fontsize=6.5, color=DARK)
    axr.text(XLIM[0] + 0.001, y - 0.22, "range includes 1.0: gone", ha="left", va="top",
             fontsize=6.5, color=SLATE)
axr.axvline(1.0, color=GREY, ls="--", lw=1.2, zorder=1)
axr.set_yticks([1, 0])
axr.set_yticklabels([])
axr.set_ylim(-0.6, 1.6)
axr.set_xlim(*XLIM)
axr.set_title("Timed on the GPU, bunny (95 % range)", fontsize=8.5, color=DARK, pad=6)

for ax in (axl, axr):
    ax.set_xticks([0.98, 0.99, 1.0, 1.01])
    ax.tick_params(labelsize=7.5, colors=DARK)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_xlabel("hybrid cost / baseline cost (left of 1.0 = cheaper)", fontsize=7.5, color=DARK)

legend_items = [
    Line2D([], [], marker="o", ls="none", color=ORANGE, mec=DARK, mew=0.5, ms=6, label="seed 1337"),
    Line2D([], [], marker="s", ls="none", color=ORANGE, mec=DARK, mew=0.5, ms=6, label="seed 7"),
    Line2D([], [], marker="^", ls="none", color=ORANGE, mec=DARK, mew=0.5, ms=6, label="seed 42"),
    Line2D([], [], marker="D", ls="none", color=ORANGE, mec=DARK, mew=0.5, ms=5, label="GPU point value"),
    Line2D([], [], color=ORANGE, lw=2.2, label="GPU 95 % range"),
    Line2D([], [], color=GREY, ls="--", lw=1.2, label="baseline = 1.0"),
]
fig.legend(handles=legend_items, loc="lower center", ncol=3, frameon=False, fontsize=7.5,
           bbox_to_anchor=(0.5, -0.02))

fig.subplots_adjust(left=0.13, right=0.98, top=0.88, bottom=0.27)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print(OUT)
