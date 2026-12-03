"""Steps figure for winner 168 (scene stored tables): one row of 4 panels on idea 166's real scene S10 (10 objects of
idea 95's nine meshes), one real frame of the walk-through path and the real stored tables of every object's mesh.

  (1) the scene from above: every object (its real vertices), the camera of the frame and its view; per-object frustum
      culling keeps the objects whose box meets the view;
  (2) each kept object moves the camera into its own frame, finds its key (direction cell x distance band, idea 145's
      288-row table) and reads its row: the groups to draw;
  (3) the frame drawn: only the listed groups of the kept objects (green); a dropped group that is still visible is a
      hole (red), reported only;
  (4) what it cost: frame time against per-object frustum culling at the three scene sizes, both table arms (t145 the
      gated one, t147 with winner 147's normal bins), and the recorded result.

Data (read, never written):
  scene    playground/_output/168_scene_stored_tables/full/01_source/S10.scene.txt (meshes and object transforms and boxes),
           S10.mix_1.path.txt (camera per frame), meshes_seed1337.txt (rig centre, unit radius, table per mesh)
  tables   playground/_output/168_scene_stored_tables/full/01_source/tables/<mesh>_seed1337.tbl (288 rows x groups)
  meshes   playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/<mesh>.obj; groups from
           playground/_output/109_shadow_caster_culling/full/03_tree/<mesh>/groups_group_of.bin (checked against idea 95's
           groups.csv: triangles and centroid per group)
  stats    playground/_output/168_scene_stored_tables/full/04_timing/runs/S10_walk_through_mix_1_seed1337.stats.csv
  record   playground/_output/168_scene_stored_tables/full/06_summary/gate_summary.md;
           winning_ideas/168_scene_stored_tables/GRADUATION.md
The functions here (scene, keys, rendering) are also used by w169_steps.py.
Writes doc/repport/figures/winners/w168_steps.png.
"""
import csv
import os
import re
import sys
import textwrap

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w146_steps as W  # noqa: E402
from w146_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, KEPT, GHOST,  # noqa: E402
                        rgb, relo, add_legend, panel_text, titles, strip_canvas, source_block)

REPO = W.REPO
OUT_ROOT = os.path.join(REPO, "playground", "_output")
P168 = os.path.join(OUT_ROOT, "168_scene_stored_tables", "full")
SHELLS = np.array([0.4, 0.6, 1.0, 2.0, 4.0, 8.0])
BAND_OF_SHELL = np.array([0, 1, 2, 2, 2, 2])
HOLE = "#F87171"
MESH_NAMES = {}


def load_obj_fast(path):
    with open(path, "r", encoding="utf-8") as fh:
        lines = fh.read().split("\n")
    vl = [ln[2:] for ln in lines if ln.startswith("v ")]
    fl = [ln[2:] for ln in lines if ln.startswith("f ")]
    if any("/" in ln or len(ln.split()) != 3 for ln in fl[:2000]) or any(len(ln.split()) != 3 for ln in fl):
        return W.load_obj(path)
    v = np.array(" ".join(vl).split(), np.float32).reshape(-1, 3)
    f = np.array(" ".join(fl).split(), np.int64).reshape(-1, 3)
    return v, np.where(f < 0, len(v) + f, f - 1)


class Mesh:
    def __init__(self, path):
        self.path = path
        self.name = os.path.splitext(os.path.basename(path))[0]
        self.v, self.f = load_obj_fast(os.path.join(REPO, path))
        self.go_path = os.path.join(OUT_ROOT, "109_shadow_caster_culling", "full", "03_tree", self.name, "groups_group_of.bin")
        self.group_of = np.fromfile(self.go_path, np.int32).astype(np.int64)
        assert len(self.group_of) == len(self.f)
        self.G = int(self.group_of.max()) + 1
        ref_path = os.path.join(OUT_ROOT, "95_occlusion_mesh_size_tiers", "full", "07_prepare", self.name, "groups.csv")
        with open(ref_path, newline="") as fh:
            rows = list(csv.DictReader(fh))
        tri = np.array([int(r["triangles"]) for r in rows])
        assert np.array_equal(np.bincount(self.group_of, minlength=self.G), tri), self.name
        T = self.v[self.f].astype(np.float64)
        area = 0.5 * np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1)
        cen = T.mean(1)
        a = np.bincount(self.group_of, area, self.G)
        gc = np.stack([np.bincount(self.group_of, area * cen[:, k], self.G) for k in range(3)], 1) / np.where(a > 0, a, 1)[:, None]
        refc = np.array([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows])
        ok = a > 0
        self.cen_gap = float(np.abs(gc[ok] - refc[ok]).max())
        assert self.cen_gap < 1e-3, (self.name, self.cen_gap)


