"""Steps figure for winner 183 (curved occlusion field on large statues): one row of 4 panels, one state of the method
each, on the real Armadillo statue, the real trained field (seed 1337) and the real labels of one held-out view.

  (1) the real statue from one held-out camera, every unit (64 triangles) drawn: the whole-mesh draw;
  (2) the camera among the field's 1792 anchor views: its 3 nearest anchors and their blend shares, the 2-degree zone;
  (3) the field's score of every unit for this camera (seen from the side) and the cut at the stored threshold tau;
  (4) the frame: only the units at or above tau drawn, and the skipped units as faint ghosts seen from the side.

Data (read, never written):
  mesh      external/3d/stanford/converted/armadillo.obj.txt (idea 183's converted Stanford Armadillo, 345,944 triangles)
  units     the engine's TriangleClusterSet rule (src/spatial/TriangleClusterSet.cpp: Morton order of the triangle
            centroids, cut every 64) re-done here in numpy and checked unit by unit against the tool's
            playground/_output/183_curved_occlusion_statues/full/04_labels/armadillo/held_units.bin (centroids)
  views     winning_ideas/_output/183_curved_occlusion_statues/full/03_tool/views/armadillo_held.csv (108 held-out views)
  labels    playground/_output/183_curved_occlusion_statues/full/04_labels/armadillo/held_pixels.bin (pixels per unit)
  field     winning_ideas/_output/183_curved_occlusion_statues/full/06_train/armadillo/seed1337/atlas.x179f.bin, scored
            with idea 179's own numpy formulas (playground/179_curved_occlusion_large_meshes/scripts/field_core.py)
  timing    winning_ideas/_output/183_curved_occlusion_statues/full/timing/armadillo_seed1337_samples.csv (this view)
  record    winning_ideas/183_curved_occlusion_statues/GRADUATION.md and full/gate_summary.md

The helpers are reused (imported, not copied) by w190_steps.py, w222_steps.py and w223_steps.py.
Writes doc/repport/figures/winners/w183_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import importlib.util
import json
import os
import sys
import textwrap
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.patches import Rectangle, Circle, FancyBboxPatch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(REPO, "doc", "papers", "common"))
from paperstyle import ORANGE, RUST, SLATE, GREY, DARK, GREEN, LINE  # noqa: E402

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})
FS_TITLE, FS_SUB, FS_TEXT, FS_LEG, FS_SRC, FS_SMALL = 13.5, 10, 10, 9, 7, 9
KEPT, KEPT_EDGE, GHOST = "#4ADE80", GREEN, "#E5E7EB"
SCORE_CMAP = LinearSegmentedColormap.from_list("score", ["#475569", "#CBD5E1", "#F8FAFC", "#86EFAC", "#15803D"])


def rel(p):
    return os.path.relpath(p, REPO).replace("\\", "/")


def load_by_path(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


FC = load_by_path("x179_field_core_fig", os.path.join(REPO, "playground", "179_curved_occlusion_large_meshes", "scripts",
                                                       "field_core.py"))


# ---------------------------------------------------------------- mesh, units ------------------------------------------
def load_obj(path):
    vs, fs = [], []
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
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


def _spread(x):
    x = x.astype(np.uint64) & 0x3FF
    x = (x | (x << 16)) & 0x030000FF
    x = (x | (x << 8)) & 0x0300F00F
    x = (x | (x << 4)) & 0x030C30C3
    x = (x | (x << 2)) & 0x09249249
    return x


def cluster_units(v, f, per=64):
    """The engine's TriangleClusterSet: Morton code of the float32 triangle centroid, stable sort, runs of 64."""
    T = v[f]
    cent = ((T[:, 0] + T[:, 1] + T[:, 2]) / np.float32(3)).astype(np.float32)
    lo, hi = cent.min(0), cent.max(0)
    q = np.clip((cent - lo) / (hi - lo) * np.float32(1023), 0, 1023).astype(np.uint32)
    code = (_spread(q[:, 0]) << 2) | (_spread(q[:, 1]) << 1) | _spread(q[:, 2])
    perm = np.lexsort((np.arange(len(f)), code))
    unit_of = np.empty(len(f), np.int64)
    unit_of[perm] = np.arange(len(f)) // per
    return unit_of, cent


