"""Mechanism schematic for winner 238: what the 28 dB floor changes along one pixel ray.

Left: the same view cone and cell grid idea as winner 232, drawn as a top-down schematic.
Cells whose box lies outside the view cone are skipped (grey, hatched). Cells the cone touches
are kept (orange). One pixel ray runs through the kept cells, with its splats marked on it.
Right: the remaining transmittance along that ray, splat by splat. Two stop levels are drawn:
the stop level the 28 dB floor allows (looser, the pixel stops earlier) and the one the 30 dB
floor allows (tighter). The shaded splats are blended at 30 dB and skipped at 28 dB.

This is a SCHEMATIC, not to scale. No measured number is drawn here. The numbers that belong
to this idea are in the result plot (w238_result_floors.png), copied from:
  playground/_output/238_splat_view_stop_floor_28/full/reports/summary.md
  winning_ideas/238_splat_view_stop_floor_28/GRADUATION.md (floors 28 dB and 30 dB, gate 1.015)
The stop levels and splat alphas below are illustrative values chosen for the drawing only.
The reading that a stop level is a transmittance threshold follows the record's text
(winner 232 stops each pixel once it is almost opaque; the stop level is the constant or
per-view value of that rule). It is an interpretation, flagged in the report.

Writes doc/repport/figures/winners/w238_mechanism_floor.png (300 dpi, white background).
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch, Polygon, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[5]
OUT = ROOT / "doc" / "repport" / "figures" / "winners" / "w238_mechanism_floor.png"

DARK, ORANGE, SLATE, GREY = "#1F2937", "#E8701A", "#475569", "#94A3B8"
SKY, LIGHT_ORANGE, PALE, RUST = "#38BDF8", "#FFF4EA", "#F1F5F9", "#9A3412"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

# ---------------------------------------------------------------- geometry (left panel)
CAM = np.array([5.0, -0.9])          # camera
TIP_L, TIP_R = np.array([1.1, 7.6]), np.array([8.9, 7.6])   # view cone edges
PIX = np.array([5.55, 6.9])          # the one pixel ray goes from the camera through here


def inside_cone(p):
    """True when point p lies inside the view cone (triangle CAM, TIP_L, TIP_R)."""
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    s1 = side(CAM, TIP_L, p)
    s2 = side(TIP_L, TIP_R, p)
    s3 = side(TIP_R, CAM, p)
    neg = (s1 < 0) or (s2 < 0) or (s3 < 0)
    pos = (s1 > 0) or (s2 > 0) or (s3 > 0)
    return not (neg and pos)


def cell_touches_view(x0, y0, n=6):
    """Sample the cell box on an n by n grid; the cell is kept when any sample is in the view."""
    for u in np.linspace(0.02, 0.98, n):
        for v in np.linspace(0.02, 0.98, n):
            if inside_cone(np.array([x0 + u, y0 + v])):
                return True
    return False


# ---------------------------------------------------------------- transmittance (right panel)
ALPHA = [0.25] * 10                  # illustrative opacity of each splat along the ray
T_LEVEL_28 = 0.35                    # stop level the 28 dB floor allows (looser)
T_LEVEL_30 = 0.20                    # stop level the 30 dB floor allows (tighter)


def first_stop(level):
    """Index of the first splat after which the transmittance is below the stop level."""
    t = 1.0
    for k, a in enumerate(ALPHA, start=1):
        t *= (1.0 - a)
        if t < level:
            return k
    return len(ALPHA)


K28, K30 = first_stop(T_LEVEL_28), first_stop(T_LEVEL_30)
trans = [1.0]
for a in ALPHA:
    trans.append(trans[-1] * (1.0 - a))

# ---------------------------------------------------------------- figure
fig, (a, b) = plt.subplots(1, 2, figsize=(7.0, 3.5), gridspec_kw={"width_ratios": [1.0, 1.15], "wspace": 0.22})

# (a) top-down: view cone, cells, the pixel ray
a.add_patch(Polygon([CAM, TIP_L, TIP_R], closed=True, fc=SKY, alpha=0.16, ec=SKY, lw=0.9, zorder=1))
rng = np.random.default_rng(7)
for i in range(10):
    for j in range(6):
        x0, y0 = float(i), float(j)
        if cell_touches_view(x0, y0):
            a.add_patch(Rectangle((x0, y0), 1, 1, fc=LIGHT_ORANGE, ec=ORANGE, lw=0.6, zorder=2))
            for _ in range(3):
                px, py = x0 + rng.uniform(0.15, 0.85), y0 + rng.uniform(0.15, 0.85)
                a.plot(px, py, "o", ms=1.6, color=ORANGE, alpha=0.55, zorder=3)
        else:
            a.add_patch(Rectangle((x0, y0), 1, 1, fc=PALE, ec="#CBD5E1", lw=0.5, hatch="///", zorder=2))
a.add_patch(Polygon([CAM, TIP_L, TIP_R], closed=True, fill=False, ec=SKY, lw=1.0, zorder=4))

# the pixel ray and its splats
a.plot([CAM[0], PIX[0]], [CAM[1], PIX[1]], color=DARK, lw=1.0, ls=(0, (3, 2)), zorder=5)
ray_s = np.linspace(0.13, 0.97, 10)
ray_pts = [CAM + s * (PIX - CAM) for s in ray_s]
for p in ray_pts:
    a.plot(p[0], p[1], "o", ms=3.4, color=ORANGE, mec="white", mew=0.5, zorder=6)
a.plot(CAM[0], CAM[1], marker="^", ms=7, color=DARK, zorder=7)
a.text(CAM[0] + 0.4, CAM[1] - 0.05, "camera", fontsize=6.6, color=DARK, va="center")
a.text(5.0, 7.8, "view cone", fontsize=6.6, color=SKY, ha="center", va="bottom")
a.text(-0.2, -1.45, "grey: skipped, outside the view", fontsize=6.4, color=SLATE, ha="left", va="center")
a.text(PIX[0] + 0.25, PIX[1] + 0.2, "pixel ray", fontsize=6.6, color=DARK)
a.set_xlim(-0.3, 10.3)
a.set_ylim(-2.3, 8.2)
a.set_aspect("equal")
a.axis("off")
a.set_title("(a) view cone and cells, one pixel ray", fontsize=8, loc="left", color=DARK)
a.text(-0.2, -2.1, "schematic, not to scale", fontsize=6.2, color=SLATE, ha="left", va="bottom", style="italic")

# (b) transmittance along the ray, two stop levels
depth = np.arange(len(trans))
b.step(depth, trans, where="post", color=DARK, lw=1.1, zorder=3)
b.plot(depth, trans, "o", ms=3.2, color=ORANGE, mec="white", mew=0.4, zorder=4)
b.axhline(T_LEVEL_28, color=ORANGE, lw=1.0, ls=(0, (4, 2)), zorder=2)
b.axhline(T_LEVEL_30, color=SLATE, lw=1.0, ls=(0, (4, 2)), zorder=2)
b.axvspan(K28, K30, color="#F4A261", alpha=0.28, lw=0, zorder=1)
b.axvline(K28, color=ORANGE, lw=0.9, zorder=2)
b.axvline(K30, color=SLATE, lw=0.9, zorder=2)
b.text(len(trans) - 1.0, T_LEVEL_28 + 0.015, "stop level allowed by\nthe 28 dB floor", fontsize=6.3,
       color=ORANGE, ha="right", va="bottom", linespacing=1.1)
b.text(len(trans) - 1.0, T_LEVEL_30 + 0.015, "stop level allowed by\nthe 30 dB floor", fontsize=6.3,
       color=SLATE, ha="right", va="bottom", linespacing=1.1)
b.text((K28 + K30) / 2 + 0.3, 0.93, "blended at 30 dB,\nskipped at 28 dB", fontsize=6.3, color=RUST,
       ha="center", va="top", bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.2), zorder=6)
b.set_xlim(-0.4, len(trans) - 0.6)
b.set_ylim(-0.02, 1.05)
b.set_xticks([0, K28, K30, len(trans) - 1], ["0", "", "", "last"])
b.set_yticks([0, 0.5, 1.0])
b.set_xlabel("depth along the pixel ray, near to far (schematic)", fontsize=7.0)
b.set_ylabel("remaining transmittance (schematic)", fontsize=7.0)
for s in ("top", "right"):
    b.spines[s].set_visible(False)
for s in ("left", "bottom"):
    b.spines[s].set_color(GREY)
b.tick_params(colors=SLATE, labelsize=6.6)
b.set_title("(b) what the floor changes on this ray", fontsize=8, loc="left", color=DARK)
b.text(len(trans) - 0.7, 1.03, "schematic, not to scale", fontsize=6.2, color=SLATE,
       ha="right", va="bottom", style="italic", clip_on=False)

handles = [
    Patch(fc=LIGHT_ORANGE, ec=ORANGE, label="kept: box touches the view"),
    Patch(fc=PALE, ec="#CBD5E1", hatch="///", label="skipped: exact box test"),
    Patch(fc=SKY, alpha=0.3, ec=SKY, label="view cone"),
    Line2D([], [], color=ORANGE, marker="o", ls="none", ms=3.4, label="splat on the ray"),
]
fig.subplots_adjust(bottom=0.25)
fig.legend(handles=handles, loc="lower center", ncol=4, frameon=False, fontsize=6.4,
           bbox_to_anchor=(0.5, 0.0), handlelength=1.4, columnspacing=1.2)
fig.text(0.5, 1.0, "A lower floor allows a looser stop: the pixel stops earlier and fewer splats are blended.",
         ha="center", va="top", fontsize=6.6, color=DARK)

OUT.parent.mkdir(parents=True, exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT, "stop 28 after splat", K28, "stop 30 after splat", K30)
