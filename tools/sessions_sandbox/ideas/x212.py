"""Idea 212 on the user's mesh: the batched shared cache over copies of one mesh (the app's feature 212; it covers 209 and 211).

Mirrors winning_ideas/212_batched_cache_mean_frame/scripts: retrain_core.py (the training poses and the network recipe, trained
on the GPU) and idea 149's labels, train and export (this package's x149.py helpers, which mirror 149's flow; the winners'
visibility_core is imported read only). Every network stage runs on the GPU; the training refuses a CPU device.

Stages (each has a time estimate in estimate.py and a time limit of twice that for the child tools):
    rig-poses  the rig centre and unit radius of the mesh (idea 149's rule), the held-out cap views (y >= 0.7, 2 units)
    scene      the copies' layouts S160 and S640 (idea 166's layout rule, a pool of one mesh; S640 registered as idea 200 does)
    labels     idea 149's labels tool on the training poses: directions seeded, distances 1.6 to 16 unit radii (idea 209's range;
               149 used 1.6 to 9.5)
    train      idea 149's network recipe (the winner's gpu_resident_visibility.json training block), on CUDA only
    export     the X149NET1 blob the app loads (05_export/<mesh>/seed1337_all.x149net)
The copies are drawn by the app (uniform scale, one mesh); a miss draws the copy whole. The batched cache's own timing is not here.

Layout the app opens (<m> = the mesh name; every stage is watched by the runner, see common.Stage):
    01_rig/<m>/rig.json                          rig_centre, unit_radius, fovy (idea 149's rule)
    scene/S160.scene.txt, scene/S640.scene.txt   the copies' layouts (idea 166's text shape: "mesh 0 mesh.obj  # sha256 H" and one
                                                 "obj 0 <16 transform values> <6 box values>" line per copy)
    scene/S160.mix_1.path.txt, scene/S640.mix_1.path.txt  the camera path, "ex ey ez vx vy vz" per frame, 600 frames
    scene/scene_manifest.json                    idea 171's schema: pool.mesh = {sha256, triangles, rig_centre, unit_radius, radius,
                                                 network_sha256} (network_sha256 is written by the export stage), scenes = counts
    05_export/<m>/seed1337_all.x149net           the network blob (X149NET1, FP32), the file the app's 212 loads
"""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from . import scene as sc
from . import x149
from .common import REPO, WINNERS, Stage, StageFailed, mesh_name_of, require_binary, sha256_of

FOLDER = "212_batched_cache_mean_frame"
SIZES = ("S160", "S640")
TRAIN_UNITS = (1.6, 16.0)                  # idea 209's pose range
TRAIN_SEED = 20261491                      # idea 149's training-direction seed (the same draw rule)
CONFIG200 = REPO / "playground" / "200_many_copies_shared_onion" / "configs" / "many_copies.json"
RECIPE = WINNERS / "149_gpu_resident_visibility" / "configs" / "gpu_resident_visibility.json"


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s = x149.settings("149", quick, seeds)
    s.update({"base_idea": "149", "base_session": None, "sizes": list(SIZES), "train_units": list(TRAIN_UNITS),
              "cache": "batched shared cache (212): one compute call per frame, at most 16 answers",
              "recipe": "idea 149's network (gpu_resident_visibility.json), trained on the GPU"})
    return s


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    scene = ["scene/scene_manifest.json"] + [f"scene/{z}.{k}" for z in SIZES for k in ("scene.txt", "mix_1.path.txt")]
    return [f"01_rig/{m}/rig.json", f"05_costs/{m}/poses.csv", f"03_labels/{m}/held_rows.txt",
            f"05_export/{m}/seed1337_all.x149net"] + scene


def _register_s640(L) -> None:
    """Idea 200 registers S640 in idea 166's size table; the same entry here (read from its config, never copied)."""
    cfg = json.loads(CONFIG200.read_text(encoding="utf-8"))
    for name, dims in cfg["layout_sizes"].items():
        L.SIZES.setdefault(name, (int(dims[0]), int(dims[1]), int(dims[2])))


def add_network_sha(manifest: Path, digest: str) -> None:
    """Writes the network's sha256 into the pool entry of the scene manifest: the same key idea 171's manifest has."""
    doc = json.loads(manifest.read_text(encoding="utf-8"))
    doc["pool"][sc.POOL_NAME]["network_sha256"] = digest
    manifest.write_text(json.dumps(doc, indent=1), encoding="utf-8")


