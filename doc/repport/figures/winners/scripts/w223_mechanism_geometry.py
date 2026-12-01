"""Mechanism picture for winner 223 (shadow rays, learned surface, small statues).

Schematic, not to scale. No measured number is drawn here.
The idea as stated in the record:
  - winning_ideas/223_shadow_rays_small_statues/README.md: "a learned surface, once per frame
    and per light, says which points cannot be in shadow; for those points the tree walk is
    skipped; the shadow rays run for the rest".
  - winning_ideas/223_shadow_rays_small_statues/GRADUATION.md: 3 moving point lights, the
    surface scored once per frame, wrongly shadowed lit points reported only.
The statue is drawn as simple shapes (a base, a body, a head, an arm); it is not the real mesh.
The floor sample points and the boundary are chosen by hand for the picture only.

Output: doc/repport/figures/winners/w223_mechanism_geometry.png
Run:    tools\\training\\.venv\\Scripts\\python.exe -B doc\\repport\\figures\\winners\\scripts\\w223_mechanism_geometry.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Patch, Polygon, Rectangle
from matplotlib.lines import Line2D

REPO = Path(__file__).resolve().parents[5]
OUT = REPO / "doc" / "repport" / "figures" / "winners" / "w223_mechanism_geometry.png"

ORANGE = "#E8701A"
ORANGE_PALE = "#FFF4EA"
GREY = "#94A3B8"
GREY_PALE = "#E2E8F0"
DARK = "#1F2937"
SLATE = "#475569"
GOLD = "#CA8A04"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

LIGHT = (0.0, 8.4)
# Statue bounding box (schematic): x 3.9 to 6.1, y 0 to 5.8.
BOX = (3.9, 6.1, 0.0, 5.8)


def blocked(p):
    """True if the segment light -> p passes through the statue box (sampled)."""
    x0, y0 = LIGHT
    x1, y1 = p
    x_lo, x_hi, y_lo, y_hi = BOX
    for i in range(401):
        t = i / 400
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        if x_lo <= x <= x_hi and y_lo <= y <= y_hi:
            return True
    return False


def draw_statue(ax):
    body = Polygon([(4.25, 0.7), (5.75, 0.7), (5.55, 3.6), (5.05, 4.1), (4.45, 3.6)],
                   closed=True, color=SLATE, zorder=4)
    ax.add_patch(Rectangle((3.9, 0.0), 2.2, 0.7, color=DARK, zorder=4))
    ax.add_patch(body)
    ax.add_patch(Circle((5.0, 4.85), 0.62, color=SLATE, zorder=4))
    ax.add_patch(Polygon([(5.5, 3.5), (6.1, 2.4), (6.45, 2.7), (5.8, 3.8)],
                         closed=True, color=SLATE, zorder=4))
    ax.text(6.3, -0.55, "statue (simple shapes)", ha="left", va="top", fontsize=7, color=DARK)


def main():
    fig, ax = plt.subplots(figsize=(7.0, 3.9))

    # Floor.
    ax.plot([-0.4, 12.4], [0, 0], color=DARK, lw=1.2, zorder=2)

    # Learned surface boundary on the floor, and the zone the surface cannot clear.
    zone_lo, zone_hi = 3.3, 11.3
    ax.add_patch(Rectangle((zone_lo, 0.0), zone_hi - zone_lo, 0.35, color=ORANGE_PALE, zorder=1))
    for x in (zone_lo, zone_hi):
        ax.plot([x, x], [0.0, 7.0], color=ORANGE, lw=1.3, ls=(0, (4, 3)), zorder=2)
    ax.text(zone_lo + 0.08, 7.05, "learned surface boundary", fontsize=7, color=ORANGE, va="bottom")

    # Light, drawn as a marker with a label.
    ax.plot([LIGHT[0]], [LIGHT[1]], marker="*", ms=14, color=GOLD, mec=DARK, mew=0.6, zorder=6)
    ax.text(LIGHT[0] + 0.35, LIGHT[1], "light", fontsize=7, color=DARK, va="center")

    draw_statue(ax)

    # Sample points on the floor. Rays are tested (tree walk) or skipped (surface says lit).
    xs = [0.6 + 0.8 * i for i in range(15)]
    xs = [x for x in xs if not (BOX[0] - 0.1 < x < BOX[1] + 0.1)]
    for x in xs:
        p = (x, 0.35)
        inside_zone = zone_lo <= x <= zone_hi
        if inside_zone or blocked(p):
            ax.plot([LIGHT[0], p[0]], [LIGHT[1], p[1]], color=ORANGE, lw=0.9, alpha=0.85, zorder=3)
            ax.plot([p[0]], [p[1]], marker="o", ms=3.8, color=ORANGE, mec=DARK, mew=0.4, zorder=5)
        else:
            ax.plot([LIGHT[0], p[0]], [LIGHT[1], p[1]], color=GREY, lw=0.8, ls=(0, (2, 2)),
                    alpha=0.9, zorder=2)
            ax.plot([p[0]], [p[1]], marker="o", ms=3.8, color=GREY, mec=DARK, mew=0.4, zorder=5)

    # Hidden floor behind the statue is greyed (shadow zone, shaded).
    ax.add_patch(Rectangle((3.9, 0.0), 2.2, 0.35, color=GREY_PALE, zorder=1))

    ax.text(-0.3, -0.55, "skipped: the learned surface says lit", fontsize=7,
            color=SLATE, ha="left", va="top")
    ax.text(12.3, 7.4, "tested: tree walk\nfor this point", fontsize=7, color=ORANGE,
            ha="right", va="center")
    ax.text(12.4, 9.2, "schematic, not to scale", ha="right", va="top", fontsize=7.5,
            color=DARK, style="italic")

    handles = [
        Line2D([0], [0], color=ORANGE, lw=1.2, label="ray tested: tree walk"),
        Line2D([0], [0], color=GREY, lw=1.0, ls=(0, (2, 2)), label="ray skipped: no tree walk"),
        Line2D([0], [0], color=ORANGE, lw=1.3, ls=(0, (4, 3)), label="learned surface boundary"),
        Patch(color=GREY_PALE, label="hidden floor under the statue"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.06), ncol=2,
              frameon=False, fontsize=7, handlelength=2.2, columnspacing=1.6)

    ax.set_xlim(-0.4, 12.4)
    ax.set_ylim(-1.0, 9.3)
    ax.set_aspect("equal")
    ax.axis("off")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
