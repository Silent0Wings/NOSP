"""Steps figure for winner 75 (a per-view root split over bvh-index): one row of 4 panels, one state of the method each,
on the real bunny and the recorded counted costs.

  (1) the real bunny with the 153 axis planes of its box (51 per axis), usable or rejected, and one plane's two sides;
  (2) the recorded cost table: 1440 views x 153 joined trees, each cell = counted cost / plain bvh-index cost;
  (3) three real held-out views: the plane the lookup picks, drawn on the mesh, with that view's counted cost against
      the plain bvh-index tree and the default SAH tree;
  (4) the pooled result on the bunny's 216 held-out views and on all 9 meshes of the run.

Data (read, never written):
  mesh        external/3d/bunny.obj.txt (the tools' canonical bunny, 4968 triangles)
  planes      winning_ideas/_output/75_root_split_bvh_index/full/02_measure/bunny/x75_planes.csv (axis, offset, status,
              side counts; the side counts are re-done here by triangle centroid and checked)
  costs       winning_ideas/_output/75_root_split_bvh_index/full/02_measure/bunny/joined.npz (joined-tree costs, +inf where
              rejected, and the plain bvh-index cost per view)
  poses       playground/_output/72_baseline_panel/full/02_measure/bunny/poses.csv (idea 72's 1440 views)
  dataset     idea 72's bunny dataset via idea 73's bar_core.load_mesh (default SAH cost, cap split), and the picks re-done
              with idea 76's knn_core.fit_predict at the recorded k, beta, lam; checked to give the recorded ratios
  record      winning_ideas/_output/75_root_split_bvh_index/full/03_score/scores.json, 04_summary/gate_summary.md,
              winning_ideas/75_root_split_bvh_index/GRADUATION.md

The helper functions (mesh loading, painter's draw, plane outlines) are also used by w081_steps.py and w191_steps.py.

Writes doc/repport/figures/winners/w075_steps.png (220 dpi).
"""
import csv
import json
import os
import sys
import textwrap

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Rectangle, FancyBboxPatch, Polygon  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
from paperstyle import ORANGE, LIGHT, RUST, SLATE, GREY, DARK, PALE, PEACH, GREEN, RED, LINE  # noqa: E402,F401

LOW_RGB = np.array(matplotlib.colors.to_rgb("#93C5FD"))   # low side of the root plane
HIGH_RGB = np.array(matplotlib.colors.to_rgb("#FDBA74"))  # high side
MESH_RGB = np.array(matplotlib.colors.to_rgb("#CBD5E1"))
STEPS = 50  # AxisFamily: 3 axes x (50 + 1) offsets = 153 planes


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


# ---------------------------------------------------------------- shared helpers ---------------------------------------
def load_obj(path):
    """OBJ (or .obj.txt) -> (vertices float64, triangles int64), polygons fanned as an OBJ loader does."""
    vs, fs = [], []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            if line.startswith("v "):
                vs.append(line.split()[1:4])
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) for t in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    fs.append((idx[0], idx[k], idx[k + 1]))
    v = np.asarray(vs, np.float64)
    f = np.asarray(fs, np.int64)
    f = np.where(f < 0, len(v) + f, f - 1)
    return v, f


def look_at(eye, target, up):
    fwd = target - eye
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    if np.linalg.norm(right) < 1e-9:
        right = np.cross(fwd, [1.0, 0.0, 0.0])
    right /= np.linalg.norm(right)
    upv = np.cross(right, fwd)
    return right, upv, fwd


def project(P, eye, basis, fovy=None):
    """Perspective when fovy is given, orthographic along the view direction otherwise."""
    right, upv, fwd = basis
    d = np.asarray(P, np.float64) - eye
    z = d @ fwd
    if fovy is None:
        return np.stack([d @ right, d @ upv], -1), z
    s = 1.0 / np.tan(np.radians(fovy) / 2)
    return np.stack([(d @ right) * s / z, (d @ upv) * s / z], -1), z


def tri_normals(v, f):
    T = v[f]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(n, axis=1)
    return n / np.where(ln > 0, ln, 1.0)[:, None], T.mean(axis=1)


