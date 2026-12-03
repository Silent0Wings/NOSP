"""Steps figure for winner 222 (small sine field file): one row of 4 panels, one state of the method each, on the real
Lucy statue (the 2.5 million triangle copy), the real 2 x 32 sine network of seed 1337 and one fresh timed view.

  (1) the real statue from one fresh timed camera, every cell (64 triangles) drawn: the whole-mesh draw;
  (2) the real network file: its weight matrices (7 inputs -> 32 sine -> 32 sine -> 1) and its size against 183's atlas;
  (3) the network's score of every cell for this camera, seen from the side, and the same cells scored by 183's atlas;
  (4) the frame: only the cells at or above tau drawn, skipped cells as ghosts from the side, and the frame times.

Data (read, never written):
  mesh      external/3d/stanford/converted/lucy_2m5.obj.txt (idea 183's simplified Stanford Lucy, 2,449,662 triangles)
  cells     the engine's TriangleClusterSet rule (w183_steps.py) checked against
            playground/_output/222_sine_field_small_file/full/02_views/labels/lucy_2m5/timed_units.bin
  views     playground/_output/222_sine_field_small_file/full/02_views/views/lucy_2m5_timed.csv and _quality.csv
  labels    playground/_output/222_sine_field_small_file/full/02_views/labels/lucy_2m5/timed_pixels.bin, quality_*
  network   playground/_output/218_sine_field_timed/full/08_export_small/models/lucy_2m5_seed1337.sine.x218, scored with
            idea 218's own numpy forward pass (playground/218_sine_field_timed/scripts/export_sine.py)
  atlas     winning_ideas/_output/183_curved_occlusion_statues/full/06_train/lucy_2m5/seed1337/atlas.x179f.bin
  timing    winning_ideas/_output/222_sine_field_small_file/full/05_timing/timing/lucy_2m5_seed1337_samples.csv
  record    winning_ideas/222_sine_field_small_file/GRADUATION.md and full/07_gate/summary.md, 03_fresh/*.json
Writes doc/repport/figures/winners/w222_steps.png (16 x 7 inches, 220 dpi).
"""
import json
import os
import sys
from pathlib import Path

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w183_steps as B  # noqa: E402  (helpers only; its main() is not run)
from w183_steps import (REPO, FC, ORANGE, RUST, SLATE, GREY, DARK, GREEN, KEPT, GHOST, SCORE_CMAP, FS_SMALL,  # noqa: E402
                        Rectangle, Line2D, rel, rgb)
import matplotlib  # noqa: E402
from matplotlib.colors import TwoSlopeNorm  # noqa: E402

ES = B.load_by_path("x218_export_sine_fig", os.path.join(REPO, "playground", "218_sine_field_timed", "scripts",
                                                         "export_sine.py"))
P222 = os.path.join(REPO, "playground", "_output", "222_sine_field_small_file", "full", "02_views")
W222 = os.path.join(REPO, "winning_ideas", "_output", "222_sine_field_small_file", "full")
W183 = os.path.join(REPO, "winning_ideas", "_output", "183_curved_occlusion_statues", "full")
MESH, SEED = "lucy_2m5", 1337
SINE = os.path.join(REPO, "playground", "_output", "218_sine_field_timed", "full", "08_export_small", "models",
                    f"{MESH}_seed{SEED}.sine.x218")
ATLAS = os.path.join(W183, "06_train", MESH, f"seed{SEED}", "atlas.x179f.bin")


