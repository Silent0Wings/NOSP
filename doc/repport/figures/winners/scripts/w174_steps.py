"""Steps figure for winner 174 (stored table plus the normal-bin test, run for all objects in one GPU pass): one row of 4
panels, on the real scene S10, the real camera path mix_1 and winner 168's real stored tables.

  (1) the scene from above with every object's real mesh, the camera of one frame and the objects the frustum keeps;
  (2) each kept object's key (direction cell x distance band, in its own frame) and the table row it reads: kept and
      dropped groups;
  (3) inside the kept groups, the parts that face away from the camera: the bin test skips a group's normal bin when its
      whole cone faces away; shown on the nearest kept object, from the camera and from the side;
  (4) the frame's cost per scene size: per-object frustum culling, the stored table alone (winner 168) and the table
      with the bins in one GPU pass.

Data (read, never written):
  scene, path playground/_output/174_scene_table_gpu_bins_pass/full/01_source/S10.scene.txt, S10.mix_1.path.txt
  tables      the same folder's tables/<mesh>_seed1337.tbl (winner 168's format, read with idea 209's tables168_core.py
              key rule: cube cell 4 x 4 per face x 3 bands), mesh table meshes_seed1337.txt
  meshes      idea 95's merged meshes; groups re-built with idea 79's rule (as w145_steps.py) and checked against
              playground/_output/95_occlusion_mesh_size_tiers/full/07_prepare/<mesh>/groups.csv
  stats       playground/_output/174_scene_table_gpu_bins_pass/full/04_timing/runs/S10_walk_through_mix_1_seed1337.stats.csv
  record      06_summary/gate_summary.md (walk-through table, gate); winning_ideas/174_scene_table_gpu_bins_pass

Helpers come from w171_steps.py and w209_steps.py. Writes doc/repport/figures/winners/w174_steps.png.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w209_steps as W  # noqa: E402
import w171_steps as T  # noqa: E402
from w209_steps import (plt, PolyCollection, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, RED,  # noqa: E402
                        LINE, rel)

sys.path.insert(0, os.path.join(W.REPO, "playground", "209_many_copies_shared_cache_timed", "scripts"))
import tables168_core as T168  # noqa: E402

P174 = os.path.join(W.REPO, "playground", "_output", "174_scene_table_gpu_bins_pass", "full")
C_KEEP = ORANGE
C_BACK = "#475569"
C_DROP = "#E5E7EB"
MAX_GROUP = 64


# ---------------------------------------------------------------- idea 79's groups (copied from w145_steps.py) -----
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
    n = len(f)
    pos = v.astype(np.float32).copy()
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
    T_ = v[f].astype(np.float64)
    vol = np.einsum("ij,ij->i", T_[:, 0], np.cross(T_[:, 1], T_[:, 2])) / 6.0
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
    T_ = v[f].astype(np.float64)
    cr = np.cross(T_[:, 1] - T_[:, 0], T_[:, 2] - T_[:, 0])
    ln = np.linalg.norm(cr, axis=1)
    area = 0.5 * ln
    nrm = np.where(ln[:, None] > 0, cr / np.where(ln > 0, ln, 1)[:, None], [0, 0, 1])
    binn = np.where(area > 0, np.argmax(nrm @ face_centres().T, axis=1), 0)
    cen = T_.mean(axis=1)
    lo, hi = T_.reshape(-1, 3).min(0), T_.reshape(-1, 3).max(0)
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
    return group_of, nrm, cen


# ---------------------------------------------------------------- a small painter's renderer ----------------------
def render(ax, v, f, colours, eye, target, fovy=45.0, cull=True, light_from=None):
    fwd = target - eye
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    T_ = v[f]
    n = np.cross(T_[:, 1] - T_[:, 0], T_[:, 2] - T_[:, 0])
    ln = np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    n = n / ln[:, None]
    cen = T_.mean(1)
    front = np.einsum("ij,ij->i", n, eye[None] - cen) > 0
    sel = np.flatnonzero(front) if cull else np.arange(len(f))
    d = T_[sel] - eye
    z = d @ fwd
    s = 1.0 / np.tan(np.radians(fovy) / 2)
    xy = np.stack([(d @ right) * s / z, (d @ up) * s / z], -1)
    order = np.argsort(-z.mean(1))
    L = -fwd + 0.6 * up + 0.3 * right if light_from is None else light_from
    L = L / np.linalg.norm(L)
    shade = 0.45 + 0.55 * np.clip(np.abs(n[sel] @ L), 0, 1)
    col = np.clip(colours[sel] * shade[:, None], 0, 1)
    ax.add_collection(PolyCollection(xy[order], facecolors=col[order], edgecolors="none", antialiased=False))
    allxy = xy.reshape(-1, 2)
    lo, hi = allxy.min(0), allxy.max(0)
    pad = (hi - lo).max() * 0.03
    ax.set_xlim(lo[0] - pad, hi[0] + pad)
    ax.set_ylim(lo[1] - pad, hi[1] + pad)
    ax.set_aspect("equal", adjustable="datalim")
    ax.axis("off")


def main():
    src = os.path.join(P174, "01_source")
    S = T.load_scene_set(src)
    C = len(S["M"])
    names = S["names"]
    tables = {k: T168.read_table(__import__("pathlib").Path(os.path.join(src, "tables", f"{names[k]}_seed1337.tbl")))
              for k in names}

    def key_row(o, f):
        path, rig, unit = S["mt"][S["mi"][o]]
        relv = T.eye_obj(S, o, f) - rig
        key = T168.eye_key(relv, unit)
        t = tables[S["mi"][o]]
        row = np.frombuffer(T168.table_row(t, key), np.uint8)
        return key, row
    # frame: the median frame by the share of kept groups, among frames with at least 4 kept objects
    cand = []
    for f in range(128):
        kept = T.kept_by_frustum(S, f)
        if len(kept) < 4:
            continue
        rows_ = [key_row(o, f)[1] for o in kept]
        cand.append((sum(r.sum() for r in rows_) / sum(len(r) for r in rows_), f))
    cand.sort()
    fi = cand[len(cand) // 2][1]
    kept = T.kept_by_frustum(S, fi)
    info = {o: key_row(o, fi) for o in kept}
    tri_per_group = {o: T.parts_of(names[S["mi"][o]]) for o in kept}
    whole_tri = sum(int(tri_per_group[o].sum()) for o in kept)
    table_tri = sum(int(tri_per_group[o][info[o][1] == 1].sum()) for o in kept)
    print(f"frame {fi}: kept {kept}; triangles whole {whole_tri}, table rows {table_tri}")
    stats = {r["arm"]: r for r in T.read_rows(os.path.join(P174, "04_timing", "runs",
                                                         "S10_walk_through_mix_1_seed1337.stats.csv"))}
    st145, stg = stats["t145"], stats["t147_gpu"]
    gs = T.gate_table_rows(os.path.join(P174, "06_summary", "gate_summary.md"))

    # the nearest kept object, its groups and the back-facing triangles inside kept groups
    dist = {o: np.linalg.norm(T.eye_obj(S, o, fi) - S["mt"][S["mi"][o]][1]) / S["mt"][S["mi"][o]][2] for o in kept}
    on = min(kept, key=lambda o: dist[o])
    path, rig, unit = S["mt"][S["mi"][on]]
    v, f = W.load_obj(os.path.join(W.REPO, path))
    v = v.astype(np.float32)
    closed = topology_closed(v, f)
    group_of, nrm, cen = build_groups(v, f, closed)
    ref = T.parts_of(names[S["mi"][on]])
    assert np.array_equal(np.bincount(group_of, minlength=len(ref)), ref), "groups differ from groups.csv"
    eo = T.eye_obj(S, on, fi)
    fwd_o = S["M"][on, :3, :3].T @ S["rows"][fi, 3:6]
    keep_g = info[on][1] == 1
    kt = keep_g[group_of]
    facing = np.einsum("ij,ij->i", nrm, eo[None] - cen) > 0
    n_keep = int(kt.sum())
    n_back = int((kt & ~facing).sum())
    print(f"object {on} ({names[S['mi'][on]]}): groups match; kept triangles {n_keep}, of which facing away {n_back}")
    cols_cam = np.where(kt[:, None], W.matplotlib.colors.to_rgb(C_KEEP), W.matplotlib.colors.to_rgb(C_DROP))
    cols_side = np.where((kt & facing)[:, None], W.matplotlib.colors.to_rgb(C_KEEP),
                         np.where((kt & ~facing)[:, None], W.matplotlib.colors.to_rgb(C_BACK),
                                  W.matplotlib.colors.to_rgb(C_DROP)))

    fig, over, xs, pw = W.strip(4)
    W.titles(over, xs, ["1  Objects in the view", "2  Each object reads its row", "3  Bins skip parts facing away",
                        "4  One GPU pass for all objects"],
             [f"real scene S10: {C} objects, 9 meshes, frame {fi}", "stored table of its mesh: 288 rows x its groups",
              f"nearest kept object: {on}, {names[S['mi'][on]]}", "frame time, walk-through paths"])

    # ---- panel 1
    a1 = fig.add_axes([xs[0] + 0.006, 0.47, pw - 0.012, 0.42])
    ks = set(kept)
    T.draw_scene_meshes(a1, S, lambda o: T.TIER_COL[T.tier_of(names[S["mi"][o]])] if o in ks else "#CBD5E1")
    T.cone(a1, S, fi)
    T.scene_limits(a1, S, fi)
    for o in range(C):
        a1.text((S["lo"][o][0] + S["hi"][o][0]) / 2, S["hi"][o][2] + 0.4, str(o), fontsize=8.5,
                color=DARK if o in ks else GREY, ha="center", va="bottom", zorder=10)
    W.ptext(over, xs[0], 0.455, [f"The frustum test keeps {len(kept)} of {C} objects:",
                                 f"{whole_tri:,} triangles if drawn whole",
                                 "(per-object frustum culling)."])
    h1 = [Rectangle((0, 0), 1, 1, fc=T.TIER_COL[t]) for t in ("T100k", "T250k", "T500k")] + \
         [Rectangle((0, 0), 1, 1, fc="#CBD5E1"), Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=8)]
    W.keep_legend(over, h1, ["kept, T100k mesh", "kept, T250k mesh", "kept, T500k mesh", "outside the cone",
                             "camera (cone 45 deg)"], loc="upper left", bbox_to_anchor=(xs[0] + 0.004, 0.355),
                  fontsize=9, frameon=False, ncol=2, handlelength=1.2, columnspacing=0.8)

    # ---- panel 2: rows
    a2 = fig.add_axes([xs[1] + 0.012, 0.47, pw - 0.024, 0.38])
    a2.set_xlim(0, 1)
    a2.set_ylim(len(kept) - 0.4, -0.9)
    a2.axis("off")
    for j, o in enumerate(kept):
        key, row = info[o]
        nm = names[S["mi"][o]]
        cell, band = key // 3, key % 3
        a2.text(0.0, j - 0.32, f"{o} {nm}: key {key} (cell {cell}, band {band}), "
                f"{int(row.sum())} / {len(row)}", fontsize=8.5, color=DARK, va="center")
        img = np.where(row[None, :, None] == 1, np.array(W.matplotlib.colors.to_rgb(C_KEEP)),
                       np.array(W.matplotlib.colors.to_rgb(C_DROP)))
        a2.imshow(img, extent=(0, len(row) / 7000.0, j + 0.28, j - 0.12), aspect="auto", interpolation="nearest")
    a2.text(0, -0.75, "one column per group, in group id order", fontsize=8.5,
            color=SLATE, va="center")
    W.ptext(over, xs[1], 0.41, ["Each object's camera, in its own frame, gives a",
                                "key: direction cell x distance band. The row",
                                f"keeps {table_tri:,} triangles of {whole_tri:,} this frame",
                                f"({100 * table_tri / whole_tri:.0f} %): winner 168's table alone."])
    h2 = [Rectangle((0, 0), 1, 1, fc=C_KEEP), Rectangle((0, 0), 1, 1, fc=C_DROP, ec=GREY)]
    W.keep_legend(over, h2, ["group kept by the row", "group dropped"], loc="upper left",
                  bbox_to_anchor=(xs[1] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    # ---- panel 3: the nearest object, from the camera and from the side
    a3 = fig.add_axes([xs[2] + 0.006, 0.70, pw - 0.012, 0.15])
    render(a3, v, f, cols_cam, eo, eo + fwd_o, cull=True)
    # crop the camera view to the object
    a3.set_title("from the camera", fontsize=9, color=SLATE, pad=2)
    ang = np.radians(150.0)
    off = eo - rig
    Ry = np.array([[np.cos(ang), 0, np.sin(ang)], [0, 1, 0], [-np.sin(ang), 0, np.cos(ang)]])
    side_eye = rig + Ry @ off
    a3s = fig.add_axes([xs[2] + 0.006, 0.48, pw - 0.012, 0.15])
    render(a3s, v, f, cols_side, side_eye, rig.copy(), cull=True)
    a3s.set_title("same object from the side", fontsize=9, color=SLATE, pad=2)
    W.ptext(over, xs[2], 0.41, [f"Kept groups hold {n_keep:,} triangles; {n_back:,}",
                                f"({100 * n_back / max(n_keep, 1):.0f} %) face away from the camera. Bins",
                                "skip only whole bins facing away. On this",
                                f"path: {float(st145['triangles_per_frame']):,.0f} -> {float(stg['triangles_per_frame']):,.0f} triangles per frame."])
    h3 = [Rectangle((0, 0), 1, 1, fc=C_KEEP), Rectangle((0, 0), 1, 1, fc=C_BACK), Rectangle((0, 0), 1, 1, fc=C_DROP, ec=GREY)]
    W.keep_legend(over, h3, ["kept, faces the camera", "kept, faces away", "dropped by the row"], loc="upper left",
                  bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    # ---- panel 4: cost
    a4 = fig.add_axes([xs[3] + 0.045, 0.50, pw - 0.060, 0.37])
    sizes = ["S10", "S40", "S160"]
    arms = [("obj_frustum", "#94A3B8"), ("t145", "#F4A261"), ("t147_gpu", RUST)]
    x = np.arange(3)
    for j, (a, c) in enumerate(arms):
        vals = [float(gs[s][a]["frame us"]) for s in sizes]
        a4.bar(x + (j - 1) * 0.27, vals, 0.27, color=c)
        for xx, vv in zip(x + (j - 1) * 0.27, vals):
            a4.text(xx, vv * 1.08, f"{vv:.0f}", fontsize=7.5, ha="center", va="bottom", color=DARK)
    a4.set_yscale("log")
    a4.set_ylim(60, 3000)
    a4.set_xticks(x)
    a4.set_xticklabels(["10 objects", "40", "160"], fontsize=9)
    a4.set_ylabel("median frame (us, log)", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    W.ptext(over, xs[3], 0.41, ["One upload of a record per kept object, one",
                                f"compute dispatch ({float(stg['commands_touched_per_frame']):,.0f} bin entries here, "
                                f"{float(stg['commands_nonzero_per_frame']):,.0f}",
                                "drawn), one barrier, then each object's draws.",
                                "Nothing is read back. The bins on the CPU lost."])
    h4 = [Rectangle((0, 0), 1, 1, fc=c) for _a, c in arms]
    W.keep_legend(over, h4, ["per-object frustum culling", "stored table alone (168)", "table + bins, one GPU pass"],
                  loc="upper left", bbox_to_anchor=(xs[3] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1,
                  handlelength=1.2)

    cost = ("Per frame: frustum test and keys on the host, then the GPU pass and the draws, all inside the frame (no "
            "network). Recorded (full run): frames 10 to 24 % faster than per-object frustum culling (0.8995 at 10 "
            "objects, 0.7804 at 40, 0.7649 at 160), more in bigger scenes; it beats the stored table alone only at 160 "
            "objects (0.952) and is 12 % slower at 10 (1.118).")
    source = (f"Source: scene {rel(S['scene_txt'])}, path {rel(S['path_txt'])} (frustum test re-done here, equal to the "
              f"tool's kept objects on all 128 frames of 171's rows); tables {rel(os.path.join(src, 'tables'))}/<mesh>_"
              f"seed1337.tbl read with playground/209_many_copies_shared_cache_timed/scripts/tables168_core.py (winner "
              f"168's key); groups of {names[S['mi'][on]]} re-built with idea 79's rule and checked against "
              f"playground/_output/95_occlusion_mesh_size_tiers/full/07_prepare/{names[S['mi'][on]]}/groups.csv; "
              f"per-frame counts from {rel(os.path.join(P174, '04_timing', 'runs', 'S10_walk_through_mix_1_seed1337.stats.csv'))} "
              f"(path averages); times and gate from {rel(os.path.join(P174, '06_summary', 'gate_summary.md'))}; result "
              f"from winning_ideas/174_scene_table_gpu_bins_pass/GRADUATION.md. Frame picked: the median frame by the "
              f"share of groups the rows keep, among frames with at least 4 kept objects. Approximated: panel 3 marks "
              f"every triangle facing away; the real test drops a normal bin only when its whole cone faces away, so it "
              f"drops fewer. Renders in matplotlib (front faces, painter's order, all triangles).")
    W.bottom(over, cost, source)
    out = os.path.join(W.OUT_DIR, "w174_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
