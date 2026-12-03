"""Result plot for winner 61 (hybrid root confirm), with winner 47 (its first result) beside it.

Every number is read from the record when the script runs. Sources:
  (a) counted cost, the gate of each idea (lower is cheaper; gate: H1/H0 <= 1 and H1/heuristic < 1):
      winning_ideas/_output/61_hybrid_root_confirm/full/10_summary/gate_summary.md
          (1024 generated views, 256 held out per seed, seeds 1337, 7, 42)
      winning_ideas/_output/47_hybrid_global_local_split/full/10_summary/gate_summary.md
          (60 held-out views per seed, the first result this idea confirms)
  (b) GPU frame time, ratio with its 95 percent bootstrap range, bunny, 1920 x 1080 (idea 182 measurement):
      playground/_output/182_gpu_tracer_remeasure/full/10_summary/gate_summary.md
          (section "Family hybrid61" and "Family hybrid47": columns GPU 1920 x 1080 and range)

Writes doc/repport/figures/winners/w61_results.png
"""
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
OUT = HERE.parent / "w61_results.png"

G61 = REPO / "winning_ideas" / "_output" / "61_hybrid_root_confirm" / "full" / "10_summary" / "gate_summary.md"
G47 = REPO / "winning_ideas" / "_output" / "47_hybrid_global_local_split" / "full" / "10_summary" / "gate_summary.md"
G182 = REPO / "playground" / "_output" / "182_gpu_tracer_remeasure" / "full" / "10_summary" / "gate_summary.md"

ORANGE, GREY, DARK, SLATE, GREEN = "#E8701A", "#94A3B8", "#1F2937", "#475569", "#15803D"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
SEEDS = ["1337", "7", "42"]
MARK = {"1337": "o", "7": "s", "42": "^"}


def read_counted(path):
    """Seed rows of the gate table: seed | H1/H0 (GATE) | H1/heuristic (GATE) | ..."""
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\|\s*(1337|7|42)\s*\|\s*([\d.]+)\s*\|\s*([\d.]+)\s*\|", line)
        if m:
            rows[m.group(1)] = (float(m.group(2)), float(m.group(3)))
    assert sorted(rows) == sorted(SEEDS), rows
    return rows


def read_gpu(path):
    """Rows '| bunny | arm | recorded | GPU 1920 x 1080 | range | ... | result | ... |' under the hybrid sections."""
    out = {}
    section = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("### "):
            section = "61" if line.startswith("### Family hybrid61") else "47" if line.startswith("### Family hybrid47") else None
        elif section and line.startswith("| bunny |"):
            cols = [c.strip() for c in line.strip().strip("|").split("|")]
            m = re.match(r"([\d.]+) to ([\d.]+)", cols[4])
            out[(section, cols[1])] = {"gpu": float(cols[3]), "lo": float(m.group(1)),
                                       "hi": float(m.group(2)), "result": cols[6]}
    return out


c61 = read_counted(G61)
c47 = read_counted(G47)
gpu = read_gpu(G182)
assert ("61", "h1 / h0") in gpu and ("61", "h1 / heuristic") in gpu
assert ("47", "h1 / h0") in gpu and ("47", "h1 / heuristic") in gpu

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"width_ratios": [1.0, 1.15]})

# ---- (a) counted cost per seed
groups = [("vs H0 (control)", 0), ("vs simple split rule", 1)]
for name, centre in groups:
    for label, data, colour, dx, hollow in (("61", c61, ORANGE, -0.13, False), ("47", c47, GREY, 0.13, True)):
        for seed in SEEDS:
            val = data[seed][centre]
            a.scatter(centre + dx, val, s=26, marker=MARK[seed], zorder=3, linewidth=1.0,
                      facecolor="white" if hollow else colour, edgecolor=colour)
a.axhline(1.0, color=SLATE, linewidth=0.8, linestyle=(0, (4, 2)))
a.text(-0.42, 1.0005, "1.0 = baseline cost", fontsize=5.6, color=SLATE, va="bottom")
a.set_xlim(-0.45, 1.45)
a.set_ylim(0.975, 1.005)
tick_labels = []
for name, centre in groups:
    v61 = [c61[s][centre] for s in SEEDS]
    v47 = [c47[s][centre] for s in SEEDS]
    tick_labels.append(f"{name}\n61: {min(v61):.4f} to {max(v61):.4f}\n47: {min(v47):.4f} to {max(v47):.4f}")
a.set_xticks([0, 1], tick_labels, fontsize=6.2)
a.set_ylabel("H1 cost / baseline cost (lower is cheaper)")
a.set_title("(a) counted cost, 61 against 47", fontsize=7.5, loc="left", color=DARK)
a_handles = [
    Line2D([], [], color="none", marker="o", markerfacecolor=ORANGE, markeredgecolor=ORANGE, markersize=4,
           label="61: 1024 views, 256 held out"),
    Line2D([], [], color="none", marker="o", markerfacecolor="white", markeredgecolor=GREY, markersize=4,
           label="47: 60 held out (first result)"),
    Line2D([], [], color="none", marker="o", markerfacecolor="white", markeredgecolor=SLATE, markersize=4,
           label="seed 1337 (circle), 7 (square), 42 (triangle)"),
]
a.legend(handles=a_handles, fontsize=5.4, frameon=False, loc="lower left", handlelength=1.0)
for s in ("top", "right"):
    a.spines[s].set_visible(False)

# ---- (b) GPU frame time with 95 percent range
rows = [  # (label, key)
    ("61, H1 vs simple split rule", ("61", "h1 / heuristic"), ORANGE),
    ("47, H1 vs simple split rule", ("47", "h1 / heuristic"), GREY),
    ("61, H1 vs H0", ("61", "h1 / h0"), ORANGE),
    ("47, H1 vs H0", ("47", "h1 / h0"), GREY),
]
for i, (label, key, colour) in enumerate(rows):
    y = len(rows) - 1 - i
    r = gpu[key]
    b.plot([r["lo"], r["hi"]], [y, y], color=colour, linewidth=2.2, solid_capstyle="butt", alpha=0.45)
    b.scatter(r["gpu"], y, s=30, zorder=3, color=colour if colour == ORANGE else "white",
              edgecolor=colour, linewidth=1.0)
    b.text(max(r["hi"], 1.0) + 0.0012, y, f"{r['gpu']:.4f}  ({r['result']})", fontsize=5.6,
           va="center", color=DARK)
b.axvline(1.0, ymin=0.36, color=SLATE, linewidth=0.8, linestyle=(0, (4, 2)))
b.set_yticks(range(len(rows)), [r[0] for r in rows][::-1])
b.set_xlim(0.982, 1.024)
b.set_ylim(-1.5, len(rows) - 0.4)
b.set_xlabel("GPU frame time ratio (lower is faster)")
b.set_title("(b) GPU frame time, measured in idea 182", fontsize=7.5, loc="left", color=DARK)
b_handles = [Patch(facecolor=ORANGE, alpha=0.6, label="61 (the winner)"),
             Patch(facecolor=GREY, alpha=0.6, label="47 (its first result)"),
             Patch(facecolor=SLATE, alpha=0.0, label="bar = 95 % range; 1.0 = baseline")]
b.legend(handles=b_handles, fontsize=5.4, frameon=False, loc="lower left", handlelength=1.2)
for s in ("top", "right"):
    b.spines[s].set_visible(False)

fig.tight_layout(w_pad=2.0)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
