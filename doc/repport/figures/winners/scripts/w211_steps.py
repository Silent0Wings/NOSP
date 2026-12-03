"""Steps figure for winner 211 (shared cache, the frame's network answers sent as one batched call): one row of 4 panels.

  (1) the shared store lookup of one parity frame (the same rule and counts as idea 209; the batch arm's plans equal it);
  (2) the frame's 16 answers, each a list of visible parts from the network; 209 issued them as 16 dispatches, 211 as one;
  (3) the network wait of every frame with answers on the parity path (all timed rounds, 3 model seeds): 209's arm
      against the batch arm, from the tool's per-frame profile rows;
  (4) what it gave over the 27 paths: mean frame per path (recomputed from the timing rows), the 99th percentile of host
      time, and the median frame that only tied.

Data (read, never written):
  plans/eyes  playground/_output/211_shared_cache_non_blocking_batch/full/03_parity/S160_single/S160_single_plans.csv
  answers     the same folder's S160_single_parity.csv (owner, key, eye and listed part count of every answer)
  scene, path idea 209's S160_single scene and path files (playground/_output/209_many_copies_shared_cache_timed/full/02_scenes)
  profile     playground/_output/211_shared_cache_non_blocking_batch/full/04_timing/S160_single/<path>_seed*.csv.profile.csv
  timing      playground/_output/211_shared_cache_non_blocking_batch/full/04_timing/S160_single and S640_single/*.csv
  record      winning_ideas/211_shared_cache_non_blocking_batch/GRADUATION.md and README.md; summary.md (99th percentile)

Helpers come from w209_steps.py. Writes doc/repport/figures/winners/w211_steps.png (16 x 7 inches, 220 dpi).
"""
import csv
import glob
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import w209_steps as W  # noqa: E402
from w209_steps import (plt, Rectangle, Line2D, ORANGE, RUST, SLATE, GREY, DARK, GREEN, RED, LINE, C_HIT, C_ANS,  # noqa: E402
                        C_WHOLE, PALE_GREEN, rel)

P211 = os.path.join(W.REPO, "playground", "_output", "211_shared_cache_non_blocking_batch", "full")
GROUPS_CSV = os.path.join(W.REPO, "playground", "_output", "95_occlusion_mesh_size_tiers", "full", "07_prepare", "T100k_1",
                          "groups.csv")
C209 = GREY
C211 = ORANGE


def read_rows(p):
    with open(p, encoding="utf-8") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    return list(csv.DictReader(lines))


def path_means(folder, arms):
    """Mean frame time (microseconds) per path and arm over the timed rows (sample means of 8 frames), seeds pooled."""
    out = {}
    for p in glob.glob(os.path.join(folder, "*_seed*.csv")):
        b = os.path.basename(p)
        if not b.endswith(".csv") or "_cold" in b or "profile" in b or "_stats" in b:
            continue
        name = b.split("_seed")[0]
        for r in read_rows(p):
            if r["phase"] == "timed" and r["arm"] in arms:
                out.setdefault(name, {}).setdefault(r["arm"], []).append(float(r["frame_ns"]) / 1000.0)
    return {k: {a: float(np.mean(v)) for a, v in d.items()} for k, d in out.items()}