def check_units(unit_of, cent, units):
    U = len(units)
    assert int(unit_of.max()) + 1 == U, (int(unit_of.max()) + 1, U)
    uc = np.stack([np.bincount(unit_of, cent[:, k].astype(np.float64), U) for k in range(3)], 1) \
        / np.bincount(unit_of, minlength=U)[:, None]
    err = float(np.abs(uc - units["centroid"]).max())
    assert err < 1e-3, err
    assert np.array_equal(np.bincount(unit_of, minlength=U), units["tri_count"].astype(int))
    return err


# ---------------------------------------------------------------- camera and drawing -----------------------------------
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


def id_buffer(xy, z, tri_ids, extent, px):
    """Painter's draw (far to near) with colour = triangle id + 1, no antialiasing; read back as ids (-1 background)."""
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


class Scene:
    """A mesh with per-triangle normals and centroids, drawn from any camera into a triangle-id buffer."""

    def __init__(self, v, f, fovy):
        self.T = v[f].astype(np.float64)
        cr = np.cross(self.T[:, 1] - self.T[:, 0], self.T[:, 2] - self.T[:, 0])
        ln = np.linalg.norm(cr, axis=1)
        self.nrm = np.where(ln[:, None] > 0, cr / np.where(ln > 0, ln, 1)[:, None], [0, 0, 1])
        self.cen = self.T.mean(1)
        self.fovy = fovy

    def front(self, eye):
        return np.einsum("ij,ij->i", self.nrm, eye[None, :] - self.cen) > 0

    def render(self, eye, basis, mask, px=620, extent=None):
        xy, z = project(self.T.reshape(-1, 3), eye, basis, self.fovy)
        xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
        fr = self.front(eye)
        if extent is None:
            allv = xy[fr].reshape(-1, 2)
            lo, hi = allv.min(0), allv.max(0)
            c, h = (lo + hi) / 2, (hi - lo).max() / 2 * 1.04
            extent = (c[0] - h, c[0] + h, c[1] - h, c[1] + h)
        sel = np.flatnonzero(mask & fr)
        return id_buffer(xy[sel], z[sel], sel, extent, px), extent

    def light(self, basis):
        L = -basis[2] + 0.55 * basis[1] + 0.35 * basis[0]
        L /= np.linalg.norm(L)
        return 0.40 + 0.60 * np.clip(self.nrm @ L, 0, 1)


def compose(tid, tri_rgb, tri_light, unit_of=None, border_rgb=None, border_alpha=0.0):
    img = np.ones(tid.shape + (3,))
    m = tid >= 0
    t = tid[m]
    img[m] = np.clip(tri_rgb[t] * tri_light[t, None], 0, 1)
    if border_rgb is not None and unit_of is not None:
        gid = np.where(tid >= 0, unit_of[np.maximum(tid, 0)], -1)
        b = np.zeros(gid.shape, bool)
        b[:, 1:] |= gid[:, 1:] != gid[:, :-1]
        b[1:, :] |= gid[1:, :] != gid[:-1, :]
        c = np.asarray(matplotlib.colors.to_rgb(border_rgb))
        img[b] = img[b] * (1 - border_alpha) + c * border_alpha
    return img


def rgb(c):
    return np.asarray(matplotlib.colors.to_rgb(c))


def turned_eye(eye, target, up, deg):
    """The same distance, turned about the up axis around the target (the 'from the side' camera)."""
    a = np.radians(deg)
    u = up / np.linalg.norm(up)
    off = eye - target
    rot = off * np.cos(a) + np.cross(u, off) * np.sin(a) + u * (u @ off) * (1 - np.cos(a))
    return target + rot


