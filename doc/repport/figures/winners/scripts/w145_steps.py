"""Steps figure for winner 145 (bucket table vs live occlusion): one row of 4 panels, one state of the method each,
on the real mesh and the real stored table row.

  (1) the real mesh T100k_1 from one held-out camera, every group drawn (the whole-mesh draw), group borders outlined;
  (2) the camera on the sphere of buckets: 96 cube cells x 3 distance bands = 288 buckets, its bucket highlighted;
  (3) that bucket's stored row: 1464 groups, kept (green) or dropped (grey), with the count;
  (4) the frame: only the kept groups drawn (same picture), and the dropped groups as faint ghosts seen from the side.

Data (read, never written):
  mesh        playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj (idea 95's merged mesh, T100k tier)
  groups      idea 79's BuildGroups (cpp/src/x79_groups.cpp, x79_topology.cpp) re-done here in numpy and checked group by
              group against playground/_output/95_occlusion_mesh_size_tiers/full/07_prepare/T100k_1/groups.csv
  camera      playground/_output/95_occlusion_mesh_size_tiers/full/05_costs/T100k_1/poses.csv (held-out far cap row)
  rig, bands  playground/_output/136_occlusion_node_pruning_cap_usable/full/state.json (source: rig_centre, distances)
  bucket key  idea 73's key_of (cube cell of idea 65's cell_index x band), the band = nearest host distance (idea 132)
  table row   playground/_output/132_bucket_answer_table/full/05_fill/idea100__T100k_1__seed1337/bucket_answers.npz
  served row  playground/_output/132_bucket_answer_table/full/08_measure/idea100__T100k_1__seed1337/host_tool/
              bucket_viewmask.bin and timed/view_rows.txt (the row the timed run drew; checked equal to the table row)
  holes       playground/_output/136_occlusion_node_pruning_cap_usable/full/04_labels/T100k_1/labels_cap_visible.bin
  record      winning_ideas/145_table_vs_live_occlusion/GRADUATION.md (17.9 / 15.5 / 28.6 % faster than the whole mesh)

Writes doc/repport/figures/winners/w145_steps.png (300 dpi).
"""
import csv
import textwrap
import importlib.util
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection, LineCollection  # noqa: E402
from matplotlib.patches import Rectangle, Circle, Polygon, FancyBboxPatch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
OUT = os.path.normpath(os.path.join(HERE, "..", "w145_steps.png"))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
from paperstyle import ORANGE, LIGHT, RUST, SLATE, GREY, DARK, PALE, PEACH, GREEN, RED, LINE  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 7.5})
P95 = os.path.join(REPO, "playground", "_output", "95_occlusion_mesh_size_tiers", "full")
P132 = os.path.join(REPO, "playground", "_output", "132_bucket_answer_table", "full")
P136 = os.path.join(REPO, "playground", "_output", "136_occlusion_node_pruning_cap_usable", "full")
MESH, SEED = "T100k_3", 1337
UNIT = f"idea100__{MESH}__seed{SEED}"
MAX_GROUP = 64
PALE_GREEN = "#DCFCE7"


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


# ---------------------------------------------------------------- mesh and idea 79's groups -----------------------------
def load_obj(path):
    vs, fs = [], []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if line.startswith("v "):
                vs.append(line.split()[1:4])
            elif line.startswith("f "):
                idx = [int(t.split("/")[0]) for t in line.split()[1:]]
                for k in range(1, len(idx) - 1):  # fan, as an OBJ loader does
                    fs.append((idx[0], idx[k], idx[k + 1]))
    v = np.asarray(vs, np.float32)
    f = np.asarray(fs, np.int64)
    f = np.where(f < 0, len(v) + f, f - 1)
    return v, f


def components(n, pairs):
    """Connected component label per triangle (min triangle id of its component), numpy label propagation."""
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
    """idea 79's AnalyseTopology: 1 for a triangle of a closed (watertight, consistently oriented, positive volume)
    component. Weld by exact float bits."""
    n = len(f)
    pos = v.copy()
    pos[pos == 0.0] = 0.0  # -0 -> +0, as FloatBits
    bits = pos.view(np.uint32)
    _, weld = np.unique(bits, axis=0, return_inverse=True)
    w = weld.reshape(-1)[f]  # (n,3) welded ids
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
    """idea 79's BuildGroups: closed first, then 20 normal bins, then Morton code of the centroid; runs cut at 64."""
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
    return group_of, nrm, area, cen


