"""Idea 62 on the user's mesh: idea 56's classifier on rays that no label was computed on (re-jittered rays).

Idea 62 retrains nothing. It takes idea 56's trained networks and the views 56 held out, builds the classifier's tree, the SAH
tree and the best constant tree of every held-out view, and counts all three on ray grids with four other jitter seeds
(1 to 4) of the same views. This session does that on the mesh of a 56 session: the 56 files are copied from the newest done
56 session of this mesh (or 56's own stages run first inside this session when there is none), then winner 62's scorer counts
the trees (tools/sessions/cpp/session_rjr_scorer.cpp: winner 62's source, pointed at the session mesh) and winner 62's own
arithmetic (rejitter_core.py, imported read-only) gives the pooled ratios with the direction bootstrap.

The new file is 05_rejitter/rejitter.json; the app shows its numbers beside the 56 picks.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import x56
from .common import (BIN, WINNERS, Stage, StageFailed, add_paths, configure_base, copy_base_files, read_json, require_binary)

BASE_IDEA = "56"
SCORER = "nosp_session_rjr.exe"
EXTRA = ["01_dataset/dataset.nospds.provenance.json"]  # the scorer reads the dataset's provenance file beside it
GATE_JITTERS = [1, 2, 3, 4]
LABEL_JITTER = 0


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x56.settings(BASE_IDEA, quick, seeds)
    s.update({"base_idea": BASE_IDEA, "base_session": None, "gate_jitters": GATE_JITTERS, "label_jitter": LABEL_JITTER,
              "bootstrap_resamples": 200 if quick else 10000, "bootstrap_seed": 20261105, "ci_level": 0.95})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    configure_base(s, BASE_IDEA, args, mesh_src, sessions_dir,
                   ("gate_jitters", "label_jitter", "bootstrap_resamples", "bootstrap_seed", "ci_level"))


def expected_files(idea: str, sess) -> List[str]:
    return x56.expected_files(BASE_IDEA, sess) + EXTRA + ["05_rejitter/rejitter.json", "05_rejitter/scorer_seed%d.csv" % sess.settings["seeds"][0]]


def _scripts() -> Path:
    return WINNERS / "62_classifier_rejittered_rays" / "scripts"


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def reuse(sess) -> None:
        copy_base_files(sess, Path(s["_base_path"]), EXTRA)

    def rejitter(sess) -> None:
        exe = require_binary(SCORER, BIN)
        add_paths(_scripts(), WINNERS / "56_classifier_vs_sah" / "scripts")
        import rejitter_core as J  # type: ignore  (winner 62's arithmetic)

        split = x56.SPLIT
        state = read_json(sess.out / "state.json")["stages"]["prepare"]["outputs"]["splits"][split]
        views = [int(v) for v in state["heldout"]]
        constant = int(state["constant"])
        picks = read_json(sess.out / "04_picks" / "picks.json")
        dataset = sess.out / "01_dataset" / "dataset.nospds"
        directions = int(s["views"])
        jitters = [int(s["label_jitter"])] + [int(j) for j in s["gate_jitters"]]
        d = sess.stage_dir("05_rejitter")
        env = {"NOSP_SESSION_MESH": str(sess.mesh)}
        measured: Dict[str, Any] = {}
        draws = J.bootstrap_draws(views, directions, int(s["bootstrap_resamples"]), int(s["bootstrap_seed"]))
        seeds = list(s["seeds"])
        for i, seed in enumerate(seeds):
            rows = J.arms_rows(views, picks[f"{split}/{seed}"], constant)
            arms, out = d / f"arms_seed{seed}.csv", d / f"scorer_seed{seed}.csv"
            J.write_arms_csv(arms, rows)
            sess.run([exe, "--dataset", dataset, "--arms", arms, "--out", out, "--jitter-seeds", ",".join(str(j) for j in jitters)],
                     env=env)
            header, got = J.read_scorer_csv(out)
            problems = J.scorer_problems(header, got, rows, jitters)
            if problems:
                raise StageFailed(f"seed {seed}: {len(problems)} problem(s) in the counts, e.g. {problems[:3]}")
            measured[str(seed)] = J.measure_seed(got, views, directions, [int(j) for j in s["gate_jitters"]], draws=draws,
                                                 level=float(s["ci_level"]))
            sess.set_fraction((i + 1) / len(seeds))
        record = {"split": split, "views": len(views), "jitters": s["gate_jitters"], "label_jitter": s["label_jitter"],
                  "constant_cell": constant, "base_session": s["base_session"], "seeds": {}}
        lines: List[str] = []
        for seed, m in measured.items():
            record["seeds"][seed] = {
                "classifier_vs_sah": m["vs_sah"], "classifier_vs_constant": m["vs_constant"], "constant_vs_sah": m["constant_vs_sah"],
                "label_grid_classifier_vs_sah": m["label_vs_sah"], "vs_sah_per_grid": {str(k): v for k, v in m["vs_sah_per_grid"].items()},
                "rejected_picks": m["rejected_picks"], "directions": m["directions"]}
            point, low, up = m["vs_sah"]
            lines.append(f"62 seed {seed}: on fresh rays (jitter {s['gate_jitters'][0]} to {s['gate_jitters'][-1]}) the classifier's trees cost "
                         f"{point:.4f} of SAH (95 % CI upper {up:.4f}); on the label grid {m['label_vs_sah']:.4f}")
        (d / "rejitter.json").write_text(json.dumps(record, indent=1, default=float), encoding="utf-8")
        sess.info["summary"] = lines[:3] + [f"{len(views)} held-out views, ray grids no label was computed on. A cost count, not a time."]
        for line in lines:
            sess.log(line)

    own = [Stage("rejitter", rejitter)]
    if s.get("base_session"):
        return [Stage("reuse", reuse)] + own
    return x56.stages(BASE_IDEA, s) + own
