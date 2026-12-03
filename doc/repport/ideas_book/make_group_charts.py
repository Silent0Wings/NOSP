"""One chart per topic group: each winner's main result as a range bar (owner, 2026-12-03).

Numbers are the checked "Main result" lines (insert_headlines.py, plain/<id>.tex; decisions 460 to 464). Each bar is
the gain against that winner's own baseline, named beside it; timed gains in orange, counted gains in grey.
Run: <venv python> make_group_charts.py   -> figures/groups/group_<k>.png
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "papers", "common")))
from paperstyle import plt, clean, ORANGE, SLATE, DARK, LINE  # noqa: E402

OUT = os.path.join(HERE, "figures", "groups")
os.makedirs(OUT, exist_ok=True)
T, C = "timed", "counted"
GROUPS = {
    1: [("09", 6, 7, C, "the simple split rule"), ("59", 6, 7, C, "the simple split rule (repeat of 09)"),
        ("14", 5.7, 5.7, C, "tinybvh alone (an upper bound)"), ("47", 1.6, 1.8, C, "the simple split rule"),
        ("61", 1.8, 1.9, C, "the simple split rule (repeat of 47)"), ("56", 0.2, 0.5, C, "the default SAH tree"),
        ("62", 0.2, 0.5, C, "the default SAH tree (repeat of 56)"), ("75", 0.2, 7.2, C, "the plain bvh-index tree"),
        ("81", 0, 11.5, T, "the same library's single tree"),
        ("191", 0, 11.5, T, "the same library's tree (repeat of 81)"),
        ("157", 0.9, 0.9, C, "AA-SAH")],
    2: [("125", 13, 25, T, "the whole-mesh draw"), ("145", 16, 29, T, "the whole-mesh draw"),
        ("147", 18, 33, T, "the whole-mesh draw"), ("149", 36.5, 51.8, T, "the whole-mesh draw"),
        ("160", 15.4, 44.5, T, "the whole-mesh draw"), ("165", 40, 52, T, "the whole-mesh draw"),
        ("180", 39.9, 52.0, T, "the whole-mesh draw")],
    3: [("146", 49, 55, T, "an untuned check of every part"), ("162", 33, 46, T, "a tuned check"),
        ("164", 42, 44, T, "rebuilding the light lists")],
    4: [("168", 17.6, 17.6, T, "per-object frustum culling"), ("169", 27, 29, T, "drawing every part (shadows)"),
        ("171", 31, 33, T, "per-object frustum culling"), ("174", 10, 24, T, "per-object frustum culling"),
        ("175", 30, 30, T, "the plain pipeline (lit frame)")],
    5: [("209", 81, 87, T, "draw-everything"), ("211", 65, 65, T, "winner 209 (average frame)"),
        ("212", 61, 67, T, "live frustum culling (average frame)"), ("213", 50, 59, T, "live frustum culling, mixed scenes")],
    6: [("183", 17, 24, T, "the whole-mesh draw"), ("190", 14, 22, T, "the whole-mesh draw (repeat of 183)"),
        ("205", 60, 60, T, "the usual engine rule (updates)"), ("222", 0, 0, T, "winner 183 (same speed, small file)"),
        ("223", 3, 13, T, "the plain shadow pass")],
    7: [("220", 25, 32, T, "blending every splat"), ("231", 2, 3, T, "the best fixed setting"),
        ("232", 4, 7, T, "the best fixed setting"), ("238", 4, 7, T, "the best fixed setting (28 dB)")],
}


def chart(k, rows):
    fig, ax = plt.subplots(figsize=(6.8, 0.36 * len(rows) + 0.9))
    for y, (pid, lo, hi, kind, base) in enumerate(reversed(rows)):
        col = ORANGE if kind == T else SLATE
        ax.barh(y, max(hi - lo, 0.0), left=lo, height=0.5, color=col, zorder=2)
        if hi - lo < 0.6:
            ax.plot([lo], [y], "o", color=col, ms=5, zorder=3)
        txt = f"{lo:g} %" if lo == hi else f"{lo:g} to {hi:g} %"
        ax.text(hi + 1.0, y, txt, va="center", fontsize=7, color=DARK)
    ax.set_yticks(range(len(rows)), [f"{p}  vs {b}" for p, _, _, _, b in reversed(rows)], fontsize=7)
    top = max(h for _, _, h, _, _ in rows)
    ax.set_xlim(0, top * 1.25 + 3)
    ax.set_xlabel("% better than its own baseline (faster, or cheaper when counted)", fontsize=7.5)
    ax.xaxis.grid(True, color=LINE)
    ax.set_axisbelow(True)
    from matplotlib.patches import Patch
    kinds = {r[3] for r in rows}
    hand = [Patch(color=ORANGE, label="timed")] if T in kinds else []
    hand += [Patch(color=SLATE, label="counted, not timed")] if C in kinds else []
    ax.legend(handles=hand, fontsize=6.8, frameon=False, loc="lower right")
    clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, f"group_{k}.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    for k, rows in GROUPS.items():
        chart(k, rows)
    print("written", sorted(os.listdir(OUT)))
