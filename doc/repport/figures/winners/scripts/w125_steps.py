"""Steps figure for winner 125 (the occlusion live cache, rebuilt: a ball cache of draw lists; on a miss a small network
runs once on the CPU, walks idea 100's group tree and writes a short list of group ranges of one resident mesh).
One row of 4 panels on the real mesh, a real recorded camera path, the real network and the real per-frame rows.

  (1) the camera path (240 frames) around the real mesh T100k_3 seen from far, the balls stored at the misses;
  (2) along the path: the camera's distance to the stored ball's centre over the ball radius; inside (<= 1) is a hit;
  (3) the second miss: the camera's 5 input numbers, the network's tree walk (nodes read) and the kept groups, with the
      recorded time of each phase of that miss;
  (4) the kept groups drawn from that camera (and from the side), with the recorded GPU times of that frame.

Data (read, never written):
  mesh, groups  playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_3.obj, idea 79's groups re-built and
                checked against 07_prepare/T100k_3/groups.csv
  path          winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/07_paths/speed_0/T100k_3/camera_paths.csv
  rows          winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/09_live/speed_0/T100k_3/run_frames.csv (the
                tool's per-frame rows: hit, kept triangles, nodes read, phase times, GPU time; its header has the ball
                rule: covering radius, margin, scale)
  tree          winning_ideas/_output/125_occlusion_live_cache_rebuilt/full/05_tree/T100k_3/tree.csv, removable.bin
  network       playground/_output/136_occlusion_node_pruning_cap_usable/full/05_train/T100k_3/seed1337/
                node_net_seed1337.onnx and its tau (state.json source.idea100), run here with onnxruntime on the CPU
                (the run used the native FP16 copy, picked by the engine bench, also on the CPU)
  rule          winning_ideas/125_occlusion_live_cache_rebuilt/scripts/live_rebuilt_core.py (ball_radius, hit_in_ball,
                camera_features, walk_one), loaded by path from playground/125_occlusion_live_cache_rebuilt
  record        winning_ideas/125_occlusion_live_cache_rebuilt/GRADUATION.md, 11_summary/gate_summary.md

Writes doc/repport/figures/winners/w125_steps.png.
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

ID = "125"
OUT = os.path.normpath(os.path.join(HERE, "..", f"w{ID}_steps.png"))
MESH, SEED, PATH_ID = "T100k_3", "1337", 0
WO = os.path.join(REPO, "winning_ideas", "_output", "125_occlusion_live_cache_rebuilt", "full")
ARM = f"net_seed{SEED}"


def load_by_path(name, path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


LC = load_by_path("live_rebuilt_core", os.path.join(REPO, "playground", "125_occlusion_live_cache_rebuilt", "scripts",
                                                     "live_rebuilt_core.py"))

# ---------------------------------------------------------------- data ------------------------------------------------
st = json.load(open(os.path.join(WO, "state.json")))["stages"]
src = st["source"]["outputs"]
mesh_info = src["meshes"][MESH]
rig = np.asarray(mesh_info["rig_centre"], float)
fovy = float(mesh_info["fovy"])
net_info = src["idea100"][MESH]["nets"][SEED]
onnx_path = os.path.join(REPO, net_info["onnx"])
tau = float(net_info["tau"])
rows_path = os.path.join(WO, "09_live", "speed_0", MESH, "run_frames.csv")
head = {}
lines = []
with open(rows_path, newline="") as fh:
    for ln in fh:
        if ln.startswith("#"):
            for tok in ln[1:].split():
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    head[k] = v
        else:
            lines.append(ln)
rows = [r for r in csv.DictReader(lines)]
covering, margin, scale = float(head["covering_radius_rad"]), float(head["margin"]), float(head["live_radius_scale"])
unit = float(head["unit_radius"])
net_rows = {int(r["frame"]): r for r in rows if r["arm"] == ARM and int(r["path"]) == PATH_ID}
full_rows = {int(r["frame"]): r for r in rows if r["arm"] == "full" and int(r["path"]) == PATH_ID}
const_rows = {int(r["frame"]): r for r in rows if r["arm"] == "constant" and int(r["path"]) == PATH_ID}
paths_csv = os.path.join(WO, "07_paths", "speed_0", MESH, "camera_paths.csv")
P = np.loadtxt(paths_csv, delimiter=",", skiprows=1)
P = P[P[:, 1] == PATH_ID]
eyes = P[np.argsort(P[:, 0])][:, 2:5]
nF = len(eyes)

# the ball cache replayed on the path (hit = inside a stored ball)
balls, hits, ratio_in = [], [], []
cur = None
for k, e in enumerate(eyes):
    found = None
    for bi, (c, r) in enumerate(balls):
        if LC.hit_in_ball(e, c, r):
            found = bi
            break
    if found is None:
        r = LC.ball_radius(float(np.linalg.norm(e - rig)), covering, margin, scale)
        balls.append((e.copy(), r))
        found = len(balls) - 1
        hits.append(False)
    else:
        hits.append(True)
    cur = found
    c, r = balls[cur]
    ratio_in.append(np.linalg.norm(e - balls[-1][0]) / balls[-1][1] if not hits[-1] else np.linalg.norm(e - c) / r)
hits = np.array(hits)
rec_hits = np.array([int(net_rows[k]["hit"]) == 1 for k in range(nF)])
assert np.array_equal(hits, rec_hits), (np.flatnonzero(~hits), np.flatnonzero(~rec_hits))
miss_frames = np.flatnonzero(~hits)
print(f"path {PATH_ID}: {nF} frames, misses at {miss_frames.tolist()} (replay equals the tool's rows)")

# per frame: the nearest stored ball (distance over its radius, the smallest over the balls stored so far); a miss
# is a frame where this is above 1 before its own ball is stored
dist_ratio = np.zeros(nF)
stored = []
for k, e in enumerate(eyes):
    dist_ratio[k] = min([np.linalg.norm(e - c) / r for c, r in stored], default=np.inf)
    if not hits[k]:
        stored.append((e.copy(), LC.ball_radius(float(np.linalg.norm(e - rig)), covering, margin, scale)))
M = load_mesh_groups(MESH)
G, f = M["G"], M["f"]
tree_path = os.path.join(WO, "05_tree", MESH, "tree.csv")
T = np.loadtxt(tree_path, delimiter=",", skiprows=1, dtype=np.int64)
left, right, group = T[:, 0], T[:, 1], T[:, 2]
removable = np.fromfile(os.path.join(WO, "05_tree", MESH, "removable.bin"), np.uint8).astype(bool)
assert np.array_equal(removable, M["removable"]), "removable.bin differs from the groups"

import onnxruntime as ort  # noqa: E402
sess = ort.InferenceSession(onnx_path, providers=["CPUExecutionProvider"])
k_miss = int(miss_frames[1]) if len(miss_frames) > 1 else int(miss_frames[0])
eye = eyes[k_miss]
feat = LC.camera_features(eye, rig, unit)
prob = sess.run(None, {"camera": feat[None, :]})[0][0]
kept_g, nodes_read = LC.walk_one(prob, tau, left, right, group, G)
mask = kept_g | ~removable
kept_tri = int(M["tpg"][mask].sum())
r_miss = net_rows[k_miss]
rec_tri, rec_units = int(r_miss["kept_triangles"]), int(r_miss["units_evaluated"])
print(f"miss frame {k_miss}: kept {int(mask.sum())} groups, {kept_tri} triangles (recorded {rec_tri}); nodes read "
      f"{nodes_read} (recorded {rec_units})")
ph = {k: float(r_miss[k]) for k in ("features_ns", "infer_ns", "walk_mask_ns", "ranges_ns", "upload_ns", "cpu_ns")}
hit_lookup = np.mean([float(net_rows[k]["lookup_ns"]) for k in range(nF) if hits[k]])
gpu_net, gpu_full = float(r_miss["gpu_ns_median"]), float(full_rows[k_miss]["gpu_ns_median"])
gpu_const = float(const_rows[k_miss]["gpu_ns_median"])

# ---------------------------------------------------------------- renders ---------------------------------------------
up = np.array([0.0, 1.0, 0.0])
target = rig
mean_dir = (eyes - rig).mean(0)
mean_dir /= np.linalg.norm(mean_dir)
side_dir = np.cross(mean_dir, up)
side_dir /= np.linalg.norm(side_dir)
far_dir = side_dir * 0.85 + up * 0.45 + mean_dir * 0.15
far_dir /= np.linalg.norm(far_dir)
far_eye = rig + far_dir * np.linalg.norm(eyes - rig, axis=1).max() * 3.2
cam0 = Camera(M, far_eye, target, up, fovy)
xy_path, _ = project(eyes, far_eye, cam0.basis, fovy)
lo, hi = xy_path.min(0), xy_path.max(0)
for c, r in balls:
    pc, z = project(c[None, :], far_eye, cam0.basis, fovy)
    rr = r / np.tan(np.radians(fovy) / 2) / z[0]
    lo, hi = np.minimum(lo, pc[0] - rr), np.maximum(hi, pc[0] + rr)
pm, _ = project(M["v"][::50].astype(float), far_eye, cam0.basis, fovy)
lo, hi = np.minimum(lo, pm.min(0)), np.maximum(hi, pm.max(0))
cc, hh = (lo + hi) / 2, (hi - lo).max() / 2 * 1.08
cam0 = Camera(M, far_eye, target, up, fovy, frame_extent=(cc[0] - hh, cc[0] + hh, cc[1] - hh, cc[1] + hh))
go = M["group_of"]
tint = group_tints(G, 125)
img0 = compose(cam0.ids(np.ones(len(f), bool), px=700), tint[go], cam0.light)
cam = Camera(M, eye, target, up, fovy)
side = side_camera(M, eye, target, up, fovy)
kcol = np.where(removable[go][:, None], rgb(KEPT_C), rgb(KEPT_OPEN_C))
img4 = compose(cam.ids(mask[go]), kcol, cam.light, GREEN, 0.35, go)
scol = np.where(mask[go][:, None], kcol, rgb(DROP_C))
img4s = compose(side.ids(np.ones(len(f), bool)), scol, np.where(mask[go], side.light, 1.0), GREY, 0.7, go)

# ---------------------------------------------------------------- figure ----------------------------------------------
S = Strip(4, ["1  A camera path; balls of reuse", "2  Inside the ball: a hit",
              "3  Leaving it: the network runs", "4  Draw the kept groups"],
          [f"real mesh {MESH}, recorded path {PATH_ID} ({nF} frames)", "per frame: is the camera in a stored ball?",
           f"on the CPU, once; idea 100's tree of {len(left)} nodes", "ranges of one resident mesh, one multi-draw"])
TOP, MID = 0.885, 0.475

a1 = S.ax(0, MID + 0.01, TOP)
a1.imshow(img0, interpolation="lanczos", extent=(0, 700, 700, 0))
pp = cam0.to_px(eyes, px=700)
a1.plot(pp[:, 0], pp[:, 1], "-", color=SLATE, lw=1.0)
a1.plot(pp[hits, 0], pp[hits, 1], "o", ms=2.2, mfc=SKY, mec="none")
for k in miss_frames:
    c, r = balls[[i for i, (cb, _) in enumerate(balls) if np.allclose(cb, eyes[k])][0]]
    pc = cam0.to_px(c[None, :], px=700)[0]
    _, z = project(c[None, :], far_eye, cam0.basis, fovy)
    rr = r / np.tan(np.radians(fovy) / 2) / z[0] / (2 * hh) * 700
    a1.add_patch(Circle(pc, rr, fc=ORANGE, ec=RUST, lw=1.2, alpha=0.13))
    a1.add_patch(Circle(pc, rr, fill=False, ec=RUST, lw=1.2))
    a1.plot([pc[0]], [pc[1]], "o", ms=9, mfc=ORANGE, mec=RUST)
    a1.text(pc[0] + 12, pc[1] - 12, f"frame {k}", fontsize=FS_SMALL, color=RUST, fontweight="bold")
pr = cam0.to_px(rig[None, :], px=700)[0]
a1.annotate("the mesh, to scale", xy=(pr[0] + 6, pr[1] - 4), xytext=(pr[0] + 90, pr[1] + 20), fontsize=FS_SMALL,
            color=DARK, fontweight="bold", va="center", arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.0))
a1.set_xlim(0, 700)
a1.set_ylim(700, 0)
a1.axis("off")
S.text(0, MID - 0.005, [f"The camera walks {nF} frames at 0.03 rad per frame, {np.linalg.norm(eyes - rig, axis=1).min() / unit:.0f}"
                        f" to {np.linalg.norm(eyes - rig, axis=1).max() / unit:.0f} unit radii from the mesh centre (the idea's scale).",
                        f"A ball is stored where the network ran: {len(miss_frames)} balls, so {int(hits.sum())} of {nF} "
                        f"frames are hits ({100 * hits.mean():.1f} %; 99.4 % over the whole run)."])
S.legend(0, [Line2D([], [], color=SLATE, lw=1.0, marker="o", ms=3, mfc=SKY, mec="none"),
             Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8), sq("#FDE2C8", RUST)],
         ["camera positions (hits)", "a miss: network runs, ball stored", "the stored ball (seen from far)"], 0.29)

a2 = S.ax(1, MID + 0.105, TOP - 0.02, pad=0.03)
fr = np.arange(nF)
a2.axhspan(0, 1, color="#E0F2FE", zorder=0)
a2.axhline(1, color=RUST, lw=1.2, ls=(0, (4, 2)))
fin = np.isfinite(dist_ratio)
a2.plot(fr[fin], dist_ratio[fin], "-", color=SKY, lw=1.8)
mm = [k for k in miss_frames if np.isfinite(dist_ratio[k])]
a2.plot(mm, dist_ratio[mm], "o", ms=9, mfc=ORANGE, mec=RUST, zorder=4)
a2.annotate("frame 0: no ball yet", xy=(0, 1.32), fontsize=FS_SMALL, color=RUST)
a2.set_xlim(-3, nF + 3)
a2.set_ylim(-0.05, max(1.45, dist_ratio[fin].max() * 1.1))
a2.set_xlabel("frame", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.set_ylabel("nearest ball: distance / radius", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.text(nF * 0.70, 0.05, "inside: hit", fontsize=FS_SMALL, color="#0369A1")
a2.tick_params(labelsize=8, colors=SLATE, length=2)
for sp in a2.spines.values():
    sp.set_color(GREY)
r0 = balls[0][1]
S.text(1, MID + 0.03, [f"Ball radius = 2 x distance x sin(covering / 2) x 1.01: {r0:.1f} units here, about "
                       f"{r0 / unit:.1f} unit radii (covering {np.degrees(covering):.0f} degrees).",
                       f"A hit costs a ball test, about {hit_lookup:.0f} ns recorded on this path, and reuses the saved "
                       "draw list."])
S.legend(1, [Line2D([], [], color=SKY, lw=1.8), Line2D([], [], color=RUST, lw=1.2, ls=(0, (4, 2))),
             Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8)],
         ["distance to the nearest stored ball / radius", "the ball's edge", "outside every ball: a miss"], 0.29)

# panel 3: features, tree walk, kept groups
a3 = S.ax(2, MID + 0.02, TOP - 0.11, pad=0.014)
always = mask & ~removable
cols3 = np.where(kept_g & removable, GREEN, np.where(always, KEPT_OPEN_C, "#D1D5DB"))
square_grid(a3, list(cols3), 49, frame=ORANGE)
a3.set_title(f"{G} groups, one square each (group id order)", fontsize=FS_SMALL, color=SLATE, pad=3)
S.ov.text(S.X[2] + 0.010, TOP - 0.025, "input: " + ", ".join(f"{x:.3f}" for x in feat[:4]) + ", 1",
          fontsize=FS_SMALL, color=DARK, va="center", family="DejaVu Sans Mono")
S.ov.text(S.X[2] + 0.010, TOP - 0.055, f"(direction x, y, z; log distance; bias) -> {len(left)} keep chances",
          fontsize=FS_SMALL, color=SLATE, va="center")
S.text(2, MID - 0.005, [f"Frame {k_miss}: the walk reads {nodes_read} of {len(left)} tree nodes (a node under its cut "
                        f"drops its whole branch) and keeps {int(mask.sum())} groups.",
                        f"Recorded for this miss: features {ph['features_ns'] / 1000:.1f}, network "
                        f"{ph['infer_ns'] / 1000:.1f}, walk {ph['walk_mask_ns'] / 1000:.1f}, ranges "
                        f"{ph['ranges_ns'] / 1000:.1f} us; {ph['cpu_ns'] / 1000:.0f} us in all, once."])
S.legend(2, [sq(GREEN), sq(KEPT_OPEN_C), sq("#D1D5DB")],
         [f"kept by the network ({int((kept_g & removable).sum())})", f"open part, always drawn ({int(always.sum())})",
          f"dropped ({int((~mask).sum())})"], 0.29)

# panel 4
a4 = S.ax(3, MID + 0.10, TOP - 0.02, x1f=0.5)
a4.imshow(img4, interpolation="lanczos")
a4.axis("off")
a4.set_title("what the camera gets", fontsize=FS_SMALL, color=SLATE, pad=2)
a4s = S.ax(3, MID + 0.10, TOP - 0.02, x0f=0.5)
a4s.imshow(img4s, interpolation="lanczos")
a4s.axis("off")
a4s.set_title("same groups, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
S.ov.text(S.X[3] + S.W[3] / 2, MID + 0.075, f"{kept_tri:,} of {len(f):,} triangles sent ({100 * kept_tri / len(f):.0f} %)",
          ha="center", fontsize=12, fontweight="bold", color=RUST)
S.text(3, MID + 0.035, [f"Recorded on this frame: {rec_tri:,} triangles and {rec_units} nodes read, equal to the replay; "
                        f"GPU {gpu_net / 1000:.1f} us against {gpu_full / 1000:.1f} us for the whole mesh.",
                        f"A fixed list with no network (the constant mask) drew in {gpu_const / 1000:.1f} us."])
S.legend(3, [sq(KEPT_C, GREEN), sq(KEPT_OPEN_C), sq(DROP_C, GREY)],
         ["kept group, drawn", "open part, always drawn", "dropped group (ghost, not drawn)"], 0.29)

S.footer([f"Per frame: a ball test; on a miss, features + network + tree walk + range list on the CPU (once), then one "
          f"multi-draw of one resident mesh. Recorded (full run 2026-11-17, worst of 3 seeds, every cost counted): 15.7 / "
          f"12.9 / 25.3 % faster than the whole-mesh draw at T100k / T250k / T500k (13 to 25 %). But the fixed list with no "
          f"network was faster still (0.25 / 0.10 / 0.20 of the whole-mesh draw), so the network earned nothing."],
         f"Source: mesh {rel(M['path'])}, groups re-built with idea 79's rule and checked against {rel(M['groups_csv'])}; "
         f"path {PATH_ID} (the first of 8) of {rel(paths_csv)}; per-frame rows and the ball rule's numbers {rel(rows_path)} "
         f"(arm {ARM}; the replayed hits equal the rows' hit column); tree and removable flags {rel(tree_path)}; network "
         f"{rel(onnx_path)} (tau {tau:.4g}) run here with onnxruntime on the CPU; rule functions "
         f"playground/125_occlusion_live_cache_rebuilt/scripts/live_rebuilt_core.py; result "
         f"winning_ideas/125_occlusion_live_cache_rebuilt/GRADUATION.md. Schematic: panel 1's far camera (picked to show the"
         f" path) and its ball circles (projected at the ball centre's depth); the mesh is drawn in matplotlib.")
S.save(OUT)
