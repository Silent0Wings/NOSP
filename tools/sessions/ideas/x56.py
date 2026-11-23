"""Idea 56 on the user's mesh: the plain classifier that picks one of 153 axis planes per view (trained on measured costs).

Mirrors winning_ideas/56_classifier_vs_sah/scripts/run_flow.py (stage order dataset, prepare, train, picks, score, parity,
summary). The app needs the dataset, the pose normalization, the networks, the held-out views and the picks, so scoring, parity
and the gate are left out. Folder names stay the winner's: 02_prepare, 03_train/<split>/seed<N>, 04_picks, plus state.json
holding the split (the app reads stages.prepare.outputs.splits.<split>.heldout from it).

Training is idea 51's DirectClassifier and recipe (Adam, minibatches of views, cross-entropy on each view's measured winner),
imported read-only, run on the GPU: idea 51's own _fit loop is CPU-only, so its loop is re-stated here on the device; the model,
the minibatch order, the loss, the learning rate and the ONNX export are idea 51's.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import (FOLDERS, REPO, SHARED, TRAINING, WINNERS, Stage, StageFailed, add_paths, default_seeds, read_json,
                     require_binary)

SPLIT = "cap_holdout"  # the winner's gate split: directions above y = 0.7, none of them in training
SHELLS = "0.4,0.6,1,2,4,8"
FULL = {"views": 1080, "rays": 64, "epochs": 60}
QUICK = {"views": 30, "rays": 16, "epochs": 2}
RECORDED_SEEDS = (1337, 7, 42)  # the app's loader opens all three
IDEA51 = REPO / "playground" / "51_cost_model_distillation" / "scripts"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"quick": quick, "datagen_seed": 1337, "shells": SHELLS, "split": SPLIT}
    s.update(QUICK if quick else FULL)
    s["seeds"] = default_seeds(seeds, RECORDED_SEEDS)
    return s


def expected_files(idea: str, sess) -> List[str]:
    files = ["01_dataset/dataset.nospds", f"02_prepare/norm_stats_{SPLIT}.json", "state.json", "04_picks/picks.json"]
    files += [f"03_train/{SPLIT}/seed{seed}/model.onnx" for seed in sess.settings["seeds"]]
    return files


def _modules():
    # winner's classifier_core, idea 51's trainer (read-only imports), the repo's dataset code
    add_paths(TRAINING, SHARED, WINNERS / FOLDERS["56"] / "scripts")
    if str(IDEA51) not in __import__("sys").path:
        __import__("sys").path.append(str(IDEA51))  # appended: that folder has a run_flow.py of its own
    import classifier_core as C  # type: ignore
    import rank_candidates as R  # type: ignore
    import train_surrogate as T  # type: ignore
    return C, R, T


def _train_gpu(sess, T, encoded, costs, rows, seed, epochs, cfg, out_dir, dataset, fraction0, fraction1) -> Dict[str, Any]:
    """T.train_classifier's recipe with the tensors and the model on the GPU."""
    import torch
    from torch.nn import functional as F

    device = sess.device["device"]
    torch.manual_seed(seed)
    gen = np.random.default_rng(seed)  # minibatch order only, as idea 51's
    out_dir.mkdir(parents=True, exist_ok=True)
    x = torch.from_numpy(np.asarray(encoded[rows], np.float32)).to(device)
    winner = torch.from_numpy(T.winners(costs[rows])).to(device)
    model = T.DirectClassifier(x.shape[1], int(cfg["classifier"]["hidden"]), costs.shape[1]).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=float(cfg["train"]["learning_rate"]))
    batch = int(cfg["train"]["batch_views"])
    first = last = float("nan")
    model.train()
    for epoch in range(int(epochs)):
        sess.check_cancel()
        order = gen.permutation(len(rows))
        total = torch.zeros((), device=device)
        for start in range(0, len(rows), batch):
            idx = torch.from_numpy(order[start:start + batch]).to(device)
            loss = F.cross_entropy(model(x[idx]), winner[idx])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += loss.detach() * len(idx)
        last = float(total.item()) / len(rows)
        first = last if epoch == 0 else first
        sess.set_fraction(fraction0 + (fraction1 - fraction0) * (epoch + 1) / int(epochs))
    model.eval()
    model = model.to("cpu")  # the export runs on the CPU, as the winners' ONNX files do
    path = T._export(model, (torch.zeros(2, x.shape[1]),), (T.R.POSE_INPUT,), out_dir, dataset)
    return {"onnx": str(path), "parameters": T.parameter_count(model), "first_loss": first, "final_loss": last}


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def dataset(sess) -> None:
        d = sess.stage_dir("01_dataset")
        sess.run([require_binary("nosp_datagen.exe"), "--out", d / "dataset.nospds", "--views", s["views"],
                  "--rays", s["rays"], "--seed", s["datagen_seed"], "--radius-scales", s["shells"], "--mesh", sess.mesh])

    def load(sess):
        from dataset_preprocessor import read_dataset  # type: ignore

        _, records = read_dataset(sess.out / "01_dataset" / "dataset.nospds")
        if not (np.asarray(records["pose"]["viewpointId"]) == np.arange(len(records))).all():
            raise StageFailed("the dataset's view ids are not its row numbers")
        return records

    def prepare(sess) -> None:
        C, R, T = _modules()
        from dataset_preprocessor import compute_norm_stats, make_splits  # type: ignore

        d = sess.stage_dir("02_prepare")
        records = load(sess)
        costs = np.asarray(records["costVector"], np.float64)
        sah = np.asarray(records["sahCost"], np.float64)
        if costs.shape[1] != R.CANDIDATE_COUNT:
            raise StageFailed(f"the cost vector has {costs.shape[1]} cells, the classifier's are {R.CANDIDATE_COUNT}")
        parts = make_splits(records, SPLIT, stats=compute_norm_stats(records))
        train_rows, heldout = np.asarray(parts.train, np.int64), np.asarray(parts.test, np.int64)
        if not len(train_rows) or not len(heldout):
            raise StageFailed(f"{SPLIT}: {len(train_rows)} training and {len(heldout)} held-out views")
        shared = C.shared_directions(train_rows, heldout, int(s["views"]))
        if shared:
            raise StageFailed(f"{SPLIT}: {len(shared)} held-out directions are also in training, e.g. {shared[:8]}")
        stats = d / f"norm_stats_{SPLIT}.json"
        compute_norm_stats(records[train_rows]).save(stats)  # the training views only, as the winner
        constant = T.best_constant(costs[train_rows], sah[train_rows])
        # state.json in the winner's shape, so the app's loader reads the same keys
        state = {"stages": {"prepare": {"outputs": {"splits": {SPLIT: {
            "train": train_rows.tolist(), "heldout": heldout.tolist(), "stats": str(stats), "constant": int(constant)}}}}}}
        (sess.out / "state.json").write_text(json.dumps(state), encoding="utf-8")
        sess.log(f"{SPLIT}: {len(train_rows)} training views, {len(heldout)} held-out views, best constant cell {constant}")

    def train(sess) -> None:
        C, R, T = _modules()
        from dataset_preprocessor import NormalizationStats, encode_pose_direction_logdist_rot6d  # type: ignore

        records = load(sess)
        costs = np.asarray(records["costVector"], np.float64)
        cfg = read_json(WINNERS / FOLDERS["56"] / "configs" / "classifier.json")
        state = read_json(sess.out / "state.json")["stages"]["prepare"]["outputs"]["splits"][SPLIT]
        encoded = encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(Path(state["stats"])))
        rows = np.asarray(state["train"], np.int64)
        seeds = s["seeds"]
        ds = sess.out / "01_dataset" / "dataset.nospds"
        for i, seed in enumerate(seeds):
            got = _train_gpu(sess, T, encoded, costs, rows, int(seed), s["epochs"], cfg,
                             sess.out / "03_train" / SPLIT / f"seed{seed}", ds, i / len(seeds), (i + 1) / len(seeds))
            sess.log(f"{seed}/{SPLIT}: classifier loss {got['first_loss']:.4f} -> {got['final_loss']:.4f}")

    def picks(sess) -> None:
        C, R, T = _modules()
        from dataset_preprocessor import NormalizationStats, encode_pose_direction_logdist_rot6d  # type: ignore

        d = sess.stage_dir("04_picks")
        records = load(sess)
        state = read_json(sess.out / "state.json")["stages"]["prepare"]["outputs"]["splits"][SPLIT]
        encoded = encode_pose_direction_logdist_rot6d(records, NormalizationStats.load(Path(state["stats"])))
        chosen: Dict[str, List[int]] = {}
        for seed in s["seeds"]:
            # the deployed graph's own answer (onnxruntime, as the app runs it), on each held-out view
            classifier = R.open_classifier(sess.out / "03_train" / SPLIT / f"seed{seed}" / "model.onnx")
            chosen[f"{SPLIT}/{seed}"] = [R.pick_direct(encoded[v], classifier) for v in state["heldout"]]
        (d / "picks.json").write_text(json.dumps(chosen), encoding="utf-8")

    return [Stage("dataset", dataset), Stage("prepare", prepare), Stage("train", train), Stage("picks", picks)]
