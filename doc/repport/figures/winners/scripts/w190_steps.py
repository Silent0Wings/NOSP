"""Steps figure for winner 190 (winner 183 re-timed in Turbo): one row of 4 panels. Panels 1 to 3 show winner 183's
method once more, on another statue (the real Happy Buddha, seed 1337, one held-out view); panel 4 shows what the
repeat changed (only the power mode, Silent -> Turbo) and that the result held, per view and per statue.

  (1) the real statue from one held-out camera, every unit (64 triangles) drawn: the whole-mesh draw;
  (2) the field's score of every unit for this camera (blend of the 3 nearest anchors), cut at tau, seen from the side;
  (3) the frame: only the units at or above tau drawn, skipped units as ghosts from the side;
  (4) Silent (183) against Turbo (190): per-view field / whole ratio on this statue, and faster-by per statue.

Data (read, never written):
  mesh      external/3d/stanford/converted/happy_buddha.obj.txt (idea 183's converted Stanford Happy Buddha)
  units     the engine's TriangleClusterSet rule re-done in numpy (w183_steps.py) and checked against
            playground/_output/183_curved_occlusion_statues/full/04_labels/happy_buddha/held_units.bin
  views, labels, field  winner 183's frozen output (190 reads the same files, checked against 183's manifest):
            winning_ideas/_output/183_curved_occlusion_statues/full/03_tool/views/happy_buddha_held.csv,
            .../06_train/happy_buddha/seed1337/atlas.x179f.bin, playground/.../04_labels/happy_buddha/held_pixels.bin
  timing    winning_ideas/_output/190_curved_statues_turbo_confirm/full/timing/*_samples.csv (Turbo) and
            winning_ideas/_output/183_curved_occlusion_statues/full/timing/*_samples.csv (Silent)
  record    winning_ideas/190_curved_statues_turbo_confirm/GRADUATION.md, full/gate_summary.md, 01_guard/guard.json
Writes doc/repport/figures/winners/w190_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w183_steps as B  # noqa: E402  (helpers only; its main() is not run)
from w183_steps import (REPO, ORANGE, RUST, SLATE, GREY, DARK, GREEN, KEPT, GHOST, SCORE_CMAP, FS_SMALL,  # noqa: E402
                        Rectangle, Line2D, rel, rgb)
import matplotlib  # noqa: E402

W183 = os.path.join(REPO, "winning_ideas", "_output", "183_curved_occlusion_statues", "full")
W190 = os.path.join(REPO, "winning_ideas", "_output", "190_curved_statues_turbo_confirm", "full")
LAB = os.path.join(REPO, "playground", "_output", "183_curved_occlusion_statues", "full", "04_labels")
MESH, SEED = "happy_buddha", 1337
STATUES = [("armadillo", "Armadillo"), ("happy_buddha", "Happy Buddha"), ("lucy_2m5", "Lucy"),
           ("thai_statue_2m5", "Thai Statue"), ("dragon_res1", "Dragon")]
# worst-seed "faster by" from the two gate summaries (183 full/gate_summary.md ratios; 190 full/gate_summary.md)
SILENT = {"armadillo": 20.0, "happy_buddha": 24.4, "lucy_2m5": 16.6, "thai_statue_2m5": 19.3, "dragon_res1": 20.1}
TURBO = {"armadillo": 13.6, "happy_buddha": 21.8, "lucy_2m5": 14.0, "thai_statue_2m5": 16.8, "dragon_res1": 17.8}


def per_view_ratio(samples_csv):
    """field / whole per view: median frame time over the rounds of each arm."""
    t = {}
    with open(samples_csv, newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    for r in csv.DictReader(lines):
        t.setdefault((int(r["view"]), r["arm"]), []).append(float(r["frame_ns"]))
    views = sorted({k[0] for k in t})
    f = np.array([np.median(t[(v, "field")]) for v in views]) / 1000.0
    w = np.array([np.median(t[(v, "whole")]) for v in views]) / 1000.0
    return np.array(views), f, w


def read_turbo_table():
    """The Turbo and Silent faster-by columns of 190's gate summary (checked against the constants above)."""
    rows = {}
    for ln in open(os.path.join(W190, "gate_summary.md"), encoding="utf-8"):
        p = [c.strip() for c in ln.split("|")]
        if len(p) > 7 and p[1] in SILENT:
            rows[p[1]] = (float(p[4].split()[0]), float(p[7].split()[0]))
    return rows


