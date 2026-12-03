"""Steps figure for winner 146 (shadow caster table + light frustum): one row of 4 panels, one state of the method each,
on the real mesh, the real held-out light pose, the real stored table and the groups the timed run really drew.

  (1) the plain check (checking every part): every group's box tested against the light's frustum; the real mesh seen
      from the side, the light and its frustum drawn, the groups the check keeps in peach;
  (2) the light's position picks a table cell: distance shell bin x a 16 x 16 octahedral grid of its direction; the
      training light poses of the seed, the held-out light and its cell;
  (3) that cell's stored row (the groups that owned a shadow texel from a training pose in the cell) AND the light frustum;
  (4) the shadow pass draws only those groups: the light's view (the shadow map content) and the same frame from the side.

Data (read, never written):
  mesh        playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/T100k_1.obj (the tier median mesh of 146)
  groups      playground/_output/109_shadow_caster_culling/full/03_tree/T100k_1/groups_group_of.bin, groups_boxes.bin
  lights      playground/_output/109_shadow_caster_culling/full/04_poses/T100k_1/heldout_lights.csv (held-out poses);
              playground/_output/146_shadow_caster_table_frustum/full/05_poses/T100k_1/train_seed<S>_lights.csv
  table       playground/_output/146_shadow_caster_table_frustum/full/07_table/T100k_1/table_seed<S>.bin (read with
              idea 146's own read_table), train_seed<S>_cells.bin
  drawn       playground/_output/146_shadow_caster_table_frustum/full/08_draw/T100k_1/run_keep_*.bin and run_shadow.csv
              (the groups and the per-pose GPU, decision and hand-off times of the timed run)
  holes       playground/_output/109_shadow_caster_culling/full/05_labels/T100k_1/labels_heldout_visible.bin
  record      winning_ideas/146_shadow_caster_table_frustum/GRADUATION.md, full/10_summary/gate_summary.md

The functions here are also used by w162_steps.py (winner 162: the same table against the tuned check).
Writes doc/repport/figures/winners/w146_steps.png.
"""
import importlib.util
import os
import sys
import textwrap

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Rectangle, Polygon, FancyBboxPatch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
from paperstyle import ORANGE, RUST, SLATE, GREY, DARK, GREEN, LINE  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
P95 = os.path.join(REPO, "playground", "_output", "95_occlusion_mesh_size_tiers", "full")
P109 = os.path.join(REPO, "playground", "_output", "109_shadow_caster_culling", "full")
P146 = os.path.join(REPO, "playground", "_output", "146_shadow_caster_table_frustum", "full")
MESH = "T100k_1"
PEACH_G = "#FBCFA4"
GHOST = "#E5E7EB"
KEPT = "#4ADE80"
BLUE = "#38BDF8"


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


def relo(p):
    """A path under playground/_output/, written without that prefix (the source lines say so)."""
    return os.path.relpath(p, os.path.join(REPO, "playground", "_output")).replace("\\", "/")


LEG_Y = 0.372


def rgb(c):
    return np.asarray(matplotlib.colors.to_rgb(c))


def load_by_path(name, path):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


CORE = load_by_path("idea146_core_fig", os.path.join(REPO, "playground", "146_shadow_caster_table_frustum", "scripts",
                                                     "shadow_table_core.py"))


# ---------------------------------------------------------------- mesh and drawing helpers ------------------------------
def load_obj(path):
    """Vertices and fan-triangulated faces of an OBJ (as the tools' loader: faces in file order)."""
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


def tri_normals(T):
    cr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    return np.where(ln[:, None] > 0, cr / np.where(ln > 0, ln, 1)[:, None], [0, 0, 1])


def basis_of(eye, target, ref=None):
    """right, up, forward of a camera at eye aimed at target; reference up y (z when the aim is near vertical), as the
    tools' MakeFrustum."""
    fwd = np.asarray(target, np.float64) - np.asarray(eye, np.float64)
    fwd /= np.linalg.norm(fwd)
    if ref is None:
        ref = np.array([0.0, 0.0, 1.0]) if abs(fwd[1]) > 0.99 else np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, ref)
    right /= np.linalg.norm(right)
    return right, np.cross(right, fwd), fwd


def project(P, eye, basis, fovy=None):
    """Perspective (fovy in degrees) or orthographic (fovy None) image-plane coordinates and the depth along forward."""
    right, upv, fwd = basis
    d = np.asarray(P, np.float64) - eye
    z = d @ fwd
    if fovy is None:
        return np.stack([d @ right, d @ upv], -1), z
    s = 1.0 / np.tan(np.radians(fovy) / 2)
    return np.stack([(d @ right) * s / z, (d @ upv) * s / z], -1), z


