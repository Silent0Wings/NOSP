"""Steps figure for winner 14 (per-view structure selection, a measurement): one row of 4 panels.

  (1) one camera view of the real bunny and its 64 x 64 ray grid (what the camera sees, rays over it);
  (2) the counted cost of those same rays in every counted structure for that view (log scale), its winner and the
      structure that is best on average (tinybvh);
  (3) the same count repeated on all 6000 views: each view placed by its camera direction, coloured by its winner;
  (4) what choosing per view could give: the per-view saving of the view's best over tinybvh, its mean (5.693 %), and
      the share of views where another structure wins (39.55 %).

Every number is read from the run's 02_select/structures.nospstruct (per view x structure: node tests, triangle tests,
composite cost, winner) and 01_poses/poses.csv; the script re-derives the winner shares, the view-dependence index
and the oracle gain and asserts they equal the report (03_report/structure_selection_bunny.md).
Writes doc/repport/figures/winners/w14_steps.png.
"""
import csv
import os
import sys
import textwrap

import numpy as np
import matplotlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w09_steps as W  # noqa: E402
from w09_steps import ORANGE, RUST, SLATE, GREY, DARK, LINE, BLUE  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Rectangle, FancyBboxPatch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from nosp_struct_schema import read_nospstruct  # noqa: E402
import nosp_hier_features as HF  # noqa: E402

REPO = W.REPO
O = os.path.join(REPO, "winning_ideas", "_output", "14_per_view_structure_selection", "full")
STRUCT = os.path.join(O, "02_select", "structures.nospstruct")
POSES = os.path.join(O, "01_poses", "poses.csv")
REPORT = os.path.join(O, "03_report", "structure_selection_bunny.md")
COL = {"tinybvh": "#64748B", "uniform-grid": ORANGE, "bvh-index": "#38BDF8", "flatbvh-sah": "#16A34A"}

ds = read_nospstruct(STRUCT)
names = [e["name"] for e in ds["entrants"]]
views = ds["views"]
comp = views["costs"]["composite"]
stat = views["costs"]["status"]
counted = [i for i, e in enumerate(ds["entrants"]) if e["status"] == 0 and e["name"] != "nosp-oracle"]
ok = stat[:, counted] == 0
assert ok.all()
glob = names.index("tinybvh")
assert int(np.argmin(comp[:, counted].mean(0))) == counted.index(glob)
win = views["winner"].astype(int)
best = comp[np.arange(len(views)), win]
assert np.allclose(best, comp[:, counted].min(1))
vdi = float((win != glob).mean())
gain = 1 - best.mean() / comp[:, glob].mean()
rep = open(REPORT, encoding="utf-8").read()
assert f"view-dependence index (share of views whose winner is not the global best): {vdi:.4f}" in rep
assert f"{100 * gain:.3f} %" in rep
share = {names[i]: float((win == i).mean()) for i in counted}
print(f"vdi {vdi:.4f}, gain {100 * gain:.3f} %, shares", {k: round(v, 4) for k, v in share.items() if v})

with open(POSES, newline="") as fh:
    P = list(csv.DictReader([ln for ln in fh if not ln.startswith("#")]))
az = np.array([float(p["azimuth_deg"]) for p in P])
el = np.array([float(p["elevation_deg"]) for p in P])
rad = np.array([float(p["radius"]) for p in P])
shells = np.unique(np.round(rad, 3))

