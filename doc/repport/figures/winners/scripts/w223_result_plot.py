"""Result plot for winner 223 (shadow rays with the learned surface, small statues).

Numbers are read at run time from the record, not typed in:
  - winning_ideas/_output/223_shadow_rays_small_statues/full/11_summary/summary.md
    * "Gate" table: per statue, the largest median of surface / any_hit over the
      3 seeds (with its seed) and the largest 95 % upper end (with its seed).
    * "Time by part, seed 1337" table: per statue, any_hit total, and the surface
      arm's host step, scoring pass, shadow dispatch and total (microseconds per frame).
  - winning_ideas/223_shadow_rays_small_statues/GRADUATION.md is the verdict text
    (PASS 5 of 5, gate: at least 4 of 5 statues); it is checked for the PASS line.

Left panel: ratio surface / plain any-hit per statue. Baseline = 1.0 (dashed).
Right panel: time per frame of 3 moving lights, seed 1337, plain any-hit against the
surface arm split into host step, scoring pass and shadow dispatch.

Output: doc/repport/figures/winners/w223_result_plot.png
Run:    tools\\training\\.venv\\Scripts\\python.exe -B doc\\repport\\figures\\winners\\scripts\\w223_result_plot.py
"""

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

REPO = Path(__file__).resolve().parents[5]
IDEA = "223_shadow_rays_small_statues"
SUMMARY = REPO / "winning_ideas" / "_output" / IDEA / "full" / "11_summary" / "summary.md"
GRADUATION = REPO / "winning_ideas" / IDEA / "GRADUATION.md"
OUT = REPO / "doc" / "repport" / "figures" / "winners" / "w223_result_plot.png"

ORANGE = "#E8701A"
ORANGE_DEEP = "#9A3412"
ORANGE_LIGHT = "#F4A261"
GREY = "#94A3B8"
DARK = "#1F2937"
GREEN = "#15803D"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

NAMES = {
    "armadillo": "Armadillo",
    "dragon_res1": "Dragon (res 1)",
    "happy_buddha": "Happy Buddha",
    "lucy_1m": "Lucy (1 M copy)",
    "thai_statue_1m": "Thai (1 M copy)",
}
ORDER = ["armadillo", "dragon_res1", "happy_buddha", "lucy_1m", "thai_statue_1m"]


def read_gate(text):
    """Rows of the gate table: statue | triangles | cells | median (seed) | upper (seed) | pass."""
    rows = {}
    pat = re.compile(
        r"^\| (\w+) \| (\d+) \| (\d+) \| ([\d.]+) \(seed (\d+)\) \| ([\d.]+) \(seed (\d+)\) \| (pass|fail) \|",
        re.M,
    )
    for m in pat.finditer(text):
        name = m.group(1)
        rows[name] = {
            "median": float(m.group(4)),
            "median_seed": m.group(5),
            "upper": float(m.group(6)),
            "upper_seed": m.group(7),
            "pass": m.group(8) == "pass",
        }
    return rows


def read_time(text):
    """Rows of the time-by-part table for seed 1337 (microseconds per frame)."""
    out = {}
    num = re.compile(r"([\d.]+)")
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 7 or cells[0] not in NAMES:
            continue
        arm = cells[1]
        if arm == "any_hit":
            out.setdefault(cells[0], {})["any_hit"] = float(num.search(cells[5]).group(1))
        elif arm == "surface":
            d = out.setdefault(cells[0], {})
            d["host"] = float(num.search(cells[2]).group(1))
            d["scoring"] = float(num.search(cells[3]).group(1))
            d["dispatch"] = float(num.search(cells[4]).group(1))
            d["surface"] = float(cells[5])
            d["scoring_share"] = float(num.search(cells[6]).group(1))
    return out


