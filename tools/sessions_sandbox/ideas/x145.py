"""Ideas 145 and 147 on the user's mesh: a table of the groups to draw per camera bucket, made from a trained keep/drop network.

The recorded chain (read only, imported, never copied): idea 100/136's per-node keep/drop network over a tree of the mesh's groups
(136's usable-network rule: a network that decides nothing is retrained with the next seed of the fixed retry list), idea 132's
bucket table (a bucket keeps a group when ANY training view or warm-up sample in it keeps it; empty buckets take the nearest filled
bucket of the same band, else the constant mask), idea 145's use of that table (288 buckets = 96 cube cells x 3 distance bands) and
idea 147's normal bins on top of it. For one mesh the adapter derives what the winners read from ideas 95, 96 and 79:

    rig centre, unit radius   the poses' own: the target of idea 72's generator (nosp_datagen --dump-poses, the recorded 240 directions
                              x 6 radius scales 0.4,0.6,1,2,4,8; 60 directions in a quick session) and its radius at scale 1.0
    host distances            2, 4 and 8 unit radii (idea 96's `distances`; far shells 3, 4, 5 of the six)
    held-out views            idea 73's cap rule (make_splits cap_holdout): unit direction from the mean camera position with y > 0.7,
                              at the far shells: the app's camera path (the winner's 108 = 36 directions x 3 shells)
    training rows             every other pose (idea 79's train + val rows); the far ones feed the table
    groups, tree              idea 79's tool --mode prepare (groups.csv: removable flag, centroid, triangles), then idea 100's
                              node_core.build_tree over the centroids
    labels                    idea 100's tool --mode labels (128 x 128 rays per view; 32 x 32 in a quick session), GPU-free ray casts
    network                   idea 100's train_nodes.train_node_net on the GPU (hidden 256 x 3, patience 300, 3000 steps; 300 quick),
                              tau on the held-out tenth's far poses (hole budget 0.1 %), the three views checks of idea 136, the fixed
                              retry seeds 1338, 1339, 1340
    table                     idea 132's export (keep = walk | not removable on the far training views, the 4 x 4 x 4 warm-up grid at the
                              three distances), fill_masks, fill_masks_full: the T168 file the app reads (idea 168's layout)

Idea 147's normal bins are built by the app at load from the mesh's groups (6 normal bins per group, open triangles always drawn:
MeshBins147.cpp): there is no file to make. A 147 session is a 145 session plus the record of that (bins.json); with a finished 145
session on the same mesh its files are copied, else the 145 stages run first.

Output layout (the app's loader, src/features/MeshTable145Data.cpp, reads the 05_table and 05_costs files):

    01_rig/<mesh>/rig.json             rig centre, unit radius, distances, fovy, rows (training, held-out far views)
    05_costs/<mesh>/poses.csv          idea 72's pose list (the camera path is its held-out far rows)
    07_prepare/<mesh>/groups.csv, topology.json, bucket.csv   idea 79's tool
    03_tree/<mesh>/tree.npz            idea 100's tree
    04_labels/<mesh>/*                 train and held-out visible groups
    05_train/<mesh>/node_net_seed1337.onnx, train.json   the kept network and its attempts
    05_table/<mesh>/table_seed1337.tbl, table_meta.txt, view_rows.txt, table.json   the table the app reads
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import (REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, base_settings_of, copy_base_files, find_base,
                     mesh_name_of, read_json, require_binary)

PLAY = REPO / "playground"
SCRIPTS = {"100": PLAY / "100_occlusion_node_pruning" / "scripts", "132": PLAY / "132_bucket_answer_table" / "scripts",
           "135": PLAY / "135_occlusion_node_pruning_far_usable" / "scripts",
           "136": PLAY / "136_occlusion_node_pruning_cap_usable" / "scripts"}
CONFIG100 = PLAY / "100_occlusion_node_pruning" / "configs" / "node_pruning.json"
CONFIG136 = PLAY / "136_occlusion_node_pruning_cap_usable" / "configs" / "cap_usable_pruning.json"
TOOLS = {"79": REPO / "build-variants" / "x79" / "bin", "100": REPO / "build-variants" / "x100" / "bin"}
SHELLS = "0.4,0.6,1,2,4,8"
UNIT_SHELL = 2                 # the radius scale 1.0
FAR_SHELLS = (3, 4, 5)         # scales 2, 4, 8: the host distances
HOST_SCALES = (2.0, 4.0, 8.0)
CAP_MIN_Y = 0.7                # idea 73's cap_holdout
SEED = 1337                    # the seed the app opens (table_seed1337.tbl)
MAX_GROUP = 64
KEYS = 288
TABLE_MAGIC = 0x38363154       # "T168"
FULL = {"directions": 240, "rays": 128, "max_steps": 3000}
QUICK = {"directions": 60, "rays": 32, "max_steps": 300}
BASE_IDEA = "145"
PROJECT_FOLDERS = {"145": "145_table_vs_live_occlusion", "147": "147_one_mesh_table_normal_bins"}


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    c100, c136 = read_json(CONFIG100), read_json(CONFIG136)
    s: Dict[str, Any] = {"quick": quick, "shells": SHELLS, "far_shells": list(FAR_SHELLS), "datagen_seed": 1337,
                         "max_group": MAX_GROUP, "fovy": 45.0, "cap_min_y": CAP_MIN_Y, "hidden": list(c100["hidden"]),
                         "learning_rate": c100["learning_rate"], "patience": c100["patience"],
                         "val_fraction": c100["val_fraction"], "threads": c100["threads"], "hole_budget": c100["hole_budget"],
                         "retry_seeds": list(c136["retry_seeds"]["1337"]), "max_retries": c136["max_retries"],
                         "warmup_samples": 4, "bucket": 4, "bins": 16, "ct": 1.0, "ci": 1.2, "prepare_directions": 32,
                         "margin": 0.01}
    s.update(QUICK if quick else FULL)
    s["seeds"] = [SEED]  # the app reads table_seed1337.tbl; the retry seeds are the winner's fixed list
    s["base_session"] = None
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    """147 reuses a finished 145 session of the same mesh (same network, same table); 145 has nothing to configure."""
    if idea != "147":
        return
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        s.update(base_settings_of(base))
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    files = [f"01_rig/{m}/rig.json", f"05_costs/{m}/poses.csv", f"07_prepare/{m}/groups.csv", f"07_prepare/{m}/topology.json",
             f"07_prepare/{m}/bucket.csv", f"03_tree/{m}/tree.npz", f"04_labels/{m}/train_rows.txt",
             f"04_labels/{m}/labels_train_visible.bin", f"04_labels/{m}/labels_cap_visible.bin", f"04_labels/{m}/cap_rows.txt",
             f"05_train/{m}/node_net_seed{SEED}.onnx", f"05_train/{m}/train.json"]
    if idea != "125":  # 125 reads the network and the labels, not the table
        files += [f"05_table/{m}/table_seed{SEED}.tbl", f"05_table/{m}/table_meta.txt", f"05_table/{m}/view_rows.txt",
                  f"05_table/{m}/table.json"]
    if idea == "147":
        files.append(f"05_table/{m}/bins.json")
    return files


# -- the winners' modules (read only) ------------------------------------------------------------------------------

def modules():
    """(node_core, train_nodes, cap_usable_core, far_usable_core, bucket_answer_core, serve_core) of the recorded chain."""
    add_paths(SHARED, *SCRIPTS.values())
    import node_core as Q  # type: ignore
    import train_nodes as TN  # type: ignore
    import cap_usable_core as CU  # type: ignore
    import bucket_answer_core as BC  # type: ignore
    import serve_core as SC  # type: ignore
    return Q, TN, CU, CU.FU, BC, SC


# -- pure helpers --------------------------------------------------------------------------------------------------

def read_poses(path: Path) -> Dict[str, np.ndarray]:
    """idea 72's poses.csv: eye (N,3), target (N,3), radius (N,), indexed by the index column."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(line for line in f if not line.startswith("#")))
    if not rows:
        raise StageFailed(f"{path} has no pose rows")
    idx = np.asarray([int(r["index"]) for r in rows], np.int64)
    if idx.tolist() != list(range(len(rows))):
        raise StageFailed(f"{path}: the index column is not 0..N-1 in order")
    eye = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    target = np.asarray([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows], np.float64)
    radius = np.asarray([float(r["radius"]) for r in rows], np.float64)
    return {"eye": eye, "target": target, "radius": radius}