def draw_mesh(ax, v, f, eye, target, up, rgb, fovy=None, two_sided=True, edge=None, lw=0.0, alpha=1.0, frame=1.08,
              extra_pts=None):
    """Painter's draw of the triangles (far to near), lit from the camera's upper left; framed to fit the mesh.
    Returns (basis, extent) so overlays can use the same projection."""
    basis = look_at(eye, target, up)
    nrm, cen = tri_normals(v, f)
    facing = np.einsum("ij,ij->i", nrm, eye[None, :] - cen)
    light = -basis[2] + 0.6 * basis[1] - 0.35 * basis[0]
    light /= np.linalg.norm(light)
    nd = nrm @ light
    shade = 0.45 + 0.55 * np.clip(np.where(facing >= 0, nd, -nd) if two_sided else nd, 0, 1)
    keep = np.ones(len(f), bool) if two_sided else facing > 0
    xy, z = project(v[f].reshape(-1, 3), eye, basis, fovy)
    xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
    sel = np.flatnonzero(keep)
    order = sel[np.argsort(-z[sel])]
    cols = np.clip(rgb[order] * shade[order, None], 0, 1)
    ax.add_collection(PolyCollection(xy[order], facecolors=cols, edgecolors=cols if edge is None else edge,
                                     linewidths=lw if edge is not None else 0.15, antialiased=True, alpha=alpha))
    pts = xy.reshape(-1, 2)
    if extra_pts is not None:
        pts = np.vstack([pts, project(extra_pts, eye, basis, fovy)[0]])
    lo, hi = pts.min(0), pts.max(0)
    c, h = (lo + hi) / 2, (hi - lo).max() / 2 * frame
    ext = (c[0] - h, c[0] + h, c[1] - h, c[1] + h)
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_aspect("equal")
    ax.axis("off")
    return basis, ext


def axis_plane_quad(axis, pos, lo, hi):
    """The 4 corners of the axis-aligned plane x_axis = pos inside the box [lo, hi]."""
    u, w = (axis + 1) % 3, (axis + 2) % 3
    q = np.zeros((4, 3))
    q[:, axis] = pos
    for i, (a, b) in enumerate(((lo[u], lo[w]), (hi[u], lo[w]), (hi[u], hi[w]), (lo[u], hi[w]))):
        q[i, u], q[i, w] = a, b
    return q


def plane_box_polygon(n, d, lo, hi):
    """Polygon (ordered 3D points) where the plane n.x = d cuts the box [lo, hi]; empty when it misses."""
    n = np.asarray(n, np.float64)
    corners = np.array([[(hi if (k >> a) & 1 else lo)[a] for a in range(3)] for k in range(8)])
    edges = [(i, j) for i in range(8) for j in range(i + 1, 8) if bin(i ^ j).count("1") == 1]
    pts = []
    for i, j in edges:
        a, b = corners[i] @ n - d, corners[j] @ n - d
        if a == b:
            continue
        t = a / (a - b)
        if 0.0 <= t <= 1.0:
            pts.append(corners[i] + t * (corners[j] - corners[i]))
    if len(pts) < 3:
        return np.zeros((0, 3))
    P = np.array(pts)
    c = P.mean(0)
    e1 = P[0] - c
    e1 /= np.linalg.norm(e1) + 1e-30
    e2 = np.cross(n, e1)
    ang = np.arctan2((P - c) @ e2, (P - c) @ e1)
    return P[np.argsort(ang)]


def overlay_poly(ax, P3, eye, basis, fovy=None, fc=ORANGE, ec=RUST, alpha=0.28, lw=1.6, z=5):
    if len(P3) < 3:
        return
    xy = project(P3, eye, basis, fovy)[0]
    ax.add_patch(Polygon(xy, closed=True, fc=fc, ec="none", alpha=alpha, zorder=z))
    ax.add_patch(Polygon(xy, closed=True, fill=False, ec=ec, lw=lw, zorder=z + 1))


def box_edges(lo, hi):
    c = np.array([[(hi if (k >> a) & 1 else lo)[a] for a in range(3)] for k in range(8)])
    return [(c[i], c[j]) for i in range(8) for j in range(i + 1, 8) if bin(i ^ j).count("1") == 1]


def plane_of_index(idx, lo, hi):
    """AxisFamily plane idx -> (axis, offset in [0,1], world position) on the box [lo, hi]."""
    axis, step = divmod(int(idx), STEPS + 1)
    off = np.float32(step) / np.float32(STEPS)
    return axis, float(off), float(lo[axis] + float(off) * (hi[axis] - lo[axis]))


