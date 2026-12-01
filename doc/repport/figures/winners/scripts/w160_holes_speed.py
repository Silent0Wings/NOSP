"""Second data plot for winner 160: speed gained against wrongly hidden parts, next to 149 and 165.

Numbers (all from the record):
  winning_ideas/160_gpu_visibility_onion_cache/GRADUATION.md: V2 vs whole mesh 15.4 / 28.9 / 44.5 %; holes about 0.9 %.
  winning_ideas/149_gpu_resident_visibility/GRADUATION.md: V3 vs whole mesh 36.5 / 37.2 / 51.8 %; holes about 1 %.
  winning_ideas/165_configurable_onion_cache/GRADUATION.md: 42.0 / 40.3 / 51.7 %; holes 0.43 / 0.59 / 0.41 %.
Holes are reported, not gated. 149 and 160 give a single holes value, drawn at every tier as "about".
Writes: doc/repport/figures/winners/w160_holes_speed.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w160_holes_speed.png"))
ORANGE, RUST, GREY, DARK, SLATE = "#E8701A", "#9A3412", "#94A3B8", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
MK = ["o", "s", "^"]
TIERS = ["T100k", "T250k", "T500k"]
series = [
    ("149, V3 cell table (holes about 1 %)", [36.5, 37.2, 51.8], [1.0, 1.0, 1.0], GREY, False),
    ("160, V2 onion cache (holes about 0.9 %)", [15.4, 28.9, 44.5], [0.9, 0.9, 0.9], ORANGE, False),
    ("165, tuned zone (holes measured)", [42.0, 40.3, 51.7], [0.43, 0.59, 0.41], RUST, True),
]
fig, ax = plt.subplots(figsize=(7.0, 3.4))
for lab, sp, ho, c, exact in series:
    ax.plot(sp, ho, color=c, lw=0.7, alpha=0.6, zorder=1)
    for k in range(3):
        ax.scatter(sp[k], ho[k], s=30, marker=MK[k], zorder=3, lw=1.0,
                   facecolor=c if exact else "white", edgecolor=c)
ax.set_xlim(10, 58)
ax.set_ylim(0, 1.3)
ax.set_xlabel("% faster than the whole-mesh draw", fontsize=8.0)
ax.set_ylabel("visible parts wrongly hidden (%)", fontsize=8.0)
h1 = [Line2D([], [], color=c, marker="o", lw=0.7, ms=4, mfc=c if ex else "white") for _, _, _, c, ex in series]
h2 = [Line2D([], [], color=SLATE, marker=m, ls="none", ms=4, mfc="white") for m in MK]
ax.legend(h1 + h2, [s[0] for s in series] + TIERS, fontsize=7.0, frameon=False, loc="lower left", handlelength=1.6)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.set_title("Winner 160 against its neighbours: gain and holes", fontsize=7.5, loc="left", color=DARK)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