def cap_rows_of(eye: np.ndarray) -> np.ndarray:
    """Idea 73's cap_holdout test set: unit direction from the MEAN camera position (dataset_preprocessor.compute_norm_stats'
    centre) with y > 0.7."""
    d = eye - eye.mean(axis=0)
    n = np.linalg.norm(d, axis=1, keepdims=True)
    n[n <= 1e-12] = 1.0
    return np.flatnonzero((d / n)[:, 1] > CAP_MIN_Y).astype(np.int64)


def split_rows(eye: np.ndarray, directions: int) -> Dict[str, np.ndarray]:
    """train_rows (every non-cap row, idea 79's train + val), cap_far_rows (cap rows at the far shells, ascending: the recorded
    cap_far_rows), shell_id per row (row // directions, idea 72's layout shell-major)."""
    shell = np.arange(len(eye), dtype=np.int64) // int(directions)
    cap = cap_rows_of(eye)
    is_cap = np.zeros(len(eye), bool)
    is_cap[cap] = True
    far = np.isin(shell, np.asarray(FAR_SHELLS))
    return {"shell": shell, "cap": cap, "train": np.flatnonzero(~is_cap).astype(np.int64),
            "cap_far": np.flatnonzero(is_cap & far).astype(np.int64)}


def read_groups(path: Path):
    """(removable (G,) bool, centroid (G,3), triangles (G,)) of idea 79's groups.csv."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows or [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise StageFailed(f"{path}: no groups, or the group column is not 0..G-1 in order")
    removable = np.asarray([r["removable"].strip() in ("1", "true", "True") for r in rows], bool)
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centroid, triangles


def nothing_to_learn(sess, why: str) -> str:
    """The plain stop of a mesh that hides nothing (the app shows it as the whole message)."""
    return (f"This mesh hides nothing from any view ({why}), so {sess.idea} has nothing to learn. "
            "Pick a heavier mesh, e.g. dragon resolution 1.")


def read_rows(path: Path) -> np.ndarray:
    return np.asarray([int(v) for v in Path(path).read_text(encoding="utf-8").split()], np.int64).reshape(-1)


def write_rows(path: Path, rows: Sequence[int]) -> Path:
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def write_table(path: Path, rows: np.ndarray, const: np.ndarray) -> None:
    """Idea 168's T168 table: int32 magic, K, G; uint8 rows (K x G, 1 = draw the group); uint8 constant (G)."""
    k, g = rows.shape
    with open(path, "wb") as f:
        f.write(np.array([TABLE_MAGIC, k, g], np.int32).tobytes())
        f.write(np.ascontiguousarray(rows, np.uint8).tobytes())
        f.write(np.ascontiguousarray(const, np.uint8).tobytes())


