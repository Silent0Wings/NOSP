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
RATIOS = [1.02, 1.05, 1.1, 1.2, 1.35, 1.5, 2.0, 3.0]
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


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    meshes = sorted(p.name for p in TREES.iterdir() if p.name.startswith("C"))
    names = [f"oracle_{i}" for i in range(len(RATIOS))]
    rows = []
    for m in meshes:
        prefix = OUT / m
        cmd = [str(TOOL), "--tree", str(TREES / m / "tree.bin"), "--motion", str(MOTIONS / m / "motion.bin"),
               "--arm", "baseline=baseline", "--arm", f"growth=growth:{TAU:g}"]
        for n, r in zip(names, RATIOS):
            cmd += ["--arm", f"{n}=oracle:{r:g}"]
        cmd += ["--path-ids", PATH_IDS, "--warmup", "0", "--repeats", "1", "--order-seed", "1337",
                "--max-root-depth", str(MAX_DEPTH), "--allow-battery", "--out", str(prefix)]
        with open(OUT / f"{m}.log", "w", encoding="utf-8") as log:
            subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT, timeout=600)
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
        print(f"{m}: growth SAH {100 * (b['growth_sah_over_baseline'] - 1):+.2f} % against the engine rule; best oracle "
              f"avoids {b['work_saved_pct']:.1f} % of rebuilt nodes at SAH no worse; or gains {b['sah_gain_pct']:.2f} % SAH "
              f"with no more rebuilt nodes")
    res = {"tau": TAU, "ratios": RATIOS, "meshes": rows,
           "median_work_saved_pct": statistics.median(r["work_saved_pct"] for r in rows),
           "median_sah_gain_pct": statistics.median(r["sah_gain_pct"] for r in rows),
           "seconds": time.time() - t0}
    (OUT / "count.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(f"median: {res['median_work_saved_pct']:.1f} % of rebuilt nodes avoided at SAH no worse; "
          f"{res['median_sah_gain_pct']:.2f} % SAH gained at no more rebuilt nodes; {res['seconds']:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
