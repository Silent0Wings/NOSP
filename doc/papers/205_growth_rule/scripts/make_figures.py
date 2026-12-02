"""Figures of the paper "A growth rule for refitting a moving tree" (winner 205).

Numbers copied from the record (read only):
  winning_ideas/_output/205_growth_rule_five_percent/full/09_summary/gate_summary.md
      per test mesh: time ratio (own CI upper), SAH ratio; calibration table; reported tiers and arms;
      time by part per frame
  winning_ideas/205_growth_rule_five_percent/GRADUATION.md (Evidence: never rebuilding 73 % faster, tree 4.1 % worse)
Writes doc/papers/205_growth_rule/figures/*.png
"""
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, "..", "..", "common")))
from paperstyle import *  # noqa: E402,F401,F403
from paperstyle import plt, three_panels, result_panel, box, arrow, clean  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

OUT = os.path.normpath(os.path.join(HERE, "..", "figures"))
os.makedirs(OUT, exist_ok=True)

MESH = ["F1_1", "F1_2", "F1_3", "F2_1", "F2_2", "F2_3", "F3_1", "F3_2", "F3_3", "F4_1", "F4_2", "F4_3"]
TIME = [0.4003, 0.2784, 0.4109, 0.4041, 0.2775, 0.2846, 0.4817, 0.6836, 0.5048, 0.3172, 0.2543, 0.7415]
TUP = [0.4626, 0.3181, 0.4643, 0.4492, 0.3113, 0.3148, 0.6026, 0.8884, 0.6373, 0.3507, 0.2934, 0.8818]
SAH = [1.0117, 1.0471, 1.0267, 1.0812, 1.0615, 0.9907, 1.0858, 1.0196, 1.0261, 1.0072, 1.0519, 0.9934]
TAU = [1.05, 1.1, 1.2, 1.35, 1.5, 1.75, 2, 2.5, 3, 4, 6]
CT = [3.0992, 2.0977, 1.3313, 0.8576, 0.6238, 0.4351, 0.3444, 0.2848, 0.2630, 0.2459, 0.2456]
CS = [0.9805, 0.9870, 0.9958, 1.0066, 1.0142, 1.0213, 1.0271, 1.0380, 1.0436, 1.0537, 1.0592]
CSMIN = [0.9779, 0.9851, 0.9851, 0.9856, 0.9821, 0.9802, 0.9844, 0.9899, 0.9939, 1.0007, 1.0022]
CSMAX = [0.9945, 0.9907, 0.9996, 1.0151, 1.0202, 1.0254, 1.0399, 1.0571, 1.0730, 1.0866, 1.0887]
PARTS = ["refit", "SAH sum", "subtree rebuilds", "second refit", "other"]
ENGINE = [15.99, 3.18, 21.86, 0.60, 0.03]
GROWTH = [12.21, 0.11, 2.38, 1.30, 0.04 + 0.07]


