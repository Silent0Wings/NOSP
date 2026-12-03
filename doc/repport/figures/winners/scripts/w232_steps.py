"""Steps figure for winner 232 (exact splat cell frustum culling and a per-view stop level): one row of 4 panels, one
state of the method each, on the real Bonsai scene and the view the run itself picked as the median-quality view of
the deciding arm frustum_level.

  (1) the full sort's picture and the scene's 4096 cells (groups of about 211 splats, from the run's cells file);
  (2) the cell test: which cells lie in the view (top-down map of every cell, the camera and its view);
  (3) the per-view stop level: this view's picture quality at each of the 8 rungs of the stop ladder, the best fixed
      setting's rung, the rung the method used, and the floor;
  (4) the method's picture against the full sort (difference x8, dB) and the frame time by part against the best fixed
      setting and the full sort.

The same code draws winner 238 (the same method at a 28 dB floor): w238_steps.py calls make() with its own folders.

Data (read, never written), for idea folder X (232 or 238) and scene S:
  cells     playground/_output/X/full/03_truth_S/S/cells.json (cell centres, radii, splat ranges)
  views     playground/_output/X/full/02_views/S/judged.csv (camera position, target, up)
  truth     playground/_output/X/full/11_quality_S/S/truth_judged/truth.csv (PSNR of every rung, cells in the view)
  quality   playground/_output/X/full/11_quality_S/S/quality.csv (per arm: rung, cells kept, splats walked, PSNR)
  pictures  playground/_output/X/full/11_quality_S/S/dumps/view*_full.f32, *_frustum_level.f32
  timing    winning_ideas/_output/X/full/15_time_S/timing_S.csv
  ladder    playground/X/configs/frustum_view_stop.json; best fixed setting from winning_ideas/_output/X/full/reports/summary.md
Writes doc/repport/figures/winners/w232_steps.png (16 x 7 inches, 220 dpi).
"""
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w183_steps as B  # noqa: E402  (helpers only)
import w220_steps as S2  # noqa: E402  (splat helpers only)
from w183_steps import REPO, ORANGE, RUST, SLATE, GREY, DARK, GREEN, FS_SMALL, Rectangle, Line2D, rel  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

FOVY, ASPECT = 45.0, 1.0   # idea 219's flow.json fovy_deg; the run's pictures are square (512 x 512)
IN_C, OUT_C = ORANGE, "#CBD5E1"


def find_median_view(shots_dir, scene, arm):
    for n in os.listdir(shots_dir):
        m = re.match(rf"{scene}_{arm}_median_view(\d+)_full_arm_difference\.png$", n)
        if m:
            return int(m.group(1))
    raise FileNotFoundError(shots_dir)


def view_pose(views_csv, vid):
    for r in S2.read_csv(views_csv):
        if int(r["view_id"]) == vid:
            g = lambda p: np.array([float(r[f"{p}_{a}"]) for a in "xyz"])  # noqa: E731
            return g("pos"), g("tgt"), g("up")
    raise KeyError(vid)


def near_far(decode_log):
    t = open(decode_log, encoding="utf-8").read()
    return float(re.search(r"near=([\d.]+)", t).group(1)), float(re.search(r"far=([\d.]+)", t).group(1))


def sphere_in_frustum(centre, radius, eye, tgt, up, near, far, fovy=FOVY, aspect=ASPECT):
    """Bounding sphere of each cell against the 6 planes of the view (the run's tool tests the cell's box; a sphere
    keeps a few more cells)."""
    fwd = (tgt - eye) / np.linalg.norm(tgt - eye)
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    upv = np.cross(right, fwd)
    d = centre - eye
    z = d @ fwd
    th = np.radians(fovy) / 2
    tv, thz = np.tan(th), np.tan(th) * aspect
    ok = (z > near - radius) & (z < far + radius)
    for axis, t in ((upv, tv), (right, thz)):
        for s in (1, -1):
            n = s * axis * np.cos(np.arctan(t)) - fwd * np.sin(np.arctan(t))   # outward normal of the side plane
            ok &= (d @ n) < radius
    return ok


