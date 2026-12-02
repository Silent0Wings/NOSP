"""Second data plot for winner 165: share of visible parts wrongly hidden, per tier, next to 149 and 160.

Numbers (all from the record; holes are reported, not gated):
  winning_ideas/165_configurable_onion_cache/GRADUATION.md: holes 0.43 / 0.59 / 0.41 % of visible parts (165).
  winning_ideas/_output/165_configurable_onion_cache/full/08_summary/gate_summary.md: holes column, per_view rows.
  winning_ideas/160_gpu_visibility_onion_cache/GRADUATION.md: holes about 0.9 % (one value, drawn at every tier).
  winning_ideas/149_gpu_resident_visibility/GRADUATION.md: holes about 1 % (one value, drawn at every tier).
Writes: doc/repport/figures/winners/w165_holes.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w165_holes.png"))
RUST, ORANGE, GREY, DARK, SLATE = "#9A3412", "#E8701A", "#94A3B8", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
TIERS = ["T100k", "T250k", "T500k"]

series = [("149, V3 cell table (about 1 %)", [1.0, 1.0, 1.0], GREY),
          ("160, V2 onion cache (about 0.9 %)", [0.9, 0.9, 0.9], ORANGE),
          ("165, tuned zone (measured)", [0.43, 0.59, 0.41], RUST)]

fig, ax = plt.subplots(figsize=(7.0, 2.8))
x = np.arange(len(TIERS))
w = 0.26
for i, (lab, vals, c) in enumerate(series):
    xs = x + (i - 1) * w
    ax.bar(xs, vals, w * 0.92, color=c, label=lab, zorder=2)
    for xx, v in zip(xs, vals):
        ax.text(xx, v + 0.02, (f"{v:.2f}" if i == 2 else f"about {v:g}"), ha="center", va="bottom", fontsize=6.5, color=DARK)
ax.axhline(0, color=GREY, lw=1.0, zorder=1)
ax.set_xticks(x, TIERS)
ax.set_ylim(0, 1.3)
ax.set_ylabel("visible parts wrongly hidden (%)")
ax.set_title("Winner 165 holds the fewest wrongly hidden parts of the three. Reported only, not gated.",
             fontsize=7.5, loc="left", color=DARK)
ax.legend(fontsize=6.5, frameon=False, loc="upper right", ncol=3)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.grid(axis="y", color="#E2E8F0", lw=0.6, zorder=0)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
