"""Idea 125 on the user's mesh: the occlusion live cache, a camera network run on a cache miss with idea 121's per-cell draw ranges.

The winner's own network is idea 136's (idea 100's node keep/drop network with the usable-network rule), so a 125 session is a
145 session (same poses, groups, labels, network and tau, see x145.py) plus what only 125 reads. With a finished 145 session of the
same mesh its files are copied (one chain, three ideas); else the 145 stages run first inside the 125 session. Then, as the
winner's run_flow stages tree, weights and paths, for the one mesh:

    05_tree/<mesh>/tree.csv, removable.bin, constant_mask.bin   idea 100's tree over idea 79's group centroids; the removable
                                  flags; the constant mask (a group is drawn when at least half of the training poses see it, or
                                  when it is not removable)
    06_weights/<mesh>/seed1337/weights_f32.bin, weights_f16.bin, weights_i8.bin   the ONNX network as the tool's native files
                                  (hidden layers float32; the output layer in float32, float16 and int8 with the per-row error)
    07_paths/speed_0/<mesh>/camera_paths.csv   idea 99's 8 random camera paths of 240 frames (the gate speed, 0.03 rad per frame),
                                  seed 20261299, inside the far shells and the cap
    05_tree/<mesh>/tier.json      rig, unit radius, tau, the covering radius of idea 79's bucket, the weight file the app loads

Engine pick. The winner picked its engine per mesh by timing (the tool's --bench-infer): the fastest engine whose kept groups stay
within the limits against onnxruntime (extra dropped groups at most 0.05 %, extra kept groups at most 2 %). A session runs no
timing benchmark, so the limits are checked on 64 camera positions of the paths (the native rule in numpy, idea 125's own
native_logits and lazy_walk) and the order of the recorded timings decides: int8, then float16, then float32 (recorded medians:
int8 302 us, float16 326 us, float32 451 us on a 2743-node tier). The live arm of the app runs the native engine only.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import x145
from .common import (WINNERS, Stage, StageFailed, add_paths, base_settings_of, copy_base_files, find_base, mesh_name_of, read_json)

CONFIG = WINNERS / "125_occlusion_live_cache_rebuilt" / "configs" / "live_cache_rebuilt.json"
SCRIPTS = WINNERS / "125_occlusion_live_cache_rebuilt" / "scripts"
KINDS = ("i8", "f16", "f32")   # the recorded order of speed (fastest first)
BASE_IDEA = "145"
SEED = x145.SEED


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x145.settings("145", quick, seeds)
    cfg = read_json(CONFIG)
    pick = cfg["engine_pick"]
    s.update({"constant_keep_share": cfg["constant_keep_share"], "path_seed": cfg["path_seed"], "paths": cfg["paths"],
              "frames": cfg["frames"], "direction_step_rad": cfg["direction_steps_rad"][cfg["gate_speed_index"]],
              "max_extra_drop_share": pick["max_extra_drop_share"], "max_extra_keep_share": pick["max_extra_keep_share"],
              "cache_slots": cfg["cache_slots"], "bench_cameras": 64})
    return s


def configure(s: Dict[str, Any], idea: str, args, mesh_src: Path, sessions_dir: Path) -> None:
    base = find_base(sessions_dir, BASE_IDEA, mesh_src, bool(s["quick"]), Path(args.base_session) if args.base_session else None)
    if base is not None:
        own = {k: s[k] for k in ("constant_keep_share", "path_seed", "paths", "frames", "direction_step_rad",
                                 "max_extra_drop_share", "max_extra_keep_share", "cache_slots", "bench_cameras")}
        s.update(base_settings_of(base))
        s.update(own)
        s["base_idea"] = BASE_IDEA
        s["base_session"] = base.name
        s["_base_path"] = str(base)


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    return x145.expected_files("125", sess) + [
        f"05_tree/{m}/tree.csv", f"05_tree/{m}/removable.bin", f"05_tree/{m}/constant_mask.bin", f"05_tree/{m}/tier.json",
        *(f"06_weights/{m}/seed{SEED}/weights_{k}.bin" for k in KINDS), f"07_paths/speed_0/{m}/camera_paths.csv"]


def _core():
    add_paths(SCRIPTS)
    import live_rebuilt_core as L  # type: ignore
    return L


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def mesh_dir(sess) -> str:
        return mesh_name_of(sess.mesh_src)

    def load(sess):
        Q = x145.modules()[0]
        m = mesh_dir(sess)
        with np.load(sess.out / "03_tree" / m / "tree.npz") as z:
            tree = Q.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                          triangles=z["triangles"])
            removable = np.asarray(z["removable"], bool)
        rig = json.loads((sess.out / "01_rig" / m / "rig.json").read_text(encoding="utf-8"))
        return Q, tree, removable, rig

    def tree_stage(sess) -> None:
        L = _core()
        Q, tree, removable, _ = load(sess)
        m = mesh_dir(sess)
        d = sess.stage_dir(f"05_tree/{m}")
        with open(d / "tree.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["left", "right", "group"])
            for k in range(int(tree.left.shape[0])):
                w.writerow([int(tree.left[k]), int(tree.right[k]), int(tree.group[k])])
        (d / "removable.bin").write_bytes(np.ascontiguousarray(removable, np.uint8).tobytes())
        rows = x145.read_rows(sess.out / "04_labels" / m / "train_rows.txt")
        n_groups = int(removable.size)
        visible = np.fromfile(sess.out / "04_labels" / m / "labels_train_visible.bin", np.uint8).reshape(rows.size, n_groups).astype(bool)
        constant = L.constant_mask(visible, removable, float(s["constant_keep_share"]))
        (d / "constant_mask.bin").write_bytes(L.mask_bytes(constant, n_groups))
        sess.log(f"{n_groups} groups, {tree.left.shape[0]} tree nodes, {100 * float(removable.mean()):.0f} % removable, the constant "
                 f"mask draws {100 * float(constant.mean()):.1f} % of the groups")

    def paths_stage(sess) -> None:
        L = _core()
        _, _, _, rig = load(sess)
        m = mesh_dir(sess)
        poses = x145.read_poses(sess.out / "05_costs" / m / "poses.csv")
        centre = np.asarray(rig["rig_centre"], np.float64)
        parts = x145.split_rows(poses["eye"], int(rig["directions"]))
        dirs = poses["eye"] - centre
        dirs /= np.linalg.norm(dirs, axis=1, keepdims=True)
        cap_min_y = float(dirs[parts["cap"], 1].min())  # idea 79's cap_min_y: the smallest y of the cap rows' directions
        rows = L.split_camera_paths(centre, rig["distances"], cap_min_y, int(s["path_seed"]), float(s["direction_step_rad"]),
                                    paths=int(s["paths"]), frames=int(s["frames"]))
        d = sess.stage_dir(f"07_paths/speed_0/{m}")
        with open(d / "camera_paths.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(list(L.PATH_COLUMNS))
            for r in rows:
                w.writerow([int(r[0]), int(r[1]), *(f"{float(v):.17g}" for v in r[2:])])
        sess.log(f"{int(s['paths'])} camera paths of {int(s['frames'])} frames, step {s['direction_step_rad']} rad, cap y >= {cap_min_y:.4f}")

    def weights_stage(sess) -> None:
        import onnx  # type: ignore
        import onnxruntime as ort
        from onnx import numpy_helper  # type: ignore

        L = _core()
        Q, tree, removable, rig = load(sess)
        m = mesh_dir(sess)
        train = json.loads((sess.out / "05_train" / m / "train.json").read_text(encoding="utf-8"))
        tau = float(train["tau"])
        onnx_path = sess.out / "05_train" / m / f"node_net_seed{SEED}.onnx"
        model = onnx.load(str(onnx_path))
        inits = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
        nodes = [{"op": n.op_type, "inputs": list(n.input), "outputs": list(n.output),
                  "attrs": {a.name: onnx.helper.get_attribute_value(a) for a in n.attribute}} for n in model.graph.node]
        layers = L.mlp_layers_from_graph(nodes, inits)
        n_nodes = int(tree.left.shape[0])
        if layers[0]["w"].shape[1] != 5 or layers[-1]["w"].shape[0] != n_nodes:
            raise StageFailed(f"the network maps {layers[0]['w'].shape[1]} features to {layers[-1]['w'].shape[0]} units; the tool "
                              f"needs 5 to {n_nodes}")
        d = sess.stage_dir(f"06_weights/{m}/seed{SEED}")
        blobs = {k: L.mlp_bytes(layers, k) for k in KINDS}
        for k, data in blobs.items():
            (d / f"weights_{k}.bin").write_bytes(data)
        # the quality check of the winner's engine pick (no timing): the native rule against onnxruntime on bench cameras
        paths = np.loadtxt(sess.out / "07_paths" / "speed_0" / m / "camera_paths.csv", delimiter=",", skiprows=1, ndmin=2)
        pick_at = np.linspace(0, len(paths) - 1, min(int(s["bench_cameras"]), len(paths))).astype(int)
        cams = paths[pick_at, 2:5]
        feats = Q.camera_features(cams, rig["rig_centre"], rig["unit_radius"])
        sess_ort = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
        prob = np.asarray(sess_ort.run(["keep_prob"], {"camera": feats})[0], np.float32).reshape(len(cams), -1)
        ref_kept = Q.walk_batch(prob, tau, tree)[0]
        thr = L.logit_threshold(tau)
        n_groups = int(removable.size)
        table = []
        pick = None
        for k in KINDS:
            nat = L.parse_mlp_bytes(blobs[k])
            drop = keep = 0
            for i in range(len(cams)):
                z, mar = L.native_logits(nat, feats[i])
                kept, _, _ = L.lazy_walk(z, mar, thr, tree.left, tree.right, tree.group, n_groups)
                drop += int((ref_kept[i] & ~kept).sum())
                keep += int((kept & ~ref_kept[i]).sum())
            total = max(1, int(ref_kept.sum()))
            why = ""
            if drop / total > float(s["max_extra_drop_share"]):
                why = f"extra drop share {drop / total:.6f} > {s['max_extra_drop_share']}"
            elif keep / total > float(s["max_extra_keep_share"]):
                why = f"extra keep share {keep / total:.6f} > {s['max_extra_keep_share']}"
            table.append({"engine": f"native_{k}", "eligible": not why, "why": why, "extra_drop_share": drop / total,
                          "extra_keep_share": keep / total, "bytes": len(blobs[k])})
            if pick is None and not why:
                pick = k
            sess.set_fraction((KINDS.index(k) + 1) / len(KINDS))
        if pick is None:
            raise StageFailed("no native weight kind keeps the network's groups within the limits: " + "; ".join(t["why"] for t in table))
        m_dir = sess.stage_dir(f"05_tree/{m}")
        topo = json.loads((sess.out / "07_prepare" / m / "topology.json").read_text(encoding="utf-8"))
        (m_dir / "tier.json").write_text(json.dumps({
            "target": [float(v) for v in rig["rig_centre"]], "unit_radius": float(rig["unit_radius"]), "tau": tau,
            "covering_radius_rad": float(topo["covering_radius_rad"]), "weights": f"weights_{pick}.bin",
            "weight_type": {"f32": 0, "f16": 1, "i8": 2}[pick], "margin": 0.01, "fovy": float(rig["fovy"]),
            "cache_slots": int(s["cache_slots"]), "engine_pick": table,
            "engine_pick_note": "quality limits checked, no timing run; recorded speed order i8, f16, f32"}, indent=1), encoding="utf-8")
        line = (f"125: native {pick} weights picked ({', '.join(t['engine'] + (' ok' if t['eligible'] else ' no') for t in table)}); "
                f"network of {n_nodes} units, tau {tau:.6g}")
        sess.info["summary"] = [line, "A new camera position runs the network once on the CPU; a position inside a stored ball "
                                "is answered from the cache."]
        sess.log(line)

    own = [Stage("tree", tree_stage), Stage("paths", paths_stage), Stage("weights", weights_stage)]
    if s.get("base_session"):
        def reuse(sess) -> None:
            copy_base_files(sess, Path(s["_base_path"]))

        return [Stage("reuse", reuse)] + own
    return x145.chain(s, with_table=False) + own
