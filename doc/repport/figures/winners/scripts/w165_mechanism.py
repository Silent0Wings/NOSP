"""Mechanism picture for winner 165 (configurable onion cache). SCHEMATIC, NOT TO SCALE; no measured number is drawn.

What it shows: the sphere of view directions, drawn flat (yaw, pitch). Four stored anchors (dots) each have a zone
(shaded). A view inside any zone reuses that anchor's stored answer (green hit). A view outside every zone runs the
network (red miss). The zone size is the tuned 4-degree zone of the record, drawn here as a plain radius.
Behaviour as in doc/repport/ideas_book/winners/165_configurable_onion_cache.tex (Mechanism, Visual).
Source for the anchor count and zone: winning_ideas/165_configurable_onion_cache/GRADUATION.md (Evidence line).
Writes: doc/repport/figures/winners/w165_mechanism.png
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Rectangle

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, "..", "w165_mechanism.png"))
ORANGE, GREEN, RED, GREY, DARK, SLATE, SKY = "#E8701A", "#15803D", "#DC2626", "#94A3B8", "#1F2937", "#475569", "#38BDF8"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})

fig, ax = plt.subplots(figsize=(7.0, 3.5))
ax.set_aspect("equal")
ax.set_xlim(-0.8, 10.8)
ax.set_ylim(-2.6, 10.6)
ax.set_xticks([])
ax.set_yticks([])
for s in ax.spines.values():
    s.set_color(GREY)
ax.add_patch(Rectangle((0, 0), 10, 10, fill=False, ec=GREY, lw=0.7))
ax.plot([5, 5], [0, 10], color=GREY, lw=0.6, ls="--")
ax.plot([0, 10], [5, 5], color=GREY, lw=0.6, ls="--")

anchors = [(2.5, 7.5), (7.5, 7.5), (2.5, 2.5), (7.5, 2.5)]
for (x, y) in anchors:
    ax.add_patch(Circle((x, y), 1.6, fc="#F9C38F", ec=ORANGE, lw=1.0, alpha=0.85, zorder=2))
    ax.plot(x, y, "o", ms=4, color=DARK, zorder=6)

hits = [(3.4, 6.7), (6.5, 8.1), (2.1, 1.1), (8.3, 3.2), (6.9, 6.3)]
for x, y in hits:
    ax.plot(x, y, "o", ms=5, color=GREEN, zorder=7, mec="white", mew=0.5)
misses = [(5.0, 4.6), (0.4, 5.2)]
for x, y in misses:
    ax.plot(x, y, "X", ms=7, color=RED, zorder=7, mec="white", mew=0.5)

ax.set_title("Four stored anchors and their zones (yaw across, pitch up)", fontsize=7.5, loc="left", color=DARK)
ax.text(5.0, -0.35, "Schematic, not to scale.\nK = 4 anchors, each with a\n4-degree zone (plain radius).",
        ha="center", va="top", fontsize=6.6, color=DARK)
from matplotlib.lines import Line2D
legend_handles = [
    Line2D([], [], marker="o", ls="none", ms=5, color=GREEN, label="hit: a zone holds the view"),
    Line2D([], [], marker="X", ls="none", ms=6.5, color=RED, label="miss: the network runs"),
    Line2D([], [], marker="o", ls="none", ms=8, mfc="#F9C38F", mec=ORANGE, mew=0.8, label="stored zone"),
]
# legend below the frame, one row, with room for all three entries
ax.legend(handles=legend_handles, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=3,
          frameon=False, fontsize=6.6, handletextpad=0.5, columnspacing=2.2)
fig.tight_layout()
os.makedirs(os.path.dirname(OUT), exist_ok=True)
fig.savefig(OUT, dpi=300, facecolor="white", bbox_inches="tight")
print("wrote", OUT)
# self-check: every green hit lies inside some zone, every red miss lies outside all zones
for hx, hy in hits:
    assert any((hx - x) ** 2 + (hy - y) ** 2 < 1.6 ** 2 for x, y in anchors), (hx, hy)
for hx, hy in misses:
    assert all((hx - x) ** 2 + (hy - y) ** 2 > 1.6 ** 2 for x, y in anchors), (hx, hy)