# the pictured view: median per-view saving among the views another structure wins
per_view = 1 - best / comp[:, glob]
cand = sorted(np.flatnonzero(win != glob), key=lambda v: per_view[v])
view = int(cand[len(cand) // 2])
p = P[view]
shell = int(np.argmin(np.abs(shells - rad[view])))
print(f"view {view}: winner {names[win[view]]}, saving {100 * per_view[view]:.2f} %, shell {shell}")

sc = W.Scene()
eye = np.array([float(p["px"]), float(p["py"]), float(p["pz"])], np.float32) + sc.to_origin
tgt = np.array([float(p["tx"]), float(p["ty"]), float(p["tz"])], np.float32) + sc.to_origin
fwd = (tgt - eye) / np.linalg.norm(tgt - eye)
cam = HF.CameraFrame(position=eye.astype(np.float32), forward=fwd.astype(np.float32),
                     up=np.array([float(p["ux"]), float(p["uy"]), float(p["uz"])], np.float32), fovy=float(p["fovy"]))

# ---------------------------------------------------------------- figure ----------------------------------------------
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
fig = plt.figure(figsize=(16.0, 7.0))
over = fig.add_axes([0, 0, 1, 1])
over.set_xlim(0, 1)
over.set_ylim(0, 1)
over.axis("off")
npan, gap = 4, 0.012
PW = (1 - 0.012 - gap * (npan - 1) - 0.004) / npan
PX = [0.006 + i * (PW + gap) for i in range(npan)]
for i, x0 in enumerate(PX):
    over.add_patch(FancyBboxPatch((x0, 0.215), PW, 0.775, boxstyle="round,pad=0.0,rounding_size=0.010", fc="white",
                                  ec=LINE, lw=1.2))
    if i < npan - 1:
        over.annotate("", xy=(x0 + PW + gap + 0.001, 0.62), xytext=(x0 + PW - 0.003, 0.62),
                      arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))


def head(i, t, s):
    over.text(PX[i] + 0.008, 0.958, t, fontsize=13, fontweight="bold", color=DARK, va="center")
    over.text(PX[i] + 0.008, 0.922, s, fontsize=9.2, color=SLATE, va="center")


def body(i, y, lines):
    over.text(PX[i] + 0.008, y, "\n".join(lines), fontsize=10, color=DARK, va="top", linespacing=1.35)


# ---- 1: what the camera sees, with its rays
a = fig.add_axes([PX[0] + 0.012, 0.455, PW - 0.024, 0.445])
T = sc.tri.astype(np.float64)
xy, z = W.project(T.reshape(-1, 3), cam)
xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3)
keep = (z > 0.01).all(1)
nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-30)
r_, u_, f_ = W.view_basis(cam)
L = -f_ + 0.5 * u_ + 0.3 * r_
L /= np.linalg.norm(L)
shade = 0.45 + 0.55 * np.abs(nrm @ L)
idx = np.flatnonzero(keep)
order = idx[np.argsort(-z[idx].mean(1))]
col = np.clip(np.array(matplotlib.colors.to_rgb("#CBD5E1"))[None] * shade[order, None], 0, 1)
a.add_collection(PolyCollection(xy[order], facecolors=col, edgecolors=col, linewidths=0.15))
o, d = W.ray_grid(cam)
hit = W.penetrates(sc.lo, sc.hi, o, d)
g = (np.arange(64) + 0.5) / 64 * 2 - 1
gx, gy = np.meshgrid(g, -g)
gx, gy = gx.reshape(-1), gy.reshape(-1)
# crop to the mesh (every ray of the crop shown)
pv_ = xy[order].reshape(-1, 2)
c0, c1 = pv_.min(0), pv_.max(0)
ctr_, half = (c0 + c1) / 2, max(c1 - c0) / 2 * 1.45
crop = (np.abs(gx - ctr_[0]) <= half) & (np.abs(gy - ctr_[1]) <= half)
a.plot(gx[crop & hit], gy[crop & hit], ".", color=BLUE, ms=3.0, zorder=5)
a.plot(gx[crop & ~hit], gy[crop & ~hit], ".", color=GREY, ms=2.2, alpha=0.7, zorder=5)
a.add_patch(Rectangle(tuple(ctr_ - half), 2 * half, 2 * half, fill=False, ec=DARK, lw=1.0))
a.set_xlim(ctr_[0] - half * 1.02, ctr_[0] + half * 1.02)
a.set_ylim(ctr_[1] - half * 1.02, ctr_[1] + half * 1.02)
a.set_aspect("equal")
a.axis("off")
head(0, "1  One view, 4,096 rays", f"real bunny, view {view} of 6000")
body(0, 0.445, [f"Camera at {rad[view]:.3f} from the centre",
                f"(distance {shell + 1} of {len(shells)}), azimuth {az[view]:.0f} deg,",
                f"height {el[view]:.0f} deg. {int(hit.sum()):,} of 4,096 rays",
                "enter the mesh box."])
a.legend([Line2D([], [], marker=".", ls="", color=BLUE, ms=7), Line2D([], [], marker=".", ls="", color=GREY, ms=6),
          Line2D([], [], color=DARK, lw=1.0)], ["ray entering the box", "ray missing it", "crop of the image"],
         loc="upper center", bbox_to_anchor=(0.5, -0.37), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
         columnspacing=0.6)

# ---- 2: every structure's count for this view
a = fig.add_axes([PX[1] + 0.085, 0.470, PW - 0.100, 0.400])
order_s = sorted(counted, key=lambda i: comp[view, i])
vals = [comp[view, i] for i in order_s]
cols = [ORANGE if i == win[view] else ("#64748B" if i == glob else "#CBD5E1") for i in order_s]
a.barh(range(len(order_s)), vals, color=cols, ec=DARK, lw=0.5, height=0.66)
a.set_xscale("log")
a.set_yticks(range(len(order_s)))
a.set_yticklabels([names[i] for i in order_s], fontsize=9)
a.invert_yaxis()
for k, v in enumerate(vals):
    a.text(v * 1.08, k, f"{v / 1e3:,.1f} k", va="center", fontsize=9)
a.set_xlim(min(vals) * 0.6, max(vals) * 6)
a.set_xlabel("counted cost, this view (log)", fontsize=9)
a.tick_params(axis="x", labelsize=9)
for s in ("top", "right"):
    a.spines[s].set_visible(False)
wv = comp[view, win[view]]
head(1, "2  Count every structure", f"same rays, {len(counted)} structures that could be counted")
body(1, 0.392, [f"Winner here: {names[win[view]]}, {100 * per_view[view]:.1f} % under",
                "tinybvh, the best on average. Octree,",
                "kd-tree and quadtree could not be",
                "counted (stated in the run's report)."])