def _tool_args(sess, rig: Dict[str, Any], s: Dict[str, Any]) -> List[Any]:
    return ["--mesh", sess.mesh, "--max-group", s["max_group"],
            "--rig", ",".join(f"{v:.9g}" for v in rig["rig_centre"]), "--unit", f"{float(rig['unit_radius']):.9g}",
            "--width", s["width"], "--height", s["height"], "--hiz-base", s["hiz_base"], "--hiz-levels", s["hiz_levels"]]


HEAD_LINE = ("212 on your mesh: 160 and 640 copies of your one mesh on idea 166's layout rule, with the batched shared cache "
             "(a miss draws the copy whole).")


def scene_line(report: Dict[str, Any]) -> str:
    """The plain scene line: the copy counts of the two layouts; the recorded scenes used another mesh, so the numbers differ."""
    return (f"Scene: {report[SIZES[0]]['objects']} copies (and {report[SIZES[1]]['objects']}) of your one mesh; the recorded scenes "
            "used a mesh of about 100k triangles, so numbers here are for your geometry.")


def summary_lines(report: Dict[str, Any]) -> List[str]:
    return [HEAD_LINE, scene_line(report)]


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def read_rig(sess) -> Dict[str, Any]:
        return json.loads((sess.out / "01_rig" / mesh_name_of(sess.mesh_src) / "rig.json").read_text(encoding="utf-8"))

    def rig_poses(sess) -> None:
        m = mesh_name_of(sess.mesh_src)
        rig = x149.rig_of(x149.read_vertices(sess.mesh))
        unit = rig["unit_radius"]
        centre = np.asarray(rig["rig_centre"])
        dirs = x149.held_directions(int(s["held_views"]), int(s["held_seed"]))
        eyes = centre + dirs * (x149.HELD_DISTANCE_UNITS * unit)
        rig.update({"fovy": x149.FOVY, "held_views": len(eyes), "rule": "see tools/sessions/ideas/x212.py (idea 149's rule)"})
        (sess.stage_dir(f"01_rig/{m}") / "rig.json").write_text(json.dumps(rig, indent=1), encoding="utf-8")
        d5 = sess.stage_dir(f"05_costs/{m}")
        x149.write_poses_csv(d5 / "poses.csv", eyes, centre, unit * 0.4)
        np.save(d5 / "held_dirs.npy", dirs)
        sess.log(f"rig centre {rig['rig_centre']}, unit radius {unit:.6g}, {len(eyes)} held-out views")

    def scene(sess) -> None:
        L, _ = sc.modules()
        _register_s640(L)
        rig = read_rig(sess)
        report = sc.write_scene(sess, rig["rig_centre"], float(rig["unit_radius"]), sizes=SIZES)
        sess.info["summary"] = summary_lines(report)
        sess.log("scene: " + ", ".join(f"{k} {v['objects']} copies" for k, v in report.items()))

    def labels(sess) -> None:
        V = x149._modules()
        exe = require_binary(x149.TOOL, x149.TOOL_DIR)
        m = mesh_name_of(sess.mesh_src)
        rig = read_rig(sess)
        centre = np.asarray(rig["rig_centre"])
        unit = float(rig["unit_radius"])
        dirs = np.load(sess.out / "05_costs" / m / "held_dirs.npy")
        d = sess.stage_dir(f"03_labels/{m}")
        lo, hi = TRAIN_UNITS
        train_dirs, dists = V.split_training_directions(int(s["train_poses"]), dirs, 6.0, unit * lo, unit * hi, TRAIN_SEED)
        eyes = centre + train_dirs * dists[:, None]
        with open(d / "train_poses.csv", "w", encoding="utf-8") as f:
            f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n")
            for i, e in enumerate(eyes):
                f.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{centre[0]:.9g},{centre[1]:.9g},{centre[2]:.9g},0,1,0,{x149.FOVY:.9g}\n")
        (d / "train_rows.txt").write_text("".join(f"{i}\n" for i in range(len(eyes))), encoding="utf-8")
        (d / "held_rows.txt").write_text("".join(f"{i}\n" for i in range(int(s["held_views"]))), encoding="utf-8")
        np.save(d / "train_eyes.npy", eyes)
        common = _tool_args(sess, rig, s)
        timeout = _timeout(sess, "labels")
        sess.set_fraction(0.0)
        sess.run([exe, "--mode", "labels", *common, "--poses", d / "train_poses.csv", "--rows", d / "train_rows.txt",
                  "--out", d / "train"], timeout=timeout)
        sess.set_fraction(0.7)
        sess.run([exe, "--mode", "labels", *common, "--poses", sess.out / "05_costs" / m / "poses.csv", "--rows",
                  d / "held_rows.txt", "--out", d / "held"], timeout=timeout)
        parts = V.read_parts(d / "train_parts.bin")
        counts = np.fromfile(d / "train_counts.bin", np.uint32).reshape(len(eyes), len(parts))
        flags = np.fromfile(d / "train_flags.bin", np.uint8).reshape(len(eyes), len(parts))
        wrong = int(((counts > 0) & ((flags & 7) != 7)).sum())
        if wrong:
            raise StageFailed(f"an exact test hides {wrong} (pose, part) rows that have pixels")
        sess.log(f"labels: {len(parts)} parts, {len(eyes)} training cameras at {lo:g} to {hi:g} units")

    def train(sess) -> None:
        V = x149._modules()
        import gpu_train  # type: ignore
        dev = gpu_train.resolve_device("cuda")
        if dev.get("device") != "cuda":
            raise StageFailed("training needs the GPU; no CPU fallback")
        m = mesh_name_of(sess.mesh_src)
        rig = read_rig(sess)
        centre = np.asarray(rig["rig_centre"])
        unit = float(rig["unit_radius"])
        src = sess.out / "03_labels" / m
        parts = V.read_parts(src / "train_parts.bin")
        eyes = np.load(src / "train_eyes.npy")
        fwds = centre - eyes
        fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
        counts = np.fromfile(src / "train_counts.bin", np.uint32).reshape(len(eyes), len(parts))
        flags = np.fromfile(src / "train_flags.bin", np.uint8).reshape(len(eyes), len(parts))
        target, weight = V.labels_for("all", counts, flags)
        tr = json.loads(RECIPE.read_text(encoding="utf-8"))["training"]
        sess.log(f"training the 'all' network on the GPU: {len(eyes)} poses x {len(parts)} parts, {s['epochs']} epochs")
        fit = V.train_visibility_net(parts, eyes, fwds, target, weight, centre, unit, seed=int(s["seeds"][0]),
                                     hidden=tr["hidden"], emb=int(tr["embedding"]), epochs=int(s["epochs"]),
                                     poses_per_step=int(tr["poses_per_step"]), lr=float(tr["learning_rate"]),
                                     wrong_hidden_weight=float(tr["wrong_hidden_weight"]),
                                     held_fraction=float(tr["held_fraction"]), max_wrong_share=float(tr["max_wrongly_hidden_share"]))
        rec = fit["record"]
        if rec["device"] != "cuda" or rec["cpu_fallback"]:
            raise StageFailed("training ran off the GPU; no CPU fallback")
        d = sess.stage_dir(f"04_train/{m}")
        (d / "seed1337_all.raw").write_bytes(fit["blob"])
        (d / "record.json").write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
        sess.info["train_record"] = {k: rec[k] for k in ("device", "gpu", "seconds", "trained", "best_held_loss", "base_rate_held_loss")}
        sess.log(f"trained on {rec['device']} ({rec['gpu']}) in {rec['seconds']} s; held loss {rec['best_held_loss']:.4f}")

    def export(sess) -> None:
        V = x149._modules()
        m = mesh_name_of(sess.mesh_src)
        blob = (sess.out / "04_train" / m / "seed1337_all.raw").read_bytes()
        net = V.unpack_weights(blob)  # a file the tool would refuse stops here
        parts = V.read_parts(sess.out / "03_labels" / m / "train_parts.bin")
        if net["emb"].shape[0] != len(parts):
            raise StageFailed("the embedding has the wrong part count")
        net_path = sess.stage_dir(f"05_export/{m}") / "seed1337_all.x149net"
        net_path.write_bytes(blob)
        # the scene manifest gets the network's sha256 per mesh, as idea 171's manifest has (the scene stage ran before the network)
        digest = sha256_of(net_path)
        add_network_sha(sess.out / "scene" / "scene_manifest.json", digest)
        sess.log(f"network {net_path.name}: sha256 {digest[:12]}, recorded in scene/scene_manifest.json")

    def _timeout(sess, name: str) -> float:
        from estimate import timeout_of  # the runner's estimate module (on sys.path)
        return timeout_of(sess.idea, name, bool(sess.settings["quick"]), int(sess.info.get("triangles", 0)), sess.settings)

    # watched (see Stage): scene, train and export run in this process
    return [Stage("rig-poses", rig_poses, watch=True), Stage("scene", scene, watch=True), Stage("labels", labels, watch=True),
            Stage("train", train, watch=True), Stage("export", export, watch=True)]
