"""Steps figure for winner 209 (many copies of one mesh, one shared cache of hide masks): one row of 4 panels, one state
of the method each, on the real scene, the real camera path and the tool's own per-frame plans.

  (1) the real scene S160_single (160 copies of T100k_1) from above, the camera of one parity frame, its view cone and the
      copies the per-object frustum test keeps;
  (2) every kept copy's camera moved into the one mesh's frame: where each lookup lands in the shared store, the stored
      entries (validity balls) as they stood at the frame start, hits and misses;
  (3) the misses grouped by key and ranked by screen size: the first 16 keys are answered, one GPU dispatch each (209);
  (4) the frame drawn: hits and fresh answers draw their part list, the rest whole; and the cache warming over the 60
      parity frames (the timed runs start primed with 64 frames).

The per-copy states (hit / answered / whole) come from a replay of the tool's rule (idea 209's timed_core.py, the same
code as cpp/src/x209_shared.hpp) fed with the eyes the tool wrote; every frame's counts are checked equal to the tool's
plans CSV. This file also holds the helpers that w211_steps.py, w212_steps.py and w213_steps.py import.

Data (read, never written):
  scene      playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/S160_single/S160_single.scene.txt
  path       the same folder's <path>.path.txt (the parity path: found by matching the plans' eyes)
  plans      playground/_output/209_many_copies_shared_cache_timed/full/06_parity/S160_single/S160_single_plans.csv
  keys       idea 200's lod_core.lod_keys and inside_z (playground/200_many_copies_shared_onion/scripts/lod_core.py)
  mesh       playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj, rig and unit radius from
             playground/_output/166_real_scene_harness/scene_build/S10.json (pool)
  timing     playground/_output/209_many_copies_shared_cache_timed/full/07_timing/S160_single/*_seed*.csv (median frames)
  record     winning_ideas/209_many_copies_shared_cache_timed/GRADUATION.md (0.19 and 0.13 of draw-everything)

Writes doc/repport/figures/winners/w209_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import glob
import json
import os
import sys
import textwrap

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Rectangle, Polygon, FancyBboxPatch, Wedge  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
from paperstyle import ORANGE, LIGHT, RUST, SLATE, GREY, DARK, PALE, PEACH, GREEN, RED, LINE  # noqa: E402,F401
sys.path.insert(0, os.path.join(REPO, "playground", "200_many_copies_shared_onion", "scripts"))
import lod_core as L200  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
OUT_DIR = os.path.normpath(os.path.join(HERE, ".."))
P209 = os.path.join(REPO, "playground", "_output", "209_many_copies_shared_cache_timed", "full")
POOL_JSON = os.path.join(REPO, "playground", "_output", "166_real_scene_harness", "scene_build", "S10.json")
ZONE = dict(z0=2.0, d0=2.0, p=1.0, zmax=32.0, spo=2.0)
BUDGET = 16
HALF_FOV = 22.5  # the tool's camera: 45 degrees, aspect 1 (1024 x 1024)

C_HIT = GREEN
C_ANS = ORANGE
C_WHOLE = RED
C_OUT = "#CBD5E1"
SKY = "#38BDF8"
PALE_GREEN = "#DCFCE7"


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


# ---------------------------------------------------------------- scene, plans, path ------------------------------------
def load_scene(path):
    """mesh paths, and per object: mesh index, 4x4 transform (row-major), world box min and max."""
    meshes, mi, Ms, lo, hi = {}, [], [], [], []
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            t = ln.split("#")[0].split()
            if not t:
                continue
            if t[0] == "mesh":
                meshes[int(t[1])] = t[2]
            elif t[0] == "obj":
                v = [float(x) for x in t[2:]]
                mi.append(int(t[1]))
                Ms.append(np.array(v[:16]).reshape(4, 4))
                lo.append(v[16:19])
                hi.append(v[19:22])
    return meshes, np.array(mi), np.array(Ms), np.array(lo), np.array(hi)


def load_plans_raw(path, arm="shared"):
    """Plans rows: counts, kept ids, and the kept copies' object-frame eyes exactly as the tool wrote them. The last column
    ('id,x,y,z;id,x,y,z;...') holds commas, so each line is split by hand."""
    out = []
    with open(path, encoding="utf-8") as fh:
        fh.readline()
        for ln in fh:
            p = ln.rstrip().split(",", 11)
            if p[0] != arm:
                continue
            ids = np.array([int(x) for x in p[10].split(";") if x], np.int64)
            eyes = {}
            for tk in p[11].split(";"):
                a = tk.split(",")
                if len(a) == 4 and a[0]:
                    eyes[int(a[0])] = [float(a[1]), float(a[2]), float(a[3])]
            e = np.array([eyes[int(c)] for c in ids], np.float64)
            out.append(dict(frame=int(p[1]), kept=int(p[2]), hits=int(p[3]), misses=int(p[4]), answered=int(p[5]),
                            whole=int(p[6]), calls=int(p[7]), entries=int(p[8]), ids=ids, eyes=e))
    out.sort(key=lambda d: d["frame"])
    return out


def world_eye(fr, M):
    """The world camera of a plans frame: eye = R eo + t of its first kept copy (eo = R^T (eye - t))."""
    c = int(fr["ids"][0])
    return M[c, :3, :3] @ fr["eyes"][0] + M[c, :3, 3]


def find_path(scene_dir, prefix, plans, M):
    """The camera path the parity stage used: the path file whose first frames match the plans' eyes."""
    want = np.array([world_eye(fr, M) for fr in plans[:5]])
    best = None
    for p in sorted(glob.glob(os.path.join(scene_dir, f"{prefix}.*.path.txt"))):
        rows = np.loadtxt(p, ndmin=2)
        if len(rows) < len(want):
            continue
        err = float(np.abs(rows[:len(want), :3] - want).max())
        if best is None or err < best[0]:
            best = (err, p, rows)
    assert best[0] < 1e-3, best[0]
    return best[1], best[2]


