"""Steps figure for winner 165 (the configurable onion cache: several remembered lists, zone size and search tuned on
separate practice views and frozen before the real test). One row of 4 panels on the real tuning scores, the real camera
path of a held-out view, the real network and the real timing.

  (1) the tuning: mean frame time of every setting (stored lists K x zone size, linear search) on the 72 tuning views of
      the three tuning meshes; the chosen setting (4 lists, 4 degrees) and winner 160's (1 list, 2 degrees) marked;
  (2) the frozen setting on a held-out view's camera path (the tool's own eyes): the stored zones, the frames that run
      the network, against winner 160's setting on the same path;
  (3) a miss: the network's answer for every part at the view's own pose (numpy mirror of the compute shader on idea
      149's exported weights, which this idea uses), against the exact pixel counts (holes shown);
  (4) a hit: the stored list drawn, with this view's recorded frame times for the tuned cache, winner 160's setting and
      the whole mesh.

Data (read, never written):
  tuning        winning_ideas/_output/165_configurable_onion_cache/full/04_tune/frozen_settings.json (grid scores, chosen)
  mesh, parts   playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_3.obj, idea 79's groups re-built and
                checked against 07_prepare/T100k_3/groups.csv; parts playground/_output/149_gpu_resident_visibility/full/
                03_labels/T100k_3/held_parts.bin (counts checked)
  views, eyes   playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T100k_3/poses.csv; the tool's path eyes
                playground/_output/165_configurable_onion_cache/full/06_timing/T100k_3/s1337/per_view/tuned/tuned_eyes.csv
  network       playground/_output/149_gpu_resident_visibility/full/05_export/T100k_3/seed1337_all.x149net (this idea's
                configured weights for seed 1337)
  exact labels  playground/_output/149_gpu_resident_visibility/full/03_labels/T100k_3/held_counts.bin
  timing        playground/_output/165_configurable_onion_cache/full/06_timing/T100k_3/s1337/per_view/{tuned,base}/
                *_time.csv and *_onion.csv (not copied to winning_ideas; their sha256 are in SKIPPED.sha256)
  cache rule    playground/165_configurable_onion_cache/scripts/onion_rule.py (OnionConfig, OnionCache, float32 zone test)
  record        winning_ideas/165_configurable_onion_cache/GRADUATION.md, 08_summary/gate_summary.md

Writes doc/repport/figures/winners/w165_steps.png.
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

ID = "165"
OUT = os.path.normpath(os.path.join(HERE, "..", f"w{ID}_steps.png"))
MESH, SEED = "T100k_3", "1337"
WO = os.path.join(REPO, "winning_ideas", "_output", "165_configurable_onion_cache", "full")
PO = os.path.join(REPO, "playground", "_output", "165_configurable_onion_cache", "full")
P149 = os.path.join(REPO, "playground", "_output", "149_gpu_resident_visibility", "full")
TD = os.path.join(PO, "06_timing", MESH, f"s{SEED}", "per_view")


def load_by_path(name, path):
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


OR = load_by_path("onion_rule_165", os.path.join(REPO, "playground", "165_configurable_onion_cache", "scripts",
                                                "onion_rule.py"))
VC = load_by_path("visibility_core_149", os.path.join(REPO, "playground", "149_gpu_resident_visibility", "scripts",
                                                      "visibility_core.py"))


def read_csv(path):
    head, lines = {}, []
    with open(path, newline="") as fh:
        for ln in fh:
            if ln.startswith("# ") and "=" in ln:
                k, v = ln[2:].strip().split("=", 1)
                head[k] = v
            elif not ln.startswith("#"):
                lines.append(ln)
    return head, list(csv.DictReader(lines))


def per_view_cost(rows):
    """Mean frame cost (ns) per (view, arm): max(GPU path, host submit) + host decide, as the flow's _frame."""
    acc = {}
    for r in rows:
        c = float(VC.frame_cost([float(r["cold_ns"])], [float(r["warm_ns"])], [float(r["host_submit_ns"])],
                                [float(r["host_decide_ns"])])[0])
        acc.setdefault((int(r["view"]), r["arm"]), []).append(c)
    return {k: float(np.mean(v)) for k, v in acc.items()}


