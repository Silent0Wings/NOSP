"""Ideas 09 and 59 on the user's mesh: the recursive node-wise split predictor (same trainer, 59 uses more views).

Mirrors winning_ideas/{09,59}_*/scripts/run_flow.py (stage order dataset, hier-datagen, audit, train, eval, summary). The flat
dataset and the headroom audit only feed the gate, not the app, so they are left out; the label trees, the network and the
held-out evaluation (the app's same-answers check reads rows.json) are kept, under the same stage folder names.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .common import (BIN, FOLDERS, TRAINING, WINNERS, Stage, StageFailed, default_seeds, require_binary,
                     train_recursive_cmd)

# PARAMS of the winners' run_flow.py: full and quick (identical keys for 09 and 59, 59 has the larger view counts).
FULL = {"09": {"views": 240, "rays": 64, "epochs": 120, "views_holdout": 60},
        "59": {"views": 1024, "rays": 64, "epochs": 120, "views_holdout": 256}}
QUICK = {"views": 6, "rays": 8, "epochs": 2, "views_holdout": 2, "latency_repeats": 20}


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"quick": quick, "datagen_seed": 1337, "levels": 2, "baseline_levels": 1, "latency_repeats": 200,
                         "max_depth": 3}
    s.update(QUICK if quick else FULL[idea])
    s["seeds"] = default_seeds(seeds)
    return s


def expected_files(idea: str, sess) -> List[str]:
    seed = sess.settings["seeds"][0]
    return ["02_hier-datagen/trees.hier", f"04_train/seed{seed}/model.onnx", "05_eval/rows.json"]


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    verify = WINNERS / FOLDERS[idea] / "scripts" / "verify_hier_format.py"

    def hier_datagen(sess) -> None:
        exe = require_binary("nosp_hier_datagen.exe")
        d = sess.stage_dir("02_hier-datagen")
        out = d / "trees.hier"
        sess.run([exe, "--out", out, "--views", s["views"], "--rays", s["rays"], "--seed", s["datagen_seed"],
                  "--max-depth", s["max_depth"], "--mesh", sess.mesh])
        sess.run_python(verify, out)  # the winners' independent NOSPHIE format audit

    def train(sess) -> None:
        d = sess.stage_dir("04_train")
        seeds = s["seeds"]
        for i, seed in enumerate(seeds):
            sess.set_fraction(i / len(seeds))
            sess.run_python(*train_recursive_cmd(sess.out / "02_hier-datagen" / "trees.hier", sess.mesh, d / f"seed{seed}",
                                                 seed, s["epochs"], s["views_holdout"], sess.device["device"]))
            if not (d / f"seed{seed}" / "model.onnx").is_file():
                raise StageFailed(f"seed {seed}: the trainer wrote no model.onnx")

    def evaluate(sess) -> None:
        require_binary("nosp_recursive_eval.exe")
        d = sess.stage_dir("05_eval")
        runs = ",".join(str(sess.out / "04_train" / f"seed{seed}") for seed in s["seeds"])
        # Exit 1 is a measured gate failure, not a crash (the winners' stage does the same); the report is what counts.
        sess.run_python(TRAINING / "eval_recursive_predictor.py", "--hier", sess.out / "02_hier-datagen" / "trees.hier",
                        "--runs", runs, "--out", d / "recursive_gate_summary.md", "--rows-json", d / "rows.json",
                        "--levels", s["levels"], "--baseline-levels", s["baseline_levels"],
                        "--latency-repeats", s["latency_repeats"], "--rays", s["rays"], "--mesh", sess.mesh,
                        ok_codes=(0, 1))
        if not (d / "rows.json").is_file():
            raise StageFailed("eval_recursive_predictor.py wrote no rows.json")

    return [Stage("hier-datagen", hier_datagen), Stage("train", train), Stage("eval", evaluate)]