def id_buffer(xy, z, tri_ids, extent, px=560):
    """Painter's draw of triangles far to near with colour = triangle id + 1, no antialiasing; read back as ids."""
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


def compose(tid, tri_rgb, tri_light, group_of=None, border_rgb=None, border_alpha=0.0):
    img = np.ones(tid.shape + (3,))
    m = tid >= 0
    t = tid[m]
    img[m] = np.clip(tri_rgb[t] * tri_light[t, None], 0, 1)
    if border_rgb is not None and group_of is not None:
        gid = np.where(tid >= 0, group_of[np.maximum(tid, 0)], -1)
        b = np.zeros(gid.shape, bool)
        b[:, 1:] |= gid[:, 1:] != gid[:, :-1]
        b[1:, :] |= gid[1:, :] != gid[:-1, :]
        b[:, :-1] |= gid[:, :-1] != gid[:, 1:]
        b[:-1, :] |= gid[:-1, :] != gid[1:, :]
        img[b] = img[b] * (1 - border_alpha) + rgb(border_rgb) * border_alpha
    return img


class View:
    """One camera over one mesh: renders a triangle mask into an id buffer with a fixed extent."""

    def __init__(self, v, f, eye, target, fovy=None, ref=None, extra_points=None, pad=1.06, cull=True):
        self.T = v[f].astype(np.float64)
        self.nrm = tri_normals(self.T)
        self.cen = self.T.mean(1)
        self.eye = np.asarray(eye, np.float64)
        self.basis = basis_of(self.eye, target, ref)
        self.fovy = fovy
        xy, z = project(self.T.reshape(-1, 3), self.eye, self.basis, fovy)
        self.xy, self.z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
        if fovy is None:   # orthographic: facing = normal against the view direction
            self.front = (self.nrm @ -self.basis[2]) > 0
        else:
            self.front = np.einsum("ij,ij->i", self.nrm, self.eye[None, :] - self.cen) > 0
        if not cull:
            self.front = np.ones(len(self.T), bool)
        pts = self.xy[self.front].reshape(-1, 2)
        if extra_points is not None:
            pts = np.vstack([pts, self.proj(extra_points)])
        lo, hi = pts.min(0), pts.max(0)
        c, h = (lo + hi) / 2, (hi - lo).max() / 2 * pad
        self.ext = (c[0] - h, c[0] + h, c[1] - h, c[1] + h)
        lt = -self.basis[2] + 0.55 * self.basis[1] + 0.35 * self.basis[0]
        lt /= np.linalg.norm(lt)
        self.light = 0.42 + 0.58 * np.clip(self.nrm @ lt, 0, 1)

    def proj(self, P):
        return project(np.atleast_2d(P), self.eye, self.basis, self.fovy)[0]

    def render(self, mask, px=560):
        sel = np.flatnonzero(mask & self.front)
        return id_buffer(self.xy[sel], self.z[sel], sel, self.ext, px)


# ---------------------------------------------------------------- the data of one mesh -----------------------------------
def light_cell_uv(lights, rig):
    """Continuous octahedral (u, v) in [-1, 1]^2 of light directions (idea 146's CellOf folding, before the grid)."""
    d = np.atleast_2d(lights) - np.asarray(rig)[None, :]
    inv = 1.0 / np.abs(d).sum(1)
    px, py = d[:, 0] * inv, d[:, 1] * inv
    qx = (1 - np.abs(py)) * np.where(px >= 0, 1.0, -1.0)
    qy = (1 - np.abs(px)) * np.where(py >= 0, 1.0, -1.0)
    low = d[:, 2] < 0
    return np.where(low, qx, px), np.where(low, qy, py)


def read_lights_csv(path):
    rows = np.genfromtxt(path, delimiter=",", names=True, dtype=None, encoding="utf-8")
    return np.stack([rows["x"], rows["y"], rows["z"]], 1).astype(np.float64), np.asarray(rows["shell"], np.float64)


