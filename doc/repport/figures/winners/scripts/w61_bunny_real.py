"""Real picture for winner 61 (hybrid root confirm): GPU renders of the bunny, one view, four trees.

No real picture exists in winning_ideas/_output/61_* or playground/_output/61_*. The renders used here are
the record of idea 182 (GPU re-measurement), the bunny frames of the 61 trees:
  playground/_output/182_gpu_tracer_remeasure/full/08_shots/hybrid61/bunny/shot_v348_{sah,heuristic,h0,h1}_n32_960x540.png
  playground/_output/182_gpu_tracer_remeasure/full/08_shots/hybrid61/bunny/shot_shot.csv
    (rows for view 348, layout n32: hit_px per tree, and the four difference columns id_diff_px, tie_px,
     t_diff_px, timed_diff_px against the CPU check)
The picture is only cropped and placed side by side; nothing is re-rendered.

Writes doc/repport/figures/winners/w61_bunny_real.png
"""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
OUT = HERE.parent / "w61_bunny_real.png"
SHOTS = REPO / "playground" / "_output" / "182_gpu_tracer_remeasure" / "full" / "08_shots" / "hybrid61" / "bunny"
CSV = SHOTS / "shot_shot.csv"

VIEW = "348"
LAYOUT = "n32"
ARMS = [("sah", "default SAH tree"), ("heuristic", "depth-2 simple split rule"), ("h0", "H0, fully node-wise"),
        ("h1", "H1, gate arm of 61")]
CROP = (330, 120, 630, 430)  # bunny area of the 960 x 540 frame
DARK, SLATE = "#1F2937", "#475569"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

rows = []
with CSV.open(encoding="utf-8") as fh:
    lines = [ln for ln in fh if not ln.startswith("#")]
for r in csv.DictReader(lines):
    if r["view"] == VIEW and r["layout"] == LAYOUT and r["arm"] in dict(ARMS):
        rows.append(r)
found = {r["arm"]: r for r in rows}
assert set(found) == set(dict(ARMS)), found.keys()
hits = {int(found[a]["hit_px"]) for a, _ in ARMS}
diffs = sum(int(found[a][c]) for a, _ in ARMS for c in ("id_diff_px", "tie_px", "t_diff_px", "timed_diff_px"))
assert len(hits) == 1, hits

fig, axes = plt.subplots(1, 4, figsize=(7.0, 2.35))
for ax, (arm, label) in zip(axes, ARMS):
    img = Image.open(SHOTS / f"shot_v{VIEW}_{arm}_{LAYOUT}_960x540.png").convert("RGB").crop(CROP)
    ax.imshow(img)
    ax.set_title(label, fontsize=6.8, color=DARK, pad=3)
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_color("#94A3B8")
        s.set_linewidth(0.6)
fig.text(0.01, 0.005,
         f"Bunny, view {VIEW}, 960 x 540 frame cropped. Hit pixels: {hits.pop():,} for every tree; "
         f"pixels differing from the CPU check, all four columns: {diffs}.",
         fontsize=6.4, color=SLATE, ha="left", va="bottom")
fig.tight_layout(rect=(0, 0.06, 1, 1), w_pad=0.6)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