def mesh_pool():
    return json.load(open(POOL_JSON, encoding="utf-8"))["pool"]


# ---------------------------------------------------------------- the cache rule, replayed with per-copy states --------
def replay(plans, mesh_of, rig_of_mesh, unit_of_mesh, budget=BUDGET):
    """idea 209's timed rule (timed_core.timed_replay; owner = the copy's mesh, idea 213's fix B, the same for one mesh),
    keeping per frame: each kept copy's key, distance, state ('held', 'table', 'answered', 'whole'), the entries as they
    stood at the frame start, the ranked missing keys and the answers. Counts are checked against the tool's plans."""
    pool, table, held, frames = [], {}, {}, []
    for fr in plans:
        ids, eo = fr["ids"], fr["eyes"]
        ms = mesh_of[ids]
        rig = np.array([rig_of_mesh[m] for m in ms])
        unit = np.array([unit_of_mesh[m] for m in ms])
        key, shell, zone, du = L200.lod_keys(eo, rig, unit, ZONE["z0"], ZONE["d0"], ZONE["p"], ZONE["zmax"], ZONE["spo"])
        start_entries = list(range(len(pool)))
        state, use, misses = {}, {}, []

        def inside(i, idx):
            e = pool[idx]
            return bool(L200.inside_z(eo[i:i + 1], e["eye"][None], rig[i:i + 1], np.array([e["zone"]]), ZONE["spo"],
                                      1.0)[0])
        for i, c in enumerate(ids):
            c = int(c)
            own = int(ms[i])
            h = held.get(c)
            if h is not None and pool[h]["owner"] == own and inside(i, h):
                state[c], use[c] = "held", h
                continue
            t = table.get((own, int(key[i])))
            if t is not None and inside(i, t):
                state[c], use[c] = "table", t
                continue
            misses.append(i)
        best = {}
        for i in misses:
            k = (int(ms[i]), int(key[i]))
            s = 1.0 / float(du[i]) ** 2
            c = int(ids[i])
            if k not in best or (s, -c) > (best[k][0], -best[k][1]):
                best[k] = (s, c, i)
        ranked = sorted(best.keys(), key=lambda kk: (-best[kk][0], best[kk][1]))
        answer = ranked[:budget]
        fresh = {}
        for k in answer:
            i = best[k][2]
            pool.append(dict(eye=eo[i].copy(), zone=float(zone[i]), owner=k[0], key=k[1], frame=fr["frame"],
                             answerer=int(ids[i]), du=float(du[i])))
            fresh[k] = len(pool) - 1
        whole = 0
        for i in misses:
            c = int(ids[i])
            f_ = fresh.get((int(ms[i]), int(key[i])))
            if f_ is not None and inside(i, f_):
                state[c], use[c] = "answered", f_
            else:
                state[c] = "whole"
                whole += 1
        for c, idx in use.items():
            held[c] = idx
        for k, idx in fresh.items():
            table[k] = idx
        hits = sum(1 for v in state.values() if v in ("held", "table"))
        got = (len(ids), hits, len(misses), len(misses) - whole, whole, len(answer), len(pool))
        exp = (fr["kept"], fr["hits"], fr["misses"], fr["answered"], fr["whole"], fr["calls"], fr["entries"])
        assert got == exp, (fr["frame"], got, exp)
        frames.append(dict(frame=fr["frame"], ids=ids, key=key, du=du, zone=zone, mesh=ms, state=state,
                           start_entries=start_entries, ranked=ranked, best=best, answer=answer, eyes=eo, rig=rig,
                           unit=unit))
    return frames, pool


