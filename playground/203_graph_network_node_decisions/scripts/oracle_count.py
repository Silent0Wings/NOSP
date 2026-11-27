"""Idea 203, the count that decides whether anything is built (untimed replay, CPU, no network).

Plan 203's condition: build only if a best-possible arm is clearly ahead of the growth rule at the same tree quality.
Idea 194 has no such arm, so this count replays idea 184's tool (pinned by winner 205, not edited) on winner 205's
calibration meshes and calibration paths: the growth rule at the frozen tau 2.5 against the tool's oracle arm at several
ratios. Two readings per mesh:
  work at equal quality : the largest share of the growth rule's rebuilt nodes an oracle avoids with SAH no worse;
  quality at equal work : the largest SAH gain of an oracle that rebuilds no more nodes than the growth rule.
Nothing is timed; the result is a count."""
from __future__ import annotations

import csv
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
TOOL = ROOT / "build-variants/x184/bin/nosp_x184_refit_reset.exe"
TREES = ROOT / "winning_ideas/_output/205_growth_rule_five_percent/full/04_tree"
MOTIONS = ROOT / "playground/_output/205_growth_rule_five_percent/full/05_motion"
OUT = ROOT / "playground/_output/203_graph_network_node_decisions/count"
TAU = 2.5
RATIOS_FIRST = [1.02, 1.05, 1.1, 1.2, 1.35, 1.5, 2.0, 3.0]  # the first count (2026-11-27)
# Recount (owner's word, 2026-11-27, after the first count): the grid filled between 2.0 and 3.0 and extended past it.
RATIOS = [1.02, 1.05, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0, 2.2, 2.4, 2.6, 2.8, 3.0, 3.5, 4.0]
# Long motion: idea 214's 400-frame paths on winner 205's 12 test meshes (read by gates before; a count, not evidence
# for a gate). Rebuild share of the growth rule's frame there, from idea 214's time by part (profile pass).
LONG_MOTIONS = ROOT / "playground/_output/214_growth_rule_longer_motion/full/02_motion"
LONG_KINDS = {"drift": {"rebuild_us": 6.16, "frame_us": 20.40}, "growing": {"rebuild_us": 1.33, "frame_us": 15.28}}
LONG_PATH_IDS = ",".join(str(i) for i in range(8))
OUT_RECOUNT = ROOT / "playground/_output/203_graph_network_node_decisions/recount"
PATH_IDS = ",".join(str(i) for i in range(32))  # winner 205's calibration paths
MAX_DEPTH = 4


def best_readings(tot: dict, names: list) -> dict:
    """tot: arm -> {'nodes', 'sah'}; 'growth' is the reference. Returns the two readings in percent."""
    g = tot["growth"]
    work, quality = 0.0, 0.0
    for n in names:
        o = tot[n]
        if g["nodes"] > 0 and o["sah"] <= g["sah"]:
            work = max(work, 100.0 * (1.0 - o["nodes"] / g["nodes"]))
        if g["sah"] > 0 and o["nodes"] <= g["nodes"]:
            quality = max(quality, 100.0 * (1.0 - o["sah"] / g["sah"]))
    return {"work_saved_pct": work, "sah_gain_pct": quality}


