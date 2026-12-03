"""Steps figure for winner 171 (scene visibility caches, fixed): one row of 4 panels, on the real scene S10 (10 objects of
nine meshes), the real camera path mix_1 and the tool's own per-object rows.

  (1) the scene from above with every object's real mesh, the camera of one frame and its view cone: per-object frustum
      culling keeps the objects in the cone and draws them whole;
  (2) the camera moved into each kept object's own frame: the direction and distance that pick its stored answer;
  (3) reuse or ask, over the 128 frames of the hole pass (empty caches at frame 0): per object, the frames where its list
      stayed the same (a stored answer reused) and where it changed (a new network answer);
  (4) the frame drawn: per kept object, the parts its stored list draws against the whole mesh and the exact visible parts.

Arm shown: v3 (idea 149's table, the arm with the best gate number, 0.6675 of per-object frustum culling).

Data (read, never written):
  scene, path playground/_output/171_scene_visibility_caches_fixed/full/01_source/S10.scene.txt, S10.mix_1.path.txt
  meshes      the same folder's meshes_seed1337.txt (rig centre, unit radius) and idea 95's merged meshes
              (playground/_output/95_occlusion_mesh_size_tiers/full/04_merge/*.obj); parts per mesh from 07_prepare/*/groups.csv;
              mesh radius from playground/_output/166_real_scene_harness/scene_build/S10.json
  rows        playground/_output/171_scene_visibility_caches_fixed/full/02_tool/holes_S10_mix_1_seed1337_v3.csv (per frame
              and kept object: distance, elevation, visible parts, parts drawn, wrongly hidden parts)
  stats       playground/_output/171_scene_visibility_caches_fixed/full/04_timing/runs/S10_walk_through_mix_1_seed1337.stats.csv
  record      06_summary/gate_summary.md (walk-through table, gate table); winning_ideas/171_scene_visibility_caches_fixed

This file also holds the scene helpers that w174_steps.py and w175_steps.py import.
Writes doc/repport/figures/winners/w171_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w209_steps as W  # noqa: E402
from w209_steps import (plt, PolyCollection, Rectangle, Polygon, Line2D, ORANGE, LIGHT, RUST, SLATE, GREY, DARK,  # noqa: E402
                        GREEN, RED, LINE, PALE, SKY, rel)

P171 = os.path.join(W.REPO, "playground", "_output", "171_scene_visibility_caches_fixed", "full")
P95 = os.path.join(W.REPO, "playground", "_output", "95_occlusion_mesh_size_tiers", "full")
TIER_COL = {"T100k": "#F4A261", "T250k": "#E8701A", "T500k": "#9A3412"}
C_REUSE = GREEN
C_ASK = ORANGE


# ---------------------------------------------------------------- scene helpers (used by 171, 174, 175) --------------
def read_rows(p):
    with open(p, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return list(csv.DictReader(lines))


def mesh_table(path):
    """index -> (mesh path, rig centre, unit radius) from a tool's mesh table text."""
    out = {}
    for ln in open(path, encoding="utf-8"):
        if ln.startswith("#") or not ln.strip():
            continue
        t = ln.split()
        out[int(t[0])] = (t[1], np.array([float(x) for x in t[3:6]]), float(t[6]))
    return out


def name_of(path):
    return os.path.splitext(os.path.basename(path))[0]


def parts_of(name):
    rows = read_rows(os.path.join(P95, "07_prepare", name, "groups.csv"))
    return np.array([int(r["triangles"]) for r in rows])


def load_scene_set(src_dir, size="S10", path="mix_1", seed=1337, mt_file=None):
    scene_txt = os.path.join(src_dir, f"{size}.scene.txt")
    path_txt = os.path.join(src_dir, f"{size}.{path}.path.txt")
    _meshes, mi, M, lo, hi = W.load_scene(scene_txt)
    mt = mesh_table(mt_file or os.path.join(src_dir, f"meshes_seed{seed}.txt"))
    rows = np.loadtxt(path_txt, ndmin=2)
    pool = W.mesh_pool()
    names = {k: name_of(v[0]) for k, v in mt.items()}
    return dict(scene_txt=scene_txt, path_txt=path_txt, mi=mi, M=M, lo=lo, hi=hi, mt=mt, rows=rows, names=names,
                pool=pool)


def eye_obj(S, o, f):
    e = S["rows"][f, :3]
    return S["M"][o, :3, :3].T @ (e - S["M"][o, :3, 3])