class Scene:
    def __init__(self, root, size, path_name, meshes_txt):
        self.root = root
        self.scene_path = os.path.join(root, "01_source", f"{size}.scene.txt")
        self.path_path = os.path.join(root, "01_source", f"{size}.{path_name}.path.txt")
        self.meshes_path = meshes_txt
        self.mesh_files, self.objects = [], []
        for ln in open(self.scene_path, encoding="utf-8"):
            t = ln.split("#")[0].split()
            if not t:
                continue
            if t[0] == "mesh":
                self.mesh_files.append(t[2])
            elif t[0] == "obj":
                nums = np.array(t[2:], np.float64)
                M = nums[:16].reshape(4, 4)
                self.objects.append({"mesh": int(t[1]), "M": M, "lo": nums[16:19], "hi": nums[19:22]})
        self.spec = {}
        for ln in open(meshes_txt, encoding="utf-8"):
            t = ln.split()
            if not t or ln.startswith("#"):
                continue
            self.spec[int(t[0])] = {"path": t[1], "rig": np.array(t[3:6], np.float64), "unit": float(t[6]),
                                    "table": t[7]}
        self.frames = np.loadtxt(self.path_path).reshape(-1, 6)
        self.mesh_cache = {}

    def mesh(self, k):
        if k not in self.mesh_cache:
            self.mesh_cache[k] = Mesh(self.mesh_files[k])
        return self.mesh_cache[k]

    def basis(self, frame):
        e, d = self.frames[frame, :3], self.frames[frame, 3:]
        return e, W.basis_of(e, e + d, ref=np.array([0.0, 1.0, 0.0]))

    def frustum_keep(self, frame, fovy=45.0, near=0.1, far=4000.0):
        """Per-object frustum culling: the object's world box against the view's six planes (positive vertex)."""
        e, (r, u, f) = self.basis(frame)
        t = np.tan(np.radians(fovy) / 2)
        planes = []
        for n in (r * -1 + f * t, r + f * t, u * -1 + f * t, u + f * t):   # side planes, normals pointing inside
            planes.append((n / np.linalg.norm(n), None))
        out = []
        for o in self.objects:
            ok = True
            for n, _ in planes:
                pv = np.where(n >= 0, o["hi"], o["lo"])
                if (pv - e) @ n < 0:
                    ok = False
                    break
            if ok:
                pv = np.where(f >= 0, o["hi"], o["lo"])
                ok = (pv - e) @ f >= near
                nv = np.where(f >= 0, o["lo"], o["hi"])
                ok = ok and (nv - e) @ f <= far
            out.append(bool(ok))
        return np.array(out)

    def world(self, i):
        o = self.objects[i]
        m = self.mesh(o["mesh"])
        return (m.v.astype(np.float64) @ o["M"][:3, :3].T) + o["M"][:3, 3], m

    def object_eye(self, i, eye):
        M = self.objects[i]["M"]
        return np.linalg.solve(M, np.r_[eye, 1.0])[:3]


def table_cell(d):
    """Idea 65's cell_index with 4 x 4 cells per cube face (the tool's TableCell)."""
    axis = int(np.argmax(np.abs(d)))
    neg = 1 if d[axis] < 0 else 0
    dom = abs(d[axis])

    def side(k):
        return int(np.clip(np.floor((d[k] / dom + 1.0) * 0.5 * 4), 0, 3))
    return (axis * 2 + neg) * 16 + side((axis + 1) % 3) * 4 + side((axis + 2) % 3)


def eye_key(rel, unit):
    ratio = float(np.linalg.norm(rel)) / unit
    shell = int(np.argmin(np.abs(ratio - SHELLS)))
    cell = table_cell(rel)
    return cell * 3 + int(BAND_OF_SHELL[shell]), cell, int(BAND_OF_SHELL[shell]), ratio


def read_t168(path):
    raw = np.fromfile(path, np.uint8)
    head = raw[:12].view(np.int32)
    assert head[0] == 0x38363154
    keys, groups = int(head[1]), int(head[2])
    return raw[12:12 + keys * groups].reshape(keys, groups).astype(bool)


