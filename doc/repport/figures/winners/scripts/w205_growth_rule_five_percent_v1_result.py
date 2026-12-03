"""Result plot for idea 205: the growth rule against the engine rule on fresh small meshes (Turbo).

Numbers read at run time from the record (read only):
  winning_ideas/_output/205_growth_rule_five_percent/full/09_summary/gate_summary.md
    table of the test meshes: triangles, time growth / engine (own 95 % CI upper end),
    SAH growth / engine. The median line is the text "Test set: median pooled time ratio ... ".

Left: time ratio, growth rule / engine rule (below 1 is faster; the gate needs the CI upper end below 1).
Right: tree quality, SAH sum ratio, growth rule / engine rule (the gate limit is 1.05, a 5 % loss).
Writes doc/repport/figures/winners/w205_growth_rule_five_percent_v1_result.png (300 dpi).
"""
import os
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w205_growth_rule_five_percent_v1_result.png"
SUMMARY = ROOT / "winning_ideas" / "_output" / "205_growth_rule_five_percent" / "full" / "09_summary" / "gate_summary.md"

DARK, ORANGE, GREY, SLATE, LIGHT, RED = "#1F2937", "#E8701A", "#94A3B8", "#475569", "#F4A261", "#DC2626"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.2})

text = SUMMARY.read_text(encoding="utf-8")
med = re.search(r"median pooled time ratio growth / engine ([\d.]+) \(CI upper ([\d.]+)\); median pooled SAH ratio growth / engine ([\d.]+)", text)
MED_T, MED_T_UP, MED_S = float(med.group(1)), float(med.group(2)), float(med.group(3))

rows = []
for line in text.splitlines():
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) >= 4 and cells[0].startswith(("F1_", "F2_", "F3_", "F4_")) and re.fullmatch(r"\d+", cells[1]):
        t = re.fullmatch(r"([\d.]+) \(([\d.]+)\)", cells[2])
        rows.append((cells[0], float(t.group(1)), float(t.group(2)), float(cells[3])))
assert len(rows) == 12, len(rows)
rows.sort(key=lambda r: r[1])  # fastest at the top

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.9), gridspec_kw={"width_ratios": [1, 1]})
for k, (n, t, tu, s) in enumerate(rows):
    a.plot([t, tu], [k, k], color=LIGHT, lw=2.4, solid_capstyle="butt", zorder=2)
    a.plot(t, k, "o", color=ORANGE, ms=4.2, zorder=3)
    b.plot(s, k, "o", color=ORANGE, ms=4.2, zorder=3)
a.axvline(1.0, color=SLATE, lw=0.9, ls="--")
a.axvline(MED_T, color=ORANGE, lw=0.7, ls=":")
a.text(MED_T + 0.01, len(rows) - 0.4, f"median {MED_T:.2f}", fontsize=5.9, color=ORANGE, va="bottom")
a.text(0.995, len(rows) - 0.3, "usual engine rule = 1", fontsize=5.9, color=SLATE, ha="right", va="bottom")
a.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=6.0)
a.set_xlim(0.1, 1.1)
a.set_ylim(-1.2, len(rows) + 0.2)
a.set_xlabel("time, growth rule / usual engine rule", color=DARK)
a.set_title("(a) update time (CI upper end shown)", fontsize=7.2, loc="left", color=DARK)

b.axvline(1.0, color=SLATE, lw=0.9, ls="--")
b.axvline(1.05, color=RED, lw=0.9, ls="--")
b.axvline(MED_S, color=ORANGE, lw=0.7, ls=":")
b.text(1.052, len(rows) - 0.3, "limit 1.05 (5 %)", fontsize=5.9, color=RED, va="bottom")
b.text(0.999, len(rows) - 0.3, "usual engine\nrule = 1", fontsize=5.9, color=SLATE, ha="right", va="bottom")
b.text(MED_S - 0.002, -0.9, f"median {MED_S:.2f}", fontsize=5.9, color=ORANGE, ha="right", va="top")
b.set_yticks([])
b.set_xlim(0.97, 1.11)
b.set_ylim(-1.2, len(rows) + 0.2)
b.set_ylim(-1.2, len(rows) + 0.2)
b.set_xlabel("tree quality, SAH sum, growth rule / usual engine rule", color=DARK)
b.set_title("(b) tree quality against the 5 % limit", fontsize=7.2, loc="left", color=DARK)

for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE)
a.errorbar([], [], fmt="none")
a.legend(handles=[Line2D([], [], color=LIGHT, lw=2.4, label="95 % CI, upper end")],
         loc="lower right", fontsize=5.9, frameon=False, handlelength=1.5)
fig.tight_layout(w_pad=1.2)
os.makedirs(OUT.parent, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "median", MED_T, MED_T_UP, MED_S)
