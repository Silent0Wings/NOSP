"""
Idea 124 - a level of detail per mesh part (idea 79 group) from what is visible. Per size tier, on idea 96's 9 merged meshes,
the GPU draw of the mesh with the network's level per group against the mesh with the per-group distance rule fitted on the
training views (N = 512 draws per GL_TIME_ELAPSED query on the RTX 3080, idea 89's held-out cap views at every distance
shell; a view below 40 dB PSNR against the full-detail render counts at the full mesh's time for that arm). Reported arms:
idea 100's pruning alone, idea 100's pruning plus the distance rule, and a constant level map. Plan:
.ignore/implementation/plan_occlusion_visible_part_lod.md (sections 2, 3, 4). Nothing here is built or run by the worker.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G), idea 93's pooled_core (P),
idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 92's batched_core draws check (B92), idea 95's mesh_source
(MS, bound to idea 95's output root of this mode) and size_core (Z), idea 95's configs/size_tiers.json (the draw geometry).
Idea 100's node_core and train_nodes are loaded by path (through part_lod_core); idea 100's own finished run is read for
its trained networks, taus and trees (the reported pruning arms), never re-run.

    source      the pins (idea 96's, idea 95's and idea 100's code, configs and state files, the groups.csv files) and the
                recorded outputs of idea 96 (inputs, check) and idea 95 (prepare, costs), read, not re-run
    tool        this idea's tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (idea 100's node_core.build_tree)
    labels      per mesh: the tool's --mode labels on the training poses (SSE table of every group at levels 1, 2 and 3) and
                on the cap views (visibility, for the holes); the greedy group labels within the 40 dB budget; the cost check
    train       per mesh and seed: the level network (part_lod_core.train_level_net), cross-entropy per group and level
    levels      per mesh: the per-group distance rule (fitted on the training views), the constant map, per seed the
                network's logits per cap view (timed, reported) and the arg-max levels, and idea 100's pruning arms
    draw        per mesh: the network-must-decide guard and the cost check first, then the tool's --mode draw on the RTX 3080
                with every arm; PSNR of every view against full is written with the draw rows; header and rows checked
    score       per tier: the 40 dB floor, the pooled A/A control (full_b / full) and the pooled worst-seed median with its
                joint CI; holes and PSNR reported; an arm that is the full mesh on every view blocks the verdict
    summary     the gate (GateSpec, one row per tier), the unearned mark, the level shares and gate_summary.md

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

import part_lod_core as Q  # noqa: E402  (this idea's gate, levels, distance rule, guards, network)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "visible_part_lod.json").read_text(encoding="utf-8"))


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
N100 = Q.N100  # idea 100's node_core (tree, walk, camera features), loaded by path in part_lod_core
TN = Q.TN      # idea 100's train_nodes (held-out split, ONNX inference of the pruning networks)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
FULL_ARMS = ["full", "full_b"]  # the tool's fixed arms
N_SSE_LEVELS = 3               # the tool's SSE table holds levels 1, 2 and 3 (part_lod_core.N_LEVELS - 1)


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


def read_int_list(path: Path) -> np.ndarray:
    return np.asarray([int(v) for v in path.read_text(encoding="utf-8").split()], np.int64)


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


def load_pruning_tree(path: Path) -> Tuple[Any, np.ndarray]:
    """Idea 100's tree.npz (its save_tree): (tree, removable (G,) bool)."""
    with np.load(path) as z:
        tree = N100.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])
        return tree, np.asarray(z["removable"], bool)


DRAW_EXTRA_COLUMNS = ("psnr_db", "triangles", "level_counts")  # after idea 92's columns, as the tool writes them


def read_draw_psnr(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv of this idea: idea 92's columns plus psnr_db, triangles and level_counts (the tool's 9 columns,
    audit 1 S0-1). (header, rows); columns checked."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    want = (*G.DRAW_COLUMNS, *DRAW_EXTRA_COLUMNS)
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
        raise Incomplete("not pinned yet (configs/visible_part_lod.json): " + ", ".join(sorted(unpinned)))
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
    """The summed squared error of one view that gives exactly the PSNR floor (part_lod_core.image_budget, plan section 3)."""
    return Q.image_budget(float(CFG["psnr_min_db"]), int(CFG95["width"]), int(CFG95["height"]))