class ShadowData:
    """Everything one figure needs about one mesh of the shadow-table run `root` (146's or 162's), for one seed."""

    def __init__(self, root, table_root, baseline_arm, mesh=MESH, seed=None, core=None):
        st = CORE if core is None else core  # numpy reader of the tool's files
        self.root, self.mesh = root, mesh
        src = __import__("json").load(open(os.path.join(root, "state.json")))["stages"]["source"]["outputs"]["meshes"][mesh]
        self.rig = np.asarray(src["rig_centre"], np.float64)
        self.R = float(src["radius"])
        self.G = int(src["groups"])
        self.obj = os.path.join(P95, "04_merge", f"{mesh}.obj")
        self.v, self.f = load_obj(self.obj)
        self.group_of_path = os.path.join(P109, "03_tree", mesh, "groups_group_of.bin")
        self.group_of = np.fromfile(self.group_of_path, np.int32).astype(np.int64)
        assert len(self.group_of) == len(self.f) and self.group_of.max() + 1 == self.G
        bx = np.fromfile(os.path.join(P109, "03_tree", mesh, "groups_boxes.bin"), np.float32).reshape(self.G, 6)
        self.lo, self.hi = bx[:, :3].astype(np.float64), bx[:, 3:].astype(np.float64)
        T = self.v[self.f]
        glo = np.full((self.G, 3), np.inf)
        ghi = np.full((self.G, 3), -np.inf)
        np.minimum.at(glo, self.group_of, T.min(1))
        np.maximum.at(ghi, self.group_of, T.max(1))
        self.box_gap = float(max(np.abs(glo - self.lo).max(), np.abs(ghi - self.hi).max()))
        assert self.box_gap < 1e-4, self.box_gap
        self.tri_per_group = np.bincount(self.group_of, minlength=self.G)
        self.held_path = os.path.join(P109, "04_poses", mesh, "heldout_lights.csv")
        self.held, self.held_shell = read_lights_csv(self.held_path)
        self.csv_path = os.path.join(root, "08_draw", mesh, "run_shadow.csv")
        self.header, rows = st.read_shadow_csv(self.csv_path)
        self.rows = rows
        V = len(self.held)
        self.V = V
        arms = sorted(set(r["arm"] for r in rows))
        self.cost = {a: {c: st.arm_series(rows, a, V, c) for c in ("gpu_ns_median", "pick_ns_median", "submit_ns_median",
                                                                    "casters", "kept_triangles", "cell", "hit")}
                     for a in arms}
        for a in arms:
            c = self.cost[a]
            c["frame"] = c["gpu_ns_median"] + c["pick_ns_median"] + c["submit_ns_median"]
        seeds = sorted(int(a.split("seed")[1]) for a in arms if a.startswith("table_seed"))
        base = baseline_arm
        ratio = {s: self.cost[f"table_seed{s}"]["frame"].sum() / self.cost[base]["frame"].sum() for s in seeds}
        self.seed_ratio = ratio
        self.seed = max(ratio, key=ratio.get) if seed is None else seed   # the gate's worst seed
        self.arm = f"table_seed{self.seed}"
        self.baseline = base
        # the groups the timed run drew, per pose
        self.keep = {a: np.fromfile(os.path.join(root, "08_draw", mesh, f"run_keep_{a}.bin"), np.uint8).reshape(V, self.G)
                     .astype(bool) for a in (self.arm, base)}
        self.keep_path = {a: os.path.join(root, "08_draw", mesh, f"run_keep_{a}.bin") for a in (self.arm, base)}
        self.vis_path = os.path.join(P109, "05_labels", mesh, "labels_heldout_visible.bin")
        self.visible = np.fromfile(self.vis_path, np.uint8).reshape(V, self.G).astype(bool)
        # the table
        self.table_path = os.path.join(table_root, "07_table", mesh, f"table_seed{self.seed}.bin")
        self.table = st.read_table(self.table_path)
        self.train_path = os.path.join(P146, "05_poses", mesh, f"train_seed{self.seed}_lights.csv")
        self.train, self.train_shell = read_lights_csv(self.train_path)
        self.train_cells_path = os.path.join(P146, "07_table", mesh, f"train_seed{self.seed}_cells.bin")
        self.train_cells = np.fromfile(self.train_cells_path, np.int32)
        cells_numpy = st.cell_of(self.held, self.table["rig"], self.table["radius"], self.table["edges"],
                                 self.table["dir_bins"])
        assert np.array_equal(cells_numpy, self.cost[self.arm]["cell"].astype(np.int32)), "cells differ from the tool's"
        # the pose: the median per-pose frame-cost ratio (table / baseline) among poses where the table hits
        r = self.cost[self.arm]["frame"] / self.cost[base]["frame"]
        hits = np.flatnonzero(self.cost[self.arm]["hit"] > 0)
        order = hits[np.argsort(r[hits], kind="stable")]
        self.pose = int(order[len(order) // 2])
        self.pose_ratio = float(r[self.pose])
        p = self.pose
        self.eye = self.held[p]
        self.cell = int(self.cost[self.arm]["cell"][p])
        n = self.table["dir_bins"]
        self.shell_bin, rem = divmod(self.cell, n * n)
        self.iv, self.iu = divmod(rem, n)
        off = self.table["offsets"]
        self.row = np.zeros(self.G, bool)
        self.row[self.table["indices"][off[self.cell]:off[self.cell + 1]]] = True
        self.cell_poses = int(self.table["poses"][self.cell])
        assert self.cell_poses == int((self.train_cells == self.cell).sum())
        self.frustum = self.keep[base][p]
        self.drawn = self.keep[self.arm][p]
        assert np.array_equal(self.drawn, self.row & self.frustum), "drawn groups are not row AND frustum"
        self.holes = int((self.visible[p] & ~self.drawn).sum())
        self.vis_n = int(self.visible[p].sum())
        self.near = float(self.header["near"])
        self.far = float(self.header["far"])
        self.fovy = float(self.header["fovy"])
        self.dist_R = float(np.linalg.norm(self.eye - self.rig) / self.R)
        # the whole table as an image (cells x groups)
        tab = np.zeros((len(self.table["poses"]), self.G), bool)
        for c in range(len(self.table["poses"])):
            tab[c, self.table["indices"][off[c]:off[c + 1]]] = True
        self.table_img = tab
        self.mean_us = {a: {k: float(self.cost[a][k].mean()) / 1000 for k in ("gpu_ns_median", "pick_ns_median",
                                                                               "submit_ns_median", "frame")}
                        for a in self.cost}

    def at(self, arm, col):
        return float(self.cost[arm][col][self.pose])


# ---------------------------------------------------------------- panels -----------------------------------------------
def strip_canvas(n, figsize=(16.0, 7.0), py0=0.258, py1=0.985, gap=0.010):
    fig = plt.figure(figsize=figsize)
    over = fig.add_axes([0, 0, 1, 1])
    over.set_xlim(0, 1)
    over.set_ylim(0, 1)
    over.axis("off")
    x0, x1 = 0.006, 0.994
    pw = (x1 - x0 - gap * (n - 1)) / n
    px = [x0 + i * (pw + gap) for i in range(n)]
    for i, x in enumerate(px):
        over.add_patch(FancyBboxPatch((x, py0), pw, py1 - py0, boxstyle="round,pad=0.0,rounding_size=0.010",
                                      fc="white", ec=LINE, lw=1.2, transform=over.transAxes))
        if i < n - 1:
            over.annotate("", xy=(x + pw + gap + 0.0035, 0.62), xytext=(x + pw - 0.004, 0.62),
                          arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))
    return fig, over, px, pw


def titles(over, px, ts, subs, y=0.952, fs=13.5):
    for x0, t, s in zip(px, ts, subs):
        over.text(x0 + 0.008, y, t, fontsize=fs, fontweight="bold", color=DARK, va="center")
        over.text(x0 + 0.008, y - 0.045, s, fontsize=10, color=SLATE, va="center")


def panel_text(over, x0, y, lines, fs=10, color=DARK):
    over.text(x0 + 0.008, y, "\n".join(lines), fontsize=fs, color=color, va="top", linespacing=1.32)


def draw_frustum_lines(ax, view, eye, target, fovy, length, color=ORANGE):
    b = basis_of(eye, target)
    t = np.tan(np.radians(fovy) / 2)
    corners = [eye + length * (b[2] + sx * t * b[0] + sy * t * b[1]) for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1))]
    e2 = view.proj(eye)[0]
    c2 = view.proj(np.array(corners))
    for c in c2:
        ax.plot([e2[0], c[0]], [e2[1], c[1]], color=color, lw=1.3, zorder=5)
    ax.plot(np.r_[c2[:, 0], c2[0, 0]], np.r_[c2[:, 1], c2[0, 1]], color=color, lw=1.3, zorder=5)
    ax.plot([e2[0]], [e2[1]], marker="o", ms=11, mfc="#FDE047", mec=DARK, mew=1.2, zorder=6)
    return e2