def overview():
    fig, ax = three_panels(titles=("The problem", "The growth rule", "What it gave"),
                           subs=("objects move, the tree's boxes\ngrow stale every frame",
                                 "rebuild only the top subtrees\nwhose box has grown too much",
                                 "12 fresh meshes of 81 to 114 thousand\ntriangles, 32 new motion paths each"))
    # problem: a tree with boxes, one stretched
    def tree(ax, x0, y0, hi, stale):
        ax.add_patch(Rectangle((x0, y0), 5.2, 3.6, fc="none", ec=SLATE, lw=1.2))
        for i, (bx, by, bw, bh) in enumerate([(0.2, 0.3, 2.3, 3.0), (2.7, 0.3, 2.3, 3.0)]):
            ax.add_patch(Rectangle((x0 + bx, y0 + by), bw + (1.3 if (stale and i == 0) else 0), bh, fc=LIGHT if (hi and i == 0) else PALE,
                                   ec=RED if (stale and i == 0) else GREY, lw=1.2, alpha=0.7))
        for k in range(9):
            ax.add_patch(Rectangle((x0 + 0.4 + (k % 3) * 0.6 + (1.3 if k == 8 and stale else 0), y0 + 0.6 + (k // 3) * 0.8), 0.3, 0.3, fc=ORANGE, ec="none"))
    tree(ax, 0.6, 2.9, True, True)
    ax.text(3.2, 6.75, "a part moved: its box stretched (red)", ha="center", fontsize=7.5, color=RED)
    box(ax, 0.35, 0.25, 6.2, 1.9, "Engine rule: refit every box each frame, and\nrebuild the WHOLE tree when its cost (SAH sum)\nhas grown past 1.2 times its value.\nOne rebuild is most of the frame.", fc="white", ec=GREY, fs=7)
    box(ax, 7.4, 5.85, 6.5, 0.95, "every frame: refit every box (cheap)", fc=PALE, ec=GREY, fs=7.6)
    box(ax, 7.4, 4.35, 6.5, 0.95, "a top-five-level subtree whose box area grew past\n2.5 times its area at its last rebuild: rebuild it", fc=PEACH, ec=ORANGE, fs=7.2)
    box(ax, 7.4, 2.85, 6.5, 0.95, "every other subtree: keep it as it is", fc=PALE, ec=GREY, fs=7.6)
    arrow(ax, (10.65, 5.85), (10.65, 5.3)); arrow(ax, (10.65, 4.35), (10.65, 3.8))
    box(ax, 7.2, 0.25, 6.85, 1.55, "The 2.5 was chosen beforehand on 8 separate\ncalibration meshes, then frozen. No network:\nnothing is trained, nothing is inferred.", fc="white", ec=GREY, fs=7.5)
    result_panel(ax, "60 % faster", "update time, median over the meshes\n(0.402 of the engine rule)",
                 "tree 2.6 % worse (limit 5 %)", "median SAH sum, engine rule = 1",
                 ["- never rebuilding at all is faster still",
                  "  (73 %), with a tree 4.1 % worse",
                  "- small meshes only; larger ones",
                  "  lose 5.0 and 9.5 % of tree quality",
                  "- 4 of 12 meshes above 5 % on their own"])
    fig.savefig(os.path.join(OUT, "growth_overview.png"), dpi=220, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def results():
    fig, axs = plt.subplots(1, 2, figsize=(10.4, 3.6), gridspec_kw={"width_ratios": [1.15, 1]})
    ax = axs[0]
    for t, u, s in zip(TIME, TUP, SAH):
        ax.plot([t, u], [s, s], color=LIGHT, lw=1.6, zorder=2)
    ax.scatter(TIME, SAH, s=30, color=ORANGE, zorder=3, label="one test mesh (line: to its own CI upper)")
    ax.scatter([0.4022], [1.0264], s=140, marker="*", color=RUST, zorder=4, label="median over the 12 meshes")
    ax.axhline(1.05, color=RED, lw=1.1, ls="--"); ax.text(0.97, 1.053, "quality limit 1.05", ha="right", fontsize=6.8, color=RED)
    ax.axvline(1.0, color=SLATE, lw=1, ls="--"); ax.text(0.985, 0.985, "engine rule = 1", ha="right", fontsize=6.8, color=SLATE)
    ax.set_xlim(0.2, 1.02); ax.set_ylim(0.98, 1.10)
    ax.set_xlabel("update time, growth / engine rule (left is faster)"); ax.set_ylabel("SAH sum, growth / engine (up is worse)")
    ax.set_title("(a) the gated test set, per mesh", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.5, frameon=False, loc="upper center"); ax.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    ax = axs[1]
    arms = [("growth rule, tau 2.5 (gated)", 0.4022, 0.4333, 1.0264, ORANGE, "o"),
            ("never rebuild, refit only", 0.2733, 0.3031, 1.0414, SLATE, "s"),
            ("rebuild every 8 frames", 1.9311, 2.1014, 0.9913, GREY, "D"),
            ("growth rule on T250k (reported)", 0.3005, 0.3386, 1.0500, LIGHT, "^"),
            ("growth rule on T500k (reported)", 0.2860, 0.3216, 1.0949, RUST, "^")]
    for lab, t, u, s, c, mk in arms:
        ax.plot([t, u], [s, s], color=c, lw=1.4, zorder=2)
        ax.scatter([t], [s], s=46, color=c, marker=mk, label=lab, zorder=3)
    ax.axhline(1.05, color=RED, lw=1.1, ls="--"); ax.axvline(1.0, color=SLATE, lw=1, ls="--")
    ax.set_xscale("log"); ax.set_xlim(0.2, 2.6); ax.set_ylim(0.98, 1.10)
    ax.set_xticks([0.25, 0.5, 1, 2], ["0.25", "0.5", "1", "2"])
    ax.set_xlabel("update time against the engine rule (log)"); ax.set_ylabel("SAH sum against the engine rule")
    ax.set_title("(b) the other arms, test paths", fontsize=8.5, loc="left", color=DARK)
    ax.legend(fontsize=6.3, frameon=False, loc="upper right"); ax.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "growth_results.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def calibration():
    fig, ax = plt.subplots(figsize=(7.0, 3.2))
    ax.fill_between(CT, CSMIN, CSMAX, color=LIGHT, alpha=0.35, lw=0, label="lowest to highest calibration mesh")
    ax.plot(CT, CS, "-o", color=ORANGE, ms=4.5, label="median over 8 calibration meshes")
    for t, s, tau in zip(CT, CS, TAU):
        if tau in (1.05, 1.2, 1.5, 2, 2.5, 4, 6):
            ax.text(t * 1.04, s - 0.0045, "tau %g" % tau, fontsize=6.5, color=SLATE)
    i = TAU.index(2.5)
    ax.scatter([CT[i]], [CS[i]], s=150, facecolor="none", edgecolor=DARK, lw=1.4, zorder=4)
    ax.axhline(1.04, color=RED, lw=1.1, ls="--"); ax.text(3.0, 1.0415, "calibration cap 1.04 (limit 1.05 less a margin)", ha="right", fontsize=6.8, color=RED)
    ax.axvline(1.0, color=SLATE, lw=1, ls=":")
    ax.set_xscale("log"); ax.set_xticks([0.25, 0.5, 1, 2, 3], ["0.25", "0.5", "1", "2", "3"])
    ax.set_xlabel("update time against the engine rule (log)"); ax.set_ylabel("SAH sum against the engine rule")
    ax.legend(fontsize=6.6, frameon=False, loc="upper right"); ax.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "growth_calibration.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def parts():
    fig, ax = plt.subplots(figsize=(7.2, 2.2))
    cols = [GREY, "#CBD5E1", ORANGE, SLATE, LINE]
    for y, (name, vals) in enumerate([("growth rule", GROWTH), ("engine rule", ENGINE)]):
        left = 0
        for v, c, p in zip(vals, cols, PARTS):
            ax.barh(y, v, 0.6, left=left, color=c, label=p if y == 0 else None, zorder=2)
            if v > 2:
                ax.text(left + v / 2, y, "%.1f" % v, ha="center", va="center", fontsize=6.8, color="white" if c in (ORANGE, SLATE, GREY) else DARK)
            left += v
        ax.text(left + 0.6, y, "%.1f us" % left, va="center", fontsize=7, color=DARK)
    ax.set_yticks([0, 1], ["growth rule", "engine rule"]); ax.set_xlim(0, 47)
    ax.set_xlabel("microseconds per frame (profile pass, test meshes)")
    ax.legend(fontsize=6.5, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.45), ncol=5)
    ax.xaxis.grid(True, color=LINE, zorder=0); ax.set_axisbelow(True); clean(ax)
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, "growth_parts.png"), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    overview(); results(); calibration(); parts()
    print("written", sorted(os.listdir(OUT)))
