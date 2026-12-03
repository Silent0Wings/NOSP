"""Steps figure for winner 47 (hybrid: one fixed root for all views, the learned model below it): one row of 4 panels
on the real bunny for one held-out view.

  (1) choosing the root once: every training view's traced cost of all 153 root planes (3 axes x 51 offsets), summed;
      the lowest sum is y at 0.44, and the held-out views are never read;
  (2) that same root on the held-out view: the bunny in two sides, with the fully learned arm's (H0) own root for this
      view for contrast; no model runs at the root;
  (3) the model splits each side (H1's recorded level-1 splits), the leaves coloured, the simple split rule's planes dashed;
  (4) the counted cost of this view's trees as nosp_pred_eval scored them (the 2 chosen levels, then SAH below):
      H1, H0, the simple split rule and the default SAH tree.

Every split is read from the run's 07_rollouts/trees.json; the triangle sides are re-done in numpy (centroid against
the plane at t in the node's tight box, as the engine's splitter) and the root's two sides are asserted equal to the
triangle counts in the run's own label file (05_label_below_root/below_root.hier). Costs are the recorded per-view
pred_cost / sah_cost of 08_score_arms/*_views.csv. Nothing is re-scored.

The functions are imported by w61_steps.py (the repeat on 1024 views), so the figure code runs only under __main__.
Writes doc/repport/figures/winners/w47_steps.png.
"""
import csv
import json
import os
import sys
import textwrap

import numpy as np
import matplotlib
import matplotlib.ticker

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w09_steps as W  # noqa: E402
from w09_steps import ORANGE, RUST, SLATE, GREY, DARK, LINE, BLUE  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, FancyBboxPatch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.legend_handler import HandlerTuple  # noqa: E402
from nosp_hier_schema import load_hier_dataset  # noqa: E402

REPO = W.REPO
AXC = {0: "#64748B", 1: ORANGE, 2: "#38BDF8"}