def main():
    D = W.common_data(out_root=P211, parity_sub="03_parity")
    plans, frames, pool = D["plans"], D["frames"], D["pool"]
    fi = W.pick_frame(frames, plans)
    fr, pl = frames[fi], plans[fi]
    path_name = os.path.basename(D["path_file"]).split(".")[1]
    n_parts = sum(1 for _ in open(GROUPS_CSV)) - 1

    # the frame's answers, as the tool wrote them (listed parts per answer)
    ans = [r for r in read_rows(os.path.join(P211, "03_parity", "S160_single", "S160_single_parity.csv"))
           if r["arm"] == "shared" and int(r["frame"]) == pl["frame"]]
    keys_tool = sorted(int(r["key"]) for r in ans)
    keys_replay = sorted(k[1] for k in fr["answer"])
    assert keys_tool == keys_replay, "answered keys differ from the replay"
    order = {k[1]: j for j, k in enumerate(fr["answer"])}
    ans.sort(key=lambda r: order[int(r["key"])])
    listed = np.array([int(r["listed"]) for r in ans])
    print(f"frame {pl['frame']}: {len(ans)} answers, listed parts {listed.min()} to {listed.max()} of {n_parts}")

    # network wait per frame with answers, this path, all seeds
    waits = {"shared": [], "shared_batch": []}
    for p in sorted(glob.glob(os.path.join(P211, "04_timing", "S160_single", f"{path_name}_seed*.csv.profile.csv"))):
        if "_cold" in p:
            continue
        for r in read_rows(p):
            if r["phase"] == "timed" and r["arm"] in waits and int(r["answers"]) > 0:
                waits[r["arm"]].append((float(r["batch_ns"]) / 1e6, int(r["answers"])))
    w209 = np.array([w for w, _ in waits["shared"]])
    w211 = np.array([w for w, _ in waits["shared_batch"]])
    print(f"waits on {path_name}: 209 n={len(w209)} median {np.median(w209):.3f} max {w209.max():.2f} ms; "
          f"batch n={len(w211)} median {np.median(w211):.3f} max {w211.max():.2f} ms")

    means = {s: path_means(os.path.join(P211, "04_timing", s), ["shared", "shared_batch"]) for s in ("S160_single", "S640_single")}
    for s, d in means.items():
        r = np.array([v["shared_batch"] / v["shared"] for v in d.values()])
        print(f"{s}: {len(d)} paths, mean-frame ratio batch/209 median {np.median(r):.3f}, max {r.max():.3f}")

    fig, over, xs, pw = W.strip(4)
    W.titles(over, xs, ["1  Same store, same misses", "2  The frame's 16 answers", "3  Wait for the network",
                        "4  The slow frames are gone"],
             [f"idea 209's rule, 160 copies, frame {pl['frame']}", "parts each answer keeps visible",
              f"every frame with answers, path {path_name}", "27 camera paths at 160 and 640 copies"])

    # ---- panel 1: the store map
    a1 = fig.add_axes([xs[0] + 0.006, 0.435, pw - 0.012, 0.455])
    lmin = float(np.floor(np.log2(min(fr["du"].min(), min(p["du"] for p in pool)))))
    lmax = float(np.log2(max(fr["du"].max(), max(p["du"] for p in pool)))) + 0.3
    W.draw_store_map(a1, fr, pool, D["meshes"][0], D["rig_of"][0], lmin, lmax)
    W.ptext(over, xs[0], 0.41, [f"All {pl['kept']} kept copies look up one store",
                                 f"for mesh T100k_1: {pl['hits']} hit a stored answer,",
                                 f"{pl['misses']} miss ({len(fr['ranked'])} keys). The 16 biggest",
                                 "missing keys are answered this frame."])
    h1 = [Line2D([], [], marker="o", ls="", mfc=C_HIT, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_ANS, mec="white", ms=8),
          Line2D([], [], marker="o", ls="", mfc=C_WHOLE, mec="white", ms=8),
          Rectangle((0, 0), 1, 1, fc=PALE_GREEN, ec=GREEN), Line2D([], [], color=GREY, lw=1.0)]
    W.keep_legend(over, h1, [f"hit ({pl['hits']})", f"answered now ({pl['answered']})", f"drawn whole ({pl['whole']})",
                             "stored answer (its ball)", "ring: distance (mesh units)"], loc="upper left",
                  bbox_to_anchor=(xs[0] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    # ---- panel 2: the 16 answers and the two ways to send them
    a2 = fig.add_axes([xs[1] + 0.055, 0.60, pw - 0.070, 0.27])
    a2.bar(np.arange(len(listed)), listed / n_parts * 100, color=C_ANS, width=0.8, zorder=2)
    a2.set_ylim(0, 30)
    a2.set_xlim(-0.7, len(listed) - 0.3)
    a2.set_xticks(np.arange(len(listed)))
    a2.set_xticklabels([str(j + 1) for j in range(len(listed))], fontsize=8)
    a2.set_xlabel("answer, biggest screen size first", fontsize=9, color=SLATE, labelpad=1)
    a2.set_ylabel(f"% of {n_parts} parts\nkept visible", fontsize=9, color=SLATE)
    a2.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a2.spines[s_].set_visible(False)
    # the two ways to send them (schematic)
    a2b = fig.add_axes([xs[1] + 0.010, 0.43, pw - 0.020, 0.12])
    a2b.set_xlim(0, 17.5)
    a2b.set_ylim(0, 2.2)
    a2b.axis("off")
    a2b.text(0, 1.85, "idea 209: 16 calls", fontsize=9.5, color=DARK, va="center")
    for j in range(16):
        a2b.add_patch(Rectangle((0.2 + j * 1.08, 1.05), 0.85, 0.5, fc=C209, ec="white"))
    a2b.text(0, 0.72, "idea 211: one call for the frame", fontsize=9.5, color=DARK, va="center")
    a2b.add_patch(Rectangle((0.2, 0.0), 16 * 1.08 - 0.23, 0.5, fc=C211, ec="white"))
    a2b.text(0.2 + 8 * 1.08, 0.25, "16 answers, one GPU call", fontsize=9, color="white", ha="center", va="center",
             fontweight="bold")
    W.ptext(over, xs[1], 0.41, [f"Each answer is the network's list of the",
                                 f"parts to draw: {listed.min()} to {listed.max()} of {n_parts} here. 209",
                                 "sent 16 separate calls and waited on each;",
                                 "211 sends the frame's misses as one call."])
    h2 = [Rectangle((0, 0), 1, 1, fc=C_ANS), Rectangle((0, 0), 1, 1, fc=C209)]
    W.keep_legend(over, h2, ["one answer (its parts kept)", "one separate call (209)"], loc="upper left",
                  bbox_to_anchor=(xs[1] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1, handlelength=1.2)

    # ---- panel 3: the waits
    a3 = fig.add_axes([xs[2] + 0.055, 0.50, pw - 0.070, 0.37])
    s9 = np.sort(w209)[::-1]
    s1 = np.sort(w211)[::-1]
    a3.plot(np.arange(len(s9)), s9, "o", ms=4, color=C209, label="209: separate calls")
    a3.plot(np.arange(len(s1)), s1, "o", ms=4, color=C211, label="211: one call")
    a3.set_yscale("log")
    a3.set_xlabel("frames with answers, slowest first", fontsize=9, color=SLATE)
    a3.set_ylabel("network wait per frame (ms)", fontsize=9, color=SLATE)
    a3.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a3.spines[s_].set_visible(False)
    a3.axhline(1.0, color=LINE, lw=0.8, zorder=0)
    W.ptext(over, xs[2], 0.41, [f"{len(w209)} frames with answers (3 seeds). Waits",
                                 f"over 1 ms: 209 {int((w209 > 1).sum())} frames, slowest {w209.max():.1f} ms;",
                                 f"211 {int((w211 > 1).sum())} frames, slowest {w211.max():.1f} ms. Most frames",
                                 "need one or two answers: fast in both."])
    h3 = [Line2D([], [], marker="o", ls="", color=C209, ms=7), Line2D([], [], marker="o", ls="", color=C211, ms=7)]
    W.keep_legend(over, h3, ["209: one call per answer", "211: one call per frame"], loc="upper left",
                  bbox_to_anchor=(xs[2] + 0.004, 0.32), fontsize=9, frameon=False, ncol=1, handlelength=1.2)

    # ---- panel 4: per-path mean frames
    a4 = fig.add_axes([xs[3] + 0.050, 0.50, pw - 0.065, 0.37])
    for s, mk, col in (("S160_single", "o", ORANGE), ("S640_single", "s", RUST)):
        d = means[s]
        x = np.array([v["shared"] for v in d.values()])
        y = np.array([v["shared_batch"] for v in d.values()])
        a4.plot(x, y, mk, ms=5.5, color=col, mec="white", mew=0.5)
    lim = (60, 20000)
    a4.plot(lim, lim, color=DARK, lw=1.0, ls=(0, (4, 2)))
    a4.set_xscale("log")
    a4.set_yscale("log")
    a4.set_xlim(*lim)
    a4.set_ylim(*lim)
    a4.set_xlabel("209: mean frame per path (us)", fontsize=9, color=SLATE)
    a4.set_ylabel("211: mean frame per path (us)", fontsize=9, color=SLATE)
    a4.tick_params(labelsize=8.5, colors=SLATE)
    for s_ in ("top", "right"):
        a4.spines[s_].set_visible(False)
    a4.text(4500, 80, "211 faster\nbelow the line", fontsize=9, color=SLATE, ha="center")
    W.ptext(over, xs[3], 0.41, ["Mean frame about 65 % shorter than 209;",
                                 "99th percentile host time 14.4 -> 0.83 ms",
                                 "(160 copies), 48.5 -> 2.69 ms (640). The",
                                 "median frame tied: 0.971 and 0.998."])
    h4 = [Line2D([], [], marker="o", ls="", color=ORANGE, ms=7), Line2D([], [], marker="s", ls="", color=RUST, ms=7),
          Line2D([], [], color=DARK, lw=1.0, ls=(0, (4, 2)))]
    W.keep_legend(over, h4, ["one path, 160 copies", "one path, 640 copies", "equal time"], loc="upper left",
                  bbox_to_anchor=(xs[3] + 0.004, 0.32), fontsize=9, frameon=False, ncol=2, handlelength=1.2,
                  columnspacing=0.8)

    cost = ("Per frame: the same lookups as 209, then at most one network call on the GPU for all missing keys (only on "
            "frames with misses). Recorded (2026-11-26, 209's 27 paths, Turbo): average frame about 65 % shorter than "
            "209's store (pooled mean 636 -> 209 us at 160 copies, 2020 -> 551 us at 640) and the worst waits about 94 % "
            "shorter, but the median frame only tied (passed under the owner's after-run tie rule)."
            )
    source = (f"Source: frame {pl['frame']} of {rel(D['plans_csv'])} (the batch arm's plans equal these, parity PASS); "
              f"answers and listed parts from {rel(os.path.join(P211, '03_parity', 'S160_single', 'S160_single_parity.csv'))}; "
              f"store states from a replay of idea 209's rule (scripts/timed_core.py, idea 200's lod_core keys), counts "
              f"equal to the plans every frame; scene and path {rel(D['scene_txt'])}, {os.path.basename(D['path_file'])}; "
              f"waits = batch_ns of the profile rows {rel(os.path.join(P211, '04_timing', 'S160_single'))}/{path_name}_"
              f"seed*.csv.profile.csv (timed rounds, arms shared and shared_batch); per-path means recomputed from the "
              f"timed rows of 04_timing/S160_single and S640_single (sample means of 8 frames, seeds pooled); 99th "
              f"percentile and median ratios from {rel(os.path.join(P211, '06_summary', 'summary.md'))}; result from "
              f"winning_ideas/211_shared_cache_non_blocking_batch/GRADUATION.md and README.md. Frame picked as in 209 "
              f"(most even hits and misses among frames with hits, answers and whole copies). Schematic: the call boxes "
              f"in panel 2; the store map's wedges are drawn in direction and distance only.")
    W.bottom(over, cost, source)
    out = os.path.join(W.OUT_DIR, "w211_steps.png")
    fig.savefig(out, dpi=220, facecolor="white")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    main()