def _num(v: float) -> str:
    return f"{float(v):.9g}"


def _unit_dirs(rel: np.ndarray):
    n = np.linalg.norm(rel, axis=1)
    return rel / n[:, None], n


def _nearest(dist: np.ndarray, distances: np.ndarray) -> np.ndarray:
    return np.argmin(np.abs(dist[:, None] - distances[None, :]), axis=1).astype(np.int64)


# -- stages --------------------------------------------------------------------------------------------------------

def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    if idea == "147":
        own = [Stage("bins", _bins_stage)]
        if s.get("base_session"):
            def reuse(sess) -> None:
                copy_base_files(sess, Path(s["_base_path"]))

            return [Stage("reuse", reuse)] + own
        return chain(s) + own
    return chain(s)


def _bins_stage(sess) -> None:
    m = mesh_name_of(sess.mesh_src)
    d = sess.stage_dir(f"05_table/{m}")
    (d / "bins.json").write_text(json.dumps({
        "bins_per_group": 6, "open_triangles_always_drawn": True,
        "note": "built by the app at load from the mesh's groups (src/features/MeshBins147.cpp): no trained data, nothing to store",
        "table": f"table_seed{SEED}.tbl"}, indent=1), encoding="utf-8")
    sess.info["summary"] = ["147 draws the same table as 145 and skips, inside each kept group, the triangles whose normal bin faces "
                            "away from the camera (tested on the CPU each frame)."]