def main():
    summary = SUMMARY.read_text(encoding="utf-8")
    graduation = GRADUATION.read_text(encoding="utf-8")
    assert "PASS 5/5" in graduation, "GRADUATION.md no longer says PASS 5/5"
    gate = read_gate(summary)
    timing = read_time(summary)
    for s in ORDER:
        assert s in gate, f"gate row missing for {s}"
        assert s in timing and "surface" in timing[s], f"time row missing for {s}"

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.7),
                                   gridspec_kw={"width_ratios": [1.15, 1.0], "wspace": 0.08})

    # Left: ratio per statue, median dot and line to the 95 % upper end.
    ys = list(range(len(ORDER)))[::-1]
    ax1.axvline(1.0, color=GREY, lw=1.2, ls="--", zorder=1)
    ax1.text(1.01, -0.55, "baseline 1.0", ha="left", va="bottom",
             fontsize=7, color=SLATE, clip_on=False)
    for y, s in zip(ys, ORDER):
        g = gate[s]
        ax1.plot([g["median"], g["upper"]], [y, y], color=ORANGE, lw=2.2, solid_capstyle="round", zorder=3)
        ax1.plot([g["upper"]], [y], marker="|", color=DARK, ms=9, mew=1.4, zorder=4)
        ax1.plot([g["median"]], [y], marker="o", color=ORANGE, ms=6, mec=DARK, mew=0.5, zorder=5)
        ax1.text(1.035, y, f"{g['median']:.3f} (upper {g['upper']:.3f})", va="center", ha="left",
                 fontsize=6.8, color=DARK)
    ax1.set_yticks(ys)
    ax1.set_yticklabels([NAMES[s] for s in ORDER])
    ax1.set_xlim(0.84, 1.20)
    ax1.set_ylim(-0.6, len(ORDER) - 0.1)
    ax1.set_xticks([0.85, 0.90, 0.95, 1.00])
    ax1.set_xlabel("surface / any-hit ratio (lower is better)")
    ax1.set_title("Ratio: worst of 3 seeds", fontsize=8.5, color=DARK, loc="left")
    for side in ("top", "right"):
        ax1.spines[side].set_visible(False)

    # Right: time per frame, seed 1337, microseconds.
    bar_h = 0.36
    for y, s in zip(ys, ORDER):
        t = timing[s]
        ax2.barh(y + bar_h / 2 + 0.02, t["any_hit"], height=bar_h, color=GREY, zorder=2)
        left = 0.0
        for key, col in (("dispatch", ORANGE), ("scoring", ORANGE_DEEP), ("host", ORANGE_LIGHT)):
            w = t[key]
            ax2.barh(y - bar_h / 2 - 0.02, w, left=left, height=bar_h, color=col, zorder=2)
            left += w
        ax2.text(t["any_hit"] + 60, y + bar_h / 2 + 0.02, f"{t['any_hit']:.0f}", va="center",
                 fontsize=6.8, color=DARK)
        ax2.text(t["surface"] + 60, y - bar_h / 2 - 0.02,
                 f"{t['surface']:.0f}  (scoring {t['scoring_share']:.1f} %)", va="center",
                 fontsize=6.8, color=DARK)
    ax2.set_yticks([])
    ax2.set_ylim(-0.6, len(ORDER) - 0.1)
    ax2.set_xlim(0, 4900)
    ax2.set_xticks([0, 1000, 2000, 3000, 4000])
    ax2.set_xlabel("microseconds per frame (seed 1337)")
    ax2.set_title("Time: plain any-hit against the surface arm", fontsize=8.5, color=DARK, loc="left")
    for side in ("top", "right", "left"):
        ax2.spines[side].set_visible(False)

    handles = [
        Patch(color=GREY, label="plain any-hit (baseline)"),
        Patch(color=ORANGE, label="surface arm: shadow dispatch"),
        Patch(color=ORANGE_DEEP, label="scoring pass (GPU, in the frame)"),
        Patch(color=ORANGE_LIGHT, label="host step"),
        Line2D([0], [0], color=ORANGE, lw=2.2, marker="o", mfc=ORANGE, mec=DARK, ms=5,
               label="median, line to 95 % upper end"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False, fontsize=7,
               bbox_to_anchor=(0.5, -0.02), handlelength=1.6, columnspacing=1.2)
    fig.subplots_adjust(bottom=0.27)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
