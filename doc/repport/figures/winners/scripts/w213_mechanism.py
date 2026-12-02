"""Mechanism schematic for winner 213 (batched shared cache, scenes of nine meshes).

Writes doc/repport/figures/winners/w213_mechanism.png (300 dpi).
SCHEMATIC, NOT TO SCALE. No measured number is drawn here.

What the picture shows is taken from the record:
  winning_ideas/213_batched_cache_mixed_scenes/README.md (the batch: each object looks up its mesh's
  table; the misses of a frame are collected and sent as one batched GPU call per mesh; the answers
  become cache entries used in the same frame).
  winning_ideas/213_batched_cache_mixed_scenes/GRADUATION.md (same description; mixed scenes of nine meshes).
  doc/repport/ideas_book/winners/213_batched_cache_mixed_scenes.tex (the mechanism text).
The layout and the shapes are an illustration, not the scene of any run.
"""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), "w213_mechanism.png")

ORANGE = "#E8701A"
LIGHT = "#FFF4EA"
RED = "#DC2626"
RED_LIGHT = "#FDE2E2"
GREY = "#94A3B8"
GREY_LIGHT = "#E2E8F0"
SKY = "#38BDF8"
SLATE = "#475569"
DARK = "#1F2937"
PANEL = "#F1F5F9"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})

fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.0, 3.6), gridspec_kw={"width_ratios": [1.25, 1.0]})

# ---------------------------------------------------------------- left: the scene, seen from above
ax.set_xlim(-0.8, 10.8)
ax.set_ylim(-3.9, 9.6)
ax.set_aspect("equal")
ax.axis("off")
ax.set_title("(a) one frame: which copies are hit, missed or skipped", fontsize=7.8, loc="left", color=DARK)

cam = (5.0, 0.0)
# view cone of the camera (sky)
ax.add_patch(Polygon([cam, (-0.2, 8.6), (10.2, 8.6)], closed=True, fc=SKY, ec=SKY, alpha=0.13,
                     lw=0.8, zorder=0))
ax.plot([cam[0], -0.2], [cam[1], 8.6], color=SKY, lw=0.7, alpha=0.7, zorder=1)
ax.plot([cam[0], 10.2], [cam[1], 8.6], color=SKY, lw=0.7, alpha=0.7, zorder=1)
ax.plot(*cam, marker="^", ms=7, color=DARK, zorder=6)
ax.text(cam[0] + 0.35, cam[1] - 0.45, "camera", fontsize=6.8, color=DARK, va="center")


def mesh_shape(kind, x, y, s, fc, ec, ls="-", lw=1.0, alpha=1.0, z=3):
    """Simple shape per mesh: A circle, B square, C triangle. (x, y) is the centre, s the size."""
    if kind == "A":
        p = Circle((x, y), s * 0.5, fc=fc, ec=ec, lw=lw, ls=ls, alpha=alpha, zorder=z)
    elif kind == "B":
        p = Rectangle((x - s * 0.5, y - s * 0.5), s, s, fc=fc, ec=ec, lw=lw, ls=ls, alpha=alpha, zorder=z)
    else:
        p = Polygon([(x, y + s * 0.6), (x - s * 0.55, y - s * 0.4), (x + s * 0.55, y - s * 0.4)],
                    closed=True, fc=fc, ec=ec, lw=lw, ls=ls, alpha=alpha, zorder=z)
    ax.add_patch(p)
    ax.text(x, y, kind, ha="center", va="center", fontsize=6.6, color=DARK, zorder=z + 1,
            fontweight="bold")


# copies: (mesh, x, y, state). state: hit (orange, drawn from its cache entry),
# miss (red, collected for the batch), skip (grey, outside the view, not drawn)
copies = [
    ("A", 3.6, 4.6, "hit"), ("B", 6.5, 4.2, "hit"), ("C", 5.0, 6.8, "hit"),
    ("A", 4.3, 3.2, "hit"), ("B", 6.1, 3.0, "miss"), ("C", 5.0, 1.7, "hit"),
    ("B", 3.1, 7.4, "miss"), ("A", 7.1, 6.9, "miss"), ("C", 7.2, 5.4, "miss"),
    ("A", -0.2, 5.8, "skip"), ("C", 10.0, 4.4, "skip"), ("B", 10.2, 6.8, "skip"),
]
for kind, x, y, state in copies:
    if state == "hit":
        mesh_shape(kind, x, y, 1.0, ORANGE, DARK, lw=0.8)
    elif state == "miss":
        mesh_shape(kind, x, y, 1.0, RED_LIGHT, RED, lw=1.4)
    else:
        mesh_shape(kind, x, y, 1.0, GREY_LIGHT, GREY, ls="--", lw=0.8, alpha=0.9)

ax.text(-0.6, 9.3, "schematic, not to scale", fontsize=6.8, color=SLATE, style="italic", ha="left")

# legend with visual keys, one row each below the scene
keys = [
    (ORANGE, DARK, "-", "hit: drawn from the mesh's cache entry"),
    (RED_LIGHT, RED, "-", "miss: collected for the batch"),
    (GREY_LIGHT, GREY, "--", "skipped: outside the view"),
]
ky = -1.4
kx = -0.5
for fc, ec, ls, label in keys:
    ax.add_patch(Rectangle((kx, ky - 0.3), 0.6, 0.6, fc=fc, ec=ec, lw=1.0, ls=ls, zorder=5))
    ax.text(kx + 0.85, ky, label, fontsize=6.4, color=DARK, va="center")
    ky -= 0.95
# shape key for the three meshes
ax.text(kx, ky, "meshes: A circle, B square, C triangle", fontsize=6.4, color=DARK, va="center")

# ---------------------------------------------------------------- right: the batch
bx.set_xlim(-0.2, 10.6)
bx.set_ylim(-0.5, 10.2)
bx.axis("off")
bx.set_title("(b) the misses of a frame, one batch per mesh", fontsize=7.8, loc="left", color=DARK)


def box(x, y, w, h, text, fc, ec, fs=6.8, bold=False):
    bx.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=fc, ec=ec, lw=1.0, zorder=2))
    bx.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=DARK,
            zorder=3, linespacing=1.25, fontweight="bold" if bold else "normal")


def arrow(x0, y0, x1, y1):
    bx.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=0.9, mutation_scale=8), zorder=1)


box(0.0, 3.9, 2.0, 2.4, "misses of\nthis frame\n(red in a)", RED_LIGHT, RED, fs=6.4)
rows = [("A", 7.4), ("B", 4.5), ("C", 1.6)]
for kind, y in rows:
    arrow(2.05, 5.1, 2.85, y + 0.8)
    box(2.9, y, 3.7, 1.6, f"one batched GPU call\nfor mesh {kind}", LIGHT, ORANGE, fs=5.6)
    arrow(6.65, y + 0.8, 7.15, y + 0.8)
    box(7.2, y, 3.3, 1.6, f"new entries in\nthe table of {kind}", PANEL, GREY, fs=5.6)

bx.text(5.0, 0.2, "the answers are used in the same frame", fontsize=6.6, color=SLATE, ha="center",
        style="italic")
bx.text(5.0, 9.9, "a frame with several meshes: at most one call per mesh",
        fontsize=6.6, color=SLATE, ha="center", style="italic")

fig.tight_layout(w_pad=1.2)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
plt.close(fig)
print("wrote", OUT)
