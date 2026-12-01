"""Result plot for winner 220 (opacity stop on real scenes, CPU reference renderer).

Writes doc/repport/figures/winners/w220_result_plot.png (paths built from this file's location).

Panel (a): % faster than the full sort per scene and stop level. Baseline = full sort (ratio 1.0, 0 %).
Panel (b): worst judged view per scene and stop level, in dB, against the 35 dB floor.

Sources (all numbers copied from the record, read only):
  playground/_output/220_opacity_stop_real_scenes/full/reports/summary.md
      arms tables per scene: time ratio, 95 % range, saving, worst view dB, views at 35 dB;
      full_twin rows (control) saving column
  winning_ideas/220_opacity_stop_real_scenes/GRADUATION.md (verdict PASS 4 of 4; gated arm 25.46 / 32.25 / 30.40 / 28.61 %)
  doc/ideas/catalog.json, line id 220_opacity_stop_real_scenes (gate_note; same numbers)

Derived, not new measurements: the 95 % range drawn in panel (a) is the range of the median time ratio from
summary.md, turned into a saving with 100 * (1 - ratio). The bar ends are those saving values.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w220_result_plot.png"))

ORANGE, GREY, DARK, SLATE, RED, GREEN = "#E8701A", "#94A3B8", "#1F2937", "#475569", "#DC2626", "#15803D"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

SCENES = ["Bonsai", "Truck", "Garden", "Stump"]
X = [0, 1, 2, 3]

# % faster than the full sort (summary.md, saving column)
SAVING = {
    "t01": [18.92, 24.91, 22.82, 20.94],
    "t02": [22.93, 29.46, 27.21, 25.55],
    "t05": [29.56, 36.09, 33.52, 32.25],
    "t10": [35.56, 41.06, 38.89, 37.90],
}
GATED = [25.46, 32.25, 30.40, 28.61]  # stop_t03, saving column
# median time ratio 95 % range of stop_t03 (summary.md) -> saving range 100 * (1 - ratio)
RATIO_RANGE = [(0.7317, 0.7486), (0.6707, 0.6898), (0.6916, 0.7061), (0.7001, 0.7220)]
TWIN = [0.13, -0.04, -0.17, 0.02]  # full_twin saving column (control, full sort twice)

# worst judged view per scene, dB (summary.md, worst view dB column)
WORST = {
    "t01": [50.18, 47.19, 49.39, 54.38],
    "t02": [43.40, 40.77, 43.17, 47.77],
    "t03": [39.51, 37.00, 39.51, 43.93],
    "t05": [34.74, 32.28, 34.88, 39.08],
    "t10": [28.39, 25.89, 28.56, 32.50],
}
LEVELS = [  # key, label, marker, colour, offset
    ("t01", "level 0.01", "o", "#CBD5E1", -0.30),
    ("t02", "level 0.02", "s", "#94A3B8", -0.15),
    ("t05", "level 0.05", "^", "#64748B", 0.15),
    ("t10", "level 0.10", "D", "#334155", 0.30),
]

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.25, 1]})

# ------------------------------------------------------------------ (a) saving per scene
a.axhline(0, color=DARK, linewidth=0.9)
a.text(3.42, 0.8, "full sort = baseline", ha="right", va="bottom", fontsize=6.3, color=DARK)
for key, lab, mk, col, off in LEVELS:
    for x, v in zip(X, SAVING[key]):
        a.scatter(x + off * 0.8, v, s=13, marker=mk, color=col, edgecolor=SLATE, linewidth=0.4, zorder=3)
for x, t in zip(X, TWIN):
    a.scatter(x - 0.42, t, s=13, marker="x", color=GREY, linewidth=1.0, zorder=3)
for x, g, (r_lo, r_hi) in zip(X, GATED, RATIO_RANGE):
    lo = 100 * (1 - r_hi)
    hi = 100 * (1 - r_lo)
    a.errorbar(x, g, yerr=[[g - lo], [hi - g]], fmt="o", color=ORANGE, markersize=6.5,
               markeredgecolor=DARK, markeredgewidth=0.5, ecolor=DARK, elinewidth=0.9, capsize=2.5, zorder=5)
    a.text(x + 0.12, g + 0.9, f"{g:.2f} %", ha="left", va="bottom", fontsize=6.6, color=DARK, fontweight="bold")
a.set_xticks(X, SCENES)
a.set_xlim(-0.6, 3.6)
a.set_ylim(-3, 46)
a.set_ylabel("% faster than the full sort")
a.set_title("(a) time saved per scene", fontsize=7.8, loc="left", color=DARK)
a.spines["top"].set_visible(False)
a.spines["right"].set_visible(False)
a.grid(axis="y", color="#E2E8F0", linewidth=0.5, zorder=0)
a.set_axisbelow(True)

# ------------------------------------------------------------------ (b) worst view vs 35 dB
b.axvspan(20, 35, color=RED, alpha=0.07, zorder=0)
b.axvline(35, color=RED, linewidth=0.9, linestyle=(0, (4, 2)))
b.text(34.6, 3.55, "35 dB floor", ha="right", va="center", fontsize=6.3, color=RED)
rows = {s: 3 - i for i, s in enumerate(SCENES)}
for key, lab, mk, col, _ in LEVELS + [("t03", "gated 0.03", "o", ORANGE, 0.0)]:
    for s, v in zip(SCENES, WORST[key]):
        y = rows[s] + (0.0 if key == "t03" else 0.0)
        size = 26 if key == "t03" else 14
        b.scatter(v, y, s=size, marker=mk, color=col, edgecolor=DARK if key == "t03" else SLATE,
                  linewidth=0.5, zorder=4 if key == "t03" else 3)
for s, v in zip(SCENES, WORST["t03"]):
    b.text(v + 0.7, rows[s] + 0.13, f"{v:.2f} dB", ha="left", va="bottom", fontsize=6.0, color=DARK)
b.set_yticks([rows[s] for s in SCENES], SCENES)
b.set_ylim(-0.5, 3.6)
b.set_xlim(20, 58)
b.set_xlabel("worst judged view (dB), 96 views per scene")
b.set_title("(b) quality: worst view per level", fontsize=7.8, loc="left", color=DARK)
b.spines["top"].set_visible(False)
b.spines["right"].set_visible(False)
b.grid(axis="x", color="#E2E8F0", linewidth=0.5, zorder=0)
b.set_axisbelow(True)

handles = [
    Line2D([], [], color=ORANGE, marker="o", linestyle="none", markersize=6, markeredgecolor=DARK,
           markeredgewidth=0.5, label="gated 0.03 (95 % range in a)"),
    Line2D([], [], color=GREY, marker="x", linestyle="none", markersize=5, label="control: full sort twice"),
] + [
    Line2D([], [], color=col, marker=mk, linestyle="none", markersize=4.5, markeredgecolor=SLATE,
           markeredgewidth=0.4, label=lab + " (reported)")
    for _, lab, mk, col, _ in LEVELS
]
fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=6.2, frameon=False,
           bbox_to_anchor=(0.5, -0.02), handletextpad=0.4, columnspacing=1.0)
fig.tight_layout(rect=(0, 0.13, 1, 1), w_pad=1.6)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