def read_views_csv(path):
    with open(path, newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return {int(r["view_id"]): r for r in csv.DictReader(lines)}


def rows_to_splits(rows, view):
    """{heap slot: (axis, t)} of one view, from the tree-mode rows viewId,node,familyId,p0(axis),p1(t),..."""
    return {int(r[1]): (int(round(r[3])), float(r[4])) for r in rows if int(r[0]) == view}


def grow(scene, splits):
    """Heap-slot tree from the given splits: slot 0 = the scene box; child 2i+1 = h >= 0 side, 2i+2 = h < 0 side;
    each child's box is tight around its triangles (as the label file's boxes are)."""
    nodes = {0: dict(lo=scene.lo.copy(), hi=scene.hi.copy(), tris=np.arange(scene.n), split=None)}
    for slot in sorted(splits):
        if slot not in nodes:
            continue
        ax, t = splits[slot]
        nd = nodes[slot]
        b0, b1 = float(nd["lo"][ax]), float(nd["hi"][ax])
        plane = np.float32(np.float64(b0) + np.float64(t) * (np.float64(b1) - np.float64(b0)))
        left = (scene.cent[nd["tris"], ax] - plane) >= np.float32(0)
        if left.all() or not left.any():
            continue
        nd["split"] = (ax, t, float(plane))
        for k, side in enumerate((left, ~left)):
            ti = nd["tris"][side]
            vv = scene.tri[ti].reshape(-1, 3)
            nodes[2 * slot + 1 + k] = dict(lo=vv.min(0), hi=vv.max(0), tris=ti, split=None)
    return nodes


def leaves_of(nodes):
    return [s for s in sorted(nodes) if nodes[s]["split"] is None]


class Run:
    """Everything the strip needs from one run of idea 47's flow (47 itself, or 61's repeat)."""

    def __init__(self, out_dir, seed=1337, scene=None):
        self.out_dir, self.seed = out_dir, seed
        self.scene = scene or W.Scene()
        self.hier_path = os.path.join(out_dir, "02_labels", "trees.hier")
        self.hier = load_hier_dataset(self.hier_path)
        rj = json.load(open(os.path.join(out_dir, "03_train_control", f"seed{seed}", "run.json")))
        self.train, self.held = list(rj["train_view_indices"]), list(rj["holdout_view_indices"])
        st = json.load(open(os.path.join(out_dir, "state.json")))["stages"]
        root = next(s["outputs"]["root"] for s in st.values() if "root" in s.get("outputs", {}))
        self.root = (int(root["axis"]), float(root["t"]), int(root["candidate"]))
        _, views, nodes = self.hier
        cv = np.stack([np.asarray(nodes[int(views[v]["firstNodeIndex"])]["costVector"], np.float64)
                       for v in self.train])
        self.pooled = cv.sum(0)
        assert int(np.argmin(self.pooled)) == self.root[2], "pooled sweep minimum is not the recorded root"
        self.trees = json.load(open(os.path.join(out_dir, "07_rollouts", "trees.json")))
        sc = os.path.join(out_dir, "08_score_arms")
        self.cost = {a: read_views_csv(os.path.join(sc, f"seed{seed}_{a}_views.csv")) for a in ("H0", "H1")}
        self.cost["rule"] = read_views_csv(os.path.join(sc, "heuristic_views.csv"))
        self.views_csv = {a: os.path.join(sc, f"seed{seed}_{a}_views.csv") for a in ("H0", "H1")}
        self.below = load_hier_dataset(os.path.join(out_dir, "05_label_below_root", "below_root.hier"))

    def pick(self):
        """The held-out view with the median H1 / H0 cost (the gate's first ratio) for this seed."""
        r = sorted(self.held, key=lambda v: float(self.cost["H1"][v]["pred_cost"]) /
                   float(self.cost["H0"][v]["pred_cost"]))
        return r[len(r) // 2]

    def build(self, view):
        sc = self.scene
        h1 = grow(sc, rows_to_splits(self.trees[str(self.seed)]["H1"], view))
        h0 = grow(sc, rows_to_splits(self.trees[str(self.seed)]["H0"], view))
        hr = grow(sc, rows_to_splits(self.trees["heuristic"]["rows"], view))
        assert h1[0]["split"][:2] == (self.root[0], np.float32(self.root[1])) or \
            (h1[0]["split"][0] == self.root[0] and abs(h1[0]["split"][1] - self.root[1]) < 1e-6)
        # the root's two sides against the run's own label file for this view
        _, bv, bn = self.below
        f = int(bv[view]["firstNodeIndex"])
        rec = bn[f:f + int(bv[view]["nodeCount"])]
        kids = [int(rec["triCount"][j]) for j in range(len(rec)) if int(rec["parent"][j]) == 0]
        mine = [len(h1[1]["tris"]), len(h1[2]["tris"])]
        assert kids == mine, (kids, mine)
        print(f"view {view}: root sides {mine} equal below_root.hier")
        _, views, _ = self.hier
        cam = W.camera_of(views[view], sc)
        costs = {a: float(self.cost[a][view]["pred_cost"]) for a in ("H1", "H0", "rule")}
        costs["SAH"] = float(self.cost["H1"][view]["sah_cost_rebuilt"])
        return dict(h1=h1, h0=h0, rule=hr, cam=cam, costs=costs, view=view)


def mesh_rgb(scene, nodes, slots, cols):
    rgb = np.tile(matplotlib.colors.to_rgb("#E5E7EB"), (scene.n, 1))
    for s, c in zip(slots, cols):
        rgb[nodes[s]["tris"]] = matplotlib.colors.to_rgb(c)
    return rgb


def make_strip(run, B, out_png, rec_line, source, extra_panel=None, sub1=None):
    sc, cam = run.scene, B["cam"]
    h1, h0, hr = B["h1"], B["h0"], B["rule"]
    npan = 5 if extra_panel else 4
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
    fig = plt.figure(figsize=(16.0, 7.0))
    over = fig.add_axes([0, 0, 1, 1])
    over.set_xlim(0, 1)
    over.set_ylim(0, 1)
    over.axis("off")
    gap = 0.012
    PW = (1 - 0.012 - gap * (npan - 1) - 0.004) / npan
    PX = [0.006 + i * (PW + gap) for i in range(npan)]
    for i, x0 in enumerate(PX):
        over.add_patch(FancyBboxPatch((x0, 0.215), PW, 0.775, boxstyle="round,pad=0.0,rounding_size=0.010",
                                      fc="white", ec=LINE, lw=1.2))
        if i < npan - 1:
            over.annotate("", xy=(x0 + PW + gap + 0.001, 0.62), xytext=(x0 + PW - 0.003, 0.62),
                          arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))

    def head(i, t, s):
        over.text(PX[i] + 0.008, 0.958, t, fontsize=13, fontweight="bold", color=DARK, va="center")
        over.text(PX[i] + 0.008, 0.922, s, fontsize=9.2, color=SLATE, va="center")

    def body(i, y, lines):
        over.text(PX[i] + 0.008, y, "\n".join(lines), fontsize=10, color=DARK, va="top", linespacing=1.35)

    def leg(ax, handles, labels, ncol=2, y=-0.37, **kw):
        ax.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.5, y), fontsize=9, frameon=False, ncol=ncol,
                  handlelength=1.3, columnspacing=0.8, **kw)

    rax, rt, _ = run.root
    ntrain = len(run.train)
    # ---- 1: the sweep over training views
    a = fig.add_axes([PX[0] + 0.040, 0.500, PW - 0.052, 0.370])
    per = len(run.pooled) // 3
    tt = np.arange(per) / (per - 1)
    best = run.pooled[np.isfinite(run.pooled)].min()
    for ax_ in range(3):
        y = run.pooled[ax_ * per:(ax_ + 1) * per] / best
        ok = np.isfinite(y)
        a.plot(tt[ok], y[ok], color=AXC[ax_], lw=1.8, label=f"{W.AX[ax_]} planes")
    a.plot([rt], [1.0], marker="*", ms=15, color=ORANGE, mec=DARK, mew=0.8, zorder=5)
    a.set_xlabel("plane offset t in the scene box", fontsize=9)
    a.set_ylabel("summed cost / lowest", fontsize=9)
    a.tick_params(labelsize=9)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    head(0, "1  Choose the root once", f"{ntrain} training views, 153 traced root planes")
    body(0, 0.380, ["Each training view traced all 153",
                    "root planes (3 axes x 51 offsets);",
                    f"the lowest sum is {W.AX[rax]} at {rt:.2f}. Held-out",
                    "views are never read."])
    a.legend([Line2D([], [], color=AXC[k], lw=1.8) for k in range(3)] +
             [Line2D([], [], marker="*", ls="", color=ORANGE, mec=DARK, ms=11)],
             ["x planes", "y planes", "z planes", "the fixed root"], loc="upper center", fontsize=9, frameon=False,
             ncol=2, handlelength=1.3, columnspacing=0.8)
    a.set_ylim(top=a.get_ylim()[1] + 0.35 * (a.get_ylim()[1] - a.get_ylim()[0]))

    def mesh_panel(i, nodes, slots, cols, draw):
        a = fig.add_axes([PX[i] + 0.006, 0.455, PW - 0.012, 0.445])
        xy = W.draw_mesh(a, sc, cam, mesh_rgb(sc, nodes, slots, cols))
        draw(a)
        W.fit(a, np.r_[xy.reshape(-1, 2), W.project(W.box_edges(sc.lo, sc.hi)[0], cam)[0]], 0.05)
        return a

    # ---- 2: the fixed root on the held-out view
    def d2(a):
        W.draw_box(a, cam, sc.lo, sc.hi, color=GREY, lw=0.9, zorder=5)
        if h0[0]["split"]:
            ax_, _, pl = h0[0]["split"]
            W.draw_plane(a, cam, sc.lo, sc.hi, ax_, pl, GREY, ls=(0, (4, 2)), lw=1.6, fill=0.0)
        ax_, _, pl = h1[0]["split"]
        W.draw_plane(a, cam, sc.lo, sc.hi, ax_, pl, ORANGE, lw=2.0, fill=0.20)
    a = mesh_panel(1, h1, [1, 2], W.SIDE_COLS, d2)
    n1, n2 = len(h1[1]["tris"]), len(h1[2]["tris"])
    h0s = h0[0]["split"]
    head(1, "2  Same root, every view", sub1 or f"real bunny, held-out view {B['view']} (seed {run.seed})")
    body(1, 0.445, [f"Fixed root {W.AX[rax]} at {rt:.2f}: sides {n1:,} / {n2:,}",
                    "triangles; no model run at the root.",
                    f"The fully learned arm (H0) picks its",
                    f"own root here: {W.AX[h0s[0]]} at {h0s[1]:.2f}." if h0s else "H0 picks no root here."])
    leg(a, [Rectangle((0, 0), 1, 1, fc=W.SIDE_COLS[0]), Rectangle((0, 0), 1, 1, fc=W.SIDE_COLS[1]),
            Line2D([], [], color=ORANGE, lw=2.0), Line2D([], [], color=GREY, lw=1.6, ls=(0, (4, 2)))],
        ["side 1 (above)", "side 2 (below)", "fixed root plane", "H0's own root"])

    # ---- 3: the model below the root
    lv = leaves_of(h1)

    def d3(a):
        for s in (1, 2):
            W.draw_box(a, cam, h1[s]["lo"], h1[s]["hi"], color=DARK, lw=0.9, zorder=5)
            if h1[s]["split"]:
                ax_, _, pl = h1[s]["split"]
                W.draw_plane(a, cam, h1[s]["lo"], h1[s]["hi"], ax_, pl, ORANGE, lw=1.8, fill=0.18)
            if hr.get(s) and hr[s]["split"]:
                ax_, _, pl = hr[s]["split"]
                W.draw_plane(a, cam, hr[s]["lo"], hr[s]["hi"], ax_, pl, GREY, ls=(0, (4, 2)), lw=1.3, fill=0.0)
    a = mesh_panel(2, h1, lv, W.LEAF_COLS, d3)
    lines = []
    for s in (1, 2):
        sp = h1[s]["split"]
        rs = hr.get(s, {}).get("split") if s in hr else None
        lines.append(f"Side {s}: model " + (f"{W.AX[sp[0]]} at {sp[1]:.2f}" if sp else "stops (leaf)")
                     + (f", rule {W.AX[rs[0]]} at {rs[1]:.2f}" if rs else ""))
    lines.append("Leaves: " + " / ".join(f"{len(h1[s]['tris']):,}" for s in lv))
    lines.append("triangles; SAH builds the rest.")
    head(2, "3  Split each side", "level 1: one model run, both sides")
    body(2, 0.445, lines)
    leg(a, [tuple(Rectangle((0, 0), 1, 1, fc=c) for c in W.LEAF_COLS[:len(lv)]),
            Line2D([], [], color=DARK, lw=0.9), Line2D([], [], color=ORANGE, lw=1.8),
            Line2D([], [], color=GREY, lw=1.3, ls=(0, (4, 2)))],
        [f"leaves 1 to {len(lv)}", "side box", "model's plane", "simple rule's plane"], handler_map={tuple: HandlerTuple(ndivide=None, pad=0)})

    # ---- 4: the counted cost of this view
    a = fig.add_axes([PX[3] + 0.040, 0.500, PW - 0.052, 0.370])
    c = B["costs"]
    names = ["H1\n(this)", "H0\n(learned)", "simple\nrule", "SAH\ntree"]
    vals = [c["H1"], c["H0"], c["rule"], c["SAH"]]
    cols = [ORANGE, "#CBD5E1", "#CBD5E1", "#94A3B8"]
    a.bar(range(4), vals, color=cols, ec=DARK, lw=0.6, width=0.62)
    lo_ = min(vals) * 0.97
    for x, v in enumerate(vals):
        a.text(x, v + (max(vals) - lo_) * 0.02, f"{v / 1e3:.1f} k", ha="center", va="bottom", fontsize=9.5,
               fontweight="bold" if x == 0 else None)
    a.set_ylim(lo_, max(vals) + (max(vals) - lo_) * 0.15)
    a.set_xticks(range(4))
    a.set_xticklabels(names, fontsize=9)
    a.set_ylabel("counted cost, this view", fontsize=9)
    a.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1e3:.1f} k"))
    a.tick_params(labelsize=9)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    head(3, "4  Count the cost", "2 chosen levels, then SAH below")
    body(3, 0.380, ["H1 = fixed root + model; H0 =",
                    "model at every level; SAH tree =",
                    "the default SAH tree. This view:",
                    f"H1 / H0 {c['H1'] / c['H0']:.3f}, H1 / rule {c['H1'] / c['rule']:.3f},",
                    f"H1 / SAH {c['H1'] / c['SAH']:.3f}. Cut axis; counted."])
    if extra_panel:
        extra_panel(fig, over, PX[4], PW, head, body)
    over.text(0.006, 0.200, "\n".join(textwrap.wrap(rec_line, 200)), fontsize=10, color=DARK, va="top",
              linespacing=1.35)
    over.text(0.006, 0.118, "\n".join(textwrap.wrap(source, 265)), fontsize=7, color=SLATE, va="top",
              linespacing=1.3)
    fig.savefig(out_png, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out_png)


