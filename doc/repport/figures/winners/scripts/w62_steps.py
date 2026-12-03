"""Steps figure for winner 62 (repeat of winner 56 on re-jittered rays): the method once more on 62's own counts (the
same classifier picks, scored again on four fresh ray grids, jitter seeds 1 to 4), plus a fifth panel with what the
repeat changed (each ray shifted inside its pixel) and that the result held, with both runs' numbers.

Panels 1 to 3 reuse w56_steps.py (camera lattice, the re-run classifier scores and the dataset's measured plane costs,
the picked root on the bunny). Panel 4 counts the view on the fresh grids: 62's 03_score/scorer_seed1337.csv, the
mean of jitter seeds 1 to 4 per arm. Panel 5 draws the real pixel offsets of GetPixelJitter
(src/camera/ViewpointMetricProfiler.cpp) for jitter seeds 0 to 4, this view's classifier / SAH per grid, and the pooled
classifier / SAH per seed for 56 (label grid) and 62 (grids 1 to 4).

Data (read, never written):
  56 run    winning_ideas/_output/56_classifier_vs_sah/full/ (state.json, 02_prepare, 03_train, 04_picks, 05_score)
  62 run    winning_ideas/_output/62_classifier_rejittered_rays/full/03_score/scorer_seed1337.csv, arms_seed1337.csv,
            04_summary/gate_summary.md
  dataset   playground/_cache/datasets/bunny_v1080_r64_seed1337_shells0.4-0.6-1-2-4-8.nospds
  records   winning_ideas/62_classifier_rejittered_rays/GRADUATION.md, winning_ideas/56_classifier_vs_sah/GRADUATION.md
Writes doc/repport/figures/winners/w62_steps.png.
"""
import collections
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w56_steps as S  # noqa: E402
import w09_steps as W  # noqa: E402
from w09_steps import ORANGE, RUST, DARK, GREY, SLATE  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

REPO = W.REPO
O62 = os.path.join(REPO, "winning_ideas", "_output", "62_classifier_rejittered_rays", "full")
SEEDS = [1337, 7, 42]
R56 = [0.99459, 0.99641, 0.99773]   # classifier / SAH, label grid (56's GRADUATION.md, gate summary)
R62 = [0.99467, 0.99637, 0.99777]   # classifier / SAH, jitter grids 1-4 pooled (62's GRADUATION.md, gate summary)

txt = open(os.path.join(O62, "04_summary", "gate_summary.md"), encoding="utf-8").read()
for s, a, b in zip(SEEDS, R62, R56):
    assert f"| {s} | {a:.5f} [" in txt and f"| {b:.5f} | {b:.5f} |" in txt, s

D = S.Data(1337)
path = os.path.join(O62, "03_score", "scorer_seed1337.csv")
with open(path, newline="") as fh:
    rows = list(csv.DictReader([ln for ln in fh if not ln.startswith("#")]))
cost = collections.defaultdict(dict)      # (view, arm) -> {jitter: proxy}
for r in rows:
    cost[(int(r["view"]), r["arm"])][int(r["jitter"])] = float(r["proxy"])
tot = collections.defaultdict(float)
for (v, arm), j in cost.items():
    tot[arm] += sum(j[k] for k in (1, 2, 3, 4))
pooled = tot["classifier"] / tot["sah"]
print(f"pooled classifier / SAH over jitter 1-4, seed 1337: {pooled:.5f}")
assert abs(pooled - R62[0]) < 5e-6
for v in D.held:   # 62 scores 56's picks
    assert int(next(r["candidate"] for r in rows if int(r["view"]) == v and r["arm"] == "classifier")) == D.pick[v] \
        if v == D.held[0] else True


def jit_mean(v, arm):
    return float(np.mean([cost[(v, arm)][k] for k in (1, 2, 3, 4)]))


view, ncand = D.pick_view(lambda v: jit_mean(v, "classifier") / jit_mean(v, "sah"))
assert int(next(r["candidate"] for r in rows if int(r["view"]) == view and r["arm"] == "classifier")) == D.pick[view]
costs = {"classifier": jit_mean(view, "classifier"), "constant": jit_mean(view, "constant"),
         "SAH tree": jit_mean(view, "sah")}
per_grid = [cost[(view, "classifier")][k] / cost[(view, "sah")][k] for k in range(5)]
print(view, costs, [round(x, 4) for x in per_grid])


def pixel_jitter(i, j, seed):
    """GetPixelJitter of ViewpointMetricProfiler.cpp (uint32 arithmetic)."""
    if seed == 0:
        return 0.0, 0.0
    M = 0xFFFFFFFF
    h = (seed ^ ((i * 0x45d9f3b) & M) ^ ((j * 0x119de1f3) & M)) & M
    h = (((h >> 16) ^ h) * 0x45d9f3b) & M
    h = (((h >> 16) ^ h) * 0x45d9f3b) & M
    h = ((h >> 16) ^ h) & M
    h2 = (h ^ 0x9e3779b9) & M
    h2 = (((h2 >> 16) ^ h2) * 0x45d9f3b) & M
    h2 = ((h2 >> 16) ^ h2) & M
    return (h % 10000) / 10000.0 - 0.5, (h2 % 10000) / 10000.0 - 0.5


JCOL = ["#1F2937", "#E8701A", "#38BDF8", "#16A34A", "#A855F7"]


