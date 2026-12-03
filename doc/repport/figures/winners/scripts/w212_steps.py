"""Steps figure for winner 212 (idea 211's one-call shared cache, re-timed on 27 new camera paths and judged on the mean
frame and the worst path): one row of 4 panels.

  (1) the real scene S160_single from above with the 27 new camera paths (never timed by 209 or 211);
  (2) one parity frame of the method: every kept copy's lookup in the shared store, the misses answered in one GPU call;
  (3) every timed sample at 160 copies, three arms (live frustum culling, 209's store, the batched store), sorted: the
      batched store has no slow tail, so its mean sits near its median;
  (4) per path: mean frame of the batched store over live frustum culling, 27 paths at 160 and 640 copies, all below 1.

Data (read, never written):
  scene       playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/S160_single/S160_single.scene.txt
  paths       playground/_output/212_batched_cache_mean_frame/full/02_scenes/S160_single/*.path.txt (27 new paths)
  plans/eyes  playground/_output/212_batched_cache_mean_frame/full/04_parity/S160_single/S160_single_plans.csv
  timing      playground/_output/212_batched_cache_mean_frame/full/05_timing/S160_single and S640_single/*_seed*.csv
  record      winning_ideas/212_batched_cache_mean_frame/GRADUATION.md; 07_summary/summary.md (gate lines, pooled means)

Helpers come from w209_steps.py. Writes doc/repport/figures/winners/w212_steps.png (16 x 7 inches, 220 dpi).
"""
import glob
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w209_steps as W  # noqa: E402
from w209_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, LINE, C_HIT, C_ANS,  # noqa: E402
                        C_WHOLE, C_OUT, SKY, PALE_GREEN, rel)
from w211_steps import read_rows  # noqa: E402

P212 = os.path.join(W.REPO, "playground", "_output", "212_batched_cache_mean_frame", "full")
C_LIVE = "#64748B"
C_209 = GREY
C_212 = ORANGE


def samples(folder, arms):
    out = {a: [] for a in arms}
    per_path = {}
    for p in glob.glob(os.path.join(folder, "*_seed*.csv")):
        b = os.path.basename(p)
        if "_cold" in b or "profile" in b or "_stats" in b or not b.endswith(".csv"):
            continue
        name = b.split("_seed")[0]
        for r in read_rows(p):
            if r["phase"] == "timed" and r["arm"] in out:
                v = float(r["frame_ns"]) / 1000.0
                out[r["arm"]].append(v)
                per_path.setdefault(name, {}).setdefault(r["arm"], []).append(v)
    return {a: np.array(v) for a, v in out.items()}, {k: {a: float(np.mean(v)) for a, v in d.items()}
                                                      for k, d in per_path.items()}