# ---------------------------------------------------------------- mesh pictures --------------------------------------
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
    v = np.asarray(vs, np.float64)
    f = np.asarray(fs, np.int64)
    f = np.where(f < 0, len(v) + f, f - 1)
    return v, f


_MESH_CACHE = {}


def mesh_top(path):
    """Top view (x, z) triangles of a mesh, painter's order (lowest first), shaded by the normal's up part."""
    if path in _MESH_CACHE:
        return _MESH_CACHE[path]
    v, f = load_obj(os.path.join(REPO, path))
    T = v[f]
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(n, axis=1)
    keep = ln > 0
    T, n, ln = T[keep], n[keep], ln[keep]
    up = np.abs(n[:, 1]) / ln
    order = np.argsort(T[:, :, 1].max(1))
    out = (T[order][:, :, [0, 2]], up[order], T[:, :, 1].max(1)[order], len(f))
    _MESH_CACHE[path] = out
    return out


def draw_mesh_top(ax, path, xy0, scale, base_rgb, rig=None):
    """Draws a mesh's top view centred on its rig centre (x, z) at xy0, scaled."""
    tri, up, hgt, _n = mesh_top(path)
    c = np.array([rig[0], rig[2]]) if rig is not None else tri.reshape(-1, 2).mean(0)
    P = (tri - c) * scale + np.asarray(xy0)
    h = (hgt - hgt.min()) / max(np.ptp(hgt), 1e-9)
    shade = (0.55 + 0.30 * up + 0.15 * h)[:, None]
    col = np.clip(np.asarray(matplotlib.colors.to_rgb(base_rgb))[None] * shade + (1 - shade) * 0.15, 0, 1)
    ax.add_collection(PolyCollection(P, facecolors=col, edgecolors="none", antialiased=False, zorder=6))


def footprint(M, lo, hi, rigbox):
    """The 4 top-view corners of a copy's mesh box (object box min/max transformed)."""
    bmin, bmax = rigbox
    cs = np.array([[bmin[0], 0, bmin[2], 1], [bmax[0], 0, bmin[2], 1], [bmax[0], 0, bmax[2], 1], [bmin[0], 0, bmax[2], 1]])
    w = cs @ M.T
    return w[:, [0, 2]]


# ---------------------------------------------------------------- the store map (one mesh's frame) -------------------
R0 = 0.9  # radius of the inner disc (mesh icon), map units


def map_r(du, lmin):
    return R0 + (np.log2(du) - lmin)


def map_xy(eo, rig, du, lmin):
    d = eo - rig
    az = np.arctan2(d[:, 2], d[:, 0])
    r = map_r(du, lmin)
    return np.stack([r * np.cos(az), r * np.sin(az)], 1)


def entry_patch(e, rig, lmin, **kw):
    d = e["eye"] - rig
    az = np.degrees(np.arctan2(d[2], d[0]))
    r = map_r(e["du"], lmin)
    return Wedge((0, 0), r + 0.25, az - e["zone"] / 2, az + e["zone"] / 2, width=0.5, **kw)


