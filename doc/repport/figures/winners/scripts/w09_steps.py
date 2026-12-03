"""Steps figure for winner 09 (recursive node-wise predictor): one row of 4 panels, one state of the method each,
on the real bunny and the real trained model, for one held-out view.

  (1) the real bunny from the held-out camera, the root box (the scene box) and the camera's rays;
  (2) level 1: the model's root split vs the simple split rule's (longest axis, middle), with the triangles on each side;
  (3) level 2: the model splits each child again (the same shared step, run once on the level's batch), vs the rule's;
  (4) the counted cost of both trees over this view's 64 x 64 rays: box tests + 1.2 x triangle tests, per leaf.

The trees are re-done here in numpy + onnxruntime the way tools/bench/recursive_eval.cpp does (ExpandTree, SplitNode,
FillNodeRow, RecursiveTreeCost; the features with tools/training/nosp_hier_features.py), with the frozen seed-1337
model.onnx. The script asserts that its recomputed costs equal the costs the run recorded in 05_eval/rows.json for this
view (model tree and simple-rule tree), so the pictured splits are the ones that were measured.

Data (read, never written):
  mesh      external/3d/bunny.obj.txt
  views     <out>/02_hier-datagen/trees.hier (camera pose and footprint per view)
  model     <out>/04_train/seed1337/model.onnx, held-out views from run.json
  costs     <out>/05_eval/rows.json (per held-out view: model, simple rule, depth-1), gate_summary.md
  record    winning_ideas/09_recursive_node_wise_predictor/GRADUATION.md (0.9367 / 0.9344 / 0.9322)

The functions are imported by w59_steps.py (the repeat on 1024 views), so the figure code runs only under __main__.
Writes doc/repport/figures/winners/w09_steps.png.
"""
import json
import os
import sys
import textwrap

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Rectangle, FancyBboxPatch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.legend_handler import HandlerTuple  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
sys.path.insert(0, os.path.join(REPO, "tools", "training"))
from paperstyle import ORANGE, RUST, SLATE, GREY, DARK, GREEN, LINE  # noqa: E402
import nosp_hier_features as HF  # noqa: E402
from nosp_hier_schema import load_hier_dataset  # noqa: E402

MESH_PATH = os.path.join(REPO, "external", "3d", "bunny.obj.txt")
CT, CI, RAYS, NEAR, FAR = 1.0, 1.2, 64, 0.01, 1000.0
BLUE = "#38BDF8"
AX = "xyz"


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


# ---------------------------------------------------------------- scene, camera, rays (recursive_eval.cpp) ----------
class Scene:
    def __init__(self, mesh_path=MESH_PATH):
        mesh = HF.load_obj_mesh(mesh_path)
        tri = mesh.triangles.astype(np.float32)
        lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
        centre = ((lo + hi) * np.float32(0.5)).astype(np.float32)
        self.to_origin = (-centre).astype(np.float32)
        self.tri = (tri + self.to_origin).astype(np.float32)            # scene-centred, float32 as in C++
        self.lo = (lo + self.to_origin).astype(np.float32)
        self.hi = (hi + self.to_origin).astype(np.float32)
        d = self.hi.astype(np.float64) - self.lo.astype(np.float64)
        self.radius = float(np.float32(0.5 * np.sqrt((d * d).sum())))
        self.volume = float(np.float32(np.prod((self.hi - self.lo).astype(np.float32))))
        self.cent = (self.tri.astype(np.float64).sum(1) / 3.0).astype(np.float32)
        self.n = len(self.tri)


def camera_of(view, scene):
    cam = HF.camera_from_pose_record(view["pose"])
    pos = (cam.position + scene.to_origin).astype(np.float32)
    return HF.CameraFrame(position=pos, forward=cam.forward, up=cam.up, fovy=cam.fovy)


def ray_grid(cam, m=RAYS):
    """ViewpointMetricProfiler::GenerateRayGrid, jitter seed 0, aspect 1: origin on the near plane, unit direction."""
    f = cam.forward.astype(np.float64)
    f /= np.linalg.norm(f)
    r = np.cross(f, cam.up.astype(np.float64))
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    th = np.tan(np.radians(cam.fovy) / 2)
    i = (np.arange(m) + 0.5) / m * 2 - 1
    uu, vv = np.meshgrid(i, -i)                      # row j = 0 at the top (v = +1)
    d = f[None, None] + uu[..., None] * th * r + vv[..., None] * th * u
    d = d.reshape(-1, 3)
    o = cam.position.astype(np.float64) + d * NEAR
    d = d / np.linalg.norm(d, axis=1, keepdims=True)
    return o.astype(np.float32), d.astype(np.float32)


