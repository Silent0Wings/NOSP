"""Steps figure for winner 180 (two-layer prefetch on winner 160's onion cache: layer 2 watches the camera and runs the
network one frame early, for the zone the camera is about to enter, so the frame that leaves the old zone finds a ready
list). One row of 4 panels on the real camera path, the real rule, the real per-frame profile and the real mesh.

  (1) winner 160's cache (V2) on its own path (64 frames, 4 degrees out and back, cold pass then warm pass) for the
      picked view: the stored zones and the frames where the camera leaves a zone and the network runs;
  (2) what those frames cost: this view's recorded profile (mean of hit frames, of network frames, of prefetch frames)
      for V2, two160 and the whole-mesh draw;
  (3) the two-layer rule (two160, the frozen setting) on the same path: the prefetches issued ahead and their zones, the
      few frames where layer 1 still runs the network;
  (4) the list a prefetch made, drawn (the network's answer at the prefetch anchor, numpy mirror of the shader), and this
      view's frame-time spread for V2 and two160.

Data (read, never written):
  setting       winning_ideas/_output/180_two_layer_prefetch_onion/full/06_tune/frozen_settings.json (chosen) and
                winning_ideas/180_two_layer_prefetch_onion/configs (v2_setting: 1 list, 2 degrees)
  rule          playground/180_two_layer_prefetch_onion/scripts/two_layer_rule.py (TwoLayerCache, float32 zone test) and
                paths.py (own_path); loaded by path, never changed
  profile       winning_ideas/_output/180_two_layer_prefetch_onion/full/09_profile/T100k_3/own/frames_frames.csv
  mesh, parts   playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_3.obj (idea 79's groups re-built and
                checked against 07_prepare/T100k_3/groups.csv); parts and exact pixel counts
                playground/_output/149_gpu_resident_visibility/full/03_labels/T100k_3/held_parts.bin, held_counts.bin
  network       playground/_output/149_gpu_resident_visibility/full/05_export/T100k_3/seed1337_all.x149net (the weights
                this idea's config names)
  views         playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T100k_3/poses.csv
  record        winning_ideas/180_two_layer_prefetch_onion/GRADUATION.md, 13_summary gate summary

Writes doc/repport/figures/winners/w180_steps.png.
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

ID = "180"
OUT = os.path.normpath(os.path.join(HERE, "..", f"w{ID}_steps.png"))
MESH, SEED = "T100k_3", "1337"
WO = os.path.join(REPO, "winning_ideas", "_output", "180_two_layer_prefetch_onion", "full")
P149 = os.path.join(REPO, "playground", "_output", "149_gpu_resident_visibility", "full")
S180 = os.path.join(REPO, "playground", "180_two_layer_prefetch_onion", "scripts")


def load_by_path(name, path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


VC = load_by_path("visibility_core_149", os.path.join(REPO, "playground", "149_gpu_resident_visibility", "scripts",
                                                      "visibility_core.py"))
R = load_by_path("two_layer_rule", os.path.join(S180, "two_layer_rule.py"))
PA = load_by_path("paths", os.path.join(S180, "paths.py"))

# ---------------------------------------------------------------- data ------------------------------------------------
cfg_json = json.load(open(os.path.join(REPO, "winning_ideas", "180_two_layer_prefetch_onion", "configs",
                                       [c for c in os.listdir(os.path.join(REPO, "winning_ideas",
                                                                           "180_two_layer_prefetch_onion", "configs"))
                                        if c.endswith(".json")][0])))
v2s = cfg_json["v2_setting"]
frozen_path = os.path.join(WO, "06_tune", "frozen_settings.json")
chosen = json.load(open(frozen_path))["settings"]["chosen"]
base = dict(K=int(v2s["K"]), zone_deg=float(v2s["zone_deg"]), shells_per_octave=float(v2s["shells_per_octave"]))
cfg_v2 = R.TwoLayerConfig(**base)
cfg_two = R.TwoLayerConfig(**base, mode="arc2", **chosen)

prof_path = os.path.join(WO, "09_profile", MESH, "own", "frames_frames.csv")
head, lines = {}, []
with open(prof_path, newline="") as fh:
    for ln in fh:
        if ln.startswith("# ") and "=" in ln:
            k, v = ln[2:].strip().split("=", 1)
            head[k] = v
        elif not ln.startswith("#"):
            lines.append(ln)
acc = {}
for r in csv.DictReader(lines):
    acc.setdefault((int(r["view"]), r["arm"]), []).append({k: float(v) for k, v in r.items() if k not in ("view", "arm")})
prof = {k: {c: float(np.mean([x[c] for x in v])) for c in v[0]} for k, v in acc.items()}
views = sorted({v for (v, a) in prof})
ratio = {v: prof[(v, "two160")]["mean_ns"] / prof[(v, "v2")]["mean_ns"] for v in views}
order_v = sorted(views, key=lambda v: ratio[v])
view = order_v[len(order_v) // 2]
frames, amp = int(head["frames"]), float(head["path_amp_deg"])
print(f"view {view}: two160 / v2 mean frame = {ratio[view]:.3f} (median of {len(views)} profiled views)")

M = load_mesh_groups(MESH)
G, f = M["G"], M["f"]
parts = VC.read_parts(os.path.join(P149, "03_labels", MESH, "held_parts.bin"))
assert len(parts) == G and np.array_equal(parts["count"] // 3, M["tpg"]), "part records differ from the groups"
held_rows = np.loadtxt(os.path.join(P149, "03_labels", MESH, "held_rows.txt"), dtype=np.int64).reshape(-1)
held_counts = np.fromfile(os.path.join(P149, "03_labels", MESH, "held_counts.bin"), np.uint32).reshape(len(held_rows), G)
src = json.load(open(os.path.join(REPO, "winning_ideas", "_output", "149_gpu_resident_visibility", "full",
                                  "state.json")))["stages"]["source"]["outputs"]["meshes"][MESH]
rig, unit = np.asarray(src["rig_centre"], float), float(src["unit_radius"])
net_path = os.path.join(P149, "05_export", MESH, f"seed{SEED}_all.x149net")
net = VC.unpack_weights(open(net_path, "rb").read())
zc = VC.zcut(net["hide_threshold"])
poses, poses_path = read_poses(MESH)
eye, target, up, fovy = poses[view]
eyes = PA.own_path(eye, target, up, frames, amp)


def angle(a):
    a, b = np.asarray(a, float) - rig, eye - rig
    return float(np.degrees(np.arccos(np.clip(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)), -1, 1))))


def replay(cfg):
    cache = R.TwoLayerCache(cfg, rig, unit, "float32")
    ev = []
    t = 0
    for p in range(2):
        for e in eyes:
            ev.append(cache.step(e, t))
            t += 1
    return ev


ev_v2, ev_two = replay(cfg_v2), replay(cfg_two)
runs_v2 = np.array([e["runs"] for e in ev_v2])
runs_two = np.array([e["runs"] for e in ev_two])
pf_two = np.array([e["prefetch_started"] for e in ev_two])
pv, pt = prof[(view, "v2")], prof[(view, "two160")]
print(f"replay: V2 runs {runs_v2.sum()} (profile {pv['run_frames']:.0f}); two160 runs {runs_two.sum()} (profile "
      f"{pt['run_frames']:.0f}), prefetch frames {int((pf_two > 0).sum())} (profile {pt['prefetch_frames']:.0f})")
offs = np.array([angle(e) for e in eyes])
all_offs = np.concatenate([offs, offs])
n2 = len(all_offs)

# the list a prefetch made: the first anchor issued by layer 2
first_pf = int(np.flatnonzero(pf_two)[0])
anchor = np.asarray(ev_two[first_pf]["anchors"][0], float)
fwd_a = (target - anchor) / np.linalg.norm(target - anchor)
keep = VC.numpy_logits(net, VC.features(parts, anchor, fwd_a, rig, unit)) >= zc
row = int(np.flatnonzero(held_rows == view)[0])
visible = held_counts[row] > 0
kept_n, kept_tri = int(keep.sum()), int(M["tpg"][keep].sum())
print(f"prefetch at frame {first_pf}, anchor {angle(anchor):.2f} deg from the view: keeps {kept_n} parts")
cam = Camera(M, anchor, target, up, fovy)
side = side_camera(M, anchor, target, up, fovy)
go = M["group_of"]
kcol = np.where(visible[go][:, None], rgb(KEPT_C), rgb(KEPT_OPEN_C))
img4 = compose(cam.ids(keep[go]), kcol, cam.light, GREEN, 0.35, go)
scol = np.where(keep[go][:, None], kcol, rgb(DROP_C))
img4s = compose(side.ids(np.ones(len(f), bool)), scol, np.where(keep[go], side.light, 1.0), GREY, 0.7, go)
pw = prof[(view, "whole")]

# ---------------------------------------------------------------- figure ----------------------------------------------
S = Strip(4, ["1  Winner 160: each exit runs it", "2  That frame is a slow frame", "3  Layer 2 runs it one frame early",
              "4  The ready list is drawn"],
          [f"real mesh {MESH}, held-out view {view}, its own path", f"this view's recorded profile, {n2} frames",
           "the same path, the frozen two-layer rule", "prefetched list at its anchor, one multi-draw"])
TOP, MID = 0.885, 0.475


def path_axes(i, ev, runs, pf=None):
    a = S.ax(i, MID + 0.135, TOP - 0.01, pad=0.03)
    last = {}
    zones = []
    for k, e in enumerate(ev):
        if e["runs"]:
            zones.append((k, angle(e["serving"]), e["zone"], ORANGE))
        for an in e.get("anchors", []) if pf is not None else []:
            zones.append((k, angle(an), cfg_two.zone_deg if e["zone"] is None else e["zone"], "#8B5CF6"))
    for k0, c, z, col in zones:
        a.add_patch(Rectangle((k0 - 0.5, c - z / 2), min(n2 - k0, 18), z, fc=col, ec=col, lw=0.8, alpha=0.16, zorder=1))
    a.axvline(frames - 0.5, color=GREY, lw=1.0, ls=(0, (3, 2)))
    a.text(frames / 2, amp + 2.5, "cold pass", ha="center", fontsize=FS_SMALL, color=SLATE)
    a.text(frames * 1.5, amp + 2.5, "warm pass", ha="center", fontsize=FS_SMALL, color=SLATE)
    a.plot(np.arange(n2), all_offs, "-", color=SLATE, lw=0.8, zorder=2)
    hit = runs == 0
    a.plot(np.flatnonzero(hit), all_offs[hit], "o", ms=3.0, mfc=SKY, mec="none", zorder=3)
    if pf is not None:
        kk = np.flatnonzero(pf)
        a.plot(kk, all_offs[kk], "^", ms=9, mfc="#8B5CF6", mec="#5B21B6", zorder=5)
        for k in kk:
            for an in ev[k]["anchors"]:
                a.annotate("", xy=(k + 3, angle(an)), xytext=(k, all_offs[k]),
                           arrowprops=dict(arrowstyle="-|>", color="#5B21B6", lw=1.0, mutation_scale=8), zorder=6)
    rr = np.flatnonzero(runs)
    a.plot(rr, all_offs[rr], "o", ms=9, mfc=ORANGE, mec=RUST, mew=0.8, zorder=4)
    a.set_xlim(-2, n2 + 1)
    a.set_ylim(-1.6, amp + 3.3)
    a.set_xlabel("frame", fontsize=FS_SMALL, color=SLATE, labelpad=1)
    a.set_ylabel("turn from the view (deg)", fontsize=FS_SMALL, color=SLATE, labelpad=1)
    a.tick_params(labelsize=8, colors=SLATE, length=2)
    for sp in a.spines.values():
        sp.set_color(GREY)
    return a


path_axes(0, ev_v2, runs_v2)
S.text(0, MID + 0.06, [f"One stored list, a {cfg_v2.zone_deg:g}-degree zone. Each time the camera leaves it, that frame "
                       f"runs the network: {int(runs_v2[:frames].sum())} times in the cold pass and "
                       f"{int(runs_v2[frames:].sum())} in the warm pass ({pv['run_frames']:.0f} in the tool's profile).",
                       "Rule replayed on the path (float32 zone test); the tool's profile differs by a frame or two."])
S.legend(0, [Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8),
             Line2D([], [], marker="o", ls="", mfc=SKY, mec="none", ms=5), sq(ORANGE)],
         ["camera left the zone: network runs", "inside the zone: list reused", "the zone of a stored list"], 0.29)

# panel 2: what each kind of frame costs (recorded)
a2 = S.ax(1, MID + 0.06, TOP - 0.02, pad=0.02)
bars = [("whole mesh, every frame", pw["mean_ns"], GREY),
        ("V2: frame inside the zone", pv["plain_mean_ns"], SKY),
        ("V2: frame that runs the network", pv["run_mean_ns"], ORANGE),
        ("two160: frame inside a zone", pt["plain_mean_ns"], SKY),
        ("two160: frame that runs a prefetch", pt["prefetch_mean_ns"], "#8B5CF6"),
        ("two160: frame that still misses", pt["run_mean_ns"], ORANGE)]
ys = np.arange(len(bars))[::-1] * 1.0
xmax = max(b[1] for b in bars) / 1000 * 1.18
for yy, (lab, val, col) in zip(ys, bars):
    a2.barh(yy - 0.18, val / 1000, color=col, height=0.42, ec="white")
    a2.text(val / 1000 + 0.5, yy - 0.18, f"{val / 1000:.1f} us", va="center", fontsize=FS_SMALL, color=DARK)
    a2.text(0.2, yy + 0.30, lab, va="center", fontsize=FS_SMALL, color=DARK)
a2.set_yticks([])
a2.set_xlim(0, xmax)
a2.set_ylim(-0.6, ys.max() + 0.6)
a2.set_xlabel("microseconds per frame (GPU, mean)", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.tick_params(labelsize=8, colors=SLATE, length=2)
for s_ in ("top", "right", "left"):
    a2.spines[s_].set_visible(False)
a2.spines["bottom"].set_color(GREY)
S.text(1, MID - 0.005, [f"A network frame costs about {pv['run_mean_ns'] / pv['plain_mean_ns']:.0f} times a reused frame "
                        f"and more than the whole mesh ({pw['mean_ns'] / 1000:.1f} us).",
                        f"V2 here: {pv['run_frames']:.0f} such frames of {pv['frames']:.0f}; mean {pv['mean_ns'] / 1000:.1f}"
                        f" us. two160: {pt['run_frames']:.0f} misses + {pt['prefetch_frames']:.0f} prefetch frames, a "
                        "prefetch frame is cheaper (lean pass); mean "
                        f"{pt['mean_ns'] / 1000:.1f} us."])

# panel 3: the two-layer rule on the same path
path_axes(2, ev_two, runs_two, pf_two)
S.text(2, MID + 0.06, [f"While a list serves, layer 2 marches the camera's arc; when the zone edge is {cfg_two.lead} frame "
                       "away it runs the network for a zone centred ahead (up to "
                       f"{cfg_two.chain} spare lists, zone up to {cfg_two.zone_max_deg:g} degrees).",
                       f"Replayed here: {int(runs_two.sum())} miss{'es' if int(runs_two.sum()) != 1 else ''} and {int((pf_two > 0).sum())} prefetch frames against "
                       f"V2's {int(runs_v2.sum())} misses (tool's profile: {pt['run_frames']:.0f}, "
                       f"{pt['prefetch_frames']:.0f} and {pv['run_frames']:.0f}). The warm pass is served by the kept lists."])
S.legend(2, [Line2D([], [], marker="^", ls="", mfc="#8B5CF6", mec="#5B21B6", ms=8),
             Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8),
             Line2D([], [], marker="o", ls="", mfc=SKY, mec="none", ms=5), sq("#8B5CF6")],
         ["prefetch issued (arrow: its anchor ahead)", "layer 1 miss: network runs", "zone hit: list reused",
          "a prefetched zone"], 0.29)

# panel 4: the prefetched list drawn, and the spread
a4 = S.ax(3, MID + 0.12, TOP - 0.02, x1f=0.5)
a4.imshow(img4, interpolation="lanczos")
a4.axis("off")
a4.set_title(f"from the anchor ({angle(anchor):.1f} deg)", fontsize=FS_SMALL, color=SLATE, pad=2)
a4s = S.ax(3, MID + 0.12, TOP - 0.02, x0f=0.5)
a4s.imshow(img4s, interpolation="lanczos")
a4s.axis("off")
a4s.set_title("same list, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
S.ov.text(S.X[3] + S.W[3] / 2, MID + 0.09, f"{kept_tri:,} of {len(f):,} triangles ({100 * kept_tri / len(f):.0f} %)", ha="center", fontsize=11, fontweight="bold", color=RUST)
S.text(3, MID + 0.055, [f"Ready a frame early: made at frame {first_pf} for the next zone; {kept_n} of {G} parts kept (network run here in "
                        "numpy at the anchor).",
                        f"This view, us per frame: V2 mean {pv['mean_ns'] / 1000:.1f}, p95 {pv['p95_ns'] / 1000:.1f}; "
                        f"two160 mean {pt['mean_ns'] / 1000:.1f}, p95 {pt['p95_ns'] / 1000:.1f}, p99 "
                        f"{pt['p99_ns'] / 1000:.1f} (a few slow frames stay)."])
S.legend(3, [sq(KEPT_C, GREEN), sq(KEPT_OPEN_C), sq(DROP_C, GREY)],
         ["kept, visible from the view", "kept, not visible from the view", "hidden part (ghost, not drawn)"], 0.29)

S.footer([f"Per frame: zone tests and the arc march on the host, the prefetch (when due) inside the timed frame, one "
          f"multi-draw. Recorded (full run 2026-11-25, Turbo, worst of 3 seeds): 29.8 / 14.2 / 11.5 % faster than winner "
          f"160 on its own path (12 to 30 %) and 40.5 / 39.9 / 52.0 % faster than the whole-mesh draw at T100k / T250k / "
          f"T500k. Limits: with fast camera turns the smallest meshes are slower than the whole-mesh draw; p99 frames stay "
          f"2.3 to 2.8 times the median."],
         f"Source: setting {rel(frozen_path)} and the config's v2_setting; rule replay playground/180_two_layer_prefetch_"
         f"onion/scripts/two_layer_rule.py and paths.py (own_path, float32 zone test; replayed counts printed beside the "
         f"profile's); profile {rel(prof_path)} (view {view}, picked as the median of the {len(views)} profiled views by "
         f"two160's mean frame over V2's; rows of the same view averaged); mesh {rel(M['path'])}, groups re-built with idea "
         f"79's rule and checked against {rel(M['groups_csv'])}; network {rel(net_path)} run here in numpy (the shader's "
         f"float32 mirror; the timed run used the GPU); visibility colours from {rel(os.path.join(P149, '03_labels', MESH, 'held_counts.bin'))} "
         f"(the view's own pose); result winning_ideas/180_two_layer_prefetch_onion/GRADUATION.md. Zone boxes are drawn "
         f"18 frames wide (schematic length; their height is the real zone); the mesh is drawn in matplotlib.")
S.save(OUT)