over.add_artist(over.legend([Rectangle((0, 0), 1, 1, fc=ORANGE), Rectangle((0, 0), 1, 1, fc="#64748B")],
                             ["this view's winner", "best on average (tinybvh)"], loc="upper left",
                             bbox_to_anchor=(PX[1] + 0.004, 0.262), ncol=2, columnspacing=0.8, fontsize=9,
                             frameon=False, handlelength=1.1))

# ---- 3: all 6000 views, coloured by winner
a = fig.add_axes([PX[2] + 0.040, 0.500, PW - 0.052, 0.370])
for i in counted:
    m = win == i
    if m.any():
        a.scatter(az[m], el[m], s=2.0, color=COL.get(names[i], GREY), linewidths=0)
a.plot(az[view], el[view], marker="*", ms=15, color="white", mec=DARK, mew=1.2)
a.set_xlim(0, 360)
a.set_ylim(-90, 90)
a.set_xticks([0, 90, 180, 270, 360])
a.set_yticks([-90, -45, 0, 45, 90])
a.set_xlabel("camera azimuth (deg)", fontsize=9)
a.set_ylabel("camera height (deg)", fontsize=9)
a.tick_params(labelsize=9)
head(2, "3  Repeat on 6000 views", f"{len(shells)} distances x 1000 directions, all counted")
body(2, 0.405, [f"Winner shares: tinybvh {100 * share['tinybvh']:.1f} %,",
                f"uniform grid {100 * share['uniform-grid']:.1f} %, bvh-index "
                f"{100 * share['bvh-index']:.1f} %,",
                f"flatbvh-sah {100 * share['flatbvh-sah']:.1f} %."])
over.legend([Line2D([], [], marker="o", ls="", color=COL[k], ms=6) for k in COL] +
         [Line2D([], [], marker="*", ls="", mfc="white", mec=DARK, ms=11)],
         ["tinybvh", "uniform grid", "bvh-index", "flatbvh-sah", "panel 1's view"], loc="upper left",
         bbox_to_anchor=(PX[2] + 0.004, 0.300), fontsize=9, frameon=False, ncol=3, handlelength=0.8, columnspacing=0.6)

# ---- 4: what per-view choice could give
a = fig.add_axes([PX[3] + 0.040, 0.500, PW - 0.052, 0.370])
pv = 100 * per_view
a.hist(pv[win == glob], bins=np.arange(0, 41, 1.0), color="#64748B", label="tinybvh wins (0 %)")
a.hist(pv[win != glob], bins=np.arange(0, 41, 1.0), color=ORANGE, alpha=0.9, label="another wins")
a.axvline(100 * gain, color=RUST, lw=1.6, ls=(0, (4, 2)))
a.text(100 * gain + 0.8, a.get_ylim()[1] * 0.45, f"mean cost cut\n{100 * gain:.1f} %", color=RUST, fontsize=9.5)
a.set_xlabel("per-view saving of the view's best vs tinybvh (%)", fontsize=9)
a.set_ylabel("views", fontsize=9)
a.tick_params(labelsize=9)
for s in ("top", "right"):
    a.spines[s].set_visible(False)
head(3, "4  What a per-view pick gives", "an after-the-fact best, no picker built")
body(3, 0.380, [f"Another structure wins on {100 * vdi:.1f} % of",
                f"views; picking the best for every view",
                f"cuts mean cost {100 * gain:.1f} % below tinybvh.",
                "Counted, not timed."])
a.legend(loc="upper right", fontsize=9, frameon=False, handlelength=1.1)

rec_line = (f"Per view: every structure is built once and the same 4,096 rays are counted through each (cost = 1 x node "
            f"tests + 1.2 x triangle tests). Recorded (re-run 2026-11-07, PASS 9/11 on its structural gate): another "
            f"structure wins on about 40 % of views (view-dependence index 0.3955) and picking per view could cut cost "
            f"by about 6 % (oracle gain 5.693 %); an after-the-fact best measured in-sample, never timed; one mesh.")
SOURCE = (f"Source: {W.rel(STRUCT)} (per view x structure costs and winners; shares, index and gain re-derived and "
          f"checked against {W.rel(REPORT)}); cameras from {W.rel(POSES)}; mesh {W.rel(W.MESH_PATH)}; status of each "
          f"structure from 02_select/entrants.csv; result from winning_ideas/14_per_view_structure_selection/"
          f"GRADUATION.md. View picked: the median per-view saving among the {len(cand)} views another structure wins. "
          f"Panel 1 draws the bunny in matplotlib from that camera with its ray grid cropped to the mesh; panel 3 "
          f"plots direction only (the {len(shells)} distances overlap); nosp-oracle (a per-view reference) is left out "
          f"as the run does; nothing is schematic.")
over.text(0.006, 0.200, "\n".join(textwrap.wrap(rec_line, 200)), fontsize=10, color=DARK, va="top", linespacing=1.35)
over.text(0.006, 0.118, "\n".join(textwrap.wrap(SOURCE, 265)), fontsize=7, color=SLATE, va="top", linespacing=1.3)
OUT = os.path.normpath(os.path.join(HERE, "..", "w14_steps.png"))
fig.savefig(OUT, dpi=220, facecolor="white")
plt.close(fig)
print("wrote", OUT)
