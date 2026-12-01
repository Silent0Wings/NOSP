"""Result plot for winner 14 (cheapest spatial structure chosen per view).

Numbers, all from the record:
  winning_ideas/_output/14_per_view_structure_selection/full/03_report/structure_selection_bunny.md
    winner histogram (share of views per structure), entrant mean composite cost (Ok views), global best
    tinybvh, view-dependence index 0.3955, per-view oracle gain 5.693 %
  winning_ideas/_output/14_per_view_structure_selection/full/02_select/entrants.csv (status per entrant)
Panel (b) divides each entrant's record mean by tinybvh's record mean (the global best and baseline);
the per-view choice bar is 1 - 0.05693 (the record's oracle gain). These ratios are computed here from the
record's means, and the script prints them.

Writes doc/repport/figures/winners/w14_result.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w14_result.png"

ORANGE, GREY, DARK, SLATE = "#E8701A", "#94A3B8", "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

share = {"tinybvh": 60.45, "uniform-grid": 35.48, "bvh-index": 2.13, "flatbvh-sah": 1.93}
mean = {"tinybvh": 54466.0, "uniform-grid": 55004.2, "bvh-index": 57088.2, "flatbvh-sah": 57860.0,
        "nosp-oracle": 56930.8, "pca-oriented": 82863.5, "rtree": 321045.9, "bruteforce": 9572814.1}
base = mean["tinybvh"]
ratio = {k: v / base for k, v in mean.items()}
for k, v in ratio.items():
    print(f"{k}: mean {mean[k]} ratio to tinybvh {v:.4f}")
ratio["per-view choice"] = 1 - 0.05693
print("per-view choice ratio", round(ratio["per-view choice"], 5))

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.1), gridspec_kw={"width_ratios": [1, 1.25]})

order_a = ["tinybvh", "uniform-grid", "bvh-index", "flatbvh-sah"]
ya = list(range(len(order_a)))[::-1]
a.barh(ya, [share[k] for k in order_a], color=[ORANGE if k == "tinybvh" else "#F4A261" for k in order_a],
       height=0.6)
for y, k in zip(ya, order_a):
    a.text(share[k] + 1.0, y, f"{share[k]:.2f} %", va="center", fontsize=6.6, color=DARK)
a.set_yticks(ya, order_a)
a.set_xlim(0, 75)
a.set_xlabel("share of the 6000 views won (%)")
a.set_title("(a) which structure wins each view", loc="left", fontsize=7.8, color=DARK)

order_b = ["tinybvh", "uniform-grid", "per-view choice", "nosp-oracle", "bvh-index", "flatbvh-sah",
           "pca-oriented", "rtree", "bruteforce"]
yb = list(range(len(order_b)))[::-1]
cols = []
for k in order_b:
    if k == "tinybvh":
        cols.append(GREY)
    elif k == "per-view choice":
        cols.append(ORANGE)
    else:
        cols.append("#CBD5E1")
b.barh(yb, [ratio[k] for k in order_b], color=cols, height=0.6)
b.set_xscale("log")
b.axvline(1.0, color=DARK, lw=0.9, ls="--")
b.text(30, yb[3], "dashed line: tinybvh alone = 1.0", fontsize=6.4, color=DARK, ha="left", va="center")
for y, k in zip(yb, order_b):
    v = ratio[k]
    lab = f"{v:.3f}" if v < 10 else f"{v:,.0f}"
    b.text(v * 1.08, y, lab, va="center", fontsize=6.2, color=DARK)
b.set_yticks(yb, order_b)
b.set_xlim(0.8, 1000)
b.set_xlabel("mean counted cost, ratio to tinybvh alone (log scale)")
b.set_title("(b) mean counted cost against the best single", loc="left", fontsize=7.8, color=DARK)
for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)

fig.text(0.5, 0.01,
         "Counted work, not time. The per-view choice is in-sample (5.693 % less than tinybvh alone).",
         ha="center", fontsize=6.4, color=DARK)
fig.tight_layout(rect=(0, 0.05, 1, 1))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