def penetrates(lo, hi, o, d):
    """RayPenetratesBox, vectorised (float32 slab test, t in [0, 1e30], inside origin counts)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        inv = (np.float32(1.0) / d).astype(np.float32)
        t1 = ((lo[None] - o) * inv).astype(np.float32)
        t2 = ((hi[None] - o) * inv).astype(np.float32)
    tmin = np.maximum(np.minimum(t1, t2), 0).max(1)
    tmax = np.minimum(np.maximum(t1, t2), np.float32(1e30)).min(1)
    ok = tmin <= tmax
    par = d == 0
    if par.any():
        inside = (o >= lo[None]) & (o <= hi[None])
        ok &= ~(par & ~inside).any(1)
    return ok


class Node:
    def __init__(self, lo, hi, tris, rays, depth, parent=-1, slot=0):
        self.lo, self.hi, self.tris, self.rays = lo, hi, tris, rays
        self.depth, self.parent, self.slot = depth, parent, slot
        self.split = None
        self.kids = None


def split_node(scene, rays_o, rays_d, node, axis, t):
    """SplitNode: classify by centroid against the plane at t in the node's own bounds (h >= 0 = left), tight boxes,
    the node's rays filtered to each child box. None for a one-sided split."""
    b0, b1 = float(node.lo[axis]), float(node.hi[axis])
    plane = np.float32(np.float64(b0) + np.float64(t) * (np.float64(b1) - np.float64(b0)))
    left = (scene.cent[node.tris, axis] - plane) >= np.float32(0)
    if left.sum() == 0 or left.all():
        return None
    out = []
    for side in (left, ~left):
        ti = node.tris[side]
        v = scene.tri[ti].reshape(-1, 3)
        lo, hi = v.min(0), v.max(0)
        ri = node.rays[penetrates(lo, hi, rays_o[node.rays], rays_d[node.rays])]
        out.append(Node(lo, hi, ti, ri, node.depth + 1))
    return out, float(plane)


def features(scene, cam, node, n_rays):
    f = HF.node_feature_vector(scene.tri[node.tris], node.lo, node.hi, cam, np.zeros(3, np.float32), scene.radius,
                               scene.volume, node.depth, len(node.rays), n_rays, max_depth=4)
    return f


def model_step(sess, scene, cam, cam_vec, rows, n_rays):
    N = 15
    nf = np.zeros((N, 24), np.float32)
    cf = np.repeat(cam_vec[None], N, 0).astype(np.float32)
    par = np.full(N, -1, np.int64)
    for i, nd in enumerate(rows):
        nf[i] = features(scene, cam, nd, n_rays)
        par[i] = nd.parent
    lg, tt, lf = sess.run(None, {"node_features": nf, "camera_features": cf, "parent_index": par})
    out = []
    for i in range(len(rows)):
        if lf[i, 0] >= 0.5:
            out.append((-1, 0.5))
        else:
            out.append((int(np.argmax(lg[i])), float(min(max(tt[i, 0], 0.0), 1.0))))
    return out, lg[:len(rows)]


def expand(scene, cam, rays_o, rays_d, levels, step):
    """ExpandTree: decide the frontier, split it, repeat. Returns the rows (root first) with their splits."""
    root = Node(scene.lo.copy(), scene.hi.copy(), np.arange(scene.n), np.arange(len(rays_o)), 0)
    rows, frontier = [root], [0]
    for level in range(levels):
        if not frontier:
            break
        dec = step(rows, frontier)
        nxt = []
        for r in frontier:
            ax, t = dec[r]
            if ax < 0:
                continue
            res = split_node(scene, rays_o, rays_d, rows[r], ax, t)
            if res is None:
                continue
            kids, plane = res
            rows[r].split = (ax, t, plane)
            ids = []
            for k, ch in enumerate(kids):
                ch.parent = r
                ch.slot = 2 * rows[r].slot + 1 + k
                ids.append(len(rows))
                rows.append(ch)
            rows[r].kids = ids
            if level + 1 < levels:
                nxt += ids
        frontier = nxt
    return rows