def count_set(label: str, out: Path, jobs: list, path_ids: str, limit_s: int) -> dict:
    """jobs: (name, tree file, motion file). One tool run per job; returns the readings per job and their medians."""
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    names = [f"oracle_{i}" for i in range(len(RATIOS))]
    rows = []
    for m, tree, motion in jobs:
        prefix = out / m
        cmd = [str(TOOL), "--tree", str(tree), "--motion", str(motion),
               "--arm", "baseline=baseline", "--arm", f"growth=growth:{TAU:g}"]
        for n, r in zip(names, RATIOS):
            cmd += ["--arm", f"{n}=oracle:{r:g}"]
        cmd += ["--path-ids", path_ids, "--warmup", "0", "--repeats", "1", "--order-seed", "1337",
                "--max-root-depth", str(MAX_DEPTH), "--allow-battery", "--out", str(prefix)]
        with open(out / f"{m}.log", "w", encoding="utf-8") as log:
            subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=limit_s)
        tot = {a: {"nodes": 0.0, "sah": 0.0} for a in ["baseline", "growth", *names]}
        with open(f"{prefix}_update.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader([ln for ln in f if not ln.startswith("#")]):
                if r["arm"] in tot:
                    tot[r["arm"]]["nodes"] += float(r["rebuilt_nodes"])
                    tot[r["arm"]]["sah"] += float(r["sah_sum"])
        b = best_readings(tot, names)
        b.update(mesh=m, growth_sah_over_baseline=tot["growth"]["sah"] / tot["baseline"]["sah"],
                 growth_nodes=tot["growth"]["nodes"],
                 oracles={n: {"ratio": r, "nodes_over_growth": tot[n]["nodes"] / max(tot["growth"]["nodes"], 1.0),
                              "sah_over_growth": tot[n]["sah"] / tot["growth"]["sah"]} for n, r in zip(names, RATIOS)})
        rows.append(b)
        print(f"[{label}] {m}: growth SAH {100 * (b['growth_sah_over_baseline'] - 1):+.2f} % against the engine rule; "
              f"best oracle avoids {b['work_saved_pct']:.1f} % of rebuilt nodes at SAH no worse; or gains "
              f"{b['sah_gain_pct']:.2f} % SAH with no more rebuilt nodes", flush=True)
    res = {"label": label, "tau": TAU, "ratios": RATIOS, "meshes": rows,
           "median_work_saved_pct": statistics.median(r["work_saved_pct"] for r in rows),
           "median_sah_gain_pct": statistics.median(r["sah_gain_pct"] for r in rows),
           "seconds": time.time() - t0}
    print(f"[{label}] median: {res['median_work_saved_pct']:.1f} % of rebuilt nodes avoided at SAH no worse; "
          f"{res['median_sah_gain_pct']:.2f} % SAH gained at no more rebuilt nodes; {res['seconds']:.0f} s", flush=True)
    return res


def update_time_bound_pct(work_saved_pct: float, rebuild_us: float, frame_us: float) -> float:
    """Upper bound on the update time a perfect picker saves: the share of rebuilt nodes it avoids times the rebuild
    share of the growth rule's frame. A model from recorded part times, not a measurement."""
    return float(work_saved_pct) * float(rebuild_us) / float(frame_us)


def main() -> int:
    quick = "--quick" in sys.argv
    out = OUT_RECOUNT / ("quick" if quick else "full")
    cal = sorted(p.name for p in TREES.iterdir() if p.name.startswith("C"))
    test = sorted(p.name for p in LONG_MOTIONS.iterdir() if p.is_dir())
    if quick:
        cal, test = cal[:1], test[:1]
    res = {"short": count_set("short, calibration meshes, 32 frames", out / "short",
                              [(m, TREES / m / "tree.bin", MOTIONS / m / "motion.bin") for m in cal], PATH_IDS, 1800)}
    # winner 205's record: rebuilds 2.4 of 16.1 microseconds
    res["short"]["update_time_bound_pct"] = update_time_bound_pct(res["short"]["median_work_saved_pct"], 2.4, 16.1)
    for kind, part in LONG_KINDS.items():
        r = count_set(f"long, {kind}, 400 frames", out / kind,
                      [(m, TREES / m / "tree.bin", LONG_MOTIONS / m / f"{kind}.bin") for m in test],
                      "0" if quick else LONG_PATH_IDS, 7200)
        r["update_time_bound_pct"] = update_time_bound_pct(r["median_work_saved_pct"], part["rebuild_us"], part["frame_us"])
        res[kind] = r
    (out / "recount.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k, r in res.items():
        print(f"{k}: perfect picker avoids {r['median_work_saved_pct']:.1f} % of rebuilt nodes (median); bound on update "
              f"time saved {r['update_time_bound_pct']:.1f} % before its own inference (a model, not a measurement)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