def frustum_corner_points(eye, target, fovy, length):
    b = basis_of(eye, target)
    t = np.tan(np.radians(fovy) / 2)
    return np.array([eye] + [eye + length * (b[2] + sx * t * b[0] + sy * t * b[1])
                             for sx, sy in ((1, 1), (1, -1), (-1, -1), (-1, 1))])


def side_eye(d, angle_deg=100.0, rise=0.75, dist_R=4.0):
    """An observer beside the light: the light's direction turned about y, raised, at dist_R mesh radii."""
    L = (d.eye - d.rig) / np.linalg.norm(d.eye - d.rig)
    a = np.radians(angle_deg)
    Ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    o = Ry @ L + np.array([0, rise, 0])
    o /= np.linalg.norm(o)
    return d.rig + dist_R * d.R * o


def panel_observer(fig, over, rect, d, view, group_rgb, label_light=True):
    tid = view.render(np.ones(len(d.f), bool), px=620)
    img = compose(tid, group_rgb[d.group_of], view.light, d.group_of, DARK, 0.45)
    ax = fig.add_axes(rect)
    ax.imshow(img, extent=view.ext, interpolation="lanczos")
    length = np.linalg.norm(d.rig - d.eye) + 0.6 * d.R
    e2 = draw_frustum_lines(ax, view, d.eye, d.rig, d.fovy, length)
    if label_light:
        ax.text(e2[0], e2[1] + 0.035 * (view.ext[3] - view.ext[2]), "light", ha="center", va="bottom", fontsize=10,
                fontweight="bold", color=DARK, zorder=7)
    ax.set_xlim(view.ext[0], view.ext[1])
    ax.set_ylim(view.ext[2], view.ext[3])
    ax.axis("off")
    return ax