def tree_cost(scene, rays_o, rays_d, rows):
    """RecursiveTreeCost: ct per ray for the root pop, then per split 2 ct per penetrating ray, per leaf ci |T| |R|.
    Returns the total and the per-leaf (triangles, rays, cost) list."""
    root_rays = np.flatnonzero(penetrates(scene.lo, scene.hi, rays_o, rays_d))
    leaves = []

    def walk(i, rays):
        nd = rows[i]
        if nd.kids is None:
            c = CI * len(nd.tris) * len(rays)
            leaves.append((i, len(nd.tris), len(rays), c))
            return c
        tot = CT * 2 * len(rays)
        for k in nd.kids:
            ch = rows[k]
            sub = rays[penetrates(ch.lo, ch.hi, rays_o[rays], rays_d[rays])]
            tot += walk(k, sub)
        return tot

    box_root = CT * len(rays_o)
    total = box_root + walk(0, root_rays)
    return total, leaves, len(root_rays)


def heuristic_step(rows, frontier):
    out = {}
    for r in frontier:
        ext = rows[r].hi - rows[r].lo
        out[r] = (int(np.argmax(ext)), 0.5)          # ties keep the lowest axis
    return out


def build_view(out_dir, seed, view, scene=None, hier=None):
    """Both depth-2 trees for one view, with their recomputed costs and the recorded ones."""
    import onnxruntime as ort
    scene = scene or Scene()
    if hier is None:
        hier = load_hier_dataset(os.path.join(out_dir, "02_hier-datagen", "trees.hier"))
    _, views, _ = hier
    v = views[view]
    cam = camera_of(v, scene)
    o, d = ray_grid(cam)
    cam_vec = HF.camera_feature_vector(cam, np.zeros(3, np.float32), scene.radius, float(v["footprint"]))
    sess = ort.InferenceSession(os.path.join(out_dir, "04_train", f"seed{seed}", "model.onnx"),
                                providers=["CPUExecutionProvider"])
    logits = {}

    def mstep(rows, frontier):
        dec, lg = model_step(sess, scene, cam, cam_vec, rows, len(o))
        for r in frontier:
            logits[r] = lg[r]
        return {r: dec[r] for r in frontier}

    model_rows = expand(scene, cam, o, d, 2, mstep)
    heur_rows = expand(scene, cam, o, d, 2, heuristic_step)
    d1_rows = expand(scene, cam, o, d, 1, mstep)
    return dict(scene=scene, cam=cam, rays=(o, d), model=model_rows, heur=heur_rows, d1=d1_rows, logits=logits,
                cost_model=tree_cost(scene, o, d, model_rows), cost_heur=tree_cost(scene, o, d, heur_rows),
                cost_d1=tree_cost(scene, o, d, d1_rows))


def pick_view(rows_json, seed):
    """The held-out view with the median model / simple-rule cost ratio for this seed (seed 1337 by default)."""
    rows = [r for r in json.load(open(rows_json))["rows"] if r["run_dir"].rstrip("\\/").endswith(f"seed{seed}")]
    rows.sort(key=lambda r: r["cost_levels"] / r["cost_heuristic"])
    return rows[len(rows) // 2], rows


# ---------------------------------------------------------------- drawing helpers ----------------------------------
def view_basis(cam):
    f = cam.forward.astype(np.float64)
    f /= np.linalg.norm(f)
    r = np.cross(f, cam.up.astype(np.float64))
    r /= np.linalg.norm(r)
    return r, np.cross(r, f), f


def project(P, cam):
    r, u, f = view_basis(cam)
    dd = P - cam.position.astype(np.float64)
    z = dd @ f
    s = 1.0 / np.tan(np.radians(cam.fovy) / 2)
    return np.stack([(dd @ r) * s / z, (dd @ u) * s / z], -1), z


def draw_mesh(ax, scene, cam, tri_rgb, light_dir=None, zorder=1, alpha=1.0):
    T = scene.tri.astype(np.float64)
    xy, z = project(T.reshape(-1, 3), cam)
    xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
    nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-30)
    r, u, f = view_basis(cam)
    L = -f + 0.5 * u + 0.3 * r
    L /= np.linalg.norm(L)
    shade = 0.45 + 0.55 * np.abs(nrm @ L)
    order = np.argsort(-z)
    cols = np.clip(tri_rgb * shade[:, None], 0, 1)[order]
    pc = PolyCollection(xy[order], facecolors=cols, edgecolors=cols, linewidths=0.15, zorder=zorder, alpha=alpha)
    ax.add_collection(pc)
    return xy