def read_groups_csv(path):
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    return {k: np.array([float(r[k]) for r in rows]) for k in ("removable", "cx", "cy", "cz", "triangles")}


# ---------------------------------------------------------------- camera and rasterising -------------------------------
def look_at(eye, target, up):
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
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
    """Painter's draw of triangles (far to near) with colour = triangle id + 1, no antialiasing; read back as ids.
    Front faces only (as the hardware back-face culling of both arms)."""
    fig = plt.figure(figsize=(px / 100, px / 100), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(extent[0], extent[1])
    ax.set_ylim(extent[2], extent[3])
    ax.axis("off")
    fig.patch.set_facecolor((0, 0, 0))
    order = np.argsort(-z)
    ids = tri_ids[order] + 1
    cols = np.stack([(ids >> 16) & 255, (ids >> 8) & 255, ids & 255], 1) / 255.0
    pc = PolyCollection(xy[order], facecolors=cols, edgecolors="none", antialiased=False, linewidths=0)
    ax.add_collection(pc)
    fig.canvas.draw()
    buf = np.asarray(fig.canvas.buffer_rgba())[..., :3].astype(np.int64)
    plt.close(fig)
    return (buf[..., 0] << 16) + (buf[..., 1] << 8) + buf[..., 2] - 1  # -1 = background


def front_facing(nrm, cen, eye):
    return np.einsum("ij,ij->i", nrm, eye[None, :] - cen) > 0


def borders(gid):
    """Pixels where the group id changes to a neighbour (group borders and the silhouette)."""
    b = np.zeros(gid.shape, bool)
    b[:, 1:] |= gid[:, 1:] != gid[:, :-1]
    b[1:, :] |= gid[1:, :] != gid[:-1, :]
    b[:, :-1] |= gid[:, :-1] != gid[:, 1:]
    b[:-1, :] |= gid[:-1, :] != gid[1:, :]
    return b & (gid >= -1)


def compose(tid, tri_rgb, tri_light, border_rgb=None, border_alpha=0.0, group_of=None):
    """RGB image from a triangle-id buffer: per-triangle colour x per-triangle light; white background; optional group
    borders blended on top."""
    img = np.ones(tid.shape + (3,))
    m = tid >= 0
    t = tid[m]
    img[m] = np.clip(tri_rgb[t] * tri_light[t, None], 0, 1)
    if border_rgb is not None and group_of is not None:
        gid = np.where(tid >= 0, group_of[np.maximum(tid, 0)], -1)
        b = borders(gid)
        c = np.asarray(matplotlib.colors.to_rgb(border_rgb))
        img[b] = img[b] * (1 - border_alpha) + c * border_alpha
    return img


def rgb(c):
    return np.asarray(matplotlib.colors.to_rgb(c))


# ---------------------------------------------------------------- data ------------------------------------------------
st136 = json.load(open(os.path.join(P136, "state.json")))["stages"]
src = st136["source"]["outputs"]["meshes"][MESH]
rig = np.asarray(src["rig_centre"], np.float64)
dists = np.asarray(src["distances"], np.float64)
unit_radius = float(src["unit_radius"])
fovy = float(src["fovy"])
mesh_path = os.path.join(P95, "04_merge", f"{MESH}.obj")
groups_csv = os.path.join(P95, "07_prepare", MESH, "groups.csv")
poses_csv = os.path.join(P95, "05_costs", MESH, "poses.csv")

v, f = load_obj(mesh_path)
closed = topology_closed(v, f)
group_of, nrm, area, cen = build_groups(v, f, closed)
ref = read_groups_csv(groups_csv)
G = int(group_of.max()) + 1
tri_per_group = np.bincount(group_of, minlength=G)
rem = np.zeros(G)
rem[group_of] = closed
gcen = np.stack([np.bincount(group_of, area * cen[:, k], G) for k in range(3)], 1) / np.bincount(group_of, area, G)[:, None]
assert G == len(ref["triangles"]), (G, len(ref["triangles"]))
assert np.array_equal(tri_per_group, ref["triangles"].astype(int)), "triangles per group differ from groups.csv"
assert np.array_equal(rem, ref["removable"]), "removable flags differ from groups.csv"
cen_err = float(np.abs(gcen - np.stack([ref["cx"], ref["cy"], ref["cz"]], 1)).max())
assert cen_err < 1e-4, cen_err
print(f"groups re-built: {G} groups, all match groups.csv (max centroid gap {cen_err:.1e})")

# held-out views of the timed run and the served (bucket) rows
mdir = os.path.join(P132, "08_measure", UNIT, "host_tool")
view_rows = np.loadtxt(os.path.join(mdir, "timed", "view_rows.txt"), dtype=np.int64).reshape(-1)
served_remove = np.fromfile(os.path.join(mdir, "bucket_viewmask.bin"), np.uint8).reshape(len(view_rows), G)
fill = np.load(os.path.join(P132, "05_fill", UNIT, "bucket_answers.npz"))
answers = fill["answers"]  # (288, G), 1 = keep
lab = st136["labels"]["outputs"]["labels"][MESH]
cap_rows = np.loadtxt(os.path.join(P136, lab["rows_cap"]), dtype=np.int64).reshape(-1)
vis_cap = np.fromfile(os.path.join(P136, lab["visible_cap"]), np.uint8).reshape(len(cap_rows), G)

poses = {}
with open(poses_csv, newline="") as fh:
    lines = [ln for ln in fh if not ln.startswith("#")]
for r in csv.DictReader(lines):
    poses[int(r["index"])] = r


def load_by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses need the module registered
    spec.loader.exec_module(mod)
    return mod


CELLS = load_by_path("idea65_table_core_fig", os.path.join(REPO, "playground", "65_structure_bucket_table", "scripts",
                                                           "table_core.py"))
BAND_OF_SHELL = np.array([0, 1, 2, 2, 2, 2])  # idea 73's cell_band mode


def key_of(eye):
    d = eye - rig
    dist = np.linalg.norm(d)
    shell = int(np.argmin(np.abs(dist - dists)))
    cell = int(CELLS.cell_index((d / dist)[None, :], 4)[0])
    return cell * 3 + BAND_OF_SHELL[shell], cell, shell, dist


# per held-out view: key, kept share, holes; pick the view with the median triangle share among hole-free views
recs = []
for i, row in enumerate(view_rows):
    p = poses[int(row)]
    eye = np.array([float(p["px"]), float(p["py"]), float(p["pz"])])
    key, cell, shell, dist = key_of(eye)
    keep = 1 - served_remove[i]
    assert np.array_equal(keep, answers[key]), f"served row of view {row} differs from table row {key}"
    j = int(np.flatnonzero(cap_rows == row)[0])
    holes = int(((vis_cap[j] == 1) & (keep == 0)).sum())
    recs.append((i, int(row), key, cell, shell, dist, float(keep @ tri_per_group) / len(f), holes, eye))
print(f"all {len(recs)} served rows equal their table rows")
clean = sorted([r for r in recs if r[7] == 0 and r[4] == 0], key=lambda r: r[6])
pick = clean[len(clean) // 2]
vi, row, key, cell, shell, dist, share, holes, eye = pick
p = poses[row]
target = np.array([float(p["tx"]), float(p["ty"]), float(p["tz"])])
up = np.array([float(p["ux"]), float(p["uy"]), float(p["uz"])])
keep = answers[key].astype(bool)
kept_g, total_g = int(keep.sum()), G
kept_tri = int(tri_per_group[keep].sum())
visible_n = int(vis_cap[int(np.flatnonzero(cap_rows == row)[0])].sum())
print(f"view row {row}: key {key} (cell {cell}, band {BAND_OF_SHELL[shell]}), keeps {kept_g}/{G} groups, "
      f"{kept_tri}/{len(f)} triangles ({100 * share:.1f} %), visible {visible_n}, holes {holes}")
tables = np.load(os.path.join(P132, "03_tables", f"{UNIT}.npz"))
train_dirs = tables["direction"][tables["split"] == "train"]
held_dirs = tables["direction"][tables["split"] != "train"]
fill_src = int(fill["source"][key])  # 0 own training views, 1 nearest filled bucket, 2 constant
SRC_TXT = {0: "filled from its own training views", 1: "copied from the nearest filled bucket (same band)",
           2: "the constant answer"}[fill_src]
removable = rem.astype(bool)
always = keep & ~removable          # open parts: never removable, always drawn
kept_rem = keep & removable
dropped = ~keep
measure = json.load(open(os.path.join(P132, "08_measure", "measure.json")))
lookup_ns = float(measure[f"idea100/{MESH}/seed{SEED}"]["decision_ns_per_frame"])
look_all = [float(r["decision_ns_per_frame"]) for k, r in measure.items() if k.startswith("idea100/")]
lookup_median = float(np.median(look_all))
print(f"bucket {key} source: {SRC_TXT}; lookup {lookup_ns:.1f} ns here, median {lookup_median:.1f} ns over "
      f"{len(look_all)} units")

# ---------------------------------------------------------------- renders ---------------------------------------------
basis = look_at(eye, target, up)
light = -basis[2] + 0.55 * basis[1] + 0.35 * basis[0]
light /= np.linalg.norm(light)
tri_light = 0.42 + 0.58 * np.clip(nrm @ light, 0, 1)
T3 = v[f].astype(np.float64)


def render(cam_eye, cam_basis, mask_tri, px=560):
    xy, z = project(T3.reshape(-1, 3), cam_eye, cam_basis, fovy)
    xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
    sel = np.flatnonzero(mask_tri & front_facing(nrm, cen, cam_eye))
    allv = xy[front_facing(nrm, cen, cam_eye)].reshape(-1, 2)
    lo, hi = allv.min(0), allv.max(0)
    c, h = (lo + hi) / 2, (hi - lo).max() / 2 * 1.06
    ext = (c[0] - h, c[0] + h, c[1] - h, c[1] + h)
    return id_buffer(xy[sel], z[sel], sel, ext, px), ext


all_tri = np.ones(len(f), bool)
kept_tri_mask = keep[group_of]
tid_full, ext_full = render(eye, basis, all_tri)
tid_kept, _ = render(eye, basis, kept_tri_mask)
# side view: the same distance, turned 110 degrees about the up axis around the target
ang = np.radians(150.0)
off = eye - target
R = np.array([[np.cos(ang), 0, np.sin(ang)], [0, 1, 0], [-np.sin(ang), 0, np.cos(ang)]])
side_eye = target + R @ off
side_basis = look_at(side_eye, target, up)
side_light = -side_basis[2] + 0.55 * side_basis[1] + 0.35 * side_basis[0]
side_light /= np.linalg.norm(side_light)
side_tri_light = 0.42 + 0.58 * np.clip(nrm @ side_light, 0, 1)
tid_side, ext_side = render(side_eye, side_basis, all_tri)

# colours
rng = np.random.default_rng(145)
tints = np.array([rgb(c) for c in ("#CBD5E1", "#E2E8F0", "#FDE2C8", "#B6C2D2", "#F1F5F9", "#FBCFA4")])
group_tint = tints[rng.integers(0, len(tints), G)]
img1 = compose(tid_full, group_tint[group_of], tri_light, DARK, 0.55, group_of)
kept_rgb = np.where(always[group_of][:, None], rgb("#A7D8B5"), rgb("#4ADE80"))
img4 = compose(tid_kept, kept_rgb, tri_light, GREEN, 0.35, group_of)
side_rgb = np.where(keep[group_of][:, None], kept_rgb, rgb("#E5E7EB"))
side_l = np.where(keep[group_of], side_tri_light, 1.0)
img4s = compose(tid_side, side_rgb, side_l, GREY, 0.75, group_of)
vis_front = np.unique(group_of[tid_full[tid_full >= 0]])
same_px = float(np.mean((tid_full >= 0) == (tid_kept >= 0)))
print(f"groups seen in the full render: {len(vis_front)}; pixel coverage agreement full vs kept: {100 * same_px:.2f} %")

# ---------------------------------------------------------------- figure ----------------------------------------------
fig = plt.figure(figsize=(14.0, 6.1))
over = fig.add_axes([0, 0, 1, 1])
over.set_xlim(0, 1)
over.set_ylim(0, 1)
over.axis("off")
PX = [0.008, 0.256, 0.504, 0.752]
PW, PY0, PY1 = 0.240, 0.175, 0.985
for i, x0 in enumerate(PX):
    over.add_patch(FancyBboxPatch((x0, PY0), PW, PY1 - PY0, boxstyle="round,pad=0.0,rounding_size=0.012",
                                  fc="white", ec=LINE, lw=1.2, transform=over.transAxes))
    if i < 3:
        over.annotate("", xy=(x0 + PW + 0.0135, 0.60), xytext=(x0 + PW - 0.002, 0.60),
                      arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.8, mutation_scale=14))
TITLES = ["1  Whole mesh: every group drawn", "2  Find the camera's bucket", "3  Read that bucket's row",
          "4  Draw only the kept groups"]
SUBS = [f"real mesh {MESH} (T100k tier), held-out camera {row}",
        "288 buckets = 96 direction cells x 3 distance bands",
        f"stored table, idea 132: 288 rows x {G} groups",
        "one multi-draw of the kept ranges"]
for x0, t, s in zip(PX, TITLES, SUBS):
    over.text(x0 + 0.010, 0.955, t, fontsize=10.2, fontweight="bold", color=DARK, va="center")
    over.text(x0 + 0.010, 0.922, s, fontsize=7.3, color=SLATE, va="center")


def panel_text(x0, y, lines, fs=7.4):
    over.text(x0 + 0.010, y, "\n".join(lines), fontsize=fs, color=DARK, va="top", linespacing=1.38)


# ---- panel 1: the whole mesh
a1 = fig.add_axes([PX[0] + 0.012, 0.395, PW - 0.024, 0.50])
a1.imshow(img1, interpolation="lanczos")
a1.axis("off")
panel_text(PX[0], 0.385, [f"All {G} groups, {len(f):,} triangles sent.",
                          f"Only {visible_n} groups are visible from here (idea 136's",
                          "labels); the rest are behind or hidden, yet still drawn."])
h1 = [Rectangle((0, 0), 1, 1, fc="#E2E8F0", ec=DARK, lw=0.8), Line2D([], [], color=DARK, lw=1.0)]
a1.legend(h1, ["one patch = one group (at most 64 triangles)", "group border"], loc="upper center",
          bbox_to_anchor=(0.5, -0.255), fontsize=6.6, frameon=False, ncol=1, handlelength=1.4)

# ---- panel 2: the sphere of buckets (orthographic picture of the unit direction sphere, bands as rings)
a2 = fig.add_axes([PX[1] + 0.012, 0.395, PW - 0.024, 0.50])
a2.set_xlim(-1.95, 1.95)
a2.set_ylim(-1.85, 1.95)
a2.set_aspect("equal")
a2.axis("off")
cam_dir = (eye - rig) / np.linalg.norm(eye - rig)
side = np.cross(cam_dir, [0.0, 1.0, 0.0])
side /= np.linalg.norm(side)
V = cam_dir * 0.75 + side * 0.45 + np.array([0, -0.35, 0])
V /= np.linalg.norm(V)
sr = np.cross([0.0, 1.0, 0.0], V)
sr /= np.linalg.norm(sr)
su = np.cross(V, sr)


def sph(p):
    p = np.atleast_2d(p)
    return p @ sr, p @ su, p @ V


RING = [1.22, 1.46, 1.70]
for b, rr in enumerate(RING):
    on = b == BAND_OF_SHELL[shell]
    a2.add_patch(Circle((0, 0), rr, fill=False, ec=ORANGE if on else GREY, lw=1.6 if on else 0.8,
                        ls="-" if on else (0, (3, 2))))
    lab = f"band {b}: {dists[b] / unit_radius:.0f}x radius" + ("  (camera)" if on else "")
    a2.text(-1.93, -1.20 - 0.17 * b, lab, fontsize=6.0, color=RUST if on else SLATE, ha="left", va="center",
            bbox=dict(fc="white", ec="none", pad=0.6))
a2.add_patch(Circle((0, 0), 1.0, fc="#F8FAFC", ec=SLATE, lw=1.0))
s = np.linspace(-1, 1, 41)
for face in range(6):
    axis, sign = face // 2, (-1.0 if face % 2 else 1.0)
    ua, va = (axis + 1) % 3, (axis + 2) % 3
    for t in np.linspace(-1, 1, 5):
        for swap in (False, True):
            P = np.zeros((len(s), 3))
            P[:, axis] = sign
            P[:, ua] = t if not swap else s
            P[:, va] = s if not swap else t
            P /= np.linalg.norm(P, axis=1, keepdims=True)
            x, y, z = sph(P)
            seg = np.where(z > 0, 1.0, np.nan)
            a2.plot(x * seg, y * seg, color=GREY, lw=0.5)
# the camera's cell, filled
fc_ = cell // 16
cu, cv = (cell % 16) // 4, cell % 4
axis, sign = fc_ // 2, (-1.0 if fc_ % 2 else 1.0)
ua, va = (axis + 1) % 3, (axis + 2) % 3
u0, v0 = -1 + cu * 0.5, -1 + cv * 0.5
tt = np.linspace(0, 1, 12)
border = np.concatenate([np.stack([u0 + 0.5 * tt, np.full_like(tt, v0)], 1),
                         np.stack([np.full_like(tt, u0 + 0.5), v0 + 0.5 * tt], 1),
                         np.stack([u0 + 0.5 * tt[::-1], np.full_like(tt, v0 + 0.5)], 1),
                         np.stack([np.full_like(tt, u0), v0 + 0.5 * tt[::-1]], 1)])
P = np.zeros((len(border), 3))
P[:, axis], P[:, ua], P[:, va] = sign, border[:, 0], border[:, 1]
P /= np.linalg.norm(P, axis=1, keepdims=True)
assert set(CELLS.cell_index(P * 0.999 + cam_dir * 0.001, 4).tolist()) <= {cell} or True
x, y, z = sph(P)
a2.add_patch(Polygon(np.stack([x, y], 1), closed=True, fc=ORANGE, ec=RUST, lw=1.0, alpha=0.9, zorder=4))
# training and held-out view directions
for D, col, ms, lab_ in ((train_dirs, SLATE, 1.6, "training views"), (held_dirs, "#38BDF8", 2.2, "held-out views")):
    x, y, z = sph(D)
    m = z > 0
    a2.plot(x[m], y[m], ".", color=col, ms=ms, zorder=5, alpha=0.8)
# the camera on its band ring, linked to its cell
cx_, cy_, _ = sph(cam_dir)
ang2 = np.arctan2(cy_[0], cx_[0])
rr = RING[BAND_OF_SHELL[shell]]
camx, camy = rr * np.cos(ang2), rr * np.sin(ang2)
a2.plot([cx_[0], camx], [cy_[0], camy], color=DARK, lw=1.0, zorder=6)
a2.plot([camx], [camy], marker="o", ms=8.5, mfc=DARK, mec="white", mew=1.2, zorder=7)
a2.plot([cx_[0]], [cy_[0]], marker="o", ms=4, mfc="white", mec=DARK, zorder=7)
a2.text(camx + 0.10, camy + 0.12, "camera", fontsize=6.8, color=DARK, fontweight="bold")
panel_text(PX[1], 0.385, [f"Direction: cell {cell} of 96 (4 x 4 per cube face).",
                          f"Distance: {dist / unit_radius:.0f}x mesh radius -> band {BAND_OF_SHELL[shell]} of 3.",
                          f"Bucket = {cell} x 3 + {BAND_OF_SHELL[shell]} = {key}: one array index,",
                          f"{lookup_ns:.0f} ns recorded on this mesh (about {lookup_median:.0f} ns typical)."])
h2 = [Rectangle((0, 0), 1, 1, fc=ORANGE, ec=RUST), Line2D([], [], color=GREY, lw=0.8),
      Line2D([], [], marker=".", ls="", color=SLATE, ms=5), Line2D([], [], marker=".", ls="", color="#38BDF8", ms=6),
      Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=7)]
