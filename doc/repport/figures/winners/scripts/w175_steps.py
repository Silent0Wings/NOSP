"""Steps figure for winner 175 (the sun's caster tables and the camera's stored answers used together in one lit frame):
one row of 4 panels, on the real scene S10, the real path mix_1 and the fixed sun of seed 1337.

  (1) the sun pass: every object's sun direction (in its own frame) picks one row of its mesh's sun table (idea 169):
      the groups that can cast a shadow; drawn on the real meshes from above;
  (2) the camera pass: the objects the frustum keeps, each drawing the parts its stored answer keeps (idea 171's onion4
      cache, a network run on the GPU only on a miss);
  (3) both lists per object for this frame: shadow-pass triangles (sun row) and camera-pass triangles (cached list),
      against drawing everything; objects outside the view still cast shadows;
  (4) the whole frame's cost per scene size: the plain pipeline, each winner alone, and both together.

Data (read, never written):
  scene, path  playground/_output/175_scene_combined/full/01_source/S10.scene.txt, S10.mix_1.path.txt (equal to 171's)
  sun          the seed 1337 sun (azimuth 222.391, elevation 51.3306) from playground/175_scene_combined/configs/
               scene_combined.json; sun tables playground/_output/169_scene_shadow_tables/tables/<mesh>.sun.bin (idea
               169's format and its OctaCell key, ported here from nosp_x169_scene_shadow_tables.cpp)
  camera lists playground/_output/171_scene_visibility_caches_fixed/full/02_tool/holes_S10_mix_1_seed1337_onion4.csv
               (idea 171's onion4 arm, the camera arm of comb_a, same scene and path)
  meshes       idea 95's merged meshes; groups re-built with idea 79's rule (w174_steps.py) and checked against
               playground/_output/95_occlusion_mesh_size_tiers/full/07_prepare/<mesh>/groups.csv
  stats        playground/_output/175_scene_combined/full/04_timing/runs/S10_walk_through_mix_1_seed1337.stats.csv
  record       06_summary/gate_summary.md; winning_ideas/175_scene_combined/GRADUATION.md

Writes doc/repport/figures/winners/w175_steps.png (16 x 7 inches, 220 dpi).
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w209_steps as W  # noqa: E402
import w171_steps as T  # noqa: E402
import w174_steps as B  # noqa: E402
from w209_steps import (plt, PolyCollection, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, LINE,  # noqa: E402
                        rel)

P175 = os.path.join(W.REPO, "playground", "_output", "175_scene_combined", "full")
SUN_DIR = os.path.join(W.REPO, "playground", "_output", "169_scene_shadow_tables", "tables")
CFG = os.path.join(W.REPO, "playground", "175_scene_combined", "configs", "scene_combined.json")
OCTA = 16
C_CAST = "#9A3412"
C_NOCAST = "#E5E7EB"
C_CAM = ORANGE


def read_sun(path):
    raw = open(path, "rb").read()
    assert raw[:8] == b"X169SUN1", path
    cells, groups, _sub, _margin = np.frombuffer(raw[8:24], np.int32)
    rows = np.frombuffer(raw[24:], np.uint8).reshape(cells, groups)
    return rows


def octa_cell(d):
    x, y, z = d
    inv = 1.0 / (abs(x) + abs(y) + abs(z))
    px, py = x * inv, y * inv
    if z < 0.0:
        qx = (1.0 - abs(py)) * (1.0 if px >= 0.0 else -1.0)
        qy = (1.0 - abs(px)) * (1.0 if py >= 0.0 else -1.0)
        px, py = qx, qy
    iu = min(max(int(np.floor((px * 0.5 + 0.5) * OCTA)), 0), OCTA - 1)
    iv = min(max(int(np.floor((py * 0.5 + 0.5) * OCTA)), 0), OCTA - 1)
    return iv * OCTA + iu


def sun_dir_at(az, el):
    a, e = np.radians(az), np.radians(el)
    v = np.array([np.cos(e) * np.sin(a), np.sin(e), np.cos(e) * np.cos(a)], np.float32).astype(np.float64)
    return v / np.linalg.norm(v)


def main():
    src = os.path.join(P175, "01_source")
    S = T.load_scene_set(src)
    C = len(S["M"])
    names = S["names"]
    az, el = [float(x) for x in json.load(open(CFG, encoding="utf-8"))["sun_seed_dirs"]["1337"].split(",")]
    sun = sun_dir_at(az, el)
    # per mesh: groups (idea 79) and the sun table
    G = {}
    for k, nm in names.items():
        path = S["mt"][k][0]
        v, f = W.load_obj(os.path.join(W.REPO, path))
        v = v.astype(np.float32)
        group_of, _nrm, _cen = B.build_groups(v, f, B.topology_closed(v, f))
        ref = T.parts_of(nm)
        assert np.array_equal(np.bincount(group_of, minlength=len(ref)), ref), nm
        rows = read_sun(os.path.join(SUN_DIR, f"{nm}.sun.bin"))
        assert rows.shape[1] == len(ref), nm
        G[k] = dict(group_of=group_of, tri=ref, rows=rows)
    print("groups of all 9 meshes match groups.csv; sun tables have the same group count")
    cast = {}
    for o in range(C):
        m = S["mi"][o]
        d = S["M"][o, :3, :3].T @ sun
        cell = octa_cell(d)
        row = G[m]["rows"][cell] == 1
        cast[o] = (cell, row, int(G[m]["tri"][row].sum()), int(row.sum()), len(row))
    sun_tri = sum(c[2] for c in cast.values())
    sun_groups = sum(c[3] for c in cast.values())
    all_tri = sum(int(G[S["mi"][o]]["tri"].sum()) for o in range(C))
    all_groups = sum(c[4] for c in cast.values())
    stats = {r["arm"]: r for r in T.read_rows(os.path.join(P175, "04_timing", "runs",
                                                         "S10_walk_through_mix_1_seed1337.stats.csv"))}
    rec_tri = int(float(stats["comb_a"]["shadow_triangles_per_frame"]))
    rec_groups = int(float(stats["comb_a"]["shadow_groups_per_frame"]))
    print(f"sun rows: {sun_groups} of {all_groups} groups, {sun_tri} of {all_tri} triangles "
          f"(tool stats: {rec_groups} groups, {rec_tri} triangles)")
    assert sun_tri == rec_tri and sun_groups == rec_groups

    # camera lists (onion4) and the frame: the median frame by the camera share, among frames with 4+ kept objects
    rows = T.read_rows(os.path.join(T.P171, "02_tool", "holes_S10_mix_1_seed1337_onion4.csv"))
    by_f = {}
    for r in rows:
        by_f.setdefault(int(r["frame"]), {})[int(r["object"])] = r
    share = []
    for f, rr in by_f.items():
        if len(rr) < 4:
            continue
        whole = sum(int(G[S["mi"][o]]["tri"].sum()) for o in rr)
        share.append((sum(int(r["triangles_drawn"]) for r in rr.values()) / whole, f))
    share.sort()
    fi = share[len(share) // 2][1]
    kept = sorted(by_f[fi])
    assert set(kept) == set(T.kept_by_frustum(S, fi))
    cam_tri = {o: int(by_f[fi][o]["triangles_drawn"]) for o in kept}
    whole_kept = sum(int(G[S["mi"][o]]["tri"].sum()) for o in kept)
    print(f"frame {fi}: kept {kept}, camera triangles {sum(cam_tri.values())} of {whole_kept}")
    gs = T.gate_table_rows(os.path.join(P175, "06_summary", "gate_summary.md"))

    fig, over, xs, pw = W.strip(4)
    W.titles(over, xs, ["1  Sun pass: casters only", "2  Camera pass: cached lists", "3  Two lists per object",
                        "4  The whole lit frame"],
             [f"real scene S10, fixed sun (seed 1337), all {C} objects", f"same scene, camera frame {fi}",
              f"frame {fi}: triangles each pass draws", "frame time, walk-through paths"])

    # ---- panel 1: casters on the real meshes from above
    a1 = fig.add_axes([xs[0] + 0.006, 0.47, pw - 0.012, 0.42])
    for o in range(C):
        m = S["mi"][o]
        path = S["mt"][m][0]
        tri, up, hgt, _n = W.mesh_top(path)
        # mesh_top drops zero-area triangles and sorts: rebuild its index order to colour by group
        v, f = W.load_obj(os.path.join(W.REPO, path))
        Tm = v[f]
        nn = np.linalg.norm(np.cross(Tm[:, 1] - Tm[:, 0], Tm[:, 2] - Tm[:, 0]), axis=1)
        idx = np.flatnonzero(nn > 0)
        idx = idx[np.argsort(Tm[idx][:, :, 1].max(1), kind="stable")]
        castt = cast[o][1][G[m]["group_of"][idx]]
        R, t = S["M"][o, :3, :3], S["M"][o, :3, 3]
        x = R[0, 0] * tri[..., 0] + R[0, 2] * tri[..., 1] + t[0]
        z = R[2, 0] * tri[..., 0] + R[2, 2] * tri[..., 1] + t[2]
        base = np.where(castt[:, None], np.array(W.matplotlib.colors.to_rgb(C_CAST)),
                        np.array(W.matplotlib.colors.to_rgb("#CBD5E1")))
        shade = (0.6 + 0.4 * up)[:, None]
        a1.add_collection(PolyCollection(np.stack([x, z], -1), facecolors=np.clip(base * shade + (1 - shade) * 0.2, 0, 1),
                                         edgecolors="none", antialiased=False, zorder=3))
        a1.text((S["lo"][o][0] + S["hi"][o][0]) / 2, S["hi"][o][2] + 0.4, str(o), fontsize=8.5, color=DARK,
                ha="center", va="bottom", zorder=10)
    T.scene_limits(a1, S, fi)
    xl, yl = a1.get_xlim(), a1.get_ylim()
    sx = np.array([sun[0], sun[2]]) / np.linalg.norm([sun[0], sun[2]])
    c0 = np.array([xl[1] - 1.5, yl[0] + 7.5])
    a1.annotate("", xy=c0, xytext=c0 + sx * 5.0, arrowprops=dict(arrowstyle="-|>", color="#CA8A04", lw=2.0,
                                                                  mutation_scale=14), zorder=11)
    a1.plot(*(c0 + sx * 5.6), marker="o", ms=12, mfc="#FACC15", mec="#CA8A04", zorder=11)
    a1.text(*(c0 + sx * 5.6 + np.array([0, 1.6])), "sun", fontsize=9, ha="center", color=DARK, zorder=11)
    W.ptext(over, xs[0], 0.455, ["Each object turns the sun into its own frame;",
                                 "the direction's cell picks its row: the groups",
                                 f"that can cast. {sun_groups:,} of {all_groups:,} groups, {100 * sun_tri / all_tri:.0f} %",
                                 "of the triangles. Same every frame (fixed sun)."])
    h1 = [Rectangle((0, 0), 1, 1, fc=C_CAST), Rectangle((0, 0), 1, 1, fc="#CBD5E1"),
          Line2D([], [], color="#CA8A04", lw=2, marker=">", ms=6)]
    W.keep_legend(over, h1, ["group drawn into the sun map", "group skipped (no shadow)", "sun direction (from above)"],
                  loc="upper left", bbox_to_anchor=(xs[0] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1,
                  handlelength=1.4)

    # ---- panel 2: camera pass
    a2 = fig.add_axes([xs[1] + 0.006, 0.47, pw - 0.012, 0.42])
    ks = set(kept)
    T.draw_scene_meshes(a2, S, lambda o: C_CAM if o in ks else "#CBD5E1")
    T.cone(a2, S, fi)
    T.scene_limits(a2, S, fi)
    for o in range(C):
        lab = f"{o}: {100 * cam_tri[o] / G[S['mi'][o]]['tri'].sum():.0f} %" if o in ks else str(o)
        a2.text((S["lo"][o][0] + S["hi"][o][0]) / 2, S["hi"][o][2] + 0.4, lab, fontsize=8.5,
                color=DARK if o in ks else GREY, ha="center", va="bottom", zorder=10)
    tot_cam = sum(cam_tri.values())
    W.ptext(over, xs[1], 0.455, [f"{len(kept)} objects in the cone. Each draws the parts",
                                 "its stored answer keeps (label: % of its mesh);",
                                 f"together {tot_cam:,} of {whole_kept:,} triangles. A miss",
                                 "runs the network on the GPU (0.125 a frame)."])
    h2 = [Rectangle((0, 0), 1, 1, fc=C_CAM), Rectangle((0, 0), 1, 1, fc="#CBD5E1"),
          Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=8)]
    W.keep_legend(over, h2, ["in view: draws its cached list", "outside the view", "camera (cone 45 deg)"],
                  loc="upper left", bbox_to_anchor=(xs[1] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1,
                  handlelength=1.2)

    # ---- panel 3: both lists per object
    a3 = fig.add_axes([xs[2] + 0.050, 0.50, pw - 0.065, 0.37])
    x = np.arange(C)
    whole = np.array([G[S["mi"][o]]["tri"].sum() for o in range(C)]) / 1000.0
    sunv = np.array([cast[o][2] for o in range(C)]) / 1000.0
    camv = np.array([cam_tri.get(o, 0) for o in range(C)]) / 1000.0
    a3.bar(x - 0.2, whole, 0.4, color="white", edgecolor=GREY, lw=1.0)
    a3.bar(x - 0.2, sunv, 0.4, color=C_CAST)
    a3.bar(x + 0.2, np.where([o in ks for o in range(C)], whole, 0), 0.4, color="white", edgecolor=GREY, lw=1.0)
    a3.bar(x + 0.2, camv, 0.4, color=C_CAM)
    a3.set_xticks(x)
    a3.set_xticklabels([str(o) for o in range(C)], fontsize=9)
    a3.set_xlabel("object (left bar: sun pass, right bar: camera pass)", fontsize=9, color=SLATE)
    a3.set_ylabel("thousand triangles", fontsize=9, color=SLATE)
    a3.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a3.spines[s_].set_visible(False)
    out_cast = [o for o in range(C) if o not in ks and cast[o][2] > 0]
    W.ptext(over, xs[2], 0.41, ["The two lists are independent: objects",
                                f"{', '.join(map(str, out_cast))} are out of view but still cast shadows",
                                f"into the view. Plain pipeline: {all_tri / 1e6:.2f} M sun + {whole_kept / 1e6:.2f} M",
                                f"camera; combined: {sun_tri / 1e6:.2f} M + {tot_cam / 1e6:.2f} M triangles."])
    h3 = [Rectangle((0, 0), 1, 1, fc=C_CAST), Rectangle((0, 0), 1, 1, fc=C_CAM),
          Rectangle((0, 0), 1, 1, fc="white", ec=GREY)]
    W.keep_legend(over, h3, ["sun pass: its sun row", "camera pass: its cached list", "whole mesh (plain pipeline)"],
                  loc="upper left", bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1,
                  handlelength=1.2)

    # ---- panel 4: cost
    a4 = fig.add_axes([xs[3] + 0.045, 0.50, pw - 0.060, 0.37])
    sizes = ["S10", "S40", "S160"]
    arms = [("plain", "#94A3B8"), ("only_169", "#FDBA74"), ("only_171", "#F4A261"), ("comb_a", RUST)]
    xx = np.arange(3)
    for j, (a, c) in enumerate(arms):
        vals = [float(gs[s][a]["frame us"]) for s in sizes]
        a4.bar(xx + (j - 1.5) * 0.2, vals, 0.2, color=c)
    for k, s in enumerate(sizes):
        r = float(gs[s]["comb_a"]["vs plain"])
        a4.text(xx[k] + 0.3, float(gs[s]["comb_a"]["frame us"]) * 1.15, f"{r:.2f}", fontsize=8.5, ha="center",
                color=RUST, fontweight="bold")
    a4.set_yscale("log")
    a4.set_ylim(150, 10000)
    a4.set_xticks(xx)
    a4.set_xticklabels(["10 objects", "40", "160"], fontsize=9)
    a4.set_ylabel("median whole frame (us, log)", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    W.ptext(over, xs[3], 0.41, ["Both passes, every cost inside. Together",
                                "beats each part alone at every size (e.g. 20",
                                "to 23 % shorter than the camera cache alone).",
                                "Bold: combined over plain, median."])
    h4 = [Rectangle((0, 0), 1, 1, fc=c) for _a, c in arms]
    W.keep_legend(over, h4, ["plain pipeline", "sun tables only (169)", "camera cache only (171)", "both (comb_a)"],
                  loc="upper left", bbox_to_anchor=(xs[3] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2,
                  handlelength=1.2, columnspacing=0.8)

    cost = ("Per frame: sun pass (one row lookup per object, its casters into a 4096 depth map) + shaded camera pass "
            "(171's cache per object, network on the GPU on a miss), every cost inside. Recorded (full run): the whole "
            "frame about 30 % faster than the plain pipeline at the worst scene size (0.6998); only one fixed sun per "
            "seed, and the shadow settings are not tuned.")
    source = (f"Source: scene {rel(S['scene_txt'])}, path {rel(S['path_txt'])}; sun of seed 1337 ({az}, {el}) from "
              f"{rel(CFG)}; sun tables {rel(SUN_DIR)}/<mesh>.sun.bin read with idea 169's format and OctaCell (ported "
              f"from playground/169_scene_shadow_tables/cpp/src/nosp_x169_scene_shadow_tables.cpp), the frame's sum "
              f"({sun_groups:,} groups, {sun_tri:,} triangles) equal to the tool's stats in {rel(os.path.join(P175, '04_timing', 'runs', 'S10_walk_through_mix_1_seed1337.stats.csv'))}; "
              f"groups re-built with idea 79's rule and checked against idea 95's groups.csv for all 9 meshes; camera "
              f"lists from {rel(os.path.join(T.P171, '02_tool', 'holes_S10_mix_1_seed1337_onion4.csv'))} (171's onion4, "
              f"the camera arm of comb_a); times from {rel(os.path.join(P175, '06_summary', 'gate_summary.md'))}; result "
              f"from winning_ideas/175_scene_combined/GRADUATION.md. Frame picked: the median frame by the camera "
              f"triangle share among frames with at least 4 kept objects. Meshes drawn from above with all triangles; "
              f"the sun arrow shows its direction on the ground only (its height, {el:.0f} degrees, is not drawn).")
    W.bottom(over, cost, source)
    out = os.path.join(W.OUT_DIR, "w175_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