def kept_by_frustum(S, f):
    """Per-object frustum test on the world box (the tool's obj_frustum, 45 degrees, aspect 1): kept object ids."""
    eye = S["rows"][f, :3]
    fwd = S["rows"][f, 3:6] / np.linalg.norm(S["rows"][f, 3:6])
    right = np.cross(fwd, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    t = np.tan(np.radians(22.5))
    planes = [(fwd + right / t), (fwd - right / t), (fwd + up / t), (fwd - up / t)]
    kept = []
    for o in range(len(S["M"])):
        lo, hi = S["lo"][o], S["hi"][o]
        ok = True
        for n in planes:
            n = np.array([n[0] * 0 + np.dot(n, [1, 0, 0]), np.dot(n, [0, 1, 0]), np.dot(n, [0, 0, 1])])
            p = np.where(n >= 0, hi, lo)  # the box corner farthest along the plane normal
            if np.dot(n, p - eye) < 0:
                ok = False
                break
        if ok:
            kept.append(o)
    return kept


def draw_scene_meshes(ax, S, colour_of, alpha_of=None, z0=3):
    """Top view (x, z) of every object's real mesh at its place (all triangles, painter's order by height)."""
    for o in range(len(S["M"])):
        path = S["mt"][S["mi"][o]][0]
        tri, up, hgt, _n = W.mesh_top(path)
        R, t = S["M"][o, :3, :3], S["M"][o, :3, 3]
        x = R[0, 0] * tri[..., 0] + R[0, 2] * tri[..., 1] + t[0]
        z = R[2, 0] * tri[..., 0] + R[2, 2] * tri[..., 1] + t[2]
        P = np.stack([x, z], -1)
        h = (hgt - hgt.min()) / max(np.ptp(hgt), 1e-9)
        shade = (0.55 + 0.30 * up + 0.15 * h)[:, None]
        base = np.asarray(W.matplotlib.colors.to_rgb(colour_of(o)))[None]
        col = np.clip(base * shade + (1 - shade) * 0.15, 0, 1)
        a = 1.0 if alpha_of is None else alpha_of(o)
        ax.add_collection(PolyCollection(P, facecolors=col, edgecolors="none", antialiased=False, zorder=z0,
                                         alpha=a))


def cone(ax, S, f, L=200.0, lw=1.0):
    eye = S["rows"][f, :3]
    vd = S["rows"][f, 3:6]
    a0 = np.arctan2(vd[2], vd[0])
    pts = [eye[[0, 2]]] + [eye[[0, 2]] + L * np.array([np.cos(a0 + s * np.radians(W.HALF_FOV)),
                                                       np.sin(a0 + s * np.radians(W.HALF_FOV))]) for s in (-1, 1)]
    ax.add_patch(Polygon(pts, closed=True, fc=SKY, ec=SKY, alpha=0.12, lw=0.8, zorder=0))
    for k in (1, 2):
        ax.plot([pts[0][0], pts[k][0]], [pts[0][1], pts[k][1]], color=SKY, lw=lw, alpha=0.8, zorder=1)
    ax.plot([eye[0]], [eye[2]], marker="o", ms=9, mfc=DARK, mec="white", mew=1.5, zorder=9)
    ax.annotate("", xy=eye[[0, 2]] + vd[[0, 2]] / np.linalg.norm(vd[[0, 2]]) * 4.0, xytext=eye[[0, 2]],
                arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.4, mutation_scale=11), zorder=9)


def scene_limits(ax, S, f, pad=2.5):
    xy = np.concatenate([S["lo"][:, [0, 2]], S["hi"][:, [0, 2]], S["rows"][f:f + 1, [0, 2]]])
    a, b = xy.min(0) - pad, xy.max(0) + pad
    ax.set_xlim(a[0], b[0])
    ax.set_ylim(a[1], b[1])
    ax.set_aspect("equal")
    ax.axis("off")


def tier_of(name):
    return name.split("_")[0]


