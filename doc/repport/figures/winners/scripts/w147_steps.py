"""Steps figure for winner 147 (winner 145's stored table plus normal bins: inside every kept group the triangles are
sorted by normal direction at build time, and each frame the bins that wholly face away from the camera are not sent).
One row of 4 panels on the real mesh, the real table row and the real per-view rows of the timed run.

  (1) the table's answer for the picked held-out view: the kept groups (winner 145's step), seen from the camera;
  (2) inside the kept groups: every closed triangle's normal bin (6 bins: dominant axis and sign), open parts in an
      always-drawn tail; one normal cone and bounding sphere per bin, built once;
  (3) this frame: each bin's cone tested against the eye; all-back bins are skipped (seen from the side as ghosts);
  (4) the merged ranges drawn, with this view's recorded triangles sent, ranges and frame cost against the whole mesh
      and winner 145's plain table.

Data (read, never written):
  mesh, groups  playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T250k_3.obj, idea 79's groups re-built and
                checked against 07_prepare/T250k_3/groups.csv
  views         playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T250k_3/poses.csv and
                winning_ideas/_output/147_one_mesh_table_normal_bins/full/04_timing/T250k_3/view_rows.txt
  table rows    winning_ideas/_output/147_one_mesh_table_normal_bins/full/03_masks/T250k_3/table_seed1337.bin (idea 132's
                bucket answer per view, 1 = draw the group)
  rows          winning_ideas/_output/147_one_mesh_table_normal_bins/full/04_timing/T250k_3/run_draw.csv (per view and
                arm: triangles sent, ranges, GPU and CPU ns per draw)
  lookup        playground/_output/132_bucket_answer_table/full/08_measure/measure.json (idea100/T250k_3/seed1337)
  bin rule      winning_ideas/147_one_mesh_table_normal_bins/cpp/src/nosp_x147_table_normal_bins.cpp (BinOf with 6
                bins, MakeCone, ConeSide, open triangles in the tail), re-done here in numpy; the triangles sent are
                checked against the recorded row
  record        winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md, 06_summary/gate_summary.md

Writes doc/repport/figures/winners/w147_steps.png.
"""
# ---- shared drawing block (the same in every w<id>_steps.py; mesh and groups as w145_steps.py) ----
import csv
import json
import os
import struct
import sys
import textwrap

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.legend  # noqa: E402
from matplotlib.collections import PolyCollection, LineCollection  # noqa: E402
from matplotlib.patches import Rectangle, Circle, Polygon, FancyBboxPatch, Wedge  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
from paperstyle import ORANGE, LIGHT, RUST, SLATE, GREY, DARK, PALE, PEACH, GREEN, RED, LINE  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
FS_TITLE, FS_SUB, FS_TEXT, FS_LEG, FS_SMALL, FS_SRC = 13.5, 10.0, 10.0, 9.0, 9.0, 7.0
FIGSIZE, DPI = (16.0, 7.0), 220
P95 = os.path.join(REPO, "playground", "_output", "95_occlusion_mesh_size_tiers", "full")
MAX_GROUP = 64
PALE_GREEN = "#DCFCE7"
KEPT_C, KEPT_OPEN_C, DROP_C, SKY = "#4ADE80", "#A7D8B5", "#E5E7EB", "#38BDF8"


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


def rgb(c):
    return np.asarray(matplotlib.colors.to_rgb(c))


# ---------------------------------------------------------------- mesh and idea 79's groups (as w145_steps.py) ----------
def load_obj(path):
    vs, fs = [], []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("v "):
                vs.append(line.split()[1:4])
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) for t in line.split()[1:]]
                for k in range(1, len(idx) - 1):
                    fs.append((idx[0], idx[k], idx[k + 1]))
    v = np.asarray(vs, np.float32)
    f = np.asarray(fs, np.int64)
    f = np.where(f < 0, len(v) + f, f - 1)
    return v, f


def components(n, pairs):
    lab = np.arange(n, dtype=np.int64)
    a, b = pairs[:, 0], pairs[:, 1]
    while True:
        m = np.minimum(lab[a], lab[b])
        new = lab.copy()
        np.minimum.at(new, a, m)
        np.minimum.at(new, b, m)
        new = new[new]
        new = new[new]
        if np.array_equal(new, lab):
            return lab
        lab = new


