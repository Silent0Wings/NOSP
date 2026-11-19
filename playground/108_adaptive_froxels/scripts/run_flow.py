"""
Idea 108 - adaptive froxel resolution per region from the camera position (REDESIGNED 2026-11-13, owner round 51 item 5):
the froxel fog pass with a learned tile level per screen tile, against the fixed uniform 160 x 90 x 64 grid, on idea 96's 9
merged meshes, per size tier, with idea 93's pooled statistic and idea 92's timing recipe. A softmax per region over the
camera position picks each region's level; a tile takes the finest level of the regions covering it.
Plan: .ignore/implementation/plan_adaptive_froxels.md (gate REDESIGNED, tagged [ambigious] [need revision]).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 92's K (bootstrap draws) and BAR (CI constants),
idea 93's P (pooled_median_ci, pooled_control), idea 96's Z (tiers, tier_shortfalls) and F95.guarded. Idea 100's node_core is
loaded by path for its build_tree (the regions are its nodes at depth 4, with their boxes). Idea 95's mesh source (MS) gives
the poses and idea 79's training rows of each merged mesh.

    source      the pins (idea 96's, idea 100's node_core, idea 93's pooled_core, the code and configs), the state.json of
                idea 96 (inputs, check) and of idea 95 (prepare, costs), and idea 95's groups.csv per mesh, all read
    tool        idea 108's tool at its pin, then --self-check
    scene       split_lights and split_fog_volumes per mesh (seeded, around the rig centre, unit radius), scene.txt for the tool
    regions     idea 100's tree over idea 79's groups per mesh; regions are its depth-4 nodes, with bounding spheres
    coverage    per pose row: the screen tiles each region's sphere covers (tile_coverage, from the pose's camera)
    labels      the tool in --mode labels on idea 79's training rows (split into training and calibration): the error of each
                level per tile against the reference; region labels = the cheapest level within eps
    train       a softmax per region, 3 seeds, on the training part; the held-out far cap views' tile maps; the constant
                (training mode) and distance-rule maps
    timing      the tool in --mode timing on idea 96's far cap views: fixed, fixed_b (A/A), reference (quality only), the
                learned arm per seed, constant and distance (reported)
    score       per learned arm: the degenerate-map guard (BLOCKED); per tier: the pooled A/A control and the pooled worst-seed
                median of the learned arms with its joint CI; the constant and distance arms reported
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Sequence

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import adaptive_froxels_core as Q  # noqa: E402  (this idea's gate, tiles, levels, labels, maps and sums)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "adaptive_froxels.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and
    --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
MS = F95.MS
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json (image size and directions of idea 96)
N100 = _load("idea100_node_core", CFG["idea100_node_core"])

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
ARM_FIXED = ("fixed", "fixed_b", "reference")
CONSTANT_ARM, DISTANCE_ARM = "constant", "distance"


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records. Run first in every
    stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE; the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/adaptive_froxels.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def read_poses(path: Path) -> Dict[str, np.ndarray]:
    """Per pose row (indexed by its `index` column; comment lines skipped): eye, target, up (rows, 3) and fovy (rows,) in
    degrees, the columns of idea 79's poses.csv (px, py, pz, tx, ty, tz, ux, uy, uz, fovy)."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise fc.StepFailed(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    n = int(index.max()) + 1
    out = {k: np.zeros((n, 3) if k != "fovy" else (n,), np.float64) for k in ("eye", "target", "up", "fovy")}
    for r, i in zip(rows, index):
        out["eye"][i] = [float(r["px"]), float(r["py"]), float(r["pz"])]
        out["target"][i] = [float(r["tx"]), float(r["ty"]), float(r["tz"])]
        out["up"][i] = [float(r["ux"]), float(r["uy"]), float(r["uz"])]
        out["fovy"][i] = float(r["fovy"])
    return out


def read_groups(path: Path) -> Dict[str, np.ndarray]:
    """Idea 79's groups.csv (idea 95's prepare stage): centroid (G, 3) and triangles (G,). The group column counts 0..G-1."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    tri = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return {"centroid": centroid, "triangles": tri}


def write_rows(path: Path, rows: Sequence[int]) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def write_map(path: Path, tiles: np.ndarray) -> Path:
    """A tile map as the tool reads it: uint8 (views, TILE_COUNT), row k for view-row k of the view rows file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(tiles, dtype=np.uint8).tofile(path)
    return path