def chain(s: Dict[str, Any], with_table: bool = True) -> List[Stage]:
    """The 145 stages: poses, groups, labels, train, table (125 leaves the table out: it reads the network, not the table)."""
    datagen = "nosp_datagen.exe"
    n_dirs = int(s["directions"])

    def mesh_dir(sess) -> str:
        return mesh_name_of(sess.mesh_src)

    def rig_of(sess) -> Dict[str, Any]:
        return json.loads((sess.out / "01_rig" / mesh_dir(sess) / "rig.json").read_text(encoding="utf-8"))

    def poses(sess) -> None:
        m = mesh_dir(sess)
        d5 = sess.stage_dir(f"05_costs/{m}")
        sess.run([require_binary(datagen), "--dump-poses", d5 / "poses.csv", "--views", n_dirs, "--radius-scales", s["shells"],
                  "--seed", s["datagen_seed"], "--mesh", sess.mesh])
        p = read_poses(d5 / "poses.csv")
        n_shells = len(s["shells"].split(","))
        if len(p["eye"]) != n_dirs * n_shells:
            raise StageFailed(f"idea 72's generator wrote {len(p['eye'])} poses, expected {n_dirs} x {n_shells}")
        rig = p["target"][0]
        if not np.allclose(p["target"], rig):
            raise StageFailed("the poses do not share one target")
        unit = float(p["radius"][UNIT_SHELL * n_dirs:(UNIT_SHELL + 1) * n_dirs].mean())
        parts = split_rows(p["eye"], n_dirs)
        if parts["cap_far"].size == 0 or parts["train"].size == 0:
            raise StageFailed(f"{parts['train'].size} training poses and {parts['cap_far'].size} held-out far views")
        distances = [float(unit * k) for k in HOST_SCALES]
        d1 = sess.stage_dir(f"01_rig/{m}")
        (d1 / "rig.json").write_text(json.dumps({
            "rig_centre": [float(v) for v in rig], "unit_radius": unit, "distances": distances, "fovy": float(s["fovy"]),
            "directions": n_dirs, "poses": int(len(p["eye"])), "train_rows": int(parts["train"].size),
            "cap_far_rows": int(parts["cap_far"].size), "rule": "tools/sessions/ideas/x145.py"}, indent=1), encoding="utf-8")
        sess.log(f"rig centre {[round(float(v), 4) for v in rig]}, unit radius {unit:.5g}, {len(p['eye'])} poses, "
                 f"{parts['train'].size} training rows, {parts['cap_far'].size} held-out far cap views")

    def groups(sess) -> None:
        Q = modules()[0]
        m = mesh_dir(sess)
        rig = rig_of(sess)
        d = sess.stage_dir(f"07_prepare/{m}")
        sess.run([require_binary("nosp_x79_buckets.exe", TOOLS["79"]), "--mode", "prepare", "--out-dir", d, "--mesh", sess.mesh,
                  "--target", ",".join(_num(v) for v in rig["rig_centre"]),
                  "--shell-distances", ",".join(_num(v) for v in rig["distances"]), "--directions", s["prepare_directions"],
                  "--max-group", s["max_group"], "--margin", _num(s["margin"]), "--bucket", s["bucket"], "--bins", s["bins"],
                  "--ct", _num(s["ct"]), "--ci", _num(s["ci"])])
        removable, centroid, triangles = read_groups(d / "groups.csv")
        tree = Q.build_tree(centroid, triangles)
        t = sess.stage_dir(f"03_tree/{m}")
        np.savez(t / "tree.npz", left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min,
                 box_max=tree.box_max, triangles=tree.triangles, removable=removable)
        topo = json.loads((d / "topology.json").read_text(encoding="utf-8"))
        sess.log(f"{len(removable)} groups, {tree.left.shape[0]} tree nodes, {int(removable.sum())} removable, "
                 f"closed share {topo['closed_triangles'] / max(1, topo['triangles']):.3f}")
        if not removable.any():
            # Nothing can ever be hidden, so every network would keep everything (the usable-network guard's "complement
            # of the removable cells"): stop now instead of training seeds that cannot pass.
            raise StageFailed(nothing_to_learn(sess, "0 removable cells"))

    def labels(sess) -> None:
        m = mesh_dir(sess)
        rig = rig_of(sess)
        p = read_poses(sess.out / "05_costs" / m / "poses.csv")
        parts = split_rows(p["eye"], n_dirs)
        n_groups = len(read_groups(sess.out / "07_prepare" / m / "groups.csv")[0])
        d = sess.stage_dir(f"04_labels/{m}")
        exe = require_binary("nosp_x100_node_pruning.exe", TOOLS["100"])
        for i, (name, rows) in enumerate((("train", parts["train"]), ("cap", parts["cap_far"]))):
            sess.check_cancel()
            rows_file = write_rows(d / f"{name}_rows.txt", rows)
            prefix = d / f"labels_{name}"
            sess.run([exe, "--mode", "labels", "--mesh", sess.mesh, "--poses", sess.out / "05_costs" / m / "poses.csv",
                      "--view-rows", rows_file, "--rays", s["rays"], "--max-group", s["max_group"], "--fovy", _num(s["fovy"]),
                      "--out", prefix])
            vis = Path(f"{prefix}_visible.bin")
            if not vis.is_file() or vis.stat().st_size != rows.size * n_groups:
                raise StageFailed(f"{vis.name} is missing or is not {rows.size} views x {n_groups} groups")
            if read_rows(Path(f"{prefix}_rows.txt")).tolist() != rows.tolist():
                raise StageFailed(f"{name}_rows.txt does not list the {name} rows in order")
            sess.set_fraction((i + 1) / 2)
        sess.log(f"labels: {parts['train'].size} training views, {parts['cap_far'].size} held-out far cap views, {n_groups} groups")
        removable = read_groups(sess.out / "07_prepare" / m / "groups.csv")[0]
        seen = np.fromfile(d / "labels_train_visible.bin", np.uint8).reshape(parts["train"].size, n_groups).astype(bool)
        if seen[:, removable].all():
            # every removable cell is seen from every training view: nothing is ever hidden, nothing to learn
            raise StageFailed(nothing_to_learn(sess, f"its {int(removable.sum())} removable cells are seen from every view"))

    def train(sess) -> None:
        Q, TN, CU, FU, BC, SC = modules()
        m = mesh_dir(sess)
        rig = rig_of(sess)
        poses_ = read_poses(sess.out / "05_costs" / m / "poses.csv")
        parts = split_rows(poses_["eye"], n_dirs)
        with np.load(sess.out / "03_tree" / m / "tree.npz") as z:
            tree = Q.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                          triangles=z["triangles"])
            removable = np.asarray(z["removable"], bool)
        n_groups = int(removable.size)
        rows = read_rows(sess.out / "04_labels" / m / "train_rows.txt")
        cap_rows = read_rows(sess.out / "04_labels" / m / "cap_rows.txt")
        feats = Q.camera_features(poses_["eye"][rows], rig["rig_centre"], rig["unit_radius"])
        visible = np.fromfile(sess.out / "04_labels" / m / "labels_train_visible.bin", np.uint8).reshape(rows.size, n_groups).astype(bool)
        node_lab = Q.node_labels(visible, tree)
        far_shells = np.asarray(FAR_SHELLS)
        far_pos = FU.far_training_positions(rows, parts["shell"], far_shells)
        if far_pos.size == 0:
            raise StageFailed("no training pose at the far shells: the far training-view test cannot be applied")
        cap_feats = Q.camera_features(poses_["eye"][cap_rows], rig["rig_centre"], rig["unit_radius"])
        cfg = {"hidden": [int(w) for w in s["hidden"]], "learning_rate": float(s["learning_rate"]), "max_steps": int(s["max_steps"]),
               "patience": int(s["patience"]), "val_fraction": float(s["val_fraction"]), "threads": int(s["threads"]),
               "device": "cuda"}
        d = sess.stage_dir(f"05_train/{m}")
        attempts: List[Dict[str, Any]] = []
        kept = None
        seeds = [SEED] + [int(v) for v in s["retry_seeds"]][: int(s["max_retries"])]
        for i, a in enumerate(seeds):
            sess.check_cancel()
            sess.log(f"training the node network on the GPU: seed {a}, {rows.size} poses, {node_lab.shape[1]} nodes, "
                     f"up to {cfg['max_steps']} steps")
            res = TN.train_node_net(feats, node_lab, seed=a, cfg=cfg, out_dir=d / f"attempt_seed{a}")
            if res["device"] != "cuda" or res["cpu_fallback"]:
                raise StageFailed("training ran off the GPU; no CPU fallback")
            _, held = TN.split_holdout(rows.size, a, float(s["val_fraction"]))
            far = np.isin(parts["shell"][rows[held]], far_shells)
            if far.any():
                held = held[far]
            probs = TN.predict_keep(res["onnx"], feats[held])
            tau = Q.choose_tau(probs, visible[held], tree, float(s["hole_budget"]), removable)
            val_mask = FU.keep_mask(Q.walk_batch(probs, tau, tree)[0], removable)
            far_mask = FU.keep_mask(Q.walk_batch(TN.predict_keep(res["onnx"], feats[far_pos]), tau, tree)[0], removable)
            cap_mask = FU.keep_mask(Q.walk_batch(TN.predict_keep(res["onnx"], cap_feats), tau, tree)[0], removable)
            reason, *_ = CU.usable_reason3(val_mask, far_mask, cap_mask, removable)
            attempts.append({"train_seed": int(a), "tau": float(tau), "val_loss": float(res["val_loss"]),
                             "steps_run": int(res["steps_run"]), "seconds": float(res["seconds"]), "degenerate": reason})
            sess.log(f"seed {a}: tau {tau:.6g}, {'usable' if not reason else 'degenerate: ' + reason}")
            sess.set_fraction((i + 1) / len(seeds))
            if not reason:
                kept = (a, res, tau)
                break
        if kept is None:
            raise StageFailed(f"no usable network after {len(attempts) - 1} retries (train seeds {[x['train_seed'] for x in attempts]}); "
                              f"last: {attempts[-1]['degenerate']}")
        a, res, tau = kept
        import shutil

        shutil.copyfile(res["onnx"], d / f"node_net_seed{SEED}.onnx")
        (d / "train.json").write_text(json.dumps({
            "train_seed": int(a), "retries": len(attempts) - 1, "tau": float(tau), "attempts": attempts,
            "first_loss": float(res["first_loss"]), "final_loss": float(res["final_loss"]), "val_loss": float(res["val_loss"]),
            "best_step": int(res["best_step"]), "steps_run": int(res["steps_run"]), "parameters": int(res["parameters"]),
            "device": res["device"], "device_name": res["device_name"], "seconds": float(res["seconds"])}, indent=1), encoding="utf-8")
        sess.info["train_record"] = {"device": res["device"], "gpu": res["device_name"], "seconds": res["seconds"],
                                     "retries": len(attempts) - 1, "tau": float(tau)}
        sess.log(f"kept train seed {a} after {len(attempts) - 1} retries, tau {tau:.6g}, {res['steps_run']} steps on "
                 f"{res['device']} ({res['device_name']}) in {res['seconds']:.1f} s")

    def table(sess) -> None:
        import onnxruntime as ort

        Q, TN, CU, FU, BC, SC = modules()
        m = mesh_dir(sess)
        rig = rig_of(sess)
        centre = np.asarray(rig["rig_centre"], np.float64)
        unit = float(rig["unit_radius"])
        dists = np.asarray(rig["distances"], np.float64)
        poses_ = read_poses(sess.out / "05_costs" / m / "poses.csv")
        parts = split_rows(poses_["eye"], n_dirs)
        with np.load(sess.out / "03_tree" / m / "tree.npz") as z:
            tree = Q.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                          triangles=z["triangles"])
            removable = np.asarray(z["removable"], bool)
        n_groups = int(removable.size)
        rows = read_rows(sess.out / "04_labels" / m / "train_rows.txt")
        cap_rows = read_rows(sess.out / "04_labels" / m / "cap_rows.txt")
        vis_tr = np.fromfile(sess.out / "04_labels" / m / "labels_train_visible.bin", np.uint8).reshape(rows.size, n_groups).astype(bool)
        vis_ho = np.fromfile(sess.out / "04_labels" / m / "labels_cap_visible.bin", np.uint8).reshape(cap_rows.size, n_groups).astype(bool)
        train = json.loads((sess.out / "05_train" / m / "train.json").read_text(encoding="utf-8"))
        tau = float(train["tau"])
        # idea 132's export_idea100: the far training views, the held-out far cap views and the warm-up grid, each through the
        # network and the walk at tau (keep = walk | not removable); batched ORT calls on the CPU (the answer is used on the CPU).
        far = np.isin(parts["shell"][rows], np.asarray(FAR_SHELLS))
        rows_tr = rows[far]
        cam_tr, cam_ho = poses_["eye"][rows_tr], poses_["eye"][cap_rows]
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4
        sess_ort = ort.InferenceSession(str(sess.out / "05_train" / m / f"node_net_seed{SEED}.onnx"), opts,
                                        providers=["CPUExecutionProvider"])

        def keep_decision(cams: np.ndarray) -> np.ndarray:
            feats = Q.camera_features(cams, centre, unit)
            out = []
            for a in range(0, feats.shape[0], 512):
                prob = np.asarray(sess_ort.run(["keep_prob"], {"camera": feats[a:a + 512]})[0], np.float32).reshape(-1, tree.left.shape[0])
                out.append((Q.walk_batch(prob, tau, tree)[0] | ~removable[None, :]).astype(np.uint8))
            return np.vstack(out)

        keep_tr, keep_ho = keep_decision(cam_tr), keep_decision(cam_ho)
        warm_cams, warm_dirs, warm_shell = SC.warmup_cameras(centre, dists, per_side=SC.PER_SIDE, samples=int(s["warmup_samples"]))
        sess.set_fraction(0.3)
        warm_keep = keep_decision(warm_cams)
        dirs_tr, dist_tr = _unit_dirs(cam_tr - centre)
        dirs_ho, dist_ho = _unit_dirs(cam_ho - centre)
        keys_tr = BC.view_keys({"direction": dirs_tr, "shell": _nearest(dist_tr, dists)})
        keys_ho = BC.view_keys({"direction": dirs_ho, "shell": _nearest(dist_ho, dists)})
        warm_keys = BC.view_keys({"direction": warm_dirs, "shell": warm_shell})
        split = np.asarray(["train"] * len(keep_tr))
        raw, filled = BC.fill_masks(keys_tr, split, keep_tr, KEYS, warm_keys, warm_keep)
        const = BC.constant_mask(split, keep_tr)
        answers, source = BC.fill_masks_full(raw, filled, const)
        answers = np.ascontiguousarray(answers, np.uint8)
        d = sess.stage_dir(f"05_table/{m}")
        write_table(d / f"table_seed{SEED}.tbl", answers, const)
        write_rows(d / "view_rows.txt", cap_rows)
        (d / "table_meta.txt").write_text(f"{_num(centre[0])} {_num(centre[1])} {_num(centre[2])} {_num(unit)} {int(s['max_group'])}\n",
                                          encoding="utf-8")
        # the held-out answer: the table's row for each held-out far view against the visible groups of its labels
        held_keep = answers[keys_ho].astype(bool)
        visible_total = int(vis_ho.sum())
        holes = int((vis_ho & ~held_keep).sum())
        report = {"groups": n_groups, "buckets": KEYS, "filled_from_training": int(np.count_nonzero(source == 0)),
                  "filled_nearest": int(np.count_nonzero(source == 1)), "filled_constant": int(np.count_nonzero(source == 2)),
                  "distinct_rows": int(np.unique(answers, axis=0).shape[0]), "heldout_views": int(cap_rows.size),
                  "kept_share_heldout": float(held_keep.mean()), "visible_share_heldout": float(vis_ho.mean()),
                  "dropped_visible_heldout": holes, "visible_marks_heldout": visible_total,
                  "hole_share_heldout": float(holes) / max(1, visible_total), "tau": tau, "train_seed": train["train_seed"],
                  "warmup_samples": int(warm_keys.size), "training_views": int(len(keep_tr))}
        (d / "table.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        line = (f"{idea_name(sess)}: table of {KEYS} buckets over {n_groups} groups ({report['filled_from_training']} filled from "
                f"training views, {report['filled_nearest']} from the nearest bucket, {report['filled_constant']} constant); on "
                f"{cap_rows.size} held-out far views it keeps {100 * report['kept_share_heldout']:.1f} % of the groups, "
                f"{100 * report['visible_share_heldout']:.1f} % are visible, {100 * report['hole_share_heldout']:.2f} % of the "
                f"visible groups are dropped (holes, reported only)")
        sess.info["summary"] = [line, "The table is a lookup on the CPU; the GPU draws only the groups it lists."]
        sess.log(line)

    out = [Stage("poses", poses), Stage("groups", groups), Stage("labels", labels), Stage("train", train)]
    return out + [Stage("table", table)] if with_table else out


def idea_name(sess) -> str:
    return sess.idea