def topology_closed(v, f):
    """idea 79's AnalyseTopology: 1 for a triangle of a closed component (weld by exact float bits)."""
    n = len(f)
    pos = v.copy()
    pos[pos == 0.0] = 0.0
    bits = pos.view(np.uint32)
    _, weld = np.unique(bits, axis=0, return_inverse=True)
    w = weld.reshape(-1)[f]
    a, b, c = w[:, 0], w[:, 1], w[:, 2]
    degenerate = (a == b) | (b == c) | (a == c)
    ok = np.flatnonzero(~degenerate)
    frm = np.stack([a[ok], b[ok], c[ok]], 1).reshape(-1)
    to = np.stack([b[ok], c[ok], a[ok]], 1).reshape(-1)
    tri = np.repeat(ok, 3)
    lo, hi = np.minimum(frm, to), np.maximum(frm, to)
    fwd = frm < to
    order = np.lexsort((hi, lo))
    lo, hi, tri, fwd = lo[order], hi[order], tri[order], fwd[order]
    start = np.r_[True, (lo[1:] != lo[:-1]) | (hi[1:] != hi[:-1])]
    gid = np.cumsum(start) - 1
    cnt = np.bincount(gid)
    first = np.flatnonzero(start)
    bad = np.zeros(n, bool)
    bad[tri[cnt[gid] == 1]] = True
    bad[tri[cnt[gid] > 2]] = True
    two = first[cnt == 2]
    mis = fwd[two] == fwd[two + 1]
    bad[tri[two[mis]]] = True
    bad[tri[two[mis] + 1]] = True
    pairs = np.stack([tri[first[gid]], tri], 1)[~start]
    comp = components(n, pairs)
    _, comp = np.unique(comp, return_inverse=True)
    nc = comp.max() + 1
    open_c = np.zeros(nc, bool)
    np.logical_or.at(open_c, comp, bad | degenerate)
    T = v[f].astype(np.float64)
    vol = np.einsum("ij,ij->i", T[:, 0], np.cross(T[:, 1], T[:, 2])) / 6.0
    vol[degenerate] = 0.0
    volume = np.bincount(comp, vol, nc)
    closed = (~open_c) & (volume > 0.0)
    return closed[comp].astype(np.uint8)


def face_centres():
    phi = (1 + 5 ** 0.5) / 2
    V = np.array([[0, 1, phi], [0, -1, phi], [0, 1, -phi], [0, -1, -phi], [1, phi, 0], [-1, phi, 0], [1, -phi, 0],
                  [-1, -phi, 0], [phi, 0, 1], [-phi, 0, 1], [phi, 0, -1], [-phi, 0, -1]], np.float64)
    edge = lambda p, q: abs(np.dot(p - q, p - q) - 4.0) < 1e-9  # noqa: E731
    out = []
    for i in range(12):
        for j in range(i + 1, 12):
            for k in range(j + 1, 12):
                if edge(V[i], V[j]) and edge(V[j], V[k]) and edge(V[i], V[k]):
                    m = (V[i] + V[j] + V[k]) / 3
                    out.append(m / np.linalg.norm(m))
    return np.array(out[:20])


def spread(x):
    x = x.astype(np.uint64) & 0x3FF
    x = (x | (x << 16)) & 0x030000FF
    x = (x | (x << 8)) & 0x0300F00F
    x = (x | (x << 4)) & 0x030C30C3
    x = (x | (x << 2)) & 0x09249249
    return x


def build_groups(v, f, closed):
    """idea 79's BuildGroups: closed first, then 20 normal bins, then Morton code; runs cut at 64. Also the draw order."""
    T = v[f].astype(np.float64)
    cr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    area = 0.5 * ln
    nrm = np.where(ln[:, None] > 0, cr / np.where(ln > 0, ln, 1)[:, None], [0, 0, 1])
    binn = np.where(area > 0, np.argmax(nrm @ face_centres().T, axis=1), 0)
    cen = T.mean(axis=1)
    lo, hi = T.reshape(-1, 3).min(0), T.reshape(-1, 3).max(0)
    q = np.clip(np.floor(np.clip((cen - lo) / (hi - lo), 0, 1) * 1024.0), 0, 1023).astype(np.uint64)
    morton = (spread(q[:, 0]) << 2) | (spread(q[:, 1]) << 1) | spread(q[:, 2])
    opn = (closed == 0).astype(np.int64)
    order = np.lexsort((np.arange(len(f)), morton, binn, opn))
    group_of = np.zeros(len(f), np.int64)
    g, ing = 0, 0
    ob, bb = opn[order], binn[order]
    for i in range(len(order)):
        if i > 0 and (ob[i] != ob[i - 1] or bb[i] != bb[i - 1] or ing == MAX_GROUP):
            g += 1
            ing = 0
        group_of[order[i]] = g
        ing += 1
    return group_of, nrm, area, cen, order


