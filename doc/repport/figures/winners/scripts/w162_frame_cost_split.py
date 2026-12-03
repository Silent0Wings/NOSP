"""Second data plot for winner 162: where the frame cost goes, per mesh (no real picture exists).

Numbers (all from the record, read at run time):
- winning_ideas/_output/162_shadow_caster_table_tuned_baseline/full/09_score/scores.json
  per_mesh.<mesh>.mean_ns.frustum_tuned : GPU pass (gpu), CPU decision (pick), CPU hand-off (submit)
  per_mesh.<mesh>.mean_ns.table_seed4242 : the same three parts for the table arm, seed 4242
  per_mesh.<mesh>.mean_ns.full          : whole-mesh draw, GPU pass (gpu) and hand-off (submit), no decision
  per_mesh.<mesh>.groups                : number of groups of the mesh
Means over the held-out light poses, converted from nanoseconds to microseconds per frame.
The frame sum (gpu + pick + submit) is checked against the record's frame value.

Writes doc/repport/figures/winners/w162_frame_cost_split.png (300 dpi, white).
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = Path(__file__).resolve()
REPO = HERE.parents[5]
SCORES = (REPO / "winning_ideas" / "_output" / "162_shadow_caster_table_tuned_baseline"
          / "full" / "09_score" / "scores.json")
OUT = HERE.parents[1] / "w162_frame_cost_split.png"

DARK = "#1F2937"
ORANGE = "#E8701A"
GREY = "#94A3B8"
SKY = "#38BDF8"
PURPLE = "#7C3AED"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

data = json.loads(SCORES.read_text(encoding="utf-8"))["per_mesh"]
MESHES = ["T100k_1", "T100k_2", "T100k_3", "T250k_1", "T250k_2", "T250k_3",
          "T500k_1", "T500k_2", "T500k_3"]
US = 1000.0

fig, ax = plt.subplots(figsize=(7.0, 4.6))
fig.patch.set_facecolor("white")

ARM_OFFSET = {"tuned": 0.26, "table": 0.0, "whole": -0.26}
BAR_H = 0.24
GPU_C, DEC_C, HAND_C = "#CBD5E1", PURPLE, DARK
TABLE_GPU, TABLE_DEC, TABLE_HAND = "#FDBA74", ORANGE, "#9A3412"

ylabels, ylocs = [], []
for i, mesh in enumerate(MESHES):
    m = data[mesh]
    mn = m["mean_ns"]
    yc = len(MESHES) - 1 - i
    ylabels.append("%s  (%d groups)" % (mesh, m["groups"]))
    ylocs.append(yc)

    for arm, key in (("tuned", "frustum_tuned"), ("table", "table_seed4242"), ("whole", "full")):
        a = mn[key]
        gpu = a["gpu"] / US
        dec = a["pick"] / US
        hand = a["submit"] / US
        frame = a["frame"] / US
        assert abs(gpu + dec + hand - frame) < 0.02, (mesh, key)
        y = yc + ARM_OFFSET[arm]
        if arm == "tuned":
            c_gpu, c_dec, c_hand = GPU_C, DEC_C, HAND_C
        elif arm == "table":
            c_gpu, c_dec, c_hand = TABLE_GPU, TABLE_DEC, TABLE_HAND
        else:
            c_gpu, c_dec, c_hand = GPU_C, None, HAND_C
        ax.barh(y, gpu, height=BAR_H, color=c_gpu, edgecolor="white", lw=0.4, zorder=2)
        left = gpu
        if c_dec is not None:
            ax.barh(y, dec, height=BAR_H, left=left, color=c_dec, edgecolor="white", lw=0.4, zorder=2)
            left += dec
        ax.barh(y, hand, height=BAR_H, left=left, color=c_hand, edgecolor="white", lw=0.4, zorder=2)
        ax.text(frame + 0.6, y, "%.1f" % frame, va="center", ha="left", fontsize=6.5, color=DARK)

ax.set_yticks(ylocs)
ax.set_yticklabels(ylabels, fontsize=7.2, color=DARK)
ax.tick_params(axis="y", length=0)
ax.set_ylim(-0.6, len(MESHES) - 0.4)
ax.set_xlim(0, 95)
ax.set_xlabel("frame cost per light pose, microseconds (mean over held-out poses; lower is better)",
              color=DARK, fontsize=7.5)
for s in ("top", "right"):
    ax.spines[s].set_visible(False)
ax.spines["left"].set_color(GREY)
ax.spines["bottom"].set_color(GREY)
ax.grid(axis="x", color="#E2E8F0", lw=0.6, zorder=0)

# arm labels on the right of the first mesh row, as a key
handles = [
    Patch(color=GPU_C, label="GPU pass: tuned check (top bar), whole-mesh draw (bottom bar)"),
    Patch(color=PURPLE, label="tuned check: CPU decision"),
    Patch(color=DARK, label="CPU hand-off: tuned check and whole-mesh draw"),
    Patch(color=TABLE_HAND, label="CPU hand-off: table"),
    Patch(color=TABLE_GPU, label="table (middle bar): GPU pass"),
    Patch(color=ORANGE, label="table: CPU decision (cell lookup + tuned test)"),
]
fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=6.8,
           bbox_to_anchor=(0.5, -0.02), handlelength=1.4, columnspacing=1.0)

fig.subplots_adjust(left=0.2, right=0.98, top=0.97, bottom=0.24)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