def _tool_args(mode: str, scene: Path, poses: Path, view_rows: Path, prefix: Path, ctx: Context,
               arms: List[str]) -> List[str]:
    """The tool's command line. The labels mode takes no timing flags; the timing mode takes the recipe of the config."""
    args = [str(TOOL), "--mode", mode, "--scene", str(scene), "--poses", str(poses), "--view-rows", str(view_rows),
            "--out", str(prefix)]
    if mode == "timing":
        args += ["--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                 "--order-seed", str(int(CFG["order_seed"]))]
        if CFG["allow_battery"]:
            args.append("--allow-battery")
        if CFG["no_discrete"]:
            args.append("--no-discrete")
    return args + arms


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs, check) and idea 95's (prepare, costs), read: every pinned file
    checked, then the outputs taken as they are. An empty pin is INCOMPLETE, not an error."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        if not run["group_pins"]:
            raise Incomplete("group_pins are empty (configs/adaptive_froxels.json): pin idea 95's groups.csv of each mesh "
                             "after its prepare stage has run")
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 holds {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected_groups = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/adaptive_froxels.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order,
                "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"]}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/108_adaptive_froxels/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/adaptive_froxels.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([str(TOOL), "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 108's tool at its pin, then its --self-check")


def scene_stage() -> Stage:
    """The synthetic scene per mesh: lights and fog boxes around the rig centre within the unit radius (seeded). The depth
    range of the froxels is written with it: near 0.05 unit radii, far 2 x the largest shell plus one unit radius."""
    def fn(ctx: Context):
        scene: Dict[str, str] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            centre, unit = info["rig_centre"], float(info["unit_radius"])
            lights = Q.split_lights(int(CFG["scene_seed"]), centre, unit, int(CFG["lights"]))
            fog = Q.split_fog_volumes(int(CFG["scene_seed"]), centre, unit, int(CFG["fog_volumes"]))
            fog[:, 6] = fog[:, 6] / unit  # density per unit radius -> per world unit (re-audit S2-5)
            near = float(CFG["near_fraction"]) * unit
            far = float(CFG["far_factor"]) * max(info["distances"]) + unit
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "scene.txt"
            lines = [f"near {near!r}", f"far {far!r}"]
            lines += ["light " + " ".join(repr(float(v)) for v in row) for row in lights]
            lines += ["fog " + " ".join(repr(float(v)) for v in row) for row in fog]
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            scene[mesh] = path.relative_to(ctx.root).as_posix()
        return {"scene": scene}
    return Stage("scene", guarded(fn), "split_lights and split_fog_volumes per mesh (seeded), scene.txt for the tool")


def regions_stage() -> Stage:
    """Idea 100's tree over idea 79's groups per mesh. Regions are its depth-4 nodes; each region's bounding sphere is the
    centroid box of its root node (idea 100's box_min and box_max)."""
    def fn(ctx: Context):
        regions: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            g = read_groups(fc.REPO / ctx.out["meshes"][mesh]["groups"])
            tree = N100.build_tree(g["centroid"], g["triangles"])
            of_group, count = Q.region_ids(tree.left, tree.right, tree.group, CFG["tree_depth"])
            centres, radii = Q.region_spheres(tree.left, tree.right, tree.group, tree.box_min, tree.box_max,
                                              CFG["tree_depth"])
            if centres.shape[0] != count:
                raise fc.StepFailed(f"{mesh}: {centres.shape[0]} region spheres for {count} regions")
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "regions.npz"
            np.savez(path, of_group=of_group, centres=centres, radii=radii)
            regions[mesh] = {"regions": path.relative_to(ctx.root).as_posix(), "count": int(count),
                             "groups": int(of_group.shape[0])}
            print(f"  {mesh}: {of_group.shape[0]} groups in {count} regions")
        return {"regions": regions}
    return Stage("regions", guarded(fn), "idea 100's tree per mesh; regions are its depth-4 nodes with bounding spheres")


def coverage_stage() -> Stage:
    """Per pose row of each mesh: the screen tiles each region's sphere covers from that pose's camera (plan 3.2)."""
    def fn(ctx: Context):
        bind(ctx)
        coverage: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            poses = read_poses(MS.measured_dir(mesh) / "poses.csv")
            reg = np.load(ctx.root / ctx.out["regions"][mesh]["regions"])
            cov = Q.tile_coverage(poses["eye"], poses["target"], poses["up"], poses["fovy"], reg["centres"], reg["radii"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "coverage.npy"
            np.save(path, cov)
            covered = cov.any(axis=2).mean()
            coverage[mesh] = {"coverage": path.relative_to(ctx.root).as_posix(), "views": int(cov.shape[0]),
                              "regions": int(cov.shape[1]), "share_covered": float(covered)}
            print(f"  {mesh}: {cov.shape[0]} poses, {cov.shape[1]} regions, {covered:.3f} of (pose, region) pairs cover a tile")
        return {"coverage": coverage}
    return Stage("coverage", guarded(fn), "per pose row, the screen tiles each region's bounding sphere covers")


def labels_stage() -> Stage:
    """The tool's --mode labels on idea 79's training rows (never the held-out far cap views), split into training and
    calibration by split_train_rows. Region labels = the cheapest level within eps (plan 3.3)."""
    def fn(ctx: Context):
        bind(ctx)
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            poses = MS.measured_dir(mesh) / "poses.csv"
            n_views = int(read_poses(poses)["eye"].shape[0])
            train_rows = np.asarray(MS.load_mesh(mesh).train_rows, np.int64).reshape(-1)
            if train_rows.size == 0:
                raise Incomplete(f"{mesh}: no training poses")
            held = np.setdiff1d(np.arange(n_views, dtype=np.int64), train_rows)
            train, calib = Q.split_train_rows(n_views, held, int(CFG["train_seed"]), float(CFG["train_fraction"]))
            rows = np.concatenate([train, calib]).astype(np.int64)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = write_rows(folder / "label_rows.txt", rows.tolist())
            prefix = folder / "labels"
            scene = ctx.root / ctx.out["scene"][mesh]
            fc.run(_tool_args("labels", scene, poses, rows_file, prefix, ctx, []), log=folder / "labels_tool.log")
            err_path = Path(f"{prefix}_tile_error.bin")
            if not err_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {err_path.name}")
            tile_err = np.fromfile(err_path, dtype=np.float32).reshape(rows.size, Q.TILE_COUNT, 3)
            cov = np.load(ctx.root / ctx.out["coverage"][mesh]["coverage"])
            lab = Q.region_labels(tile_err, cov[rows], float(CFG["eps"]))
            lab_path = folder / "labels.npy"
            np.save(lab_path, lab)
            labels[mesh] = {"labels": lab_path.relative_to(ctx.root).as_posix(), "rows": rows.tolist(),
                            "train": int(train.size), "regions": int(lab.shape[1])}
            counts = np.bincount(lab[:train.size][cov[train].any(axis=2)], minlength=3).tolist()
            print(f"  {mesh}: {train.size} training and {calib.size} calibration rows; covered-region labels by level {counts}")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "the tool's per-tile level errors on the training rows; labels = the cheapest level "
                                        "within eps per region")


def train_stage() -> Stage:
    """A softmax per region over the camera features (plan 3.3), fitted per seed on the training part. The held-out far cap
    views get each seed's tile map. The constant map (the level the training labels favour) and the distance-rule map are
    written for the reported arms. The calibration accuracy is reported."""
    def fn(ctx: Context):
        bind(ctx)
        maps: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            lab_info = ctx.out["labels"][mesh]
            lab = np.load(ctx.root / lab_info["labels"])
            rows = np.asarray(lab_info["rows"], np.int64)
            ntrain = int(lab_info["train"])
            poses = read_poses(MS.measured_dir(mesh) / "poses.csv")
            reg = np.load(ctx.root / ctx.out["regions"][mesh]["regions"])
            cov = np.load(ctx.root / ctx.out["coverage"][mesh]["coverage"])
            rig, unit = info["rig_centre"], float(info["unit_radius"])
            feats = Q.camera_features(poses["eye"][rows], rig, unit)
            cap = np.asarray(info["cap_far_rows"], np.int64)
            feats_cap = Q.camera_features(poses["eye"][cap], rig, unit)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            per_seed: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                w = Q.fit_softmax(feats[:ntrain], lab[:ntrain], int(s), steps=int(CFG["steps"]), lr=float(CFG["lr"]),
                                  l2=float(CFG["l2"]))
                calib_acc = Q.masked_accuracy(Q.predict_levels(w, feats[ntrain:]), lab[ntrain:],
                                              cov[rows[ntrain:]].any(axis=2))
                pred_cap = Q.predict_levels(w, feats_cap)
                reasons = Q.network_problems(pred_cap, cov[cap].any(axis=2))
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate network on {mesh}, seed {int(s)}: " + "; ".join(reasons)
                                     + " (the network decided nothing; never a verdict)")
                tiles = Q.tile_levels(pred_cap, cov[cap])
                path = write_map(folder / f"learned_seed{int(s)}.bin", tiles)
                per_seed[str(s)] = {"map": path.relative_to(ctx.root).as_posix(), "calib_accuracy": calib_acc,
                                    "froxels_mean": float(Q.froxels_per_view(tiles).mean()),
                                    "covered_ratio": Q.covered_froxel_ratio(tiles, cov[cap].any(axis=1))}
            train_rows = rows[:ntrain]
            level = Q.mode_level(lab[:ntrain], cov[train_rows])
            # Like for like with the learned arms: the constant level goes through the same tile mapping (uncovered tiles 0).
            const_tiles = Q.tile_levels(np.full((cap.size, reg["centres"].shape[0]), level, np.int64), cov[cap])
            const_path = write_map(folder / "constant.bin", const_tiles)
            threshold = Q.median_distance(poses["eye"][train_rows], reg["centres"])
            dist_tiles = Q.distance_tiles(poses["eye"][cap], reg["centres"], cov[cap], threshold)
            dist_path = write_map(folder / "distance.bin", dist_tiles)
            # Label counts per shell of the training rows (covered pairs), the shells being idea 96's distances from the rig.
            shells = [float(v) for v in info["distances"]]
            dist_rig = np.linalg.norm(poses["eye"][train_rows] - np.asarray(rig, np.float64), axis=1)
            counts = Q.label_counts_by_shell(lab[:ntrain], cov[train_rows], Q.shell_of(dist_rig, shells), len(shells))
            maps[mesh] = {"seeds": per_seed, "constant": {"map": const_path.relative_to(ctx.root).as_posix(), "level": level},
                          "distance": {"map": dist_path.relative_to(ctx.root).as_posix(), "threshold": threshold,
                                       "froxels_mean": float(Q.froxels_per_view(dist_tiles).mean())},
                          "label_counts": {str(k): v for k, v in counts.items()}, "shells": shells}
            print(f"  {mesh}: constant level {level}, distance threshold {threshold:.3f}, calibration accuracy "
                  + ", ".join(f"seed {s} {per_seed[s]['calib_accuracy']:.3f}" for s in per_seed))
        return {"maps": maps}
    return Stage("train", guarded(fn), "a per-region softmax on the training part, 3 seeds; tile maps of the far cap views; "
                                       "constant and distance-rule maps")


def timing_stage() -> Stage:
    """The tool in --mode timing on idea 96's far cap views: arms fixed, fixed_b (A/A), reference (quality only) and the
    learned arm per seed, constant and distance (reported). The header and the rows are checked; a renderer that is not the
    RTX 3080 is INCOMPLETE (BLOCKED)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arm_names = list(ARM_FIXED) + [f"learned_seed{s}" for s in seeds] + [CONSTANT_ARM, DISTANCE_ARM]
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            views = [int(v) for v in info["cap_far_rows"]]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = write_rows(folder / "view_rows.txt", views)
            arms = ["--arm", "fixed=fixed", "--arm", "fixed_b=fixed", "--arm", "reference=reference"]
            for s in seeds:
                arms += ["--arm", f"learned_seed{s}=map:{ctx.root / ctx.out['maps'][mesh]['seeds'][str(s)]['map']}"]
            arms += ["--arm", f"{CONSTANT_ARM}=map:{ctx.root / ctx.out['maps'][mesh]['constant']['map']}"]
            arms += ["--arm", f"{DISTANCE_ARM}=map:{ctx.root / ctx.out['maps'][mesh]['distance']['map']}"]
            scene = ctx.root / ctx.out["scene"][mesh]
            poses = MS.measured_dir(mesh) / "poses.csv"
            prefix = folder / "run"
            proc = fc.run(_tool_args("timing", scene, poses, rows_file, prefix, ctx, arms), log=folder / "timing_tool.log",
                          ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            csv_path = Path(f"{prefix}_timing.csv")
            if not csv_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {csv_path.name} (exit {proc.returncode})")
            header, rows = Q.read_timing_csv(csv_path)
            if "RTX 3080" not in header.get("renderer", ""):
                raise Incomplete(f"{mesh}: the renderer is {header.get('renderer', 'unknown')!r}; the verdict is INCOMPLETE "
                                 f"(BLOCKED), the GPU must be the RTX 3080")
            problems = Q.timing_header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                                repeats=int(ctx.p["repeats"]), passes=int(CFG["passes_per_query"]),
                                                allow_battery=bool(CFG["allow_battery"]),
                                                renderer_required=CFG["renderer_required"])
            if problems:
                raise fc.StepFailed(f"{mesh}: timing header: " + "; ".join(problems))
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            missing = [(v, a) for v in views for a in arm_names if (v, a) not in seen]
            extra = [(r["view"], r["arm"]) for r in rows if r["arm"] not in arm_names]
            if missing or extra or len(rows) != len(views) * len(arm_names):
                raise fc.StepFailed(f"{mesh}: rows do not match (view, arm): {len(missing)} missing, {len(extra)} extra")
            # CPU-paced timing (re-audit S0-3): the fixed arm's GPU time per pass must be at least twice its CPU time per pass.
            fixed_gpu = float(np.median([r["gpu_ns_median"] for r in rows if r["arm"] == "fixed"]))
            fixed_cpu = float(np.median([r["cpu_ns_median"] for r in rows if r["arm"] == "fixed"]))
            if fixed_gpu < 2.0 * fixed_cpu:
                raise Incomplete(f"BLOCKED: {mesh}: CPU-paced timing (fixed arm {fixed_gpu:.0f} ns GPU vs {fixed_cpu:.0f} ns CPU "
                                 f"per pass, GPU must be at least 2 x CPU); the verdict is INCOMPLETE")
            timed[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "timing": csv_path.relative_to(ctx.root).as_posix(),
                           "header": dict(header)}
            print(f"  {mesh}: {len(views)} far cap views, arms {arm_names}")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "the tool's timing of fixed, fixed_b, reference, the learned arms, constant and "
                                        "distance on the far cap views; header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        learned = [f"learned_seed{s}" for s in seeds]
        problems: List[str] = []
        fixed: Dict[str, np.ndarray] = {}
        fixed_b: Dict[str, np.ndarray] = {}
        nets: Dict[str, List[np.ndarray]] = {}
        reported: Dict[str, Dict[str, np.ndarray]] = {CONSTANT_ARM: {}, DISTANCE_ARM: {}}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = [int(v) for v in info["cap_far_rows"]], np.asarray(info["direction_id"], np.int64)
            header, rows = Q.read_timing_csv(ctx.root / ctx.out["timed"][mesh]["timing"])
            for arm in learned + [CONSTANT_ARM, DISTANCE_ARM]:
                reasons = Q.map_problems(rows, arm)
                if arm in learned and reasons:
                    raise Incomplete(f"BLOCKED: degenerate learned map on {mesh}, {arm}: " + "; ".join(reasons)
                                     + " (the network decided nothing; never a verdict)")
            fixed[mesh] = Q.pooled_sums(rows, "fixed", views, directions, ids)
            fixed_b[mesh] = Q.pooled_sums(rows, "fixed_b", views, directions, ids)
            nets[mesh] = [Q.pooled_sums(rows, a, views, directions, ids) for a in learned]
            for arm in (CONSTANT_ARM, DISTANCE_ARM):
                reported[arm][mesh] = Q.pooled_sums(rows, arm, views, directions, ids)
            worst = max(float(n.sum() / fixed[mesh].sum()) for n in nets[mesh])
            arms_all = ["fixed", *learned, CONSTANT_ARM, DISTANCE_ARM]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "worst_seed_ratio": worst,
                              "image_error_mean": {a: float(np.mean([r["image_error_mean"] for r in rows if r["arm"] == a]))
                                                   for a in arms_all},
                              "froxels_mean": {a: float(np.mean([r["froxels"] for r in rows if r["arm"] == a]))
                                               for a in arms_all},
                              "covered_ratio": {s: ctx.out["maps"][mesh]["seeds"][s]["covered_ratio"]
                                                for s in ctx.out["maps"][mesh]["seeds"]}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: fixed_b[m] for m in meshes}, {m: fixed[m] for m in meshes}, draws, level,
                                       limit, half)
            gate = P.pooled_median_ci({m: nets[m] for m in meshes}, {m: fixed[m] for m in meshes}, draws, level)
            other = {arm: P.pooled_median_ci({m: [reported[arm][m]] for m in meshes}, {m: fixed[m] for m in meshes},
                                             draws, level) for arm in (CONSTANT_ARM, DISTANCE_ARM)}
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "reported": other}
            ctx.metrics[f"median_ratio_vs_fixed_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_fixed_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / fixed {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), "
                  f"constant {_f(other[CONSTANT_ARM]['median'])}, distance {_f(other[DISTANCE_ARM]['median'])}, "
                  f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} %")
        for mesh in order:
            header = ctx.out["timed"][mesh]["header"]
            if CFG["renderer_required"] not in header.get("renderer", ""):
                problems.append(f"{mesh}: renderer {header.get('renderer', 'unknown')!r}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure is kept either way; a failing control or a short tier says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per learned arm the degenerate-map guard; per tier the pooled A/A control, the pooled "
                                       "worst-seed median with its joint CI, and the constant and distance arms reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_fixed": u["gate"]["median"],
                         "ci_upper_vs_fixed": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # A PASS is unearned when an ablation (constant or distance rule) is at least as fast as the learned arm in a tier.
        unearned = Q.unearned_tiers({u: units[u]["gate"]["median"] for u in units},
                                    {arm: {u: units[u]["reported"][arm]["median"] for u in units}
                                     for arm in (CONSTANT_ARM, DISTANCE_ARM)})
        tag = f"PASS unearned: an ablation is at least as fast in {', '.join(unearned)}" \
            if result.verdict == "PASS" and unearned else ""
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "",
                 "Gate status: REDESIGNED 2026-11-13 (owner round 51, item 5; [ambigious] [need revision]). The owner reads the "
                 "gate before the run (plan_adaptive_froxels.md section 2).", "",
                 f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
                 + (f" {tag}." if tag else ""), "",
                 "| tier | meshes | learned / fixed (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "## Ablations (reported, never gated): pooled ratio to the fixed grid", "",
                  "| tier | constant level | distance rule |", "|---|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r[CONSTANT_ARM]['median'])} | {_f(r[DISTANCE_ARM]['median'])} |")
        lines += ["", "## Label counts per shell (training rows, covered (view, region) pairs; never gated)", "",
                  "| mesh | shell distance | labels level 0 | level 1 | level 2 |", "|---|---:|---:|---:|---:|"]
        train_maps = ctx.out["maps"]
        for m in ctx.out["order"]:
            for k, c in train_maps[m]["label_counts"].items():
                lines.append(f"| {m} | {train_maps[m]['shells'][int(k)]:.3f} | {c[0]} | {c[1]} | {c[2]} |")
        first = f"learned_seed{int(ctx.p['seeds'][0])}"
        lines += ["", "## Per mesh (reported, never gated)", "",
                  f"| mesh | tier | triangles | worst-seed ratio | fixed froxels | learned froxels ({first}) | "
                  f"image error fixed | image error learned ({first}) | covered-tile froxel ratio ({first}, proxy) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | "
                         f"{s['froxels_mean']['fixed']:.0f} | {s['froxels_mean'][first]:.0f} | "
                         f"{s['image_error_mean']['fixed']:.5f} | {s['image_error_mean'][first]:.5f} | "
                         f"{s['covered_ratio'][str(int(ctx.p['seeds'][0]))]:.3f} |")
        lines += ["", "## What this does not say", "",
                  "- The scene (lights, fog, camera paths of the poses) is synthetic and seeded; a real game's content would change "
                  "the numbers.",
                  "- The froxel pass does not read the mesh's geometry: the mesh enters through the rig centre, the unit radius, the "
                  "region tree and the poses (plan section 4).",
                  "- The network reads only the camera position (plan section 4).",
                  "- The real test is the constant comparison (the constant arm uses the same tile mapping). The covered-tile "
                  "froxel ratio is a froxel-count proxy, reported only; it is not a timing and not gated.",
                  "- The pass is timed hot, one view repeated, a floor on a real frame's cost (as idea 97 notes).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + (f"; {tag}" if tag else "")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md (marked REDESIGNED) and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in CFG["pins"]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 64 passes per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), scene_stage(), regions_stage(), coverage_stage(), labels_stage(), train_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
