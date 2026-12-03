"""Steps figure for winner 56 (a classifier picks the root split from the camera, vs the default SAH tree): one row of
4 panels for one held-out view of the cap (directions above y = 0.7, never in training).

  (1) the input: the camera's direction on the 1080-direction lattice (training directions vs the held-out cap) and
      its distance shell; encoded as 10 numbers (direction 3, log distance 1, rotation 6);
  (2) the classifier's scores over the 153 root planes (3 axes x 51 offsets), re-run here with the seed-1337
      model.onnx, and this view's measured cost of every plane (the dataset's cost vector, / SAH): its pick, the best
      constant plane, the view's cheapest plane;
  (3) the picked root plane on the real bunny, seen from outside with the camera drawn where it stands; the best
      constant plane dashed; SAH builds everything below the root;
  (4) the counted cost of this view: classifier, best constant plane, the view's best plane (oracle) and the default SAH
      tree (08 / 05_score per-view csv files).

Checks: the re-run picks equal 04_picks/picks.json for all 972 held-out views; pred_cost of the scored csv equals the
dataset cost vector at the pick for every held-out view.

The functions are imported by w62_steps.py (the repeat on re-jittered rays), so the figure code runs only under
__main__. Writes doc/repport/figures/winners/w56_steps.png.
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
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Rectangle, FancyBboxPatch, Circle  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.legend_handler import HandlerTuple  # noqa: E402

REPO = W.REPO
for p in ("playground/_shared", "playground/51_cost_model_distillation/scripts"):
    sys.path.insert(0, os.path.join(REPO, p))
from dataset_preprocessor import read_dataset, NormalizationStats, encode_pose_direction_logdist_rot6d  # noqa: E402
import rank_candidates as R  # noqa: E402
import nosp_hier_features as HF  # noqa: E402

O56 = os.path.join(REPO, "winning_ideas", "_output", "56_classifier_vs_sah", "full")
SHELLS = [0.4, 0.6, 1, 2, 4, 8]
LD_EDGES = [-2.3, -2.0, -1.5, -0.9, -0.3]   # the encoded log distances fall in 6 tight groups, one per shell


def read_views_csv(path):
    with open(path, newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return {int(r["view_id"]): r for r in csv.DictReader(lines)}


class Data:
    def __init__(self, seed=1337):
        st = json.load(open(os.path.join(O56, "state.json")))["stages"]
        self.ds_path = st["dataset"]["outputs"]["dataset"]
        self.ds_rel = st["dataset"]["binaries"][-1]["path"] if st["dataset"].get("binaries") else self.ds_path
        self.ds_path = os.path.join(REPO, *[p for p in self.ds_rel.split("/")])
        self.hdr, self.rec = read_dataset(self.ds_path)
        sp = st["prepare"]["outputs"]["splits"]["cap_holdout"]
        self.train, self.held, self.const = list(sp["train"]), list(sp["heldout"]), int(sp["constant"])
        stats = os.path.join(O56, "02_prepare", "norm_stats_cap_holdout.json")
        self.enc = encode_pose_direction_logdist_rot6d(self.rec, NormalizationStats.load(stats))
        self.center = np.asarray(json.load(open(stats))["center"], np.float64)
        self.seed = seed
        self.onnx = os.path.join(O56, "03_train", "cap_holdout", f"seed{seed}", "model.onnx")
        clf = R.open_classifier(self.onnx)
        self.logits = clf(self.enc[self.held].astype(np.float32))
        picks = [int(np.argmax(l_)) for l_ in self.logits]
        rec_picks = json.load(open(os.path.join(O56, "04_picks", "picks.json")))[f"cap_holdout/{seed}"]
        assert picks == rec_picks, "re-run picks differ from picks.json"
        self.pick = dict(zip(self.held, picks))
        self.lg = dict(zip(self.held, self.logits))
        sc = os.path.join(O56, "05_score")
        self.cls = read_views_csv(os.path.join(sc, f"cap_holdout_seed{seed}_classifier_views.csv"))
        self.cst = read_views_csv(os.path.join(sc, "cap_holdout_constant_views.csv"))
        self.orc = read_views_csv(os.path.join(sc, "cap_holdout_oracle_views.csv"))
        cv = np.asarray(self.rec["costVector"], np.float64)
        for v in self.held:
            assert abs(float(self.cls[v]["pred_cost"]) / cv[v, self.pick[v]] - 1) < 1e-6
        self.cv = cv
        self.shell = np.digitize(self.enc[:, 3], LD_EDGES)
        print(f"picks re-run: all {len(self.held)} equal picks.json; pred_cost = cost vector at the pick on every view")

    def pick_view(self, ratio=None):
        """Median classifier / SAH among held-out views whose pick differs from the constant plane."""
        ratio = ratio or (lambda v: float(self.cls[v]["pred_cost"]) / float(self.cls[v]["sah_cost_rebuilt"]))
        cand = sorted([v for v in self.held if self.pick[v] != self.const], key=ratio)
        return cand[len(cand) // 2], len(cand)


def lambert(d):
    """Equal-area map of unit directions centred on +y: the cap (y > 0.7) is the inner disc."""
    k = np.sqrt(np.maximum(2.0 * (1.0 - d[:, 1]), 0.0)) / np.maximum(np.sqrt(d[:, 0] ** 2 + d[:, 2] ** 2), 1e-12)
    return d[:, 0] * k, d[:, 2] * k


def plane_name(c):
    ax, t = R.candidate_params(c)
    return f"{W.AX[ax]} at {t:.2f}"


def render_outside(ax, scene, D, view, planes, cam_pos, cam_fwd):
    """The bunny from outside (2.6 x radius, same azimuth as the camera, raised), sides of the first plane coloured,
    each plane drawn over the scene box, and the camera drawn where it stands with its view direction."""
    c = scene
    d = cam_pos / max(np.linalg.norm(cam_pos), 1e-9)
    az = np.arctan2(d[2], d[0]) + np.radians(80)
    eye = np.array([np.cos(az) * 0.85, 0.50, np.sin(az) * 0.85])
    eye = eye / np.linalg.norm(eye) * max(2.8 * c.radius, 2.2 * np.linalg.norm(cam_pos))
    fwd = -eye / np.linalg.norm(eye)
    frame = HF.CameraFrame(position=eye.astype(np.float32), forward=fwd.astype(np.float32),
                           up=np.array([0, 1, 0], np.float32), fovy=45.0)
    ax0, t0 = R.candidate_params(planes[0][0])
    plane0 = float(c.lo[ax0] + t0 * (c.hi[ax0] - c.lo[ax0]))
    left = c.cent[:, ax0] >= plane0
    rgb = np.where(left[:, None], matplotlib.colors.to_rgb(W.SIDE_COLS[0]), matplotlib.colors.to_rgb(W.SIDE_COLS[1]))
    xy = W.draw_mesh(ax, c, frame, rgb)
    W.draw_box(ax, frame, c.lo, c.hi, color=GREY, lw=0.9, zorder=5)
    for cand, col, ls, fill in planes:
        a_, t_ = R.candidate_params(cand)
        pl = float(c.lo[a_] + t_ * (c.hi[a_] - c.lo[a_]))
        W.draw_plane(ax, frame, c.lo, c.hi, a_, pl, col, ls=ls, lw=1.9 if ls == "-" else 1.6, fill=fill)
    pts = np.concatenate([xy.reshape(-1, 2), W.project(W.box_edges(c.lo, c.hi)[0], frame)[0]])
    W.fit(ax, pts, 0.30)
    # the camera is far off frame: mark its direction at the frame edge, arrow towards the mesh (placement schematic)
    p2, z = W.project(np.array([np.zeros(3), cam_pos]), frame)
    dv = p2[1] - p2[0]
    dv = dv / max(np.linalg.norm(dv), 1e-9)
    x0, x1 = ax.get_xlim()
    rr = (x1 - x0) / 2 * 0.86
    ctr = np.array([(x0 + x1) / 2, sum(ax.get_ylim()) / 2])
    mk = ctr + dv * rr
    ax.annotate("", xy=ctr + dv * rr * 0.62, xytext=mk, arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.6,
                                                                       mutation_scale=12), zorder=12)
    ax.plot(*mk, marker="o", ms=9, mfc=DARK, mec="white", mew=1.3, zorder=13)
    return int(left.sum()), int((~left).sum())


def make_strip(D, view, costs, out_png, rec_line, source, cost_title, cost_sub, cost_note, extra_panel=None):
    sc = W.Scene()
    rec = D.rec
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

    pick, const = D.pick[view], D.const
    cv = D.cv[view]
    orc = int(np.nanargmin(np.where(np.isfinite(cv), cv, np.nan)))
    sah = float(rec["sahCost"][view])
    shell = int(D.shell[view])
    P = np.stack([rec["pose"]["posX"], rec["pose"]["posY"], rec["pose"]["posZ"]], 1).astype(np.float64) - D.center
    dirs = P / np.linalg.norm(P, axis=1, keepdims=True)

    # ---- 1: the camera on the direction lattice
    a = fig.add_axes([PX[0] + 0.018, 0.470, PW - 0.036, 0.420])
    held_set = set(D.held)
    tr = np.array(D.train)
    hd = np.array(D.held)
    x, y = lambert(dirs[tr])
    a.plot(x, y, ".", color=GREY, ms=1.6, alpha=0.6)
    x, y = lambert(dirs[hd])
    a.plot(x, y, ".", color=BLUE, ms=2.4)
    rcap = np.sqrt(2 * (1 - 0.7))
    a.add_patch(Circle((0, 0), rcap, fill=False, ec=BLUE, lw=1.2, ls=(0, (4, 2))))
    a.add_patch(Circle((0, 0), 2.0, fill=False, ec=SLATE, lw=0.8))
    x, y = lambert(dirs[[view]])
    a.plot(x, y, marker="*", ms=16, color=ORANGE, mec=DARK, mew=0.8, zorder=5)
    a.set_xlim(-2.05, 2.05)
    a.set_ylim(-2.05, 2.05)
    a.set_aspect("equal")
    a.axis("off")
    a.text(0, rcap + 0.10, "cap: y > 0.7", ha="center", fontsize=9.5, color=RUST, fontweight="bold",
           bbox=dict(fc="white", ec="none", pad=1.0, alpha=0.85), zorder=6)
    head(0, "1  The camera is the input", "1080 directions x 6 distances (shells)")
    body(0, 0.455, [f"Held-out view {view}: cap direction,",
                    f"never trained on; shell {shell} ({SHELLS[shell]:g} x the",
                    "fitted orbit distance). Input: 10",
                    "numbers (direction, distance, turn)."])
    a.legend([Line2D([], [], marker=".", ls="", color=GREY, ms=6), Line2D([], [], marker=".", ls="", color=BLUE, ms=7),
              Line2D([], [], marker="*", ls="", color=ORANGE, mec=DARK, ms=12)],
             ["training direction", "held-out (cap)", "this camera"], loc="upper center", bbox_to_anchor=(0.5, -0.40),
             fontsize=9, frameon=False, ncol=2, handlelength=1.1, columnspacing=0.6)

    # ---- 2: scores and measured costs over the 153 planes
    lg = D.lg[view]
    pr = np.exp(lg - lg.max())
    pr /= pr.sum()
    idx = np.arange(153)
    a = fig.add_axes([PX[1] + 0.040, 0.715, PW - 0.050, 0.150])
    for k in range(3):
        a.bar(idx[k * 51:(k + 1) * 51], pr[k * 51:(k + 1) * 51], width=1.0, color=["#64748B", ORANGE, "#38BDF8"][k])
    a.set_xlim(-1, 153)
    a.set_xticks([25, 76, 127])
    a.set_xticklabels([])
    a.set_ylabel("score", fontsize=9)
    a.tick_params(labelsize=9)
    a.set_title(f"classifier's scores: pick = {plane_name(pick)}", fontsize=9.5, color=DARK, pad=3)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    b = fig.add_axes([PX[1] + 0.040, 0.470, PW - 0.050, 0.200])
    rel = cv / sah
    ok = np.isfinite(rel)
    for k in range(3):
        m = ok & (idx // 51 == k)
        b.plot(idx[m], rel[m], ".", ms=3, color=["#64748B", ORANGE, "#38BDF8"][k])
    b.axhline(1.0, color=DARK, lw=1.0, ls=(0, (4, 2)))
    for cnd, mk, col, lab in ((pick, "o", ORANGE, "pick"), (const, "s", GREY, "constant"), (orc, "v", "#16A34A",
                                                                                              "best")):
        b.plot([cnd], [rel[cnd]], marker=mk, ms=9, mfc="none", mec=col, mew=2.0, zorder=5)
    lo_ = min(rel[ok].min(), 1) - 0.01
    b.set_ylim(lo_, lo_ + 0.10)
    b.set_xlim(-1, 153)
    b.set_xticks([25, 76, 127])
    b.set_xticklabels(["x planes", "y planes", "z planes"], fontsize=9)
    b.set_ylabel("cost / SAH", fontsize=9)
    b.tick_params(labelsize=9)
    for s in ("top", "right"):
        b.spines[s].set_visible(False)
    head(1, "2  Score 153 root planes", "one model run; largest score wins")
    body(1, 0.392, [f"Pick {plane_name(pick)} costs {rel[pick]:.3f} x SAH here;",
                    f"constant {plane_name(const)}: {rel[const]:.3f}; best: {rel[orc]:.3f}."])
    b.legend([Line2D([], [], marker="o", ls="", mfc="none", mec=ORANGE, mew=2, ms=8),
              Line2D([], [], marker="s", ls="", mfc="none", mec=GREY, mew=2, ms=8),
              Line2D([], [], marker="v", ls="", mfc="none", mec="#16A34A", mew=2, ms=8),
              Line2D([], [], color=DARK, lw=1.0, ls=(0, (4, 2)))],
             ["classifier's pick", "best constant", "view's best", "SAH tree (1.0)"], loc="upper center",
             bbox_to_anchor=(0.45, -0.62), fontsize=9, frameon=False, ncol=2, handlelength=1.1, columnspacing=0.6)

    # ---- 3: the pick on the mesh
    a = fig.add_axes([PX[2] + 0.006, 0.455, PW - 0.012, 0.445])
    cam = HF.camera_from_pose_record(rec["pose"][view])
    cam_pos = (cam.position.astype(np.float64) + sc.to_origin)
    n1, n2 = render_outside(a, sc, D, view, [(pick, ORANGE, "-", 0.20), (const, GREY, (0, (4, 2)), 0.0)], cam_pos,
                            cam.forward.astype(np.float64))
    head(2, "3  Split the root there", "seen from outside; SAH builds the rest")
    body(2, 0.445, [f"Root {plane_name(pick)}: sides {n1:,} / {n2:,}",
                    "triangles. Below the root the usual",
                    "SAH build runs on each side.",
                    f"Constant plane ({plane_name(const)}) dashed."])
    a.legend([(Rectangle((0, 0), 1, 1, fc=W.SIDE_COLS[0]), Rectangle((0, 0), 1, 1, fc=W.SIDE_COLS[1])),
              Line2D([], [], color=ORANGE, lw=2.0), Line2D([], [], color=GREY, lw=1.6, ls=(0, (4, 2))),
              Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=8)],
             ["sides 1 and 2", "picked plane", "constant plane", "camera side (off frame)"],
             handler_map={tuple: HandlerTuple(ndivide=None, pad=0)}, loc="upper center",
             bbox_to_anchor=(0.5, -0.37), fontsize=9, frameon=False, ncol=2, handlelength=1.2, columnspacing=0.6)

    # ---- 4: cost of this view
    a = fig.add_axes([PX[3] + 0.045, 0.500, PW - 0.057, 0.370])
    names = list(costs)
    vals = [costs[k] for k in names]
    cmap = {"classifier": ORANGE, "constant": "#CBD5E1", "view's best": "#86EFAC", "SAH tree": "#94A3B8"}
    cols = [cmap[k] for k in names]
    a.bar(range(len(vals)), vals, color=cols, ec=DARK, lw=0.6, width=0.62)
    lo_ = min(vals) * 0.985
    for x_, v in enumerate(vals):
        a.text(x_, v + (max(vals) - lo_) * 0.02, f"{v / 1e3:.2f} k", ha="center", va="bottom", fontsize=9.5,
               fontweight="bold" if x_ == 0 else None)
    a.set_ylim(lo_, max(vals) + (max(vals) - lo_) * 0.15)
    a.set_xticks(range(len(vals)))
    a.set_xticklabels(names, fontsize=9)
    a.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(5))
    a.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1e3:.2f} k"))
    a.set_ylabel("counted cost, this view", fontsize=9)
    a.tick_params(labelsize=9)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    head(3, cost_title, cost_sub)
    k0 = names[0]
    body(3, 0.380, [f"Classifier / SAH {costs[k0] / costs[names[-1]]:.4f} on this view",
                    f"({100 * (1 - costs[k0] / costs[names[-1]]):.2f} % cheaper)."] + cost_note)
    if extra_panel:
        extra_panel(fig, over, PX[4], PW, head, body)
    over.text(0.006, 0.200, "\n".join(textwrap.wrap(rec_line, 200)), fontsize=10, color=DARK, va="top",
              linespacing=1.35)
    over.text(0.006, 0.118, "\n".join(textwrap.wrap(source, 265)), fontsize=7, color=SLATE, va="top",
              linespacing=1.3)
    fig.savefig(out_png, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out_png)


if __name__ == "__main__":
    D = Data(1337)
    view, ncand = D.pick_view()
    c = D.cls[view]
    costs = {"classifier": float(c["pred_cost"]), "constant": float(D.cst[view]["pred_cost"]),
             "view's best": float(D.orc[view]["pred_cost"]), "SAH tree": float(c["sah_cost_rebuilt"])}
    print(view, costs, "shell", int(D.shell[view]))
    pooled = (sum(float(D.cls[v]["pred_cost"]) for v in D.held) / sum(float(D.cls[v]["sah_cost_rebuilt"])
                                                                         for v in D.held))
    print(f"pooled classifier / SAH seed 1337: {pooled:.5f}")
    assert abs(pooled - 0.99459) < 5e-6
    same = sum(D.pick[v] == D.const for v in D.held)
    rec_line = (f"Per view: one classifier run (about 10 numbers in, 153 scores out), then the usual SAH build below the "
                f"root. Seed 1337 picked the constant plane on {same} of {len(D.held)} held-out cap views. Recorded "
                f"(full run 2026-11-06, 972 cap views over 162 directions): classifier / default SAH tree 0.9946 / "
                f"0.9964 / 0.9977 for seeds 1337 / 7 / 42 (95 % CI upper 0.9954 / 0.9973 / 0.9989), about 0.2 to 0.5 % "
                f"cheaper; the best constant plane alone is 0.9996. A tiny gain, counted not timed (idea 58 found no "
                f"wall-clock gain); one mesh.")
    SOURCE = (f"Source: dataset {D.ds_rel} (camera poses, every view's traced cost of the 153 root planes, SAH cost); "
              f"split, constant cell and normalisation from {W.rel(os.path.join(O56, 'state.json'))} and "
              f"02_prepare/norm_stats_cap_holdout.json; classifier {W.rel(D.onnx)} re-run with onnxruntime (picks equal "
              f"04_picks/picks.json on all {len(D.held)} views); per-view costs from 05_score/cap_holdout_seed1337_"
              f"classifier_views.csv, cap_holdout_constant_views.csv, cap_holdout_oracle_views.csv (pred_cost equals the "
              f"dataset cost at the pick on every view; pooled ratio re-summed = 0.99459); result from "
              f"winning_ideas/56_classifier_vs_sah/GRADUATION.md and 07_summary/gate_summary.md; mesh "
              f"{W.rel(W.MESH_PATH)}. View picked: the median classifier / SAH among the {ncand} held-out views whose "
              f"pick is not the constant plane. Panel 1 is an equal-area map of directions (distance dropped); panel 3 "
              f"is drawn from outside; the camera dot only marks its side (it stands off frame); the rest is real.")
    make_strip(D, view, costs, os.path.normpath(os.path.join(HERE, "..", "w56_steps.png")), rec_line, SOURCE,
               "4  Count the cost", "the root pick, then SAH below",
               ["Counted on the label grid of", "64 x 64 rays; not timed."])
