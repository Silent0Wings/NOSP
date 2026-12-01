"""Real-render panel for winner 190: whole-mesh draw against the field, two meshes not shown in the section.

Writes doc/repport/figures/winners/w190_real_renders.png (relative to this script).

Pictures read (read only, not re-rendered), from the record run of idea 190, seed 1337, view v0:
  winning_ideas/_output/190_curved_statues_turbo_confirm/full/pictures/happy_buddha_seed1337_timed_whole_v0.png
  winning_ideas/_output/190_curved_statues_turbo_confirm/full/pictures/happy_buddha_seed1337_timed_field_v0.png
  winning_ideas/_output/190_curved_statues_turbo_confirm/full/pictures/thai_statue_2m5_seed1337_timed_whole_v0.png
  winning_ideas/_output/190_curved_statues_turbo_confirm/full/pictures/thai_statue_2m5_seed1337_timed_field_v0.png
The armadillo pair is already in the section (fig:w190-2), so it is not repeated here.
Per-mesh timing numbers printed in the panel labels come from gate_summary.md (same folder, full run):
happy_buddha 21.8 % faster, thai_statue_2m5 16.8 % faster (Turbo).
Only the picture pixels and those two recorded numbers are used.
"""

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
PICS = os.path.join(REPO, "winning_ideas", "_output", "190_curved_statues_turbo_confirm", "full", "pictures")
OUT = os.path.join(HERE, "..", "w190_real_renders.png")

DARK = "#1F2937"
ORANGE = "#E8701A"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "text.color": DARK})

MESHES = [
    ("Happy Buddha (1.09 M triangles): 21.8 % faster", "happy_buddha"),
    ("Thai Statue, 2.5 M copy: 16.8 % faster", "thai_statue_2m5"),
]
ROWS = [("whole-mesh draw (baseline)", "timed_whole"), ("field (idea 190)", "timed_field")]


def load(mesh, kind):
    path = os.path.join(PICS, f"{mesh}_seed1337_{kind}_v0.png")
    return Image.open(path).convert("RGB")


def main():
    fig, axes = plt.subplots(2, 2, figsize=(7.0, 4.6))
    for c, (title, mesh) in enumerate(MESHES):
        for r, (row_label, kind) in enumerate(ROWS):
            ax = axes[r][c]
            ax.imshow(load(mesh, kind), interpolation="lanczos")
            ax.set_xticks([])
            ax.set_yticks([])
            for s in ax.spines.values():
                s.set_edgecolor(ORANGE if kind == "timed_field" else "#94A3B8")
                s.set_linewidth(1.2)
            if r == 0:
                ax.set_title(title, fontsize=7.8, color=DARK, pad=4)
            if c == 0:
                ax.set_ylabel(row_label, fontsize=7.8, color=DARK)
    fig.suptitle("Idea 190, one held-out view, seed 1337, Turbo (run pictures, not re-rendered)",
                 fontsize=8.5, color=DARK, x=0.02, ha="left", y=0.99)
    fig.text(0.02, 0.005,
             "Left: happy_buddha. Right: thai_statue_2m5. Pictures: the record's run pictures\n"
             "(winning_ideas/_output/190_.../full/pictures). Percentages: gate_summary.md.",
             fontsize=6.3, color="#4B5563", ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.06, 1, 0.95), h_pad=0.6, w_pad=0.3)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
