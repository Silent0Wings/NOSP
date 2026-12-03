"""Steps figure for winner 61 (repeat of winner 47 on 1024 views, 256 held out, the H0 control at 120 epochs): the
method once more on 61's own data (its root sweep over 768 training views, its trees and costs for one of its held-out
views), plus a fifth panel with what the repeat changed and that both gate ratios held, with both runs' numbers.

The four method panels reuse w47_steps.py (splits read from 07_rollouts/trees.json, sides re-done in numpy and the
root's sides checked against 05_label_below_root/below_root.hier, costs from 08_score_arms/*_views.csv).

Data (read, never written):
  mesh      external/3d/bunny.obj.txt
  61 run    winning_ideas/_output/61_hybrid_root_confirm/full/ (02_labels/trees.hier, 03_train_control/seed1337/run.json,
            state.json, 07_rollouts/trees.json, 08_score_arms, 05_label_below_root, 10_summary/gate_summary.md)
  47 run    winning_ideas/_output/47_hybrid_global_local_split/full/10_summary/gate_summary.md, run.json files
  records   winning_ideas/61_hybrid_root_confirm/GRADUATION.md, winning_ideas/47_hybrid_global_local_split/GRADUATION.md
Writes doc/repport/figures/winners/w61_steps.png.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w47_steps as H  # noqa: E402
import w09_steps as W  # noqa: E402
from w09_steps import ORANGE, RUST, DARK  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

REPO = W.REPO
O47 = os.path.join(REPO, "winning_ideas", "_output", "47_hybrid_global_local_split", "full")
O61 = os.path.join(REPO, "winning_ideas", "_output", "61_hybrid_root_confirm", "full")
SEEDS = [1337, 7, 42]
# per seed (1337, 7, 42), copied from the two gate summaries (GRADUATION.md agrees)
R47 = {"H1/H0": [0.99001, 0.99198, 0.98935], "H1/rule": [0.98431, 0.98224, 0.98170]}
R61 = {"H1/H0": [0.98987, 0.99177, 0.99081], "H1/rule": [0.98103, 0.98193, 0.98197]}


def check(path, rec):
    txt = open(path, encoding="utf-8").read()
    for i, s in enumerate(SEEDS):
        assert f"| {s} | {rec['H1/H0'][i]:.5f} | {rec['H1/rule'][i]:.5f} |" in txt, (path, s)


check(os.path.join(O47, "10_summary", "gate_summary.md"), R47)
check(os.path.join(O61, "10_summary", "gate_summary.md"), R61)
ep47 = json.load(open(os.path.join(O47, "03_train_control", "seed1337", "run.json")))["epochs"]
ep61 = json.load(open(os.path.join(O61, "03_train_control", "seed1337", "run.json")))["epochs"]

run = H.Run(O61)
view = run.pick()
B = run.build(view)
r0, rr = H.pooled(run, "H1", "H0"), H.pooled(run, "H1", "rule")
print(f"seed 1337 pooled from views csv: H1/H0 {r0:.5f}, H1/rule {rr:.5f}")
assert abs(r0 - R61["H1/H0"][0]) < 5e-5 and abs(rr - R61["H1/rule"][0]) < 5e-5
run47 = H.Run(O47, scene=run.scene)
better = sum(float(run.cost["H1"][v]["pred_cost"]) < float(run.cost["H0"][v]["pred_cost"]) for v in run.held)
print(f"47: {len(run47.train)} train / {len(run47.held)} held; 61: {len(run.train)} / {len(run.held)}; "
      f"control epochs 47 {ep47}, 61 {ep61}")


def extra(fig, over, x0, PW, head, body):
    head(4, "5  The repeat held", f"{len(run47.held)} -> {len(run.held)} held-out views, same root")
    for k, key in enumerate(("H1/H0", "H1/rule")):
        a = fig.add_axes([x0 + 0.040, 0.715 - k * 0.235, PW - 0.050, 0.150])
        xs = np.arange(3)
        a.bar(xs - 0.19, R47[key], width=0.36, color="#CBD5E1", ec=DARK, lw=0.5)
        a.bar(xs + 0.19, R61[key], width=0.36, color=ORANGE, ec=DARK, lw=0.5)
        a.axhline(1.0, color=RUST, lw=1.2, ls=(0, (4, 2)))
        a.set_ylim(0.97, 1.004)
        a.set_yticks([0.97, 0.98, 0.99, 1.00])
        a.set_xticks(xs)
        a.set_xticklabels([f"seed {s}" for s in SEEDS] if k == 1 else [], fontsize=9)
        a.tick_params(labelsize=9)
        a.set_title(("H1 / H0 (gate: 1 or less)" if k == 0 else "H1 / simple rule (gate: under 1)"), fontsize=9.5,
                    color=DARK, pad=3)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
    body(4, 0.405, [f"Views 240 -> 1024; same root, {W.AX[run.root[0]]} at",
                    f"{run.root[1]:.2f} ({len(run.train)} training views); H0 at",
                    f"{ep61} epochs. Every seed passed again."])
    over.legend([Rectangle((0, 0), 1, 1, fc="#CBD5E1", ec=DARK, lw=0.5), Rectangle((0, 0), 1, 1, fc=ORANGE, ec=DARK,
                                                                                    lw=0.5)],
                ["winner 47 (60 held out)", "winner 61 (256 held out)"], loc="upper left",
                bbox_to_anchor=(x0 + 0.004, 0.300), fontsize=9, frameon=False, ncol=1, handlelength=1.1)


rec_line = (f"Per view: one model run (level 1; the root is fixed). Seed 1337: H1 cheaper than H0 on {better} of "
            f"{len(run.held)} held-out views. Recorded (full run 2026-11-07, 256 held-out views per seed): H1 / H0 "
            f"0.990 / 0.992 / 0.991 and H1 / simple split rule 0.981 / 0.982 / 0.982 (seeds 1337 / 7 / 42): it held, "
            f"about 1 % cheaper than predicting every split and about 2 % cheaper than the simple split rule; still "
            f"about 1 % dearer than the default SAH tree (1.010 / 1.011 / 1.011). Counted, not timed; one mesh.")
SOURCE = (f"Source: mesh {W.rel(W.MESH_PATH)}; camera of view {view} and the root sweep from {W.rel(run.hier_path)} "
          f"(training views from 03_train_control/seed1337/run.json, root = state.json's candidate {run.root[2]}, "
          f"checked as the sweep minimum); splits from {W.rel(os.path.join(O61, '07_rollouts', 'trees.json'))}; sides "
          f"re-done in numpy (root sides checked against 05_label_below_root/below_root.hier); costs from "
          f"08_score_arms/seed1337_H1_views.csv, seed1337_H0_views.csv, heuristic_views.csv (pooled ratios re-summed and "
          f"equal to the gate summary); panel 5 from both runs' 10_summary/gate_summary.md (checked) and "
          f"03_train_control/seed1337/run.json; results from both GRADUATION.md files. View picked: the median H1 / H0 "
          f"cost among seed 1337's held-out views. Mesh drawn in matplotlib (every triangle); nothing is schematic.")
H.make_strip(run, B, os.path.normpath(os.path.join(HERE, "..", "w61_steps.png")), rec_line, SOURCE, extra_panel=extra)