def main():
    D = W.common_data(out_root=P212, parity_sub="04_parity",
                      scene_root=os.path.join(P212, "02_scenes"),
                      scene_txt=os.path.join(W.P209, "02_scenes", "S160_single", "S160_single.scene.txt"))
    plans, frames, pool, M, lo, hi = D["plans"], D["frames"], D["pool"], D["M"], D["lo"], D["hi"]
    fi = W.pick_frame(frames, plans)
    fr, pl = frames[fi], plans[fi]
    cam = D["rows"][fi]
    C = len(M)
    path_files = sorted(glob.glob(os.path.join(P212, "02_scenes", "S160_single", "S160_single.*.path.txt")))
    print(f"{len(path_files)} paths; parity path {os.path.basename(D['path_file'])}, frame {pl['frame']}: kept "
          f"{pl['kept']}, hits {pl['hits']}, misses {pl['misses']}, answered {pl['answered']}, whole {pl['whole']}, "
          f"calls {pl['calls']}")
    arms = ["obj_frustum", "shared", "shared_batch"]
    s160, pp160 = samples(os.path.join(P212, "05_timing", "S160_single"), arms)
    _s640, pp640 = samples(os.path.join(P212, "05_timing", "S640_single"), arms)
    for a in arms:
        print(f"S160 {a}: n={len(s160[a])} mean {s160[a].mean():.1f} median {np.median(s160[a]):.1f} us")
    r160 = np.sort([d["shared_batch"] / d["obj_frustum"] for d in pp160.values()])
    r640 = np.sort([d["shared_batch"] / d["obj_frustum"] for d in pp640.values()])
    print(f"per-path mean ratio vs live frustum: S160 median {np.median(r160):.3f} worst {r160.max():.3f}; "
          f"S640 median {np.median(r640):.3f} worst {r640.max():.3f}")

    fig, over, xs, pw = W.strip(4)
    W.titles(over, xs, ["1  27 new camera paths", "2  Look up, then one call", "3  Every sample, three ways",
                        "4  Every path beats live culling"],
             [f"real scene: {C} copies of T100k_1, from above", f"one frame ({pl['frame']}) of a new path, 160 copies",
              "all timed samples at 160 copies (8 frames each)", "mean frame per path, 160 and 640 copies"])

    # ---- panel 1: the paths
    a1 = fig.add_axes([xs[0] + 0.006, 0.435, pw - 0.012, 0.455])
    a1.set_aspect("equal")
    a1.axis("off")
    polys = [W.footprint(M[c], lo[c], hi[c], (D["pool_m"]["T100k_1"]["box_min"], D["pool_m"]["T100k_1"]["box_max"]))
             for c in range(C)]
    a1.add_collection(W.PolyCollection(polys, facecolors=C_OUT, edgecolors=GREY, linewidths=0.5, zorder=2))
    allp = []
    for p in path_files:
        rows = np.loadtxt(p, ndmin=2)
        allp.append(rows[:, [0, 2]])
        jump = np.r_[False, np.linalg.norm(np.diff(rows[:, [0, 2]], axis=0), axis=1) > 5.0]
        seg = np.split(rows[:, [0, 2]], np.flatnonzero(jump))
        main_ = p == D["path_file"]
        for s_ in seg:
            a1.plot(s_[:, 0], s_[:, 1], color=ORANGE if main_ else SKY, lw=3.2 if main_ else 1.5,
                    alpha=1.0 if main_ else 0.8, zorder=4 if main_ else 3)
    xy = np.concatenate(allp + [lo[:, [0, 2]], hi[:, [0, 2]]])
    a1.set_xlim(xy[:, 0].min() - 4, xy[:, 0].max() + 4)
    a1.set_ylim(xy[:, 1].min() - 4, xy[:, 1].max() + 4)
    a1.plot([cam[0]], [cam[2]], marker="o", ms=8, mfc=DARK, mec="white", mew=1.3, zorder=6)
    W.ptext(over, xs[0], 0.41, ["9 kinds of camera move (mix, slow, fast,",
                                "in place) x 3 new seeds = 27 paths per",
                                "scene, never timed by ideas 209 or 211.",
                                "Same scenes: 160 and 640 copies."])
    h1 = [Line2D([], [], color=SKY, lw=1.2), Line2D([], [], color=ORANGE, lw=2.0),
          Line2D([], [], marker="o", ls="", mfc=DARK, mec="white", ms=8), Rectangle((0, 0), 1, 1, fc=C_OUT, ec=GREY)]
    W.keep_legend(over, h1, ["a new camera path", "the path of panel 2", "its camera, frame " + str(pl["frame"]),
                             "one copy (box footprint)"], loc="upper left", bbox_to_anchor=(xs[0] + 0.004, 0.32),
                  fontsize=9, frameon=False, ncol=2, handlelength=1.3, columnspacing=0.8)

    # ---- panel 2: the store map, then one call
    a2 = fig.add_axes([xs[1] + 0.006, 0.435, pw - 0.012, 0.455])
    lmin = float(np.floor(np.log2(min(fr["du"].min(), min(p["du"] for p in pool)))))
    lmax = float(np.log2(max(fr["du"].max(), max(p["du"] for p in pool)))) + 0.3
    W.draw_store_map(a2, fr, pool, D["meshes"][0], D["rig_of"][0], lmin, lmax)
    W.ptext(over, xs[1], 0.41, [f"{pl['kept']} copies in view: {pl['hits']} hit a stored answer,",
                                f"{pl['misses']} miss ({len(fr['ranked'])} keys). The {pl['calls']} biggest keys go to",
                                f"the network as one GPU call; {pl['answered']} copies get a",
                                f"fresh list; drawn whole this frame: {pl['whole']}."])
    h2 = [Line2D([], [], marker="o", ls="", mfc=C_HIT, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_ANS, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_WHOLE, mec="white", ms=8),
          Rectangle((0, 0), 1, 1, fc=PALE_GREEN, ec=GREEN), Line2D([], [], color=GREY, lw=1.0)]
    W.keep_legend(over, h2, [f"hit ({pl['hits']})", f"answered now ({pl['answered']})", f"drawn whole ({pl['whole']})",
                             "stored answer (its ball)", "ring: distance (mesh units)"], loc="upper left",
                  bbox_to_anchor=(xs[1] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    # ---- panel 3: sorted samples
    a3 = fig.add_axes([xs[2] + 0.050, 0.50, pw - 0.065, 0.37])
    for a, col, lab in (("obj_frustum", C_LIVE, "live frustum culling"), ("shared", C_209, "209's store"),
                        ("shared_batch", C_212, "batched store (212)")):
        v = np.sort(s160[a])
        q = (np.arange(len(v)) + 0.5) / len(v) * 100
        a3.plot(q, v, color=col, lw=2.0)
        a3.axhline(v.mean(), color=col, lw=1.0, ls=(0, (4, 2)))
    a3.set_yscale("log")
    a3.set_xlim(0, 100)
    a3.set_xlabel("share of samples, fastest first (%)", fontsize=9, color=SLATE)
    a3.set_ylabel("frame time (us)", fontsize=9, color=SLATE)
    a3.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a3.spines[s_].set_visible(False)
    m = {a: s160[a].mean() for a in arms}
    W.ptext(over, xs[2], 0.41, [f"Means (dashed): live {m['obj_frustum']:.0f} us, 209's store",
                                f"{m['shared']:.0f} us, batched {m['shared_batch']:.0f} us. 209's slow",
                                "tail (frames waiting on many calls) lifts",
                                "its mean; the one call removes the tail."])
    h3 = [Line2D([], [], color=C_LIVE, lw=2), Line2D([], [], color=C_209, lw=2), Line2D([], [], color=C_212, lw=2),
          Line2D([], [], color=DARK, lw=1, ls=(0, (4, 2)))]
    W.keep_legend(over, h3, ["live frustum culling", "209's store (16 calls)", "batched store (212)", "mean of the arm"],
                  loc="upper left", bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2,
                  handlelength=1.4, columnspacing=0.8)

    # ---- panel 4: per path ratio against live frustum culling
    a4 = fig.add_axes([xs[3] + 0.050, 0.50, pw - 0.065, 0.37])
    a4.plot(np.arange(len(r160)), r160, "o", ms=5.5, color=ORANGE, mec="white", mew=0.4)
    a4.plot(np.arange(len(r640)), r640, "s", ms=5.5, color=RUST, mec="white", mew=0.4)
    a4.axhline(1.0, color=DARK, lw=1.2, ls=(0, (4, 2)))
    a4.text(0.5, 1.02, "same time as live culling", fontsize=8.5, color=DARK, va="bottom")
    a4.set_ylim(0, 1.15)
    a4.set_xlim(-1, 27)
    a4.set_xlabel("camera path, best first", fontsize=9, color=SLATE)
    a4.set_ylabel("mean frame, batched store\nover live frustum culling", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    W.ptext(over, xs[3], 0.41, ["All 27 paths below 1 at both sizes. Gate",
                                "(worst of 3 seeds): mean frame 0.40 and",
                                "0.33 of live culling; slowest path 0.52",
                                "and 0.43. No path got slower."])
    h4 = [Line2D([], [], marker="o", ls="", color=ORANGE, ms=7), Line2D([], [], marker="s", ls="", color=RUST, ms=7)]
    W.keep_legend(over, h4, ["one path, 160 copies", "one path, 640 copies"], loc="upper left",
                  bbox_to_anchor=(xs[3] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    cost = (f"Per frame: per-object frustum test, one lookup per kept copy in the shared store, at most one GPU call for "
            f"the frame's missing keys, then one draw per copy. Recorded (2026-11-26, 27 new paths, Turbo, gate on the "
            f"mean frame fixed before the run): average frames 61 to 67 % shorter than live frustum culling (0.40 and "
            f"0.33), 69 and 67 % shorter than 209's store; tested on copies of one model only.")
    source = (f"Source: scene {rel(D['scene_txt'])}; paths {rel(os.path.join(P212, '02_scenes', 'S160_single'))}/*.path.txt "
              f"(jumps over 5 units drawn as breaks); frame {pl['frame']} of {rel(D['plans_csv'])} with store states "
              f"from a replay of idea 209's rule (counts equal to the plans every frame); samples and per-path means "
              f"from the timed rows of {rel(os.path.join(P212, '05_timing'))}/S160_single and S640_single (arms "
              f"obj_frustum, shared, shared_batch; seeds pooled, so per-path points may differ slightly from the gate's "
              f"worst-seed figures); gate numbers from {rel(os.path.join(P212, '07_summary', 'summary.md'))} and "
              f"winning_ideas/212_batched_cache_mean_frame/GRADUATION.md. Frame picked as in 209 (most even hits and "
              f"misses among frames with hits, answers and whole copies). Schematic: copies drawn as box footprints; the "
              f"store map's wedges in direction and distance only, the mesh at its centre not to scale.")
    W.bottom(over, cost, source)
    out = os.path.join(W.OUT_DIR, "w212_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