def views_and_labels(which):
    csv_path = Path(P222) / "views" / f"{MESH}_{which}.csv"
    eyes = FC.read_views_csv(csv_path)
    import csv
    with open(csv_path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    tg = np.array([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows])
    up = np.array([[float(r["ux"]), float(r["uy"]), float(r["uz"])] for r in rows])
    lab = FC.read_labels(Path(P222) / "labels" / MESH / which, eyes)
    return csv_path, eyes, tg, up, float(rows[0]["fovy"]), lab


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w222_steps.png"))
    mesh_file = os.path.join(REPO, "external", "3d", "stanford", "converted", f"{MESH}.obj.txt")
    raw = Path(SINE).read_bytes()
    net = ES.unpack_model(raw)
    atlas = FC.read_field(Path(ATLAS))
    meta = json.load(open(os.path.join(P222, "labels", MESH, "timed_meta.json")))
    rig, unit = meta["rig"], meta["unit"]
    sine_bytes, atlas_bytes = len(raw), os.path.getsize(ATLAS)
    csv_t, eyes, targets, ups, fovy, lab = views_and_labels("timed")
    _, eyes_q, _, _, _, lab_q = views_and_labels("quality")
    units = lab.units
    xn = FC.normalized_points(units["centroid"], rig, unit)
    tri = units["tri_count"].astype(np.float64)
    ca, sa = FC.unit_table(xn, atlas.rff)

    def both(ey):
        om, rh = FC.view_terms(ey, rig, unit)
        return ES.forward(net, xn, om, rh, chunk_views=4), atlas.scores_for(ey, xn, ca, sa)

    Fs, Fa = both(eyes)
    Fs_q, Fa_q = both(eyes_q)
    share_s = ((Fs < net["tau"]) * tri).sum(1) / tri.sum()
    share_a = ((Fa < atlas.tau) * tri).sum(1) / tri.sum()
    all_s = np.r_[share_s, ((Fs_q < net["tau"]) * tri).sum(1) / tri.sum()]
    all_a = np.r_[share_a, ((Fa_q < atlas.tau) * tri).sum(1) / tri.sum()]
    fresh = json.load(open(os.path.join(W222, "03_fresh", f"{MESH}_seed{SEED}_fresh.json")))["fresh"]
    print(f"skip median over {len(all_s)} fresh views: sine {100 * np.median(all_s):.2f} % (record "
          f"{100 * fresh['sine']['skipped_median']:.2f}), atlas {100 * np.median(all_a):.2f} % (record "
          f"{100 * fresh['atlas']['skipped_median']:.2f})")
    ratio = []
    for vv in range(len(eyes)):
        tv = B.view_times(os.path.join(W222, "05_timing", "timing", f"{MESH}_seed{SEED}_samples.csv"), vv,
                          arms=("field", "sine"))
        ratio.append(tv["sine"] / tv["field"])
    ratio = np.array(ratio)
    o = np.argsort(ratio, kind="stable")
    i = int(o[len(o) // 2])
    print(f"network / atlas per view: median {np.median(ratio):.4f}; picked view {i}: {ratio[i]:.4f}")
    fview, aview = Fs[i], Fa[i]
    skip = fview < net["tau"]
    keep = ~skip
    seen = lab.pixels[i] > 0
    px = lab.pixels[i].astype(np.float64)
    wrong = float((px * skip).sum() / px.sum())
    holes = int((seen & skip).sum())
    agree = float(np.mean((fview >= net["tau"]) == (aview >= atlas.tau)))
    t = B.view_times(os.path.join(W222, "05_timing", "timing", f"{MESH}_seed{SEED}_samples.csv"), i,
                     arms=("whole", "field", "sine"))
    print(f"view {i}: sine skip {100 * share_s[i]:.1f} %, atlas {100 * share_a[i]:.1f} %, wrong {100 * wrong:.3f} %, "
          f"agree {100 * agree:.1f} %, times {t}")

    v, f = B.load_obj(mesh_file)
    unit_of, cent = B.cluster_units(v, f)
    err = B.check_units(unit_of, cent, units)
    U, ntri = len(units), len(f)
    print(f"cells re-built: {U}, centroid gap {err:.1e}")
    eye, target, up = eyes[i], targets[i], ups[i]
    scene = B.Scene(v, f, fovy)
    basis = B.look_at(eye, target, up)
    side_eye = B.turned_eye(eye, target, up, 150.0)
    side_basis = B.look_at(side_eye, target, up)
    all_tri = np.ones(ntri, bool)
    tid_full, ext = scene.render(eye, basis, all_tri)
    tid_kept, _ = scene.render(eye, basis, keep[unit_of], extent=ext)
    tid_side, _ = scene.render(side_eye, side_basis, all_tri)
    L1, Ls = scene.light(basis), scene.light(side_basis)
    rng = np.random.default_rng(222)
    tints = np.array([rgb(c) for c in ("#CBD5E1", "#E2E8F0", "#FDE2C8", "#B6C2D2", "#F1F5F9", "#FBCFA4")])
    img1 = B.compose(tid_full, tints[rng.integers(0, len(tints), U)][unit_of], L1, unit_of, DARK, 0.22)
    img4 = B.compose(tid_kept, np.tile(rgb(KEPT), (ntri, 1)), L1, unit_of, GREEN, 0.18)
    img4s = B.compose(tid_side, np.where(keep[unit_of][:, None], rgb(KEPT), rgb(GHOST)),
                      np.where(keep[unit_of], Ls, 1.0), unit_of, GREY, 0.25)
    span = float(np.percentile(np.abs(fview - net["tau"]), 95))
    norm = matplotlib.colors.Normalize(net["tau"] - span, net["tau"] + span)
    img3 = B.compose(tid_side, SCORE_CMAP(norm(fview))[:, :3][unit_of], 0.55 + 0.45 * Ls, unit_of, GREY, 0.12)

    titles = ["1  Whole statue: all cells drawn", "2  The small network file", "3  Score every cell, cut at tau",
              "4  Draw only the cells kept"]
    subs = [f"real Lucy (2.5 M copy), fresh timed view {i}",
            "idea 218's 2 x 32 sine network, seed 1337",
            "network score per cell, against 183's atlas",
            "scored on the GPU inside the frame"]
    sp = B.Strip(4, titles, subs)

    # ---- panel 1
    a1 = sp.axes(0, 0.04, 0.475, 0.92, 0.40)
    a1.imshow(img1, interpolation="lanczos")
    a1.axis("off")
    sp.text(0, 0.462, [f"All {U:,} cells of 64 triangles are sent,",
                       f"{ntri:,} triangles. Only {int(seen.sum()):,} cells",
                       f"cover a pixel from here ({100 * seen.mean():.0f} %); the back",
                       "and the folds behind the wings are wasted."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc="#E2E8F0", ec=DARK, lw=0.8), Line2D([], [], color=DARK, lw=1.0)],
              ["one patch = one cell (64 triangles)", "cell border"], 0.345)

    # ---- panel 2: the real weights
    H = net["hidden"]
    vmax = float(np.percentile(np.abs(np.r_[net["W0"].ravel(), net["W1"].ravel()]), 98))
    wn = TwoSlopeNorm(0.0, -vmax, vmax)
    cm = matplotlib.colors.LinearSegmentedColormap.from_list("w", ["#475569", "#F8FAFC", ORANGE])
    a2a = sp.axes(1, 0.05, 0.575, 0.16, 0.245)
    a2a.imshow(net["W0"], cmap=cm, norm=wn, aspect="auto", interpolation="nearest")
    a2a.set_xticks([1, 5])
    a2a.set_xticklabels(["cell", "camera"], fontsize=8)
    a2a.axvline(2.5, color=DARK, lw=1.0)
    a2a.set_yticks([])
    a2a.set_title(f"layer 1\n{H} x 7", fontsize=FS_SMALL, color=SLATE, pad=2)
    a2b = sp.axes(1, 0.30, 0.575, 0.40, 0.245)
    a2b.imshow(net["W1"], cmap=cm, norm=wn, aspect="auto", interpolation="nearest")
    a2b.set_xticks([])
    a2b.set_yticks([])
    a2b.set_title(f"layer 2\n{H} x {H}", fontsize=FS_SMALL, color=SLATE, pad=2)
    a2c = sp.axes(1, 0.79, 0.575, 0.06, 0.245)
    a2c.imshow(net["W2"][:, None], cmap=cm, norm=wn, aspect="auto", interpolation="nearest")
    a2c.set_xticks([])
    a2c.set_yticks([])
    a2c.set_title("out\n1", fontsize=FS_SMALL, color=SLATE, pad=2)
    for x0, x1 in ((0.215, 0.295), (0.705, 0.785)):
        sp.over.annotate("", xy=(sp.PX[1] + x1 * sp.PW, 0.70), xytext=(sp.PX[1] + x0 * sp.PW, 0.70),
                         arrowprops=dict(arrowstyle="-|>", color=SLATE, lw=1.2, mutation_scale=10))
    sp.over.text(sp.PX[1] + 0.255 * sp.PW, 0.715, "sin", ha="center", fontsize=8.5, color=SLATE)
    sp.over.text(sp.PX[1] + 0.745 * sp.PW, 0.715, "sin", ha="center", fontsize=8.5, color=SLATE)
    sp.over.text(sp.PX[1] + sp.PW / 2, 0.525, f"{sine_bytes:,} bytes against {atlas_bytes:,}",
                 ha="center", fontsize=11, fontweight="bold", color=RUST)
    sp.text(1, 0.495, [f"Inputs: the cell's position (3) and the camera's",
                       "direction and distance (4). The camera half of",
                       "layer 1 is done once per rescoring on the host;",
                       f"the GPU runs the rest for every cell. The file is",
                       f"{atlas_bytes / sine_bytes:.0f} times smaller than 183's atlas of 1792 fits."])
    sp.legend(1, [Rectangle((0, 0), 1, 1, fc=ORANGE), Rectangle((0, 0), 1, 1, fc="#F8FAFC", ec=GREY),
                  Rectangle((0, 0), 1, 1, fc="#475569")],
              ["positive weight", "near zero", "negative weight"], 0.345, ncol=2)

    # ---- panel 3
    a3 = sp.axes(2, 0.02, 0.535, 0.46, 0.34)
    a3.imshow(img3, interpolation="lanczos")
    a3.axis("off")
    a3.set_title("score, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
    a3s = sp.axes(2, 0.62, 0.585, 0.35, 0.27)
    ds, da = fview - net["tau"], aview - atlas.tau
    lim = float(np.percentile(np.abs(np.r_[ds, da]), 97))
    rs = np.random.default_rng(2).permutation(U)[:6000]
    for msk, col, sz in ((~seen[rs], "#94A3B8", 2), (seen[rs], ORANGE, 3)):
        a3s.scatter(np.clip(da[rs][msk], -lim, lim), np.clip(ds[rs][msk], -lim, lim), s=sz, color=col, lw=0,
                    alpha=0.6)
    a3s.axhline(0, color=RUST, lw=1.2)
    a3s.axvline(0, color=RUST, lw=1.2, ls="--")
    a3s.set_xlim(-lim, lim)
    a3s.set_ylim(-lim, lim)
    a3s.set_xticks([])
    a3s.set_yticks([])
    a3s.set_xlabel("atlas (183) - its tau", fontsize=8.5, color=SLATE, labelpad=2)
    a3s.set_ylabel("network - its tau", fontsize=8.5, color=SLATE, labelpad=2)
    a3s.set_title("both models, per cell", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(2, 0.522, [f"The network gives one score per cell; drawn",
                       f"when it is at least tau = {net['tau']:.2f}. Here {int(skip.sum()):,} of",
                       f"{U:,} cells fall below; of the {int(seen.sum()):,} that cover",
                       f"a pixel, {holes} fall below (holes). It agrees",
                       f"with the atlas on {100 * agree:.1f} % of the cells."])
    sp.legend(2, [Rectangle((0, 0), 1, 1, fc="#15803D"), Rectangle((0, 0), 1, 1, fc="#475569"),
                  Line2D([], [], marker="o", ls="", color=ORANGE, ms=5),
                  Line2D([], [], marker="o", ls="", color="#94A3B8", ms=5),
                  Line2D([], [], color=RUST, lw=1.2), Line2D([], [], color=RUST, lw=1.2, ls="--")],
              ["high score: draw", "low score: skip", "cell covers a pixel", "cell covers none",
               "network's tau", "atlas's tau"], 0.345, ncol=2)

    # ---- panel 4
    a4 = sp.axes(3, 0.02, 0.555, 0.47, 0.31)
    a4.imshow(img4, interpolation="lanczos")
    a4.axis("off")
    a4.set_title("what the camera gets", fontsize=FS_SMALL, color=SLATE, pad=2)
    a4s = sp.axes(3, 0.51, 0.555, 0.47, 0.31)
    a4s.imshow(img4s, interpolation="lanczos")
    a4s.axis("off")
    a4s.set_title("same frame, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
    tri_kept = int(tri[keep].sum())
    sp.over.text(sp.PX[3] + sp.PW / 2, 0.525, f"{tri_kept:,} of {ntri:,} triangles sent ({100 * tri_kept / ntri:.0f} %)",
                 ha="center", fontsize=10, fontweight="bold", color=RUST)
    sp.text(3, 0.495, [f"Skipped: {100 * share_s[i]:.1f} % of the triangles (atlas on",
                       f"this view {100 * share_a[i]:.1f} %). Wrong pixels {100 * wrong:.3f} %",
                       "(labels, reported only). Frame on this view,",
                       f"median of 20 rounds: network {t['sine']:.0f} us,",
                       f"atlas {t['field']:.0f} us, whole statue {t['whole']:.0f} us."])
    sp.legend(3, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc=GHOST, ec=GREY)],
              ["kept cell, drawn", "skipped cell (ghost, not drawn)"], 0.345)

    result = ("Per frame, in winner 183's frame: inside the 2-degree zone the last list is drawn again; on leaving it "
              "the host computes the camera half of layer 1 and one GPU pass runs the network for every cell, then "
              "one indirect draw. Recorded (full run 2026-11-28, fresh views, worst seed): as fast as 183's atlas on "
              "4 of 5 statues (network / atlas 0.9894, 0.9577, 0.9745, 0.9980; Armadillo 1.0091 fails), 13.8 to "
              "22.9 % faster than the whole-mesh draw, from a file of 5,448 bytes against 1,879,140 (345 times "
              "smaller).")
    source = (f"Source: mesh {rel(mesh_file)}; cells re-built with the engine's TriangleClusterSet rule and checked "
              f"against {rel(os.path.join(P222, 'labels', MESH, 'timed_units.bin'))} (all {U} match); views "
              f"{rel(csv_t)}; labels {rel(os.path.join(P222, 'labels', MESH, 'timed_pixels.bin'))}; network "
              f"{rel(SINE)} scored with idea 218's export_sine.py forward pass (recomputed median skip over the 364 "
              f"fresh views {100 * np.median(all_s):.1f} %, record {100 * fresh['sine']['skipped_median']:.1f} %); "
              f"atlas {rel(ATLAS)}; times {rel(os.path.join(W222, '05_timing', 'timing', MESH + '_seed1337_samples.csv'))}"
              f"; result winning_ideas/222_sine_field_small_file/GRADUATION.md and full/07_gate/summary.md. View "
              f"picked: the median network / atlas frame-time ratio among the 108 fresh timed views (seed 1337). Statue drawn in matplotlib "
              f"(front faces, painter's order, all triangles); the scatter shows 6,000 random cells of {U:,}; the "
              f"weight colours are clipped at the 98th percentile. Nothing is schematic.")
    sp.footer(result, source)
    sp.save(out)


if __name__ == "__main__":
    main()
