"""Steps figure for winner 231 (splats behind one onion cache): one row of 4 panels, one state of the method each, on
the real Bonsai scene and the view the run itself picked as the median-quality view of the deciding arm onion.

  (1) the full sort's picture and the scene's 4096 cells;
  (2) the camera's zone key (azimuth, elevation, distance) and the stored entries of the real cache file, by layer;
  (3) the entry the lookup returned: its cell mask on the real cells (against the cells really in the view) and its
      stop rung against the best fixed setting;
  (4) the method's picture against the full sort (difference x8, dB) and the frame time by part.

Data (read, never written), idea folder 231_splat_single_onion_cache, scene bonsai:
  cache     playground/_output/231_.../full/07_policy_bonsai/bonsai/onion.bin, read with the idea's own
            onion_core.read_onion (playground/231_splat_single_onion_cache/scripts/onion_core.py)
  cells     playground/_output/231_.../full/03_truth_bonsai/bonsai/cells.json
  views     playground/_output/231_.../full/02_views/bonsai/judged.csv
  masks     playground/_output/231_.../full/11_quality_bonsai/bonsai/keep/keep_onion.u64 and keep_frustum_t03.u64 (the
            cell mask each arm used on each judged view; the entry is found as the stored mask equal to the view's)
  counts    playground/_output/231_.../full/11_quality_bonsai/bonsai/quality.csv
  pictures  playground/_output/231_.../full/11_quality_bonsai/bonsai/dumps/view7025_full.f32, _onion.f32
  timing    winning_ideas/_output/231_.../full/15_time_bonsai/timing_bonsai.csv
  record    winning_ideas/231_splat_single_onion_cache/GRADUATION.md and full/reports/summary.md
Writes doc/repport/figures/winners/w231_steps.png (16 x 7 inches, 220 dpi).
"""
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import w183_steps as B  # noqa: E402  (helpers only)
import w220_steps as S2  # noqa: E402
import w232_steps as W232  # noqa: E402
from w183_steps import REPO, ORANGE, RUST, SLATE, GREY, DARK, FS_SMALL, Rectangle, Line2D, rel  # noqa: E402

IDEA, SCENE = "231_splat_single_onion_cache", "bonsai"
OC = B.load_by_path("x231_onion_core_fig", os.path.join(REPO, "playground", IDEA, "scripts", "onion_core.py"))
L0_C, L1_C = "#FBCFA4", "#94A3B8"
EXTRA_C, HOLE_C = "#FDE2C8", "#DC2626"


def bits(words, n):
    w = np.asarray(words, np.uint64).view(np.uint8)
    return np.unpackbits(w, bitorder="little")[:n].astype(bool)