# ---------------------------------------------------------------- the field on one statue ------------------------------
class StatueField:
    """One statue's run data: mesh, units, held-out views, labels, trained atlas, scores of every held-out view."""

    def __init__(self, out_dir, labels_dir, mesh, seed, mesh_file):
        self.out_dir, self.labels_dir, self.mesh, self.seed = Path(out_dir), Path(labels_dir), mesh, seed
        self.mesh_file = Path(mesh_file)
        info_txt = (self.out_dir / "03_tool" / "info" / f"{mesh}.log").read_text(encoding="utf-8")
        self.info = json.loads(info_txt[info_txt.index("{"):])
        self.views_csv = self.out_dir / "03_tool" / "views" / f"{mesh}_held.csv"
        self.eyes = FC.read_views_csv(self.views_csv)
        with open(self.views_csv, newline="") as fh:
            rows = list(csv.DictReader(fh))
        self.targets = np.array([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows])
        self.ups = np.array([[float(r["ux"]), float(r["uy"]), float(r["uz"])] for r in rows])
        self.fovy = float(rows[0]["fovy"])
        self.held = FC.read_labels(self.labels_dir / mesh / "held", self.eyes)
        self.units = self.held.units
        self.model_path = self.out_dir / "06_train" / mesh / f"seed{seed}" / "atlas.x179f.bin"
        self.model = FC.read_field(self.model_path)
        self.xn = FC.normalized_points(self.units["centroid"], self.info["rig"], self.info["unit"])
        ca, sa = FC.unit_table(self.xn, self.model.rff)
        self.F = self.model.scores_for(self.eyes, self.xn, ca, sa)
        self.tau = float(self.model.tau)
        self.tri = self.units["tri_count"].astype(np.float64)
        self.skip = self.F < self.tau
        self.share = (self.skip * self.tri).sum(1) / self.tri.sum()
        px = self.held.pixels.astype(np.float64)
        self.wrong = (px * self.skip).sum(1) / px.sum(1)
        self.seen = self.held.pixels > 0

    def median_view(self):
        o = np.argsort(self.share, kind="stable")
        return int(o[len(o) // 2])

    def blend(self, i):
        omega, rho = FC.view_terms(self.eyes[i:i + 1], self.info["rig"], self.info["unit"])
        ao, ar = self.model.anchor_terms()
        idx, lam = FC.blend_weights(ao, ar, omega[0], float(rho[0]), self.model.rho_weight)
        ang = np.degrees(np.arccos(np.clip(ao[idx] @ omega[0], -1, 1)))
        return omega[0], float(rho[0]), ao, ar, idx, lam, ang

    def load_mesh(self):
        v, f = load_obj(self.mesh_file)
        unit_of, cent = cluster_units(v, f)
        err = check_units(unit_of, cent, self.units)
        return v, f, unit_of, err


def view_times(samples_csv, view, arms=("whole", "field")):
    """Median frame time (microseconds) over the timed rounds of one view, per arm."""
    out = {a: [] for a in arms}
    with open(samples_csv, newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    for r in csv.DictReader(lines):
        if int(r["view"]) == view and r["arm"] in out:
            out[r["arm"]].append(float(r["frame_ns"]) / 1000.0)
    return {a: float(np.median(x)) for a, x in out.items()}


def view_stats(stats_csv, view, arm):
    with open(stats_csv, newline="") as fh:
        for r in csv.DictReader(fh):
            if int(r["view"]) == view and r["arm"] == arm:
                return r
    return None


# ---------------------------------------------------------------- the strip ---------------------------------------------
class Strip:
    """The 16 x 7 inch canvas: n rounded panels in one row joined by orange arrows, titles and subtitles."""

    def __init__(self, n, titles, subs, y0=0.225, y1=0.985, gap=0.016):
        self.fig = plt.figure(figsize=(16.0, 7.0))
        self.over = self.fig.add_axes([0, 0, 1, 1])
        self.over.set_xlim(0, 1)
        self.over.set_ylim(0, 1)
        self.over.axis("off")
        self.PW = (1 - 0.012 - gap * (n - 1)) / n
        self.PX = [0.006 + i * (self.PW + gap) for i in range(n)]
        self.y0, self.y1 = y0, y1
        for i, x0 in enumerate(self.PX):
            self.over.add_patch(FancyBboxPatch((x0, y0), self.PW, y1 - y0, boxstyle="round,pad=0.0,rounding_size=0.010",
                                               fc="white", ec=LINE, lw=1.3, transform=self.over.transAxes))
            if i < n - 1:
                self.over.annotate("", xy=(x0 + self.PW + gap - 0.001, 0.62), xytext=(x0 + self.PW - 0.001, 0.62),
                                   arrowprops=dict(arrowstyle="-|>", color=ORANGE, lw=2.0, mutation_scale=16))
            self.over.text(x0 + 0.008, y1 - 0.035, titles[i], fontsize=FS_TITLE, fontweight="bold", color=DARK,
                           va="center")
            self.over.text(x0 + 0.008, y1 - 0.075, subs[i], fontsize=FS_SUB, color=SLATE, va="center")

    def axes(self, i, x, y, w, h):
        """An axes inside panel i; x, w are fractions of the panel width, y, h figure fractions."""
        return self.fig.add_axes([self.PX[i] + x * self.PW, y, w * self.PW, h])

    def text(self, i, y, lines, fs=FS_TEXT, color=DARK, **kw):
        self.over.text(self.PX[i] + 0.008, y, "\n".join(lines), fontsize=fs, color=color, va="top", linespacing=1.32,
                       **kw)

    def legend(self, i, handles, labels, y, ncol=1, **kw):
        lg = self.over.legend(handles, labels, loc="upper left", bbox_to_anchor=(self.PX[i] + 0.004, y),
                              fontsize=FS_LEG, frameon=False, ncol=ncol, handlelength=1.3, columnspacing=0.9,
                              borderaxespad=0.0, labelspacing=0.35, **kw)
        self.over.add_artist(lg)
        return lg

    def footer(self, result, source, wrap_result=185, wrap_source=290):
        n = len(textwrap.wrap(result, wrap_result))
        self.over.text(0.006, self.y0 - 0.012, "\n".join(textwrap.wrap(result, wrap_result)), fontsize=10.5, color=DARK, va="top",
                       linespacing=1.3)
        self.over.text(0.006, 0.112, "\n".join(textwrap.wrap(source, wrap_source)), fontsize=FS_SRC, color=SLATE,
                       va="top", linespacing=1.3)

    def save(self, out):
        self.fig.savefig(out, dpi=220, facecolor="white")
        plt.close(self.fig)
        print("wrote", out)


def sphere_panel(ax_full, ax_zoom, ao, ar, omega, rho, idx, lam, ang, zone_deg, train_label="anchor views"):
    """Left: the anchors' directions on the view sphere (front half), the camera, a box for the close-up.
    Right: a close-up (gnomonic, +-9 degrees) with the 3 nearest anchors, their shares and the zone circle."""
    up = np.array([0.0, 1.0, 0.0])
    V = omega * 0.80 + np.cross(omega, up) * 0.45 + up * 0.30
    V /= np.linalg.norm(V)
    sr = np.cross(up, V)
    sr /= np.linalg.norm(sr)
    su = np.cross(V, sr)
    ax_full.set_xlim(-1.08, 1.08)
    ax_full.set_ylim(-1.08, 1.08)
    ax_full.set_aspect("equal")
    ax_full.axis("off")
    ax_full.add_patch(Circle((0, 0), 1.0, fc="#F8FAFC", ec=SLATE, lw=1.0))
    same = np.abs(ar - rho) < 0.05
    for msk, col, ms in ((~same, GREY, 1.4), (same, SLATE, 2.2)):
        d = ao[msk]
        z = d @ V
        m = z > 0
        ax_full.plot(d[m] @ sr, d[m] @ su, ".", color=col, ms=ms, alpha=0.85)
    cx, cy = omega @ sr, omega @ su
    ax_full.plot([cx], [cy], "o", ms=7, mfc=DARK, mec="white", mew=1.0, zorder=5)
    half = np.sin(np.radians(9.0))
    ax_full.add_patch(Rectangle((cx - half, cy - half), 2 * half, 2 * half, fill=False, ec=ORANGE, lw=1.3, zorder=6))
    # close-up: gnomonic projection around the camera direction
    e1 = np.cross(omega, up)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(e1, omega)
    lim = np.tan(np.radians(9.0))
    ax_zoom.set_xlim(-lim, lim)
    ax_zoom.set_ylim(-lim, lim)
    ax_zoom.set_aspect("equal")
    ax_zoom.set_xticks([])
    ax_zoom.set_yticks([])
    for s in ax_zoom.spines.values():
        s.set_color(ORANGE)
        s.set_linewidth(1.3)
    ax_zoom.set_facecolor("#F8FAFC")

    def gn(d):
        d = np.atleast_2d(d)
        z = d @ omega
        return (d @ e1) / z, (d @ e2) / z

    near = (ao @ omega) > np.cos(np.radians(14))
    for msk, col, ms in ((near & ~same, GREY, 4), (near & same, SLATE, 6)):
        x, y = gn(ao[msk])
        ax_zoom.plot(x, y, ".", color=col, ms=ms)
    zr = np.tan(np.radians(zone_deg))
    ax_zoom.add_patch(Circle((0, 0), zr, fill=True, fc="#FDE2C8", ec=ORANGE, lw=1.2, ls=(0, (3, 2)), alpha=0.9))
    for k, (j, l_, a_) in enumerate(zip(idx, lam, ang)):
        x, y = gn(ao[j])
        ax_zoom.plot([0, x[0]], [0, y[0]], color=ORANGE, lw=1.4, zorder=3)
        ax_zoom.plot(x, y, "o", ms=8, mfc=ORANGE, mec=RUST, zorder=4)
        dx = 0.022 if x[0] >= 0 else -0.022
        ax_zoom.text(x[0] + dx, y[0] + 0.012, f"{100 * l_:.0f} %", fontsize=FS_SMALL, color=RUST, fontweight="bold",
                     ha="left" if dx > 0 else "right", va="bottom", zorder=6,
                     bbox=dict(fc="white", ec="none", pad=0.4, alpha=0.8))
    ax_zoom.plot([0], [0], "o", ms=8, mfc=DARK, mec="white", mew=1.2, zorder=5)
    return lim


def main():
    W183 = os.path.join(REPO, "winning_ideas", "_output", "183_curved_occlusion_statues", "full")
    LAB = os.path.join(REPO, "playground", "_output", "183_curved_occlusion_statues", "full", "04_labels")
    MESH, SEED = "armadillo", 1337
    mesh_file = os.path.join(REPO, "external", "3d", "stanford", "converted", "armadillo.obj.txt")
    out = os.path.normpath(os.path.join(HERE, "..", "w183_steps.png"))
    S = StatueField(W183, LAB, MESH, SEED, mesh_file)
    i = S.median_view()
    print(f"held views {len(S.eyes)}; field skip median {100 * np.median(S.share):.1f} % (record 31.5 %); "
          f"view {i}: {100 * S.share[i]:.1f} %, wrong {100 * S.wrong[i]:.3f} %")
    v, f, unit_of, err = S.load_mesh()
    print(f"units re-built: {len(S.units)}, centroid gap {err:.1e}")
    U, ntri = len(S.units), len(f)
    eye, target, up = S.eyes[i], S.targets[i], S.ups[i]
    omega, rho, ao, ar, idx, lam, ang = S.blend(i)
    dist_x = float(np.exp(rho))
    fview = S.F[i]
    skip = S.skip[i]
    keep = ~skip
    seen = S.seen[i]
    holes_units = int((seen & skip).sum())
    tri_kept = int(S.tri[keep].sum())
    t = view_times(os.path.join(W183, "timing", f"{MESH}_seed{SEED}_samples.csv"), i)
    st = view_stats(os.path.join(W183, "timing", f"{MESH}_seed{SEED}_stats.csv"), i, "field")
    print("times", t, "stats", st)

    scene = Scene(v, f, S.fovy)
    basis = look_at(eye, target, up)
    side_eye = turned_eye(eye, target, up, 150.0)
    side_basis = look_at(side_eye, target, up)
    all_tri = np.ones(ntri, bool)
    tid_full, ext = scene.render(eye, basis, all_tri)
    tid_kept, _ = scene.render(eye, basis, keep[unit_of], extent=ext)
    tid_side, ext_s = scene.render(side_eye, side_basis, all_tri)
    L1, Ls = scene.light(basis), scene.light(side_basis)
    rng = np.random.default_rng(183)
    tints = np.array([rgb(c) for c in ("#CBD5E1", "#E2E8F0", "#FDE2C8", "#B6C2D2", "#F1F5F9", "#FBCFA4")])
    unit_tint = tints[rng.integers(0, len(tints), U)]
    img1 = compose(tid_full, unit_tint[unit_of], L1, unit_of, DARK, 0.30)
    img4 = compose(tid_kept, np.tile(rgb(KEPT), (ntri, 1)), L1, unit_of, GREEN, 0.25)
    side_rgb = np.where(keep[unit_of][:, None], rgb(KEPT), rgb(GHOST))
    img4s = compose(tid_side, side_rgb, np.where(keep[unit_of], Ls, 1.0), unit_of, GREY, 0.35)
    span = float(np.percentile(np.abs(fview - S.tau), 95))
    norm = matplotlib.colors.Normalize(S.tau - span, S.tau + span)
    score_rgb = SCORE_CMAP(norm(fview))[:, :3]
    img3 = compose(tid_side, score_rgb[unit_of], 0.55 + 0.45 * Ls, unit_of, GREY, 0.20)
    same_px = float(np.mean((tid_full >= 0) == (tid_kept >= 0)))
    print(f"pixel coverage agreement full vs kept (matplotlib): {100 * same_px:.2f} %")

    titles = ["1  Whole statue: all units drawn", "2  Blend the 3 nearest anchors",
              "3  Score every unit, cut at tau", "4  Draw only the units kept"]
    subs = [f"real Armadillo, {ntri:,} triangles, held-out view {i}",
            f"the field's {len(ao)} anchor views (one fit each)",
            "field score per unit for this camera",
            "one GPU scoring pass, one indirect draw"]
    sp = Strip(4, titles, subs)

    # ---- panel 1
    a1 = sp.axes(0, 0.04, 0.475, 0.92, 0.40)
    a1.imshow(img1, interpolation="lanczos")
    a1.axis("off")
    sp.text(0, 0.462, [f"All {U:,} units of 64 triangles are sent,",
                       f"{ntri:,} triangles. Only {int(seen.sum()):,} units cover a",
                       f"pixel from here ({100 * seen.mean():.0f} %): the far side and the",
                       "parts behind the arms are drawn for nothing."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc="#E2E8F0", ec=DARK, lw=0.8), Line2D([], [], color=DARK, lw=1.0)],
              ["one patch = one unit (64 triangles)", "unit border"], 0.345)

    # ---- panel 2
    a2 = sp.axes(1, 0.03, 0.535, 0.44, 0.34)
    a2z = sp.axes(1, 0.53, 0.555, 0.44, 0.30)
    sphere_panel(a2, a2z, ao, ar, omega, rho, idx, lam, ang, 2.0)
    a2.set_title("view sphere (front half)", fontsize=FS_SMALL, color=SLATE, pad=2)
    a2z.set_title("close-up, 18 degrees wide", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(1, 0.522, [f"Camera at {dist_x:.0f}x the statue radius. Its 3",
                       f"nearest anchors are {ang[0]:.1f}, {ang[1]:.1f} and {ang[2]:.1f} degrees away;",
                       f"their weights are blended ({', '.join(f'{100 * x:.0f}' for x in lam)} %) and",
                       f"give {2 * S.model.D + 2} numbers, sent as one 2 KB upload.",
                       "No network runs. Inside the 2-degree zone",
                       "the last list is drawn again."])
    sp.legend(1, [Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=7),
                  Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=7),
                  Line2D([], [], marker=".", ls="", color=SLATE, ms=7),
                  Line2D([], [], marker=".", ls="", color=GREY, ms=6),
                  Rectangle((0, 0), 1, 1, fc="#FDE2C8", ec=ORANGE, ls="--")],
              ["this camera", "3 nearest (share)", f"anchors at {dist_x:.0f}x radius",
               "anchors, other radii", "2-degree zone"], 0.345, ncol=2)

    # ---- panel 3
    a3 = sp.axes(2, 0.02, 0.535, 0.50, 0.34)
    a3.imshow(img3, interpolation="lanczos")
    a3.axis("off")
    a3.set_title("score per unit (from the side)", fontsize=FS_SMALL, color=SLATE, pad=2)
    a3h = sp.axes(2, 0.60, 0.585, 0.37, 0.25)
    lo_, hi_ = S.tau - 2.2 * span, S.tau + 2.2 * span
    bins = np.linspace(lo_, hi_, 34)
    fc_ = np.clip(fview, lo_, hi_)
    a3h.hist([fc_[~seen], fc_[seen]], bins=bins, stacked=True, color=["#94A3B8", ORANGE], orientation="horizontal")
    a3h.axhline(S.tau, color=RUST, lw=1.6)
    a3h.text(1.02, S.tau, "tau", transform=a3h.get_yaxis_transform(), clip_on=False,
             ha="left", va="center", fontsize=FS_SMALL, color=RUST, fontweight="bold")
    a3h.set_yticks([])
    a3h.tick_params(labelsize=8, colors=SLATE)
    for s_ in ("top", "right"):
        a3h.spines[s_].set_visible(False)
    a3h.set_xlabel("units", fontsize=8.5, color=SLATE, labelpad=1)
    a3h.set_title("score of every unit", fontsize=FS_SMALL, color=SLATE, pad=2)
    a3h.text(-0.06, 0.97, "draw", transform=a3h.transAxes, ha="right", va="top", fontsize=8.5, color=GREEN, rotation=90)
    a3h.text(-0.06, 0.03, "skip", transform=a3h.transAxes, ha="right", va="bottom", fontsize=8.5, color=SLATE,
             rotation=90)
    sp.text(2, 0.522, [f"f = a(x.omega) + b + sum of {S.model.D} waves, one",
                       "number per unit. Drawn when f >= tau",
                       f"(tau = {S.tau:.2f}, fixed at training).",
                       f"Here {int(skip.sum()):,} of {U:,} units fall below tau; of the",
                       f"{int(seen.sum()):,} units that cover a pixel, {holes_units} fall below (holes)."])
    sp.legend(2, [Rectangle((0, 0), 1, 1, fc="#15803D"), Rectangle((0, 0), 1, 1, fc="#F8FAFC", ec=GREY),
                  Rectangle((0, 0), 1, 1, fc="#475569"), Rectangle((0, 0), 1, 1, fc=ORANGE),
                  Rectangle((0, 0), 1, 1, fc="#94A3B8")],
              ["high score: draw", "near tau", "low score: skip", "unit covers a pixel", "unit covers none"],
              0.345, ncol=2)

    # ---- panel 4
    a4 = sp.axes(3, 0.02, 0.555, 0.47, 0.31)
    a4.imshow(img4, interpolation="lanczos")
    a4.axis("off")
    a4.set_title("what the camera gets", fontsize=FS_SMALL, color=SLATE, pad=2)
    a4s = sp.axes(3, 0.51, 0.555, 0.47, 0.31)
    a4s.imshow(img4s, interpolation="lanczos")
    a4s.axis("off")
    a4s.set_title("same frame, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.over.text(sp.PX[3] + sp.PW / 2, 0.525, f"{tri_kept:,} of {ntri:,} triangles sent ({100 * tri_kept / ntri:.0f} %)",
                 ha="center", fontsize=11.5, fontweight="bold", color=RUST)
    sp.text(3, 0.495, [f"{int(skip.sum()):,} units skipped ({100 * S.share[i]:.1f} % of the triangles).",
                       f"Wrong pixels on this view: {100 * S.wrong[i]:.3f} % (labels,",
                       "reported only). From the side the skipped units",
                       "show as ghosts: the back and the far legs.",
                       f"Frame here: {t['field']:.0f} us against {t['whole']:.0f} us whole."])
    sp.legend(3, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc=GHOST, ec=GREY)],
              ["kept unit, drawn", "skipped unit (ghost, not drawn)"], 0.345)

    result = (f"Per frame: inside the 2-degree zone the last draw list is drawn again; on leaving it ({st['rescorings']} "
              f"times in this view's {st['frames']}-frame path) the host blends 3 anchors and one GPU pass rescores "
              f"all {U:,} units, every cost inside the frame. This view: {t['field']:.0f} us against {t['whole']:.0f} us "
              f"(median of 20 rounds). Recorded (full run 2026-11-25, worst of 3 seeds): 17 to 24 % faster than the "
              f"whole-mesh draw on all five statues (Armadillo 20 %, Happy Buddha 24 %, Lucy 17 %, Thai Statue 19 %, "
              f"Dragon 20 %).")
    source = (f"Source: mesh {rel(mesh_file)}; units re-built with the engine's TriangleClusterSet rule "
              f"(src/spatial/TriangleClusterSet.cpp) and checked against "
              f"{rel(os.path.join(LAB, MESH, 'held_units.bin'))} (all {U} match); views {rel(S.views_csv)}; labels "
              f"{rel(os.path.join(LAB, MESH, 'held_pixels.bin'))}; field {rel(S.model_path)} scored with idea 179's "
              f"field_core.py (recomputed median skip {100 * np.median(S.share):.1f} %, as the record's 31.5 %); time "
              f"{rel(os.path.join(W183, 'timing', MESH + '_seed1337_samples.csv'))}; result "
              f"winning_ideas/183_curved_occlusion_statues/GRADUATION.md. View picked: the median triangle-skip share "
              f"among the 108 held-out views. Statue drawn in matplotlib (front faces, painter's order, all triangles); "
              f"the view sphere and close-up are drawn to scale, only their tilt is chosen for reading.")
    sp.footer(result, source)
    sp.save(out)


if __name__ == "__main__":
    main()
