"""Result plot for winner 190 (winner 183 re-timed in Turbo).

Writes doc/repport/figures/winners/w190_result_turbo.png (relative to this script).

Numbers, and the file each one comes from:
- Turbo worst-seed median (field / whole-mesh draw) and the 95 % bootstrap upper end, per mesh:
  winning_ideas/_output/190_curved_statues_turbo_confirm/full/gate_summary.md
  (table "Turbo field against the whole-mesh draw, per mesh"). The record gives the upper end only,
  so no lower end is drawn.
- Triangle counts: the same table (column "triangles").
- Silent record ("faster by", winner 183): the same table, column "Silent (183) faster by", also listed in
  doc/ideas/catalog.json, line of id 190_curved_statues_turbo_confirm (gate_note).
  The Silent point is drawn as 1 minus that percentage, because the record defines "faster by"
  as 100 minus the median ratio of the worst seed (winner 190 tex, tab:w190-1 note).
- Gate line: ratio 1.0 is the whole-mesh draw (the baseline); the gate needs field / whole below 1.

The picture is a plot of recorded numbers only. Nothing is estimated.
"""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "w190_result_turbo.png")

ORANGE = "#E8701A"
GREY = "#94A3B8"
DARK = "#1F2937"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.edgecolor": DARK,
    "axes.labelcolor": DARK,
    "xtick.color": DARK,
    "ytick.color": DARK,
    "text.color": DARK,
})

# (label, triangles, Turbo worst-seed median, Turbo 95 % upper end, Turbo faster by %, Silent faster by %)
# Source: gate_summary.md (full run), columns as named above; Silent from the same table.
ROWS = [
    ("Armadillo", 345944, 0.8645, 0.8847, 13.6, 20.0),
    ("Happy Buddha", 1087474, 0.7821, 0.8035, 21.8, 24.4),
    ("Lucy (2.5 M copy)", 2449662, 0.8599, 0.8826, 14.0, 16.6),
    ("Thai Statue (2.5 M copy)", 2479962, 0.8318, 0.8487, 16.8, 19.3),
    ("Stanford dragon", 871414, 0.8223, 0.8456, 17.8, 20.1),
]


def main():
    fig, ax = plt.subplots(figsize=(7.0, 3.9))
    n = len(ROWS)
    ys = list(range(n))[::-1]  # first mesh at the top

    # Baseline: the whole-mesh draw is ratio 1.0.
    ax.axvline(1.0, color=GREY, lw=1.4, ls="--", zorder=1)
    ax.text(0.995, -0.42,"whole-mesh draw (ratio 1.0)", ha="right", va="center",
            fontsize=7.5, color=DARK)

    for y, (label, tri, med, upper, turbo_pct, silent_pct) in zip(ys, ROWS):
        silent_ratio = 1.0 - silent_pct / 100.0
        # Silent record (winner 183), grey diamond.
        ax.plot(silent_ratio, y + 0.18, marker="D", ms=5, color=GREY, mec=DARK, mew=0.4, zorder=3)
        # Turbo: 95 % upper end as a line from the worst-seed median, median as a dot.
        ax.plot([med, upper], [y - 0.12, y - 0.12], color=ORANGE, lw=2.2, solid_capstyle="butt", zorder=2)
        ax.plot(med, y - 0.12, marker="o", ms=6.5, color=ORANGE, mec=DARK, mew=0.5, zorder=4)
        ax.text(upper + 0.006, y - 0.12, f"{turbo_pct:.1f} % faster (Turbo)",
                va="center", ha="left", fontsize=7.5, color=DARK)
        # Silent figure, kept as text next to the diamond.
        ax.text(silent_ratio - 0.006, y + 0.18, f"{silent_pct:.1f} %", va="center", ha="right",
                fontsize=7, color="#4B5563")

    ax.set_yticks(ys)
    ax.set_yticklabels([f"{r[0]}\n{r[1] / 1e6:.2f} M triangles" for r in ROWS], fontsize=7.5)
    ax.set_ylim(-0.6, n - 0.2)
    ax.set_xlim(0.70, 1.10)
    ax.set_xticks([0.70, 0.75, 0.80, 0.85, 0.90, 0.95, 1.00])
    ax.set_xlabel("field time / whole-mesh draw time (lower is faster)")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="x", color="#E5E7EB", lw=0.6, zorder=0)

    handles = [
        Line2D([0], [0], marker="o", color=ORANGE, mec=DARK, mew=0.5, lw=2.2, ms=6.5,
               label="field, Turbo: worst-seed median, line to 95 % upper end"),
        Line2D([0], [0], marker="D", color=GREY, mec=DARK, mew=0.4, lw=0, ms=5,
               label="field, Silent record (winner 183)"),
        Line2D([0], [0], color=GREY, lw=1.4, ls="--", label="whole-mesh draw (baseline, ratio 1.0)"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.42, -0.2), ncol=1,
              frameon=False, fontsize=7.2, handlelength=2.2)

    ax.set_title("Idea 190: the curved field against the whole-mesh draw, Turbo, 5 of 5 meshes",
                 fontsize=8.5, loc="left", color=DARK)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