def main():
    out = os.path.normpath(os.path.join(HERE, "..", "w190_steps.png"))
    mesh_file = os.path.join(REPO, "external", "3d", "stanford", "converted", f"{MESH}.obj.txt")
    S = B.StatueField(W183, LAB, MESH, SEED, mesh_file)
    i = S.median_view()
    print(f"{MESH}: field skip median {100 * np.median(S.share):.1f} %; view {i}: {100 * S.share[i]:.1f} %, "
          f"wrong {100 * S.wrong[i]:.3f} %")
    tab = read_turbo_table()
    for m, (tb, sl) in tab.items():
        assert abs(tb - TURBO[m]) < 0.05 and abs(sl - SILENT[m]) < 0.05, (m, tb, sl)
    guard = json.load(open(os.path.join(W190, "01_guard", "guard.json")))
    assert guard["plan"] == "Turbo"
    v, f, unit_of, err = S.load_mesh()
    print(f"units re-built: {len(S.units)}, centroid gap {err:.1e}")
    U, ntri = len(S.units), len(f)
    eye, target, up = S.eyes[i], S.targets[i], S.ups[i]
    omega, rho, ao, ar, idx, lam, ang = S.blend(i)
    fview, skip = S.F[i], S.skip[i]
    keep, seen = ~skip, S.seen[i]
    holes_units = int((seen & skip).sum())
    tri_kept = int(S.tri[keep].sum())
    vs, fs_, ws = per_view_ratio(os.path.join(W183, "timing", f"{MESH}_seed{SEED}_samples.csv"))
    vt, ft, wt = per_view_ratio(os.path.join(W190, "timing", f"{MESH}_seed{SEED}_samples.csv"))
    assert np.array_equal(vs, vt)
    rs, rt = fs_ / ws, ft / wt
    print(f"this view Silent {fs_[i]:.0f}/{ws[i]:.0f} us, Turbo {ft[i]:.0f}/{wt[i]:.0f} us; "
          f"median ratio Silent {np.median(rs):.3f}, Turbo {np.median(rt):.3f}")

    scene = B.Scene(v, f, S.fovy)
    basis = B.look_at(eye, target, up)
    side_eye = B.turned_eye(eye, target, up, 150.0)
    side_basis = B.look_at(side_eye, target, up)
    all_tri = np.ones(ntri, bool)
    tid_full, ext = scene.render(eye, basis, all_tri)
    tid_kept, _ = scene.render(eye, basis, keep[unit_of], extent=ext)
    tid_side, _ = scene.render(side_eye, side_basis, all_tri)
    L1, Ls = scene.light(basis), scene.light(side_basis)
    rng = np.random.default_rng(190)
    tints = np.array([rgb(c) for c in ("#CBD5E1", "#E2E8F0", "#FDE2C8", "#B6C2D2", "#F1F5F9", "#FBCFA4")])
    img1 = B.compose(tid_full, tints[rng.integers(0, len(tints), U)][unit_of], L1, unit_of, DARK, 0.25)
    img3 = B.compose(tid_kept, np.tile(rgb(KEPT), (ntri, 1)), L1, unit_of, GREEN, 0.20)
    img3s = B.compose(tid_side, np.where(keep[unit_of][:, None], rgb(KEPT), rgb(GHOST)),
                      np.where(keep[unit_of], Ls, 1.0), unit_of, GREY, 0.30)
    span = float(np.percentile(np.abs(fview - S.tau), 95))
    norm = matplotlib.colors.Normalize(S.tau - span, S.tau + span)
    img2 = B.compose(tid_side, SCORE_CMAP(norm(fview))[:, :3][unit_of], 0.55 + 0.45 * Ls, unit_of, GREY, 0.15)

    titles = ["1  Whole statue: all units drawn", "2  Field scores every unit", "3  Draw only the units kept",
              "4  What changed: Turbo"]
    subs = [f"real Happy Buddha, {ntri:,} triangles, view {i}",
            f"3 nearest of {len(ao)} anchors blended, cut at tau",
            "same method, same trained files as 183",
            "same binary, files, views, seeds; power mode only"]
    sp = B.Strip(4, titles, subs)

    # ---- panel 1
    a1 = sp.axes(0, 0.04, 0.475, 0.92, 0.40)
    a1.imshow(img1, interpolation="lanczos")
    a1.axis("off")
    sp.text(0, 0.462, [f"All {U:,} units of 64 triangles are sent.",
                       f"Only {int(seen.sum()):,} cover a pixel from here",
                       f"({100 * seen.mean():.0f} %); the back and the inner folds",
                       "of the robe are drawn for nothing."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc="#E2E8F0", ec=DARK, lw=0.8), Line2D([], [], color=DARK, lw=1.0)],
              ["one patch = one unit (64 triangles)", "unit border"], 0.345)

    # ---- panel 2
    a2 = sp.axes(1, 0.02, 0.535, 0.50, 0.34)
    a2.imshow(img2, interpolation="lanczos")
    a2.axis("off")
    a2.set_title("score per unit (from the side)", fontsize=FS_SMALL, color=SLATE, pad=2)
    a2h = sp.axes(1, 0.62, 0.585, 0.33, 0.25)
    lo_, hi_ = S.tau - 2.2 * span, S.tau + 2.2 * span
    fc_ = np.clip(fview, lo_, hi_)
    a2h.hist([fc_[~seen], fc_[seen]], bins=np.linspace(lo_, hi_, 34), stacked=True, color=["#94A3B8", ORANGE],
             orientation="horizontal")
    a2h.axhline(S.tau, color=RUST, lw=1.6)
    a2h.text(1.02, S.tau, "tau", transform=a2h.get_yaxis_transform(), ha="left", va="center", fontsize=FS_SMALL,
             color=RUST, fontweight="bold", clip_on=False)
    a2h.set_yticks([])
    a2h.tick_params(labelsize=8, colors=SLATE)
    for s_ in ("top", "right"):
        a2h.spines[s_].set_visible(False)
    a2h.set_xlabel("units", fontsize=8.5, color=SLATE, labelpad=1)
    a2h.set_title("score of every unit", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(1, 0.522, [f"Anchors {ang[0]:.1f}, {ang[1]:.1f}, {ang[2]:.1f} degrees away, blended",
                       f"{', '.join(f'{100 * x:.0f}' for x in lam)} %; one GPU pass scores all {U:,} units.",
                       f"{int(skip.sum()):,} fall below tau = {S.tau:.2f} and are skipped;",
                       f"of the {int(seen.sum()):,} units that cover a pixel,",
                       f"{holes_units} fall below (holes)."])
    sp.legend(1, [Rectangle((0, 0), 1, 1, fc="#15803D"), Rectangle((0, 0), 1, 1, fc="#F8FAFC", ec=GREY),
                  Rectangle((0, 0), 1, 1, fc="#475569"), Rectangle((0, 0), 1, 1, fc=ORANGE),
                  Rectangle((0, 0), 1, 1, fc="#94A3B8")],
              ["high score: draw", "near tau", "low score: skip", "unit covers a pixel", "unit covers none"],
              0.345, ncol=2)

    # ---- panel 3
    a3 = sp.axes(2, 0.02, 0.555, 0.47, 0.31)
    a3.imshow(img3, interpolation="lanczos")
    a3.axis("off")
    a3.set_title("what the camera gets", fontsize=FS_SMALL, color=SLATE, pad=2)
    a3s = sp.axes(2, 0.51, 0.555, 0.47, 0.31)
    a3s.imshow(img3s, interpolation="lanczos")
    a3s.axis("off")
    a3s.set_title("same frame, from the side", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.over.text(sp.PX[2] + sp.PW / 2, 0.525, f"{tri_kept:,} of {ntri:,} triangles sent ({100 * tri_kept / ntri:.0f} %)",
                 ha="center", fontsize=10.5, fontweight="bold", color=RUST)
    sp.text(2, 0.495, [f"{100 * S.share[i]:.1f} % of the triangles skipped; wrong",
                       f"pixels {100 * S.wrong[i]:.3f} % (labels, reported only).",
                       f"Frame on this view, median of 20 rounds:",
                       f"Silent {fs_[i]:.0f} us against {ws[i]:.0f} us whole,",
                       f"Turbo {ft[i]:.0f} us against {wt[i]:.0f} us whole."])
    sp.legend(2, [Rectangle((0, 0), 1, 1, fc=KEPT, ec=GREEN), Rectangle((0, 0), 1, 1, fc=GHOST, ec=GREY)],
              ["kept unit, drawn", "skipped unit (ghost, not drawn)"], 0.345)

    # ---- panel 4: Silent vs Turbo
    a4 = sp.axes(3, 0.12, 0.585, 0.30, 0.27)
    lo, hi = 0.62, 1.0
    a4.plot([lo, hi], [lo, hi], color=GREY, lw=0.9, ls="--")
    a4.scatter(rs, rt, s=9, color=SLATE, alpha=0.75, lw=0)
    a4.scatter([rs[i]], [rt[i]], s=40, color=ORANGE, ec=RUST, zorder=4)
    a4.set_xlim(lo, hi)
    a4.set_ylim(lo, hi)
    a4.set_aspect("equal")
    a4.set_xlabel("Silent (183)", fontsize=8.5, color=SLATE, labelpad=1)
    a4.set_ylabel("Turbo (190)", fontsize=8.5, color=SLATE, labelpad=1)
    a4.set_xticks([0.7, 0.8, 0.9, 1.0])
    a4.set_yticks([0.7, 0.8, 0.9, 1.0])
    a4.tick_params(labelsize=7.5, colors=SLATE)
    a4.set_title("field / whole per view", fontsize=FS_SMALL, color=SLATE, pad=9)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    a4b = sp.axes(3, 0.72, 0.585, 0.26, 0.27)
    y = np.arange(len(STATUES))
    a4b.barh(y - 0.2, [SILENT[m] for m, _ in STATUES], height=0.38, color=GREY)
    a4b.barh(y + 0.2, [TURBO[m] for m, _ in STATUES], height=0.38, color=ORANGE)
    a4b.set_yticks(y)
    a4b.set_yticklabels([n for _, n in STATUES], fontsize=7.5, color=DARK)
    a4b.invert_yaxis()
    a4b.set_xlim(0, 27)
    a4b.tick_params(labelsize=7.5, colors=SLATE)
    a4b.set_xlabel("% faster", fontsize=8.5, color=SLATE, labelpad=1)
    a4b.set_title("worst seed", fontsize=FS_SMALL, color=SLATE, pad=2)
    for s_ in ("top", "right"):
        a4b.spines[s_].set_visible(False)
    sp.text(3, 0.522, ["Only the power mode changed (183 ran in",
                       "Silent; the guard read Turbo before and after).",
                       f"This statue: per-view median {np.median(rs):.3f} -> {np.median(rt):.3f}.",
                       "Faster by 17 to 24 % in Silent, 14 to 22 %",
                       "in Turbo: smaller, but it held on 5 of 5."])
    sp.legend(3, [Line2D([], [], marker="o", ls="", color=SLATE, ms=4),
                  Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=6),
                  Line2D([], [], color=GREY, ls="--"),
                  Rectangle((0, 0), 1, 1, fc=GREY), Rectangle((0, 0), 1, 1, fc=ORANGE)],
              ["one held-out view", f"view {i} (panels 1 to 3)", "no change", "Silent (183)", "Turbo (190)"],
              0.345, ncol=2)

    result = ("Per frame, as winner 183: the last draw list inside the 2-degree zone, else blend 3 anchors, one GPU "
              "scoring pass and one indirect draw, every cost inside. Recorded (full re-time 2026-11-25 in Turbo, "
              "worst of 3 seeds): 14 to 22 % faster than the whole-mesh draw on 5 of 5 statues (Armadillo 13.6, "
              "Happy Buddha 21.8, Lucy 14.0, Thai Statue 16.8, Dragon 17.8 %), every upper end below 1; the Silent "
              "record was 17 to 24 %. The widened stored mask stays faster than the field (reported, not gated).")
    source = (f"Source: mesh {rel(mesh_file)}; units re-built with the engine's TriangleClusterSet rule and checked "
              f"against {rel(os.path.join(LAB, MESH, 'held_units.bin'))} (all {U} match); views {rel(S.views_csv)}; "
              f"labels {rel(os.path.join(LAB, MESH, 'held_pixels.bin'))}; field {rel(S.model_path)} (the file 190 "
              f"re-timed) scored with idea 179's field_core.py; times "
              f"{rel(os.path.join(W183, 'timing', MESH + '_seed1337_samples.csv'))} (Silent) and "
              f"{rel(os.path.join(W190, 'timing', MESH + '_seed1337_samples.csv'))} (Turbo); per-statue numbers from "
              f"both gate_summary.md files; power mode from {rel(os.path.join(W190, '01_guard', 'guard.json'))}; result "
              f"winning_ideas/190_curved_statues_turbo_confirm/GRADUATION.md. View picked: the median triangle-skip "
              f"share among the 108 held-out views. Statue drawn in matplotlib (front faces, painter's order, all "
              f"triangles); nothing is schematic.")
    sp.footer(result, source)
    sp.save(out)


if __name__ == "__main__":
    main()