def _pinned_paths() -> List[str]:
    """Every file whose digest is part of the params (PARAMS common): this idea's pins, the source runs' state files and
    groups.csv files, idea 100's run state, and the tool. A resumed run cannot skip `source` onto changed files."""
    paths = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        paths += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json", *run["group_pins"]]
    for run in CFG["pruning_runs"].values():
        paths += [f"{run['root']}/state.json"]
    return paths


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs, check), idea 95's (prepare, costs) and idea 100's (tree, train),
    read: every pinned file checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        prun = CFG["pruning_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{prun['root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], state100: prun["state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95]
        missing += [f"idea 100: {s}" for s in ("tree", "train") if s not in st100]
        if missing:
            raise Incomplete(f"idea 96's, idea 95's or idea 100's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected_groups = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/visible_part_lod.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected_groups)}")
        pr_trees = st100["tree"]["outputs"]["trees"]
        pr_trained = st100["train"]["outputs"]["trained"]
        for m in order:
            if m not in pr_trees or m not in pr_trained:
                raise Incomplete(f"idea 100's {ctx.mode} run has no tree or network for {m}")
            for s in ctx.p["seeds"]:
                if str(s) not in pr_trained[m]:
                    raise Incomplete(f"idea 100's {ctx.mode} run has no network for {m} seed {s}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        # Idea 100's trained networks and taus, and its trees, as its run wrote them (paths relative to its root). Each file
        # is checked to exist now; their digests are recorded for the report (no pins: idea 100's run is read, not re-run).
        pruning: Dict[str, Any] = {"root": prun["root"], "trees": {}, "trained": {}, "digests": {}}
        for m in order:
            rel_tree = pr_trees[m]["file"]
            pruning["trees"][m] = rel_tree
            pruning["trained"][m] = {}
            files = [rel_tree]
            for s in ctx.p["seeds"]:
                rec = pr_trained[m][str(s)]
                pruning["trained"][m][str(s)] = {"onnx": rec["onnx"], "tau": float(rec["tau"]),
                                                 "train_seed": Q.train_seed_of(rec, s)}
                files.append(rec["onnx"])
            for rel in files:
                path = fc.REPO / prun["root"] / rel
                if not path.is_file():
                    raise Incomplete(f"idea 100's file {prun['root']}/{rel} is missing")
                pruning["digests"][f"{prun['root']}/{rel}"] = fc.sha256_file(path)
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each; idea 100's networks "
              f"and trees read for the pruning arms")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"], "pruning": pruning}
    return Stage("source", guarded(fn), "the pins and idea 96's, idea 95's and idea 100's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/124_occlusion_visible_part_lod/cpp/"
                             "build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/visible_part_lod.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = N100.build_tree(centroid, triangles)
            npz = ctx.stage_dir / m / "tree.npz"
            save_tree(npz, tree)
            trees[m] = {"file": _rel(ctx, npz), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)")


def _tool_labels(m: str, info: Dict[str, Any], rows: np.ndarray, tag: str, folder: Path, groups: int) -> Tuple[np.ndarray, np.ndarray]:
    """The tool's --mode labels on `rows` (pose row numbers). Returns (sse (V, G, 3) float64, cover (V, G) uint32); every file
    the tool writes is checked for its size and its row list."""
    rows_file = write_rows(folder / f"{tag}_view_rows.txt", rows)
    prefix = folder / f"labels_{tag}"
    # Exactly the tool's labels-mode flags (this idea's tool, Usage): no tree (the levels are per group), the floor as
    # --psnr-floor (accepted; the table does not use it, the budget below is the floor).
    fc.run([TOOL, *_tool_args_common(info), "--mode", "labels", "--max-group", str(int(CFG95["max_group"])),
            "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file), "--out", str(prefix),
            "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
            "--psnr-floor", _num(CFG["psnr_min_db"])], log=folder / f"labels_{tag}.log")
    sse_path, cover_path = Path(f"{prefix}_sse.bin"), Path(f"{prefix}_cover.bin")
    rows_out = Path(f"{prefix}_rows.txt")
    if not (sse_path.is_file() and cover_path.is_file() and rows_out.is_file()):
        raise fc.StepFailed(f"{m}: the labels mode ({tag}) wrote no {sse_path.name}, {cover_path.name} or {rows_out.name}")
    views = int(rows.size)
    if sse_path.stat().st_size != views * groups * N_SSE_LEVELS * 8:
        raise fc.StepFailed(f"{m}: {sse_path.name} is {sse_path.stat().st_size} bytes, expected {views} x {groups} x {N_SSE_LEVELS} float64")
    if cover_path.stat().st_size != views * groups * 4:
        raise fc.StepFailed(f"{m}: {cover_path.name} is {cover_path.stat().st_size} bytes, expected {views} x {groups} uint32")
    got = [int(x) for x in rows_out.read_text(encoding="utf-8").split()]
    if got != [int(v) for v in rows]:
        raise fc.StepFailed(f"{m}: {rows_out.name} does not list the {tag} rows in order")
    sse = np.fromfile(sse_path, np.float64).reshape(views, groups, N_SSE_LEVELS)
    cover = np.fromfile(cover_path, np.uint32).reshape(views, groups)
    return sse, cover


def labels_stage() -> Stage:
    """Per mesh: the tool's labels mode on the training poses (the SSE table of every group at levels 1, 2 and 3), the greedy
    group labels within the image budget (part_lod_core.labels_from_sse); the tool's labels mode on the cap views for the
    visibility of each group (holes, reported). Then the cost check: the draw time is estimated from idea 102's measured run
    and the flow stops in the draw stage if it is above the limit."""
    def fn(ctx: Context):
        bind(ctx)
        budget = _budget()
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            groups = int(ctx.out["trees"][m]["groups"])
            triangles = read_groups(fc.REPO / info["groups"])[1]
            data = MS.load_mesh(m)
            train_rows = np.asarray(data.train_rows, np.int64).reshape(-1)
            cap_rows = np.asarray(data.cap_rows, np.int64).reshape(-1)  # idea 89's held-out cap views, every shell
            if train_rows.size == 0:
                raise Incomplete(f"{m}: no training pose")
            if cap_rows.size == 0:
                raise Incomplete(f"{m}: no held-out cap view")
            shells = np.asarray(data.shell_id, np.int64)[cap_rows]
            directions = np.asarray(data.direction_id, np.int64)[cap_rows]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            sse_train, _ = _tool_labels(m, info, train_rows, "train", folder, groups)
            level_train = Q.labels_from_sse(sse_train, triangles, budget, kept=CFG["level_kept"])
            train_path = folder / "labels_train.bin"
            level_train.tofile(train_path)
            rows_path = write_rows(folder / "train_rows.txt", train_rows)
            sse_path = folder / "sse_train.bin"
            sse_train.astype(np.float64).tofile(sse_path)
            _, cover_cap = _tool_labels(m, info, cap_rows, "cap", folder, groups)
            visible = (cover_cap > 0).astype(np.uint8)
            visible_path = folder / "visible_cap.bin"
            visible.tofile(visible_path)
            labels[m] = {"dir": _rel(ctx, folder), "levels": _rel(ctx, train_path), "sse": _rel(ctx, sse_path),
                         "rows": _rel(ctx, rows_path), "cap_rows": [int(v) for v in cap_rows],
                         "cap_shell": [int(v) for v in shells], "direction_id": [int(v) for v in directions],
                         "visible": _rel(ctx, visible_path), "count": int(train_rows.size), "views": int(cap_rows.size),
                         "groups": groups, "triangles": int(triangles.sum()), "budget": budget,
                         "groups_visible_mean": float((cover_cap > 0).sum(axis=1).mean()),
                         "visible_share": float(visible.mean()), "level_shares": Q.level_shares(level_train)}
            print(f"  {m}: {train_rows.size} training poses, {cap_rows.size} cap views, {groups} groups, budget {budget:.4g}; "
                  f"label shares {[round(x, 3) for x in labels[m]['level_shares']]}")
        views_now = sum(labels[m]["views"] for m in ctx.out["order"])
        views_ref = sum(len(ctx.out["meshes"][m]["cap_far_rows"]) for m in ctx.out["order"])
        arms_now = len(Q.arm_names(ctx.p["seeds"])) + len(FULL_ARMS)
        hours = Q.estimate_hours(views_now, arms_now, views_ref, int(CFG["idea102_arms"]), float(CFG["idea102_draw_hours"]))
        estimate = {"hours": hours, "views": views_now, "arms": arms_now, "views_ref": views_ref,
                    "arms_ref": int(CFG["idea102_arms"]), "hours_ref": float(CFG["idea102_draw_hours"]),
                    "limit_hours": float(CFG["hours_limit"])}
        ctx.metrics["estimated_draw_hours"] = round(hours, 3)
        print(f"  estimated draw time {hours:.2f} h ({views_now} cap views x {arms_now} arms; idea 102: {views_ref} views x "
              f"{int(CFG['idea102_arms'])} arms in {float(CFG['idea102_draw_hours'])} h); limit {CFG['hours_limit']} h")
        if hours > float(CFG["hours_limit"]):  # audit 1 S1-2: stop before training, not after it (the draw stage checks again)
            raise Incomplete(f"BLOCKED: estimated draw time {hours:.1f} h is above the {float(CFG['hours_limit']):g} h limit "
                             f"({views_now} cap views x {arms_now} arms; idea 102 measured {float(CFG['idea102_draw_hours']):g} h "
                             f"for {views_ref} views x {int(CFG['idea102_arms'])} arms)")
        return {"labels": labels, "estimate": estimate}
    return Stage("labels", guarded(fn), "per mesh: the SSE table of the tool's labels mode on the training poses, the greedy "
                                        "group labels within the 40 dB budget, the visibility on the cap views; the cost check")


def train_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]),
               "val_fraction": float(CFG["val_fraction"]), "threads": int(CFG["threads"])}
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            groups = int(lab["groups"])
            rows = read_int_list(ctx.root / lab["rows"])
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = N100.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            labels = np.fromfile(ctx.root / lab["levels"], np.uint8).reshape(rows.size, groups)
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
    """Per mesh: the per-group distance rule fitted on the training views (never level 3) and its levels on the cap views; the
    constant map; per seed the network's logits per cap view (timed, reported) and the arg-max levels; idea 100's pruning
    arms (its kept groups at level 0, and kept groups under the distance rule). Every arm is written as (views, groups)
    uint8, the tool's per-arm level file."""
    def fn(ctx: Context):
        bind(ctx)
        budget = _budget()
        seeds = [int(s) for s in ctx.p["seeds"]]
        pr = ctx.out["pruning"]
        levels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            groups = int(lab["groups"])
            tree = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            triangles = read_groups(fc.REPO / info["groups"])[1]
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            train_rows = read_int_list(ctx.root / lab["rows"])
            cap = np.asarray(lab["cap_rows"], np.int64)
            sse = np.fromfile(ctx.root / lab["sse"], np.float64).reshape(train_rows.size, groups, 3)
            labels_train = np.fromfile(ctx.root / lab["levels"], np.uint8).reshape(train_rows.size, groups)
            thr = Q.fit_distance_rule(Q.group_distances(poses[train_rows], tree), sse, triangles, budget,
                                      kept=CFG["level_kept"], grid=int(CFG["distance_grid"]))
            distance = Q.distance_levels(Q.group_distances(poses[cap], tree), (thr["t1"], thr["t2"]))
            arms: Dict[str, np.ndarray] = {"distance": distance, "constant": Q.constant_levels(labels_train, cap.size)}
            feats = N100.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            p_tree, removable = load_pruning_tree(fc.REPO / pr["root"] / pr["trees"][m])
            if p_tree.left.shape[0] < 1 or removable.shape != (groups,) or int(np.count_nonzero(p_tree.left < 0)) != groups:
                raise fc.StepFailed(f"{m}: idea 100's tree has {int(np.count_nonzero(p_tree.left < 0))} leaves and "
                                    f"{removable.size} removable flags, expected {groups} groups")
            zeros = np.zeros((cap.size, groups), np.uint8)
            per_seed: Dict[str, Any] = {}
            for seed in seeds:
                onnx = ctx.root / ctx.out["trained"][m][str(seed)]["onnx"]
                Q.predict_levels(onnx, feats[:1])  # builds the session, untimed
                logit_rows, times = [], []
                for i in range(cap.size):
                    t0 = time.perf_counter()
                    lg = Q.predict_levels(onnx, feats[i:i + 1])
                    times.append(time.perf_counter() - t0)
                    logit_rows.append(lg[0])
                learned = Q.learned_levels(np.stack(logit_rows))
                arms[f"learned_seed{seed}"] = learned
                per_seed[str(seed)] = {"inference_us_median": float(np.median(times)) * 1e6,
                                       "inference_us_mean": float(np.mean(times)) * 1e6,
                                       "tie_share_vs_distance": float((learned == distance).mean())}
                if f"pruned_seed{seed}" in Q.arm_names(seeds):  # not drawn after the owner's second cut (2026-11-14)
                    prec = pr["trained"][m][str(seed)]
                    keep = TN.predict_keep(fc.REPO / pr["root"] / prec["onnx"], feats)
                    kept, tested = N100.walk_batch(keep, float(prec["tau"]), p_tree)
                    drawn = Q.drawn_groups(kept, removable)
                    arms[f"pruned_seed{seed}"] = Q.pruned_levels(drawn, zeros)
                    arms[f"pruned_distance_seed{seed}"] = Q.pruned_levels(drawn, distance)
                    per_seed[str(seed)].update({"pruned_kept_groups_mean": float(drawn.sum(axis=1).mean()),
                                                "pruned_nodes_tested_mean": float(tested.mean())})
            arm_paths: Dict[str, str] = {}
            for name, lv in arms.items():
                path = ctx.stage_dir / m / f"arm_{name}.bin"
                path.parent.mkdir(parents=True, exist_ok=True)
                np.ascontiguousarray(lv, np.uint8).tofile(path)
                arm_paths[name] = _rel(ctx, path)
            levels[m] = {"arms": arm_paths, "views": int(cap.size), "groups": groups,
                         "thresholds": {"t1": float(thr["t1"]), "t2": float(thr["t2"]),
                                        "removed_triangles": float(thr["removed_triangles"]),
                                        "feasible_pairs": int(thr["feasible_pairs"])},
                         "seeds": per_seed,
                         "level_shares": {name: Q.level_shares(lv) for name, lv in arms.items()}}
            print(f"  {m}: distance rule t1 {thr['t1']:.6g}, t2 {thr['t2']:.6g} ({thr['feasible_pairs']} feasible pairs); "
                  f"{len(arms)} arm files written")
        return {"levels": levels}
    return Stage("levels", guarded(fn), "per mesh: the distance rule, the constant map, the network's timed logits and levels "
                                         "per seed, idea 100's pruning arms; one level file per arm")