def draw_store_map(ax, fr, pool, mesh_path, rig_mesh, lmin, lmax, show_states=True, sub=None, mesh_rgb="#94A3B8",
                   ms=5.0, label_rings=True, entries=True, ring_fs=8.5):
    """One mesh's shared store: rings = distance octaves (log scale), the stored entries (wedges: angle zone/2 each side,
    half a shell in distance), and the kept copies' eyes (hits green, answered orange, drawn whole red)."""
    ax.set_aspect("equal")
    ax.axis("off")
    rmax = R0 + (lmax - lmin) + 0.35
    ax.set_xlim(-rmax, rmax)
    ax.set_ylim(-rmax, rmax)
    for o in range(int(np.floor(lmin)), int(np.ceil(lmax)) + 1):
        r = map_r(2.0 ** o, lmin)
        if r < R0 - 1e-6 or r > rmax:
            continue
        ax.add_patch(plt.Circle((0, 0), r, fill=False, ec=LINE, lw=0.8, zorder=1))
        if label_rings and r > R0 + 0.3:
            ax.text(r * np.cos(np.radians(-62)), r * np.sin(np.radians(-62)), f"{2.0 ** o:g}", fontsize=ring_fs - 1,
                    color=SLATE, ha="center", va="center", zorder=2, bbox=dict(fc="white", ec="none", pad=0.3))
    ax.add_patch(plt.Circle((0, 0), R0 * 0.98, fc=PALE, ec=GREY, lw=0.6, zorder=3))
    tri, _up, _h, _n = mesh_top(mesh_path)
    ext = np.ptp(tri.reshape(-1, 2), axis=0).max()
    draw_mesh_top(ax, mesh_path, (0, 0), 1.45 * R0 / ext, mesh_rgb, rig=rig_mesh)
    if entries:
        for idx in fr["start_entries"]:
            e = pool[idx]
            if sub is not None and e["owner"] != sub:
                continue
            ax.add_patch(entry_patch(e, fr["rig"][0] if sub is None else rig_mesh, lmin, fc=PALE_GREEN, ec=GREEN,
                                     lw=0.6, alpha=0.75, zorder=2))
    if show_states:
        sel = np.ones(len(fr["ids"]), bool) if sub is None else (fr["mesh"] == sub)
        xy = map_xy(fr["eyes"][sel], fr["rig"][sel], fr["du"][sel], lmin)
        st = [fr["state"][int(c)] for c in fr["ids"][sel]]
        for s_, col, mk in (("held", C_HIT, "o"), ("table", C_HIT, "o"), ("answered", C_ANS, "o"), ("whole", C_WHOLE, "o")):
            m = np.array([x == s_ for x in st], bool)
            if m.any():
                ax.plot(xy[m, 0], xy[m, 1], mk, ms=ms, mfc=col, mec="white", mew=0.5, zorder=7, ls="")


# ---------------------------------------------------------------- figure frame --------------------------------------
def strip(n, figsize=(16.0, 7.0), y0=0.215, y1=0.985, gap=0.012):
    fig = plt.figure(figsize=figsize)
    over = fig.add_axes([0, 0, 1, 1])
    over.set_xlim(0, 1)
    over.set_ylim(0, 1)
    over.axis("off")
    left, right = 0.006, 0.994
    pw = (right - left - gap * (n - 1)) / n
    xs = [left + i * (pw + gap) for i in range(n)]
    for i, x0 in enumerate(xs):
        over.add_patch(FancyBboxPatch((x0, y0), pw, y1 - y0, boxstyle="round,pad=0.0,rounding_size=0.010", fc="white",
                                      ec=LINE, lw=1.2, transform=over.transAxes))
        if i < n - 1:
            over.annotate("", xy=(x0 + pw + gap + 0.0015, 0.62), xytext=(x0 + pw - 0.003, 0.62),
                          arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))
    return fig, over, xs, pw


def titles(over, xs, ts, subs, y=0.952, fs=13.5, sfs=10):
    for x0, t, s in zip(xs, ts, subs):
        over.text(x0 + 0.008, y, t, fontsize=fs, fontweight="bold", color=DARK, va="center")
        over.text(x0 + 0.008, y - 0.040, s, fontsize=sfs, color=SLATE, va="center")


def keep_legend(over, handles, labels, **kw):
    """A legend that stays when the next one is added to the same axes."""
    leg = over.legend(handles, labels, **kw)
    over.add_artist(leg)
    return leg


def ptext(over, x0, y, lines, fs=10):
    over.text(x0 + 0.008, y, "\n".join(lines), fontsize=fs, color=DARK, va="top", linespacing=1.32)


def bottom(over, cost, source, y_cost=0.203, cost_w=205, src_w=290):
    over.text(0.006, y_cost, "\n".join(textwrap.wrap(cost, cost_w)), fontsize=10, color=DARK, va="top",
              linespacing=1.3)
    n = len(textwrap.wrap(cost, cost_w))
    over.text(0.006, y_cost - 0.027 * n - 0.010, "\n".join(textwrap.wrap(source, src_w)), fontsize=7, color=SLATE,
              va="top", linespacing=1.3)


