"""Second data plot for winner 211 (no real picture of this idea exists in the record).

Writes doc/repport/figures/winners/w211_slow_frames.png.

Left panel: per camera path, the median frame time of the shared cache (idea 209) against the
batched arm (shared_batch), at 160 and 640 copies, both in microseconds. Points below the diagonal
are paths where the batch is faster.
Right panel: 99th percentile of the per-frame host time, shared cache against the batch.

Sources (all numbers from the record, read only):
  winning_ideas/_output/211_shared_cache_non_blocking_batch/full/06_summary/summary.md
    section "Per-path median frame time, S160 (microseconds)" and "... S640 ..." (left panel; the
      columns "shared" and "shared_batch (gated)" are read from these two tables at run time)
    section "99th percentile of the per-frame host time" (right panel):
      S160 shared 14429.4 us, batch 829.6 us; S640 shared 48467.3 us, batch 2687.5 us
  winning_ideas/211_shared_cache_non_blocking_batch/GRADUATION.md (paths slower than live culling
      on mean frames; the 27 paths)
"""
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
SUMMARY = os.path.join(ROOT, "playground", "_output", "211_shared_cache_non_blocking_batch",
                       "full", "06_summary", "summary.md")
OUT = os.path.normpath(os.path.join(HERE, os.pardir, "w211_slow_frames.png"))

DARK = "#1F2937"
ORANGE = "#E8701A"
RUST = "#9A3412"
GREY = "#94A3B8"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def read_table(text, heading):
    """Return {path: (shared, shared_batch)} from the markdown table under heading."""
    start = text.index(heading)
    lines = text[start:].splitlines()[1:]
    rows = {}
    for line in lines:
        if line.startswith("## "):
            break
        if not line.startswith("| ") or line.startswith("| path") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows[cells[0]] = (float(cells[6]), float(cells[7]))
    assert len(rows) == 27, (heading, len(rows))
    return rows


with open(SUMMARY, encoding="utf-8") as f:
    text = f.read()
t160 = read_table(text, "## Per-path median frame time, S160")
t640 = read_table(text, "## Per-path median frame time, S640")

fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.3), gridspec_kw={"width_ratios": [1.25, 1]})

for rows, col, mk, lab in ((t160, ORANGE, "o", "160 copies"), (t640, RUST, "s", "640 copies")):
    sh = np.array([v[0] for v in rows.values()])
    bt = np.array([v[1] for v in rows.values()])
    a.scatter(sh, bt, s=18, color=col, marker=mk, alpha=0.85, edgecolor="white", linewidth=0.4,
              zorder=3, label=lab)

lims = [8, 9000]
a.plot(lims, lims, color=DARK, lw=0.8, ls=(0, (4, 2)), zorder=1)
a.text(6000, 150, "batch faster\nbelow the line", fontsize=6.8, color=SLATE, ha="center", va="center")
a.set_xscale("log")
a.set_yscale("log")
a.set_xlim(lims)
a.set_ylim(lims)
a.set_xlabel("shared cache, median frame (µs)")
a.set_ylabel("batched arm, median frame (µs)")
a.set_title("(a) one dot per camera path", fontsize=8, loc="left", color=DARK)
h_leg, l_leg = a.get_legend_handles_labels()
h_leg.append(Line2D([], [], color=DARK, lw=0.8, ls=(0, (4, 2))))
l_leg.append("equal (diagonal)")
a.legend(h_leg, l_leg, fontsize=6.8, frameon=False, loc="upper left", handletextpad=0.3)

# 99th percentile of the per-frame host time (summary.md, section "99th percentile ...")
p99 = {"160 copies": (14.4, 0.83), "640 copies": (48.5, 2.69)}  # ms: shared, batch
xs = np.arange(2)
w = 0.36
shared_vals = [p99["160 copies"][0], p99["640 copies"][0]]
batch_vals = [p99["160 copies"][1], p99["640 copies"][1]]
b.bar(xs - w / 2, shared_vals, w * 0.92, color=GREY, label="shared cache (idea 209)")
b.bar(xs + w / 2, batch_vals, w * 0.92, color=ORANGE, label="batched arm (211)")
for xx, v in zip(xs - w / 2, shared_vals):
    b.text(xx, v + 1.0, f"{v:.1f}", ha="center", va="bottom", fontsize=7.2, color=DARK)
for xx, v in zip(xs + w / 2, batch_vals):
    b.text(xx, v + 1.0, f"{v:.2f}", ha="center", va="bottom", fontsize=7.2, color=DARK)
b.set_xticks(xs, ["160 copies", "640 copies"])
b.set_ylim(0, 60)
b.set_ylabel("99th percentile host time per frame (ms)")
b.set_title("(b) the slow frames", fontsize=8, loc="left", color=DARK)
b.legend(fontsize=6.8, frameon=False, loc="upper right")

for ax in (a, b):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE)

fig.tight_layout(w_pad=2.0)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