def top_down(ax, centre, count, inside, eye, tgt, up, far_draw):
    """Every cell's centre seen from above (along the scene's up axis), dot area by splat count; the camera and the
    horizontal edges of its 45 degree view."""
    u = up / np.linalg.norm(up)
    e1 = np.cross(u, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    P = lambda x: np.stack([x @ e1, x @ e2], -1)  # noqa: E731
    c2, eye2, tgt2 = P(centre), P(eye[None])[0], P(tgt[None])[0]
    s = 2.0 + 18.0 * count / count.max()
    ax.scatter(c2[~inside, 0], c2[~inside, 1], s=s[~inside], color=OUT_C, lw=0, alpha=0.9)
    ax.scatter(c2[inside, 0], c2[inside, 1], s=s[inside], color=IN_C, lw=0, alpha=0.75)
    f = tgt2 - eye2
    f /= np.linalg.norm(f)
    n = np.array([-f[1], f[0]])
    h = np.tan(np.radians(FOVY / 2))
    tri = [eye2, eye2 + (f + n * h) * far_draw, eye2 + (f - n * h) * far_draw]
    for k in (1, 2):
        ax.plot([tri[0][0], tri[k][0]], [tri[0][1], tri[k][1]], color=DARK, lw=1.2, ls="--", zorder=4)
    ax.plot(*eye2, marker="o", ms=8, mfc=DARK, mec="white", mew=1.2, zorder=5)
    ax.annotate("", xy=eye2 + f * far_draw * 0.25, xytext=eye2, arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.2))
    lo = np.minimum(c2.min(0), eye2) - 0.4
    hi = np.maximum(c2.max(0), eye2) + 0.4
    cx, cy = (lo + hi) / 2
    r = (hi - lo).max() / 2
    ax.set_xlim(cx - r, cx + r)
    ax.set_ylim(cy - r, cy + r)
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    for s_ in ax.spines.values():
        s_.set_color("#E2E8F0")


def ladder_panel(ax, ladder, psnr, floor_db, const_rung, used_rung, calib_db, extra_rung=None):
    x = np.arange(len(ladder))
    ax.axhspan(0, floor_db, color="#FEE2E2", alpha=0.7, lw=0)
    ax.axhline(floor_db, color=RUST, lw=1.0, ls="--")
    ax.plot(x, psnr, "-", color=GREY, lw=1.2)
    for i, (xx, p) in enumerate(zip(x, psnr)):
        ax.plot(xx, p, "o", ms=6, mfc="white" if p >= floor_db else "#FCA5A5", mec=SLATE, zorder=3)
    ax.plot(const_rung, psnr[const_rung], "D", ms=10, mfc=GREY, mec=DARK, zorder=4)
    if extra_rung is not None:
        ax.plot(extra_rung, psnr[extra_rung], "D", ms=10, mfc="white", mec=DARK, zorder=4)
    ax.plot(used_rung, psnr[used_rung], "o", ms=11, mfc=ORANGE, mec=RUST, zorder=5)
    ax.set_xticks(x)
    ax.set_xticklabels([f"{v:g}" for v in ladder], fontsize=7.5, rotation=0)
    ax.set_xlabel("stop (light still passing)", fontsize=8.5, color=SLATE, labelpad=1)
    ax.set_ylabel("this view, dB vs full sort", fontsize=8.5, color=SLATE, labelpad=1)
    ax.set_ylim(min(psnr.min(), floor_db) - 2, psnr.max() + 2)
    ax.tick_params(labelsize=7.5, colors=SLATE)
    for s_ in ("top", "right"):
        ax.spines[s_].set_visible(False)


def best_const(summary_md, scene):
    t = open(summary_md, encoding="utf-8").read()
    m = re.search(rf"\*\*{scene}\*\*: best constant stop ([\d.]+) \(rung (\d+)\); frustum_level is ([\d.-]+) % faster", t)
    return float(m.group(1)), int(m.group(2)), float(m.group(3))


