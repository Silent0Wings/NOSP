"""Idea 75 on the user's mesh: a root plane over two bvh-index subtrees, picked per view by idea 76's kNN lookup.

Mirrors winning_ideas/75_root_split_bvh_index/scripts/run_flow.py (stage order build, measure, score, summary) and takes from
idea 72 (poses, the dataset's SAH column) and idea 80 (the kNN picks on the held-out directions) what the app reads. Output
layout follows the app's loader (winning_ideas/_output/75_*/full/02_measure/<mesh>/ for the tool's files):

    01_dataset/dataset.nospds                    nosp_datagen, 6 distance shells (the winner's 240 directions x 6 shells)
    02_measure/<mesh>/poses.csv, costs.npz       idea 72's pose list; costs.npz holds only "dataset_sah" (the app reads that)
    02_measure/<mesh>/x75_costs.bin, x75_plain.csv   the C++ tool nosp_x75_root_bvh.exe (153 joined trees per view)
    03_picks/<mesh>/picks.npz                    idea 80's file: cap (held-out views) and picks (kNN choice per view)

The panel members of idea 72 (other builders) and the parity check against them are left out: nothing in the app reads them.
The kNN lookup itself is idea 76's knn_core, imported read-only (it is CPU numpy; the answer is used on the CPU).
"""
from __future__ import annotations

import csv
import os
import types
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import (BIN, FOLDERS, REPO, mesh_name_of, SHARED, TRAINING, WINNERS, Stage, StageFailed, add_paths, default_seeds,
                     read_json, require_binary)

SHELLS = "0.4,0.6,1,2,4,8"
UNIT_SHELL = 2  # the shell whose radius scale is 1.0
PLANES = 153
FULL = {"directions": 240, "rays": 64}
QUICK = {"directions": 30, "rays": 16}
TOOL_DIR = REPO / "build-variants" / "x75" / "bin"
PLAYGROUND = REPO / "playground"
CONFIG = WINNERS / FOLDERS["75"] / "configs" / "root.json"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    cfg = read_json(CONFIG)
    s: Dict[str, Any] = {"quick": quick, "datagen_seed": 1337, "shells": SHELLS, "bucket": cfg["bucket"], "bins": cfg["bins"],
                         "ct": cfg["ct"], "ci": cfg["ci"], "knn_grid": cfg["knn_grid"]}
    s.update(QUICK if quick else FULL)
    s["seeds"] = default_seeds(seeds)  # no network training in 75: the seed is recorded, not used
    return s


def _mesh_dir(sess) -> str:
    return mesh_name_of(sess.mesh_src)