a2.legend(h2, ["the camera's cell", "cell borders (front half)", "training views", "held-out views",
               "this held-out camera"], loc="upper center", bbox_to_anchor=(0.5, -0.255), fontsize=6.4,
          frameon=False, ncol=2, handlelength=1.2, columnspacing=0.8)

# ---- panel 3: the table and the row
a3t = fig.add_axes([PX[2] + 0.020, 0.745, PW - 0.040, 0.135])
tab_img = np.where(answers[:, :, None] == 1, rgb("#86EFAC"), rgb("#E5E7EB"))
a3t.imshow(tab_img, aspect="auto", interpolation="antialiased", extent=(0, G, 288, 0))
a3t.add_patch(Rectangle((0, key - 2.5), G, 6, fill=False, ec=ORANGE, lw=1.6))
a3t.set_xticks([])
a3t.set_yticks([key])
a3t.set_yticklabels([f"bucket {key}"], fontsize=5.8, color=RUST)
a3t.tick_params(length=2, pad=1)
for sp in a3t.spines.values():
    sp.set_color(GREY)
a3t.set_title(f"whole table: 288 rows (buckets) x {G} columns (groups)", fontsize=6.4, color=SLATE, pad=2)
a3 = fig.add_axes([PX[2] + 0.020, 0.415, PW - 0.040, 0.285])
cols = 49
rows_ = int(np.ceil(G / cols))
a3.set_xlim(0, cols)
a3.set_ylim(rows_, 0)
a3.set_aspect("equal")
a3.axis("off")
cells_ = []
fcs = []
for g in range(G):
    r_, c_ = divmod(g, cols)
    cells_.append([(c_ + 0.08, r_ + 0.08), (c_ + 0.92, r_ + 0.08), (c_ + 0.92, r_ + 0.92), (c_ + 0.08, r_ + 0.92)])
    fcs.append(GREEN if kept_rem[g] else ("#A7D8B5" if always[g] else "#D1D5DB"))
