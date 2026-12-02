"""Mechanism picture for winner 175: the sun shadow pass and the camera pass
in one frame, and what each pass skips.

Schematic, not to scale. No measured numbers are drawn. The scene layout
(objects A to E, which pass keeps which) is invented for the picture to show
the rule; it is not a recorded scene. The rule itself comes from the record:
- playground/_output/175_scene_combined/full/06_summary/gate_summary.md,
  section "Tool checks": the sun map and the camera list are independent
  (INDEPENDENCE_CHECK: offscreen_casters_drawn 1356, i.e. casters outside the
  camera view are still drawn into the sun map).
- winning_ideas/175_scene_combined/README.md (the two passes: each object draws
  only the casters its sun row lists; the camera pass draws the parts its cache
  or table keeps and samples the shadow map).
Output: doc/repport/figures/winners/w175_mechanism_passes.png
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Polygon, Rectangle, Circle  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "w175_mechanism_passes.png"

ORANGE = "#E8701A"
GREY = "#94A3B8"
GREY_DARK = "#475569"
SKY = "#38BDF8"
SUN = "#FACC15"
TEXT = "#1F2937"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "text.color": TEXT,
})

# Top-down view of the ground plane, schematic.
# name, centre x, centre y, width, height, kept by sun pass, kept by camera pass
OBJECTS = [
    ("A", 0.75, 6.4, 1.0, 0.9, True, False),
    ("B", 4.7, 4.6, 1.4, 0.9, True, True),
    ("C", 9.0, 5.6, 1.1, 1.0, True, False),
    ("D", 4.6, 2.4, 1.1, 0.8, False, True),
    ("E", 8.3, 1.8, 1.0, 0.8, False, False),
]
CAMERA = (5.0, 0.4)
HALF_ANGLE_TAN = np.tan(np.radians(30))
SUN_POS = (9.5, 9.0)
SHADOW_DIR = np.array([-1.0, -0.8])
SHADOW_LEN = 1.6


def hull(points):
    """Convex hull of a small point set (monotone chain)."""
    pts = sorted(set(map(tuple, points)))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def rect_corners(cx, cy, w, h):
    return [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2),
            (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]


def shadow_poly(cx, cy, w, h):
    off = SHADOW_DIR / np.linalg.norm(SHADOW_DIR) * SHADOW_LEN
    corners = rect_corners(cx, cy, w, h)
    moved = [(x + off[0], y + off[1]) for x, y in corners]
    return hull(corners + moved)


def camera_cone():
    cx, cy = CAMERA
    top = 8.4
    hw = (top - cy) * HALF_ANGLE_TAN
    return [(cx, cy), (cx - hw, top), (cx + hw, top)]


def _hits_cone(poly):
    """True when the polygon overlaps the camera cone (sampled, exact enough for a drawing)."""
    from matplotlib.path import Path as MPath
    cone = MPath(camera_cone())
    poly = MPath(poly)
    xs = [p[0] for p in poly.vertices]
    ys = [p[1] for p in poly.vertices]
    for x in np.linspace(min(xs), max(xs), 40):
        for y in np.linspace(min(ys), max(ys), 40):
            if poly.contains_point((x, y)) and cone.contains_point((x, y)):
                return True
    return False


# The rule, computed: the camera pass keeps an object that overlaps the view cone; the sun pass keeps
# an object whose shadow (the box swept along the sun direction) overlaps the view cone.
OBJECTS = [(n, cx, cy, w, h, _hits_cone(shadow_poly(cx, cy, w, h)) or _hits_cone(rect_corners(cx, cy, w, h)),
            _hits_cone(rect_corners(cx, cy, w, h)))
           for n, cx, cy, w, h, _a, _b in OBJECTS]
SUN_KEPT = [o[0] for o in OBJECTS if o[5]]
CAM_KEPT = [o[0] for o in OBJECTS if o[6]]
print("sun keeps", SUN_KEPT, "camera keeps", CAM_KEPT)


def draw_panel(ax, mode):
    ax.set_xlim(0, 10)
    ax.set_ylim(-0.3, 9.8)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((0, -0.3), 10, 10.1, fc="#F8FAFC", ec=GREY, lw=0.6, zorder=0))

    if mode == "sun":
        ax.add_patch(Circle(SUN_POS, 0.32, fc=SUN, ec="#CA8A04", lw=0.6, zorder=5))
        ax.text(SUN_POS[0] + 0.1, SUN_POS[1] + 0.5, "sun", ha="center", fontsize=7, zorder=5)
        for t in (0.25, 0.5, 0.75):
            end = (SUN_POS[0] - 4.5 * t, SUN_POS[1] - 3.6 * t)
            ax.plot([SUN_POS[0], end[0]], [SUN_POS[1], end[1]], color="#CA8A04", lw=0.6,
                    ls=(0, (3, 2)), alpha=0.5, zorder=1)
        for name, cx, cy, w, h, sun_keep, _ in OBJECTS:
            if sun_keep:
                ax.add_patch(Polygon(shadow_poly(cx, cy, w, h), closed=True,
                                     fc=GREY_DARK, ec="none", alpha=0.25, zorder=2))
        for name, cx, cy, w, h, sun_keep, _ in OBJECTS:
            if sun_keep:
                ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc=ORANGE,
                                       ec="#9A4A0C", lw=0.8, zorder=4))
                ax.text(cx, cy, name, ha="center", va="center", color="white",
                        fontsize=8, fontweight="bold", zorder=6)
            else:
                ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="#E5E7EB",
                                       ec=GREY_DARK, lw=0.7, ls="--", zorder=3))
                ax.text(cx, cy, name, ha="center", va="center", color=GREY_DARK,
                        fontsize=8, zorder=6)
        ax.text(0.2, -0.1, "skipped: its shadow cannot reach the view (grey, dashed)", fontsize=6.5,
                color=GREY_DARK, va="top")
    else:
        cone = Polygon(camera_cone(), closed=True, fc=SKY, ec=SKY, alpha=0.18, lw=0.8, zorder=1)
        ax.add_patch(cone)
        ax.plot([p[0] for p in camera_cone() + [camera_cone()[0]]],
                [p[1] for p in camera_cone() + [camera_cone()[0]]],
                color=SKY, lw=0.8, zorder=1)
        clip = Polygon(camera_cone(), closed=True, transform=ax.transData)
        for name, cx, cy, w, h, sun_keep, _ in OBJECTS:
            if sun_keep:
                s = Polygon(shadow_poly(cx, cy, w, h), closed=True, fc=GREY_DARK,
                            ec="none", alpha=0.35, zorder=2)
                ax.add_patch(s)
                s.set_clip_path(clip)
        for name, cx, cy, w, h, _, cam_keep in OBJECTS:
            if cam_keep:
                ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc=ORANGE,
                                       ec="#9A4A0C", lw=0.8, zorder=4))
                ax.text(cx, cy, name, ha="center", va="center", color="white",
                        fontsize=8, fontweight="bold", zorder=6)
            else:
                ax.add_patch(Rectangle((cx - w / 2, cy - h / 2), w, h, fc="#E5E7EB",
                                       ec=GREY_DARK, lw=0.7, ls="--", zorder=3))
                ax.text(cx, cy, name, ha="center", va="center", color=GREY_DARK,
                        fontsize=8, zorder=6)
        # camera icon
        ax.add_patch(Rectangle((CAMERA[0] - 0.3, CAMERA[1] - 0.25), 0.6, 0.4, fc=TEXT,
                               ec=TEXT, zorder=5))
        ax.text(CAMERA[0] + 0.45, CAMERA[1] + 0.05, "camera", fontsize=7, va="center", zorder=5)
        ax.text(0.2, -0.1, "skipped: outside the view and not kept (grey, dashed)", fontsize=6.5,
                color=GREY_DARK, va="top")


fig, axes = plt.subplots(1, 2, figsize=(7.0, 4.0))
draw_panel(axes[0], "sun")
draw_panel(axes[1], "camera")

axes[0].set_title("Pass 1: sun shadow pass\nkeeps %s; skips %s" % (", ".join(SUN_KEPT), ", ".join(o[0] for o in OBJECTS if o[0] not in SUN_KEPT)),
                  loc="left", fontsize=8.5, fontweight="bold")
axes[1].set_title("Pass 2: camera pass (samples the sun map)\nkeeps %s; skips %s" % (", ".join(CAM_KEPT), ", ".join(o[0] for o in OBJECTS if o[0] not in CAM_KEPT)),
                  loc="left", fontsize=8.5, fontweight="bold")

# Legend below both panels.
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

handles = [
    Patch(fc=ORANGE, ec="#9A4A0C", label="kept by this pass"),
    Patch(fc="#E5E7EB", ec=GREY_DARK, ls="--", label="skipped by this pass"),
    Patch(fc=GREY_DARK, alpha=0.35, label="shadow from the sun map"),
    Patch(fc=SKY, alpha=0.3, ec=SKY, label="camera view cone"),
]
fig.legend(handles=handles, loc="lower center", ncol=4, fontsize=6.8, frameon=False,
           bbox_to_anchor=(0.5, -0.01))

fig.text(0.5, -0.06, "Schematic, not to scale. Top-down view of the ground plane.",
         fontsize=6.5, color=GREY_DARK, ha="center", va="top")

fig.tight_layout(rect=(0, 0.07, 1, 0.97))
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print(f"wrote {OUT}")
