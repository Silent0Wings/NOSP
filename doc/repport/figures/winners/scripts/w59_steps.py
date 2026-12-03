"""Steps figure for winner 59 (repeat of winner 09 on 1024 views): the method once more on 59's own data (its own
trees.hier, its own seed-1337 model, one of its 256 held-out views), plus a fifth panel with what the repeat changed
(240 -> 1024 camera views, 60 -> 256 held out per seed) and that the result held (both runs' pooled numbers).

The four method panels reuse w09_steps.py's functions (same recomputation of the trees and the counted cost as
tools/bench/recursive_eval.cpp, asserted equal to 59's 05_eval/rows.json for the pictured view).

Data (read, never written):
  mesh      external/3d/bunny.obj.txt
  59 run    winning_ideas/_output/59_recursive_node_wise_confirm/full/ (02_hier-datagen/trees.hier,
            04_train/seed1337/model.onnx and run.json, 05_eval/rows.json, 06_summary/gate_summary.md)
  09 run    winning_ideas/_output/09_recursive_node_wise_predictor/full/ (trees.hier, run.json, gate_summary.md)
  records   winning_ideas/59_recursive_node_wise_confirm/GRADUATION.md (0.9394 / 0.9386 / 0.9325),
            winning_ideas/09_recursive_node_wise_predictor/GRADUATION.md (0.9367 / 0.9344 / 0.9322)
Writes doc/repport/figures/winners/w59_steps.png.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w09_steps as W  # noqa: E402
from w09_steps import ORANGE, RUST, SLATE, GREY, DARK, BLUE  # noqa: E402
from nosp_hier_schema import load_hier_dataset  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

REPO = W.REPO
O09 = os.path.join(REPO, "winning_ideas", "_output", "09_recursive_node_wise_predictor", "full")
O59 = os.path.join(REPO, "winning_ideas", "_output", "59_recursive_node_wise_confirm", "full")
SEED = 1337
# pooled model / simple-rule cost per seed, copied from the two GRADUATION.md records (gate_summary.md agrees)
REC09 = {1337: 0.9367, 42: 0.9344, 7: 0.9322}
REC59 = {1337: 0.9394, 42: 0.9386, 7: 0.9325}


def check_summary(path, rec):
    txt = open(path, encoding="utf-8").read()
    for s, v in rec.items():
        assert f"seed {s}: model / heuristic {v:.4f}" in txt, (path, s, v)


check_summary(os.path.join(O09, "06_summary", "gate_summary.md"), REC09)
check_summary(os.path.join(O59, "06_summary", "gate_summary.md"), REC59)

rows_json = os.path.join(O59, "05_eval", "rows.json")
rec, all_rows = W.pick_view(rows_json, SEED)
VIEW = int(rec["view"])
print(f"picked view {VIEW}: ratio vs rule {rec['cost_levels'] / rec['cost_heuristic']:.4f}")
scene = W.Scene()
hier59 = load_hier_dataset(os.path.join(O59, "02_hier-datagen", "trees.hier"))
B = W.build_view(O59, SEED, VIEW, scene=scene, hier=hier59)
W.check_recorded(B, rec)
hier09 = load_hier_dataset(os.path.join(O09, "02_hier-datagen", "trees.hier"))


def directions(hier, out_dir):
    _, views, _ = hier
    held = set(json.load(open(os.path.join(out_dir, "04_train", f"seed{SEED}", "run.json")))["holdout_view_indices"])
    P = np.stack([views["pose"]["posX"], views["pose"]["posY"], views["pose"]["posZ"]], 1).astype(np.float64)
    P = P + scene.to_origin
    r = np.linalg.norm(P, axis=1)
    az = np.degrees(np.arctan2(P[:, 2], P[:, 0]))
    el = np.degrees(np.arcsin(np.clip(P[:, 1] / r, -1, 1)))
    h = np.array([i in held for i in range(len(P))])
    return az, el, h


D09, D59 = directions(hier09, O09), directions(hier59, O59)
n09, n59 = len(D09[0]), len(D59[0])
h09, h59 = int(D09[2].sum()), int(D59[2].sum())
print(f"09: {n09} views, {h09} held out; 59: {n59} views, {h59} held out")
rat = [r["cost_levels"] / r["cost_heuristic"] for r in all_rows]
better = sum(x < 1 for x in rat)


def extra(fig, over, x0, PW, head, body):
    head(4, "5  The repeat held", f"{n09} -> {n59} views, {h09} -> {h59} held out")
    for k, (D, name, n, hh) in enumerate(((D09, "09", n09, h09), (D59, "59", n59, h59))):
        a = fig.add_axes([x0 + 0.030 + k * (PW - 0.036) / 2, 0.735, (PW - 0.050) / 2, 0.135])
        az, el, h = D
        a.plot(az[~h], el[~h], ".", color=GREY, ms=1.5)
        a.plot(az[h], el[h], ".", color=BLUE, ms=2.0)
        a.set_xlim(-180, 180)
        a.set_ylim(-90, 90)
        a.set_xticks([])
        a.set_yticks([-90, 0, 90] if k == 0 else [])
        a.tick_params(labelsize=9)
        a.set_title(f"{name}: {n} views", fontsize=9, color=DARK, pad=2)
        if k == 0:
            a.set_ylabel("height (deg)", fontsize=9)
    a = fig.add_axes([x0 + 0.038, 0.470, PW - 0.048, 0.200])
    seeds = [1337, 42, 7]
    xs = np.arange(3)
    a.bar(xs - 0.19, [REC09[s] for s in seeds], width=0.36, color="#CBD5E1", ec=DARK, lw=0.5)
    a.bar(xs + 0.19, [REC59[s] for s in seeds], width=0.36, color=ORANGE, ec=DARK, lw=0.5)
    a.axhline(1.0, color=RUST, lw=1.2, ls=(0, (4, 2)))
    a.set_ylim(0.90, 1.01)
    a.set_yticks([0.90, 0.95, 1.00])
    a.set_xticks(xs)
    a.set_xticklabels([f"seed {s}" for s in seeds], fontsize=9)
    a.tick_params(axis="y", labelsize=9)
    a.set_ylabel("model / rule", fontsize=9)
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)
    body(4, 0.405, [f"Same flow, 4x the camera views.",
                    "Pooled model / simple rule:",
                    "09: 0.937 / 0.934 / 0.932",
                    "59: 0.939 / 0.939 / 0.933, all < 1."])
    over.legend([Line2D([], [], marker=".", ls="", color=GREY, ms=6), Line2D([], [], marker=".", ls="", color=BLUE,
                                                                             ms=7),
                 matplotlib_rect("#CBD5E1"), matplotlib_rect(ORANGE)],
                ["training view", "held-out view", "winner 09", "winner 59"], loc="upper left",
                bbox_to_anchor=(x0 + 0.004, 0.300), fontsize=9, frameon=False, ncol=2, handlelength=1.1,
                columnspacing=0.6)


def matplotlib_rect(c):
    from matplotlib.patches import Rectangle
    return Rectangle((0, 0), 1, 1, fc=c, ec=DARK, lw=0.5)


rec_line = (f"Per view: two model runs (one per level). Seed {SEED} on 59's {len(all_rows)} held-out views: model cheaper "
            f"than the simple split rule on {better} of {len(all_rows)}. Recorded (full run 2026-11-07, 256 held-out "
            f"views per seed): pooled model / simple-rule cost 0.9394 / 0.9386 / 0.9325 for seeds 1337 / 42 / 7, "
            f"so 6 to 7 % cheaper trees than the simple split rule again (09 at 60 views: 0.9367 / 0.9344 / 0.9322). "
            f"Still one mesh and a weak rule; counted, not timed (4-level model run 382.5 us at p99, budget 200 us).")
SOURCE = (f"Source: mesh {W.rel(W.MESH_PATH)}; camera of view {VIEW} from "
          f"{W.rel(os.path.join(O59, '02_hier-datagen', 'trees.hier'))}; model "
          f"{W.rel(os.path.join(O59, '04_train', 'seed1337', 'model.onnx'))} (onnxruntime); trees, rays and cost "
          f"re-done in numpy as tools/bench/recursive_eval.cpp does (w09_steps.py) and checked equal to this view's "
          f"costs in {W.rel(rows_json)}; panel 5 camera directions from both runs' trees.hier with the held-out lists "
          f"of 04_train/seed1337/run.json, pooled ratios from both GRADUATION.md files (checked against both "
          f"06_summary/gate_summary.md). View picked: the median model / simple-rule ratio among seed {SEED}'s "
          f"held-out views. Panel 5 plots each camera as direction only (azimuth across, height up; distance "
          f"dropped); the rest is real.")
W.make_strip(B, os.path.normpath(os.path.join(HERE, "..", "w59_steps.png")), "",
             f"real bunny, held-out view {VIEW} (seed {SEED})", rec_line, SOURCE, extra_panel=extra)