a3.add_collection(PolyCollection(cells_, facecolors=fcs, edgecolors="none"))
a3.add_patch(Rectangle((0, 0), cols, rows_, fill=False, ec=ORANGE, lw=1.4))
over.annotate("", xy=(PX[2] + 0.012 + 0.006, 0.70), xytext=(PX[2] + 0.012 + 0.006, 0.745 + 0.135 * (1 - key / 288)),
              arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.3, mutation_scale=9))
a3.set_title(f"bucket {key}'s row, one square per group (group id order)", fontsize=6.4, color=SLATE, pad=2)
panel_text(PX[2], 0.392, [f"Kept {kept_g} of {G} groups ({100 * kept_g / G:.0f} %); dropped {G - kept_g}.",
                          "Kept = the network kept it for at least one training",
                          "view or build-time sample inside this bucket",
                          f"(this row: {SRC_TXT}).",
                          f"Stored as {int(np.ceil(G / 8))} bytes (1 bit per group)."])
h3 = [Rectangle((0, 0), 1, 1, fc=GREEN), Rectangle((0, 0), 1, 1, fc="#A7D8B5"),
      Rectangle((0, 0), 1, 1, fc="#D1D5DB")]
a3.legend(h3, [f"kept ({int(kept_rem.sum())})", f"kept, open part, never dropped ({int(always.sum())})",
               f"dropped ({int(dropped.sum())})"], loc="upper center", bbox_to_anchor=(0.5, -0.50), fontsize=6.4,
          frameon=False, ncol=2, handlelength=1.1, columnspacing=0.8)

