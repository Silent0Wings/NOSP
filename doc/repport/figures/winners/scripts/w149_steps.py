"""Steps figure for winner 149 (GPU-resident visibility, its best variant V3: a table of stored answers by camera cell,
the network on the GPU only on a table miss). One row of 4 panels on the real mesh, the real network and the real timing.

  (1) the real mesh T100k_3 from the picked held-out view, every part drawn (the whole-mesh draw);
  (2) the view walked as a camera path (64 frames, 4 degrees out and back), each frame's camera cell (2-degree cells);
      a cell seen for the first time is a table miss (the network runs), every other frame is a hit;
  (3) a table miss: the network's answer for every part at the view's own pose (numpy mirror of the compute shader,
      visibility_core.numpy_logits on the exported weights), against the tool's exact pixel counts (holes shown);
  (4) a table hit: only the kept parts are drawn, with the recorded frame times of this view.

Data (read, never written):
  mesh, parts   playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_3.obj, idea 79's groups re-built and
                checked against 07_prepare/T100k_3/groups.csv; the tool's part records (first index, count, sphere, cone)
                playground/_output/149_gpu_resident_visibility/full/03_labels/T100k_3/held_parts.bin (counts checked)
  views         playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T100k_3/poses.csv (rows of the timed views)
  rig, unit     winning_ideas/_output/149_gpu_resident_visibility/full/state.json (source)
  network       winning_ideas/_output/149_gpu_resident_visibility/full/05_export/T100k_3/seed1337_all.x149net (FP32, its
                calibrated hide cut inside)
  exact labels  playground/_output/149_gpu_resident_visibility/full/03_labels/T100k_3/held_counts.bin (pixels per part)
  timing        winning_ideas/_output/149_gpu_resident_visibility/full/08_timing/T100k_3/run_time.csv (seed 1337 rows)
  cache rules   playground/149_gpu_resident_visibility/scripts/visibility_core.py (zone_key, path_eyes, features,
                numpy_logits, expected_net_runs, frame_cost), loaded by path, never changed
  record        winning_ideas/149_gpu_resident_visibility/GRADUATION.md

Writes doc/repport/figures/winners/w149_steps.png.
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
import importlib.util

ID = "149"
OUT = os.path.normpath(os.path.join(HERE, "..", f"w{ID}_steps.png"))
MESH, SEED = "T100k_3", "1337"
W149 = os.path.join(REPO, "winning_ideas", "_output", "149_gpu_resident_visibility", "full")
P149 = os.path.join(REPO, "playground", "_output", "149_gpu_resident_visibility", "full")


def load_by_path(name, path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


VC = load_by_path("visibility_core_149", os.path.join(REPO, "playground", "149_gpu_resident_visibility", "scripts",
                                                      "visibility_core.py"))


def read_time(path):
    head, rows = {}, []
    with open(path, newline="") as fh:
        lines = []
        for ln in fh:
            if ln.startswith("# ") and "=" in ln:
                k, v = ln[2:].strip().split("=", 1)
                head[k] = v
            elif not ln.startswith("#"):
                lines.append(ln)
    for r in csv.DictReader(lines):
        rows.append(r)
    return head, rows


# ---------------------------------------------------------------- data ------------------------------------------------
M = load_mesh_groups(MESH)
G, f = M["G"], M["f"]
parts = VC.read_parts(os.path.join(P149, "03_labels", MESH, "held_parts.bin"))
assert len(parts) == G and np.array_equal(parts["count"] // 3, M["tpg"]), "part records differ from the groups"
held_rows = np.loadtxt(os.path.join(P149, "03_labels", MESH, "held_rows.txt"), dtype=np.int64).reshape(-1)
held_counts = np.fromfile(os.path.join(P149, "03_labels", MESH, "held_counts.bin"), np.uint32).reshape(len(held_rows), G)
src = json.load(open(os.path.join(W149, "state.json")))["stages"]["source"]["outputs"]["meshes"][MESH]
rig, unit = np.asarray(src["rig_centre"], float), float(src["unit_radius"])
net_path = os.path.join(W149, "05_export", MESH, f"seed{SEED}_all.x149net")
net = VC.unpack_weights(open(net_path, "rb").read())
zc = VC.zcut(net["hide_threshold"])
time_csv = os.path.join(W149, "08_timing", MESH, "run_time.csv")
head, trows = read_time(time_csv)
frames, amp, zone, spo = int(head["frames"]), float(head["path_amp_deg"]), float(head["zone_deg"]), float(
    head["shells_per_octave"])
by = {(int(r["view"]), r["arm"]): r for r in trows}
views = sorted({int(r["view"]) for r in trows})


def fc(r):
    return float(VC.frame_cost([float(r["cold_ns"])], [float(r["warm_ns"])], [float(r["host_submit_ns"])],
                               [float(r["host_decide_ns"])])[0])


ratio = {v: fc(by[(v, f"v3_seed{SEED}")]) / fc(by[(v, "whole")]) for v in views}
order_v = sorted(views, key=lambda v: ratio[v])
view = order_v[len(order_v) // 2]
poses, poses_path = read_poses(MESH)
eye, target, up, fovy = poses[view]
print(f"view {view}: V3 / whole = {ratio[view]:.3f} (median of {len(views)} views)")
r_whole, r_v3 = by[(view, "whole")], by[(view, f"v3_seed{SEED}")]
us_whole, us_v3 = fc(r_whole) / 1000, fc(r_v3) / 1000
runs_cold, runs_warm = int(r_v3["net_runs_cold"]), int(r_v3["net_runs_warm"])
kept_rec = float(r_v3["kept_parts"]) / float(r_v3["audited_frames"])
vis_rec = float(r_v3["visible_parts"]) / float(r_v3["audited_frames"])

# the path and its cells
eyes = VC.path_eyes(eye, target, up, frames, amp)
keys = [VC.zone_key(e, rig, unit, zone, spo) for e in eyes]
exp_runs = VC.expected_net_runs(eyes, rig, unit, zone, spo)["v3"]
first_seen = []
seen = set()
for k in keys:
    first_seen.append(k not in seen)
    seen.add(k)
print(f"cells on the path: {len(seen)}; expected runs {exp_runs}; measured {runs_cold}, {runs_warm}")

# the network at the view's own pose (frame 0 of the path)
fwd = (target - eye) / np.linalg.norm(target - eye)
logits = VC.numpy_logits(net, VC.features(parts, eye, fwd, rig, unit))
keep = logits >= zc
row = int(np.flatnonzero(held_rows == view)[0])
visible = held_counts[row] > 0
holes = visible & ~keep
kept_n, vis_n, hole_n = int(keep.sum()), int(visible.sum()), int(holes.sum())
hole_px = int(held_counts[row][holes].sum())
vis_px = int(held_counts[row].sum())
kept_tri = int(M["tpg"][keep].sum())
print(f"network: keeps {kept_n} parts ({kept_tri} triangles), visible {vis_n}, holes {hole_n} ({hole_px} of {vis_px} px);"
      f" recorded mean kept {kept_rec:.1f}, visible {vis_rec:.1f}")

# ---------------------------------------------------------------- renders ---------------------------------------------
cam = Camera(M, eye, target, up, fovy)
side = side_camera(M, eye, target, up, fovy)
go = M["group_of"]
tint = group_tints(G, 149)
img1 = compose(cam.ids(np.ones(len(f), bool)), tint[go], cam.light, DARK, 0.55, go)
kcol = np.where(visible[go][:, None], rgb(KEPT_C), rgb(KEPT_OPEN_C))
img4 = compose(cam.ids(keep[go]), kcol, cam.light, GREEN, 0.35, go)
scol = np.where(keep[go][:, None], kcol, rgb(DROP_C))
img4s = compose(side.ids(np.ones(len(f), bool)), scol, np.where(keep[go], side.light, 1.0), GREY, 0.7, go)

# ---------------------------------------------------------------- figure ----------------------------------------------
S = Strip(4, ["1  Whole mesh: every part drawn", "2  Walk the view; look up its cell",
              "3  Table miss: the network runs", "4  Table hit: draw the stored list"],
          [f"real mesh {MESH} (T100k tier), held-out view {view}", f"{frames}-frame path, {amp:.0f} degrees out and back",
           f"on the GPU, one thread per part ({G} parts)", "one indirect multi-draw of the kept parts"])
TOP, MID = 0.885, 0.475

# panel 1
a = S.ax(0, MID + 0.01, TOP)
a.imshow(img1, interpolation="lanczos")
a.axis("off")
y = S.text(0, MID - 0.005, [f"All {G} parts, {len(f):,} triangles, one draw call.",
                            f"Only {vis_n} parts have pixels from here (the tool's exact pixel count); the rest are "
                            "behind or hidden, yet drawn.",
                            f"Recorded: {us_whole:.1f} us per frame on this view."])
S.legend(0, [sq("#E2E8F0", DARK), Line2D([], [], color=DARK, lw=1.0)],
         ["one patch = one part (at most 64 triangles)", "part border"], 0.29)

# panel 2: the path in (azimuth, elevation) with the 2-degree cells
d = eyes - rig
dist = np.linalg.norm(d, axis=1)
el = np.degrees(np.arcsin(d[:, 1] / dist))
az = np.degrees(np.arctan2(d[:, 2], d[:, 0])) % 360
a2 = S.ax(1, MID + 0.135, TOP - 0.01, pad=0.03)
ax0, ax1 = az.min() - 1.6, az.max() + 1.6
ey0, ey1 = el.mean() - 0.22 * (ax1 - ax0), el.mean() + 0.22 * (ax1 - ax0)
bands = int(round(180.0 / zone))
visited = {(k[1], k[2]) for k in keys}
for b in range(bands):
    lo_e, hi_e = -90 + b * 180 / bands, -90 + (b + 1) * 180 / bands
    if hi_e < ey0 or lo_e > ey1:
        continue
    mid = (b + 0.5) / bands * 180.0 - 90.0
    cells = max(1, int(round(360.0 * np.cos(np.radians(mid)) / zone)))
    wdeg = 360.0 / cells
    for c in range(int(ax0 // wdeg) - 1, int(ax1 // wdeg) + 2):
        c0 = c * wdeg
        fcol = "#FFF4EA" if (b, c % cells) in visited else "white"
        a2.add_patch(Rectangle((c0, lo_e), wdeg, hi_e - lo_e, fc=fcol, ec=GREY, lw=0.8))
a2.plot(az, el, "-", color=SLATE, lw=1.0, zorder=3)
miss = np.array(first_seen)
a2.plot(az[~miss], el[~miss], "o", ms=4.0, mfc=SKY, mec="white", mew=0.4, zorder=4)
a2.plot(az[miss], el[miss], "o", ms=8.5, mfc=ORANGE, mec=RUST, mew=0.8, zorder=5)
a2.plot([az[0]], [el[0]], marker="*", ms=15, mfc=DARK, mec="white", zorder=6)
a2.set_xlim(ax0, ax1)
a2.set_ylim(ey0, ey1)
a2.set_aspect("equal", adjustable="datalim")
a2.set_xlabel("azimuth around the mesh (degrees)", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.set_ylabel("elevation (degrees)", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.tick_params(labelsize=8, colors=SLATE, length=2)
for sp in a2.spines.values():
    sp.set_color(GREY)
shells = sorted({k[0] for k in keys})
cells2 = len({(k[1], k[2]) for k in keys})
note = (f" The camera sits on a shell border ({np.linalg.norm(eye - rig) / unit:.2f} x the unit radius): rounding flips "
        f"the shell, so {cells2} cells give {len(seen)} keys." if len(shells) > 1 else "")
y = S.text(1, MID + 0.06, [f"Cell key: distance shell, {zone:.0f}-degree elevation band, azimuth cell; then one "
                           "table read." + note,
                           f"Cold pass: {len(seen)} new keys = {exp_runs[0]} network runs ({runs_cold} measured). Warm "
                           f"pass: {exp_runs[1]} ({runs_warm} measured). {2 * frames - runs_cold - runs_warm} of "
                           f"{2 * frames} frames are hits."])
S.legend(1, [Line2D([], [], marker="*", ls="", mfc=DARK, mec="white", ms=11),
             Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8),
             Line2D([], [], marker="o", ls="", mfc=SKY, mec="white", ms=5), sq("#FFF4EA", GREY)],
         ["the view's own pose (frame 0)", "new key: table miss, network runs", "cell already filled: hit",
          "cell the path crosses"], 0.29, ncol=1)

# panel 3: the network's answer per part
a3 = S.ax(2, MID + 0.02, TOP - 0.03, pad=0.014)
cols3 = np.where(keep & visible, GREEN, np.where(keep, KEPT_OPEN_C, np.where(visible, RED, "#D1D5DB")))
square_grid(a3, list(cols3), 49, frame=ORANGE)
a3.set_title(f"{G} parts, one square each (part id order)", fontsize=FS_SMALL, color=SLATE, pad=3)
y = S.text(2, MID - 0.005, [f"Inputs per part: 15 numbers (camera, distance, part sphere and normal cone) and the part's "
                            "learned code; a logit below the cut hides the part.",
                            f"Here: kept {kept_n} of {G} parts; {vis_n} are truly visible; holes (visible but hidden): "
                            f"{hole_n} part, {hole_px} of {vis_px:,} pixels."])
S.legend(2, [sq(GREEN), sq(KEPT_OPEN_C), sq("#D1D5DB"), sq(RED)],
         [f"kept, visible ({int((keep & visible).sum())})", f"kept, not visible ({int((keep & ~visible).sum())})",
          f"hidden, not visible ({int((~keep & ~visible).sum())})", f"hidden but visible: hole ({hole_n})"], 0.29, ncol=1)

# panel 4: the stored list drawn
a4 = S.ax(3, MID + 0.10, TOP - 0.02, x1f=0.5)
a4.imshow(img4, interpolation="lanczos")
a4.axis("off")
a4.set_title("what the camera gets", fontsize=FS_SMALL, color=SLATE, pad=2)
a4s = S.ax(3, MID + 0.10, TOP - 0.02, x0f=0.5)
a4s.imshow(img4s, interpolation="lanczos")
a4s.axis("off")
a4s.set_title("same list, seen from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
S.ov.text(S.X[3] + S.W[3] / 2, MID + 0.075, f"{kept_tri:,} of {len(f):,} triangles sent ({100 * kept_tri / len(f):.0f} %)",
          ha="center", fontsize=12, fontweight="bold", color=RUST)
y = S.text(3, MID + 0.035, [f"No network on a hit: the cell's stored list feeds the indirect draw.",
                            f"This view, frame time with every cost: V3 {us_v3:.1f} us against {us_whole:.1f} us for the "
                            f"whole mesh ({100 * (1 - us_v3 / us_whole):.0f} % less)."])
S.legend(3, [sq(KEPT_C, GREEN), sq(KEPT_OPEN_C), sq(DROP_C, GREY)],
         ["kept part, visible", "kept part, not visible", "hidden part (ghost, not drawn)"], 0.29, ncol=1)

S.footer([f"Per frame: the cell key and one table read on the host, then one indirect multi-draw; the network (a compute "
          f"shader, weights in a GPU buffer) runs only on a new cell. Recorded (full run 2026-11-19): V3 is 36.5 / 37.2 / "
          f"51.8 % faster than the whole-mesh draw at T100k / T250k / T500k (37 to 52 %), worst of 3 seeds, 9 meshes. "
          f"Slow camera only: above about 0.3 / 0.7 / 1.8 degrees per frame it loses (idea 163). Live GPU culling, its "
          f"other gate baseline, is weak (slower than the whole-mesh draw)."],
         f"Source: mesh {rel(M['path'])}, groups re-built with idea 79's rule and checked against {rel(M['groups_csv'])}; "
         f"parts {rel(os.path.join(P149, '03_labels', MESH, 'held_parts.bin'))} (counts equal the groups); view {view} of "
         f"{rel(poses_path)}, picked as the median view (of {len(views)}) by V3's frame time over the whole mesh's, seed "
         f"{SEED}; path, cells and rule from playground/149_gpu_resident_visibility/scripts/visibility_core.py; network "
         f"{rel(net_path)} run here in numpy (the shader's float32 mirror, numpy_logits; the timed run used the GPU); exact "
         f"pixels {rel(os.path.join(P149, '03_labels', MESH, 'held_counts.bin'))}; times {rel(time_csv)} (max(GPU, host "
         f"submit) + host decide); result winning_ideas/149_gpu_resident_visibility/GRADUATION.md. Schematic: none of the "
         f"numbers; the cell map is a flat azimuth / elevation picture; mesh drawn in matplotlib (front faces, painter's order).")
S.save(OUT)