def panel_cell(fig, rect, d):
    ax = fig.add_axes(rect)
    n = d.table["dir_bins"]
    ax.set_xlim(-1.08, 1.08)
    ax.set_ylim(-1.42, 1.04)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.add_patch(Rectangle((-1, -1), 2, 2, fc="#F8FAFC", ec=SLATE, lw=1.0))
    ax.add_patch(Polygon([(0, 1), (1, 0), (0, -1), (-1, 0)], closed=True, fc="#EEF2F7", ec=GREY, lw=1.0, ls="--"))
    for k in range(1, n):
        x = -1 + 2 * k / n
        ax.plot([x, x], [-1, 1], color=GREY, lw=0.4)
        ax.plot([-1, 1], [x, x], color=GREY, lw=0.4)
    edges = d.table["edges"]
    tr_in = (d.train_shell / 1.0 >= edges[d.shell_bin]) & (d.train_shell < edges[d.shell_bin + 1])
    u, v = light_cell_uv(d.train[tr_in], d.table["rig"])
    ax.plot(u, v, ".", color=GREY, ms=0.9, alpha=0.45, zorder=3)
    ho_in = (d.held_shell >= edges[d.shell_bin]) & (d.held_shell < edges[d.shell_bin + 1])
    u2, v2 = light_cell_uv(d.held[ho_in], d.table["rig"])
    ax.plot(u2, v2, "o", color=BLUE, ms=3.2, zorder=4)
    x0, y0 = -1 + 2 * d.iu / n, -1 + 2 * d.iv / n
    ax.add_patch(Rectangle((x0, y0), 2 / n, 2 / n, fc=ORANGE, ec=RUST, lw=1.4, alpha=0.85, zorder=5))
    u3, v3 = light_cell_uv(d.eye, d.table["rig"])
    ax.plot(u3, v3, "o", ms=9, mfc="#FDE047", mec=DARK, mew=1.2, zorder=6)
    ax.text(0, -1.05, "dashed diamond: light above (z > 0);\ncorners: below, folded in", ha="center", va="top", fontsize=9, color=SLATE)
    return ax


def panel_row(fig, over, rect_table, rect_row, d, cols=48):
    a3t = fig.add_axes(rect_table)
    ti = np.where(d.table_img[:, :, None], rgb("#86EFAC"), rgb("#E5E7EB"))
    a3t.imshow(ti, aspect="auto", interpolation="antialiased", extent=(0, d.G, ti.shape[0], 0))
    a3t.add_patch(Rectangle((0, d.cell - 3), d.G, 7, fill=False, ec=ORANGE, lw=1.8))
    a3t.set_xticks([])
    a3t.set_yticks([d.cell])
    a3t.set_yticklabels([f"cell {d.cell}"], fontsize=9, color=RUST)
    a3t.tick_params(length=2, pad=1)
    for sp in a3t.spines.values():
        sp.set_color(GREY)
    a3t.set_title(f"whole table: {ti.shape[0]} cells x {d.G} groups", fontsize=9.5, color=SLATE, pad=2)
    a3 = fig.add_axes(rect_row)
    rows_ = int(np.ceil(d.G / cols))
    a3.set_xlim(0, cols)
    a3.set_ylim(rows_, 0)
    a3.set_aspect("equal")
    a3.axis("off")
    cells, fcs = [], []
    for g in range(d.G):
        r_, c_ = divmod(g, cols)
        cells.append([(c_ + 0.08, r_ + 0.08), (c_ + 0.92, r_ + 0.08), (c_ + 0.92, r_ + 0.92), (c_ + 0.08, r_ + 0.92)])
        if d.drawn[g]:
            fcs.append(GREEN)
        elif d.row[g]:
            fcs.append("#A7D8B5")
        elif d.frustum[g]:
            fcs.append(PEACH_G)
        else:
            fcs.append("#E5E7EB")
    a3.add_collection(PolyCollection(cells, facecolors=fcs, edgecolors="none"))
    a3.add_patch(Rectangle((0, 0), cols, rows_, fill=False, ec=ORANGE, lw=1.4))
    a3.set_title(f"cell {d.cell}'s row, one square per group", fontsize=9.5, color=SLATE, pad=2)
    return a3t, a3


