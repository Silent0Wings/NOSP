"""Idea 149 on the user's mesh: the GPU-resident visibility network (the app's feature 149, with its 160 and 165 modes).

Mirrors winning_ideas/149_gpu_resident_visibility/scripts/run_flow.py (stages labels, train, export, guard) for ONE mesh.
What the winner reads from idea 95/96/101 (the poses, the rig centre, the unit radius, the held-out cap views) is derived
here for the new mesh by the same rules, read from those recorded files:

    rig centre     the centre of the mesh's bounding box (idea 95's rig_centre is exactly that, all nine meshes)
    unit radius    3.0 x half the bounding-box diagonal (idea 95: 3.005 to 3.17 x that, T100k_1 3.005, T500k_3 3.00)
    held-out views the winner's cap rule (idea 56's split: eye directions with y >= 0.7), seeded, at 2 units from the rig
                   (the recorded cap_far views are at exactly 2 units), up = +y, fovy 45; the app walks each as a 4-degree sway
    training poses idea 149's own V.split_training_directions: uniform directions >= 6 degrees from every held direction,
                   log-uniform distance 1.6..9.5 units, the winner's pose_seed

The labels come from the winner's C++ tool (nosp_x149_gpu_visibility.exe, GPU raster + compute), the training is the
winner's V.train_visibility_net on the GPU (imported, never copied), the export is its X149NET1 blob. Only the 'all' network
of seed 1337 is made: it is what the app's loader reads (V1 to V3; the 'occ' network of V4 is not loaded by the app).
The part split is the tool's and the app's own (max group 64, the engine's grouping): nothing to cut here.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from .common import (REPO, SHARED, WINNERS, Stage, StageFailed, add_paths, mesh_name_of, require_binary)

FOLDER = "149_gpu_resident_visibility"
TOOL_DIR = REPO / "build-variants" / "x149" / "bin"
TOOL = "nosp_x149_gpu_visibility.exe"
CAP_MIN_Y = 0.7           # idea 56's cap rule: held-out directions above y = 0.7
HELD_DISTANCE_UNITS = 2.0  # the recorded cap_far views
FOVY = 45.0
UNIT_PER_HALF_DIAGONAL = 3.0
HELD_SEED = 20261492      # the winner's pose_seed + 1: the held directions of a new mesh (the winner reads its own from idea 95)
FULL = {"held_views": 48, "train_poses": 1024, "epochs": 12}   # the winner's training block (full)
QUICK = {"held_views": 8, "train_poses": 96, "epochs": 20}     # the winner's quick_train_poses and quick_epochs


def settings(idea: str, quick: bool, seeds: Optional[Sequence[int]]) -> Dict[str, Any]:
    s: Dict[str, Any] = {"quick": quick, "kind": "all", "max_group": 64, "width": 1024, "height": 1024, "hiz_base": 512,
                         "hiz_levels": 4, "fovy": FOVY, "cap_min_y": CAP_MIN_Y, "held_distance_units": HELD_DISTANCE_UNITS,
                         "held_seed": HELD_SEED}
    s.update(QUICK if quick else FULL)
    s["seeds"] = [1337]  # the app loads seed1337_all.x149net
    return s


def _names(sess) -> str:
    return mesh_name_of(sess.mesh_src)


def expected_files(idea: str, sess) -> List[str]:
    m = mesh_name_of(sess.mesh_src)
    return [f"01_rig/{m}/rig.json", f"05_costs/{m}/poses.csv", f"03_labels/{m}/held_rows.txt",
            f"05_export/{m}/seed1337_all.x149net", f"06_guard/{m}/seed1337_all_logits.bin", f"06_guard/{m}/guard.json"]


def _modules():
    add_paths(SHARED, WINNERS / FOLDER / "scripts")
    import visibility_core as V  # type: ignore
    return V


def read_vertices(path: Path) -> np.ndarray:
    rows = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith("v ") or line.startswith("v\t"):
                p = line.split()
                rows.append([float(p[1]), float(p[2]), float(p[3])])
    if not rows:
        raise StageFailed("the mesh has no vertices")
    return np.asarray(rows, np.float64)


def rig_of(vertices: np.ndarray) -> Dict[str, Any]:
    lo, hi = vertices.min(axis=0), vertices.max(axis=0)
    half_diag = float(np.linalg.norm(hi - lo) / 2.0)
    if not half_diag > 0.0:
        raise StageFailed("the mesh has no extent")
    return {"rig_centre": [float(v) for v in (lo + hi) / 2.0], "unit_radius": UNIT_PER_HALF_DIAGONAL * half_diag,
            "box_min": [float(v) for v in lo], "box_max": [float(v) for v in hi]}


def held_directions(count: int, seed: int) -> np.ndarray:
    """Seeded uniform unit directions with y >= CAP_MIN_Y (rejection sampling on the sphere)."""
    rng = np.random.default_rng(seed)
    out: List[np.ndarray] = []
    kept = 0
    while kept < count:
        d = rng.normal(size=(8 * count, 3))
        d /= np.linalg.norm(d, axis=1, keepdims=True)
        d = d[d[:, 1] >= CAP_MIN_Y]
        out.append(d)
        kept += len(d)
    return np.concatenate(out)[:count]


def write_poses_csv(path: Path, eyes: np.ndarray, rig: np.ndarray, radius_col: float) -> None:
    """idea 95's poses.csv layout: two header lines, then index, eye, target, up, fovy, azimuth, elevation, radius."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# poses={len(eyes)} source=tools/sessions/ideas/x149.py rule=cap y>={CAP_MIN_Y} at {HELD_DISTANCE_UNITS} units\n")
        f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius\n")
        for i, e in enumerate(eyes):
            d = e - rig
            az = math.degrees(math.atan2(d[0], d[2])) % 360.0
            el = math.degrees(math.asin(max(-1.0, min(1.0, d[1] / np.linalg.norm(d)))))
            f.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{rig[0]:.9g},{rig[1]:.9g},{rig[2]:.9g},0,1,0,{FOVY:.9g},"
                    f"{az:.9g},{el:.9g},{radius_col:.9g}\n")