def pooled(run, arm, base):
    a, b = run.cost[arm], run.cost[base]
    vs = run.held
    return sum(float(a[v]["pred_cost"]) for v in vs) / sum(float(b[v]["pred_cost"]) for v in vs)


if __name__ == "__main__":
    OUT = os.path.join(REPO, "winning_ideas", "_output", "47_hybrid_global_local_split", "full")
    run = Run(OUT)
    view = run.pick()
    B = run.build(view)
    r0, rr = pooled(run, "H1", "H0"), pooled(run, "H1", "rule")
    print(f"seed 1337 pooled from views csv: H1/H0 {r0:.5f}, H1/rule {rr:.5f}")
    assert abs(r0 - 0.99001) < 5e-5 and abs(rr - 0.98431) < 5e-5
    better = sum(float(run.cost["H1"][v]["pred_cost"]) < float(run.cost["H0"][v]["pred_cost"]) for v in run.held)
    rec_line = (f"Per view: one model run (level 1 only; the root is fixed). Seed 1337: H1 cheaper than H0 on {better} of "
                f"{len(run.held)} held-out views. Recorded (full run 2026-11-07, 60 held-out views per seed): H1 / H0 "
                f"0.990 / 0.992 / 0.989 and H1 / simple split rule 0.984 / 0.982 / 0.982 (seeds 1337 / 7 / 42): about "
                f"1 % cheaper than predicting every split and about 2 % cheaper than the simple split rule; but H1 / "
                f"the default SAH tree is 1.011 / 1.009 / 1.008, about 1 % dearer. Counted, not timed; one mesh.")
    SOURCE = (f"Source: mesh {W.rel(W.MESH_PATH)}; camera of view {view} and the root sweep costs from "
              f"{W.rel(run.hier_path)} (training views from 03_train_control/seed1337/run.json, root = state.json's "
              f"candidate {run.root[2]}, checked as the sweep minimum); splits from {W.rel(os.path.join(OUT, '07_rollouts', 'trees.json'))}; "
              f"triangle sides re-done in numpy and the root's sides checked against 05_label_below_root/below_root.hier; "
              f"costs from 08_score_arms/seed1337_H1_views.csv, seed1337_H0_views.csv, heuristic_views.csv "
              f"(pooled H1 / H0 and H1 / rule re-summed and equal to 10_summary/gate_summary.md); result from "
              f"winning_ideas/47_hybrid_global_local_split/GRADUATION.md and gate_summary.md. View picked: the median "
              f"H1 / H0 cost among seed 1337's held-out views. Mesh drawn in matplotlib (every triangle); nothing is "
              f"schematic.")
    make_strip(run, B, os.path.normpath(os.path.join(HERE, "..", "w47_steps.png")), rec_line, SOURCE)