def render_objects(sc, frame, objs, colour_of, fovy=45.0, px=640):
    """The camera view of the frame: the listed objects' triangles (front faces, in front of the near plane), painter's
    order; colour_of(i, mesh) gives (per-triangle rgb, per-triangle draw mask)."""
    e, b = sc.basis(frame)
    xs, zs, ids, cols, nrms, objs_of = [], [], [], [], [], []
    base = 0
    for i in objs:
        P, m = sc.world(i)
        T = P[m.f]
        rgb_t, draw = colour_of(i, m)
        nrm = W.tri_normals(T)
        front = np.einsum("ij,ij->i", nrm, e[None, :] - T.mean(1)) > 0
        xy, z = W.project(T.reshape(-1, 3), e, b, fovy)
        xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3)
        sel = draw & front & (z.min(1) > 0.1) & (np.abs(xy).max(axis=(1, 2)) < 4)
        xs.append(xy[sel])
        zs.append(z[sel].mean(1))
        cols.append(rgb_t[sel])
        nrms.append(nrm[sel])
        ids.append(np.arange(sel.sum()) + base)
        objs_of.append(np.full(int(sel.sum()), i))
        base += int(sel.sum())
    xy = np.concatenate(xs)
    z = np.concatenate(zs)
    col = np.concatenate(cols)
    nrm = np.concatenate(nrms)
    tid = W.id_buffer(xy, z, np.concatenate(ids), (-1, 1, -1, 1), px)
    lt = -b[2] + 0.55 * b[1] + 0.35 * b[0]
    lt /= np.linalg.norm(lt)
    light = 0.42 + 0.58 * np.clip(nrm @ lt, 0, 1)
    img = np.ones(tid.shape + (3,))
    msk = tid >= 0
    img[msk] = np.clip(col[tid[msk]] * light[tid[msk], None], 0, 1)
    return img, tid, col, np.concatenate(objs_of)


def plan_view(ax, sc, keep, frame, labels=None, step=7, fov=45.0, sun=None):
    """The scene from above (x right, z down the page as seen from +y): every object's real vertices, the camera and its
    horizontal view angle."""
    for i, o in enumerate(sc.objects):
        P, m = sc.world(i)
        Q = P[::step]
        ax.plot(Q[:, 0], Q[:, 2], ".", ms=0.8, mew=0, color=GREEN if keep[i] else "#9CA3AF",
                alpha=0.5 if keep[i] else 0.4, rasterized=True)
        if labels is not None:
            c = P.mean(0)
            ax.text(c[0], c[2], labels(i), ha="center", va="center", fontsize=9, fontweight="bold",
                    color=DARK if keep[i] else SLATE, zorder=6,
                    bbox=dict(fc="white", ec="none", alpha=0.75, pad=0.6))
    e, d = sc.frames[frame, :3], sc.frames[frame, 3:]
    if fov:
        path = sc.frames
        ax.plot(path[:, 0], path[:, 2], color=ORANGE, lw=0.8, alpha=0.5, zorder=3)
        h = np.arctan2(d[2], d[0])
        L = 60.0
        for s in (-1, 1):
            a = h + s * np.radians(fov / 2)
            ax.plot([e[0], e[0] + L * np.cos(a)], [e[2], e[2] + L * np.sin(a)], color=ORANGE, lw=1.4, zorder=5)
        ax.plot([e[0]], [e[2]], marker="o", ms=8, mfc=ORANGE, mec=DARK, zorder=7)
    lo = np.min([o["lo"] for o in sc.objects], 0)
    hi = np.max([o["hi"] for o in sc.objects], 0)
    c, h = (lo + hi) / 2, (hi - lo)[[0, 2]].max() / 2 * 1.08
    ax.set_xlim(c[0] - h, c[0] + h)
    ax.set_ylim(c[2] + h, c[2] - h)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_color(GREY)