def box_edges(lo, hi):
    c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], np.float64)
    E = [(0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3), (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7)]
    return c, E


def draw_box(ax, cam, lo, hi, **kw):
    c, E = box_edges(lo, hi)
    xy, _ = project(c, cam)
    for a, b in E:
        ax.plot([xy[a, 0], xy[b, 0]], [xy[a, 1], xy[b, 1]], **kw)


def plane_quad(lo, hi, axis, plane):
    a1, a2 = [k for k in range(3) if k != axis]
    q = np.zeros((4, 3))
    q[:, axis] = plane
    for i, (s1, s2) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        q[i, a1] = (lo, hi)[s1][a1]
        q[i, a2] = (lo, hi)[s2][a2]
    return q


def draw_plane(ax, cam, lo, hi, axis, plane, color, ls="-", lw=1.8, fill=0.18, z=6):
    q = plane_quad(lo, hi, axis, plane)
    xy, _ = project(q, cam)
    ax.fill(xy[:, 0], xy[:, 1], color=color, alpha=fill, zorder=z, lw=0)
    ax.plot(np.r_[xy[:, 0], xy[0, 0]], np.r_[xy[:, 1], xy[0, 1]], color=color, ls=ls, lw=lw, zorder=z + 1)


def fit(ax, xy, pad=0.08):
    p = xy.reshape(-1, 2)
    lo, hi = p.min(0), p.max(0)
    c, h = (lo + hi) / 2, (hi - lo).max() / 2 * (1 + pad)
    ax.set_xlim(c[0] - h, c[0] + h)
    ax.set_ylim(c[1] - h, c[1] + h)
    ax.set_aspect("equal")
    ax.axis("off")


LEAF_COLS = ["#FDBA74", "#93C5FD", "#86EFAC", "#F9A8D4"]
SIDE_COLS = ["#FDBA74", "#93C5FD"]


def leaf_colour(scene, rows):
    rgb = np.tile(matplotlib.colors.to_rgb("#E5E7EB"), (scene.n, 1))
    leaves = [i for i, nd in enumerate(rows) if nd.kids is None]
    for k, i in enumerate(leaves):
        rgb[rows[i].tris] = matplotlib.colors.to_rgb(LEAF_COLS[k % 4])
    return rgb, leaves


def level1_colour(scene, rows):
    rgb = np.tile(matplotlib.colors.to_rgb("#E5E7EB"), (scene.n, 1))
    if rows[0].kids:
        for k, i in enumerate(rows[0].kids):
            rgb[rows[i].tris] = matplotlib.colors.to_rgb(SIDE_COLS[k])
    return rgb


def split_text(nd):
    if nd.split is None:
        return "leaf"
    ax, t, _ = nd.split
    return f"{AX[ax]} at {t:.2f}"


