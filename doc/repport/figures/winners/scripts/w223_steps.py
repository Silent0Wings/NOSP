"""Steps figure for winner 223 (shadow rays with the learned surface, statues up to 1.1 million triangles): one row of
4 panels, one state of the method each, on the real Stanford Dragon (dragon_res1), winner 183's trained surface (seed
1337), one fresh camera of the timed set and its first light (3 statue radii away).

  (1) the tool's own picture with plain any-hit shadow rays: every lit point walks the triangle tree;
  (2) the light used as a camera: the surface scores every cell from the light, cells below tau are hidden from it;
  (3) the camera's picture: points on hidden cells get "shadow" without a walk, the rest walk as before;
  (4) the tool's picture with the surface, its difference against the exact answer, and the frame time by part.

Data (read, never written):
  mesh      external/3d/dragon_res1.obj.txt (871,414 triangles)
  cells     the engine's TriangleClusterSet rule (w183_steps.py) checked against
            playground/_output/183_curved_occlusion_statues/full/04_labels/dragon_res1/held_units.bin
  surface   winning_ideas/_output/183_curved_occlusion_statues/full/06_train/dragon_res1/seed1337/atlas.x179f.bin, scored
            with idea 179's field_core.py at the light's position (the tool's rule: a cell below tau is hidden)
  views     playground/_output/223_shadow_rays_small_statues/full/04_views/views_fill_dragon_res1.csv, lights_dragon_res1.csv
  pictures  winning_ideas/_output/223_shadow_rays_small_statues/full/09_shots/dragon_res1/v1_on_range_*.png (the tool's)
  counts    winning_ideas/_output/223_shadow_rays_small_statues/full/06_verify/dragon_res1/verify/seed1337/verify.csv
  timing    winning_ideas/_output/223_shadow_rays_small_statues/full/07_timing/dragon_res1/fill/seed1337/time.csv
  record    winning_ideas/223_shadow_rays_small_statues/GRADUATION.md and full/11_summary/summary.md
Writes doc/repport/figures/winners/w223_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w183_steps as B  # noqa: E402  (helpers only; its main() is not run)
from w183_steps import (REPO, FC, ORANGE, RUST, SLATE, GREY, DARK, GREEN, KEPT, FS_SMALL, Rectangle,  # noqa: E402
                        rel, rgb)
import matplotlib  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402

MESH, SEED, VIEWS_SHOT = "dragon_res1", 1337, 3
W183 = os.path.join(REPO, "winning_ideas", "_output", "183_curved_occlusion_statues", "full")
LAB = os.path.join(REPO, "playground", "_output", "183_curved_occlusion_statues", "full", "04_labels")
W223 = os.path.join(REPO, "winning_ideas", "_output", "223_shadow_rays_small_statues", "full")
V223 = os.path.join(REPO, "playground", "_output", "223_shadow_rays_small_statues", "full", "04_views")
SHOTS = os.path.join(W223, "09_shots", MESH)
VERIFY = os.path.join(W223, "06_verify", MESH, "verify", f"seed{SEED}", "verify.csv")
TIME = os.path.join(W223, "07_timing", MESH, "fill", f"seed{SEED}", "time.csv")
HIDDEN_C, WALK_C, AWAY_C = ORANGE, "#475569", "#E2E8F0"


def id_buffer_rect(xy, z, tri_ids, extent, wpx, hpx):
    fig = plt.figure(figsize=(wpx / 100, hpx / 100), dpi=100)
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


def read_csv(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def frame_parts(rows, view):
    """Median per frame (microseconds) of host, scoring pass and shadow dispatch, per arm, over the 20 rounds."""
    out = {}
    for arm in ("any_hit", "surface"):
        r = [x for x in rows if int(x["view"]) == view and x["arm"] == arm and x["set"] == "on_range"]
        out[arm] = {k: float(np.median([float(x[k]) for x in r])) for k in ("cpu_us", "gpu_score_us", "gpu_shadow_us")}
        out[arm]["total"] = float(np.median([float(x["cpu_us"]) + float(x["gpu_score_us"]) + float(x["gpu_shadow_us"])
                                             for x in r]))
    return out


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w223_steps.png"))
    mesh_file = os.path.join(REPO, "external", "3d", f"{MESH}.obj.txt")
    info_txt = open(os.path.join(W183, "03_tool", "info", f"{MESH}.log"), encoding="utf-8").read()
    info = json.loads(info_txt[info_txt.index("{"):])
    rig, unit = info["rig"], info["unit"]
    model_path = os.path.join(W183, "06_train", MESH, f"seed{SEED}", "atlas.x179f.bin")
    model = FC.read_field(Path(model_path))
    units = np.fromfile(os.path.join(LAB, MESH, "held_units.bin"), FC.UNIT_DTYPE)
    U = len(units)
    trows = read_csv(TIME)
    # the view: of the 3 views the tool took pictures of, the one with the median surface / any_hit frame ratio
    parts = {v: frame_parts(trows, v) for v in range(VIEWS_SHOT)}
    ratio = {v: parts[v]["surface"]["total"] / parts[v]["any_hit"]["total"] for v in parts}
    vi = sorted(ratio, key=ratio.get)[1]
    pv = parts[vi]
    print("frame ratios of the shot views", ratio, "picked", vi, pv)
    shots = read_csv(os.path.join(SHOTS, "shots.csv"))
    light_row = int([s for s in shots if int(s["view"]) == vi and s["arm"] == "any_hit"][0]["light"])
    wrong_px = int([s for s in shots if int(s["view"]) == vi and s["arm"] == "surface" and s["kind"] == "difference"][0]
                   ["wrong_pixels"])
    views = read_csv(os.path.join(V223, f"views_fill_{MESH}.csv"))
    lights = read_csv(os.path.join(V223, f"lights_{MESH}.csv"))
    vrow = views[vi]
    lrow = lights[light_row]
    assert int(lrow["view"]) == vi and lrow["set"] == "on_range"
    eye = np.array([float(vrow[k]) for k in ("px", "py", "pz")])
    target = np.array([float(vrow[k]) for k in ("tx", "ty", "tz")])
    up = np.array([float(vrow[k]) for k in ("ux", "uy", "uz")])
    fovy = float(vrow["fovy"])
    lpos = np.array([float(lrow[k]) for k in ("px", "py", "pz")])
    ver = read_csv(VERIFY)
    vv = {r["arm"]: r for r in ver if int(r["view"]) == vi and int(r["light"]) == light_row}
    ver_frame = {a: {k: sum(int(r[k]) for r in ver if int(r["view"]) == vi and r["arm"] == a)
                     for k in ("rays", "declared", "exact_shadow", "wrong_shadow")} for a in ("surface", "best_possible")}
    print("this light", vv["surface"], "frame", ver_frame)

    # the surface seen from the light
    xn = FC.normalized_points(units["centroid"], rig, unit)
    ca, sa = FC.unit_table(xn, model.rff)
    f_light = model.scores_for(lpos[None, :], xn, ca, sa)[0]
    hidden = f_light < model.tau
    om, rho = FC.view_terms(lpos[None, :], rig, unit)
    inside = FC.inside_shells(float(rho[0]), model.rho_min, model.rho_max)
    print(f"light at {float(np.exp(rho[0])):.2f} radii, inside shells {inside}; cells hidden {int(hidden.sum())} of {U}")

    v, f = B.load_obj(mesh_file)
    unit_of, cent = B.cluster_units(v, f)
    err = B.check_units(unit_of, cent, units)
    ntri = len(f)
    print(f"cells re-built: {U}, centroid gap {err:.1e}")
    scene = B.Scene(v, f, fovy)
    all_tri = np.ones(ntri, bool)
    # (2) from the light, looking at the statue's centre (45 degree field of view, as the field's views)
    lbasis = B.look_at(lpos, np.asarray(rig, float), up)
    scene_l = B.Scene(v, f, 45.0)
    scene_l.T, scene_l.nrm, scene_l.cen = scene.T, scene.nrm, scene.cen
    tid_l, _ = scene_l.render(lpos, lbasis, all_tri, px=620)
    Ll = scene_l.light(lbasis)
    col2 = np.where(hidden[unit_of][:, None], rgb("#94A3B8"), rgb(KEPT))
    img2 = B.compose(tid_l, col2, Ll, unit_of, DARK, 0.15)
    side_eye = B.turned_eye(lpos, np.asarray(rig, float), up, 100.0)
    sbasis = B.look_at(side_eye, np.asarray(rig, float), up)
    tid_s, _ = scene_l.render(side_eye, sbasis, all_tri, px=620)
    img2s = B.compose(tid_s, col2, scene_l.light(sbasis), unit_of, DARK, 0.15)
    # (3) from the camera, the tool's frame (16:9, the fitted field of view)
    basis = B.look_at(eye, target, up)
    xy, z = B.project(scene.T.reshape(-1, 3), eye, basis, fovy)
    xy, z = xy.reshape(-1, 3, 2), z.reshape(-1, 3).mean(1)
    fr = scene.front(eye)
    sel = np.flatnonzero(fr)
    asp = 16 / 9
    tid_c = id_buffer_rect(xy[sel], z[sel], sel, (-asp, asp, -1, 1), 960, 540)
    faces_light = np.einsum("ij,ij->i", scene.nrm, lpos[None, :] - scene.cen) > 0
    col = np.where(~faces_light[:, None], rgb(AWAY_C), np.where(hidden[unit_of][:, None], rgb(HIDDEN_C), rgb(WALK_C)))
    img3 = np.ones(tid_c.shape + (3,)) * rgb("#F8FAFC")
    m = tid_c >= 0
    img3[m] = col[tid_c[m]]
    px_face = m & faces_light[np.maximum(tid_c, 0)]
    px_hid = px_face & hidden[unit_of[np.maximum(tid_c, 0)]]
    print(f"matplotlib picture: {100 * px_hid.sum() / px_face.sum():.1f} % of the light-facing pixels on hidden cells "
          f"(tool's rays: {100 * int(vv['surface']['declared']) / int(vv['surface']['rays']):.1f} % declared)")

    gam = 0.6  # the tool's pictures are dark; brightened for print (gamma 0.6), the same for every picture
    img1 = plt.imread(os.path.join(SHOTS, f"v{vi}_on_range_any_hit.png"))[..., :3] ** gam
    img4 = plt.imread(os.path.join(SHOTS, f"v{vi}_on_range_surface.png"))[..., :3] ** gam
    img4d = plt.imread(os.path.join(SHOTS, f"v{vi}_on_range_surface_diff.png"))[..., :3] ** gam

    def tool_col(r, g, b):
        return tuple((np.array([r, g, b]) / 255.0) ** gam)

    s_rays, s_ex = int(vv["any_hit"]["rays"]), int(vv["any_hit"]["exact_shadow"])
    s_dec, s_wrong = int(vv["surface"]["declared"]), int(vv["surface"]["wrong_shadow"])
    b_dec = int(vv["best_possible"]["declared"])
    titles = ["1  Plain shadow rays", "2  The light as a camera", "3  Hidden cells skip the walk",
              "4  Same shadows, faster pass"]
    subs = [f"real Dragon, {ntri:,} triangles, fresh view {vi}",
            f"183's surface scored from the light ({float(np.exp(rho[0])):.0f} radii)",
            "the camera's picture, this light",
            "the tool's pictures; timed at 1920 x 1080"]
    sp = B.Strip(4, titles, subs)

    # ---- panel 1: the tool's any-hit picture
    a1 = sp.axes(0, 0.03, 0.555, 0.94, 0.31)
    a1.imshow(img1)
    a1.axis("off")
    a1.set_title("the tool's picture, plain any-hit (light 1 of 3)", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(0, 0.522, [f"Each lit point sends a ray to each of the 3",
                       f"lights and walks the tree of {ntri:,} triangles",
                       "until the first blocker. For this light:",
                       f"{s_rays:,} facing rays, {s_ex:,} end in shadow",
                       f"({100 * s_ex / s_rays:.0f} %), each found by a full walk."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc=tool_col(200, 200, 200)), Rectangle((0, 0), 1, 1, fc=tool_col(24, 28, 70)),
                  Rectangle((0, 0), 1, 1, fc=tool_col(46, 46, 46))],
              ["lit (grey by angle)", "in shadow", "facing away from the light"], 0.345)

    # ---- panel 2: from the light
    a2 = sp.axes(1, 0.02, 0.555, 0.47, 0.31)
    a2.imshow(img2, interpolation="lanczos")
    a2.axis("off")
    a2.set_title("seen from the light", fontsize=FS_SMALL, color=SLATE, pad=2)
    a2s = sp.axes(1, 0.51, 0.555, 0.47, 0.31)
    a2s.imshow(img2s, interpolation="lanczos")
    a2s.axis("off")
    a2s.set_title("same mask, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(1, 0.522, [f"The light is treated as a camera: 183's surface",
                       f"(3 nearest of {len(model.anchors)} anchors blended) scores all",
                       f"{U:,} cells for it. {int(hidden.sum()):,} fall below tau = {model.tau:.2f}:",
                       "the light cannot see them. One GPU pass scores",
                       "the 3 lights of a frame together."])
    sp.legend(1, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc="#94A3B8")],
              ["cell the light sees (rays walk)", "cell hidden from the light"], 0.345)

    # ---- panel 3: from the camera
    a3 = sp.axes(2, 0.03, 0.555, 0.94, 0.31)
    a3.imshow(img3, interpolation="nearest")
    a3.axis("off")
    a3.set_title("same camera, cells by the light's mask", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(2, 0.522, [f"A point on a hidden cell is answered 'shadow'",
                       f"at once. Here {s_dec:,} of the {s_rays:,} rays ({100 * s_dec / s_rays:.0f} %)",
                       f"skip the walk; the exact cell mask would skip",
                       f"{b_dec:,}. Over the frame's 3 lights: {ver_frame['surface']['declared']:,} of",
                       f"{ver_frame['surface']['rays']:,} rays ({100 * ver_frame['surface']['declared'] / ver_frame['surface']['rays']:.0f} %)."])
    sp.legend(2, [Rectangle((0, 0), 1, 1, fc=HIDDEN_C), Rectangle((0, 0), 1, 1, fc=WALK_C),
                  Rectangle((0, 0), 1, 1, fc=AWAY_C)],
              ["on a hidden cell: no walk", "on a seen cell: walk", "facing away: no ray"], 0.345)

    # ---- panel 4: result picture, difference, time by part
    a4 = sp.axes(3, 0.02, 0.62, 0.47, 0.24)
    a4.imshow(img4)
    a4.axis("off")
    a4.set_title("with the surface", fontsize=FS_SMALL, color=SLATE, pad=2)
    a4d = sp.axes(3, 0.51, 0.62, 0.47, 0.24)
    a4d.imshow(img4d)
    a4d.axis("off")
    a4d.set_title("against the exact answer", fontsize=FS_SMALL, color=SLATE, pad=2)
    a4b = sp.axes(3, 0.22, 0.525, 0.74, 0.075)
    yb = [1, 0]
    for y_, arm in zip(yb, ("any_hit", "surface")):
        left = 0.0
        for k, c in (("cpu_us", GREY), ("gpu_score_us", ORANGE), ("gpu_shadow_us", SLATE)):
            a4b.barh(y_, pv[arm][k], left=left, color=c, height=0.7)
            left += pv[arm][k]
        a4b.text(left + 20, y_, f"{pv[arm]['total']:,.0f} us", va="center", fontsize=8.5, color=DARK)
    a4b.set_yticks(yb)
    a4b.set_yticklabels(["plain", "surface"], fontsize=8.5)
    a4b.set_xlim(0, pv["any_hit"]["total"] * 1.30)
    a4b.tick_params(labelsize=7.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4b.spines[s_].set_visible(False)
    sp.text(3, 0.478, [f"Wrongly shadowed lit points: {s_wrong} ray(s) for this",
                       f"light ({wrong_px} red pixel(s) at 960 x 540; reported only).",
                       f"Frame of 3 lights here: {pv['surface']['total']:,.0f} us against "
                       f"{pv['any_hit']['total']:,.0f} us",
                       f"(scoring pass {pv['surface']['gpu_score_us']:.0f} us, median of 20 rounds)."])
    sp.legend(3, [Rectangle((0, 0), 1, 1, fc=GREY), Rectangle((0, 0), 1, 1, fc=ORANGE),
                  Rectangle((0, 0), 1, 1, fc=SLATE), Rectangle((0, 0), 1, 1, fc="#FF1E1E")],
              ["host step", "scoring pass", "shadow rays", "wrong shadow (diff)"], 0.345, ncol=2)

    result = ("Per frame: 3 moving point lights; one GPU pass scores every cell for the 3 lights, then the any-hit "
              "shadow rays run, skipping points on cells hidden from their light; every cost inside the timed frame. "
              "Recorded (full run 2026-11-28, worst of 3 seeds): the shadow pass is 3 to 13 % faster than plain any-hit "
              "shadow rays on 5 of 5 statues up to 1.1 million triangles (surface / any-hit 0.9480, 0.8704, 0.8731, "
              "0.9339, 0.9695). Nothing larger is claimed; shadow maps at 4096 are 49 to 63 % faster in the same test.")
    source = (f"Source: mesh {rel(mesh_file)}; cells re-built with the engine's TriangleClusterSet rule and checked "
              f"against {rel(os.path.join(LAB, MESH, 'held_units.bin'))} (all {U} match); surface {rel(model_path)} "
              f"scored at the light with idea 179's field_core.py; camera and light "
              f"{rel(os.path.join(V223, 'views_fill_' + MESH + '.csv'))} (row {vi}) and lights_{MESH}.csv (row "
              f"{light_row}); pictures (panels 1 and 4) {rel(SHOTS)}/v{vi}_on_range_*.png as the tool wrote them (brightened, gamma 0.6); ray "
              f"counts {rel(VERIFY)}; times {rel(TIME)}; result winning_ideas/223_shadow_rays_small_statues/GRADUATION.md. "
              f"View: of the 3 views the tool pictured, the median surface / any-hit frame time. Panels 2 and 3 drawn "
              f"in matplotlib (front faces, painter's order, all triangles; light's view 45 degrees wide); panel 3 "
              f"colours by cell and facing, not by the tool's per-pixel answer.")
    sp.footer(result, source)
    sp.save(out)


if __name__ == "__main__":
    main()