def obj_thumb(ax, S, o, f, colour, label=True, fs=8.5):
    """One object in its own frame from above: its real mesh, and an arrow from the rig centre towards the camera."""
    path, rig, unit = S["mt"][S["mi"][o]]
    tri = W.mesh_top(path)[0].reshape(-1, 2)
    c = np.array([rig[0], rig[2]])
    ext = np.abs(tri - c).max() * 1.08
    ax.set_xlim(-ext * 1.9, ext * 1.9)
    ax.set_ylim(-ext * 1.9, ext * 1.9)
    ax.set_aspect("equal")
    ax.axis("off")
    W.draw_mesh_top(ax, path, (0, 0), 1.0, colour, rig=rig)
    eo = eye_obj(S, o, f) - rig
    d2 = np.array([eo[0], eo[2]])
    d2 /= np.linalg.norm(d2)
    ax.annotate("", xy=d2 * ext * 1.85, xytext=d2 * ext * 1.05,
                arrowprops=dict(arrowstyle="<|-", color=DARK, lw=1.3, mutation_scale=10), zorder=9)
    ax.add_patch(plt.Circle(d2 * ext * 1.85, ext * 0.09, fc=DARK, ec="white", zorder=10))
    return eo


def gate_table_rows(md_path, section="### walk_through"):
    """size -> arm -> {'frame': us, ...} from a gate summary's walk-through table."""
    out = {}
    txt = open(md_path, encoding="utf-8").read()
    part = txt.split(section, 1)[1].split("\n### ", 1)[0]
    head = None
    for ln in part.splitlines():
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if cells[0] == "size":
            head = cells
            continue
        if head is None or cells[0].startswith("---"):
            continue
        out.setdefault(cells[0], {})[cells[1]] = dict(zip(head, cells))
    return out