# ---------------------------------------------------------------- the strip ----------------------------------------
def make_strip(B, out_png, title_note, sub1, rec_line, source, extra_panel=None, seed=1337, view=0, rec=None):
    """Draws the 4 (or 5 with extra_panel) panels. B = build_view result; rec = the recorded rows.json row."""
    scene, cam = B["scene"], B["cam"]
    o, d = B["rays"]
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
    PY0, PY1 = 0.215, 0.990
    for i, x0 in enumerate(PX):
        over.add_patch(FancyBboxPatch((x0, PY0), PW, PY1 - PY0, boxstyle="round,pad=0.0,rounding_size=0.010",
                                      fc="white", ec=LINE, lw=1.2))
        if i < npan - 1:
            over.annotate("", xy=(x0 + PW + gap + 0.001, 0.62), xytext=(x0 + PW - 0.003, 0.62),
                          arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))

    def head(i, t, s):
        over.text(PX[i] + 0.008, 0.958, t, fontsize=13, fontweight="bold", color=DARK, va="center")
        over.text(PX[i] + 0.008, 0.922, s, fontsize=9.2, color=SLATE, va="center")

    def body(i, y, lines):
        over.text(PX[i] + 0.008, y, "\n".join(lines), fontsize=10, color=DARK, va="top", linespacing=1.35)

    m, h = B["model"], B["heur"]
    cm, ch, c1 = B["cost_model"][0], B["cost_heur"][0], B["cost_d1"][0]
    img_box = lambda i: [PX[i] + 0.006, 0.455, PW - 0.012, 0.445]  # noqa: E731

    # ---- 1: the bunny, its root box and the rays
    a = fig.add_axes(img_box(0))
    xy = draw_mesh(a, scene, cam, np.tile(matplotlib.colors.to_rgb("#CBD5E1"), (scene.n, 1)))
    draw_box(a, cam, scene.lo, scene.hi, color=DARK, lw=1.3, zorder=5)
    hit = penetrates(scene.lo, scene.hi, o, d)
    ox = (np.arange(RAYS) + 0.5) / RAYS * 2 - 1
    gx, gy = np.meshgrid(ox, -ox)
    gx, gy = gx.reshape(-1), gy.reshape(-1)
    sel = (np.arange(RAYS * RAYS).reshape(RAYS, RAYS)[::4, ::4]).reshape(-1)
    a.plot(gx[sel][hit[sel]], gy[sel][hit[sel]], ".", color=BLUE, ms=2.2, zorder=8)
    a.plot(gx[sel][~hit[sel]], gy[sel][~hit[sel]], ".", color=GREY, ms=1.6, zorder=8, alpha=0.6)
    fit(a, np.r_[xy.reshape(-1, 2), project(box_edges(scene.lo, scene.hi)[0], cam)[0]], 0.05)
    head(0, "1  Root: one box", sub1)
    body(0, 0.445, [f"{scene.n:,} triangles in one box.",
                    f"64 x 64 = {len(o):,} rays; {int(hit.sum()):,} enter it.",
                    "No split yet: every entering ray",
                    "would test every triangle."])
    a.legend([Line2D([], [], color=DARK, lw=1.3), Line2D([], [], marker=".", ls="", color=BLUE, ms=7),
              Line2D([], [], marker=".", ls="", color=GREY, ms=6)],
             ["root box", "entering ray (1 in 16)", "missing ray"],
             loc="upper center", bbox_to_anchor=(0.5, -0.37), fontsize=9, frameon=False, handlelength=1.3, ncol=2,
             columnspacing=0.8)

    # ---- 2: level 1, model vs rule
    a = fig.add_axes(img_box(1))
    xy = draw_mesh(a, scene, cam, level1_colour(scene, m))
    draw_box(a, cam, scene.lo, scene.hi, color=GREY, lw=0.9, zorder=5)
    if h[0].split:
        draw_plane(a, cam, scene.lo, scene.hi, h[0].split[0], h[0].split[2], GREY, ls=(0, (4, 2)), lw=1.6, fill=0.0)
    if m[0].split:
        draw_plane(a, cam, scene.lo, scene.hi, m[0].split[0], m[0].split[2], ORANGE, lw=2.0, fill=0.20)
    fit(a, np.r_[xy.reshape(-1, 2), project(box_edges(scene.lo, scene.hi)[0], cam)[0]], 0.05)
    lg = B["logits"].get(0)
    pr = np.exp(lg - lg.max()) / np.exp(lg - lg.max()).sum() if lg is not None else None
    kids = m[0].kids or []
    nl = [len(m[k].tris) for k in kids]
    hk = [len(h[k].tris) for k in (h[0].kids or [])]
    head(1, "2  Split the root", "level 1: one model run (1 node)")
    body(1, 0.445, [f"Model: {split_text(m[0])}, sides {nl[0]:,} / {nl[1]:,}",
                    f"(axis scores x {pr[0]:.2f}, y {pr[1]:.2f}, z {pr[2]:.2f})",
                    "Simple split rule: longest axis,",
                    f"{split_text(h[0])}, sides {hk[0]:,} / {hk[1]:,}."])
    a.legend([Rectangle((0, 0), 1, 1, fc=SIDE_COLS[0]), Rectangle((0, 0), 1, 1, fc=SIDE_COLS[1]),
              Line2D([], [], color=ORANGE, lw=2.0), Line2D([], [], color=GREY, lw=1.6, ls=(0, (4, 2)))],
             ["model's side 1", "model's side 2", "model's split plane", "simple rule's plane"],
             loc="upper center", bbox_to_anchor=(0.5, -0.37), fontsize=9, frameon=False, ncol=2, handlelength=1.3,
             columnspacing=0.8)

    # ---- 3: level 2
    a = fig.add_axes(img_box(2))
    rgb, leaves = leaf_colour(scene, m)
    xy = draw_mesh(a, scene, cam, rgb)
    for k in kids:
        draw_box(a, cam, m[k].lo, m[k].hi, color=DARK, lw=0.9, zorder=5)
        if m[k].split:
            draw_plane(a, cam, m[k].lo, m[k].hi, m[k].split[0], m[k].split[2], ORANGE, lw=1.8, fill=0.18)
    for k in (h[0].kids or []):
        if h[k].split:
            draw_plane(a, cam, h[k].lo, h[k].hi, h[k].split[0], h[k].split[2], GREY, ls=(0, (4, 2)), lw=1.3,
                       fill=0.0)
    fit(a, np.r_[xy.reshape(-1, 2), project(box_edges(scene.lo, scene.hi)[0], cam)[0]], 0.05)
    lines = []
    for n_, k in enumerate(kids):
        hs = h[(h[0].kids or [None, None])[n_]] if h[0].kids else None
        lines.append(f"Side {n_ + 1}: model {split_text(m[k])}" + (f", rule {split_text(hs)}" if hs else ""))
    lt = [len(m[i].tris) for i in leaves]
    nr_of = {i: nr for i, nt, nr, c in B["cost_model"][1]}
    pairs = [f"{len(m[i].tris):,} x {nr_of[i]:,}" for i in leaves]
    lines.append("Leaves, triangles x rays entering:")
    lines.append(", ".join(pairs[:2]) + ",")
    lines.append(", ".join(pairs[2:]) + ".")
    head(2, "3  Split each side", "level 2: one more run (both children)")
    body(2, 0.445, lines)
    a.legend([tuple(Rectangle((0, 0), 1, 1, fc=c) for c in LEAF_COLS[:len(leaves)])]
             + [Line2D([], [], color=DARK, lw=0.9), Line2D([], [], color=ORANGE, lw=1.8),
                Line2D([], [], color=GREY, lw=1.3, ls=(0, (4, 2)))],
             [f"leaves 1 to {len(leaves)}", "child box", "model's plane", "simple rule's plane"],
             handler_map={tuple: HandlerTuple(ndivide=None, pad=0)},
             loc="upper center", bbox_to_anchor=(0.5, -0.37), fontsize=9, frameon=False, ncol=2, handlelength=1.1,
             columnspacing=0.6)

    # ---- 4: the counted cost
    a = fig.add_axes([PX[3] + 0.030, 0.515, PW - 0.045, 0.355])
    names = ["depth 1\n(model)", "simple\nrule", "model"]
    vals = [c1, ch, cm]
    leaf_col_of = {i: LEAF_COLS[k % 4] for k, i in enumerate(leaves)}
    xs = np.arange(3)
    box_parts = []
    for x, (key, total) in enumerate((("cost_d1", c1), ("cost_heur", ch), ("cost_model", cm))):
        lv = B[key][1]
        bottom = 0.0
        for n_, (i, nt, nr, c) in enumerate(lv):
            col = leaf_col_of[i] if key == "cost_model" else ("#CBD5E1" if n_ % 2 == 0 else "#94A3B8")
            a.bar(x, c / 1e6, bottom=bottom, color=col, ec="white", lw=0.8, width=0.62)
            bottom += c / 1e6
        box_parts.append(total - sum(l_[3] for l_ in lv))
        a.bar(x, (total / 1e6) - bottom, bottom=bottom, color=DARK, width=0.62)
    for x, v in zip(xs, vals):
        a.text(x, v / 1e6 + max(vals) / 1e6 * 0.02, f"{v / 1e6:.2f} M", ha="center", va="bottom", fontsize=9.5,
               color=DARK, fontweight="bold" if x == 2 else None)
    a.set_xticks(xs)
    a.set_xticklabels(names, fontsize=9)
    a.set_ylabel("counted cost (millions)", fontsize=9)
    a.tick_params(labelsize=9)
    a.set_ylim(0, max(vals) / 1e6 * 1.62)
    for s in ("top", "right"):
        a.spines[s].set_visible(False)
    head(3, "4  Count the cost", "this view's 4,096 rays, each tree")
    body(3, 0.405, [f"Model / simple rule: {cm / ch:.3f} ({100 * (1 - cm / ch):.1f} %",
                    f"cheaper); depth 2 / depth 1: {cm / c1:.3f}.",
                    "Leaf cost = 1.2 x triangles x rays;",
                    f"box tests only {box_parts[2] / 1e3:.0f} k (dark cap).",
                    "Counted, not timed."])
    a.legend([Rectangle((0, 0), 1, 1, fc=LEAF_COLS[0]), Rectangle((0, 0), 1, 1, fc="#CBD5E1"),
              Rectangle((0, 0), 1, 1, fc=DARK)],
             ["model's leaves (as panel 3)", "other trees' leaves", "box tests"],
             loc="upper right", fontsize=9, frameon=False, handlelength=1.1)

    if extra_panel:
        extra_panel(fig, over, PX[4], PW, head, body)

    over.text(0.006, 0.200, "\n".join(textwrap.wrap(rec_line, 200)), fontsize=10, color=DARK, va="top",
              linespacing=1.35)
    over.text(0.006, 0.118, "\n".join(textwrap.wrap(source, 265)), fontsize=7, color=SLATE, va="top",
              linespacing=1.3)
    fig.savefig(out_png, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out_png)


