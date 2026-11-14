"""
Idea 122 - pooled region masks now, the exact mask once it is ready. Per size tier, on idea 96's 9 merged meshes, the frame time
of a draw that never waits for the network: the frame draws the pooled mask of the nearest pooled ball that holds the camera
(else the nearest centre) until idea 100's camera network has finished the exact mask for an earlier camera on a second thread;
from then on the exact mask alone (the pool is only the fallback). Frame time is the larger of the render thread's CPU time
and the frame's GPU draw time, both for one draw, on 8 camera paths per mesh, against exact back-face culling at the camera point
(the baseline, drawn twice for the A/A control). Plan:
.ignore/implementation/plan_occlusion_pooled_masks_async.md (sections 2 to 4). The gate is REDESIGNED (owner round 51 item 5),
[ambigious] [need revision]: the owner reads it before the run.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 96's inputs (merged meshes, rig centres, far
shell distances, mesh arguments, field of view), idea 95's prepare entries (unit radius, the cap's lowest y, idea 79's
covering radius) and its train record (idea 100's networks are read from idea 100's train stage, not from idea 95), idea 93's
pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 87's gpu_core (G: tool header and renderer
checks, the CSV split), idea 95's configs/size_tiers.json (the geometry and image size of the recipe). Idea 100's node_core
and train_nodes are loaded by path too (its tree, camera features, walk and ONNX inference), idea 99's live_core for its
camera paths, and idea 101's query_core for the tree's binary layout. Their outputs are read, never retrained here.

    source     the pins (idea 96's, idea 95's and idea 100's code, configs and state.json, the groups.csv files and the networks)
               and the recorded outputs of idea 96 (inputs), idea 95 (prepare) and idea 100 (train: each seed's network and tau)
    tool       idea 122's tool at its pin, then --self-check
    tree       per mesh: the binary tree over idea 79's group centroids (node_core.build_tree), in idea 101's binary layout, and
               the removable flags of the groups
    pool       per mesh: the region centres (split_pool_centres, a fixed seed); per seed, the 100 region masks, each the union of
               idea 100's walk over the region's camera points with that seed's network and tau (uint8 files)
    paths      per mesh, the camera paths (idea 99's split_camera_paths, seed 20261299), written to camera_paths.csv
    timing     per mesh: the tool with arms full, backface (baseline), backface_b (A/A), and per seed pooled_async, pooled_only,
               exact_now and distance_rule; header,
               rows, one resident size per arm checked
    score      per tier: the pooled A/A control, the pooled worst-seed median of the gated arm over the back-face baseline with
               its joint CI over path ids, the degeneracy guard, the unearned mark, and the reported arms and memory
    summary    the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import pooled_async_core as Q  # noqa: E402  (renamed 2026-11-14 from pooled_core: it shadowed idea 93's pooled_core; this idea's gate, pool, frame time, arguments and binary layouts)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "pooled_async.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow). A pin mismatch is not an
    import error (--list and --describe-gate still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


F96 = _load("idea96_flow", CFG["idea96_flow"])
F95, F93, F92, G, Z = F96.F95, F96.F93, F96.F92, F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's tree, camera features and walk
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # idea 100's ONNX inference
LIVE = _load("idea99_live_core", CFG["idea99_live_core"])  # idea 99's camera paths (split_camera_paths)
BIN101 = _load("idea101_query_core", CFG["idea101_query_core"])  # idea 101's tree file layout (tree_bytes)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Path) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def source100_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea100_root"]


def _flag(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes")


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,) int64, removable (G,) bool) of idea 79's groups.csv (columns group, removable, cx, cy,
    cz, ..., triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    removable = np.asarray([_flag(r["removable"]) for r in rows], bool)
    return centroid, triangles, removable


def save_tree(path: Path, tree: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles)


def load_tree(path: Path) -> Any:
    with np.load(path) as z:
        return NODE.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])


def write_paths(path: Path, rows: np.ndarray) -> Path:
    """The tool's --path file: a header, then frame, path id, x, y, z per camera position."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(Q.PATH_COLUMNS)
        for r in rows:
            writer.writerow([int(r[0]), int(r[1]), *(f"{float(v):.17g}" for v in r[2:])])
    return path


