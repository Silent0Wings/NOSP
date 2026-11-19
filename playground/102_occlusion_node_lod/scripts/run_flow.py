"""
Idea 102 - a level of detail per tree node from the camera position. Per size tier, on idea 96's 9 merged meshes, the GPU
draw of the mesh with the network's level per node against the mesh with the distance-only level rule fitted on the
training views (N = 512 draws per GL_TIME_ELAPSED query on the RTX 3080, idea 89's held-out far cap views; a view below
40 dB PSNR against the full-detail render counts at the full mesh's time for that arm). Plan:
.ignore/implementation/plan_occlusion_node_lod.md (sections 2, 3, 4). Nothing here is built or run by the worker.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: header and
row checks, series), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 92's
batched_core draws check (B92), idea 95's mesh_source (MS, bound to idea 95's output root of this mode) and size_core (Z),
idea 95's configs/size_tiers.json (the draw geometry, as idea 96 drew with it). Idea 100's node_core (tree, camera features)
is loaded by path; its train_nodes is used through lod_core.

    source      the pins (idea 96's and idea 95's code and configs, their state.json, the groups.csv files) and the recorded
                outputs of idea 96 (inputs, check) and idea 95 (prepare, costs), read, not re-run
    tool        idea 102's tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (idea 100's node_core.build_tree)
    labels      per mesh: the tool's --mode labels on the training poses (the SSE table of every group at levels 1 and 2, the
                cover counts), then the greedy node labels within the 40 dB image budget (lod_core.labels_from_sse)
    distance    per mesh: the distance-only rule with the most triangles removed that keeps every training pose within the
                budget (lod_core.fit_distance_rule on the table), its node levels for the held-out far cap views
    train       per mesh and seed: the level network (lod_core.train_level_net), cross-entropy per node and level
    levels      per mesh and seed: the network's logits per held-out view (timed, reported), the walk, the node levels
    draw        idea 92's draw on the RTX 3080 with the arms distance and learned_seed<S>; full and full_b are the tool's
                fixed arms; the PSNR of every view against full is written with the draw rows; header and rows checked
    score       per tier: the 40 dB floor, the pooled A/A control (full_b / full) and the pooled worst-seed median with
                its joint CI; an arm that is the full mesh on every view of a mesh is recorded and BLOCKS the verdict
    summary     the gate (GateSpec, one row per tier), the level shares and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import sys
import time
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import lod_core as Q  # noqa: E402  (this idea's gate, distance rule, cover walk, PSNR floor and network)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "node_lod.json").read_text(encoding="utf-8"))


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
F95, F93, F92 = F96.F95, F96.F93, F96.F92
G, Z = F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
B92 = F92.B  # idea 92's batched_core: draws_problem (the draws header check)
MS = F95.MS  # idea 95's mesh source (bound by bind() below)
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json: the draw geometry, as idea 96 drew with it
N100 = _load("idea100_node_core", "playground/100_occlusion_node_pruning/scripts/node_core.py")

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
LEARNED = [f"learned_seed{int(s)}" for s in CFG["seeds"]]


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def source96_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records (the dataset and the
    poses of each merged mesh). Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def _tool_args_common(info: Dict[str, Any]) -> List[str]:
    return [str(a) for a in info["mesh_args"]]


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def read_poses(path: Path) -> np.ndarray:
    """(rows, 3) camera positions (px, py, pz) of a poses.csv, indexed by its `index` column (comment lines skipped)."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise fc.StepFailed(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    eye = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    out = np.zeros((int(index.max()) + 1, 3), np.float64)
    out[index] = eye
    return out


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx, cy, cz, nx, ny, nz,
    cone, area, triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return centroid, triangles


def save_tree(path: Path, tree: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles)


def load_tree(path: Path) -> Any:
    with np.load(path) as z:
        return N100.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])