def expected_files(idea: str, sess) -> List[str]:
    m = _mesh_dir(sess)
    return ["01_dataset/dataset.nospds", f"02_measure/{m}/poses.csv", f"02_measure/{m}/costs.npz",
            f"02_measure/{m}/x75_costs.bin", f"02_measure/{m}/x75_plain.csv", f"03_picks/{m}/picks.npz"]


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    orbit = ["--views", s["directions"], "--radius-scales", s["shells"], "--seed", s["datagen_seed"]]
    views = s["directions"] * len(s["shells"].split(","))

    def dataset(sess) -> None:
        d = sess.stage_dir("01_dataset")
        sess.run([require_binary("nosp_datagen.exe"), "--out", d / "dataset.nospds", "--rays", s["rays"], *orbit,
                  "--mesh", sess.mesh])

    def measure(sess) -> None:
        d = sess.stage_dir(f"02_measure/{_mesh_dir(sess)}")
        gen = require_binary("nosp_datagen.exe")
        poses = d / "poses.csv"
        sess.run([gen, "--dump-poses", poses, *orbit, "--mesh", sess.mesh])
        add_paths(TRAINING)
        from dataset_preprocessor import read_dataset  # type: ignore

        _, records = read_dataset(sess.out / "01_dataset" / "dataset.nospds")
        sah = np.asarray(records["sahCost"], np.float64)
        if len(sah) != views:
            raise StageFailed(f"the dataset has {len(sah)} views, expected {views}")
        np.savez(d / "costs.npz", dataset_sah=sah)
        tool = require_binary("nosp_x75_root_bvh.exe", TOOL_DIR)
        sess.run([tool, "--poses", poses, "--out", d / "x75", "--mesh", sess.mesh, "--rays", s["rays"],
                  "--bucket", s["bucket"], "--bins", s["bins"], "--ct", s["ct"], "--ci", s["ci"],
                  "--threads", max(1, os.cpu_count() or 1)])
        for name in ("x75_costs.bin", "x75_plain.csv"):
            if not (d / name).is_file():
                raise StageFailed(f"the tool wrote no {name}")

    def picks(sess) -> None:
        m = _mesh_dir(sess)
        d = sess.stage_dir(f"03_picks/{m}")
        measured = sess.out / "02_measure" / m
        add_paths(TRAINING, SHARED, PLAYGROUND / "73_direction_distance_table" / "scripts",
                  PLAYGROUND / "76_fair_knn_lookup" / "scripts", WINNERS / FOLDERS["75"] / "scripts")
        import knn_core as KNN  # type: ignore  (idea 76, frozen interface)
        import root_core as R  # type: ignore  (idea 75's pure rules)
        from dataset_preprocessor import compute_norm_stats, make_splits  # type: ignore
        from nosp_schema import load_nosp_dataset  # type: ignore

        _, records = load_nosp_dataset(sess.out / "01_dataset" / "dataset.nospds")
        if len(records) != views:
            raise StageFailed(f"the dataset has {len(records)} views, expected {views}")
        sah = np.asarray(records["sahCost"], np.float64)
        parts = make_splits(records, "cap_holdout", stats=compute_norm_stats(records))
        train = np.sort(np.concatenate([np.asarray(parts.train, np.int64), np.asarray(parts.val, np.int64)]))
        cap = np.sort(np.asarray(parts.test, np.int64))
        if not len(train) or not len(cap):
            raise StageFailed(f"{len(train)} training and {len(cap)} held-out views")
        # keys: unit direction and log radius over the same direction's radius on the radius-1.0 shell (idea 73's key_poses)
        with open(measured / "poses.csv", newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
        eye = np.array([[float(r[k]) for k in ("px", "py", "pz")] for r in rows], np.float64)
        target = np.array([[float(r[k]) for k in ("tx", "ty", "tz")] for r in rows], np.float64)
        radius = np.array([float(r["radius"]) for r in rows], np.float64)
        rel = eye - target
        direction = rel / np.linalg.norm(rel, axis=1)[:, None]
        direction_id = np.arange(views, dtype=np.int64) % s["directions"]
        shell_id = np.arange(views, dtype=np.int64) // s["directions"]
        base = radius.reshape(len(s["shells"].split(",")), s["directions"])[UNIT_SHELL]
        data = types.SimpleNamespace(
            records=records, sah=sah, direction_id=direction_id, shell_id=shell_id, key_direction=direction,
            key_log_radius=np.log(radius) - np.log(base)[direction_id], train_rows=train, cap_rows=cap)
        costs = R.read_costs_bin(measured / "x75_costs.bin", views)
        plain = R.read_plain_csv(measured / "x75_plain.csv", views)
        joined = R.joined_matrix(costs)
        priced = np.where(np.isfinite(joined), joined, plain[:, None])  # a rejected plane costs the plain bvh-index tree
        params = KNN.tune(data, priced, s["knn_grid"])
        sess.set_fraction(0.7)
        picked = np.asarray(KNN.fit_predict(data, train, cap, priced, params["k"], params["beta"], params["lam"]), np.int64)
        rejected = ~np.isfinite(joined[cap, picked])
        chosen = np.where(rejected, plain[cap], joined[cap, picked])
        np.savez(d / "picks.npz", cap=cap, picks=picked, rejected=rejected, sah_cap=sah[cap], plain75_cap=plain[cap],
                 pick_cost=chosen, direction_id=direction_id[cap])
        sess.log(f"kNN k={params['k']} beta={params['beta']} lam={params['lam']}: {len(cap)} held-out views, "
                 f"{int(rejected.sum())} rejected picks, pooled cost / SAH {chosen.sum() / sah[cap].sum():.4f}")

    return [Stage("dataset", dataset), Stage("measure", measure), Stage("picks", picks)]