def read_frames(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_frames.csv: (header, rows). '# key=value' lines are the header (idea 87's split_header); the columns must be
    FRAME_COLUMNS. Each row is typed; times are float, counts and ids int."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != Q.FRAME_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(Q.FRAME_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        where = f"{path} frame {r.get('frame')!r} path {r.get('path')!r} arm {r.get('arm')!r}"
        try:
            rows.append({"frame": int(r["frame"]), "path": int(r["path"]), "arm": r["arm"], "source": r["source"],
                         "cells_drawn": int(r["cells_drawn"]), "triangles_drawn": int(r["triangles_drawn"]), "age": int(r["age"]), "mask_id": int(r["mask_id"]),
                         "differ_cells": int(r["differ_cells"]), "inference_ns": float(r["inference_ns"]),
                         "cpu_ns": float(r["cpu_ns"]), "gpu_ns_median": float(r["gpu_ns_median"]),
                         "gpu_ns_min": float(r["gpu_ns_min"]), "resident_bytes": int(r["resident_bytes"])})
        except (KeyError, TypeError, ValueError) as exc:
            raise fc.StepFailed(f"{where}: a field is not a number") from exc
    return header, rows


def check_frames(rows: Sequence[Mapping[str, Any]], paths: int, frames: int, arms: Sequence[str]) -> None:
    """StepFailed unless rows hold exactly one row for every (frame, path, arm) asked for, and nothing else, with a known
    source, finite timings (GPU positive), a positive resident size, and an exact mask id exactly on the exact-source rows."""
    want = {(f, p, a) for f in range(frames) for p in range(paths) for a in arms}
    seen: set = set()
    for r in rows:
        key = (int(r["frame"]), int(r["path"]), r["arm"])
        if key in seen:
            raise fc.StepFailed(f"repeated frame row {key}")
        if key not in want:
            raise fc.StepFailed(f"a frame row {key} that was not asked for")
        if r["source"] not in Q.SOURCES:
            raise fc.StepFailed(f"frame row {key}: source {r['source']!r} is not one of {list(Q.SOURCES)}")
        if (r["source"] == "exact") != (r["mask_id"] >= 0):
            raise fc.StepFailed(f"frame row {key}: source {r['source']!r} with mask id {r['mask_id']} (an exact mask has an id)")
        if not (math.isfinite(r["cpu_ns"]) and math.isfinite(r["gpu_ns_median"]) and r["gpu_ns_median"] >= 0.0):
            raise fc.StepFailed(f"frame row {key}: a time is not finite or negative")
        # A frame with no draw (no cell, no triangle) has GPU time 0 and is counted, never divided by. A drawn frame must have
        # a positive GPU time, and the two counts must agree.
        if (r["cells_drawn"] == 0) != (r["triangles_drawn"] == 0):
            raise fc.StepFailed(f"frame row {key}: cells_drawn {r['cells_drawn']} and triangles_drawn {r['triangles_drawn']} disagree")
        if r["cells_drawn"] > 0 and r["gpu_ns_median"] <= 0.0:
            raise fc.StepFailed(f"frame row {key}: a frame that draws has no GPU time")
        if r["resident_bytes"] <= 0:
            raise fc.StepFailed(f"frame row {key}: resident bytes must be positive")
        seen.add(key)
    missing = sorted(want - seen)
    if missing:
        raise fc.StepFailed(f"{len(missing)} frame rows are missing, e.g. {missing[:4]}")


def arm_report(rows: Sequence[Mapping[str, Any]], arm: str) -> Dict[str, Any]:
    """Reported, never gated: the frames of one arm by source, the age of its exact mask in frames and the computation time
    of its exact masks (frames that drew an exact mask only). Timing is not a latency result: the worker finishes within one
    frame's rounds, so the age is always 1 or 0 here (audit item 8)."""
    sel = [r for r in rows if r["arm"] == arm]
    ages = [r["age"] for r in sel if r["age"] >= 0]
    infer = [r["inference_ns"] for r in sel if r["inference_ns"] >= 0]
    return {"frames_by_source": {src: sum(1 for r in sel if r["source"] == src) for src in Q.SOURCES},
            "no_draw_frames": sum(1 for r in sel if r["cells_drawn"] == 0),
            "triangles_mean": float(np.mean([r["triangles_drawn"] for r in sel])) if sel else math.nan,
            "age_mean": float(np.mean(ages)) if ages else math.nan,
            "age_max": int(max(ages)) if ages else -1,
            "inference_ns_mean": float(np.mean(infer)) if infer else math.nan}


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/pooled_async.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run (inputs), idea 95's (prepare) and idea 100's (train) of the same mode, read: every pinned file
    checked, then the outputs taken as they are. Each seed's network must be the one idea 100's train stage recorded."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{run['idea100_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], state100: run["idea100_state_sha256"], **run["group_pins"],
                **run["idea100_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = ([] if "inputs" in st96 else ["96:inputs"]) + ([] if "prepare" in st95 else ["95:prepare"]) + \
                  ([] if "train" in st100 else ["100:train"])
        if missing:
            raise Incomplete(f"idea 96's, 95's or 100's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        groups = {m: _repo_rel(source95_root(ctx) / prep95[m]["dir"] / "groups.csv") for m in order}
        if set(run["group_pins"]) != set(groups.values()):
            raise fc.StepFailed("configs/pooled_async.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(groups.values())}")
        train100 = st100["train"]["outputs"]["trained"]
        meshes: Dict[str, Any] = {}
        prep: Dict[str, Any] = {}
        trained: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "groups": groups[m]}
            prep[m] = {"unit_radius": float(prep95[m]["unit_radius"]), "cap_min_y": float(prep95[m]["cap_min_y"]),
                       "covering_radius_rad": float(prep95[m]["topology"]["covering_radius_rad"])}
            if m not in train100:
                raise Incomplete(f"idea 100's {ctx.mode} run has no networks for {m}")
            trained[m] = {}
            for s in ctx.p["seeds"]:
                rec = train100[m].get(str(s))
                if rec is None or rec.get("tau") is None:
                    raise Incomplete(f"idea 100's {ctx.mode} run has no network and tau for {m} seed {s}")
                trained[m][str(s)] = {"onnx": _repo_rel(source100_root(ctx) / rec["onnx"]), "tau": float(rec["tau"])}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 100's networks and tau read for each")
        return {"meshes": meshes, "order": order, "prep": prep, "trained": trained}
    return Stage("source", guarded(fn), "the pins and idea 96's, idea 95's and idea 100's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/122_occlusion_pooled_masks_async/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/pooled_async.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 122's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Per mesh: the binary tree over idea 79's group centroids (idea 100's build_tree), its file in idea 101's layout, and the
    removable flags as uint8 (G,) (1 = removable)."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, triangles, removable = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            save_tree(folder / "tree.npz", tree)
            (folder / "tree.bin").write_bytes(BIN101.tree_bytes(tree))
            (folder / "removable.bin").write_bytes(np.ascontiguousarray(removable, dtype=np.uint8).tobytes())
            (folder / "centroids.bin").write_bytes(Q.centroid_bytes(centroid))
            trees[m] = {"npz": _rel(ctx, folder / "tree.npz"), "bin": _rel(ctx, folder / "tree.bin"),
                        "removable": _rel(ctx, folder / "removable.bin"), "centroids": _rel(ctx, folder / "centroids.bin"),
                        "groups": int(centroid.shape[0]),
                        "removable_groups": int(removable.sum()), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups ({trees[m]['removable_groups']} removable), {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids, in idea 101's layout, and the "
                                      "removable flags")


def pool_stage() -> Stage:
    """Per mesh: the region centres (split_pool_centres, the pool seed), then per seed the region masks: idea 100's network and
    walk, with that seed's tau, over every region's camera points in one batch, unioned per region. Written as uint8 files."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            tree = load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            groups = int(ctx.out["trees"][m]["groups"])
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            centres = Q.split_pool_centres(info["rig_centre"], info["distances"], prep["cap_min_y"], prep["unit_radius"],
                                           prep["covering_radius_rad"], float(CFG["pool_margin"]), int(CFG["pool_seed"]),
                                           count=int(CFG["pool_count"]))
            centre_path = folder / "pool_centres.bin"
            centre_path.write_bytes(Q.centre_bytes(centres))
            per_seed: Dict[str, Any] = {}
            for s in seeds:
                onnx = fc.REPO / ctx.out["trained"][m][str(s)]["onnx"]
                tau = float(ctx.out["trained"][m][str(s)]["tau"])

                def walk_fn(points: np.ndarray, onnx: Path = onnx, tau: float = tau, tree: Any = tree) -> np.ndarray:
                    feats = NODE.camera_features(points, info["rig_centre"], prep["unit_radius"])
                    kept, _ = NODE.walk_batch(TN.predict_keep(onnx, feats), tau, tree)
                    return kept

                masks = Q.pool_masks(walk_fn, centres, int(CFG["region_points"]))
                if masks.shape[1] != groups:
                    raise fc.StepFailed(f"{m}: the pool masks cover {masks.shape[1]} cells, the mesh has {groups} groups")
                path = folder / f"pool_seed{s}.bin"
                path.write_bytes(Q.pool_bytes(masks))
                per_seed[str(s)] = {"masks": _rel(ctx, path), "regions": int(masks.shape[0]), "groups": groups,
                                    "bytes": int(masks.size), "kept_share_mean": float(masks.mean())}
                print(f"  {m} seed {s}: {masks.shape[0]} region masks, {float(masks.mean()):.3f} of the cells kept on average")
            out[m] = {"centres": _rel(ctx, centre_path), "count": int(centres.shape[0]), "seeds": per_seed}
        return {"pool": out}
    return Stage("pool", guarded(fn), "per mesh: the region centres, and per seed the region masks from idea 100's network "
                                      "and tau (uint8 files)")


def paths_stage() -> Stage:
    """Per mesh: the camera paths inside the far shells and the cap (idea 99's split_camera_paths, the path seed), written as
    camera_paths.csv for the tool's --path."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows = LIVE.split_camera_paths(info["rig_centre"], info["distances"], prep["cap_min_y"], int(CFG["path_seed"]),
                                           paths=int(CFG["paths"]), frames=int(CFG["frames"]))
            path_csv = write_paths(folder / "camera_paths.csv", rows)
            out[m] = {"paths": _rel(ctx, path_csv), "rows": int(rows.shape[0])}
            print(f"  {m}: {rows.shape[0]} camera positions ({CFG['paths']} paths of {CFG['frames']} frames)")
        return {"camera_paths": out}
    return Stage("paths", guarded(fn), "per mesh, the camera paths inside the far shells and the cap (seed from the config)")


def timing_stage() -> Stage:
    """Per mesh: the tool with the baseline and its A/A twin (backface, backface_b), and per seed the four network arms, on the camera
    paths; the header, the frame rows and one resident size per arm checked."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "run"
            nets = {s: (fc.REPO / ctx.out["trained"][m][str(s)]["onnx"], float(ctx.out["trained"][m][str(s)]["tau"]))
                    for s in seeds}
            pools = {s: ctx.root / ctx.out["pool"][m]["seeds"][str(s)]["masks"] for s in seeds}
            # The tool's flags, as cpp/src/nosp_x122_pooled_async.cpp reads them. --rig and --target are both the rig centre
            # here: the network's features are taken from the rig, and the camera looks at it.
            rig = ",".join(_num(v) for v in info["rig_centre"])
            args = [TOOL, *[str(a) for a in info["mesh_args"]], "--max-group", str(int(CFG95["max_group"])),
                    "--target", rig, "--rig", rig, "--unit-radius", _num(prep["unit_radius"]),
                    "--tree", str(ctx.root / ctx.out["trees"][m]["bin"]),
                    "--removable", str(ctx.root / ctx.out["trees"][m]["removable"]),
                    "--centroids", str(ctx.root / ctx.out["trees"][m]["centroids"]),
                    "--pool-centres", str(ctx.root / ctx.out["pool"][m]["centres"]),
                    "--path", str(ctx.root / ctx.out["camera_paths"][m]["paths"]), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--draws", str(int(CFG["draws"])), "--order-seed", str(int(CFG["order_seed"])),
                    *Q.pool_tokens(pools), *Q.net_tokens(nets)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            frames_path = Path(f"{prefix}_frames.csv")
            if not frames_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {frames_path.name} (exit {proc.returncode})")
            header, rows = read_frames(frames_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if header.get("draws") != str(int(CFG["draws"])):
                problems.append(f"draws {header.get('draws')!r}, expected {CFG['draws']}")
            if problems:
                raise fc.StepFailed(f"{m}: frames.csv header: " + "; ".join(problems))
            check_frames(rows, int(CFG["paths"]), int(CFG["frames"]), arms)
            resident: Dict[str, int] = {}
            for arm in arms:
                sizes = {r["resident_bytes"] for r in rows if r["arm"] == arm}
                if len(sizes) != 1:
                    raise fc.StepFailed(f"{m}: arm {arm} reports {len(sizes)} resident sizes, expected one")
                resident[arm] = int(sizes.pop())
            timed[m] = {"dir": _rel(ctx, folder), "frames": _rel(ctx, frames_path), "header": dict(header),
                        "resident_bytes": resident}
            print(f"  {m}: {len(rows)} frame rows, {len(arms)} arms")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool on the camera paths, the baseline pair and four arms per seed; header, "
                                        "rows and resident sizes checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (backface_b / backface), the pooled worst-seed median of the gated arm over the
    back-face baseline with its joint CI over path ids, the degeneracy guard (per mesh and seed), the unearned mark, and the
    reported arms and memory (idea 93's pooled_core)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        arms = Q.arm_names(seeds)
        gated = [Q.async_arm(s) for s in seeds]
        ids = np.arange(int(CFG["paths"]), dtype=np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        draws = K.split_bootstrap_draws(ids.size, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            renderer = G.renderer_problem(timed["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{m}: {renderer}")
            _, rows = read_frames(ctx.root / timed["frames"])
            sums[m] = {}
            for arm in arms:
                sel = [r for r in rows if r["arm"] == arm]
                pids = np.array([r["path"] for r in sel], np.int64)
                ft = Q.frame_time([r["cpu_ns"] for r in sel], [r["gpu_ns_median"] for r in sel], arm)
                sums[m][arm] = Q.frame_sums(ft, pids, ids)
            res = {k: int(v) for k, v in timed["resident_bytes"].items()}
            memory = {str(s): Q.memory_ratio(res[Q.async_arm(s)], res["backface"]) for s in seeds}
            degen: Dict[str, str] = {}
            groups = int(ctx.out["trees"][m]["groups"])
            for s in seeds:
                sel = [r for r in rows if r["arm"] == Q.async_arm(s)]
                reason = Q.degenerate([r["mask_id"] for r in sel], [r["differ_cells"] for r in sel],
                                      [r["cells_drawn"] for r in sel], groups)
                degen[str(s)] = reason
                if reason:
                    problems.append(f"{m} seed {s}: the network decides nothing ({reason})")
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"], "resident_bytes": res,
                           "memory_ratio": memory, "memory_worst": max(memory.values()), "degenerate": degen,
                           "arms": {arm: arm_report(rows, arm) for arm in arms},
                           "ratio_worst_seed": max(float(sums[m][a].sum() / sums[m]["backface"].sum()) for a in gated)}
            # Guard: a gated or baseline frame that draws nothing has no timing to compare; the verdict is INCOMPLETE.
            for arm in gated + ["backface", "backface_b"]:
                empty = per_mesh[m]["arms"][arm]["no_draw_frames"]
                if empty:
                    problems.append(f"{m} {arm}: {empty} frames draw nothing (no timing to compare)")

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["backface_b"] for m in meshes}, {m: sums[m]["backface"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(gated, "backface", meshes)
            memory_worst = max(per_mesh[m]["memory_worst"] for m in meshes)
            reported = {"full_vs_backface": pooled(["full"], "backface", meshes),
                        "pooled_only_vs_backface": pooled([Q.pooled_arm(s) for s in seeds], "backface", meshes),
                        "exact_now_vs_backface": pooled([Q.exact_arm(s) for s in seeds], "backface", meshes),
                        "distance_rule_vs_backface": pooled([Q.distance_arm(s) for s in seeds], "backface", meshes)}
            # The mark (reported, never gated): the budget-matched rule is at least as fast as the network in this tier.
            is_unearned = Q.unearned(float(reported["distance_rule_vs_backface"]["median"]), float(gate["median"]))
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "memory_worst": memory_worst,
                           "reported": reported, "unearned": is_unearned}
            ctx.metrics[f"median_ratio_vs_backface_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_backface_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled (pooled + async) / back-face {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), distance rule / back-face {_f(reported['distance_rule_vs_backface']['median'])}"
                  f"{' (UNEARNED mark)' if is_unearned else ''}, memory worst (reported) {_f(memory_worst)}, pooled A/A "
                  f"{_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or a decided-nothing network says nothing
        # about the arms' timings, so the verdict is INCOMPLETE, not a FAIL.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control (backface_b / backface), the pooled worst-seed median "
                                       "against the back-face baseline and its joint CI; the unearned mark, the reported arms "
                                       "and the memory figure")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # The mark (idea 104's rule): a PASS is UNEARNED where the budget-matched distance rule is at least as fast as the network.
        unearned = [unit for unit, u in units.items() if u.get("unearned")]
        mark = ""
        if result.verdict == "PASS" and unearned:
            mark = " UNEARNED PASS: the distance rule is at least as fast as the network in " + ", ".join(unearned) + "."
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).{mark}", "",
                 "| tier | meshes | (pooled + async) / back-face, pooled, worst seed | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the {CFG['paths']} camera path ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Paths: seed {CFG['path_seed']}, "
                  f"{CFG['frames']} frames each; order seed {CFG['order_seed']}, {CFG['draws']} draws per timer query.", "",
                  "## Per tier, reported with the gate (never gated)", "",
                  "| tier | full / back-face | pooled only / back-face | exact now / back-face | distance rule / back-face | "
                  "distance rule at least as fast (UNEARNED mark) | memory worst (async / back-face, reported) |",
                  "|---|---:|---:|---:|---:|---|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['full_vs_backface']['median'])} | {_f(r['pooled_only_vs_backface']['median'])} | "
                         f"{_f(r['exact_now_vs_backface']['median'])} | {_f(r['distance_rule_vs_backface']['median'])} | "
                         f"{'yes' if u['unearned'] else 'no'} | {_f(u['memory_worst'])} |")
        arm_list = list(next(iter(per_mesh.values()))["arms"].keys())
        lines += ["", "## Draw volume per arm (triangles drawn per frame, mean over frames, relative to the full mesh; mean over "
                  "the tier's meshes)", "", "| arm | " + " | ".join(units) + " |", "|---|" + "---:|" * len(units)]
        for a in arm_list:
            cells = []
            for u in units.values():
                vals = [per_mesh[m]["arms"][a]["triangles_mean"] / per_mesh[m]["arms"]["full"]["triangles_mean"]
                        for m in u["meshes"]]
                cells.append(_f(float(np.mean(vals))))
            lines.append(f"| {a} | " + " | ".join(cells) + " |")
        no_draw = {a: sum(per_mesh[m]["arms"][a]["no_draw_frames"] for m in per_mesh) for a in arm_list}
        lines += ["", "Frames that draw nothing, summed over the run: " + ", ".join(f"{a} {n}" for a, n in no_draw.items() if n)
                  + ("" if any(no_draw.values()) else "none") + ".", ""]
        lines += ["", "## Per mesh and seed (reported, never gated)", "",
                  "| mesh | tier | triangles | memory ratio (async, per seed) | frames by source, async (pooled / exact) | "
                  "exact-mask age, mean / max | inference us, async (mean) | degeneracy |", "|---|---|---:|---|---|---|---:|---|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s = per_mesh[m]
                cells, frames, ages, infer, degen = [], [], [], [], []
                for x in ctx.p["seeds"]:
                    a = s["arms"][Q.async_arm(x)]
                    cells.append(_f(s["memory_ratio"][str(x)]))
                    frames.append(f"{a['frames_by_source']['pooled']} / {a['frames_by_source']['exact']}")
                    ages.append(f"{_f(a['age_mean'])} / {a['age_max']}")
                    infer.append(f"{a['inference_ns_mean'] / 1e3:.1f}" if np.isfinite(a["inference_ns_mean"]) else "n/a")
                    degen.append(s["degenerate"][str(x)] or "none")
                lines.append(f"| {m} | {unit} | {s['triangles']} | {'; '.join(cells)} | {'; '.join(frames)} | "
                             f"{'; '.join(ages)} | {', '.join(infer)} | {'; '.join(degen)} |")
        lines += ["", "## What this does not say", "",
                  "- The frame time takes the larger of the render thread's CPU time and the GPU draw time, as if the inference "
                  "thread cost nothing else. The async worker of each network runs during the rounds of every arm, so its CPU "
                  "load is inside every arm's timing; memory and cache traffic are not measured.",
                  "- The baseline culls by the camera point with the ball veto (idea 121's rule); the masked arms cull by group "
                  "masks. The comparison is the owner's rule, not a like-for-like cull.",
                  "- The paths are synthetic; the bootstrap resamples only 8 of them, so the CI is wide by construction.",
                  "- A pooled mask covers its region only conservatively. A camera outside every pooled ball uses the single "
                  "nearest region. Until the first exact mask of a path is ready the pool is drawn; after that the exact mask "
                  "alone is drawn; a mask computed for another path is never used.",
                  "- The exact mask is one frame old in practice (the worker finishes within one frame's rounds): the age column "
                  "says so, and the timings say nothing about latency under a slower network. Holes are not computed in this design: idea 96's state holds no ray-visible mask for these camera paths (its run_flow "
                  "records no visibility per camera), so holes cannot be measured here.",
                  "- Budget timing: the distance rule keeps the same number of removable groups as exact_now of the SAME frame f, "
                  "but the gated arm draws the exact mask computed for frame f-1 (age 1). The rule's budget is matched to the "
                  "network's kept count, not to the mask the gated arm draws on that frame.",
                  "- The distance rule keeps the same number of removable groups as the exact mask of the frame, ranked by group "
                  "centroid. It is reported, never gated; its PASS mark (UNEARNED) is a mark.",
                  "- The pool uses idea 100's networks, which were trained on idea 79's bucket balls; a camera far from every "
                  "trained ball is outside their training range.",
                  "- One laptop and GPU model (RTX 3080 Laptop).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _digests() -> Dict[str, str]:
    rels = [*CFG["pins"], *(k for r in CFG["source_runs"].values() for k in (*r["group_pins"], *r["idea100_pins"]))]
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in rels}


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, pinned_sha256=_digests()),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds per arm.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), pool_stage(), paths_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