# ---------------------------------------------------------------- data ------------------------------------------------
frozen_path = os.path.join(WO, "04_tune", "frozen_settings.json")
fz = json.load(open(frozen_path))["settings"]
chosen = fz["chosen"]["per_view"]
scores = {(s["setting"]["K"], s["setting"]["zone_deg"], s["setting"]["search"]): s["mean_frame_ns"]
          for s in fz["grid"]["scores"]["per_view"]}
n_tune = fz["grid"]["scores"]["per_view"][0]["views"]
tune_meshes = fz["grid"]["tune_meshes"]
Ks, zones = sorted({k[0] for k in scores}), sorted({k[1] for k in scores})
best_key = min(scores, key=scores.get)
assert best_key == (chosen["K"], chosen["zone_deg"], chosen["search"]), (best_key, chosen)
lin_vs_buck = max(abs(scores[(k, z, "linear")] / scores[(k, z, "bucketed")] - 1) for k in Ks for z in zones)

M = load_mesh_groups(MESH)
G, f = M["G"], M["f"]
parts = VC.read_parts(os.path.join(P149, "03_labels", MESH, "held_parts.bin"))
assert len(parts) == G and np.array_equal(parts["count"] // 3, M["tpg"]), "part records differ from the groups"
held_rows = np.loadtxt(os.path.join(P149, "03_labels", MESH, "held_rows.txt"), dtype=np.int64).reshape(-1)
held_counts = np.fromfile(os.path.join(P149, "03_labels", MESH, "held_counts.bin"), np.uint32).reshape(len(held_rows), G)
net_path = os.path.join(P149, "05_export", MESH, f"seed{SEED}_all.x149net")
net = VC.unpack_weights(open(net_path, "rb").read())
zc = VC.zcut(net["hide_threshold"])

head_t, rows_t = read_csv(os.path.join(TD, "tuned", "tuned_time.csv"))
head_b, rows_b = read_csv(os.path.join(TD, "base", "base_time.csv"))
cost_t, cost_b = per_view_cost(rows_t), per_view_cost(rows_b)
views = sorted({v for (v, a) in cost_t if a == "tuned"})
ratio = {v: cost_t[(v, "tuned")] / cost_t[(v, "whole")] for v in views}
order_v = sorted(views, key=lambda v: ratio[v])
view = order_v[len(order_v) // 2]
us_t, us_wt = cost_t[(view, "tuned")] / 1000, cost_t[(view, "whole")] / 1000
us_b, us_wb = cost_b[(view, "base")] / 1000, cost_b[(view, "whole")] / 1000
_, on_t = read_csv(os.path.join(TD, "tuned", "tuned_onion.csv"))
_, on_b = read_csv(os.path.join(TD, "base", "base_onion.csv"))
rec_t = [r for r in on_t if int(r["view"]) == view][0]
rec_b = [r for r in on_b if int(r["view"]) == view and r["arm"] == "base"][0]
print(f"view {view}: tuned / whole = {ratio[view]:.3f} (median of {len(views)}); runs tuned {rec_t['cold_runs']}+"
      f"{rec_t['warm_runs']}, base {rec_b['cold_runs']}+{rec_b['warm_runs']}")

eyes_path = os.path.join(TD, "tuned", "tuned_eyes.csv")
with open(eyes_path) as fh:
    rig_line = fh.readline().split()
rig, unit = np.array([float(x) for x in rig_line[2:5]]), float(rig_line[6])
E = np.loadtxt(eyes_path, delimiter=",", skiprows=2)
eyes = E[E[:, 0] == view][:, 2:5]
frames = len(eyes)
poses, poses_path = read_poses(MESH)
eye, target, up, fovy = poses[view]
offs = np.degrees([np.arccos(np.clip((a - rig) @ (eye - rig) / (np.linalg.norm(a - rig) * np.linalg.norm(eye - rig)),
                                     -1, 1)) for a in eyes])


def simulate(cfg):
    cache = OR.OnionCache(cfg, rig, unit, arithmetic="float32")
    out, slot_of = [], []
    for p in range(2):  # cold pass, then warm pass (per-view protocol: the cache is kept between the two passes)
        for k, e in enumerate(eyes):
            st = cache.step(e, p * frames + k)
            out.append(st["runs"])
            slot_of.append(st["slot"])
    return np.array(out), np.array(slot_of), cache


cfg_t = OR.OnionConfig.from_dict({k: v for k, v in chosen.items() if v is not None})
cfg_b = OR.OnionConfig(K=1, zone_deg=float(head_b["zone_deg"]), search="linear")
runs_t, slot_t, _ = simulate(cfg_t)
runs_b, _, _ = simulate(cfg_b)
assert [runs_t[:frames].sum(), runs_t[frames:].sum()] == [int(rec_t["cold_runs"]), int(rec_t["warm_runs"])], runs_t
assert [runs_b[:frames].sum(), runs_b[frames:].sum()] == [int(rec_b["cold_runs"]), int(rec_b["warm_runs"])], runs_b
print("rule replay equals the tool's run counts for both settings")

fwd = (target - eye) / np.linalg.norm(target - eye)
keep = VC.numpy_logits(net, VC.features(parts, eye, fwd, rig, unit)) >= zc
row = int(np.flatnonzero(held_rows == view)[0])
visible = held_counts[row] > 0
holes = visible & ~keep
kept_n, vis_n, hole_n = int(keep.sum()), int(visible.sum()), int(holes.sum())
hole_px, vis_px = int(held_counts[row][holes].sum()), int(held_counts[row].sum())
kept_tri = int(M["tpg"][keep].sum())
print(f"network: keeps {kept_n} ({kept_tri} triangles), visible {vis_n}, holes {hole_n} ({hole_px}/{vis_px} px)")

cam = Camera(M, eye, target, up, fovy)
side = side_camera(M, eye, target, up, fovy)
go = M["group_of"]
kcol = np.where(visible[go][:, None], rgb(KEPT_C), rgb(KEPT_OPEN_C))
img4 = compose(cam.ids(keep[go]), kcol, cam.light, GREEN, 0.35, go)
scol = np.where(keep[go][:, None], kcol, rgb(DROP_C))
img4s = compose(side.ids(np.ones(len(f), bool)), scol, np.where(keep[go], side.light, 1.0), GREY, 0.7, go)

# ---------------------------------------------------------------- figure ----------------------------------------------
S = Strip(4, ["1  Tune on practice views", "2  Freeze it; walk a held-out view", "3  A miss: the network runs",
              "4  A hit: draw a stored list"],
          [f"{n_tune} tuning views on {', '.join(tune_meshes)}", f"real mesh {MESH}, held-out view {view}",
           f"on the GPU, one thread per part ({G} parts)", "one indirect multi-draw, no network"])
TOP, MID = 0.885, 0.475

# panel 1: the tuning grid
a1 = S.ax(0, MID + 0.07, TOP - 0.02, pad=0.045)
grid = np.array([[scores[(k, z, "linear")] / 1000 for z in zones] for k in Ks])
cmap = matplotlib.colors.LinearSegmentedColormap.from_list("fast_light", ["#FFFFFF", "#FDE2C8", LIGHT])
a1.imshow(grid, cmap=cmap, aspect="auto", vmin=grid.min(), vmax=grid.max())
for i, k in enumerate(Ks):
    for j, z in enumerate(zones):
        isbest = (k, z) == (chosen["K"], chosen["zone_deg"])
        is160 = (k, z) == (1, 2.0)
        a1.text(j, i, f"{grid[i, j]:.1f}", ha="center", va="center", fontsize=10, color=DARK,
                fontweight="bold" if (isbest or is160) else "normal")
        if isbest:
            a1.add_patch(Rectangle((j - 0.47, i - 0.45), 0.94, 0.9, fill=False, ec=RUST, lw=2.4))
        if is160:
            a1.add_patch(Rectangle((j - 0.47, i - 0.45), 0.94, 0.9, fill=False, ec=DARK, lw=1.6, ls=(0, (3, 2))))
a1.set_xticks(range(len(zones)))
a1.set_xticklabels([f"{z:g} deg" for z in zones], fontsize=FS_SMALL, color=SLATE)
a1.set_yticks(range(len(Ks)))
a1.set_yticklabels([f"{k}" for k in Ks], fontsize=FS_SMALL, color=SLATE)
a1.set_xlabel("zone size", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a1.set_ylabel("stored lists (K)", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a1.tick_params(length=0)
a1.set_title("mean frame time, us (linear search; lighter = faster)", fontsize=FS_SMALL, color=SLATE, pad=3)
S.text(0, MID + 0.005, [f"{len(Ks) * len(zones) * 2} settings timed on views drawn apart from the test views. Best: "
                        f"{chosen['K']} lists, {chosen['zone_deg']:g}-degree zones, linear search "
                        f"({scores[best_key] / 1000:.2f} us; winner 160's setting {scores[(1, 2.0, 'linear')] / 1000:.2f}"
                        " us).",
                        f"Bucketed search is within {100 * lin_vs_buck:.0f} % of linear. Frozen (sha256) before the "
                        "real test."])
S.legend(0, [Rectangle((0, 0), 1, 1, fill=False, ec=RUST, lw=2.2),
             Rectangle((0, 0), 1, 1, fill=False, ec=DARK, lw=1.4, ls=(0, (3, 2)))],
         ["chosen and frozen", "winner 160's setting (1 list, 2 deg)"], 0.29)

# panel 2: the path and the stored zones
a2 = S.ax(1, MID + 0.135, TOP - 0.01, pad=0.03)
all_offs = np.concatenate([offs, offs])
n2 = len(all_offs)
run_t = np.flatnonzero(runs_t)
slot_cols = ["#FDBA74", "#FED7AA", "#FFEDD5", "#FB923C"]
for k0 in run_t:
    s_ = slot_t[k0]
    a2.add_patch(Rectangle((k0 - 0.5, all_offs[k0] - cfg_t.zone_deg / 2), n2 - k0, cfg_t.zone_deg,
                           fc=slot_cols[s_ % 4], ec=LIGHT, lw=0.8, alpha=0.55, zorder=1))
a2.axvline(frames - 0.5, color=GREY, lw=1.0, ls=(0, (3, 2)))
a2.text(frames / 2, offs.max() + 2.6, "cold pass", ha="center", fontsize=FS_SMALL, color=SLATE)
a2.text(frames * 1.5, offs.max() + 2.6, "warm pass", ha="center", fontsize=FS_SMALL, color=SLATE)
a2.plot(np.arange(n2), all_offs, "-", color=SLATE, lw=0.8, zorder=2)
hit = runs_t == 0
a2.plot(np.flatnonzero(hit), all_offs[hit], "o", ms=3.0, mfc=SKY, mec="none", zorder=3)
rb = np.flatnonzero(runs_b)
a2.plot(rb, all_offs[rb] - 0.0, "x", ms=7, mew=1.6, color=DARK, zorder=5)
a2.plot(run_t, all_offs[run_t], "o", ms=9, mfc=ORANGE, mec=RUST, mew=0.8, zorder=4)
a2.set_xlim(-2, n2 + 1)
a2.set_ylim(-2.4, offs.max() + 3.4)
a2.set_xlabel("frame", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.set_ylabel("turn from the view (deg)", fontsize=FS_SMALL, color=SLATE, labelpad=1)
a2.tick_params(labelsize=8, colors=SLATE, length=2)
for sp in a2.spines.values():
    sp.set_color(GREY)
S.text(1, MID + 0.06, [f"Tuned: {int(rec_t['cold_runs'])} network runs in the cold pass, {int(rec_t['warm_runs'])} in "
                       f"the warm pass: its {cfg_t.K} stored lists still cover the path. Winner 160's setting: "
                       f"{int(rec_b['cold_runs'])} + {int(rec_b['warm_runs'])} runs.",
                       "Both counts replayed with the idea's rule on the tool's eyes; equal to the tool's."])
S.legend(1, [Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8),
             Line2D([], [], marker="x", ls="", color=DARK, mew=1.5, ms=7),
             Line2D([], [], marker="o", ls="", mfc=SKY, mec="none", ms=5), sq("#FDBA74", LIGHT)],
         ["tuned: miss, network runs", "winner 160's setting: network runs", "tuned: hit, stored list reused",
          f"a stored list's zone ({cfg_t.zone_deg:g} degrees)"], 0.29)

# panel 3
a3 = S.ax(2, MID + 0.02, TOP - 0.03, pad=0.014)
cols3 = np.where(keep & visible, GREEN, np.where(keep, KEPT_OPEN_C, np.where(visible, RED, "#D1D5DB")))
square_grid(a3, list(cols3), 49, frame=ORANGE)
a3.set_title(f"{G} parts, one square each (part id order)", fontsize=FS_SMALL, color=SLATE, pad=3)
S.text(2, MID - 0.005, ["The network is idea 149's, unchanged: 15 numbers per part and its learned code; a logit below "
                        "the cut hides the part. Its list goes into the next slot of the ring of stored lists.",
                        f"Here: kept {kept_n} of {G}; {vis_n} truly visible; holes {hole_n} "
                        f"({hole_px} of {vis_px:,} pixels)."])
S.legend(2, [sq(GREEN), sq(KEPT_OPEN_C), sq("#D1D5DB"), sq(RED)],
         [f"kept, visible ({int((keep & visible).sum())})", f"kept, not visible ({int((keep & ~visible).sum())})",
          f"hidden, not visible ({int((~keep & ~visible).sum())})", f"hidden but visible: hole ({hole_n})"], 0.29)

# panel 4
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
S.text(3, MID + 0.035, [f"This view, frame time with every cost: tuned {us_t:.1f} us; winner 160's setting {us_b:.1f} us; "
                        f"whole mesh {us_wt:.1f} us (timed beside each arm).",
                        f"Tuned is {100 * (1 - us_t / us_b):.0f} % faster than 160 and {100 * (1 - us_t / us_wt):.0f} % "
                        "faster than the whole mesh here."])
S.legend(3, [sq(KEPT_C, GREEN), sq(KEPT_OPEN_C), sq(DROP_C, GREY)],
         ["kept part, visible", "kept part, not visible", "hidden part (ghost, not drawn)"], 0.29)

S.footer([f"Per frame: up to {cfg_t.K} zone tests on the host, then one indirect multi-draw; the network only on a miss. "
          f"Recorded (full run 2026-11-19, held-out views, worst of 3 seeds): 31.1 / 14.7 / 12.1 % faster than winner 160 "
          f"(12 to 31 %) and 42.0 / 40.3 / 51.7 % faster than the whole-mesh draw (40 to 52 %) at T100k / T250k / T500k. "
          f"Slow camera only (idea 163); timing slightly disturbed (one load sample over the limit); holes 0.4 to 0.6 %."],
         f"Source: tuning scores and the frozen setting {rel(frozen_path)}; mesh {rel(M['path'])}, groups re-built with "
         f"idea 79's rule and checked against {rel(M['groups_csv'])}; view {view} of {rel(poses_path)}, picked as the "
         f"median view (of {len(views)}) by the tuned frame time over the whole mesh's, seed {SEED}; the tool's eyes "
         f"{rel(eyes_path)}; run counts and times {rel(TD)}/tuned and /base (*_onion.csv, *_time.csv; frame = max(GPU, "
         f"host submit) + host decide); rule replay playground/165_configurable_onion_cache/scripts/onion_rule.py "
         f"(float32 zone test); network {rel(net_path)} run here in numpy (the shader's float32 mirror; the timed run used "
         f"the GPU); exact pixels {rel(os.path.join(P149, '03_labels', MESH, 'held_counts.bin'))}; result "
         f"winning_ideas/165_configurable_onion_cache/GRADUATION.md. Zone boxes are drawn from each run to the end of the "
         f"path (a list may be replaced later); the mesh is drawn in matplotlib.")
S.save(OUT)