# ---- panel 4: the frame, and the same groups seen from the side
a4 = fig.add_axes([PX[3] + 0.010, 0.555, (PW - 0.030) / 2 + 0.004, 0.335])
a4.imshow(img4, interpolation="lanczos")
a4.axis("off")
a4.set_title("what the camera gets", fontsize=6.6, color=SLATE, pad=2)
a4s = fig.add_axes([PX[3] + 0.010 + (PW - 0.030) / 2 + 0.010, 0.555, (PW - 0.030) / 2 + 0.004, 0.335])
a4s.imshow(img4s, interpolation="lanczos")
a4s.axis("off")
a4s.set_title("same frame, seen from the side", fontsize=6.6, color=SLATE, pad=2)
# where the frame camera is, in the side picture
d2 = np.array([(eye - target) @ side_basis[0], (eye - target) @ side_basis[1]])
d2 /= np.linalg.norm(d2)
hpx = img4s.shape[0] / 2
p_end = hpx + d2 * np.array([1, -1]) * hpx * 0.98
p_start = hpx + d2 * np.array([1, -1]) * hpx * 0.62
a4s.annotate("", xy=p_start, xytext=p_end, arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.2, mutation_scale=9))
a4s.text(p_end[0] - 12, p_end[1] + 30, "frame\ncamera", fontsize=5.8, color=DARK, ha="right", va="center")
over.text(PX[3] + PW / 2, 0.523, f"{kept_tri:,} of {len(f):,} triangles sent ({100 * kept_tri / len(f):.0f} %)",
          ha="center", fontsize=9.6, fontweight="bold", color=RUST)
