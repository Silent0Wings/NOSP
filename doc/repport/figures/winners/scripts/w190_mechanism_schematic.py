"""Mechanism schematic for winner 190 (the curved field of winner 183, re-timed in Turbo).

Writes doc/repport/figures/winners/w190_mechanism_schematic.png (relative to this script).

The picture is a SCHEMATIC, NOT TO SCALE. It carries no measured number.
What it shows is the mechanism as the record describes it:
- the mesh is split into units, and a small learned field says which units are hidden from the
  camera view (winner 183 mechanism text, doc/repport/ideas_book/winners/183_curved_occlusion_statues.tex,
  Mechanism section; and winning_ideas/183_*/README.md, abstract);
- the draw skips the hidden units and draws the kept triangles (same winner 183 text);
- the field file is 1.9 MB for every mesh, with a per-unit table that grows with the mesh
  (winner 190 tex, Architecture section; source winning_ideas/190_curved_statues_turbo_confirm/README.md).
The statue outline and the unit split are drawn for illustration only. No record number is on the picture.
"""

import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "w190_mechanism_schematic.png")

ORANGE = "#E8701A"
GREY = "#94A3B8"
SKY = "#38BDF8"
DARK = "#1F2937"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8, "text.color": DARK})

CAM = (-3.2, 0.0)
N_UNITS = 28


def outline(theta):
    """Schematic statue silhouette: a rounded body with a bump, not a real mesh."""
    r = 1.0 + 0.16 * math.sin(3 * theta) + 0.08 * math.cos(5 * theta)
    return r * math.cos(theta) * 1.25, r * math.sin(theta)


def main():
    fig, ax = plt.subplots(figsize=(7.0, 3.9))

    # View cone from the camera, sky blue, drawn first.
    cone_len = 4.6
    half = math.radians(22)
    cone = [CAM,
            (CAM[0] + cone_len * math.cos(half), CAM[1] + cone_len * math.sin(half)),
            (CAM[0] + cone_len * math.cos(-half), CAM[1] + cone_len * math.sin(-half))]
    ax.add_patch(Polygon(cone, closed=True, facecolor=SKY, alpha=0.13, edgecolor=SKY, lw=1.0, ls="--"))

    # Body, filled light grey, then the units.
    body = [outline(2 * math.pi * k / 400) for k in range(400)]
    ax.add_patch(Polygon(body, closed=True, facecolor="#F3F4F6", edgecolor="none", zorder=1))

    for u in range(N_UNITS):
        t0 = 2 * math.pi * u / N_UNITS
        t1 = 2 * math.pi * (u + 1) / N_UNITS
        pts = [outline(t0 + (t1 - t0) * k / 8) for k in range(9)]
        mid = (t0 + t1) / 2
        mx, my = outline(mid)
        # Outward normal (approximate, from the outline's radial direction).
        nx, ny = math.cos(mid), math.sin(mid)
        # Visible from the camera when the normal points towards it.
        to_cam = (CAM[0] - mx, CAM[1] - my)
        visible = nx * to_cam[0] + ny * to_cam[1] > 0
        if visible:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=ORANGE, lw=6.5,
                    solid_capstyle="butt", zorder=3)
        else:
            ax.plot([p[0] for p in pts], [p[1] for p in pts], color=GREY, lw=6.5,
                    solid_capstyle="butt", zorder=2)

    ax.plot([p[0] for p in body], [p[1] for p in body], color=DARK, lw=0.6, zorder=4)

    # Camera.
    ax.plot(CAM[0], CAM[1], marker="s", ms=9, color=DARK, zorder=5)
    ax.text(CAM[0], CAM[1] - 0.42, "camera", ha="center", va="top", fontsize=7.5)

    ax.text(CAM[0] + 0.55, 1.62, "view cone", color="#0369A1", fontsize=7.5, ha="left")

    # Annotations on the right of the statue.
    ax.annotate("kept: the field says visible,\nthe triangles are drawn",
                xy=(1.45, 0.95), xytext=(2.25, 1.55), fontsize=7.4, ha="left", va="center",
                arrowprops=dict(arrowstyle="-", color=DARK, lw=0.6))
    ax.annotate("skipped: the field says hidden\nfrom this view (grey, not drawn)",
                xy=(1.45, -0.55), xytext=(2.25, -1.45), fontsize=7.4, ha="left", va="center",
                arrowprops=dict(arrowstyle="-", color=DARK, lw=0.6))

    # Legend.
    handles = [
        Line2D([0], [0], color=ORANGE, lw=5, label="kept unit (drawn)"),
        Line2D([0], [0], color=GREY, lw=5, label="hidden unit (skipped by the draw)"),
        Line2D([0], [0], color=SKY, lw=6, alpha=0.35, label="camera view cone"),
    ]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=3,
              frameon=False, fontsize=7.2, handlelength=2.0)

    ax.text(-4.6, -2.0,
            "Schematic, not to scale. The statue and the split into units are drawn for illustration.\n"
            "No measured number is shown. Winner 183 field: one 1.9 MB file, a per-unit table at run time.",
            fontsize=6.6, color="#4B5563", ha="left", va="top")

    ax.set_aspect("equal")
    ax.set_xlim(-4.8, 4.6)
    ax.set_ylim(-2.2, 2.4)
    ax.axis("off")
    ax.set_title("Idea 190: the curved field decides which units the draw skips",
                 fontsize=8.5, loc="left", color=DARK)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    fig.savefig(OUT, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", os.path.normpath(OUT))


if __name__ == "__main__":
    main()