def read_poses(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(ln for ln in fh if not ln.startswith("#")))
    g = lambda keys: np.array([[float(r[k]) for k in keys] for r in rows])  # noqa: E731
    return {"eye": g(("px", "py", "pz")), "target": g(("tx", "ty", "tz")), "up": g(("ux", "uy", "uz")),
            "fovy": np.array([float(r["fovy"]) for r in rows]), "radius": np.array([float(r["radius"]) for r in rows])}


def new_strip(n, widths, titles, subs, figsize=(16.0, 7.0), y0=0.20, y1=0.985):
    """The strip canvas: rounded panels joined by orange arrows; returns (fig, overlay axes, panel x0 list)."""
    fig = plt.figure(figsize=figsize)
    over = fig.add_axes([0, 0, 1, 1])
    over.set_xlim(0, 1)
    over.set_ylim(0, 1)
    over.axis("off")
    gap = (1.0 - 0.012 - sum(widths)) / (n - 1)
    xs = []
    x = 0.006
    for i in range(n):
        xs.append(x)
        over.add_patch(FancyBboxPatch((x, y0), widths[i], y1 - y0, boxstyle="round,pad=0.0,rounding_size=0.010",
                                      fc="white", ec=LINE, lw=1.3, transform=over.transAxes))
        over.text(x + 0.009, y1 - 0.034, titles[i], fontsize=13.5, fontweight="bold", color=DARK, va="center")
        over.text(x + 0.009, y1 - 0.075, subs[i], fontsize=10, color=SLATE, va="center")
        if i < n - 1:
            over.annotate("", xy=(x + widths[i] + gap + 0.0005, 0.60), xytext=(x + widths[i] - 0.001, 0.60),
                          arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))
        x += widths[i] + gap
    return fig, over, xs


def add_legend(ax, handles, labels, **kw):
    """A legend that stays when more legends are added to the same axes."""
    leg = ax.legend(handles, labels, **kw)
    ax.add_artist(leg)
    return leg


def panel_text(over, x0, y, lines, fs=10, color=DARK):
    over.text(x0 + 0.009, y, "\n".join(lines), fontsize=fs, color=color, va="top", linespacing=1.35)


def bottom_lines(over, result, source, y_res=0.178, y_src=0.088, wrap_res=190, wrap_src=265):
    over.text(0.006, y_res, "\n".join(textwrap.wrap(result, wrap_res)), fontsize=10, color=DARK, va="top",
              linespacing=1.35)
    over.text(0.006, y_src, "\n".join(textwrap.wrap(source, wrap_src)), fontsize=7, color=SLATE, va="top",
              linespacing=1.3)


def load_knn_modules():
    for p in ("playground/_shared", "playground/73_direction_distance_table/scripts",
              "playground/76_fair_knn_lookup/scripts", "tools/training"):
        q = os.path.join(REPO, p)
        if q not in sys.path:
            sys.path.append(q)
    import bar_core as BAR  # noqa: E402
    import knn_core as KNN  # noqa: E402
    return BAR, KNN