def _guard(ctx: Context) -> None:
    """The network-must-decide guard (plan section 2), before the draw: the learned levels of every mesh and seed must decide
    something. Any reason ends the run BLOCKED, before a single timed draw."""
    seeds = [int(s) for s in ctx.p["seeds"]]
    for m in ctx.out["order"]:
        lev = ctx.out["levels"][m]
        groups = int(lev["groups"])
        distance = np.fromfile(ctx.root / lev["arms"]["distance"], np.uint8).reshape(lev["views"], groups)
        if Q.full_mesh_arm(distance):  # audit 1 S1-4: caught before the draw, not after it
            raise Incomplete(f"BLOCKED: the distance rule on {m} is the full mesh on every view (no level is chosen)")
        for s in seeds:
            learned = np.fromfile(ctx.root / lev["arms"][f"learned_seed{s}"], np.uint8).reshape(lev["views"], groups)
            problems = Q.network_problems(learned, distance)
            if problems:
                raise Incomplete(f"BLOCKED: degenerate network on {m}, seed {s} (the network decides nothing): "
                                 + "; ".join(problems))


def draw_stage() -> Stage:
    """Idea 92's draw on the RTX 3080 (this idea's tool with every level arm): the network guard and the cost check first;
    per mesh, the header and the rows checked. Arms: distance, learned_seed<S>,
    constant (level files, (views, groups) uint8); full and full_b are the tool's fixed arms."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        names = Q.arm_names(seeds)
        bind(ctx)
        _guard(ctx)
        est = ctx.out["estimate"]
        if float(est["hours"]) > float(est["limit_hours"]):
            raise Incomplete(f"BLOCKED: estimated draw time {est['hours']:.1f} h is above the {est['limit_hours']:g} h limit "
                             f"({est['views']} cap views x {est['arms']} arms; idea 102 measured {est['hours_ref']:g} h for "
                             f"{est['views_ref']} views x {est['arms_ref']} arms)")
        drawn: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            cap = lab["cap_rows"]
            rows_file = write_rows(folder / "view_rows.txt", cap)
            prefix = folder / "run"
            arms: List[str] = []
            for name in names:
                arms += ["--arm", f"{name}=levels:{ctx.root / ctx.out['levels'][m]['arms'][name]}"]
            # Exactly the tool's draw-mode flags (this idea's tool, Usage). Idea 92's tool_arguments is not used: it passes
            # --target, --shell-distances, --directions and --margin, which this tool rejects.
            args = [TOOL, *_tool_args_common(info), "--mode", "draw", "--max-group", str(int(CFG95["max_group"])),
                    "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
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
            G.check_rows(rows, cap, [*FULL_ARMS, *names])
            drawn[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header), "views": len(cap)}
            print(f"  {m}: drawn on the discrete GPU, {len(cap)} views, PSNR per view written")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "the network guard and the cost check, then per mesh the tool with --draws 512 on the RTX "
                                      "3080 (every level arm, PSNR per view); header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        names = Q.arm_names(seeds)
        learned = [f"learned_seed{s}" for s in seeds]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = [*FULL_ARMS, *names]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, drawn, lab, lev = ctx.out["meshes"][mesh], ctx.out["drawn"][mesh], ctx.out["labels"][mesh], ctx.out["levels"][mesh]
            _, rows = read_draw_psnr(ctx.root / drawn["draw"])
            views, directions = lab["cap_rows"], np.asarray(lab["direction_id"], np.int64)
            groups = int(lev["groups"])
            psnr = {a: [float(r["psnr_db"]) for r in rows if r["arm"] == a] for a in names}
            floored: Dict[str, int] = {}
            current = rows
            for a in names:  # each arm's views below 40 dB take the full mesh's time for that arm
                current, floored[a] = Q.psnr_floor_rows(current, [a], "full", float(CFG["psnr_min_db"]))
            sums[mesh] = {a: P.direction_sums(G.series(current, a, views), directions, ids) for a in arms}
            # Guard (plan section 3): an arm that is the full mesh on every view makes no level choice: BLOCKED, never a PASS.
            full_arms = []
            for a in ["distance", *learned]:
                lv = np.fromfile(ctx.root / lev["arms"][a], np.uint8).reshape(len(views), groups)
                if Q.full_mesh_arm(lv):
                    full_arms.append(a)
            if full_arms:
                problems.append(f"{mesh}: {', '.join(full_arms)} is the full mesh on every view (no level is chosen)")
            visible = np.fromfile(ctx.root / lab["visible"], np.uint8).reshape(len(views), groups).astype(bool)
            holes: Dict[str, Any] = {}
            for a in names:
                lv = np.fromfile(ctx.root / lev["arms"][a], np.uint8).reshape(len(views), groups)
                holes[a] = Q.hole_shares(visible, lv)
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "psnr_db_mean": {a: float(np.mean(psnr[a])) for a in names},
                              "psnr_db_min": {a: float(np.min(psnr[a])) for a in names},
                              "floored": floored, "floored_share": {a: floored[a] / len(views) for a in names},
                              "holes": holes, "full_mesh_arms": full_arms, "views": len(views),
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["distance"].sum())
                                                      for a in learned)}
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
            gate = pooled(sums, learned, sums, "distance", meshes)
            reported: Dict[str, Any] = {a: pooled(sums, [a], sums, "full", meshes) for a in names}
            # The unearned mark (audit 1 S1-3; the constant map after the owner's second cut): the learned arms (worst seed
            # per mesh, as the gate pools them) over the constant map; at least 1 means it is at least as fast as the network.
            learned_over_constant = pooled(sums, learned, sums, "constant", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "reported": reported,
                           "learned_over_constant": learned_over_constant}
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
                                       "its joint CI; holes and the reported arms")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        learned = [f"learned_seed{s}" for s in seeds]
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_distance": u["gate"]["median"],
                         "ci_upper_vs_distance": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = {unit: ([f"worst-seed learned / constant map {u['learned_over_constant']['median']:.4f}"]
                           if Q.unearned_worst_seed(u["learned_over_constant"]["median"]) else [])
                    for unit, u in units.items()}
        flagged = [f"{unit}: {', '.join(v)}" for unit, v in unearned.items() if v]
        mark = ""
        if result.verdict == "PASS" and flagged:
            mark = "; PASS marked unearned, the constant map is at least as fast as the network (" + \
                   "; ".join(flagged) + ")"
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}){mark}.", "",
                 "| tier | meshes | learned / distance (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | "
                 "gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['draws']} draws per timer query, order seed "
                  f"{CFG['order_seed']}; views below {CFG['psnr_min_db']} dB PSNR count at the full mesh's time for that arm.",
                  "", "## Per tier, reported with the gate", ""]
        arm_cols = list(next(iter(units.values()), {"reported": {}})["reported"])
        lines += ["| tier | " + " | ".join(f"{a} / full" for a in arm_cols) + " | distance A/A |",
                  "|---|" + "---:|" * (len(arm_cols) + 1)]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | " + " | ".join(_f(r[a]["median"]) for a in arm_cols) + f" | {_f(u['control']['median'])} |")
        lines += ["", "## Learned (worst seed) over the constant map (reported; a PASS is unearned when this is at least 1)", "",
                  "| tier | learned / constant | CI upper |", "|---|---:|---:|"]
        for unit, u in units.items():
            lc = u["learned_over_constant"]
            lines.append(f"| {unit} | {_f(lc['median'])} | {_f(lc['ci_upper'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | cap views | PSNR mean, distance (dB) | PSNR mean, learned (dB) | PSNR min, learned (dB) "
                  "| views floored, learned (share) | holes, learned (pooled / worst view) | worst-seed ratio | full-mesh arms |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for m, s in per_mesh.items():
            learned_floor = sum(s["floored"][a] for a in learned) / (len(learned) * s["views"])
            h = s["holes"][learned[0]]
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['views']} | {s['psnr_db_mean']['distance']:.2f} | "
                         f"{np.mean([s['psnr_db_mean'][a] for a in learned]):.2f} | "
                         f"{min(s['psnr_db_min'][a] for a in learned):.2f} | {100.0 * learned_floor:.1f} % | "
                         f"{h['pooled']:.4f} / {h['worst_view']:.4f} | {_f(s['worst_seed_ratio'])} | "
                         f"{', '.join(s['full_mesh_arms']) or 'none'} |")
        lines += ["", "## Level shares (reported, never gated)", "",
                  "Training labels are shares over the training poses; the arms are shares over the cap views.", "",
                  "| mesh | arm | level 0 | level 1 | level 2 | level 3 |", "|---|---|---:|---:|---:|---:|"]
        for m in ctx.out["order"]:
            shares = [("training labels", ctx.out["labels"][m]["level_shares"])]
            shares += [(name, sh) for name, sh in ctx.out["levels"][m]["level_shares"].items()]
            for name, sh in shares:
                lines.append(f"| {m} | {name} | {sh[0]:.3f} | {sh[1]:.3f} | {sh[2]:.3f} | {sh[3]:.3f} |")
        est = ctx.out["estimate"]
        lines += ["", "## What this does not say", "",
                  "- The draw is timed hot: one view 512 times back to back, every mesh uploaded once; the level meshes are built "
                  "before the timing, so the level choice itself is not timed in the gate (the network's inference is reported "
                  "in the levels stage).",
                  "- One draw per frame per mesh. The GPU rows are one laptop's (RTX 3080 Laptop).",
                  "- PSNR and holes are measured against the full-detail render of the same view; holes are never gated.",
                  f"- Estimated draw time {est['hours']:.2f} h against a {est['limit_hours']:g} h limit (scaled from idea 102).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + mark
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of the pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG,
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

STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), levels_stage(), draw_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
