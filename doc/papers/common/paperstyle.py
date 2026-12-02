"""Shared drawing style of the papers in doc/papers: the palette and small helpers (boxes, arrows, a camera mark).
Used by each paper's scripts/make_figures.py. The overview figure of a paper has three panels: the problem, the idea,
what it gave with its limits (owner, 2026-12-02)."""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, FancyArrowPatch

ORANGE, LIGHT, RUST, SLATE, GREY, DARK = "#E8701A", "#F4A261", "#9A3412", "#475569", "#94A3B8", "#1F2937"
PALE, PEACH, GREEN, RED, LINE = "#F1F5F9", "#FFF4EA", "#15803D", "#DC2626", "#E2E8F0"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def clean(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GREY)
    ax.tick_params(colors=SLATE)


def box(ax, x, y, w, h, text, fc=PALE, ec=GREY, fs=8, bold=False, tc=DARK, lw=1.2):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=lw))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc,
            fontweight="bold" if bold else "normal", linespacing=1.25)


def arrow(ax, a, b, c=SLATE, lw=1.4, rad=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, color=c, lw=lw, linestyle=ls,
                                 connectionstyle="arc3,rad=%g" % rad))


def camera(ax, x, y, ang, c=DARK, s=0.22):
    a = np.radians(ang)
    d = np.array([np.cos(a), np.sin(a)]); n = np.array([-d[1], d[0]])
    p = np.array([x, y])
    ax.add_patch(Polygon([p + d * s, p - d * s * 0.6 + n * s * 0.55, p - d * s * 0.6 - n * s * 0.55], fc=c, ec="none", zorder=5))


def three_panels(figsize=(10.4, 4.5), titles=("The problem", "The idea", "What it gave"), subs=("", "", "")):
    """An empty overview canvas: x 0..20.8, y 0..9, three titled panels with centres at 3.4, 10.6, 17.55."""
    fig, ax = plt.subplots(figsize=figsize)
    ax.set_xlim(0, 20.8); ax.set_ylim(0, 9); ax.axis("off")
    for x in (6.9, 14.3):
        ax.plot([x, x], [0.3, 8.5], color=LINE, lw=1.5)
    for cx, t, s in zip((3.4, 10.6, 17.55), titles, subs):
        ax.text(cx, 8.45, t, ha="center", fontsize=13, fontweight="bold", color=DARK)
        ax.text(cx, 8.05, s, ha="center", va="top", fontsize=8.5, color=SLATE)
    return fig, ax


def result_panel(ax, headline, under, second, second_under, limits):
    """The right panel of an overview: headline number, a second box, and the red limits box (list of short lines)."""
    box(ax, 14.7, 5.75, 5.7, 1.6, "", fc=PEACH, ec=LIGHT)
    ax.text(17.55, 6.78, headline, ha="center", fontsize=15, fontweight="bold", color=RUST)
    ax.text(17.55, 6.12, under, ha="center", fontsize=8, color=DARK)
    box(ax, 14.7, 3.85, 5.7, 1.5, "", fc=PALE, ec="#CBD5E1")
    ax.text(17.55, 4.85, second, ha="center", fontsize=8.6, fontweight="bold", color=DARK)
    ax.text(17.55, 4.25, second_under, ha="center", fontsize=8, color=DARK)
    box(ax, 14.7, 0.25, 5.7, 3.2, "", fc="white", ec=RED, lw=1.3)
    ax.text(14.95, 3.05, "Limits, stated first", fontsize=9.5, fontweight="bold", color=RED)
    ax.text(14.95, 1.45, "\n".join(limits), fontsize=7.2, color=DARK, va="center", linespacing=1.35)


# ---- text that fits its box (owner, 2026-12-02: "text overflow its bound issue") ----------------------------------
# Every overview figure calls fit_all(fig) before saving: each text marked with a width limit is shrunk until it fits.
_FIT = []


def _fit(t, width_data):
    _FIT.append((t, width_data))
    return t


def fit_all(fig, min_fs=5.0):
    """Shrink every registered text until its drawn width fits the data width it was given."""
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    for t, wd in _FIT:
        ax = t.axes
        while True:
            bb = t.get_window_extent(renderer=r)
            p0 = ax.transData.transform((0, 0)); p1 = ax.transData.transform((wd, 0))
            if bb.width <= abs(p1[0] - p0[0]) * 0.94 or t.get_fontsize() <= min_fs:
                break
            t.set_fontsize(t.get_fontsize() * 0.94)
    _FIT.clear()


def box(ax, x, y, w, h, text, fc=PALE, ec=GREY, fs=8, bold=False, tc=DARK, lw=1.2):  # noqa: F811 (replaces the one above)
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08", fc=fc, ec=ec, lw=lw))
    t = ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs, color=tc,
                fontweight="bold" if bold else "normal", linespacing=1.25)
    return _fit(t, w)


def three_panels(figsize=(10.4, 4.5), titles=("The problem", "The idea", "What it gave"), subs=("", "", "")):  # noqa: F811
    fig, ax = plt.subplots(figsize=figsize)
    ax.set_xlim(0, 20.8); ax.set_ylim(0, 9); ax.axis("off")
    for x in (6.9, 14.3):
        ax.plot([x, x], [0.3, 8.5], color=LINE, lw=1.5)
    for cx, t, s in zip((3.4, 10.6, 17.55), titles, subs):
        _fit(ax.text(cx, 8.45, t, ha="center", fontsize=13, fontweight="bold", color=DARK), 6.9)
        _fit(ax.text(cx, 8.05, s, ha="center", va="top", fontsize=8.5, color=SLATE), 6.9)
    _orig_savefig = fig.savefig

    def savefig(*a, **k):
        fit_all(fig)
        return _orig_savefig(*a, **k)
    fig.savefig = savefig
    return fig, ax


def result_panel(ax, headline, under, second, second_under, limits):  # noqa: F811
    box(ax, 14.7, 5.75, 5.7, 1.6, "", fc=PEACH, ec=LIGHT)
    _fit(ax.text(17.55, 6.78, headline, ha="center", fontsize=15, fontweight="bold", color=RUST), 5.7)
    _fit(ax.text(17.55, 6.12, under, ha="center", fontsize=8, color=DARK), 5.7)
    box(ax, 14.7, 3.85, 5.7, 1.5, "", fc=PALE, ec="#CBD5E1")
    _fit(ax.text(17.55, 4.85, second, ha="center", fontsize=8.6, fontweight="bold", color=DARK), 5.7)
    _fit(ax.text(17.55, 4.25, second_under, ha="center", fontsize=8, color=DARK), 5.7)
    box(ax, 14.7, 0.25, 5.7, 3.2, "", fc="white", ec=RED, lw=1.3)
    ax.text(14.95, 3.05, "Limits, stated first", fontsize=9.5, fontweight="bold", color=RED)
    _fit(ax.text(14.95, 1.45, "\n".join(limits), fontsize=7.2, color=DARK, va="center", linespacing=1.35), 5.45)