# ---------------------------------------------------------------- the figure -------------------------------------------
def main():
    OUT = os.path.normpath(os.path.join(HERE, "..", "w075_steps.png"))
    W75 = os.path.join(REPO, "winning_ideas", "_output", "75_root_split_bvh_index", "full")
    MDIR = os.path.join(W75, "02_measure", "bunny")
    mesh_path = os.path.join(REPO, "external", "3d", "bunny.obj.txt")
    poses_path = os.path.join(REPO, "playground", "_output", "72_baseline_panel", "full", "02_measure", "bunny",
                              "poses.csv")
    scores = json.load(open(os.path.join(W75, "03_score", "scores.json")))
    sc = scores["bunny"]

    v, f = load_obj(mesh_path)
    assert len(f) == 4968, len(f)
    lo, hi = v.min(0), v.max(0)
    cen = v[f].mean(1)
    with open(os.path.join(MDIR, "x75_planes.csv"), newline="") as fh:
        planes = list(csv.DictReader(fh))
    ok = np.array([p["status"] == "ok" for p in planes])
    for i, p in enumerate(planes):  # the tool's side counts, re-done by triangle centroid
        axis, off, pos = plane_of_index(i, lo, hi)
        assert int(p["axis"]) == axis and abs(float(p["offset"]) - off) < 1e-6
        low = int((cen[:, axis] < pos).sum())
        assert abs(low - int(p["low_count"])) <= 2, (i, low, p["low_count"])
    n_ok = int(ok.sum())

    z = np.load(os.path.join(MDIR, "joined.npz"))
    joined, plain = z["joined"], z["plain"]
    BAR, KNN = load_knn_modules()
    data = BAR.load_mesh("bunny")
    sah = np.asarray(data.sah, np.float64)
    train, cap = np.asarray(data.train_rows), np.asarray(data.cap_rows)
    priced = np.where(np.isfinite(joined), joined, plain[:, None])
    kn = sc["knn"]
    picks = KNN.fit_predict(data, train, cap, priced, kn["k"], kn["beta"], kn["lam"])
    chosen = joined[cap, picks]
    rejected_pick = ~np.isfinite(chosen)
    cost = np.where(rejected_pick, plain[cap], chosen)
    r_plain = cost.mean() / plain[cap].mean()
    r_sah = cost.mean() / sah[cap].mean()
    assert abs(r_plain - sc["arms"]["ratio_vs_plain"]["gated-knn"]) < 1e-9, r_plain
    assert abs(r_sah - sc["bar"]["ratio_vs_sah"]) < 1e-9, r_sah
    best_train = np.argmin(priced[train], axis=1)
    n_best = len(np.unique(best_train))
    print(f"picks re-done: vs plain {r_plain:.6f}, vs SAH {r_sah:.6f} (match the record); {n_best} distinct cheapest planes "
          f"over {len(train)} training views")

    poses = read_poses(poses_path)
    shell = np.asarray(data.shell_id)[cap]
    save = 1 - cost / plain[cap]
    s0 = np.flatnonzero(shell == 0)
    s0 = s0[np.argsort(save[s0], kind="stable")]
    sel = [s0[int(round(q * (len(s0) - 1)))] for q in (0.25, 0.5, 0.75)]
    most_picked = int(np.bincount(picks[~rejected_pick]).argmax())

    # ---------------------------------------------------------------- figure
    widths = [0.226, 0.222, 0.300, 0.214]
    titles = ["1  153 possible root planes", "2  Count every tree, every view", "3  Per view: look up, pick",
              "4  What the pick saved"]
    subs = ["real mesh: Stanford bunny, 4,968 triangles", "1,440 views x 153 joined trees, 64 x 64 rays",
            "3 held-out views (nearest distance band)", "counted cost, 216 held-out views"]
    fig, over, X = new_strip(4, widths, titles, subs)

    # ---- panel 1: the bunny, its box, the planes of two axes, one plane's sides
    a1 = fig.add_axes([X[0] + 0.006, 0.475, widths[0] - 0.012, 0.405])
    front_eye = (lo + hi) / 2 + np.array([0.0, 0.0, 1.0]) * 5 * np.linalg.norm(hi - lo)
    ax_m, off_m, pos_m = plane_of_index(most_picked, lo, hi)
    side = np.where(cen[:, ax_m] < pos_m, 0, 1)
    rgb1 = np.where(side[:, None] == 0, LOW_RGB, HIGH_RGB)
    basis1, _ = draw_mesh(a1, v, f, front_eye, (lo + hi) / 2, np.array([0.0, 1.0, 0.0]), rgb1, None,
                          extra_pts=np.array([lo, hi]), frame=1.05)
    pl, ph = project(np.array([lo]), front_eye, basis1)[0][0], project(np.array([hi]), front_eye, basis1)[0][0]
    x_lo, x_hi = min(pl[0], ph[0]), max(pl[0], ph[0])
    y_lo, y_hi = min(pl[1], ph[1]), max(pl[1], ph[1])
    for i in range(102):  # x planes (vertical lines) and y planes (horizontal lines)
        axis, off, pos = plane_of_index(i, lo, hi)
        col, ls, lw = (GREEN, "-", 0.4) if ok[i] else (GREY, (0, (2, 2)), 0.5)
        if axis == 0:
            xx = x_lo + off * (x_hi - x_lo)
            a1.plot([xx, xx], [y_lo, y_hi], color=col, lw=lw, ls=ls, alpha=0.55, zorder=4)
        else:
            yy = y_lo + off * (y_hi - y_lo)
            a1.plot([x_lo, x_hi], [yy, yy], color=col, lw=lw, ls=ls, alpha=0.55, zorder=4)
    if ax_m == 0:
        xx = x_lo + off_m * (x_hi - x_lo)
        a1.plot([xx, xx], [y_lo, y_hi], color=ORANGE, lw=2.6, zorder=6)
    else:
        yy = y_lo + off_m * (y_hi - y_lo)
        a1.plot([x_lo, x_hi], [yy, yy], color=ORANGE, lw=2.6, zorder=6)
    a1.add_patch(Rectangle((x_lo, y_lo), x_hi - x_lo, y_hi - y_lo, fill=False, ec=DARK, lw=1.0, zorder=5))
    a1.set_xlim(x_lo - 0.03 * (x_hi - x_lo), x_hi + 0.03 * (x_hi - x_lo))
    a1.set_ylim(y_lo - 0.03 * (y_hi - y_lo), y_hi + 0.03 * (y_hi - y_lo))
    pm = planes[most_picked]
    panel_text(over, X[0], 0.462, [
        f"3 axes x 51 positions = 153 planes ({n_ok} usable;",
        f"{153 - n_ok} rejected: a side under 5 % of triangles).",
        "Per usable plane: each side built as a",
        "bvh-index tree, both joined under one root.",
        f"Orange: plane {most_picked} ({'xyz'[ax_m]} = {off_m:.2f}), the most picked:",
        f"{pm['low_count']} low, {pm['high_count']} high triangles. Built once, offline."])
    h1 = [Line2D([], [], color=GREEN, lw=1.0), Line2D([], [], color=GREY, lw=1.0, ls=(0, (2, 2))),
          Line2D([], [], color=ORANGE, lw=2.6), Rectangle((0, 0), 1, 1, fc=LOW_RGB, ec="none"),
          Rectangle((0, 0), 1, 1, fc=HIGH_RGB, ec="none")]
    add_legend(over, h1, ["usable plane (x, y shown)", "rejected plane", "one root plane", "its low side",
                     "its high side"], loc="upper left", bbox_to_anchor=(X[0] + 0.003, 0.300), fontsize=9,
                frameon=False, ncol=2, handlelength=1.3, columnspacing=0.8, labelspacing=0.3)

    # ---- panel 2: the cost table
    a2 = fig.add_axes([X[1] + 0.030, 0.485, widths[1] - 0.045, 0.385])
    rows = np.concatenate([train, cap])
    ratio = joined[rows] / plain[rows, None]
    img = np.empty(ratio.shape + (3,))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("gr", ["#15803D", "#86EFAC", "#FFFFFF", "#FDBA74",
                                                                       "#9A3412"])
    norm = matplotlib.colors.Normalize(0.90, 1.10)
    fin = np.isfinite(ratio)
    img[fin] = cmap(norm(ratio[fin]))[:, :3]
    img[~fin] = matplotlib.colors.to_rgb("#D1D5DB")
    a2.imshow(img, aspect="auto", interpolation="nearest", extent=(0, 153, len(rows), 0))
    a2.axhline(len(train), color=DARK, lw=1.2)
    a2.set_xticks([0, 51, 102, 153])
    a2.set_xticklabels(["x", "y", "z", ""], fontsize=9, color=SLATE)
    for t in (25, 76, 127):
        a2.text(t, len(rows) + 30, "xyz"[t // 51] + " planes", ha="center", va="top", fontsize=9, color=SLATE)
    a2.set_xticks([])
    a2.set_yticks([len(train) / 2, len(train) + len(cap) / 2])
    a2.set_yticklabels([f"{len(train)}\ntraining\nviews", f"{len(cap)}\nheld\nout"], fontsize=9, color=SLATE)
    a2.tick_params(length=0, pad=2)
    for sp in a2.spines.values():
        sp.set_color(GREY)
    panel_text(over, X[1], 0.432, [
        "Each cell: the joined tree's counted cost",
        "(1.0 per box test + 1.2 per triangle test)",
        "over the plain bvh-index tree on that view.",
        f"The cheapest plane changes with the view:",
        f"{n_best} different winners over {len(train)} training views.",
        "Rejected planes have no cost (grey)."])
    h2 = [Rectangle((0, 0), 1, 1, fc="#15803D"), Rectangle((0, 0), 1, 1, fc="#FFFFFF", ec=GREY),
          Rectangle((0, 0), 1, 1, fc="#9A3412"), Rectangle((0, 0), 1, 1, fc="#D1D5DB")]
    add_legend(over, h2, ["10 % cheaper", "same as plain", "10 % dearer", "rejected plane"], loc="upper left",
                bbox_to_anchor=(X[1] + 0.003, 0.272), fontsize=9, frameon=False, ncol=2, handlelength=1.1,
                columnspacing=0.8, labelspacing=0.3)

    # ---- panel 3: three held-out views with their picked plane
    cw = (widths[2] - 0.016) / 3
    labels = ["25th", "median", "75th"]
    for j, ci in enumerate(sel):
        row = int(cap[ci])
        eye, tgt, up = poses["eye"][row], poses["target"][row], poses["up"][row]
        p = int(picks[ci])
        ax_p, off_p, pos_p = plane_of_index(p, lo, hi)
        sd = np.where(cen[:, ax_p] < pos_p, 0, 1)
        rgb3 = np.where(sd[:, None] == 0, LOW_RGB, HIGH_RGB) if not rejected_pick[ci] else np.tile(MESH_RGB, (len(f), 1))
        a3 = fig.add_axes([X[2] + 0.008 + j * cw, 0.555, cw - 0.004, 0.290])
        corners = np.array([[(hi if (k >> a) & 1 else lo)[a] for a in range(3)] for k in range(8)])
        basis3, _ = draw_mesh(a3, v, f, eye, tgt, up, rgb3, None, extra_pts=corners, frame=1.03)
        if not rejected_pick[ci]:
            overlay_poly(a3, axis_plane_quad(ax_p, pos_p, lo, hi), eye, basis3, None, alpha=0.22, lw=1.8)
        for e0, e1 in box_edges(lo, hi):
            xy = project(np.array([e0, e1]), eye, basis3, None)[0]
            a3.plot(xy[:, 0], xy[:, 1], color=GREY, lw=0.6, zorder=3)
        a3.set_title(f"view {row} ({labels[j]})", fontsize=9.5, color=SLATE, pad=2)
        d_plain = 100 * (cost[ci] / plain[row] - 1)
        d_sah = 100 * (cost[ci] / sah[row] - 1)
        over.text(X[2] + 0.008 + j * cw + cw / 2, 0.545,
                  f"plane {p} ({'xyz'[ax_p]} {off_p:.2f})\n{d_plain:+.1f} % vs plain\n{d_sah:+.1f} % vs SAH",
                  ha="center", va="top", fontsize=9.5, color=DARK, linespacing=1.3)
    panel_text(over, X[2], 0.452, [
        f"The nearest stored view (direction and distance; k = {kn['k']})",
        "lends its cheapest plane; that joined tree serves",
        "the view. Views picked at the 25th, 50th, 75th",
        "percentile of the saving among the 36 held-out",
        f"views of the nearest band. A rejected pick falls back",
        f"to the plain tree ({100 * rejected_pick.mean():.1f} % of the 216 held-out views)."])
    h3 = [Rectangle((0, 0), 1, 1, fc=ORANGE, alpha=0.4, ec=RUST), Rectangle((0, 0), 1, 1, fc=LOW_RGB),
          Rectangle((0, 0), 1, 1, fc=HIGH_RGB), Line2D([], [], color=GREY, lw=0.8)]
    add_legend(over, h3, ["picked root plane", "low subtree", "high subtree", "mesh box"], loc="upper left",
                bbox_to_anchor=(X[2] + 0.003, 0.272), fontsize=9, frameon=False, ncol=2, handlelength=1.1,
                columnspacing=0.8, labelspacing=0.3)

    # ---- panel 4: pooled result on the bunny and the nine meshes
    a4 = fig.add_axes([X[3] + 0.058, 0.640, widths[3] - 0.070, 0.215])
    arms = sc["arms"]["ratio_vs_sah"]
    names = ["default SAH tree", "plain bvh-index tree", "per-view pick", "best plane per view"]
    vals = [1.0, arms["plain-bvh-index"], arms["gated-knn"], arms["oracle-joined"]]
    cols = [GREY, SLATE, ORANGE, "#CBD5E1"]
    a4.barh(range(4), vals, color=cols, height=0.65)
    for i, val in enumerate(vals):
        a4.text(val + 0.002, i, f"{val:.3f}", va="center", fontsize=9, color=DARK)
    a4.set_yticks(range(4))
    a4.set_yticklabels(names, fontsize=9, color=DARK)
    a4.invert_yaxis()
    a4.set_xlim(0.95, 1.012)
    a4.tick_params(axis="x", labelsize=9, colors=SLATE)
    a4.set_title("bunny, cost / default SAH", fontsize=9.5, color=SLATE, pad=2)
    for s in ("top", "right"):
        a4.spines[s].set_visible(False)
    a5 = fig.add_axes([X[3] + 0.058, 0.400, widths[3] - 0.070, 0.165])
    meshes = list(scores)
    vp = np.array([scores[m]["arms"]["ratio_vs_plain"]["gated-knn"] for m in meshes])
    vs = np.array([scores[m]["bar"]["ratio_vs_sah"] for m in meshes])
    a5.scatter(vs, np.zeros_like(vs) + 1, s=22, color=GREY, zorder=3)
    a5.scatter(vp, np.zeros_like(vp), s=22, color=ORANGE, zorder=3)
    a5.axvline(1.0, color=DARK, lw=0.8)
    a5.set_yticks([0, 1])
    a5.set_yticklabels(["vs plain\nbvh-index", "vs default\nSAH"], fontsize=9, color=DARK)
    a5.set_ylim(-0.6, 1.6)
    a5.set_xlim(0.83, 1.01)
    a5.tick_params(axis="x", labelsize=9, colors=SLATE)
    a5.set_title("all 9 meshes, pick cost ratio", fontsize=9.5, color=SLATE, pad=2)
    for s in ("top", "right"):
        a5.spines[s].set_visible(False)
    panel_text(over, X[3], 0.330, [
        f"Bunny: {100 * (1 - r_plain):.1f} % below the plain bvh-index",
        f"tree, {100 * (1 - r_sah):.1f} % below the default SAH tree.",
        f"9 meshes: {100 * (1 - vs.max()):.1f} to {100 * (1 - vs.min()):.1f} % below SAH,",
        f"{100 * (1 - vp.max()):.1f} to {100 * (1 - vp.min()):.1f} % below plain bvh-index."])

    result = (f"Per view: one nearest-neighbour lookup over the stored views, then the prebuilt joined tree is used as is "
              f"(lookup time, the 153 tree builds and their memory are not charged here; idea 81 timed them). Recorded "
              f"(full run 2026-11-09, PASS 9/9, counted cost, nothing timed): 1.5 to 15.5 % cheaper than the default SAH "
              f"tree; against the plain bvh-index tree, the same library's single tree, {100 * (1 - vp.max()):.1f} to "
              f"{100 * (1 - vp.min()):.1f} % cheaper, so most of the gain over SAH comes from the library.")
    source = (f"Source: mesh {rel(mesh_path)}; planes and side counts {rel(os.path.join(MDIR, 'x75_planes.csv'))} (side "
              f"counts re-done by triangle centroid and checked); costs {rel(os.path.join(MDIR, 'joined.npz'))}; views "
              f"{rel(poses_path)}; default SAH and the held-out split from idea 72's dataset via idea 73's bar_core; picks "
              f"re-done with idea 76's knn_core.fit_predict at the recorded k {kn['k']}, beta {kn['beta']}, lam {kn['lam']} "
              f"and checked against {rel(os.path.join(W75, '03_score', 'scores.json'))} (ratios equal); 9-mesh values "
              f"from the same scores.json; record winning_ideas/75_root_split_bvh_index/GRADUATION.md. Panel 1 is an "
              f"orthographic front view with the x and y planes drawn as lines (the 51 z planes face the viewer and are not "
              f"drawn); panel 3 shows each view along its recorded camera direction (orthographic, framed to fit the mesh box; the camera itself is closer, so its picture is cropped). Meshes drawn in "
              f"matplotlib (painter's order, every triangle).")
    bottom_lines(over, result, source)
    fig.savefig(OUT, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
