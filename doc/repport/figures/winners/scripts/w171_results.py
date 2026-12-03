"""Result plot for winner 171 (one visibility cache per object, three cache arms: v3, v2, onion4).

Numbers (all from the record):
  winning_ideas/_output/171_scene_visibility_caches_fixed/full/06_summary/gate_summary.md
    frame-time table (first table, 'frame us' and 'vs obj_frustum' columns) for sizes S10, S40, S160 (10, 40, 160 objects).
  Gate summary, first table: worst-size medians and upper CI for each arm (quoted in the report, not drawn).
Left: frame time in microseconds, the record's 'frame us' column (baselines in grey, the three caches in orange).
Right: frame time against per-object frustum culling, the record's 'vs obj_frustum' column; 1.0 = the baseline.
Writes: doc/repport/figures/winners/w171_results.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w171_results.png"))
ORANGE, LIGHT, RUST, GREY, DARK, SLATE, GREEN = "#E8701A", "#F4A261", "#9A3412", "#94A3B8", "#1F2937", "#475569", "#15803D"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
SIZES = ["10 objects", "40 objects", "160 objects"]

frame_us = {  # arm: [S10, S40, S160]
    "draw-everything": [228.9, 872.9, 3475.6],
    "per-object frustum culling": [149.0, 453.1, 1512.3],
    "v3": [101.3, 285.8, 945.1],
    "v2": [105.3, 270.0, 957.2],
    "onion4": [97.0, 260.6, 959.5],
}
vs_frustum = {  # arm: [S10, S40, S160]
    "v3": [0.6378, 0.5783, 0.6481],
    "v2": [0.6858, 0.5875, 0.6384],
    "onion4": [0.6126, 0.5473, 0.6405],
}

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1.25, 1]})
x = np.arange(len(SIZES))
arms = [("draw-everything", GREY), ("per-object frustum culling", "#CBD5E1"), ("v3", LIGHT), ("v2", RUST), ("onion4", ORANGE)]
w = 0.16
for i, (arm, c) in enumerate(arms):
    xs = x + (i - 2) * w
    a.bar(xs, frame_us[arm], w * 0.92, color=c, label=arm, zorder=2, edgecolor="white", lw=0.4)
a.set_yscale("log")
a.set_xticks(x, SIZES)
a.set_ylabel("frame time, microseconds (log)")
a.set_title("(a) frame time", fontsize=8, loc="left", color=DARK)
a.legend(fontsize=5.8, frameon=False, ncol=2, loc="upper left")
a.grid(axis="y", color="#E2E8F0", lw=0.6, zorder=0)
for s in ("top", "right"):
    a.spines[s].set_visible(False)

w2 = 0.22
for i, arm in enumerate(["v3", "v2", "onion4"]):
    c = {"v3": LIGHT, "v2": RUST, "onion4": ORANGE}[arm]
    xs = x + (i - 1) * w2
    b.bar(xs, vs_frustum[arm], w2 * 0.92, color=c, label=arm, zorder=2)
    for xx, v in zip(xs, vs_frustum[arm]):
        b.text(xx, v + 0.01, f"{v:.2f}", ha="center", va="bottom", fontsize=6, color=DARK)
b.axhline(1.0, color=GREY, lw=1.2, zorder=1)
b.set_xticks(x, SIZES, fontsize=6.6)
b.set_ylim(0, 1.2)
b.set_ylabel("ratio to per-object frustum culling (1.0)")
b.set_title("(b) against per-object frustum culling", fontsize=8, loc="left", color=DARK)
b.legend(fontsize=6, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3)
for s in ("top", "right"):
    b.spines[s].set_visible(False)
b.grid(axis="y", color="#E2E8F0", lw=0.6, zorder=0)

fig.text(0.5, 0.99,
         "Winner 171: each object keeps its own cache. Lower bars are faster; the grey line is the baseline (ratio 1.0).\n"
         "Frame times and ratios are the gate summary's own table (mean frame time; median ratio per size).",
         ha="center", va="top", fontsize=6.6, color=DARK)
fig.tight_layout(rect=(0, 0, 1, 0.9))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
