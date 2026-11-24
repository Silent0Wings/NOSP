"""Ideas 47 and 61 on the user's mesh: one fixed root plane for all views, idea 09's node-wise network below it (H1).

Mirrors winning_ideas/{47,61}_*/scripts/run_flow.py (stage order dataset, labels, train_control, choose_root, label_below_root,
train_below_root, rollouts, score_arms, parity, summary). The app needs the H1 network, the fixed root and the label trees, so
the control network (H0), the rollouts, the scoring and the gate are left out; stage folder numbers stay the winners'.
The fixed root is chosen on the training views only; the split is the trainer's own (train_recursive_predictor.split_views).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from .common import (FOLDERS, TRAINING, WINNERS, SHARED, Stage, StageFailed, add_paths, default_seeds, read_json,
                     require_binary, train_recursive_cmd)

# PARAMS of the winners' run_flow.py (47: the control's sizes; 61: the confirm run's).
FULL = {"47": {"views": 240, "rays": 64, "epochs": 120, "views_holdout": 60},
        "61": {"views": 1024, "rays": 64, "epochs": 120, "views_holdout": 256}}
QUICK = {"views": 24, "rays": 16, "epochs": 4, "views_holdout": 6}


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"quick": quick, "datagen_seed": 1337, "label_depth": 3}
    s.update(QUICK if quick else FULL[idea])
    s["seeds"] = default_seeds(seeds)
    return s


def expected_files(idea: str, sess) -> List[str]:
    seed = sess.settings["seeds"][0]
    return ["01_dataset/dataset.nospds", "02_labels/trees.hier", "04_choose_root/root.json",
            "05_label_below_root/below_root.hier", f"06_train_below_root/seed{seed}/model.onnx"]


def _hybrid(idea: str):
    """The winner's own helpers (config, root choice, label-root check), imported read-only."""
    add_paths(WINNERS / FOLDERS[idea] / "scripts", SHARED, TRAINING)
    import train_hybrid as H  # type: ignore

    return H


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def dataset(sess) -> None:
        d = sess.stage_dir("01_dataset")
        sess.run([require_binary("nosp_datagen.exe"), "--out", d / "dataset.nospds", "--views", s["views"],
                  "--rays", s["rays"], "--seed", s["datagen_seed"], "--mesh", sess.mesh])

    def labels(sess) -> None:
        d = sess.stage_dir("02_labels")
        ds = sess.out / "01_dataset" / "dataset.nospds"
        prov = read_json(Path(str(ds) + ".provenance.json"))
        sess.run([require_binary("nosp_hier_datagen.exe"), "--mesh", sess.mesh, "--out", d / "trees.hier",
                  "--views", int(prov["record_count"]), "--rays", prov["ray_grid"], "--seed", s["datagen_seed"],
                  "--max-depth", s["label_depth"], "--dataset", ds])

    def choose_root(sess) -> None:
        d = sess.stage_dir("04_choose_root")
        H = _hybrid(idea)
        add_paths(TRAINING)
        from train_recursive_predictor import split_views  # type: ignore

        hier = sess.out / "02_labels" / "trees.hier"
        from nosp_hier_schema import load_hier_dataset  # type: ignore

        header, _views, _nodes = load_hier_dataset(hier)
        train_views, heldout = split_views(header.view_count, s["views_holdout"])
        cfg = H.load_config()
        costs = H.root_cost_vectors(hier, train_views)  # the held-out views are not read
        root, pooled = H.select_fixed_root(costs, train_views, cfg.sweep_steps)
        sess.log(f"fixed root: axis {root.axis}, t {root.t:.4f}, candidate {root.candidate}, pooled training cost {pooled:.1f}")
        (d / "root.json").write_text(json.dumps({
            "candidate": root.candidate, "axis": root.axis, "t": root.t, "pooled_training_cost": pooled,
            "train_views": len(train_views), "heldout_views": len(heldout)}, indent=2), encoding="utf-8")

    def label_below_root(sess) -> None:
        d = sess.stage_dir("05_label_below_root")
        H = _hybrid(idea)
        root = read_json(sess.out / "04_choose_root" / "root.json")
        sess.run([require_binary("hgl_label_below_root.exe"), "--dataset", sess.out / "01_dataset" / "dataset.nospds",
                  "--axis", root["axis"], "--t", repr(root["t"]), "--out", d / "below_root.hier",
                  "--max-depth", s["label_depth"]])
        H.check_label_roots(d / "below_root.hier", H.FixedRoot(root["candidate"], root["axis"], root["t"]))

    def train_below_root(sess) -> None:
        d = sess.stage_dir("06_train_below_root")
        seeds = s["seeds"]
        for i, seed in enumerate(seeds):
            sess.set_fraction(i / len(seeds))
            sess.run_python(*train_recursive_cmd(sess.out / "05_label_below_root" / "below_root.hier", sess.mesh,
                                                 d / f"seed{seed}", seed, s["epochs"], s["views_holdout"],
                                                 sess.device["device"]))
            graph = d / f"seed{seed}" / "model.onnx"
            if not graph.is_file():
                raise StageFailed(f"seed {seed}: the trainer wrote no model.onnx")
            try:  # the winners stamp the dataset fingerprint into the network, so a model is tied to its data
                add_paths(TRAINING)
                from onnx_provenance import provenance_for_dataset, stamp_onnx  # type: ignore

                stamp_onnx(graph, provenance_for_dataset(sess.out / "01_dataset" / "dataset.nospds"))
            except Exception as exc:  # noqa: BLE001 - the stamp is provenance only, the network works without it
                sess.log(f"note: the dataset stamp was not written ({type(exc).__name__}: {exc})")

    return [Stage("dataset", dataset), Stage("labels", labels), Stage("choose_root", choose_root),
            Stage("label_below_root", label_below_root), Stage("train_below_root", train_below_root)]