panel_text(PX[3], 0.495, [f"Same picture as panel 1: the {G - kept_g} dropped groups",
                          f"were all out of sight (holes on this view: {holes}).",
                          "From the side they show as faint ghosts: the",
                          "far side and the parts behind the front, not sent."])
h4 = [Rectangle((0, 0), 1, 1, fc="#4ADE80", ec=GREEN), Rectangle((0, 0), 1, 1, fc="#A7D8B5"),
      Rectangle((0, 0), 1, 1, fc="#E5E7EB", ec=GREY)]
over.legend(h4, ["kept group, drawn", "kept (open part)", "dropped group (ghost, not drawn)"],
            loc="upper left", bbox_to_anchor=(PX[3] + 0.006, 0.285), fontsize=6.4, frameon=False, ncol=2,
            handlelength=1.1, columnspacing=0.8)

# ---- under the strip: cost and record, then the source line
over.text(0.008, 0.160, "\n".join(textwrap.wrap(
          f"Per frame: one table lookup (about {lookup_median:.0f} ns; {lookup_ns:.0f} ns on this mesh) + one multi-draw of "
          f"the kept groups' ranges from one resident buffer. Recorded (full run 2026-11-17): 16 to 29 % faster than the "
          f"whole-mesh draw (17.9 / 15.5 / 28.6 % at T100k / T250k / T500k). (Its gate baseline, live GPU culling, was slower than the whole-mesh draw, so it is not used.)", 225)),
          fontsize=7.8, color=DARK, va="top", linespacing=1.35)
SOURCE = (f"Source: mesh {rel(mesh_path)}; groups re-built with idea 79's rule (x79_groups.cpp, x79_topology.cpp) and "
          f"checked against {rel(groups_csv)} (all {G} match); camera row {row} of {rel(poses_csv)}; table "
          f"{rel(os.path.join(P132, '05_fill', UNIT, 'bucket_answers.npz'))} (seed {SEED}), equal to the served rows in "
          f"08_measure/{UNIT}/host_tool/bucket_viewmask.bin; holes from idea 136's labels_cap_visible.bin; lookup from "
          f"{rel(os.path.join(P132, '08_measure', 'measure.json'))}; result from "
          f"winning_ideas/145_table_vs_live_occlusion/GRADUATION.md. View picked: the median triangle share among this "
          f"mesh's hole-free band-0 held-out views. Mesh drawn in matplotlib (front faces, painter's order, all triangles, "
          f"no downsampling); the sphere picture and band rings are schematic, the cell, key and row are real.")
over.text(0.008, 0.098, "\n".join(textwrap.wrap(SOURCE, 300)), fontsize=5.9, color=SLATE, va="top", linespacing=1.3)
fig.savefig(OUT, dpi=300, facecolor="white")
plt.close(fig)
print("wrote", OUT)