def check_recorded(B, rec):
    cm, ch, c1 = B["cost_model"][0], B["cost_heur"][0], B["cost_d1"][0]
    for name, mine, theirs in (("model", cm, rec["cost_levels"]), ("simple rule", ch, rec["cost_heuristic"]),
                               ("depth 1", c1, rec["cost_baseline"])):
        gap = abs(mine - theirs) / theirs
        print(f"  {name}: recomputed {mine:,.1f}, recorded {theirs:,.1f}, gap {100 * gap:.4f} %")
        assert gap < 1e-3, f"{name} cost differs from rows.json"


if __name__ == "__main__":
    OUT_DIR = os.path.join(REPO, "winning_ideas", "_output", "09_recursive_node_wise_predictor", "full")
    SEED = 1337
    rows_json = os.path.join(OUT_DIR, "05_eval", "rows.json")
    rec, all_rows = pick_view(rows_json, SEED)
    VIEW = int(rec["view"])
    print(f"picked view {VIEW}: ratio vs rule {rec['cost_levels'] / rec['cost_heuristic']:.4f}")
    B = build_view(OUT_DIR, SEED, VIEW)
    check_recorded(B, rec)
    rat = sorted(r["cost_levels"] / r["cost_heuristic"] for r in all_rows)
    better = sum(x < 1 for x in rat)
    rec_line = (f"Per view: two model runs (one per level, {len(all_rows)} held-out views, seed {SEED}: model cheaper "
                f"than the simple split rule on {better} of {len(all_rows)}). Recorded (full run 2026-11-05, 60 "
                f"held-out views per seed): pooled model / simple-rule cost 0.9367 / 0.9344 / 0.9322 for seeds "
                f"1337 / 42 / 7, about 6 to 7 % cheaper trees than the simple split rule (counted). The rule is weak; one "
                f"mesh. The model's 4-level run took 304 us at p99, over its 200 us budget.")
    SOURCE = (f"Source: mesh {rel(MESH_PATH)}; camera and footprint of view {VIEW} from "
              f"{rel(os.path.join(OUT_DIR, '02_hier-datagen', 'trees.hier'))}; model "
              f"{rel(os.path.join(OUT_DIR, '04_train', 'seed1337', 'model.onnx'))} run with onnxruntime; trees, rays and "
              f"cost re-done in numpy as tools/bench/recursive_eval.cpp does (features from "
              f"tools/training/nosp_hier_features.py) and checked equal to the costs recorded for this view in "
              f"{rel(rows_json)} (model, simple rule and depth 1, within 0.1 %); result from "
              f"winning_ideas/09_recursive_node_wise_predictor/GRADUATION.md and 06_summary/gate_summary.md. View "
              f"picked: the median model / simple-rule ratio among seed {SEED}'s held-out views. Mesh drawn in "
              f"matplotlib (painter's order, every triangle); the ray dots in panel 1 are the screen grid (1 in 16), "
              f"the rest is real.")
    make_strip(B, os.path.normpath(os.path.join(HERE, "..", "w09_steps.png")), "",
               f"real bunny, held-out view {VIEW} (seed {SEED})", rec_line, SOURCE, rec=rec)
