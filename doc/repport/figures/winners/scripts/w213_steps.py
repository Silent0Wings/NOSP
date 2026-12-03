"""Steps figure for winner 213 (the batched shared cache on MIXED scenes of nine meshes, with two faults fixed): one row
of 4 panels.

  (1) the real mixed scene S160_mixed (160 objects, nine meshes) from above, one parity camera and its view cone;
  (2) one store per mesh (fix B: the owner of an entry is the copy's mesh): nine small store maps, each with its own
      copies' lookups and its own stored answers;
  (3) the frame's answers grouped by mesh for the one call: each answer's list has its mesh's part count as capacity
      (fix A: a reused list buffer must have exactly its mesh's size);
  (4) what it gave: mean frame per path against live frustum culling and against the fixed shared store (one call per
      answer), 27 paths at 160 and 640 objects.

Data (read, never written):
  scene       playground/_output/209_many_copies_shared_cache_timed/full/02_scenes/S160_mixed/S160_mixed.scene.txt
  paths       playground/_output/213_batched_cache_mixed_scenes/full/02_scenes/S160_mixed/*.path.txt
  plans/eyes  playground/_output/213_batched_cache_mixed_scenes/full/04_parity/S160_mixed/S160_mixed_plans.csv
  answers     the same folder's S160_mixed_parity.csv (owner mesh, key, listed parts; shared and shared_batch rows)
  parts       playground/_output/95_occlusion_mesh_size_tiers/full/07_prepare/<mesh>/groups.csv (parts per mesh)
  timing      playground/_output/213_batched_cache_mixed_scenes/full/05_timing/S160_mixed and S640_mixed/*_seed*.csv
  record      winning_ideas/213_batched_cache_mixed_scenes/GRADUATION.md and README.md; 07_summary/summary.md

Helpers come from w209_steps.py. Writes doc/repport/figures/winners/w213_steps.png (16 x 7 inches, 220 dpi).
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w209_steps as W  # noqa: E402
from w209_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, LINE, C_HIT, C_ANS,  # noqa: E402
                        C_WHOLE, C_OUT, PALE_GREEN, rel)
from w211_steps import read_rows  # noqa: E402
from w212_steps import samples  # noqa: E402

P213 = os.path.join(W.REPO, "playground", "_output", "213_batched_cache_mixed_scenes", "full")
P95P = os.path.join(W.REPO, "playground", "_output", "95_occlusion_mesh_size_tiers", "full", "07_prepare")
MESH_COL = ["#E8701A", "#9A3412", "#F4A261", "#0EA5E9", "#1D4ED8", "#7DD3FC", "#15803D", "#86EFAC", "#7C3AED"]


def main():
    D = W.common_data(scene_key="S160_mixed", out_root=P213, parity_sub="04_parity",
                      scene_root=os.path.join(P213, "02_scenes"),
                      scene_txt=os.path.join(W.P209, "02_scenes", "S160_mixed", "S160_mixed.scene.txt"))
    plans, frames, pool, M, lo, hi = D["plans"], D["frames"], D["pool"], D["M"], D["lo"], D["hi"]
    mesh_of, names = D["mesh_of"], D["names"]
    fi = W.pick_frame(frames, plans)
    fr, pl = frames[fi], plans[fi]
    cam = D["rows"][fi]
    C = len(M)
    nm = len(names)
    parts = {k: sum(1 for _ in open(os.path.join(P95P, names[k], "groups.csv"))) - 1 for k in names}
    print("parts per mesh:", {names[k]: parts[k] for k in names})
    rows = [r for r in read_rows(os.path.join(P213, "04_parity", "S160_mixed", "S160_mixed_parity.csv"))
            if int(r["frame"]) == pl["frame"]]
    ans = [r for r in rows if r["arm"] == "shared_batch"]
    ans_shared = sorted((int(r["owner"]), int(r["key"]), int(r["listed"])) for r in rows if r["arm"] == "shared")
    assert sorted((int(r["owner"]), int(r["key"]), int(r["listed"])) for r in ans) == ans_shared
    assert sorted((int(r["owner"]), int(r["key"])) for r in ans) == sorted(fr["answer"])
    meshes_in_call = sorted(set(int(r["owner"]) for r in ans))
    print(f"frame {pl['frame']}: kept {pl['kept']}, hits {pl['hits']}, misses {pl['misses']} ({len(fr['ranked'])} keys), "
          f"answered {pl['answered']}, whole {pl['whole']}, calls {pl['calls']}, meshes in the call {len(meshes_in_call)}")
    kept_per_mesh = np.bincount(fr["mesh"], minlength=nm)
    arms = ["obj_frustum", "shared", "shared_batch"]
    _a, pp160 = samples(os.path.join(P213, "05_timing", "S160_mixed"), arms)
    _b, pp640 = samples(os.path.join(P213, "05_timing", "S640_mixed"), arms)
    R = {}
    for key, pp in (("160", pp160), ("640", pp640)):
        R[key] = (np.sort([d["shared_batch"] / d["obj_frustum"] for d in pp.values()]),
                  np.sort([d["shared_batch"] / d["shared"] for d in pp.values()]))
        print(f"S{key}_mixed: {len(pp)} paths; vs live median {np.median(R[key][0]):.3f} worst {R[key][0].max():.3f}; "
              f"vs fixed shared median {np.median(R[key][1]):.3f} worst {R[key][1].max():.3f}")

    fig, over, xs, pw = W.strip(4)
    W.titles(over, xs, ["1  Nine meshes in one scene", "2  One store per mesh", "3  One call, lists sized per mesh",
                        "4  Mixed scenes held"],
             [f"real scene S160_mixed: {C} objects, frame {pl['frame']}", "each mesh's copies, in that mesh's frame",
              f"the frame's {len(ans)} answers, by mesh", "mean frame per path, 160 and 640 objects"])

    # ---- panel 1
    a1 = fig.add_axes([xs[0] + 0.006, 0.47, pw - 0.012, 0.42])
    kept = set(int(c) for c in fr["ids"])

    def col1(c):
        return MESH_COL[mesh_of[c]] if c in kept else C_OUT
    W.scene_panel(a1, M, lo, hi, mesh_of, D["pool_m"], names, fr, cam, colour_of=col1)
    W.ptext(over, xs[0], 0.455, [f"The frustum test keeps {pl['kept']} of {C} objects.",
                                 "Nine different meshes (T100k to T500k",
                                 "tiers), each drawn with its own network."])
    h1 = [Rectangle((0, 0), 1, 1, fc=MESH_COL[k]) for k in range(nm)]
    W.keep_legend(over, h1, [f"{names[k]} ({kept_per_mesh[k]})" for k in range(nm)], loc="upper left",
                  bbox_to_anchor=(xs[0] + 0.002, 0.355), fontsize=9, frameon=False, ncol=3, handlelength=1.0,
                  columnspacing=0.6, handletextpad=0.4, title="kept objects per mesh (grey: outside)",
                  title_fontsize=9)

    # ---- panel 2: nine small store maps
    lmin = float(np.floor(np.log2(min(fr["du"].min(), min(p["du"] for p in pool)))))
    lmax = float(np.log2(max(fr["du"].max(), max(p["du"] for p in pool)))) + 0.3
    gw = (pw - 0.016) / 3
    gh = 0.14
    for k in range(nm):
        r_, c_ = divmod(k, 3)
        ax = fig.add_axes([xs[1] + 0.008 + c_ * gw, 0.752 - r_ * gh, gw, gh - 0.022])
        W.draw_store_map(ax, fr, pool, D["meshes"][k], D["rig_of"][k], lmin, lmax, sub=k, mesh_rgb=MESH_COL[k],
                         ms=3.2, label_rings=False)
        ax.text(0, -(W.R0 + lmax - lmin + 0.2), names[k], fontsize=9, color=MESH_COL[k], ha="center", va="top",
                fontweight="bold")
    W.ptext(over, xs[1], 0.41, [f"A copy only reuses answers of its own mesh:",
                                f"{pl['hits']} hits, {pl['misses']} misses. Fix B: the replay",
                                "that checks the tool now keeps one table",
                                "per mesh (209's kept one for all)."])
    h2 = [Line2D([], [], marker="o", ls="", mfc=C_HIT, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_ANS, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_WHOLE, mec="white", ms=8),
          Rectangle((0, 0), 1, 1, fc=PALE_GREEN, ec=GREEN)]
    W.keep_legend(over, h2, [f"hit ({pl['hits']})", f"answered now ({pl['answered']})", f"drawn whole ({pl['whole']})",
                             "stored answer of this mesh"], loc="upper left", bbox_to_anchor=(xs[1] + 0.004, 0.32),
                  fontsize=9, frameon=False, ncol=2, handlelength=1.2, columnspacing=0.8)

    # ---- panel 3: the call, grouped by mesh
    a3 = fig.add_axes([xs[2] + 0.050, 0.50, pw - 0.065, 0.37])
    ans.sort(key=lambda r: (int(r["owner"]), -int(r["listed"])))
    x = np.arange(len(ans))
    own = np.array([int(r["owner"]) for r in ans])
    lst = np.array([int(r["listed"]) for r in ans])
    cap = np.array([parts[o] for o in own])
    a3.bar(x, cap, color="white", edgecolor=[MESH_COL[o] for o in own], linewidth=1.2, width=0.8, zorder=1)
    a3.bar(x, lst, color=[MESH_COL[o] for o in own], width=0.8, zorder=2)
    a3.set_xticks([])
    a3.set_xlim(-0.7, len(ans) - 0.3)
    a3.set_ylim(0, cap.max() * 1.08)
    a3.set_xlabel("answer, grouped by mesh (colours as in panel 1)", fontsize=9, color=SLATE)
    a3.set_ylabel("parts", fontsize=9, color=SLATE)
    a3.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a3.spines[s_].set_visible(False)
    W.ptext(over, xs[2], 0.41, [f"{len(ans)} answers from {len(meshes_in_call)} meshes go out in one call",
                                "(one dispatch per mesh inside it). Each list",
                                "lives in a buffer of its mesh's part count;",
                                "fix A reuses a buffer only of that exact size."])
    h3 = [Rectangle((0, 0), 1, 1, fc=GREY), Rectangle((0, 0), 1, 1, fc="white", ec=GREY, lw=1.2)]
    W.keep_legend(over, h3, ["parts the answer keeps", "the mesh's parts (buffer size)"], loc="upper left",
                  bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1, handlelength=1.2)

    # ---- panel 4
    a4 = fig.add_axes([xs[3] + 0.050, 0.50, pw - 0.065, 0.37])
    a4.plot(np.arange(27), R["160"][0], "o", ms=5, color=ORANGE, mec="white", mew=0.4)
    a4.plot(np.arange(27), R["640"][0], "s", ms=5, color=RUST, mec="white", mew=0.4)
    a4.plot(np.arange(27), R["160"][1], "o", ms=5, mfc="white", mec=ORANGE, mew=1.2)
    a4.plot(np.arange(27), R["640"][1], "s", ms=5, mfc="white", mec=RUST, mew=1.2)
    a4.axhline(1.0, color=DARK, lw=1.2, ls=(0, (4, 2)))
    a4.set_ylim(0, 1.2)
    a4.set_xlim(-1, 27)
    a4.set_xlabel("camera path, best first (each series sorted)", fontsize=9, color=SLATE)
    a4.set_ylabel("mean frame of the batched store\nover the baseline", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    W.ptext(over, xs[3], 0.41, ["Gate (worst of 3 seeds): 0.50 and 0.41 of",
                                "live culling; slowest path 0.91 and 0.59.",
                                "Against the fixed store (one call per answer)",
                                "only 0.963 and 0.926; a few paths 1.04-1.06."])
    h4 = [Line2D([], [], marker="o", ls="", color=ORANGE, ms=7), Line2D([], [], marker="o", ls="", mfc="white", mec=ORANGE, mew=1.2, ms=7),
          Line2D([], [], marker="s", ls="", color=RUST, ms=7), Line2D([], [], marker="s", ls="", mfc="white", mec=RUST, mew=1.2, ms=7)]
    W.keep_legend(over, h4, ["160, vs live culling", "160, vs fixed store", "640, vs live culling", "640, vs fixed store"],
                  loc="upper left", bbox_to_anchor=(xs[3] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2,
                  handlelength=1.2, columnspacing=0.8)

    cost = ("Per frame: frustum test, one lookup per kept object in its own mesh's store, at most one GPU call for the "
            "frame's missing keys (grouped by mesh), one draw per object. Recorded (2026-11-27, mixed scenes of nine "
            "meshes, 27 new paths per scene, Turbo): average frames 50 to 59 % shorter than live frustum culling, but "
            "only 3.7 to 7.4 % shorter than the fixed shared store.")
    source = (f"Source: scene {rel(D['scene_txt'])} (idea 209's mixed scene, pinned); camera "
              f"{rel(D['path_file'])}, frame {pl['frame']}; plans {rel(D['plans_csv'])}; answers and listed parts "
              f"from {rel(os.path.join(P213, '04_parity', 'S160_mixed', 'S160_mixed_parity.csv'))} (shared_batch rows, "
              f"equal to the shared rows); store states from a replay of the rule with one table per mesh (fix B), "
              f"counts equal to the plans every frame; parts per mesh from {rel(P95P)}/<mesh>/groups.csv; per-path means "
              f"recomputed from the timed rows of {rel(os.path.join(P213, '05_timing'))} (arms obj_frustum, shared, "
              f"shared_batch; seeds pooled); gate numbers from {rel(os.path.join(P213, '07_summary', 'summary.md'))} and "
              f"winning_ideas/213_batched_cache_mixed_scenes/GRADUATION.md. Frame picked as in 209. Schematic: objects "
              f"as box footprints; store maps in direction and distance only, the meshes at their centres not to scale.")
    W.bottom(over, cost, source)
    out = os.path.join(W.OUT_DIR, "w213_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