def main():
    P = os.path.join(REPO, "playground", "_output", IDEA, "full")
    W = os.path.join(REPO, "winning_ideas", "_output", IDEA, "full")
    out = os.path.normpath(os.path.join(HERE, "..", "w231_steps.png"))
    q_dir = os.path.join(P, f"11_quality_{SCENE}", SCENE)
    vid = W232.find_median_view(os.path.join(q_dir, "screenshots"), SCENE, "onion")
    onion_path = os.path.join(P, f"07_policy_{SCENE}", SCENE, "onion.bin")
    o = OC.read_onion(onion_path)
    cells = json.load(open(os.path.join(P, f"03_truth_{SCENE}", SCENE, "cells.json")))
    C = int(cells["cells"])
    centre = np.array(cells["centre"], float).reshape(-1, 3)
    count = np.diff(np.array(cells["start"]))
    judged = S2.read_csv(os.path.join(P, "02_views", SCENE, "judged.csv"))
    ids = [int(r["view_id"]) for r in judged]
    vi = ids.index(vid)
    jr = judged[vi]
    eye, tgt, up = W232.view_pose(os.path.join(P, "02_views", SCENE, "judged.csv"), vid)
    keep_on = np.fromfile(os.path.join(q_dir, "keep", "keep_onion.u64"), np.uint64).reshape(len(ids), -1)[vi]
    keep_fr = np.fromfile(os.path.join(q_dir, "keep", "keep_frustum_t03.u64"), np.uint64).reshape(len(ids), -1)[vi]
    k_on, k_fr = bits(keep_on, C), bits(keep_fr, C)
    q = {r["arm"]: r for r in S2.read_csv(os.path.join(q_dir, "quality.csv")) if int(r["view_id"]) == vid}
    on = q["onion"]
    assert int(on["cells_kept"]) == int(k_on.sum()) and int(q["frustum_t03"]["cells_kept"]) == int(k_fr.sum())
    ent = [e for e in range(len(o["key"])) if np.array_equal(o["mask"][e], keep_on)]
    assert len(ent) == 1, ent
    e = ent[0]
    az, el, di, ly, lp = OC.zone_parts(int(o["key"][e]))
    tag, rung = int(o["tag"][e]), int(o["rung"][e])
    assert rung == int(on["rung"])
    ladder = np.asarray(o["ladder"], float)
    summ = open(os.path.join(W, "reports", "summary.md"), encoding="utf-8").read()
    m = re.search(rf"\*\*{SCENE}\*\* against const_best \(the gated baseline, stop ([\d.]+)\): ([\d.-]+) % faster", summ)
    stop_c, faster = float(m.group(1)), float(m.group(2))
    full = S2.load_f32(os.path.join(q_dir, "dumps", f"view{vid}_full.f32"))
    meth = S2.load_f32(os.path.join(q_dir, "dumps", f"view{vid}_onion.f32"))
    p = S2.psnr(meth, full)
    assert abs(p - float(on["psnr_vs_full"])) < 0.05, (p, on["psnr_vs_full"])
    T = os.path.join(W, f"15_time_{SCENE}", f"timing_{SCENE}.csv")
    trows = S2.read_csv(T)
    keys = ("total_ns", "decide_ns", "frustum_ns", "emit_ns", "sort_ns", "blend_ns")
    timed = sorted({int(x["view_id"]) for x in trows})
    tv = vid if vid in timed else timed[int(np.argsort(S2.ratios(trows, "onion", "const_best"))[len(timed) // 2])]
    pf, pc, pm = (S2.parts(trows, tv, a, keys) for a in ("full", "const_best", "onion"))
    n_l0, n_l1 = int((o["tag"] == 0).sum()), int((o["tag"] == 1).sum())
    extra_cells = int((k_on & ~k_fr).sum())
    holes = int((k_fr & ~k_on).sum())
    print(f"view {vid} (judged row {vi}): entry {e} key az {az} el {el} di {di} layer {tag} rung {rung}; cells "
          f"{int(k_on.sum())} kept, {int(k_fr.sum())} in view, extra {extra_cells}, in-view not kept {holes}; "
          f"psnr {p:.2f}; times {pf['total_ns']:.0f}/{pc['total_ns']:.0f}/{pm['total_ns']:.0f} ms (view {tv})")

    titles = ["1  The scene in 4096 cells", "2  Find the camera's zone", "3  The entry: cells and a stop",
              "4  Picture and frame time"]
    subs = [f"real Bonsai, 866,002 splats, judged view {vid}", f"the real cache file: {len(o['key'])} stored entries",
            f"entry of zone ({az}, {el}, {di}), layer {tag}", "against full sort and best fixed"]
    sp = B.Strip(4, titles, subs)

    # ---- panel 1
    a1 = sp.axes(0, 0.13, 0.49, 0.74, 0.36)
    a1.imshow(np.clip(full, 0, 1))
    a1.axis("off")
    a1.set_title("full sort (every blob)", fontsize=FS_SMALL, color=SLATE, pad=2)
    sp.text(0, 0.472, [f"The splats sit in {C:,} cells of about {int(np.median(count))}.",
                       "Each frame needs two choices: which cells to",
                       "draw and when a pixel stops blending. One",
                       "cache, filed by where the camera stands,",
                       "answers both at once."])
    sp.legend(0, [Rectangle((0, 0), 1, 1, fc=ORANGE), Rectangle((0, 0), 1, 1, fc="#CBD5E1")],
              ["cell drawn (panel 3)", "cell not drawn"], 0.300)

    # ---- panel 2: the zone grid of the real cache
    a2 = sp.axes(1, 0.19, 0.53, 0.77, 0.30)
    els = sorted({OC.zone_parts(int(k))[1] for k in o["key"]})
    dis = sorted({OC.zone_parts(int(k))[2] for k in o["key"]})
    rows = [(ee, dd) for ee in els for dd in dis]
    grid = np.full((len(rows), 24), -1)
    for kk, tg in zip(o["key"], o["tag"]):
        a_, e_, d_, _, _ = OC.zone_parts(int(kk))
        grid[rows.index((e_, d_)), a_] = tg
    col = {-1: "#FFFFFF", 0: L0_C, 1: L1_C}
    for r_ in range(len(rows)):
        for c_ in range(24):
            a2.add_patch(Rectangle((c_, r_), 0.92, 0.88, fc=col[int(grid[r_, c_])], ec="#E2E8F0", lw=0.4))
    rr = rows.index((el, di))
    a2.add_patch(Rectangle((az - 0.15, rr - 0.15), 1.22, 1.18, fill=False, ec=RUST, lw=2.0))
    a2.set_xlim(-0.2, 24.2)
    a2.set_ylim(len(rows) + 0.1, -0.2)
    a2.set_xticks([0, 6, 12, 18, 23.5])
    a2.set_xticklabels(["0", "90", "180", "270", "360"], fontsize=7.5)
    a2.set_yticks(np.arange(len(rows)) + 0.45)
    a2.set_yticklabels([f"{10 * ee - 90}-{10 * ee - 80}, {dd - 128:+d}" for ee, dd in rows], fontsize=7)
    a2.set_ylabel("elevation, distance bin", fontsize=8, color=SLATE, labelpad=1)
    a2.set_xlabel("azimuth around the scene (15 degree bins)", fontsize=8.5, color=SLATE, labelpad=1)
    a2.tick_params(length=2, colors=SLATE)
    for s_ in a2.spines.values():
        s_.set_visible(False)
    sp.text(1, 0.452, [f"Camera at azimuth {float(jr['azimuth_deg']):.0f}, elevation {float(jr['elevation_deg']):.0f} degrees,",
                       f"distance {float(jr['distance']):.1f}: zone ({az}, {el}, {di}), one 32-bit key.",
                       f"Its entry was stored at build time from the",
                       f"train views of its ring of 9 zones (layer 1).",
                       "A miss would ask the small trees and write back."])
    sp.legend(1, [Rectangle((0, 0), 1, 1, fc=L0_C), Rectangle((0, 0), 1, 1, fc=L1_C),
                  Rectangle((0, 0), 1, 1, fc="white", ec=GREY), Rectangle((0, 0), 1, 1, fill=False, ec=RUST, lw=2)],
              [f"layer 0: own zone ({n_l0})", f"layer 1: ring merged ({n_l1})", "no entry",
               "this camera's zone"], 0.300, ncol=2)

    # ---- panel 3: the entry's cells and stop
    a3 = sp.axes(2, 0.03, 0.49, 0.56, 0.36)
    inside = k_fr
    u = up / np.linalg.norm(up)
    e1 = np.cross(u, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    c2 = np.stack([centre @ e1, centre @ e2], -1)
    s = 2.0 + 16.0 * count / count.max()
    groups = [(~k_on & ~inside, "#CBD5E1"), (k_on & ~inside, EXTRA_C), (k_on & inside, ORANGE), (~k_on & inside, HOLE_C)]
    for msk, cc in groups:
        a3.scatter(c2[msk, 0], c2[msk, 1], s=s[msk], color=cc, lw=0, alpha=0.9)
    eye2 = np.array([eye @ e1, eye @ e2])
    a3.plot(*eye2, marker="o", ms=8, mfc=DARK, mec="white", mew=1.2, zorder=5)
    tg2 = np.array([tgt @ e1, tgt @ e2])
    a3.annotate("", xy=eye2 + (tg2 - eye2) * 0.35, xytext=eye2, arrowprops=dict(arrowstyle="-|>", color=DARK, lw=1.2))
    lo = np.minimum(c2.min(0), eye2) - 0.4
    hi = np.maximum(c2.max(0), eye2) + 0.4
    cx, cy = (lo + hi) / 2
    r = (hi - lo).max() / 2
    a3.set_xlim(cx - r, cx + r)
    a3.set_ylim(cy - r, cy + r)
    a3.set_aspect("equal")
    a3.set_xticks([])
    a3.set_yticks([])
    for s_ in a3.spines.values():
        s_.set_color("#E2E8F0")
    a3.set_title("cells from above", fontsize=FS_SMALL, color=SLATE, pad=2)
    a3l = sp.axes(2, 0.70, 0.53, 0.27, 0.30)
    yy = np.arange(len(ladder))
    a3l.barh(yy, ladder, color=["#E2E8F0"] * len(ladder), height=0.7)
    ci = int(np.argmin(np.abs(ladder - stop_c)))
    a3l.barh([ci], [ladder[ci]], color=GREY, height=0.7)
    a3l.barh([rung], [ladder[rung]], color=ORANGE, height=0.7)
    a3l.set_yticks(yy)
    a3l.set_yticklabels([f"{v:g}" for v in ladder], fontsize=7)
    a3l.invert_yaxis()
    a3l.set_xticks([])
    a3l.set_title("stop ladder", fontsize=FS_SMALL, color=SLATE, pad=2)
    for s_ in ("top", "right", "bottom"):
        a3l.spines[s_].set_visible(False)
    sp.text(2, 0.472, [f"Cells: the entry keeps {int(k_on.sum()):,} (a zone-wide mask);",
                       f"{int(k_fr.sum()):,} are in this exact view, {extra_cells:,} kept are",
                       f"outside it, {holes} in view are dropped. Stop: rung {rung}",
                       f"({ladder[rung]:g}) against the best fixed {stop_c:g}.",
                       f"Splats walked {int(on['splats_walked']):,} of 866,002."])
    sp.legend(2, [Rectangle((0, 0), 1, 1, fc=ORANGE), Rectangle((0, 0), 1, 1, fc=EXTRA_C),
                  Rectangle((0, 0), 1, 1, fc="#CBD5E1"), Rectangle((0, 0), 1, 1, fc=HOLE_C),
                  Rectangle((0, 0), 1, 1, fc=GREY)],
              ["kept, in the view", "kept, outside the view", "dropped", f"in view, dropped ({holes})",
               "best fixed stop"], 0.300, ncol=2)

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
    S2.time_bars(a4b, [pf, pc, pm], ["full sort", "best fixed", "method"])
    which = "This view" if tv == vid else f"Timed view {tv} (the median ratio)"
    sp.text(3, 0.405, [f"{which}: {pm['total_ns']:.0f} ms against",
                       f"{pc['total_ns']:.0f} ms for the best fixed setting; the lookup",
                       f"takes {1000 * pm['decide_ns']:.0f} us inside the frame."])
    sp.legend(3, [Rectangle((0, 0), 1, 1, fc=c) for _, _, c in S2.PARTS], [n for _, n, _ in S2.PARTS], 0.300, ncol=2)

    result = ("Per frame: one key from the camera's place, one lookup in the cache; the entry gives the cells to draw and "
              "the stop; a miss asks small trees and writes the answer back (warm cache); lookup inside the frame time. "
              "Recorded (full run 2026-11-30, Turbo, 512 x 512, one-core CPU renderer): 2 to 3 % faster than each "
              "scene's best fixed setting on three scenes, level on the fourth (Bonsai 3.31, Truck 1.97, Garden -0.27, "
              "Stump 2.35 %), 96 of 96 judged views at 30 dB or more; a reported arm with the exact cell "
              "test was faster still (1.2 to 3.2 %).")
    source = (f"Source: cache {rel(onion_path)} read with the idea's onion_core.read_onion; cells "
              f"{rel(os.path.join(P, f'03_truth_{SCENE}', SCENE, 'cells.json'))}; camera "
              f"{rel(os.path.join(P, '02_views', SCENE, 'judged.csv'))} (view {vid}); masks "
              f"{rel(os.path.join(q_dir, 'keep'))}/keep_onion.u64 and keep_frustum_t03.u64 (the entry is the stored mask "
              f"equal to the view's); counts {rel(os.path.join(q_dir, 'quality.csv'))}; pictures "
              f"{rel(os.path.join(q_dir, 'dumps'))}/view{vid}_*.f32 (PSNR recomputed {p:.2f} dB, as the record); times "
              f"{rel(T)}; best fixed stop and result {rel(os.path.join(W, 'reports', 'summary.md'))} and "
              f"winning_ideas/{IDEA}/GRADUATION.md. View picked: the run's own median-quality view of onion (its "
              f"screenshot pick)" + ("" if tv == vid else f"; not timed, so the bars use timed view {tv}, the median "
                                     f"onion / best fixed ratio") + ". Panel 3 is a top-down projection of the real "
              f"cell centres; nothing is schematic.")
    sp.footer(result, source)
    sp.save(out)


if __name__ == "__main__":
    main()