def make(idea, out_name, floor_db, calib_db, result, title_sub, scene="bonsai", extra_source="", extra=None):
    """extra: (timing arm, bar label, ladder rung, legend text) of one more fixed setting to show (238: the 30 dB one)."""
    P = os.path.join(REPO, "playground", "_output", idea, "full")
    W = os.path.join(REPO, "winning_ideas", "_output", idea, "full")
    out = os.path.normpath(os.path.join(HERE, "..", out_name))
    q_dir = os.path.join(P, f"11_quality_{scene}", scene)
    vid = find_median_view(os.path.join(q_dir, "screenshots"), scene, "frustum_level")
    cfg = json.load(open(os.path.join(REPO, "playground", idea, "configs", "frustum_view_stop.json")))
    ladder = np.array(cfg["ladder"], float)
    cells = json.load(open(os.path.join(P, f"03_truth_{scene}", scene, "cells.json")))
    centre = np.array(cells["centre"], float).reshape(-1, 3)
    radius = np.array(cells["radius"], float)
    count = np.diff(np.array(cells["start"]))
    C = int(cells["cells"])
    eye, tgt, up = view_pose(os.path.join(P, "02_views", scene, "judged.csv"), vid)
    near, far = near_far(os.path.join(P, "02_views", scene, "decode.log"))
    inside = sphere_in_frustum(centre, radius, eye, tgt, up, near, far)
    q = {r["arm"]: r for r in S2.read_csv(os.path.join(q_dir, "quality.csv")) if int(r["view_id"]) == vid}
    tr = [r for r in S2.read_csv(os.path.join(q_dir, "truth_judged", "truth.csv")) if int(r["view_id"]) == vid][0]
    psnr = np.array([float(tr[f"psnr_{k}"]) for k in range(len(ladder))])
    fl = q["frustum_level"]
    kept, walked, used = int(fl["cells_kept"]), int(fl["splats_walked"]), int(fl["rung"])
    hit = int(fl["hit"])
    stop_c, const_rung, faster = best_const(os.path.join(W, "reports", "summary.md"), scene)
    assert abs(ladder[const_rung] - stop_c) < 1e-9
    oracle = int(q["oracle_frustum_level"]["rung"])
    print(f"{idea} {scene} view {vid}: cells in view {kept} (sphere test {int(inside.sum())}), splats walked {walked}, "
          f"rung {used} (hit {hit}), const rung {const_rung}, oracle {oracle}; psnr {psnr.round(2)}")
    full = S2.load_f32(os.path.join(q_dir, "dumps", f"view{vid}_full.f32"))
    meth = S2.load_f32(os.path.join(q_dir, "dumps", f"view{vid}_frustum_level.f32"))
    p = S2.psnr(meth, full)
    assert abs(p - float(fl["psnr_vs_full"])) < 0.05, (p, fl["psnr_vs_full"])
    T = os.path.join(W, f"15_time_{scene}", f"timing_{scene}.csv")
    trows = S2.read_csv(T)
    keys = ("total_ns", "decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")
    timed = sorted({int(x["view_id"]) for x in trows})
    tv = vid
    if vid not in timed:   # the picked view was judged but not timed: the timed view with the median ratio instead
        rr = S2.ratios(trows, "frustum_level", "const_best")
        tv = timed[int(np.argsort(rr, kind="stable")[len(rr) // 2])]
    pf, pc, pm = (S2.parts(trows, tv, a, keys) for a in ("full", "const_best", "frustum_level"))
    px = S2.parts(trows, tv, extra[0], keys) if extra else None
    print(f"times full {pf['total_ns']:.0f}, const {pc['total_ns']:.0f}, method {pm['total_ns']:.0f} ms")

    titles = ["1  The scene in 4096 cells", "2  Keep only cells in the view", "3  Pick this view's stop",
              "4  Picture and frame time"]
    subs = [f"real Bonsai, 866,002 splats, judged view {vid}", "exact test of each cell against the view",
            title_sub, "against full sort and best fixed"]
    sp = B.Strip(4, titles, subs)

    # ---- panel 1
    a1 = sp.axes(0, 0.13, 0.49, 0.74, 0.36)
    a1.imshow(np.clip(full, 0, 1))
    a1.axis("off")
    a1.set_title("full sort (every blob, stop 0.0001)", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(0, 0.472, [f"The splats are stored in {C:,} cells of about",
                       f"{int(np.median(count))} splats each (a tree {cells['depth']} levels deep, built once).",
                       "Without cells every splat is tested against",
                       f"the view; here {int(q['full']['splats_after_frustum']):,} pass and",
                       f"{int(q['full']['blend_ops']) / 1e6:.1f} million blend steps follow."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc=IN_C), Rectangle((0, 0), 1, 1, fc=OUT_C)],
              ["cell in the view (panel 2)", "cell outside the view"], 0.300)

    # ---- panel 2
    a2 = sp.axes(1, 0.13, 0.49, 0.74, 0.36)
    top_down(a2, centre, count, inside, eye, tgt, up, float(np.ptp(centre, axis=0).max()) * 2.0)
    a2.set_title("every cell from above (dot area = splats)", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(1, 0.472, [f"{kept:,} of {C:,} cells are in the view; the other",
                       f"{C - kept:,} are skipped with all their splats.",
                       f"Splats tested: {walked:,} instead of 866,002.",
                       f"The view-test part of the frame: {pf['frustum_ns']:.1f} -> {pm['frustum_ns']:.1f} ms."])
    sp.legend(1, [Line2D([], [], marker="o", ls="", color=IN_C, ms=6), Line2D([], [], marker="o", ls="", color=OUT_C, ms=6),
                  Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=7),
                  Line2D([], [], color=DARK, ls="--")],
              ["in the view (kept)", "outside (skipped)", "camera", "view edges, from above"], 0.300, ncol=2)

    # ---- panel 3
    a3 = sp.axes(2, 0.16, 0.53, 0.78, 0.33)
    ladder_panel(a3, ladder, psnr, floor_db, const_rung, used, calib_db, extra[2] if extra else None)
    src = "from its zone of the cache" if hit == 1 else "from the small trees (cache miss)"
    sp.text(2, 0.452, [f"Looser stops cut more blending, lose quality.",
                       f"The best fixed setting ({ladder[const_rung]:g}) must keep every",
                       f"calibration view at {calib_db:g} dB. This view gets",
                       f"stop {ladder[used]:g} (rung {used}) {src}:",
                       f"{psnr[used]:.1f} dB, above the {floor_db:g} dB floor."])
    hs = [Line2D([], [], marker="D", ls="", mfc=GREY, mec=DARK, ms=7),
          Line2D([], [], marker="o", ls="", mfc=ORANGE, mec=RUST, ms=8),
          Line2D([], [], color=RUST, ls="--"), Rectangle((0, 0), 1, 1, fc="#FEE2E2")]
    ls = ["best fixed setting", "this view's stop", f"{floor_db:g} dB floor", "below the floor"]
    if extra:
        hs.append(Line2D([], [], marker="D", ls="", mfc="white", mec=DARK, ms=7))
        ls.append(extra[3])
    sp.legend(2, hs, ls, 0.300, ncol=2)

    # ---- panel 4
    a4 = sp.axes(3, 0.02, 0.625, 0.47, 0.24)
    a4.imshow(np.clip(meth, 0, 1))
    a4.axis("off")
    a4.set_title(f"method, {p:.1f} dB", fontsize=FS_SMALL, color=SLATE, pad=2)
    a4d = sp.axes(3, 0.51, 0.625, 0.47, 0.24)
    a4d.imshow(np.clip(np.abs(meth - full) * 8.0, 0, 1))
    a4d.axis("off")
    a4d.set_title("difference x8", fontsize=FS_SMALL, color=SLATE, pad=2)
    a4b = sp.axes(3, 0.27, 0.48, 0.69, 0.11)
    if extra:
        S2.time_bars(a4b, [pf, px, pc, pm], ["full sort", extra[1], "best fixed", "method"])
    else:
        S2.time_bars(a4b, [pf, pc, pm], ["full sort", "best fixed", "method"])
    which = "This view" if tv == vid else f"Timed view {tv} (the median ratio)"
    sp.text(3, 0.405, [f"{which}:",
                      f"{pm['total_ns']:.0f} ms against {pc['total_ns']:.0f} ms for the best fixed setting;",
                      f"the decision takes {1000 * pm['decide_ns']:.0f} us inside the frame."])
    sp.legend(3, [Rectangle((0, 0), 1, 1, fc=c) for _, _, c in S2.PARTS],
              [n for _, n, _ in S2.PARTS], 0.300, ncol=2)

    source = (f"Source: cells {rel(os.path.join(P, f'03_truth_{scene}', scene, 'cells.json'))}; camera "
              f"{rel(os.path.join(P, '02_views', scene, 'judged.csv'))} (view {vid}); rung qualities "
              f"{rel(os.path.join(q_dir, 'truth_judged', 'truth.csv'))}; counts {rel(os.path.join(q_dir, 'quality.csv'))}; "
              f"pictures {rel(os.path.join(q_dir, 'dumps'))}/view{vid}_*.f32 (PSNR recomputed {p:.2f} dB, as the "
              f"record); times {rel(T)}; ladder playground/{idea}/configs/frustum_view_stop.json; best fixed setting "
              f"{rel(os.path.join(W, 'reports', 'summary.md'))}. View picked: the run's own median-quality view of "
              f"frustum_level (its screenshot pick){'' if tv == vid else f'; it was not in the timed set, so the time bars use timed view {tv}, the median method / best fixed ratio of the 32 timed views'}. Panel 2 is a top-down projection of the real cell centres; its "
              f"in/out colours use each cell's bounding sphere ({int(inside.sum())} cells in), the tool's exact box test "
              f"kept {kept}; the dashed view edges show the horizontal half-angle only (the camera also looks down, so the kept region is wider).{extra_source}")
    sp.footer(result, source)
    sp.save(out)


def main():
    result = ("Per frame: one cache lookup or a small tree model gives the view's stop; the exact cell test drops "
              "cells outside the view before any splat is touched; then emit, sort and blend with that stop, the "
              "decision inside the frame time. Recorded (full run 2026-11-30, Turbo, 512 x 512, one-core CPU "
              "reference renderer): 4 to 7 % faster than each scene's best fixed setting (Bonsai 6.30, Truck 6.38, "
              "Garden 4.14, Stump 6.85 %), 96 of 96 judged views at 30 dB or more (worst 30.36 dB); 11 to 19 % faster "
              "than winner 220's stop.")
    make("232_splat_frustum_cells_view_stop", "w232_steps.png", 30.0, 30.5, result,
         "8 stops; best fixed vs this view's own")


if __name__ == "__main__":
    main()