def panel_draw(fig, over, rect_l, rect_r, d, side_view):
    lv = View(d.v, d.f, d.eye, d.rig, fovy=d.fovy)
    # the shadow map's square: the light's frustum is square (fovy 30, aspect 1)
    lv.ext = (-1.0, 1.0, -1.0, 1.0)
    drawn_tri = d.drawn[d.group_of]
    tid = lv.render(drawn_tri, px=560)
    img = compose(tid, np.tile(rgb(KEPT), (len(d.f), 1)), lv.light, d.group_of, GREEN, 0.35)
    a = fig.add_axes(rect_l)
    a.imshow(img, interpolation="lanczos")
    a.axis("off")
    a.add_patch(Rectangle((0, 0), img.shape[1] - 1, img.shape[0] - 1, fill=False, ec=SLATE, lw=0.8))
    a.set_title("light's view (shadow map)", fontsize=9.5, color=SLATE, pad=2)
    cls = np.where(d.drawn, 0, np.where(d.frustum, 1, 2))
    col = np.array([rgb(KEPT), rgb(PEACH_G), rgb(GHOST)])[cls][d.group_of]
    lit = np.where(d.drawn[d.group_of], side_view.light, 1.0)
    tid2 = side_view.render(np.ones(len(d.f), bool), px=560)
    img2 = compose(tid2, col, lit, d.group_of, GREY, 0.6)
    b = fig.add_axes(rect_r)
    b.imshow(img2, extent=side_view.ext, interpolation="lanczos")
    e2 = side_view.proj(d.eye)[0]
    b.plot([e2[0]], [e2[1]], marker="o", ms=9, mfc="#FDE047", mec=DARK, mew=1.1)
    b.set_xlim(side_view.ext[0], side_view.ext[1])
    b.set_ylim(side_view.ext[2], side_view.ext[3])
    b.axis("off")
    b.set_title("seen from the side", fontsize=9.5, color=SLATE, pad=2)
    return a, b


def add_legend(over, handles, labels, x, y, ncol=1, fs=9):
    lg = over.legend(handles, labels, loc="upper left", bbox_to_anchor=(x, y), fontsize=fs, frameon=False, ncol=ncol,
                     handlelength=1.2, columnspacing=0.8, labelspacing=0.25)
    over.add_artist(lg)
    return lg


def source_block(over, y, text, width=262, fs=7.0):
    over.text(0.006, y, "\n".join(textwrap.wrap(text, width)), fontsize=fs, color=SLATE, va="top", linespacing=1.3)