def timing_medians(folder, arms, phase="timed"):
    """Pooled median frame time (microseconds) per arm over every timed row of a scene's timing CSVs (primed runs)."""
    vals = {a: [] for a in arms}
    for p in glob.glob(os.path.join(folder, "*_seed*.csv")):
        if p.endswith("_cold.csv") or "profile" in p or p.endswith("_stats.csv"):
            continue
        with open(p, encoding="utf-8") as fh:
            lines = [ln for ln in fh if not ln.startswith("#")]
        for r in csv.DictReader(lines):
            if r["phase"] == phase and r["arm"] in vals:
                vals[r["arm"]].append(float(r["frame_ns"]) / 1000.0)
    return {a: (float(np.median(v)) if v else float("nan"), float(np.mean(v)) if v else float("nan"), len(v))
            for a, v in vals.items()}


# ---------------------------------------------------------------- panels shared by 209 / 211 / 212 -----------------
def kept_zoom(M, lo, hi, ids, eye, pad=6.0):
    xy = np.concatenate([lo[ids][:, [0, 2]], hi[ids][:, [0, 2]], eye[None, [0, 2]]])
    a, b = xy.min(0) - pad, xy.max(0) + pad
    return (a[0], b[0], a[1], b[1])


def mesh_thumb(fig, rect, mesh_path, rig, colour="#94A3B8"):
    ax = fig.add_axes(rect)
    ax.set_aspect("equal")
    ax.axis("off")
    tri = mesh_top(mesh_path)[0].reshape(-1, 2)
    c = np.array([rig[0], rig[2]])
    r = np.abs(tri - c).max(0) * 1.05
    ax.set_xlim(-r[0], r[0])
    ax.set_ylim(-r[1], r[1])
    draw_mesh_top(ax, mesh_path, (0, 0), 1.0, colour, rig=rig)
    return ax


def scene_panel(ax, M, lo, hi, mesh_of, pool_meshes, mesh_names, fr, cam_row, colour_of=None, zoom=None, state_mode=False,
                kept_ids=None):
    """Top view of the scene: copies as their footprint boxes, the camera and its view cone."""
    ax.set_aspect("equal")
    ax.axis("off")
    eye = cam_row[:3]
    vd = cam_row[3:6] / np.linalg.norm(cam_row[3:6])
    kept = set(int(c) for c in (fr["ids"] if kept_ids is None else kept_ids))
    allxy = np.concatenate([lo[:, [0, 2]], hi[:, [0, 2]]])
    if zoom is None:
        allxy = np.concatenate([allxy, eye[None, [0, 2]]])
        xmin, ymin = allxy.min(0) - 8
        xmax, ymax = allxy.max(0) + 8
    else:
        xmin, xmax, ymin, ymax = zoom
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    L = 1.5 * max(xmax - xmin, ymax - ymin)
    a0 = np.arctan2(vd[2], vd[0])
    cone = [eye[[0, 2]], eye[[0, 2]] + L * np.array([np.cos(a0 - np.radians(HALF_FOV)), np.sin(a0 - np.radians(HALF_FOV))]),
            eye[[0, 2]] + L * np.array([np.cos(a0 + np.radians(HALF_FOV)), np.sin(a0 + np.radians(HALF_FOV))])]
    ax.add_patch(Polygon(cone, closed=True, fc=SKY, ec=SKY, alpha=0.12, lw=0.8, zorder=0))
    for k in (1, 2):
        ax.plot([cone[0][0], cone[k][0]], [cone[0][1], cone[k][1]], color=SKY, lw=1.0, alpha=0.8, zorder=1)
    polys, fcs, ecs = [], [], []
    for c in range(len(M)):
        pm = pool_meshes[mesh_names[mesh_of[c]]]
        polys.append(footprint(M[c], lo[c], hi[c], (pm["box_min"], pm["box_max"])))
        if colour_of is not None:
            fc = colour_of(c)
        else:
            fc = DARK if c in kept else C_OUT
        fcs.append(fc)
        ecs.append(fc)
    ax.add_collection(PolyCollection(polys, facecolors=fcs, edgecolors=ecs, linewidths=0.6, zorder=3))
    ax.plot([eye[0]], [eye[2]], marker="o", ms=9, mfc=DARK, mec="white", mew=1.5, zorder=8)
    ax.annotate("", xy=eye[[0, 2]] + vd[[0, 2]] * 0.09 * (xmax - xmin), xytext=eye[[0, 2]],
                arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.4, mutation_scale=11), zorder=8)
    return (xmin, xmax, ymin, ymax)


