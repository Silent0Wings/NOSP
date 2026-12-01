"""Mechanism picture for winner 209: copies of one mesh share cache entries by zone.

Schematic, not to scale. Top view of the camera (at the bottom) and copies of one mesh in front of it.
Each stored entry is a wedge around a stored view. The wedge is wider for farther copies, as the
distance-aware zone of the method says. A copy whose eye falls in a wedge uses that entry (a hit).
A copy with no entry yet is a miss: it is drawn whole while its answer is pending.
Copies outside the view cone are dropped by the frustum test.

No measured number is drawn. The distance bands named in the picture are the record's bands
(near under 4 units, middle 4 to 9.5, far over 9.5), from:
  playground/_output/209_many_copies_shared_cache_timed/full/09_summary/summary.md
    ("Holes by distance band") and playground/209_many_copies_shared_cache_timed/README.md
    (retrain range 1.6 to 16 units, distance-aware zone, 16 answers per frame).
The copy positions are invented for the drawing. They carry no measured value.

Writes doc/repport/figures/winners/w209_mechanism_cache_zones.png (300 dpi).
"""
import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Polygon, Wedge, Circle, Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w209_mechanism_cache_zones.png"))

ORANGE = "#E8701A"
FILL = "#FDE2C8"
FILL_DEEP = "#F9C38F"
GREY = "#94A3B8"
LGREY = "#CBD5E1"
RED = "#DC2626"
SKY = "#38BDF8"
DARK = "#1F2937"
SLATE = "#475569"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, ax = plt.subplots(figsize=(7.0, 4.2))
ax.set_aspect("equal")
ax.set_xlim(-8.2, 8.2)
ax.set_ylim(-3.4, 11.2)
ax.axis("off")

CAM = (0.0, 0.0)
HALF = 36.0  # half view angle in degrees (schematic)

# view cone (sky), drawn first
r_far = 11.0
ax.add_patch(Polygon([CAM,
                      (r_far * math.cos(math.radians(90 - HALF)), r_far * math.sin(math.radians(90 - HALF))),
                      (r_far * math.cos(math.radians(90 + HALF)), r_far * math.sin(math.radians(90 + HALF)))],
                     closed=True, fc=SKY, ec=SKY, alpha=0.10, lw=0.8, zorder=0))
for ang in (90 - HALF, 90 + HALF):
    a = math.radians(ang)
    ax.plot([0, r_far * math.cos(a)], [0, r_far * math.sin(a)], color=SKY, lw=0.8, alpha=0.6, zorder=1)

# distance bands (record bands, in schematic units)
for d, lab in ((4.0, "near | 4"), (9.5, "middle | 9.5")):
    ax.plot([-6.0, 6.0], [d, d], color=LGREY, lw=0.6, ls=(0, (2, 2)), zorder=1)
ax.text(-7.9, 2.0, "near\n(under 4)", fontsize=6.5, color=SLATE, va="center", ha="left")
ax.text(-7.9, 6.7, "middle\n(4 to 9.5)", fontsize=6.5, color=SLATE, va="center", ha="left")
ax.text(-7.9, 10.1, "far\n(over 9.5)", fontsize=6.5, color=SLATE, va="center", ha="left")

# stored entries: wedges around stored views, wider with distance
entries = [
    # centre angle (deg), distance, half-width of the wedge (deg), label
    (90.0, 2.6, 8.0),
    (74.0, 6.2, 9.0),
    (98.0, 6.4, 9.0),
    (80.0, 9.6, 11.0),
    (101.0, 9.8, 11.0),
]
COL_ENTRY = [ORANGE, ORANGE, "#9A3412", ORANGE, "#9A3412"]
for k, (ang, dist, half) in enumerate(entries):
    # wedge in polar coords around the camera, radius from the camera
    r_out = dist + 0.9
    r_in = dist - 0.9
    ax.add_patch(Wedge(CAM, r_out, ang - half, ang + half, width=r_out - r_in,
                       fc=FILL_DEEP if k % 2 == 0 else FILL, ec=COL_ENTRY[k], lw=1.0, alpha=0.85, zorder=2))

# copies of one mesh: (x, y, kind) kind: 'hit' (entry covers it), 'miss' (no entry), 'out' (outside cone)
def pol(ang, dist):
    a = math.radians(ang)
    return dist * math.cos(a), dist * math.sin(a)

copies = [
    (90.0, 2.4, "hit", 0),
    (89.0, 2.9, "hit", 0),
    (75.0, 6.0, "hit", 1),
    (73.0, 6.5, "hit", 1),
    (97.5, 6.3, "hit", 2),
    (81.0, 9.5, "hit", 3),
    (79.5, 10.0, "hit", 3),
    (100.5, 9.9, "hit", 4),
    (127.0, 7.0, "miss", None),
    (45.0, 3.0, "miss", None),
    (150.0, 9.0, "out", None),
    (20.0, 8.0, "out", None),
    (58.0, 6.2, "out", None),
]

for ang, dist, kind, eid in copies:
    x, y = pol(ang, dist)
    if kind == "out":
        ax.add_patch(Circle((x, y), 0.42, fc="#E2E8F0", ec=GREY, lw=0.6, zorder=3))
        ax.plot([x - 0.3, x + 0.3], [y + 0.3, y - 0.3], color=GREY, lw=0.6, zorder=4)
    elif kind == "hit":
        ax.add_patch(Circle((x, y), 0.42, fc=ORANGE, ec=DARK, lw=0.5, zorder=4))
    else:  # miss: drawn whole while its answer is pending
        ax.add_patch(Circle((x, y), 0.42, fc="white", ec=RED, lw=1.3, ls="--", zorder=4))

# camera, drawn last
ax.add_patch(Polygon([(-0.45, -0.5), (0.45, -0.5), (0.0, 0.25)], closed=True, fc=DARK, ec=DARK, zorder=5))
ax.text(0.0, -0.95, "camera", ha="center", va="top", fontsize=7.2, color=DARK)

ax.text(0.0, 10.95, "view cone", ha="center", va="bottom", fontsize=6.8, color="#0369A1")
ax.text(6.9, 9.2, "one wedge = one\nshared cache entry", ha="center", va="center", fontsize=6.6,
        color=DARK)
ax.text(-5.2, 0.4, "outside the cone:\ndropped by the test", ha="center", va="center", fontsize=6.4,
        color=SLATE)
ax.text(5.2, 2.7, "miss: drawn whole\nuntil its answer comes", ha="center", va="center",
        fontsize=6.4, color=RED)

handles = [
    Line2D([], [], marker="o", ls="none", ms=5.5, mfc=ORANGE, mec=DARK, label="copy in an entry (hit)"),
    Line2D([], [], marker="o", ls="none", ms=5.5, mfc="white", mec=RED, mew=1.3, label="copy with no entry (miss)"),
    Line2D([], [], marker="o", ls="none", ms=5.5, mfc="#E2E8F0", mec=GREY, label="copy outside the view cone"),
    Patch(fc=FILL_DEEP, ec=ORANGE, label="stored entry (wedge around a stored view)"),
]
ax.legend(handles=handles, fontsize=6.3, frameon=False, loc="upper center", ncol=2,
          bbox_to_anchor=(0.5, -0.01))

ax.text(8.1, -1.45, "schematic, not to scale", ha="right", va="bottom", fontsize=7, color=SLATE,
        style="italic")

fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