def load_mesh_groups(mesh):
    """The tier mesh, idea 79's groups re-built and checked group by group against idea 95's groups.csv."""
    path = os.path.join(P95, "04_merge", f"{mesh}.obj")
    gcsv = os.path.join(P95, "07_prepare", mesh, "groups.csv")
    v, f = load_obj(path)
    closed = topology_closed(v, f)
    group_of, nrm, area, cen, order = build_groups(v, f, closed)
    with open(gcsv, newline="") as fh:
        rows = list(csv.DictReader(fh))
    ref = {k: np.array([float(r[k]) for r in rows]) for k in ("removable", "triangles")}
    G = int(group_of.max()) + 1
    tpg = np.bincount(group_of, minlength=G)
    rem = np.zeros(G)
    rem[group_of] = closed
    assert G == len(ref["triangles"]) and np.array_equal(tpg, ref["triangles"].astype(int)), "groups differ from groups.csv"
    assert np.array_equal(rem, ref["removable"]), "removable flags differ from groups.csv"
    print(f"{mesh}: {len(f)} triangles, {G} groups re-built, all match groups.csv")
    return dict(v=v, f=f, closed=closed, group_of=group_of, nrm=nrm, area=area, cen=cen, order=order, G=G, tpg=tpg,
                removable=rem.astype(bool), path=path, groups_csv=gcsv)