# ---------------------------------------------------------------- 209's figure ---------------------------------------
def pick_frame(frames, plans):
    """The rule for the example frame: among the parity frames that have hits, answers and copies drawn whole, the one
    whose hits and misses are the most even (a frame where every state of the method shows)."""
    cand = [i for i, p in enumerate(plans) if p["hits"] > 0 and p["answered"] > 0 and p["whole"] > 0]
    return min(cand, key=lambda i: (abs(plans[i]["hits"] - plans[i]["misses"]), i))


def common_data(scene_key="S160_single", out_root=P209, parity_sub="06_parity", scene_root=None, arm="shared",
                scene_txt=None):
    scene_root = scene_root or os.path.join(P209, "02_scenes")
    scene_dir = os.path.join(scene_root, scene_key)
    scene_txt = scene_txt or os.path.join(scene_dir, f"{scene_key}.scene.txt")
    plans_csv = os.path.join(out_root, parity_sub, scene_key, f"{scene_key}_plans.csv")
    meshes, mesh_of, M, lo, hi = load_scene(scene_txt)
    pool_m = mesh_pool()
    names = {k: os.path.splitext(os.path.basename(p))[0] for k, p in meshes.items()}
    rig_of = {k: np.array(pool_m[names[k]]["rig_centre"]) for k in meshes}
    unit_of = {k: float(pool_m[names[k]]["unit_radius"]) for k in meshes}
    plans = load_plans_raw(plans_csv, arm)
    path_file, rows = find_path(scene_dir, scene_key, plans, M)
    frames, pool = replay(plans, mesh_of, rig_of, unit_of)
    print(f"{scene_key}: {len(M)} objects, {len(meshes)} meshes; parity path {os.path.basename(path_file)}; "
          f"{len(plans)} frames replayed, every frame's counts equal the tool's plans")
    return dict(scene_txt=scene_txt, plans_csv=plans_csv, meshes=meshes, mesh_of=mesh_of, M=M, lo=lo, hi=hi,
                pool_m=pool_m, names=names, rig_of=rig_of, unit_of=unit_of, plans=plans, path_file=path_file,
                rows=rows, frames=frames, pool=pool)