# ---------------------------------------------------------------- the 146 figure -----------------------------------------
def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w146_steps.png"))
    d = ShadowData(P146, P146, "frustum")
    p = d.pose
    print(f"seed {d.seed} (worst, ratios {d.seed_ratio}); pose {p} ratio {d.pose_ratio:.3f}; cell {d.cell} "
          f"(shell bin {d.shell_bin}, iu {d.iu}, iv {d.iv}); row {int(d.row.sum())}, frustum {int(d.frustum.sum())}, "
          f"drawn {int(d.drawn.sum())}, holes {d.holes} of {d.vis_n}; box gap {d.box_gap:.1e}")
    fr, tb = d.baseline, d.arm
    n_row, n_fr, n_dr = int(d.row.sum()), int(d.frustum.sum()), int(d.drawn.sum())
    row_out = int((d.row & ~d.frustum).sum())
    fr_only = int((d.frustum & ~d.row).sum())
    tri_dr, tri_fr = int(d.at(tb, "kept_triangles")), int(d.at(fr, "kept_triangles"))
    assert tri_dr == int(d.tri_per_group[d.drawn].sum()) and n_dr == int(d.at(tb, "casters"))
    assert n_fr == int(d.at(fr, "casters"))

    fig, over, PX, PW = strip_canvas(4)
    titles(over, PX, ["1  Plain check: every box vs the light", "2  The light's position picks a cell",
                      "3  The cell's row AND the frustum", "4  Shadow pass draws only those"],
           [f"real mesh {d.mesh} (T100k tier), held-out light pose {p}",
            f"{len(d.table['edges']) - 1} distance bins x 16 x 16 direction cells = {len(d.table['poses'])} cells",
            f"stored table, seed {d.seed}: {len(d.table['poses'])} rows x {d.G} groups",
            "one depth-only multi-draw of the kept ranges"], fs=13.2)
    top, h_img = 0.52, 0.345
    # panel 1
    obs_eye = side_eye(d)
    pts = frustum_corner_points(d.eye, d.rig, d.fovy, np.linalg.norm(d.rig - d.eye) + 0.6 * d.R)
    view = View(d.v, d.f, obs_eye, d.rig, fovy=35, extra_points=pts, pad=1.04)
    grp = np.where(d.frustum[:, None], rgb(PEACH_G), rgb(GHOST))
    panel_observer(fig, over, [PX[0] + 0.010, top, PW - 0.020, h_img], d, view, grp)
    panel_text(over, PX[0], 0.490, [f"All {d.G} group boxes are tested against",
                                    f"the light's frustum every frame: {n_fr} pass",
                                    f"({tri_fr:,} of {len(d.f):,} triangles).",
                                    f"Decision {d.at(fr, 'pick_ns_median') / 1000:.1f} us on the CPU, a plain loop;",
                                    "most kept groups never reach the shadow map."])
    h1 = [Rectangle((0, 0), 1, 1, fc=PEACH_G, ec=DARK, lw=0.6), Rectangle((0, 0), 1, 1, fc=GHOST, ec=DARK, lw=0.6),
          Line2D([], [], color=ORANGE, lw=1.4),
          Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=8)]
    add_legend(over, h1, ["box meets the frustum: drawn", "outside the frustum: skipped", "light frustum (30 degrees)",
                     "the light"], PX[0] + 0.004, LEG_Y, ncol=1)
    # panel 2
    panel_cell(fig, [PX[1] + 0.035, top, PW - 0.070, h_img], d)
    lo_e, hi_e = d.table["edges"][d.shell_bin], d.table["edges"][d.shell_bin + 1]
    panel_text(over, PX[1], 0.490, [f"Distance {d.dist_R:.2f} R -> bin {d.shell_bin} ({lo_e:.1f} to {hi_e:.1f} R).",
                                    f"Direction folded onto a square: cell",
                                    f"(column {d.iu}, row {d.iv}) -> table cell {d.cell}.",
                                    f"{d.cell_poses} of the 8192 training light poses fell",
                                    "in this cell; no network, one array index."])
    h2 = [Rectangle((0, 0), 1, 1, fc=ORANGE, ec=RUST), Line2D([], [], marker=".", ls="", color=SLATE, ms=5),
          Line2D([], [], marker="o", ls="", color=BLUE, ms=5),
          Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=8)]
    add_legend(over, h2, ["the light's cell", "training light poses", "held-out poses", "this held-out light"], PX[1] + 0.004, LEG_Y, ncol=2)
    # panel 3
    panel_row(fig, over, [PX[2] + 0.040, 0.775, PW - 0.052, 0.085], [PX[2] + 0.012, 0.515, PW - 0.024, 0.215], d)
    over.annotate("", xy=(PX[2] + 0.030, 0.732), xytext=(PX[2] + 0.030, 0.775 + 0.085 * (1 - d.cell / len(d.table["poses"]))),
                  arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=1.3, mutation_scale=10))
    panel_text(over, PX[2], 0.490, [f"The row lists {n_row} groups: those that owned a",
                                    f"shadow texel from one of the cell's {d.cell_poses} poses.",
                                    f"Their boxes are tested against the frustum:",
                                    f"{row_out} fail it, {n_dr} are kept ({100 * n_dr / d.G:.0f} % of {d.G}).",
                                    f"{fr_only} groups the plain check keeps are dropped."])
    h3 = [Rectangle((0, 0), 1, 1, fc=GREEN), Rectangle((0, 0), 1, 1, fc="#A7D8B5"),
          Rectangle((0, 0), 1, 1, fc=PEACH_G), Rectangle((0, 0), 1, 1, fc="#E5E7EB")]
    add_legend(over, h3, [f"in the row and the frustum: drawn ({n_dr})", f"in the row, outside the frustum ({row_out})",
                     f"frustum only: dropped by the table ({fr_only})", f"neither ({d.G - n_row - fr_only})"], PX[2] + 0.004, LEG_Y, ncol=1)
    # panel 4
    half = (PW - 0.030) / 2
    panel_draw(fig, over, [PX[3] + 0.008, 0.585, half + 0.004, 0.270], [PX[3] + 0.016 + half, 0.585, half + 0.004, 0.270],
               d, View(d.v, d.f, obs_eye, d.rig, fovy=35, pad=1.04))
    over.text(PX[3] + PW / 2, 0.543, f"{n_dr} of {d.G} groups drawn\n{tri_dr:,} triangles ({100 * tri_dr / len(d.f):.0f} % of the mesh)",
              ha="center", va="center", fontsize=11, fontweight="bold", color=RUST)
    panel_text(over, PX[3], 0.497, [f"The plain check draws {tri_fr:,}. Light-visible",
                                    f"groups dropped (holes) here: {d.holes} of {d.vis_n}.",
                                    f"This pose: {d.at(tb, 'frame') / 1000:.1f} us per frame against",
                                    f"{d.at(fr, 'frame') / 1000:.1f} us (GPU {d.at(tb, 'gpu_ns_median') / 1000:.1f} vs "
                                    f"{d.at(fr, 'gpu_ns_median') / 1000:.1f},",
                                    f"decision {d.at(tb, 'pick_ns_median') / 1000:.1f} vs "
                                    f"{d.at(fr, 'pick_ns_median') / 1000:.1f} us)."])
    h4 = [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc=PEACH_G, ec=GREY),
          Rectangle((0, 0), 1, 1, fc=GHOST, ec=GREY), Line2D([], [], marker="o", ls="", mfc="#FDE047", mec=DARK, ms=8)]
    add_legend(over, h4, ["drawn into the shadow map", "dropped: in the frustum, not in the row",
                     "outside the frustum (ghost)", "the light"], PX[3] + 0.004, LEG_Y, ncol=1)
    m_fr, m_tb = d.mean_us[fr], d.mean_us[tb]
    over.text(0.006, 0.246, "\n".join(textwrap.wrap(
        f"Per frame on {d.mesh} (mean of {d.V} held-out light poses): checking every part {m_fr['gpu_ns_median']:.2f} GPU + "
        f"{m_fr['pick_ns_median']:.2f} decision + {m_fr['submit_ns_median']:.2f} hand-off = {m_fr['frame']:.2f} us; the "
        f"table {m_tb['gpu_ns_median']:.2f} + {m_tb['pick_ns_median']:.2f} + {m_tb['submit_ns_median']:.2f} = "
        f"{m_tb['frame']:.2f} us. Recorded (full run 2026-11-18, 9 meshes, worst of 3 seeds): 49 to 55 % faster than "
        f"checking every part (48.7 / 50.7 / 54.7 % at T100k / T250k / T500k). That check was a plain, untuned loop; "
        f"against the tuned check the table is 33 to 46 % faster (winner 162).", 190)),
        fontsize=10, color=DARK, va="top", linespacing=1.3)
    source_block(over, 0.165, (
        f"Source (paths under playground/_output/): mesh {relo(d.obj)}; groups and boxes {relo(d.group_of_path)} and "
        f"groups_boxes.bin (boxes checked against the mesh, gap {d.box_gap:.0e}); light pose {p} of {relo(d.held_path)}; "
        f"training poses {relo(d.train_path)} and {relo(d.train_cells_path)}; table {relo(d.table_path)} (read with idea "
        f"146's read_table; cell checked against its cell_of); drawn groups {relo(d.keep_path[tb])} and "
        f"run_keep_frustum.bin (checked: drawn = row AND frustum); times {relo(d.csv_path)}; holes {relo(d.vis_path)}; record winning_ideas/146_shadow_caster_table_frustum/"
        f"GRADUATION.md and full/10_summary/gate_summary.md. Mesh {d.mesh} is the T100k tier's median mesh; seed {d.seed} "
        f"is its worst seed (the gate's); pose {p} is the median per-pose cost ratio (table / plain check) among the "
        f"{d.V} held-out poses. Meshes drawn in matplotlib (front faces, painter's order, every triangle). The octahedral "
        f"square in panel 2 is the table's real grid; the side views and the frustum length are for display only."))
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
