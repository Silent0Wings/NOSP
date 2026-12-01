"""Real picture for winner 223: run pictures of the full run, first view (v0), on_range lights.

Nothing is re-rendered. Four existing PNGs are read with PIL and placed in one labelled panel:
  winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/armadillo/v0_on_range_any_hit.png
  winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/armadillo/v0_on_range_surface.png
  winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/thai_statue_1m/v0_on_range_any_hit.png
  winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/thai_statue_1m/v0_on_range_surface.png
The record that these pictures are the run pictures: winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/screenshots.json
and winning_ideas/223_shadow_rays_small_statues/GRADUATION.md ("Screenshots read ... shadows in place").
The gate numbers printed in the caption are from winning_ideas/_output/223_shadow_rays_small_statues/full/11_summary/summary.md
(largest median of surface / any-hit over 3 seeds: armadillo 0.9480, thai 0.9695).

Output: doc/repport/figures/winners/w223_real_shots.png
Run:    tools\\training\\.venv\\Scripts\\python.exe -B doc\\repport\\figures\\winners\\scripts\\w223_real_shots.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

REPO = Path(__file__).resolve().parents[5]
SHOTS = REPO / "winning_ideas" / "_output" / "223_shadow_rays_small_statues" / "full" / "09_shots"
OUT = REPO / "doc" / "repport" / "figures" / "winners" / "w223_real_shots.png"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})
DARK = "#1F2937"
ORANGE = "#E8701A"
GREY = "#94A3B8"

ROWS = [
    ("Armadillo (0.35 M triangles)", "armadillo"),
    ("Thai statue (1 M copy)", "thai_statue_1m"),
]
COLS = [
    ("plain any-hit shadow rays (baseline)", "v0_on_range_any_hit.png", GREY),
    ("surface arm (scored once per frame)", "v0_on_range_surface.png", ORANGE),
]


def main():
    fig, axes = plt.subplots(2, 2, figsize=(7.0, 4.9))
    for r, (row_title, folder) in enumerate(ROWS):
        for c, (col_title, fname, colour) in enumerate(COLS):
            path = SHOTS / folder / fname
            img = Image.open(path).convert("RGB")
            ax = axes[r][c]
            ax.imshow(img)
            ax.set_xticks([])
            ax.set_yticks([])
            for side in ax.spines.values():
                side.set_edgecolor(colour)
                side.set_linewidth(1.6)
            if r == 0:
                ax.set_title(col_title, fontsize=8, color=DARK, pad=4)
            if c == 0:
                ax.set_ylabel(row_title, fontsize=8, color=DARK, labelpad=6)
    fig.text(0.5, 0.005,
             "Run pictures, full run, view 0 of the on_range lights. Surface / any-hit median over 3 seeds: "
             "armadillo 0.948, Thai 0.970 (summary.md).",
             ha="center", va="bottom", fontsize=6.8, color=DARK)
    fig.subplots_adjust(left=0.1, right=0.995, top=0.93, bottom=0.07, wspace=0.04, hspace=0.05)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