def main():
    D = common_data()
    plans, frames, pool, M, lo, hi = D["plans"], D["frames"], D["pool"], D["M"], D["lo"], D["hi"]
    fi = pick_frame(frames, plans)
    fr, pl = frames[fi], plans[fi]
    cam = D["rows"][fi]
    C = len(M)
    tri_mesh = mesh_top(D["meshes"][0])[3]
    mesh_path = D["meshes"][0]
    rig0 = D["rig_of"][0]
    n_keys = len(set(int(k) for k in fr["key"]))
    miss_keys = len(fr["ranked"])
    st = fr["state"]
    n_held = sum(1 for v in st.values() if v == "held")
    n_table = sum(1 for v in st.values() if v == "table")
    print(f"frame {pl['frame']}: kept {pl['kept']}, hits {pl['hits']} (held {n_held}, table {n_table}), misses "
          f"{pl['misses']} in {miss_keys} keys, answered {pl['answered']} via {pl['calls']} calls, whole {pl['whole']}, "
          f"entries at start {len(fr['start_entries'])}, distinct keys {n_keys}")
    timing = timing_medians(os.path.join(P209, "07_timing", "S160_single"), ["shared", "draw_all", "obj_frustum"])
    print("pooled median frame (us):", {k: round(v[0], 1) for k, v in timing.items()})

    fig, over, xs, pw = strip(4)
    titles(over, xs, ["1  Copies in the view", "2  Look up the shared store", "3  Answer the 16 biggest misses",
                      "4  Draw, and the store fills"],
           [f"real scene: {C} copies of T100k_1, frame {pl['frame']}",
            "every copy's camera in the one mesh's frame",
            f"{miss_keys} missing keys, ranked by screen size",
            "the same frame, and 60 frames from an empty store"])

    # ---- panel 1: the scene from above
    a1 = fig.add_axes([xs[0] + 0.006, 0.60, pw - 0.012, 0.29])
    scene_panel(a1, M, lo, hi, D["mesh_of"], D["pool_m"], D["names"], fr, cam)
    mesh_thumb(fig, [xs[0] + 0.012, 0.445, pw * 0.42, 0.15], mesh_path, rig0)
    over.text(xs[0] + pw * 0.47, 0.52, "\n".join(["one copy, from above:", "mesh T100k_1,", f"{tri_mesh:,} triangles,",
                                                                 "moved and turned", "per copy"]),
              fontsize=9.5, color=SLATE, va="center")
    ptext(over, xs[0], 0.415, [f"The per-object frustum test keeps {pl['kept']}",
                               f"of {C} copies ({C - pl['kept']} are outside the cone).",
                               "Draw-everything would draw all",
                               f"{C} whole: {C * tri_mesh / 1e6:.1f} million triangles."])
    h1 = [Rectangle((0, 0), 1, 1, fc=DARK), Rectangle((0, 0), 1, 1, fc=C_OUT),
          Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=8), Rectangle((0, 0), 1, 1, fc=SKY, alpha=0.3)]
    keep_legend(over, h1, ["copy kept (in the cone)", "copy outside the cone", "camera", "view cone (45 degrees)"],
                loc="upper left", bbox_to_anchor=(xs[0] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2,
                handlelength=1.2, columnspacing=0.8)

    # ---- panel 2: the store map
    a2 = fig.add_axes([xs[1] + 0.006, 0.435, pw - 0.012, 0.455])
    lmin = float(np.floor(np.log2(min(fr["du"].min(), min(p["du"] for p in pool)))))
    lmax = float(np.log2(max(fr["du"].max(), max(p["du"] for p in pool)))) + 0.3
    draw_store_map(a2, fr, pool, mesh_path, rig0, lmin, lmax)
    ptext(over, xs[1], 0.41, [f"{len(fr['start_entries'])} stored answers (wedges) from earlier",
                               f"frames serve {pl['hits']} copies: hits. {pl['misses']} copies",
                               "fall in no wedge: misses. The key is the",
                               "distance shell + direction cell (wider far away)."])
    h2 = [Line2D([], [], marker="o", ls="", mfc=C_HIT, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_ANS, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_WHOLE, mec="white", ms=8),
          Rectangle((0, 0), 1, 1, fc=PALE_GREEN, ec=GREEN), Line2D([], [], color=GREY, lw=1.0)]
    keep_legend(over, h2, [f"hit ({pl['hits']})", f"miss, answered now ({pl['answered']})", f"miss, drawn whole ({pl['whole']})",
                     "stored answer (its ball)", "ring: distance (mesh units)"], loc="upper left", bbox_to_anchor=(xs[1] + 0.004, 0.32), fontsize=9,
                frameon=False, ncol=2, handlelength=1.2, columnspacing=0.8)

    # ---- panel 3: ranked missing keys
    a3 = fig.add_axes([xs[2] + 0.062, 0.495, pw - 0.075, 0.375])
    ranked = fr["ranked"]
    scr = np.array([fr["best"][k][0] for k in ranked])
    askers = {}
    for i in np.flatnonzero([st[int(c)] in ("answered", "whole") for c in fr["ids"]]):
        k = (int(fr["mesh"][i]), int(fr["key"][i]))
        askers[k] = askers.get(k, 0) + 1
    ask = np.array([askers[k] for k in ranked])
    cols = [C_ANS if j < BUDGET else C_WHOLE for j in range(len(ranked))]
    a3.bar(np.arange(len(ranked)), scr / scr.max(), color=cols, width=0.82, zorder=2)
    a3.axvline(BUDGET - 0.5, color=DARK, lw=1.2, ls=(0, (4, 2)))
    a3.text(BUDGET - 0.2, 0.93, f"budget: {BUDGET}\nanswers a frame", fontsize=9, color=DARK, va="top")
    a3.set_xlim(-0.8, len(ranked) - 0.2)
    a3.set_ylim(0, 1.05)
    a3.set_xlabel("missing keys, biggest first", fontsize=9.5, color=SLATE)
    a3.set_ylabel("screen size (1 / distance squared,\nlargest = 1)", fontsize=9, color=SLATE)
    for s_ in ("top", "right"):
        a3.spines[s_].set_visible(False)
    a3.tick_params(labelsize=8.5, colors=SLATE)
    ans_cov = sum(ask[:BUDGET])
    ptext(over, xs[2], 0.41, [f"{pl['misses']} misses share {len(ranked)} keys. The first {BUDGET} keys",
                               f"are answered: {pl['calls']} network runs on the GPU, one",
                               f"dispatch each (209). They serve {pl['answered']} copies.",
                               f"The other {pl['whole']} copies are drawn whole."])
    h3 = [Rectangle((0, 0), 1, 1, fc=C_ANS), Rectangle((0, 0), 1, 1, fc=C_WHOLE)]
    keep_legend(over, h3, [f"answered now ({min(BUDGET, len(ranked))} keys)", f"over budget: drawn whole ({max(0, len(ranked) - BUDGET)} keys)"],
                loc="upper left", bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1,
                handlelength=1.2)
    print(f"answered keys cover {ans_cov} missing copies (plans: {pl['answered']})")

    # ---- panel 4: drawn frame (zoomed on the cone) and the warm-up
    def col4(c):
        s_ = st.get(c)
        if s_ is None:
            return C_OUT
        return {"held": C_HIT, "table": C_HIT, "answered": C_ANS, "whole": C_WHOLE}[s_]
    a4 = fig.add_axes([xs[3] + 0.006, 0.66, pw - 0.012, 0.23])
    scene_panel(a4, M, lo, hi, D["mesh_of"], D["pool_m"], D["names"], fr, cam, colour_of=col4,
                zoom=kept_zoom(M, lo, hi, fr["ids"], cam[:3]))
    a4w = fig.add_axes([xs[3] + 0.045, 0.495, pw - 0.060, 0.125])
    f_ = np.array([p["frame"] for p in plans])
    kept_ = np.array([p["kept"] for p in plans], float)
    a4w.stackplot(f_, np.array([p["hits"] for p in plans]) / kept_ * 100, np.array([p["answered"] for p in plans]) / kept_ * 100,
                  np.array([p["whole"] for p in plans]) / kept_ * 100, colors=[C_HIT, C_ANS, C_WHOLE], alpha=0.9)
    a4w.axvline(pl["frame"], color=DARK, lw=1.0, ls=(0, (3, 2)))
    a4w.set_xlim(0, f_.max())
    a4w.set_ylim(0, 100)
    a4w.set_xlabel("frame (store empty at frame 0)", fontsize=9, color=SLATE, labelpad=1)
    a4w.set_ylabel("% of kept", fontsize=9, color=SLATE)
    a4w.tick_params(labelsize=8.5, colors=SLATE)
    tot_h = sum(p["hits"] for p in plans) / sum(p["kept"] for p in plans) * 100
    ptext(over, xs[3], 0.41, [f"Hits and fresh answers draw their stored",
                               f"part list; {pl['whole']} copies are drawn whole. Over",
                               f"60 frames {tot_h:.0f} % of lookups hit; {plans[-1]['entries']} answers",
                               f"serve all {C} copies. Timed runs start primed."])
    h4 = [Rectangle((0, 0), 1, 1, fc=C_HIT), Rectangle((0, 0), 1, 1, fc=C_ANS), Rectangle((0, 0), 1, 1, fc=C_WHOLE),
          Rectangle((0, 0), 1, 1, fc=C_OUT)]
    keep_legend(over, h4, ["hit: stored list", "fresh answer: its list", "miss: drawn whole", "outside the cone"], loc="upper left", bbox_to_anchor=(xs[3] + 0.004, 0.32),
                fontsize=9, frameon=False, ncol=2, handlelength=1.2, columnspacing=0.8)

    sh, wh, lf = timing["shared"], timing["draw_all"], timing["obj_frustum"]
    cost = (f"Per frame at 160 copies (primed, pooled median of the timed rows): shared store {sh[0]:.0f} us against "
            f"{wh[0]:.0f} us for draw-everything and {lf[0]:.0f} us for per-object frustum culling. Recorded (run 2, "
            f"27 new paths, 2026-11-26): frames 81 to 87 % shorter than draw-everything (0.19 at 160 copies, 0.13 at "
            f"640); no faster than one store per copy (1.003 and 1.010), and some camera paths got slower.")
    source = (f"Source: scene {rel(D['scene_txt'])}; camera {rel(D['path_file'])} (the parity path, frame {pl['frame']}); "
              f"per-frame plans {rel(D['plans_csv'])} (kept copies, their object-frame eyes, counts); states per copy "
              f"from a replay of the tool's rule (idea 209's scripts/timed_core.py with idea 200's lod_core keys), every "
              f"frame's counts equal to the plans CSV; mesh {mesh_path}, rig and unit radius from "
              f"{rel(POOL_JSON)}; times from playground/_output/209_many_copies_shared_cache_timed/full/07_timing/"
              f"S160_single (timed rows, all paths and seeds); result from winning_ideas/209_many_copies_shared_cache_"
              f"timed/GRADUATION.md and doc/repport/ideas_book/insert_headlines.py. Frame picked: among parity frames with "
              f"hits, answers and whole copies, the one with the most even hits and misses. Schematic: copies drawn as "
              f"their box footprint; in panel 2 the wedges are drawn in direction and distance only (the real ball also "
              f"checks the height angle) and the mesh at the centre is not to scale.")
    bottom(over, cost, source)
    out = os.path.join(OUT_DIR, "w209_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
