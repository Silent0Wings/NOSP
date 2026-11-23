"""Idea 157 on the user's mesh: idea 130's grid classifier with the offset as 21 x 25 bins, trained on the GPU.

Mirrors winning_ideas/157_grid_classifier_offset_bins/scripts/run_flow.py (stages dataset, split, geometry_features,
train_bins, export_onnx) with the pieces the app reads. The recorded run's data is bunny-only (idea 130's datagen cache, a
check of the bunny's sha256), so this adapter makes its own per-mesh data with the same tool and parameters:

    01_dataset/dataset.nospds (+ .nospfam)   nosp_datagen --families free_oriented: the measured cost of all 21 x 25
                                             candidate planes of every view, on the session mesh (idea 130's collector)
    02_features/features.npy, split.json     idea 16's 30-d view features (oriented_bunny.view_features) and the winner's
                                             interleaved split of the views (family_root.splits_for)
    03_scene/scene.f64, test_views.f32       the 21 scene constants of idea 16's encoder, and the held-out camera poses
                                             (the files nosp_x157_infer and the app read; names as the winner's 10_latency)
    04_export/offset_bins.x157w (+ .sha256)  the trained network in the X157MLP1 layout (native_infer.write_weights)
    04_export/held_out.json                  the measured cost of the net's picks against AA-SAH on the held-out views

The network is the winner's offset_bins arm, trained by the winner's own trainer (offset_bins_core.train_offset_bins_net,
imported read-only) on the GPU with the winner's settings; only the views and the epochs of a quick session are smaller. The
decision at run time stays on the CPU (the winner's rule: its answer feeds the CPU tree builder).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import REPO, SHARED, TRAINING, WINNERS, Stage, StageFailed, add_paths, default_seeds, read_json, require_binary

FOLDER = "157_grid_classifier_offset_bins"
SHELLS = "0.4,0.6,1,2,4,8"
FULL = {"views": 240, "rays": 64, "epochs": 100}   # the winner's full run: 1000 views, 64 rays, 100 epochs
QUICK = {"views": 40, "rays": 16, "epochs": 3}     # the winner's quick sizes
FAMILY = "free_oriented"
OB_PATH = REPO / "playground" / "16_view_conditioned_parameter_predictor" / "scripts" / "oriented_bunny.py"
SCRIPTS = WINNERS / FOLDER / "scripts"
CONFIG = WINNERS / FOLDER / "configs" / "offset_bins.json"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    cfg = read_json(CONFIG)
    s: Dict[str, Any] = {"quick": quick, "datagen_seed": int(cfg["common"]["datagen_seed"]), "shells": SHELLS,
                         "split": cfg["common"]["split"], "offsets": int(cfg["offset_count"])}
    s.update(QUICK if quick else FULL)
    s["seeds"] = default_seeds(seeds, (1337,))[:1]  # one network: the app opens one weights file
    return s


def expected_files(idea: str, sess) -> List[str]:
    return ["01_dataset/dataset.nospds", "01_dataset/dataset.nospds.nospfam", "02_features/features.npy", "02_features/split.json",
            "03_scene/scene.f64", "03_scene/test_views.f32", "04_export/offset_bins.x157w", "04_export/offset_bins.x157w.sha256",
            "04_export/held_out.json"]


def _modules():
    """The winner's core and weights-file code, the shared labels code and idea 16's encoder (all read-only imports)."""
    add_paths(TRAINING, SHARED, SCRIPTS)
    import family_root as F  # type: ignore
    import native_infer as NI  # type: ignore
    import offset_bins_core as G  # type: ignore

    name = "idea16_oriented_bunny"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, OB_PATH)
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        sys.modules[name] = module
        spec.loader.exec_module(module)  # type: ignore[union-attr]
    return F, NI, G, sys.modules[name]


def _labels(sess, F):
    try:
        return F.load_labels(sess.out / "01_dataset" / "dataset.nospds", F.FREE_ORIENTED)
    except F.LabelError as exc:
        raise StageFailed(f"no free-oriented labels: {exc}")


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def dataset(sess) -> None:
        d = sess.stage_dir("01_dataset")
        sess.run([require_binary("nosp_datagen.exe"), "--out", d / "dataset.nospds", "--views", s["views"], "--rays", s["rays"],
                  "--seed", s["datagen_seed"], "--radius-scales", s["shells"], "--families", FAMILY, "--mesh", sess.mesh])

    def prepare(sess) -> None:
        F, NI, G, OB = _modules()
        import view_parameter_predictor as vpp  # type: ignore

        d = sess.stage_dir("02_features")
        lab = _labels(sess, F)
        if lab.offset_count != s["offsets"]:
            raise StageFailed(f"the labels have {lab.offset_count} offsets, the network's head has {s['offsets']}")
        split = F.splits_for(lab, s["split"])
        G.split_check(split)
        prov = json.loads(Path(str(sess.out / "01_dataset" / "dataset.nospds") + ".provenance.json").read_text(encoding="utf-8"))
        # the mesh the labels were measured on is the session's own: same bytes, same bounding box as the encoder's vertices
        if prov.get("mesh_sha256") != sess.info.get("mesh_sha256"):
            raise StageFailed(f"the dataset was measured on another mesh (sha256 {prov.get('mesh_sha256')})")
        verts = OB.load_obj_vertices(sess.mesh)
        lo = np.array([prov[f"aabb_min_{a}"] for a in "xyz"])
        hi = np.array([prov[f"aabb_max_{a}"] for a in "xyz"])
        if not (np.allclose(verts.min(axis=0), lo, atol=1e-5) and np.allclose(verts.max(axis=0), hi, atol=1e-5)):
            raise StageFailed("the mesh's vertex bounding box differs from the dataset's")
        target, geom = OB.aabb_center(prov), vpp.compute_geometry_descriptors(verts)
        feats = OB.view_features(lab.records, target, geom).astype(np.float32)
        np.save(d / "features.npy", feats)
        (d / "split.json").write_text(json.dumps(split), encoding="utf-8")

        scene = sess.stage_dir("03_scene")
        NI.write_scene_f64(scene / "scene.f64", target=target, up=OB.WORLD_UP, centroid=geom.centroid, extents=geom.extents,
                           covariance=geom.covariance, pca_axis=geom.pca_axis)
        pose = lab.records["pose"][np.asarray(split["test"], dtype=np.int64)]
        if not len(pose):
            raise StageFailed("the split has no held-out view")
        rows = NI.write_views_f32(scene / "test_views.f32", np.stack([pose["posX"], pose["posY"], pose["posZ"]], axis=1), pose["fov"])
        sess.log(f"{len(feats)} views: {len(split['train'])} train, {len(split['val'])} validation, {rows} held out")

    def train(sess) -> None:
        import torch

        F, NI, G, OB = _modules()
        add_paths(TRAINING)
        from dataset_preprocessor import compute_norm_stats, compute_radii, compute_unit_directions, detect_shells  # type: ignore

        cfg = read_json(CONFIG)
        net = cfg["network"]
        K = s["offsets"]
        lab = _labels(sess, F)
        split = json.loads((sess.out / "02_features" / "split.json").read_text(encoding="utf-8"))
        feats = np.load(sess.out / "02_features" / "features.npy")
        N = len(lab.records)
        sah = np.asarray(lab.records["sahCost"], dtype=np.float64)
        valid = np.flatnonzero(lab.valid)
        reg_normal = np.zeros((N, G.NORMALS))
        reg_normal[valid] = G.regret_matrix(G.per_normal_costs(lab.costs[valid], K), sah[valid])
        reg_joint = np.zeros((N, G.NORMALS * K))
        reg_joint[valid] = G.regret_matrix(lab.costs[valid], sah[valid])
        bin_target = np.zeros((N, G.NORMALS), dtype=np.int64)
        bin_target[valid] = G.best_bins(lab.costs[valid], K)
        weight = G.view_weights(sah, split["train"])
        stats = compute_norm_stats(lab.records)
        shell = detect_shells(compute_radii(lab.records, stats))
        dirs = compute_unit_directions(lab.records, stats)
        train_idx = np.asarray(split["train"], dtype=np.int64)
        pair_of = np.arange(N, dtype=np.int64)
        pair_of[train_idx] = OB.neighbour_pairs(dirs, shell, train_idx)  # the view-smoothness partner of every training view
        seed = int(s["seeds"][0])
        sess.check_cancel()
        model, summary = G.train_offset_bins_net(
            G.ARM_BINS, feats, np.clip(lab.normal, 0, G.NORMALS - 1), bin_target, reg_normal, reg_joint, weight, split["train"],
            split["val"], pair_of, offset_count=K, seed=seed, epochs=int(s["epochs"]), hidden=int(net["hidden"]),
            batch=int(net["batch"]), lr=float(net["learning_rate"]), lambda_cost=float(net["lambda_cost"]),
            lambda_smooth=float(net["lambda_smooth"]), lambda_bin_ce=float(net["lambda_bin_ce"]),
            lambda_bin_regret=float(net["lambda_bin_regret"]), bin_label_smoothing=float(net["bin_label_smoothing"]),
            device=sess.device)
        sess.set_fraction(0.9)
        e = sess.stage_dir("04_export")
        state = {k: v.detach().cpu().numpy() for k, v in model.state_dict().items()}
        dims = NI.write_weights(state, e / "offset_bins.x157w", bins=K, t_lo=G.T_LO, t_hi=G.T_HI)
        (e / "offset_bins.x157w.sha256").write_text(dims["sha256"] + "\n", encoding="utf-8")
        # the file is checked against the torch model on the validation views (the winner checks it against its ONNX export)
        val = np.asarray(split["val"], dtype=np.int64)
        model.eval()
        with torch.no_grad():
            torch_out = model(torch.from_numpy(feats[val]))
        logits, bins = NI.mlp_forward(NI.read_weights(e / "offset_bins.x157w", dims["sha256"]), feats[val])
        diff = max(NI.max_abs_diff(logits, torch_out[0].numpy()), NI.max_abs_diff(bins, torch_out[1].numpy()))
        if diff > float(cfg["latency"]["check_tol"]):
            raise StageFailed(f"the weights file differs from the trained network by {diff:.3g} on the validation views")

        # held-out: the measured cost of the decoded plane against the AA-SAH tree the dataset recorded for the same view
        test = np.asarray([i for i in split["test"] if lab.valid[i]], dtype=np.int64)
        tl, tb = NI.mlp_forward(NI.read_weights(e / "offset_bins.x157w", dims["sha256"]), feats[test])
        cls, k = G.decode_bins(tl, tb, K)
        picked = lab.costs[test, np.asarray(cls) * K + np.asarray(k)].astype(np.float64)
        share = float(picked.sum() / sah[test].sum())
        best = float(lab.best_cost[test].astype(np.float64).sum() / sah[test].sum())
        line = (f"157: on {len(test)} held-out views the picked plane costs {100 * share:.1f} % of the AA-SAH tree "
                f"(the best of the {G.NORMALS * K} planes: {100 * best:.1f} %)")
        (e / "held_out.json").write_text(json.dumps({
            "views": int(len(test)), "picked_over_aa_sah": share, "best_over_aa_sah": best, "weights_sha256": dims["sha256"],
            "val_top1": float(summary["val_top1"]), "train_seconds": float(summary["train_seconds"]),
            "weights_vs_torch_max_abs": diff, "seed": seed}, indent=1), encoding="utf-8")
        sess.info["summary"] = [line, "The decision (30 view features, the network, the best bin) runs on the CPU, as the winner's."]
        sess.log(line)

    return [Stage("dataset", dataset), Stage("prepare", prepare), Stage("train", train)]