def summary_rows(path, section):
    """Rows of one '### <section>' table of a gate summary: {(size, arm): [cells...]}."""
    out, on = {}, False
    for ln in open(path, encoding="utf-8"):
        if ln.startswith("### "):
            on = ln.startswith(f"### {section}")
            continue
        if on and ln.startswith("| S"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            out[(c[0], c[1])] = c[2:]
    return out


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w168_steps.png"))
    SIZE, PATH, SEED = "S10", "mix_1", 1337   # the drawn-pixel check's scene, path and seed (configs check)
    sc = Scene(P168, SIZE, PATH, os.path.join(P168, "01_source", f"meshes_seed{SEED}.txt"))
    stats_path = os.path.join(P168, "04_timing", "runs", f"{SIZE}_walk_through_{PATH}_seed{SEED}.stats.csv")
    stats = {r["arm"]: r for r in csv.DictReader(ln for ln in open(stats_path) if not ln.startswith("#"))}
    keeps = np.array([sc.frustum_keep(k) for k in range(128)])
    mean_kept = float(keeps.sum(1).mean())
    assert abs(mean_kept - float(stats["obj_frustum"]["frustum_kept"])) < 1e-3, (mean_kept, stats["obj_frustum"])
    cnt = keeps.sum(1)
    order = sorted(range(128), key=lambda k: (cnt[k], k))
    frame = order[len(order) // 2]
    keep = keeps[frame]
    kept = np.flatnonzero(keep)
    eye = sc.frames[frame, :3]
    tables = {}
    info = []
    for i in kept:
        o = sc.objects[i]
        sp = sc.spec[o["mesh"]]
        if o["mesh"] not in tables:
            tables[o["mesh"]] = read_t168(sp["table"])
        rel = sc.object_eye(i, eye) - sp["rig"]
        key, cell, band, ratio = eye_key(rel, sp["unit"])
        row = tables[o["mesh"]][key]
        m = sc.mesh(o["mesh"])
        assert len(row) == m.G
        info.append({"i": int(i), "mesh": m.name, "key": key, "cell": cell, "band": band, "ratio": ratio, "row": row,
                     "G": m.G, "kept": int(row.sum()), "tri_kept": int(np.bincount(m.group_of, minlength=m.G)[row].sum()),
                     "tri": len(m.f)})
    tri_all = sum(len(sc.mesh(o["mesh"]).f) for o in sc.objects)
    tri_fr = sum(r["tri"] for r in info)
    tri_tb = sum(r["tri_kept"] for r in info)
    print(f"frame {frame}: {len(kept)} kept objects of {len(sc.objects)}; triangles all {tri_all:,}, frustum {tri_fr:,}, "
          f"table {tri_tb:,}")
    for r in info:
        print(r["i"], r["mesh"], r["key"], r["cell"], r["band"], round(r["ratio"], 2), r["kept"], r["G"])
    rowmap = {r["i"]: r["row"] for r in info}

    def colour(i, m):
        row = rowmap[i]
        c = np.where(row[m.group_of][:, None], rgb(KEPT), rgb(HOLE))
        return c, np.ones(len(m.f), bool)
    img, tid, col, obj_of = render_objects(sc, frame, kept, colour, px=1400)
    vis = tid >= 0
    hole_px = float((col[tid[vis]] == rgb(HOLE)).all(1).mean()) if vis.any() else 0.0
    print(f"visible pixels from dropped groups: {100 * hole_px:.2f} %")

    fig, over, PX, PW = strip_canvas(4)
    titles(over, PX, ["1  Scene: per-object frustum test", "2  Each object reads its row",
                      "3  Draw only the listed groups", "4  The frame cost"],
           [f"real scene {SIZE}: {len(sc.objects)} objects, 9 meshes, frame {frame}",
            "camera moved into the object's frame", f"walk-through path {PATH}, seed {SEED} tables",
            "per frame, every cost inside, walk-through mix"], fs=13.2)
    top, h_img = 0.52, 0.345
    # panel 1
    a1 = fig.add_axes([PX[0] + 0.010, top, PW - 0.020, h_img])
    plan_view(a1, sc, keep, frame, labels=lambda i: str(i), step=2)
    panel_text(over, PX[0], 0.497, [f"{len(sc.objects)} placed copies of the 9 real meshes",
                                    f"({tri_all:,} triangles). Each object's box",
                                    f"is tested against the view: {len(kept)} pass",
                                    f"({tri_fr:,} triangles). This is the",
                                    "baseline: per-object frustum culling."])
    add_legend(over, [Line2D([], [], marker="s", ls="", color=GREEN, ms=7, alpha=0.6),
                      Line2D([], [], marker="s", ls="", color="#9CA3AF", ms=7, alpha=0.6),
                      Line2D([], [], color=ORANGE, lw=1.4), Line2D([], [], color=ORANGE, lw=0.8, alpha=0.5)],
               ["object in the view (vertices)", "object culled", "camera and 45 degree view", "the camera path"],
               PX[0] + 0.004, W.LEG_Y)
    # panel 2: one line and one row strip per kept object
    y = 0.865
    hstep = min(0.058, 0.345 / max(len(info), 1))
    for r in info:
        over.text(PX[1] + 0.010, y, f"obj {r['i']}  {r['mesh']}: {r['ratio']:.1f} R, band {r['band']}, cell {r['cell']}"
                  f" -> key {r['key']}", fontsize=9, color=DARK, va="top")
        ax = fig.add_axes([PX[1] + 0.010, y - hstep + 0.006, PW - 0.090, hstep * 0.38])
        ax.imshow(np.where(r["row"][None, :, None], rgb(GREEN), rgb("#D1D5DB")), aspect="auto", interpolation="nearest")
        ax.axis("off")
        over.text(PX[1] + PW - 0.075, y - hstep * 0.62, f"{r['kept']} / {r['G']}", fontsize=9, color=RUST, va="center")
        y -= hstep
    panel_text(over, PX[1], 0.497, ["Eye in the object's frame: its direction",
                                    "picks one of 96 cube cells, its distance",
                                    "(in mesh radii R) one of 3 bands;",
                                    "key = cell x 3 + band, one of 288 rows",
                                    f"of that mesh's stored table (winner 145's)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=GREEN), Rectangle((0, 0), 1, 1, fc="#D1D5DB")],
               ["group listed: drawn", "group not listed: skipped"], PX[1] + 0.004, W.LEG_Y)
    over.text(PX[1] + 0.010, W.LEG_Y - 0.06, "strip: one column per group, in group order", fontsize=9, color=SLATE,
              va="top")
    # panel 3: the frame
    a3 = fig.add_axes([PX[2] + 0.030, top, PW - 0.060, h_img])
    ys_, xs_ = np.nonzero(tid >= 0)
    y0_, y1_ = max(0, ys_.min() - 12), min(tid.shape[0], ys_.max() + 12)
    band_img = img[y0_:y1_]
    a3.remove()
    a3 = fig.add_axes([PX[2] + 0.010, 0.705, PW - 0.020, 0.160])
    a3.imshow(band_img, interpolation="lanczos", aspect="equal")
    a3.set_title(f"camera view (rows {y0_} to {y1_} of 1400 px; the rest is empty)", fontsize=9, color=SLATE, pad=2)
    # zoom: the kept object with the most visible pixels of dropped groups (holes)
    holepix = (tid >= 0) & (col[np.maximum(tid, 0)] == rgb(HOLE)).all(-1)
    zw = 300
    ii = np.pad(holepix.astype(np.int64).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    win = ii[zw:, zw:] - ii[:-zw, zw:] - ii[zw:, :-zw] + ii[:-zw, :-zw]
    zy0, zx0 = np.unravel_index(int(np.argmax(win)), win.shape)
    zn = int(win[zy0, zx0])
    za = fig.add_axes([PX[2] + PW * 0.30, 0.515, PW * 0.4, 0.160])
    za.imshow(img[zy0:zy0 + zw, zx0:zx0 + zw], interpolation="lanczos")
    za.set_xticks([])
    za.set_yticks([])
    for sp_ in za.spines.values():
        sp_.set_color(GREY)
    za.set_title(f"zoom: the {zw} px square with most holes ({zn} px)", fontsize=9, color=SLATE, pad=2)
    a3.add_patch(Rectangle((zx0, zy0 - y0_), zw, zw, fill=False, ec=DARK, lw=0.8))
    a3.set_xticks([])
    a3.set_yticks([])
    for sp_ in a3.spines.values():
        sp_.set_color(GREY)
    panel_text(over, PX[2], 0.497, [f"{tri_tb:,} triangles sent instead of {tri_fr:,}",
                                    f"({100 * tri_tb / tri_fr:.0f} %), as one multi-draw per object.",
                                    f"Red: a dropped group still in sight",
                                    f"({100 * hole_px:.1f} % of the drawn pixels here; the",
                                    "run's check: 5.2 % at S10, reported only)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc=HOLE, ec=RUST)],
               ["listed group, drawn", "dropped but visible (hole)"], PX[2] + 0.004, W.LEG_Y)
    # panel 4: ratio against per-object frustum culling, three sizes
    summ = os.path.join(P168, "06_summary", "gate_summary.md")
    rows = summary_rows(summ, "walk_through")
    a4 = fig.add_axes([PX[3] + 0.050, 0.560, PW - 0.068, 0.300])
    arms = [("draw_all", "draw-everything", "#94A3B8"), ("t147", "t147 (+ normal bins)", "#FDBA74"),
            ("t145", "t145 (the method)", GREEN)]
    sizes = ["S10", "S40", "S160"]
    for j, sz in enumerate(sizes):
        base = float(rows[(sz, "obj_frustum")][0])
        for k, (arm, _, c) in enumerate(arms):
            v = float(rows[(sz, arm)][0]) / base
            yy = j * 4 + k
            a4.barh(yy, v, color=c, height=0.8)
            a4.text(max(v, 1.0) + 0.04, yy, f"{v:.2f}", va="center", fontsize=9, color=DARK)
    a4.axvline(1.0, color=DARK, lw=1.0, ls="--")
    a4.set_yticks([j * 4 + 1 for j in range(3)])
    a4.set_yticklabels([f"{s}\n({int(float(rows[(s, 'obj_frustum')][0]))} us)" for s in sizes], fontsize=9.5)
    a4.invert_yaxis()
    a4.set_xlim(0, 2.75)
    a4.set_xlabel("frame time / per-object frustum culling", fontsize=9, color=SLATE)
    a4.tick_params(axis="x", labelsize=9, colors=SLATE)
    plt.setp(a4.spines.values(), color=GREY)
    a4.spines["top"].set_visible(False)
    a4.spines["right"].set_visible(False)
    t145 = [float(rows[(s, "t145")][1]) for s in sizes]
    panel_text(over, PX[3], 0.497, ["t145 beats per-object frustum culling at",
                                    "every size (about 0.80 of its time) and",
                                    f"draw-everything ({min(t145):.2f} to {max(t145):.2f} of it).",
                                    "t147 adds normal bins: its host test",
                                    "costs more than it saves (fails)."])
    add_legend(over, [Rectangle((0, 0), 1, 1, fc=c) for _, _, c in arms] + [Line2D([], [], color=DARK, ls="--")],
               [n for _, n, _ in arms] + ["per-object frustum culling = 1"], PX[3] + 0.004, W.LEG_Y)
    over.text(0.006, 0.246, "\n".join(textwrap.wrap(
        f"Per frame: per-object frustum test, then per kept object one key and one stored row, then one multi-draw of the "
        f"listed groups; host decision 0.43 to 3.33 us per frame "
        f"(S10 to S160). Recorded (full run 2026-11-20, worst of 3 seeds, walk-through mix, gated at the worst size): t145 "
        f"17.6 % faster than per-object frustum culling (ratio 0.8242) and below draw-everything at every size (worst "
        f"0.5307); t147 fails. Hidden groups 2.5 to 2.8 % (reported only).", 190)),
        fontsize=10, color=DARK, va="top", linespacing=1.3)
    mesh_paths = ", ".join(sorted({sc.mesh(o['mesh']).name for o in [sc.objects[i] for i in kept]}))
    source_block(over, 0.165, (
        f"Source (paths under playground/_output/): scene {relo(sc.scene_path)}; camera {relo(sc.path_path)} frame {frame}; "
        f"mesh table {relo(sc.meshes_path)}; stored tables 168_scene_stored_tables/full/01_source/tables/<mesh>_seed{SEED}"
        f".tbl; meshes 95_occlusion_mesh_size_tiers/full/04_merge/<mesh>.obj ({mesh_paths} drawn); groups "
        f"109_shadow_caster_culling/full/03_tree/<mesh>/groups_group_of.bin (triangles and centroids per group checked "
        f"against 95's 07_prepare/<mesh>/groups.csv); per-object frustum test re-made here and checked against "
        f"{relo(stats_path)} (mean {mean_kept:.5f} kept objects over the first 128 frames, equal); results "
        f"{relo(summ)} and winning_ideas/168_scene_stored_tables/GRADUATION.md. Scene, path and seed are the run's drawn-"
        f"pixel check (configs check: S10, mix_1, seed 1337); frame {frame} has the median kept-object count of the first "
        f"128 frames. Keys re-made with the tool's rule (idea 65's 4 x 4 cube cells, the nearest of 0.4 to 8 R, bands "
        f"0, 1, 2, 2, 2, 2). Frame drawn in matplotlib (front faces, painter's order, every triangle of the kept objects; "
        f"lighting for display only). The plan view shows every 2nd vertex; the zoom is the 300 px square of the frame with the most hole pixels."))
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