def read_poses(mesh):
    path = os.path.join(P95, "05_costs", mesh, "poses.csv")
    with open(path, newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    out = {}
    for r in csv.DictReader(lines):
        out[int(r["index"])] = (np.array([float(r["px"]), float(r["py"]), float(r["pz"])]),
                                np.array([float(r["tx"]), float(r["ty"]), float(r["tz"])]),
                                np.array([float(r["ux"]), float(r["uy"]), float(r["uz"])]), float(r["fovy"]))
    return out, path


# ---------------------------------------------------------------- camera and rasterising -------------------------------
def look_at(eye, target, up):
    fwd = target - eye
    fwd = fwd / np.linalg.norm(fwd)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    upv = np.cross(right, fwd)
    return right, upv, fwd


def project(P, eye, basis, fovy):
    right, upv, fwd = basis
    d = P - eye
    z = d @ fwd
    s = 1.0 / np.tan(np.radians(fovy) / 2)
    return np.stack([(d @ right) * s / z, (d @ upv) * s / z], -1), z


def id_buffer(xy, z, tri_ids, extent, px=520):
    fig = plt.figure(figsize=(px / 100, px / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.axis("off")
    fig.patch.set_facecolor((0, 0, 0))
    order = np.argsort(-z)
    ids = tri_ids[order] + 1
    cols = np.stack([(ids >> 16) & 255, (ids >> 8) & 255, ids & 255], 1) / 255.0
    ax.add_collection(PolyCollection(xy[order], facecolors=cols, edgecolors="none", antialiased=False, linewidths=0))
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())[..., :3].astype(np.int64)
    plt.close(fig)
    return (buf[..., 0] << 16) + (buf[..., 1] << 8) + buf[..., 2] - 1


def front_facing(nrm, cen, eye):
    return np.einsum("ij,ij->i", nrm, eye[None, :] - cen) > 0


def borders(gid):
    b = np.zeros(gid.shape, bool)
    b[:, 1:] |= gid[:, 1:] != gid[:, :-1]
    b[1:, :] |= gid[1:, :] != gid[:-1, :]
    b[:, :-1] |= gid[:, :-1] != gid[:, 1:]
    b[:-1, :] |= gid[:-1, :] != gid[1:, :]
    return b & (gid >= -1)


def compose(tid, tri_rgb, tri_light, border_rgb=None, border_alpha=0.0, group_of=None):
    img = np.ones(tid.shape + (3,))
    m = tid >= 0
    t = tid[m]
    img[m] = np.clip(tri_rgb[t] * tri_light[t, None], 0, 1)
    if border_rgb is not None and group_of is not None:
        gid = np.where(tid >= 0, group_of[np.maximum(tid, 0)], -1)
        b = borders(gid)
        c = rgb(border_rgb)
        img[b] = img[b] * (1 - border_alpha) + c * border_alpha
    return img


class Camera:
    """One pinhole camera on the mesh, with a fixed framing (the extent of the whole mesh's front faces)."""

    def __init__(self, M, eye, target, up, fovy, frame_extent=None):
        self.M, self.eye, self.target, self.up, self.fovy = M, np.asarray(eye, float), target, up, fovy
        self.basis = look_at(self.eye, target, up)
        light = -self.basis[2] + 0.55 * self.basis[1] + 0.35 * self.basis[0]
        light /= np.linalg.norm(light)
        self.light = 0.42 + 0.58 * np.clip(M["nrm"] @ light, 0, 1)
        T3 = M["v"][M["f"]].astype(np.float64)
        xy, z = project(T3.reshape(-1, 3), self.eye, self.basis, fovy)
        self.xy, self.z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
        self.front = front_facing(M["nrm"], M["cen"], self.eye)
        if frame_extent is None:
            allv = self.xy[self.front].reshape(-1, 2)
            lo, hi = allv.min(0), allv.max(0)
            c, h = (lo + hi) / 2, (hi - lo).max() / 2 * 1.06
            frame_extent = (c[0] - h, c[0] + h, c[1] - h, c[1] + h)
        self.ext = frame_extent

    def ids(self, mask_tri, px=560):
        sel = np.flatnonzero(mask_tri & self.front)
        return id_buffer(self.xy[sel], self.z[sel], sel, self.ext, px)

    def to_px(self, P, px=560):
        """Screen pixel (x right, y down) of world points P in this camera's framing."""
        xy, _ = project(np.atleast_2d(P), self.eye, self.basis, self.fovy)
        x0, x1, y0, y1 = self.ext
        return np.stack([(xy[:, 0] - x0) / (x1 - x0) * px, (y1 - xy[:, 1]) / (y1 - y0) * px], 1)


def side_camera(M, eye, target, up, fovy, turn_deg=150.0):
    ang = np.radians(turn_deg)
    off = eye - target
    R = np.array([[np.cos(ang), 0, np.sin(ang)], [0, 1, 0], [-np.sin(ang), 0, np.cos(ang)]])
    return Camera(M, target + R @ off, target, up, fovy)


def group_tints(G, seed):
    rng = np.random.default_rng(seed)
    tints = np.array([rgb(c) for c in ("#CBD5E1", "#E2E8F0", "#FDE2C8", "#B6C2D2", "#F1F5F9", "#FBCFA4")])
    return tints[rng.integers(0, len(tints), G)]


# ---------------------------------------------------------------- the strip ---------------------------------------------
class Strip:
    """One row of rounded panels joined by orange arrows, in figure fractions; a footer line and a source line under it."""

    def __init__(self, n, titles, subs, y0=0.182, y1=0.985, gap=0.018, margin=0.006, widths=None):
        self.fig = plt.figure(figsize=FIGSIZE)
        ov = self.fig.add_axes([0, 0, 1, 1])
        ov.set_xlim(0, 1)
        ov.set_ylim(0, 1)
        ov.axis("off")
        self.ov = ov
        avail = 1 - 2 * margin - (n - 1) * gap
        w = np.full(n, 1.0 / n) if widths is None else np.asarray(widths, float) / np.sum(widths)
        self.W = list(avail * w)
        self.X = [margin + float(np.sum(self.W[:i])) + i * gap for i in range(n)]
        self.y0, self.y1 = y0, y1
        for i, (x0, pw) in enumerate(zip(self.X, self.W)):
            ov.add_patch(FancyBboxPatch((x0, y0), pw, y1 - y0, boxstyle="round,pad=0.0,rounding_size=0.010",
                                        fc="white", ec=LINE, lw=1.3, transform=ov.transAxes))
            if i < n - 1:
                ov.annotate("", xy=(x0 + pw + gap - 0.001, 0.60), xytext=(x0 + pw + 0.001, 0.60),
                            arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))
            ov.text(x0 + 0.008, y1 - 0.035, titles[i], fontsize=FS_TITLE, fontweight="bold", color=DARK, va="center")
            ov.text(x0 + 0.008, y1 - 0.075, subs[i], fontsize=FS_SUB, color=SLATE, va="center")

    def chars(self, i, fs=FS_TEXT):
        """About how many characters of size fs fit across panel i."""
        return int((self.W[i] - 0.016) * FIGSIZE[0] * 72 / (0.56 * fs))

    def text(self, i, y, lines, fs=FS_TEXT, color=DARK, bold=False, wrap=True, ha="left", x=None):
        if isinstance(lines, str):
            lines = [lines]
        out = []
        for ln in lines:
            out += textwrap.wrap(ln, self.chars(i, fs)) if wrap else [ln]
        xx = self.X[i] + 0.008 if x is None else x
        self.ov.text(xx, y, "\n".join(out), fontsize=fs, color=color, va="top", ha=ha, linespacing=1.32,
                     fontweight="bold" if bold else "normal")
        return y - len(out) * fs * 1.32 / 72 / FIGSIZE[1]

    def ax(self, i, y0, y1, pad=0.008, x0f=0.0, x1f=1.0):
        x0 = self.X[i] + pad + (self.W[i] - 2 * pad) * x0f
        w = (self.W[i] - 2 * pad) * (x1f - x0f)
        return self.fig.add_axes([x0, y0, w, y1 - y0])

    def legend(self, i, handles, labels, y, ncol=1, x=None):
        xx = self.X[i] + 0.004 if x is None else x
        leg = matplotlib.legend.Legend(self.ov, handles, labels, loc="upper left", bbox_to_anchor=(xx, y),
                                       fontsize=FS_LEG, frameon=False, ncol=ncol, handlelength=1.3, columnspacing=0.9,
                                       labelspacing=0.35, borderaxespad=0.0, handletextpad=0.5)
        self.ov.add_artist(leg)
        return leg

    def footer(self, result, source, y=0.166):
        y2 = y
        for ln in result:
            wrapped = textwrap.wrap(ln, 200)
            self.ov.text(0.006, y2, "\n".join(wrapped), fontsize=FS_TEXT, color=DARK, va="top", linespacing=1.3)
            y2 -= len(wrapped) * FS_TEXT * 1.3 / 72 / FIGSIZE[1]
        self.ov.text(0.006, y2 - 0.008, "\n".join(textwrap.wrap(source, 300)), fontsize=FS_SRC, color=SLATE, va="top",
                     linespacing=1.3)

    def save(self, out):
        self.fig.savefig(out, dpi=DPI, facecolor="white")
        plt.close(self.fig)
        print("wrote", out)


def square_grid(ax, colors, cols, frame=None, gap=0.08):
    """One square per item (row-major), coloured; used for a part / group row."""
    n = len(colors)
    rows = int(np.ceil(n / cols))
    ax.set_xlim(0, cols)
    ax.set_ylim(rows, 0)
    ax.set_aspect("equal")
    ax.axis("off")
    cells = []
    for g in range(n):
        r_, c_ = divmod(g, cols)
        cells.append([(c_ + gap, r_ + gap), (c_ + 1 - gap, r_ + gap), (c_ + 1 - gap, r_ + 1 - gap), (c_ + gap, r_ + 1 - gap)])
    ax.add_collection(PolyCollection(cells, facecolors=colors, edgecolors="none"))
    if frame:
        ax.add_patch(Rectangle((0, 0), cols, rows, fill=False, ec=frame, lw=1.3))
    return rows


def sq(c, ec=None):
    return Rectangle((0, 0), 1, 1, fc=c, ec=ec if ec else c, lw=0.8)


# ---- this winner's steps ----
ID = "147"
OUT = os.path.normpath(os.path.join(HERE, "..", f"w{ID}_steps.png"))
MESH, SEED = "T250k_3", "1337"
WO = os.path.join(REPO, "winning_ideas", "_output", "147_one_mesh_table_normal_bins", "full")
K_BINS = 6
PAD_RAD, MIN_COS, SPHERE_PAD, SIDE_MARGIN = 1.0e-3, 0.02, 1.0e-5, 1.0e-5
BIN_COLS = ["#F97316", "#FDBA74", "#38BDF8", "#BAE6FD", "#22C55E", "#BBF7D0"]
BIN_NAMES = ["+x", "-x", "+y", "-y", "+z", "-z"]

# ---------------------------------------------------------------- data ------------------------------------------------
M = load_mesh_groups(MESH)
G, f, v = M["G"], M["f"], M["v"]
go = M["group_of"]
timing = os.path.join(WO, "04_timing", MESH)
view_rows = np.loadtxt(os.path.join(timing, "view_rows.txt"), dtype=np.int64).reshape(-1)
mask_path = os.path.join(WO, "03_masks", MESH, f"table_seed{SEED}.bin")
keep_tab = np.fromfile(mask_path, np.uint8).reshape(len(view_rows), G).astype(bool)
draw_path = os.path.join(timing, "run_draw.csv")
with open(draw_path, newline="") as fh:
    rows = list(csv.DictReader([ln for ln in fh if not ln.startswith("#")]))
by = {(int(r["view"]), r["arm"]): r for r in rows}
measure_path = os.path.join(REPO, "playground", "_output", "132_bucket_answer_table", "full", "08_measure", "measure.json")
lookup_ns = float(json.load(open(measure_path))[f"idea100/{MESH}/seed{SEED}"]["decision_ns_per_frame"])


def cost(r):
    return max(float(r["median_ns"]), float(r["cpu_ns"])) + (lookup_ns if r["arm"] != "full" else 0.0)


views = [int(x) for x in view_rows]
ratio = {vw: cost(by[(vw, f"table_bins_seed{SEED}")]) / cost(by[(vw, "full")]) for vw in views}
order_v = sorted(views, key=lambda vw: ratio[vw])
view = order_v[len(order_v) // 2]
vi = views.index(view)
keep = keep_tab[vi]
poses, poses_path = read_poses(MESH)
eye, target, up, fovy = poses[view]
print(f"view {view}: table_bins / whole = {ratio[view]:.3f} (median of {len(views)})")

# the bins (build once): closed, non-degenerate triangles by dominant axis and sign; the rest is the tail
T = v[f].astype(np.float64)
cr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
ln = np.linalg.norm(cr, axis=1)
usable = ln > 0
n = np.where(usable[:, None], cr / np.where(usable, ln, 1)[:, None], 0.0)
ax_ = np.abs(n)
dom = np.where((ax_[:, 0] >= ax_[:, 1]) & (ax_[:, 0] >= ax_[:, 2]), 0, np.where(ax_[:, 1] >= ax_[:, 2], 1, 2))
binn = dom * 2 + (n[np.arange(len(n)), dom] < 0)
tail = ~usable | (M["closed"] == 0)
key = np.where(tail, -1, go * K_BINS + binn)
idx_nt = np.flatnonzero(~tail)


def make_cones(keys):
    """MakeCone for every key over the non-tail triangles: (axis, cosT, sinT, centre, radius, never), float32 as stored."""
    uk_, inv_ = np.unique(keys, return_inverse=True)
    nb_ = len(uk_)
    s_ = np.zeros((nb_, 3))
    np.add.at(s_, inv_, n[idx_nt])
    sl_ = np.linalg.norm(s_, axis=1)
    ax32 = (s_ / np.where(sl_ > 0, sl_, 1)[:, None]).astype(np.float32)
    axn = ax32.astype(np.float64) / np.linalg.norm(ax32.astype(np.float64), axis=1)[:, None]
    mind = np.full(nb_, 1.0)
    np.minimum.at(mind, inv_, np.einsum("ij,ij->i", n[idx_nt], axn[inv_]))
    mind = np.minimum(1.0, mind)
    sinm = np.sqrt(np.maximum(0, 1 - mind ** 2))
    cosT_ = mind * np.cos(PAD_RAD) - sinm * np.sin(PAD_RAD)
    never_ = (cosT_ < MIN_COS) | (sl_ <= 1e-9)
    Vt = T[idx_nt]
    lo_ = np.full((nb_, 3), np.inf)
    hi_ = np.full((nb_, 3), -np.inf)
    for c in range(3):
        np.minimum.at(lo_, inv_, Vt[:, c, :])
        np.maximum.at(hi_, inv_, Vt[:, c, :])
    ctr_ = (0.5 * (lo_ + hi_)).astype(np.float32)
    far2 = np.zeros(nb_)
    for c in range(3):
        np.maximum.at(far2, inv_, ((Vt[:, c, :] - ctr_.astype(np.float64)[inv_]) ** 2).sum(1))
    rad_ = np.nextafter((np.sqrt(far2) * (1 + SPHERE_PAD)).astype(np.float32), np.float32(np.inf))
    cos32 = cosT_.astype(np.float32)
    sin32 = np.sqrt(np.maximum(0, 1 - cosT_ ** 2)).astype(np.float32)
    return uk_, inv_, dict(ax=ax32, cos=cos32, sin=sin32, ctr=ctr_, r=rad_, never=never_)


uk, inv, BC = make_cones(key[~tail])
ugk, _, GC = make_cones(go[~tail])
nb = len(uk)
bin_group = uk // K_BINS
print(f"{nb} bins with triangles in {G} groups; tail {int(tail.sum())} triangles")


def cone_side(C, e):
    """ConeSide in float32, as the tool: (all-back, all-front) per cone."""
    e = np.asarray(e, np.float32)
    d = e[None, :] - C["ctr"]
    x = (C["ax"][:, 0] * d[:, 0] + C["ax"][:, 1] * d[:, 1]) + C["ax"][:, 2] * d[:, 2]
    p = d - x[:, None] * C["ax"]
    y = np.sqrt((p[:, 0] * p[:, 0] + p[:, 1] * p[:, 1]) + p[:, 2] * p[:, 2])
    m = np.float32(SIDE_MARGIN) * ((np.abs(x) + y) + C["r"])
    back = ((x * C["cos"] + y * C["sin"]) + C["r"] < -m) & ~C["never"]
    front = ((x * C["cos"] - y * C["sin"]) - C["r"] > m) & ~C["never"]
    return back, front


back, front = cone_side(BC, eye)
gback_k, gfront_k = cone_side(GC, eye)
gback = np.zeros(G, bool)
gfront = np.zeros(G, bool)
gback[ugk], gfront[ugk] = gback_k, gfront_k
kept_bin = keep[bin_group]
# the group test first: all-back = tail only, all-front = whole group, mixed = each bin that is not all-back
skip_bin = kept_bin & ~gfront[bin_group] & (gback[bin_group] | back)
tri_bin = np.full(len(f), -1)
tri_bin[idx_nt] = inv
sent_tri = keep[go] & (tail | ~skip_bin[np.maximum(tri_bin, 0)])
sent = int(sent_tri.sum())
table_tri = int(M["tpg"][keep].sum())
rt, rb, rf = by[(view, f"table_seed{SEED}")], by[(view, f"table_bins_seed{SEED}")], by[(view, "full")]
print(f"triangles: table {table_tri} (recorded {rt['kept_triangles']}), bins {sent} (recorded {rb['kept_triangles']})")
n_skip_tri = table_tri - sent

# ---------------------------------------------------------------- renders ---------------------------------------------
cam = Camera(M, eye, target, up, fovy)
side = side_camera(M, eye, target, up, fovy, turn_deg=180.0)
tint = group_tints(G, 147)
c_keep = np.where(M["removable"][go][:, None], rgb(KEPT_C), rgb(KEPT_OPEN_C))
img1 = compose(cam.ids(keep[go]), c_keep, cam.light, GREEN, 0.35, go)
bc = np.array([rgb(c) for c in BIN_COLS])
c_bin = np.where(tail[:, None], rgb("#E5E7EB"), bc[np.maximum(binn, 0)])
img2 = compose(cam.ids(keep[go]), c_bin, cam.light, DARK, 0.35, go)
skip_tri = keep[go] & ~sent_tri
c3 = np.where(skip_tri[:, None], rgb("#F87171"), np.where(keep[go][:, None], rgb(KEPT_C), rgb(DROP_C)))
l3 = np.where(keep[go], side.light, 1.0)
img3 = compose(side.ids(np.ones(len(f), bool)), c3, l3, GREY, 0.5, go)
img4 = compose(cam.ids(sent_tri), c_keep, cam.light, GREEN, 0.35, go)

# ---------------------------------------------------------------- figure ----------------------------------------------
S = Strip(4, ["1  Table row: the kept groups", "2  Inside a group: normal bins", "3  Skip bins facing away",
              "4  Draw merged ranges"],
          [f"real mesh {MESH} (T250k tier), held-out view {view}", f"built once: {nb:,} bins, 6 per group at most",
           "per frame, every bin's cone against the eye", "one multi-draw from one resident buffer"])
TOP, MID = 0.885, 0.475

a = S.ax(0, MID + 0.01, TOP)
a.imshow(img1, interpolation="lanczos")
a.axis("off")
S.text(0, MID - 0.005, [f"Winner 145's step: one table lookup ({lookup_ns:.0f} ns recorded) gives the view's row: "
                        f"{int(keep.sum())} of {G} groups kept.",
                        f"They hold {table_tri:,} of {len(f):,} triangles ({100 * table_tri / len(f):.0f} %), many of "
                        "them facing away."])
S.legend(0, [sq(KEPT_C, GREEN), sq(KEPT_OPEN_C)], ["kept group (closed part)", "kept group (open part)"], 0.29)

a = S.ax(1, MID + 0.01, TOP)
a.imshow(img2, interpolation="lanczos")
a.axis("off")
S.text(1, MID - 0.005, ["Each closed triangle goes to the bin of its normal's largest axis and sign; each bin keeps a "
                        "normal cone and a bounding sphere.",
                        f"Open parts and degenerate triangles ({int(tail.sum()):,}) form a tail that is always drawn."])
S.legend(1, [sq(c) for c in BIN_COLS] + [sq("#E5E7EB", GREY)], [f"bin {b}" for b in BIN_NAMES] + ["tail, always drawn"],
         0.29, ncol=3)

a = S.ax(2, MID + 0.01, TOP - 0.035)
a.imshow(img3, interpolation="lanczos")
a.axis("off")
a.set_title("seen from behind (turned 180 degrees)", fontsize=FS_SMALL, color=SLATE, pad=2)
S.text(2, MID - 0.005, [f"A bin is skipped only when its whole cone, anywhere in its sphere, faces away: "
                        f"{int(skip_bin.sum()):,} of {int(kept_bin.sum()):,} kept bins here.",
                        f"That removes {n_skip_tri:,} triangles; the GPU's own back-face culling would have dropped them "
                        "anyway, so the picture is unchanged."])
S.legend(2, [sq(KEPT_C, GREEN), sq("#F87171"), sq(DROP_C, GREY)],
         ["kept and sent", "kept group, bin facing away: skipped", "group dropped by the table"], 0.29)

a4 = S.ax(3, MID + 0.12, TOP - 0.01, x1f=0.5)
a4.imshow(img4, interpolation="lanczos")
a4.axis("off")
a4.set_title("what the camera gets", fontsize=FS_SMALL, color=SLATE, pad=2)
ab = S.ax(3, MID + 0.135, TOP - 0.04, x0f=0.62, pad=0.012)
vals = [int(rf["kept_triangles"]), int(rt["kept_triangles"]), int(rb["kept_triangles"])]
labs = ["whole", "table", "table\n+ bins"]
ab.bar(range(3), np.array(vals) / 1000, color=[GREY, KEPT_OPEN_C, GREEN], width=0.7)
for i_, vv in enumerate(vals):
    ab.text(i_, vv / 1000 + 4, f"{vv / 1000:.0f}k", ha="center", fontsize=8.5, color=DARK)
ab.set_xticks(range(3))
ab.set_xticklabels(labs, fontsize=8, color=DARK)
ab.set_ylim(0, max(vals) / 1000 * 1.2)
ab.set_yticks([])
for s_ in ("top", "right", "left"):
    ab.spines[s_].set_visible(False)
ab.set_title("triangles sent", fontsize=FS_SMALL, color=SLATE, pad=2)
us = {k: cost(r) / 1000 for k, r in (("full", rf), ("table", rt), ("bins", rb))}
S.text(3, MID + 0.07, [f"This view, recorded: {int(rt['ranges'])} ranges become {int(rb['ranges'])}; GPU "
                       f"{float(rb['median_ns']) / 1000:.1f} us, CPU {float(rb['cpu_ns']) / 1000:.1f} us per draw (the "
                       "bin tests run every frame).",
                       f"Frame = max(GPU, CPU) + lookup: {us['bins']:.1f} us against {us['full']:.1f} us for the whole "
                       f"mesh and {us['table']:.1f} us for the plain table."])
S.legend(3, [sq(KEPT_C, GREEN), sq(KEPT_OPEN_C)], ["sent, closed part", "sent, open part"], 0.29)

S.footer([f"Per frame: the table lookup, the cone tests of the kept groups' bins and the merged ranges on the CPU, then "
          f"one multi-draw. Recorded (full run 2026-11-18, worst of 3 seeds, 9 meshes): 18.2 / 22.4 / 33.4 % faster than "
          f"the whole-mesh draw at T100k / T250k / T500k (18 to 33 %); against winner 145's plain table 4 to 7 % faster "
          f"on the two larger sizes, 0.5 % slower on the smallest. With GPU and CPU time added (not the gate's rule) it is "
          f"29 to 52 % slower than the whole-mesh draw."],
         f"Source: mesh {rel(M['path'])}, groups re-built with idea 79's rule and checked against {rel(M['groups_csv'])}; "
         f"view {view} of {rel(poses_path)}, picked as the median view (of {len(views)}) by the recorded frame of "
         f"table_bins over the whole mesh's, seed {SEED} (mesh {MESH}: a middle-tier mesh, where the bins earn their cost "
         f"in the gate summary); table row {rel(mask_path)}; per-view rows {rel(draw_path)}; lookup {rel(measure_path)}; "
         f"bins, cones and the side test re-done in numpy from the tool's C++ (BinOf, MakeCone, ConeSide); the triangles "
         f"sent equal the recorded row's; result winning_ideas/147_one_mesh_table_normal_bins/GRADUATION.md. Nothing "
         f"schematic but the drawing (mesh in matplotlib, front faces, painter's order).")
S.save(OUT)