def write_tree_text(path: Path, tree: Any) -> Path:
    """The tree for the tool's --tree (lod_core.tool_tree_lines): one line per node in index order, `PARENT GROUP,GROUP,...`,
    the groups of the node's subtree; breadth-first ids as idea 100's build_tree gives them."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(Q.tool_tree_lines(tree)) + "\n", encoding="utf-8")
    return path


def read_draw_psnr(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv of this idea: idea 92's columns plus psnr_db. (header, rows); columns checked."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    want = (*G.DRAW_COLUMNS, "psnr_db")
    if tuple(reader.fieldnames or ()) != want:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(want)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        rows.append({"view": int(r["view"]), "entry": int(r["entry"]), "arm": r["arm"],
                     "kept_triangles": int(r["kept_triangles"]), "median_ns": float(r["median_ns"]),
                     "min_ns": float(r["min_ns"]), "psnr_db": float(r["psnr_db"])})
    return header, rows


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/node_lod.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _budget() -> float:
    """The summed squared error of one view that gives exactly the PSNR floor (lod_core.image_budget, plan section 3)."""
    return Q.image_budget(float(CFG["psnr_min_db"]), int(CFG95["width"]), int(CFG95["height"]))


def _pinned_paths() -> List[str]:
    """Every file whose digest is part of the params (PARAMS common): this idea's pins, the source runs' state files and
    groups.csv files, and the tool. A resumed run cannot skip `source` onto changed files."""
    paths = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        paths += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json", *run["group_pins"]]
    return paths


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs, check) and idea 95's (prepare, costs), read: every pinned file
    checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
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
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected_groups = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/node_lod.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"]}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/102_occlusion_node_lod/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/node_lod.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 102's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = N100.build_tree(centroid, triangles)
            npz = ctx.stage_dir / m / "tree.npz"
            save_tree(npz, tree)
            txt = write_tree_text(ctx.stage_dir / m / "tree_nodes.txt", tree)
            trees[m] = {"file": _rel(ctx, npz), "text": _rel(ctx, txt), "groups": int(centroid.shape[0]),
                        "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)")


def labels_stage() -> Stage:
    """The tool's --mode labels on the training poses of each mesh (idea 79's training split, data.train_rows). The tool
    writes the SSE table of every group at levels 1 and 2 (PREFIX_sse.bin, float64 (views, G, 2)), the cover counts
    (PREFIX_cover.bin, uint32 (views, G)) and the rows (PREFIX_rows.txt). The greedy node labels within the image budget
    (lod_core.labels_from_sse) are written here as node_labels.bin (uint8, views x nodes). Every file is checked."""
    def fn(ctx: Context):
        bind(ctx)
        budget = _budget()
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            nodes = int(ctx.out["trees"][m]["nodes"])
            groups = int(ctx.out["trees"][m]["groups"])
            tree = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            poses = MS.measured_dir(m) / "poses.csv"
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            train_rows = np.asarray(MS.load_mesh(m).train_rows, np.int64).reshape(-1)
            if train_rows.size == 0:
                raise Incomplete(f"{m}: no training pose")
            rows_file = write_rows(folder / "train_rows.txt", train_rows)
            prefix = folder / "labels_train"
            tree_txt = ctx.root / ctx.out["trees"][m]["text"]
            # Exactly the tool's labels-mode flags (nosp_x102_node_lod.cpp, Usage): the tree as its text form, the floor as
            # --psnr-floor (accepted; the tool's table does not use it, the budget below is the floor).
            fc.run([TOOL, *_tool_args_common(info), "--mode", "labels", "--tree", str(tree_txt),
                    "--max-group", str(int(CFG95["max_group"])), "--poses", str(poses),
                    "--view-rows", str(rows_file), "--out", str(prefix), "--width", str(int(CFG95["width"])),
                    "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--psnr-floor", _num(CFG["psnr_min_db"])], log=folder / "labels_train.log")
            sse_path, cover_path = Path(f"{prefix}_sse.bin"), Path(f"{prefix}_cover.bin")
            rows_out = Path(f"{prefix}_rows.txt")
            if not (sse_path.is_file() and cover_path.is_file() and rows_out.is_file()):
                raise fc.StepFailed(f"{m}: the labels mode wrote no {sse_path.name}, {cover_path.name} or {rows_out.name}")
            views = int(train_rows.size)
            if sse_path.stat().st_size != views * groups * 2 * 8:
                raise fc.StepFailed(f"{m}: {sse_path.name} is {sse_path.stat().st_size} bytes, expected {views} x "
                                    f"{groups} x 2 float64")
            if cover_path.stat().st_size != views * groups * 4:
                raise fc.StepFailed(f"{m}: {cover_path.name} is {cover_path.stat().st_size} bytes, expected {views} x "
                                    f"{groups} uint32")
            got = [int(x) for x in rows_out.read_text(encoding="utf-8").split()]
            if got != [int(v) for v in train_rows]:
                raise fc.StepFailed(f"{m}: {rows_out.name} does not list the training rows in order")
            sse = np.fromfile(sse_path, np.float64).reshape(views, groups, 2)
            cover = np.fromfile(cover_path, np.uint32).reshape(views, groups)
            node_levels_train = Q.labels_from_sse(sse, tree, budget)
            node_path = folder / "node_labels.bin"
            node_levels_train.tofile(node_path)
            labels[m] = {"dir": _rel(ctx, folder), "levels": _rel(ctx, node_path), "sse": _rel(ctx, sse_path),
                         "cover": _rel(ctx, cover_path), "rows": _rel(ctx, rows_file), "count": views, "nodes": nodes,
                         "groups": groups, "budget": budget, "groups_visible_mean": float((cover > 0).sum(axis=1).mean()),
                         "level_shares": [float((node_levels_train == k).mean()) for k in range(3)]}
            print(f"  {m}: {views} training poses, {nodes} nodes, budget {budget:.4g}; label shares "
                  f"{[round(x, 3) for x in labels[m]['level_shares']]}")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the SSE table of the tool's labels mode, then the greedy node labels "
                                        "within the 40 dB image budget, on the training poses")


def distance_stage() -> Stage:
    """Per mesh: the thresholds of the distance-only rule with the most triangles removed that keeps every training pose
    within the image budget (lod_core.fit_distance_rule on the tool's SSE table), and its node levels for the held-out far
    cap views (the distance arm's levels, the tool's --arm file)."""
    def fn(ctx: Context):
        bind(ctx)
        budget = _budget()
        rules: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            tree = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            nodes, groups = int(lab["nodes"]), int(lab["groups"])
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            train_rows = np.asarray([int(v) for v in (ctx.root / lab["rows"]).read_text(encoding="utf-8").split()], np.int64)
            sse = np.fromfile(ctx.root / lab["sse"], np.float64).reshape(train_rows.size, groups, 2)
            thr = Q.fit_distance_rule({"distance": Q.node_distances(poses[train_rows], tree), "sse": sse}, tree, budget,
                                      kept=CFG["level_targets"], grid=int(CFG["distance_grid"]))
            cap = np.asarray(info["cap_far_rows"], np.int64)
            # The tool's --arm file: the node levels (views x nodes, uint8, row-major), not the group levels.
            levels = Q.distance_node_levels(poses[cap], tree, (thr["t1"], thr["t2"]))
            path = ctx.stage_dir / m / "levels_distance.bin"
            path.parent.mkdir(parents=True, exist_ok=True)
            levels.tofile(path)
            rules[m] = {"t1": float(thr["t1"]), "t2": float(thr["t2"]), "removed_triangles": float(thr["removed_triangles"]),
                        "feasible_pairs": int(thr["feasible_pairs"]), "levels": _rel(ctx, path), "views": int(cap.size),
                        "nodes": int(levels.shape[1]), "level_shares": [float((levels == k).mean()) for k in range(3)]}
            print(f"  {m}: distance rule t1 {thr['t1']:.6g}, t2 {thr['t2']:.6g} ({thr['feasible_pairs']} feasible pairs); "
                  f"level shares {[round(x, 3) for x in rules[m]['level_shares']]}")
        return {"rules": rules}
    return Stage("distance", guarded(fn), "per mesh: the distance-only thresholds (most triangles removed within the 40 dB "
                                          "budget of every training pose) and the node levels of the held-out far cap views")


def train_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]),
               "val_fraction": float(CFG["val_fraction"]), "threads": int(CFG["threads"])}
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            nodes = int(lab["nodes"])
            rows = np.asarray([int(v) for v in (ctx.root / lab["rows"]).read_text(encoding="utf-8").split()], np.int64)
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = N100.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            labels = np.fromfile(ctx.root / lab["levels"], np.uint8).reshape(rows.size, nodes)
            # Effective levels as the target (re-audit S1): a node under a coarse ancestor takes its level, not 0.
            labels = Q.effective_levels(labels, load_tree(ctx.root / ctx.out["trees"][m]["file"]))
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                out = ctx.stage_dir / m / f"seed{int(seed)}"
                res = Q.train_level_net(feats, labels, seed=int(seed), cfg=cfg, out_dir=out)
                per_seed[str(seed)] = {"onnx": _rel(ctx, Path(res["onnx"])), "first_loss": float(res["first_loss"]),
                                       "final_loss": float(res["final_loss"]), "val_loss": float(res["val_loss"]),
                                       "best_step": int(res["best_step"]), "steps_run": int(res["steps_run"]),
                                       "parameters": int(res["parameters"]), "fit_rows": int(res["fit_rows"]),
                                       "held_rows": int(res["held_rows"]), "threads": int(res["threads"]),
                                       "torch_version": res["torch_version"],
                                       "class_weights": [float(w) for w in res["class_weights"]],
                                       "label_shares": [float(x) for x in res["label_shares"]]}
                print(f"  {m} seed {seed}: loss {res['first_loss']:.4f} -> {res['final_loss']:.4f}, best step "
                      f"{res['best_step']} of {res['steps_run']}")
            trained[m] = per_seed
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: the level network (ONNX) on the training poses and labels, "
                                       "held-out tenth for early stopping")


def levels_stage() -> Stage:
    """Per mesh, seed and held-out far cap view: the network's logits (one timed ONNX call per view, reported only), the walk
    of lod_core.choose_levels, and the node levels (arg-max) the draw reads."""
    def fn(ctx: Context):
        bind(ctx)
        levels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, tree = ctx.out["meshes"][m], load_tree(ctx.root / ctx.out["trees"][m]["file"])
            nodes = int(ctx.out["trees"][m]["nodes"])
            cap = np.asarray(info["cap_far_rows"], np.int64)
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = N100.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            levels[m] = {}
            for seed in ctx.p["seeds"]:
                onnx = ctx.root / ctx.out["trained"][m][str(seed)]["onnx"]
                Q.predict_levels(onnx, feats[:1])  # builds the session, untimed
                logit_rows, times = [], []
                for i in range(cap.size):
                    t0 = time.perf_counter()
                    lg = Q.predict_levels(onnx, feats[i:i + 1])
                    times.append(time.perf_counter() - t0)
                    logit_rows.append(lg[0])
                logits = np.stack(logit_rows)
                _, visited = Q.choose_levels(logits, tree)  # the walk, for the nodes-visited report
                # The tool's --arm file: each node's arg-max level (views x nodes, uint8, row-major); the tool's walk covers.
                own = Q.node_levels(logits)
                path = ctx.stage_dir / m / f"levels_seed{int(seed)}.bin"
                path.parent.mkdir(parents=True, exist_ok=True)
                own.tofile(path)
                levels[m][str(seed)] = {"levels": _rel(ctx, path), "views": int(cap.size), "nodes": int(own.shape[1]),
                                        "inference_us_median": float(np.median(times)) * 1e6,
                                        "inference_us_mean": float(np.mean(times)) * 1e6,
                                        "nodes_visited_mean": float(visited.mean()), "nodes_total": nodes,
                                        "level_shares": [float((own == k).mean()) for k in range(3)],
                                        # Views where the learned arm draws exactly the distance rule's mesh: a tie by
                                        # construction, reported (re-audit S1; the gate needs < 1, so ties weigh against it).
                                        "tie_share_vs_distance": float(Q.same_group_levels(
                                            own, np.fromfile(ctx.root / ctx.out["rules"][m]["levels"], np.uint8).reshape(
                                                own.shape), tree).mean())}
                print(f"  {m} seed {seed}: {levels[m][str(seed)]['inference_us_median']:.1f} us per view (median), "
                      f"nodes visited {levels[m][str(seed)]['nodes_visited_mean']:.1f} of {nodes}, ties with the distance "
                      f"rule on {100.0 * levels[m][str(seed)]['tie_share_vs_distance']:.0f} % of views")
        return {"levels": levels}
    return Stage("levels", guarded(fn), "per held-out view and seed: the timed ONNX inference, the cover walk, the node levels")


def draw_stage() -> Stage:
    """Idea 92's draw on the RTX 3080 (idea 92's tool with the level arms): per mesh, the header and the rows checked. Arms:
    distance and learned_seed<S> (levels:PATH); full and full_b are the tool's fixed arms."""
    def fn(ctx: Context):
        LEARNED = [f"learned_seed{int(s)}" for s in ctx.p["seeds"]]  # this mode's seeds (quick: one)
        bind(ctx)
        drawn: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            cap = info["cap_far_rows"]
            rows_file = write_rows(folder / "view_rows.txt", cap)
            prefix = folder / "run"
            arms: List[str] = ["--arm", f"distance=levels:{ctx.root / ctx.out['rules'][m]['levels']}"]
            for s in ctx.p["seeds"]:
                arms += ["--arm", f"learned_seed{int(s)}=levels:{ctx.root / ctx.out['levels'][m][str(s)]['levels']}"]
            # Exactly the tool's draw-mode flags (nosp_x102_node_lod.cpp, Usage). Idea 92's tool_arguments is not used: it
            # passes --target, --shell-distances, --directions and --margin, which this tool rejects.
            args = [TOOL, *_tool_args_common(info), "--mode", "draw", "--tree", str(ctx.root / ctx.out["trees"][m]["text"]),
                    "--max-group", str(int(CFG95["max_group"])), "--poses", str(MS.measured_dir(m) / "poses.csv"),
                    "--view-rows", str(rows_file), "--out", str(prefix), "--width", str(int(CFG95["width"])),
                    "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--draws", str(int(CFG["draws"])), "--order-seed", str(int(CFG["order_seed"])), *arms]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            draw_path = Path(f"{prefix}_draw.csv")
            if not draw_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
            header, rows = read_draw_psnr(draw_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            draws = B92.draws_problem(header, int(CFG["draws"]))
            if draws:
                problems.append(draws)
            if problems:
                raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
            G.check_rows(rows, cap, ["full", "full_b", "distance", *LEARNED])
            drawn[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header), "views": len(cap)}
            print(f"  {m}: drawn on the discrete GPU, {len(cap)} views, PSNR per view written")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool with --draws 512 on the RTX 3080 (distance and learned arms, PSNR "
                                      "per view); header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        LEARNED = [f"learned_seed{int(s)}" for s in ctx.p["seeds"]]  # this mode's seeds (quick: one)
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = ["full", "full_b", "distance", *LEARNED]
        floor_arms = ["distance", *LEARNED]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, drawn = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh]
            _, rows = read_draw_psnr(ctx.root / drawn["draw"])
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            psnr = {a: [float(r["psnr_db"]) for r in rows if r["arm"] == a] for a in floor_arms}
            floored: Dict[str, int] = {}
            current = rows
            for a in floor_arms:  # each arm's views below 40 dB take the full mesh's time for that arm
                current, floored[a] = Q.psnr_floor_rows(current, [a], "full", float(CFG["psnr_min_db"]))
            sums[mesh] = {a: P.direction_sums(G.series(current, a, views), directions, ids) for a in arms}
            # Guard (plan section 3): an arm that is the full mesh on every view of this mesh makes no level choice, so it is
            # recorded here and the verdict is INCOMPLETE (BLOCKED), never a PASS.
            nodes = int(ctx.out["trees"][mesh]["nodes"])
            arm_files = {"distance": ctx.out["rules"][mesh]["levels"],
                         **{f"learned_seed{int(s)}": ctx.out["levels"][mesh][str(s)]["levels"] for s in ctx.p["seeds"]}}
            full_arms = [a for a, rel in arm_files.items()
                         if Q.full_mesh_arm(np.fromfile(ctx.root / rel, np.uint8).reshape(-1, nodes))]
            if full_arms:
                problems.append(f"{mesh}: {', '.join(full_arms)} is the full mesh on every view (no level is chosen)")
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "psnr_db_mean": {a: float(np.mean(psnr[a])) for a in floor_arms},
                              "psnr_db_min": {a: float(np.min(psnr[a])) for a in floor_arms},
                              "floored": floored, "full_mesh_arms": full_arms,
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["distance"].sum())
                                                      for a in LEARNED)}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den: Dict[str, Dict[str, np.ndarray]],
                   den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: den[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, LEARNED, sums, "distance", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"distance_vs_full": pooled(sums, ["distance"], sums, "full", meshes),
                                        "learned_vs_full": pooled(sums, LEARNED, sums, "full", meshes)}}
            ctx.metrics[f"median_ratio_vs_distance_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_distance_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / distance {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control or a short tier says nothing about the levels.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the 40 dB floor, the pooled A/A control, the pooled worst-seed median and "
                                       "its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        LEARNED = [f"learned_seed{int(s)}" for s in ctx.p["seeds"]]  # this mode's seeds (quick: one)
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_distance": u["gate"]["median"],
                         "ci_upper_vs_distance": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / distance (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | "
                 "gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['draws']} draws per timer query, order "
                  f"seed {CFG['order_seed']}; views below {CFG['psnr_min_db']} dB PSNR count at the full mesh's time for "
                  "that arm.", "", "## Per tier, reported with the gate", "",
                  "| tier | distance / full GPU | learned / full GPU | distance A/A |", "|---|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['distance_vs_full']['median'])} | {_f(r['learned_vs_full']['median'])} | "
                         f"{_f(u['control']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | PSNR mean, distance (dB) | PSNR mean, learned (dB) | PSNR min, learned (dB) "
                  "| views floored, learned | worst-seed ratio | full-mesh arms |", "|---|---|---:|---:|---:|---:|---:|---:|---|"]
        for m, s in per_mesh.items():
            learned_floor = sum(s["floored"][a] for a in LEARNED)
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['psnr_db_mean']['distance']:.2f} | "
                         f"{np.mean([s['psnr_db_mean'][a] for a in LEARNED]):.2f} | "
                         f"{min(s['psnr_db_min'][a] for a in LEARNED):.2f} | {learned_floor} | {_f(s['worst_seed_ratio'])} | "
                         f"{', '.join(s['full_mesh_arms']) or 'none'} |")
        lines += ["", "## Level shares (reported, never gated)", "",
                  "Training labels are shares over the training poses; the arms are shares over the held-out far cap views.", "",
                  "| mesh | arm | level 0 | level 1 | level 2 |", "|---|---|---:|---:|---:|"]
        for m in ctx.out["order"]:
            shares = [("training labels", ctx.out["labels"][m]["level_shares"]),
                      ("distance", ctx.out["rules"][m]["level_shares"])]
            shares += [(f"learned seed {int(s)}", ctx.out["levels"][m][str(s)]["level_shares"]) for s in ctx.p["seeds"]]
            for name, sh in shares:
                lines.append(f"| {m} | {name} | {sh[0]:.3f} | {sh[1]:.3f} | {sh[2]:.3f} |")
        lines += ["", "## What this does not say", "",
                  "- The draw is timed hot: one view 512 times back to back, every mesh uploaded once; the level meshes are "
                  "built before the timing, so the level choice itself is not timed in the gate (the network's inference is "
                  "reported in the levels stage).",
                  "- One draw per frame per mesh. The GPU rows are one laptop's (RTX 3080 Laptop).",
                  "- PSNR is measured against the full-detail render of the same view; holes are not reported here.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of the pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in _pinned_paths()}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 draws.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=[int(s) for s in CFG["seeds"]], repeats=int(CFG["repeats"]), max_steps=int(CFG["max_steps"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, fewer steps. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=[int(s) for s in CFG["quick_seeds"]], repeats=int(CFG["quick_repeats"]),
               max_steps=int(CFG["quick_max_steps"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), distance_stage(), train_stage(), levels_stage(),
          draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