# ---------------------------------------------------------------- 171's figure --------------------------------------
def main():
    S = load_scene_set(os.path.join(P171, "01_source"))
    rows = read_rows(os.path.join(P171, "02_tool", "holes_S10_mix_1_seed1337_v3.csv"))
    F = 1 + max(int(r["frame"]) for r in rows)
    C = len(S["M"])
    by_f = {}
    for r in rows:
        by_f.setdefault(int(r["frame"]), {})[int(r["object"])] = r
    # check the object-frame eyes against the tool's distance and elevation
    radius = {n: float(S["pool"][n]["radius"]) for n in S["names"].values()}
    err = 0.0
    for r in rows[:200]:
        o, f = int(r["object"]), int(r["frame"])
        path, rig, unit = S["mt"][S["mi"][o]]
        d = eye_obj(S, o, f) - rig
        err = max(err, abs(np.linalg.norm(d) / radius[name_of(path)] - float(r["distance_radii"])))
    assert err < 1e-3, err
    # reuse or ask per object and frame: the list changed (parts and triangles drawn) = a new answer
    state = np.zeros((C, F), int)  # 0 not kept, 1 reused, 2 new answer
    prev = {}
    for f in range(F):
        for o, r in by_f.get(f, {}).items():
            sig = (int(r["parts_drawn"]), int(r["triangles_drawn"]))
            state[o, f] = 1 if prev.get(o) == sig else 2
            prev[o] = sig
    asks = int((state == 2).sum())
    stats = {r["arm"]: r for r in read_rows(os.path.join(P171, "04_timing", "runs",
                                                         "S10_walk_through_mix_1_seed1337.stats.csv"))}
    runs_stats = float(stats["v3"]["network_runs_per_frame"]) * 128
    print(f"{F} frames; lists changed {asks} times (stats pass: {runs_stats:.0f} network runs over 128 frames)")
    # the frame: the median frame by the share of triangles the lists draw (frames with at least 4 kept objects)
    share = []
    for f in range(F):
        rr = by_f.get(f, {})
        if len(rr) < 4:
            continue
        whole = sum(int(parts_of(S["names"][S["mi"][o]]).sum()) for o in rr)
        share.append((sum(int(r["triangles_drawn"]) for r in rr.values()) / whole, f))
    share.sort()
    fi = share[len(share) // 2][1]
    kept = sorted(by_f[fi])
    print(f"frame {fi}: kept {kept}")
    fr_rows = by_f[fi]
    tri_whole = {o: int(parts_of(S["names"][S["mi"][o]]).sum()) for o in range(C)}
    whole_kept = sum(tri_whole[o] for o in kept)
    list_kept = sum(int(fr_rows[o]["triangles_drawn"]) for o in kept)
    G = {o: len(parts_of(S["names"][S["mi"][o]])) for o in kept}
    gs = gate_table_rows(os.path.join(P171, "06_summary", "gate_summary.md"))

    fig, over, xs, pw = W.strip(4)
    W.titles(over, xs, ["1  Objects in the view", "2  Camera into each object", "3  Reuse the list, or ask",
                        "4  Draw each object's list"],
             [f"real scene S10: {C} objects, 9 meshes, frame {fi}", "each kept object in its own frame, from above",
              f"{F} frames from empty caches, arm v3", f"frame {fi}: parts per kept object"])

    # ---- panel 1
    a1 = fig.add_axes([xs[0] + 0.006, 0.47, pw - 0.012, 0.42])
    ks = set(kept)
    draw_scene_meshes(a1, S, lambda o: TIER_COL[tier_of(S["names"][S["mi"][o]])] if o in ks else "#CBD5E1")
    cone(a1, S, fi)
    scene_limits(a1, S, fi)
    for o in range(C):
        c = (S["lo"][o] + S["hi"][o]) / 2
        a1.text(c[0], S["hi"][o][2] + 0.4, str(o), fontsize=8.5, color=DARK if o in ks else GREY, ha="center",
                va="bottom", zorder=10)
    W.ptext(over, xs[0], 0.455, [f"Per-object frustum culling keeps {len(kept)} of {C}",
                                 f"objects and draws them whole: {whole_kept:,}",
                                 "triangles. Draw-everything: 2,258,561."])
    h1 = [Rectangle((0, 0), 1, 1, fc=TIER_COL[t]) for t in ("T100k", "T250k", "T500k")] + \
         [Rectangle((0, 0), 1, 1, fc="#CBD5E1"), Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=8)]
    W.keep_legend(over, h1, ["kept, T100k mesh", "kept, T250k mesh", "kept, T500k mesh", "outside the cone",
                             "camera (cone 45 deg)"], loc="upper left", bbox_to_anchor=(xs[0] + 0.004, 0.355),
                  fontsize=9, frameon=False, ncol=2, handlelength=1.2, columnspacing=0.8)

    # ---- panel 2: per object, its own frame
    n = len(kept)
    cols = 3
    rws = int(np.ceil(n / cols))
    gw = (pw - 0.016) / cols
    gh = 0.43 / rws
    for j, o in enumerate(kept):
        r_, c_ = divmod(j, cols)
        ax = fig.add_axes([xs[1] + 0.008 + c_ * gw, 0.875 - (r_ + 1) * gh + 0.03, gw, gh - 0.03])
        nm = S["names"][S["mi"][o]]
        obj_thumb(ax, S, o, fi, TIER_COL[tier_of(nm)])
        rr = fr_rows[o]
        over.text(xs[1] + 0.008 + c_ * gw + gw / 2, 0.875 - (r_ + 1) * gh + 0.028,
                  f"{o}: {nm}\n{float(rr['distance_radii']):.1f} radii, {float(rr['elevation_deg']):.0f} deg",
                  fontsize=8, color=DARK, ha="center", va="top")
    W.ptext(over, xs[1], 0.41, ["The camera is moved into each object's",
                                "frame (turned and shifted back). Its direction",
                                "and distance pick the stored answer; the mesh's",
                                "network and table are shared, read only."])
    h2 = [Line2D([], [], marker="o", ls="-", color=DARK, mfc=DARK, mec="white", ms=7)]
    W.keep_legend(over, h2, ["direction of the camera, seen by the object"], loc="upper left",
                  bbox_to_anchor=(xs[1] + 0.004, 0.32), fontsize=9, frameon=False, handlelength=1.6)

    # ---- panel 3: raster
    a3 = fig.add_axes([xs[2] + 0.045, 0.50, pw - 0.060, 0.37])
    img = np.ones((C, F, 3))
    img[state == 1] = W.matplotlib.colors.to_rgb(C_REUSE)
    img[state == 2] = W.matplotlib.colors.to_rgb(C_ASK)
    a3.imshow(img, aspect="auto", interpolation="nearest", extent=(-0.5, F - 0.5, C - 0.5, -0.5))
    a3.axvline(fi, color=DARK, lw=1.0, ls=(0, (3, 2)))
    a3.set_yticks(range(C))
    a3.set_yticklabels([f"{o} {S['names'][S['mi'][o]]}" for o in range(C)], fontsize=8)
    a3.set_xlabel("frame of path mix_1", fontsize=9, color=SLATE)
    a3.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in a3.spines.values():
        s_.set_color(LINE)
    kept_frames = int((state > 0).sum())
    W.ptext(over, xs[2], 0.41, [f"{kept_frames} object-frames in view; the list",
                                f"changed {asks} times (a new answer from the",
                                f"network on the GPU, {asks / F:.2f} per frame) and was",
                                f"reused {kept_frames - asks} times. Stats pass: {runs_stats:.0f} runs."])
    h3 = [Rectangle((0, 0), 1, 1, fc=C_REUSE), Rectangle((0, 0), 1, 1, fc=C_ASK),
          Rectangle((0, 0), 1, 1, fc="white", ec=LINE)]
    W.keep_legend(over, h3, ["same list: stored answer", "list changed: asked", "not in view"], loc="upper left",
                  bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    # ---- panel 4: parts per kept object
    a4 = fig.add_axes([xs[3] + 0.045, 0.50, pw - 0.060, 0.37])
    x = np.arange(n)
    whole_p = np.array([G[o] for o in kept])
    drawn = np.array([int(fr_rows[o]["parts_drawn"]) for o in kept])
    vis = np.array([int(fr_rows[o]["visible_parts"]) for o in kept])
    wrong = np.array([int(fr_rows[o]["wrongly_hidden_parts"]) for o in kept])
    a4.bar(x - 0.27, whole_p, 0.27, color="#CBD5E1", label="whole mesh")
    a4.bar(x, drawn, 0.27, color=ORANGE)
    a4.bar(x + 0.27, vis, 0.27, color=GREEN)
    a4.bar(x + 0.27, wrong, 0.27, bottom=vis - wrong, color=RED)
    a4.set_xticks(x)
    a4.set_xticklabels([str(o) for o in kept], fontsize=9)
    a4.set_xlabel("kept object (meshes as in panel 3)", fontsize=9, color=SLATE)
    a4.set_ylabel("parts (64 triangles each)", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    W.ptext(over, xs[3], 0.41, [f"The lists draw {list_kept:,} triangles instead of",
                                f"{whole_kept:,} ({100 * list_kept / whole_kept:.0f} %). Of {int(vis.sum())} visible parts,",
                                f"{int(wrong.sum())} are wrongly hidden this frame (v3 on",
                                "this path: 4.0 % of parts, 0.39 % of pixels)."])
    h4 = [Rectangle((0, 0), 1, 1, fc="#CBD5E1"), Rectangle((0, 0), 1, 1, fc=ORANGE),
          Rectangle((0, 0), 1, 1, fc=GREEN), Rectangle((0, 0), 1, 1, fc=RED)]
    W.keep_legend(over, h4, ["whole mesh", "stored list", "visible (exact)", "wrongly hidden"], loc="upper left", bbox_to_anchor=(xs[3] + 0.004, 0.32),
                  fontsize=9, frameon=False, ncol=2, handlelength=1.2, columnspacing=0.6)

    g = {s: gs[s] for s in ("S10", "S40", "S160")}
    cost = (f"Per frame (walk-through paths, median frame): v3 {g['S10']['v3']['frame us']} / {g['S40']['v3']['frame us']} / "
            f"{g['S160']['v3']['frame us']} us against per-object frustum culling {g['S10']['obj_frustum']['frame us']} / "
            f"{g['S40']['obj_frustum']['frame us']} / {g['S160']['obj_frustum']['frame us']} us at 10 / 40 / 160 objects "
            f"(network on the GPU on a miss, cache upkeep on the host, all inside the frame). Recorded (full run "
            f"2026-11-19): frames about 31 to 33 % faster than per-object frustum culling (v2 0.6864, v3 0.6675 at the "
            f"worst size); a few parts are wrongly hidden.")
    source = (f"Source: scene {rel(S['scene_txt'])} and path {rel(S['path_txt'])}; meshes and their rig and unit from "
              f"{rel(os.path.join(P171, '01_source', 'meshes_seed1337.txt'))} (idea 95's merged meshes, all triangles drawn "
              f"from above); parts per mesh from {rel(os.path.join(P95, '07_prepare'))}/<mesh>/groups.csv; per-object rows "
              f"from {rel(os.path.join(P171, '02_tool', 'holes_S10_mix_1_seed1337_v3.csv'))} (object-frame eyes recomputed "
              f"here and checked against its distances); network runs from 04_timing/runs/S10_walk_through_mix_1_seed1337."
              f"stats.csv; times and gate from {rel(os.path.join(P171, '06_summary', 'gate_summary.md'))}; result from "
              f"winning_ideas/171_scene_visibility_caches_fixed/README.md and doc/repport/ideas_book/insert_headlines.py. "
              f"Frame picked: the median frame by the share of triangles the lists draw, among frames with at least 4 kept "
              f"objects. Approximated: panel 3 counts a new answer when an object's drawn parts and triangles change "
              f"(a new answer with the same counts would be missed). Camera direction arrows in panel 2 are drawn at a "
              f"fixed length (not to scale).")
    W.bottom(over, cost, source)
    out = os.path.join(W.OUT_DIR, "w171_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
