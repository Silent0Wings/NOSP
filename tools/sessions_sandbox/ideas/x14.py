"""Idea 14 on the user's mesh: per-view structure choice. It trains nothing and stores nothing but its poses and its picks.

Mirrors winning_ideas/14_per_view_structure_selection/scripts/run_flow.py (poses, select; the report and the gate are left
out): nosp_datagen --dump-poses writes the orbit poses of the mesh (the winner's 1000 directions x 6 distance shells, 32
directions quick), nosp_structsel traces every pose's ray grid through every structure with the one counted kernel and
records the cheapest. 03_picks/picks.csv is that result in plain form (one row per pose); the app counts the same structures
live on the same poses and shows this stored pick beside its own.

The sidecar is read by tools/training/nosp_struct_schema.py (the repository's own reader).
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import TRAINING, Stage, StageFailed, add_paths, require_binary

SHELLS = "0.4,0.6,1,2,4,8"
FULL = {"views": 1000, "rays": 64}
QUICK = {"views": 32, "rays": 32}
BUCKET, DEPTH, BINS, CT, CI = 8, 12, 16, 1.0, 1.2
BASELINE = "tinybvh"  # the best single structure the winner compares with (entrant id 2)


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"quick": quick, "datagen_seed": 1337, "shells": SHELLS, "bucket": BUCKET, "depth": DEPTH, "bins": BINS,
                         "ct": CT, "ci": CI, "seeds": [1337]}
    s.update(QUICK if quick else FULL)
    return s


def expected_files(idea: str, sess) -> List[str]:
    return ["01_poses/poses.csv", "02_select/structures.nospstruct", "02_select/entrants.csv", "03_picks/picks.csv",
            "03_picks/summary.json"]


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def poses(sess) -> None:
        d = sess.stage_dir("01_poses")
        sess.run([require_binary("nosp_datagen.exe"), "--dump-poses", d / "poses.csv", "--views", s["views"], "--radius-scales",
                  s["shells"], "--seed", s["datagen_seed"], "--mesh", sess.mesh])
        rows = [ln for ln in (d / "poses.csv").read_text(encoding="utf-8").splitlines()
                if ln and not ln.startswith("#") and not ln.startswith("index")]
        want = int(s["views"]) * len(s["shells"].split(","))
        if len(rows) != want:
            raise StageFailed(f"the pose list has {len(rows)} poses, expected {want}")

    def select(sess) -> None:
        d = sess.stage_dir("02_select")
        sess.run([require_binary("nosp_structsel.exe"), "--poses", sess.out / "01_poses" / "poses.csv", "--out", d, "--mesh", sess.mesh,
                  "--rays", s["rays"], "--threads", max(1, os.cpu_count() or 1), "--bucket", s["bucket"], "--depth", s["depth"],
                  "--bins", s["bins"], "--ct", s["ct"], "--ci", s["ci"]])
        if not (d / "structures.nospstruct").is_file():
            raise StageFailed("nosp_structsel wrote no structures.nospstruct")

    def picks(sess) -> None:
        add_paths(TRAINING)
        import nosp_struct_schema as N  # type: ignore

        ds = N.read_nospstruct(sess.out / "02_select" / "structures.nospstruct")
        summ = N.summarize(ds)
        views = ds["views"]
        names = N.ENTRANT_NAMES
        base_id = names.index(BASELINE)
        d = sess.stage_dir("03_picks")
        composite = views["costs"]["composite"].astype(np.float64)
        winners = views["winner"].astype(np.int64)
        with open(d / "picks.csv", "w", encoding="utf-8") as f:
            f.write("view,winner_id,winner,winner_cost,tinybvh_cost,margin_pct\n")
            for row in range(len(views)):
                w = int(winners[row])
                known = w < len(names)
                f.write(f"{int(views['viewIndex'][row])},{w},{names[w] if known else '?'},"
                        f"{composite[row, w] if known else float('nan'):.6f},{composite[row, base_id]:.6f},"
                        f"{float(views['marginPct'][row]):.4f}\n")
        has = winners < N.ENTRANT_COUNT
        wc = composite[np.nonzero(has)[0], winners[has]]
        bc = composite[has, base_id]
        gain = 100.0 * (1.0 - float(wc.sum()) / float(bc.sum())) if has.any() and bc.sum() > 0.0 else float("nan")
        hist = sorted(((int(c), names[i]) for i, c in enumerate(summ["winner_histogram"]) if c), reverse=True)
        (d / "summary.json").write_text(json.dumps({
            "views": int(len(views)), "pooled_gain_vs_tinybvh_pct": gain, "winner_histogram": {n: c for c, n in hist},
            "view_dependence_index": summ["view_dependence_index"], "global_best": summ["global_best"]}, indent=1, default=float),
            encoding="utf-8")
        top = ", ".join(f"{n} {c}" for c, n in hist[:3])
        sess.info["summary"] = [
            f"14: the picked structure costs {gain:.1f} % less than tinybvh alone over {len(views)} poses (a count of work, in-sample)",
            f"most picked: {top}"]
        for line in sess.info["summary"]:
            sess.log(line)

    return [Stage("poses", poses), Stage("select", select), Stage("picks", picks)]