def stages(idea: str, s: Dict[str, Any]) -> List[Stage]:
    def tool_args(sess, rig: Dict[str, Any]) -> List[Any]:
        return ["--mesh", sess.mesh, "--max-group", s["max_group"],
                "--rig", ",".join(f"{v:.9g}" for v in rig["rig_centre"]), "--unit", f"{rig['unit_radius']:.9g}",
                "--width", s["width"], "--height", s["height"], "--hiz-base", s["hiz_base"], "--hiz-levels", s["hiz_levels"]]

    def read_rig(sess) -> Dict[str, Any]:
        return json.loads((sess.out / "01_rig" / _names(sess) / "rig.json").read_text(encoding="utf-8"))

    def rig_poses(sess) -> None:
        V = _modules()
        m = _names(sess)
        rig = rig_of(read_vertices(sess.mesh))
        unit = rig["unit_radius"]
        centre = np.asarray(rig["rig_centre"])
        dirs = held_directions(int(s["held_views"]), int(s["held_seed"]))
        eyes = centre + dirs * (HELD_DISTANCE_UNITS * unit)
        rig.update({"fovy": FOVY, "held_views": len(eyes), "rule": "see tools/sessions/ideas/x149.py"})
        d1 = sess.stage_dir(f"01_rig/{m}")
        (d1 / "rig.json").write_text(json.dumps(rig, indent=1), encoding="utf-8")
        d5 = sess.stage_dir(f"05_costs/{m}")
        write_poses_csv(d5 / "poses.csv", eyes, centre, unit * 0.4)
        np.save(d5 / "held_dirs.npy", dirs)
        sess.log(f"rig centre {rig['rig_centre']}, unit radius {unit:.6g}, {len(eyes)} held-out views at {HELD_DISTANCE_UNITS} units")

    def labels(sess) -> None:
        V = _modules()
        exe = require_binary(TOOL, TOOL_DIR)
        m = _names(sess)
        rig = read_rig(sess)
        centre = np.asarray(rig["rig_centre"])
        unit = float(rig["unit_radius"])
        dirs = np.load(sess.out / "05_costs" / m / "held_dirs.npy")
        d = sess.stage_dir(f"03_labels/{m}")
        train_dirs, dists = V.split_training_directions(int(s["train_poses"]), dirs, 6.0, unit * 1.6, unit * 9.5, 20261491)
        eyes = centre + train_dirs * dists[:, None]
        with open(d / "train_poses.csv", "w", encoding="utf-8") as f:
            f.write("index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy\n")
            for i, e in enumerate(eyes):
                f.write(f"{i},{e[0]:.9g},{e[1]:.9g},{e[2]:.9g},{centre[0]:.9g},{centre[1]:.9g},{centre[2]:.9g},0,1,0,{FOVY:.9g}\n")
        (d / "train_rows.txt").write_text("".join(f"{i}\n" for i in range(len(eyes))), encoding="utf-8")
        (d / "held_rows.txt").write_text("".join(f"{i}\n" for i in range(int(s["held_views"]))), encoding="utf-8")
        np.save(d / "train_eyes.npy", eyes)
        common = tool_args(sess, rig)
        sess.set_fraction(0.0)
        sess.run([exe, "--mode", "labels", *common, "--poses", d / "train_poses.csv", "--rows", d / "train_rows.txt",
                  "--out", d / "train"])
        sess.set_fraction(0.7)
        sess.run([exe, "--mode", "labels", *common, "--poses", sess.out / "05_costs" / m / "poses.csv", "--rows",
                  d / "held_rows.txt", "--out", d / "held"])
        parts = V.read_parts(d / "train_parts.bin")
        counts = np.fromfile(d / "train_counts.bin", np.uint32).reshape(len(eyes), len(parts))
        flags = np.fromfile(d / "train_flags.bin", np.uint8).reshape(len(eyes), len(parts))
        wrong = int(((counts > 0) & ((flags & 7) != 7)).sum())
        if wrong:
            raise StageFailed(f"an exact test hides {wrong} (pose, part) rows that have pixels")
        sess.log(f"labels: {len(parts)} parts, {len(eyes)} training cameras, visible {100 * float((counts > 0).mean()):.1f} %")

    def train(sess) -> None:
        V = _modules()
        import gpu_train  # type: ignore
        m = _names(sess)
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
        tr = json.loads((WINNERS / FOLDER / "configs" / "gpu_resident_visibility.json").read_text(encoding="utf-8"))["training"]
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
        sess.log(f"trained on {rec['device']} ({rec['gpu']}) in {rec['seconds']} s; held loss {rec['best_held_loss']:.4f} "
                 f"(base rate {rec['base_rate_held_loss']:.4f}, {'trained' if rec['trained'] else 'NOT beating the base rate'}); "
                 f"cut hides {100 * rec['calibration']['hidden_share']:.1f} % of calibration rows")

    def export(sess) -> None:
        V = _modules()
        m = _names(sess)
        blob = (sess.out / "04_train" / m / "seed1337_all.raw").read_bytes()
        net = V.unpack_weights(blob)  # a file the tool would refuse stops here
        parts = V.read_parts(sess.out / "03_labels" / m / "train_parts.bin")
        if net["emb"].shape[0] != len(parts):
            raise StageFailed("the embedding has the wrong part count")
        d = sess.stage_dir(f"05_export/{m}")
        (d / "seed1337_all.x149net").write_bytes(blob)

    def guard(sess) -> None:
        V = _modules()
        exe = require_binary(TOOL, TOOL_DIR)
        m = _names(sess)
        rig = read_rig(sess)
        src = sess.out / "03_labels" / m
        d = sess.stage_dir(f"06_guard/{m}")
        n = int(s["held_views"])
        poses = sess.out / "05_costs" / m / "poses.csv"
        prefix = d / "seed1337_all"
        sess.run([exe, "--mode", "infer", *tool_args(sess, rig), "--poses", poses, "--rows", src / "held_rows.txt",
                  "--weights", sess.out / "05_export" / m / "seed1337_all.x149net", "--out", prefix])
        parts = V.read_parts(src / "train_parts.bin")
        logits = np.fromfile(f"{prefix}_logits.bin", np.float32).reshape(n, len(parts))
        raw = np.loadtxt(poses, delimiter=",", skiprows=2, ndmin=2)
        eyes = raw[:, 1:4]
        fwds = raw[:, 4:7] - eyes
        fwds /= np.linalg.norm(fwds, axis=1, keepdims=True)
        k = min(8, n)
        blob = (sess.out / "05_export" / m / "seed1337_all.x149net").read_bytes()
        ref = V.torch_logits(blob, parts, eyes[:k], fwds[:k], rig["rig_centre"], rig["unit_radius"])
        worst = float(np.abs(ref - logits[:k]).max())
        if worst > 1e-3:
            raise StageFailed(f"the shader's logits differ from torch by {worst:.5f} (limit 0.001)")
        counts = np.fromfile(src / "held_counts.bin", np.uint32).reshape(n, len(parts))
        visible = counts > 0
        cut = V.zcut(float(V.unpack_weights(blob)["hide_threshold"]))
        st = V.share_stats(logits, visible, np.ones_like(visible, bool), cut)
        (d / "guard.json").write_text(json.dumps({"roundtrip_max_abs": worst, "hidden_share": st["hidden_share"],
                                                  "wrong_hidden_share": st["wrong_hidden_share"], "parts": int(len(parts)),
                                                  "held_views": n}, indent=1), encoding="utf-8")
        sess.log(f"guard: shader vs torch {worst:.2e}; hides {100 * st['hidden_share']:.1f} % of the parts on the held views, "
                 f"wrongly {100 * st['wrong_hidden_share']:.2f} %")

    return [Stage("rig-poses", rig_poses), Stage("labels", labels), Stage("train", train), Stage("export", export),
            Stage("guard", guard)]