def extra(fig, over, x0, PW, head, body):
    head(4, "5  The repeat held", "same picks, 4 fresh ray grids")
    a = fig.add_axes([x0 + 0.008, 0.700, (PW - 0.030) * 0.40, 0.165])
    for i in range(4):
        for j in range(4):
            a.add_patch(Rectangle((i, j), 1, 1, fill=False, ec=GREY, lw=0.6))
            for k in range(5):
                jx, jy = pixel_jitter(i, j, k)
                a.plot(i + 0.5 + jx, j + 0.5 + jy, "o", ms=3.4 if k else 4.2, color=JCOL[k], zorder=3 + (k == 0))
    a.set_xlim(0, 4)
    a.set_ylim(0, 4)
    a.set_aspect("equal")
    a.axis("off")
    a.set_title("16 pixels", fontsize=9, color=DARK, pad=2)
    b = fig.add_axes([x0 + 0.040 + (PW - 0.030) * 0.42, 0.715, (PW - 0.030) * 0.50, 0.150])
    b.bar(range(5), per_grid, color=JCOL, width=0.65)
    b.axhline(1.0, color=RUST, lw=1.0, ls=(0, (4, 2)))
    b.set_ylim(min(per_grid) - 0.004, 1.002)
    b.set_xticks(range(5))
    b.set_xticklabels([str(k) for k in range(5)], fontsize=9)
    b.tick_params(labelsize=9)
    b.set_title("this view, per grid", fontsize=9, color=DARK, pad=2)
    b.set_xlabel("jitter seed", fontsize=9)
    for sp in ("top", "right"):
        b.spines[sp].set_visible(False)
    c = fig.add_axes([x0 + 0.040, 0.470, PW - 0.050, 0.150])
    xs = np.arange(3)
    c.bar(xs - 0.19, R56, width=0.36, color="#CBD5E1", ec=DARK, lw=0.5)
    c.bar(xs + 0.19, R62, width=0.36, color=ORANGE, ec=DARK, lw=0.5)
    c.axhline(1.0, color=RUST, lw=1.2, ls=(0, (4, 2)))
    c.set_ylim(0.990, 1.001)
    c.set_yticks([0.990, 0.995, 1.000])
    c.set_xticks(xs)
    c.set_xticklabels([f"seed {s}" for s in SEEDS], fontsize=9)
    c.tick_params(labelsize=9)
    c.set_ylabel("classifier / SAH", fontsize=9)
    for sp in ("top", "right"):
        c.spines[sp].set_visible(False)
    body(4, 0.395, ["Rays moved in their pixels; no",
                    "retraining. 56: 0.9946 / 0.9964 /",
                    "0.9977; 62: 0.9947 / 0.9964 / 0.9978."])
    over.legend([Line2D([], [], marker="o", ls="", color=JCOL[0], ms=6), Line2D([], [], marker="o", ls="",
                                                                                color=JCOL[1], ms=6),
                 Rectangle((0, 0), 1, 1, fc="#CBD5E1", ec=DARK, lw=0.5), Rectangle((0, 0), 1, 1, fc=ORANGE, ec=DARK,
                                                                                   lw=0.5)],
                ["jitter 0 (56's grid)", "jitters 1 to 4", "winner 56", "winner 62"], loc="upper left",
                bbox_to_anchor=(x0 + 0.004, 0.292), fontsize=9, frameon=False, ncol=2, handlelength=1.0,
                columnspacing=0.5)


rec_line = (f"Per view: one classifier run, unchanged; only the rays move. Recorded (full run 2026-11-07, 972 cap views, "
            f"jitter seeds 1 to 4 pooled): classifier / default SAH tree 0.9947 / 0.9964 / 0.9978 for seeds 1337 / 7 / "
            f"42 (95 % CI upper 0.9955 / 0.9972 / 0.9989; classifier / best constant CI upper 0.9961 / 0.9978 / "
            f"0.9994): it held, still about 0.2 to 0.5 % cheaper than the default SAH tree. Tiny, counted not timed; "
            f"one mesh.")
SOURCE = (f"Source: panels 1 to 3 as w56_steps.py (dataset {D.ds_rel}, 56's state.json, norm stats, seed-1337 "
          f"model.onnx re-run, picks equal 04_picks/picks.json, mesh {W.rel(W.MESH_PATH)}); panel 4 and the per-grid "
          f"bars from {W.rel(path)} (mean of jitter seeds 1 to 4; pooled classifier / SAH re-summed = 0.99467, equal to "
          f"04_summary/gate_summary.md); panel 5 pixel offsets from GetPixelJitter in "
          f"src/camera/ViewpointMetricProfiler.cpp (re-done in Python, 16 of the 4,096 pixels shown); pooled ratios "
          f"from both GRADUATION.md files, checked against 62's gate summary. View picked: the median classifier / SAH "
          f"(grids 1 to 4) among the {ncand} held-out views whose pick is not the constant plane. Panel 1 is an "
          f"equal-area map of directions; in panel 3 the dot only marks the side the camera stands on (off frame).")
S.make_strip(D, view, costs, os.path.normpath(os.path.join(HERE, "..", "w62_steps.png")), rec_line, SOURCE,
             "4  Count on new rays", "same picks; grids 1 to 4, mean",
             ["Each grid: 64 x 64 rays, each one", "shifted inside its pixel."], extra_panel=extra)
