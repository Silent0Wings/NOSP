"""
Idea 104 - a learned draw order for early depth rejection. Per size tier, on idea 96's 9 merged meshes, the GPU draw of the
groups in the network's node order against the same groups in front-to-back order of the node boxes' nearest points (N =
512 draws per GL_TIME_ELAPSED query on the RTX 3080, a fixed-cost fragment shader, idea 89's held-out far cap views).
Plan: .ignore/implementation/plan_occlusion_draw_order.md (sections 2, 3).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV reader,
header and row checks, series), idea 93's pooled_core (P, through F93), idea 56's draws (K), idea 73's CI constants (BAR),
idea 92's write_rows (F92), idea 95's mesh source (MS, bound to idea 95's output root of this mode) and size_core (Z), and
idea 95's configs/size_tiers.json (the draw geometry, as idea 96 drew with it). Idea 100's node_core is loaded by path for
its tree, its camera features and its walk-free helpers; its train_nodes.py (binary visibility, BCE) is not reused here.

    source      the pins (idea 96's and idea 95's code and configs, their state.json, the groups.csv files) and the recorded
                outputs of idea 96 (inputs, check) and idea 95 (prepare, costs), read, not re-run
    tool        the draw tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)
    labels      per mesh: the group pixel counts of the training poses (the tool's --mode labels), summed per tree node here
    train       per mesh and seed: the MSE node-score network on log1p(pixels) (train_mse.py), exported to ONNX
    orders      per mesh: the front-to-back order of each held-out far cap view and each seed's learned order; the
                network-must-decide guard ends the run BLOCKED (INCOMPLETE) when a learned order is degenerate
    draw        per mesh: the tool's --mode draw (arms front_to_back, front_to_back_b, learned_seedS), header and rows checked
    score       per tier: the pooled A/A control (front_to_back_b / front_to_back) and the pooled worst-seed median of the
                learned orders / front_to_back, with the joint CI; overdraw (its own file) reported

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import shutil
import sys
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

import order_core as Q  # noqa: E402  (this idea's gate, arms and order rules)
import train_mse as TM  # noqa: E402  (this idea's node-score trainer)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "draw_order.json").read_text(encoding="utf-8"))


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
MS = F95.MS  # idea 95's mesh source (bound to this mode's output root by bind())
N100 = _load("idea100_node_core", CFG["node_core"])  # idea 100's tree, camera features and constants of its gate

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def mesh_flags(info: Dict[str, Any]) -> List[str]:
    """The tool's mesh flag: --mesh PATH, the only mesh flag nosp_x104_draw_order accepts. Idea 96's mesh_args must be that
    pair; any other shape stops the run here rather than passing a flag the tool would refuse."""
    args = [str(a) for a in info["mesh_args"]]
    if len(args) != 2 or args[0] != "--mesh":
        raise fc.StepFailed(f"idea 96's mesh_args {args} is not [--mesh, PATH], the only mesh flag the tool accepts")
    return args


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


def read_rows(path: Path) -> np.ndarray:
    """The row numbers of a rows file written by write_rows (one per line)."""
    return np.asarray([int(v) for v in path.read_text(encoding="utf-8").split()], np.int64)


def read_overdraw(path: Path) -> Dict[Tuple[int, str], float]:
    """PREFIX_overdraw.csv (view,arm,overdraw), written by the tool apart from the draw CSV: the overdraw of each (view, arm),
    nan where nothing is covered. A wrong layout or a repeated row is a StepFailed."""
    with open(path, newline="", encoding="utf-8") as f:
        lines = [line for line in f if not line.startswith("#")]
    reader = csv.DictReader(lines)
    if tuple(reader.fieldnames or ()) != ("view", "arm", "overdraw"):
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not ['view', 'arm', 'overdraw']")
    out: Dict[Tuple[int, str], float] = {}
    for r in reader:
        key = (int(r["view"]), r["arm"])
        if key in out:
            raise fc.StepFailed(f"{path}: repeated row for view {key[0]} arm {key[1]}")
        out[key] = float(r["overdraw"])
    return out


def read_clear(path: Path) -> Dict[int, Tuple[float, float]]:
    """PREFIX_clear.csv (view,median_ns,min_ns): the clear-only query of each view, ns per clear. Reported only."""
    with open(path, newline="", encoding="utf-8") as f:
        lines = [line for line in f if not line.startswith("#")]
    reader = csv.DictReader(lines)
    if tuple(reader.fieldnames or ()) != ("view", "median_ns", "min_ns"):
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not ['view', 'median_ns', 'min_ns']")
    out: Dict[int, Tuple[float, float]] = {}
    for r in reader:
        if int(r["view"]) in out:
            raise fc.StepFailed(f"{path}: repeated row for view {r['view']}")
        out[int(r["view"])] = (float(r["median_ns"]), float(r["min_ns"]))
    return out


def _mean_finite(values: List[float]) -> float:
    """The mean of the finite values (nan when there are none): a view with nothing covered has no overdraw figure."""
    finite = [v for v in values if np.isfinite(v)]
    return float(np.mean(finite)) if finite else float("nan")


def predict_scores(onnx_path: Any, features: Any) -> np.ndarray:
    """(V, N) float32 node scores from the exported network (output "score", as train_mse exports it), CPU provider, one
    thread."""
    import onnxruntime as ort  # imported here so the pure modules load without it

    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(onnx_path), options, providers=["CPUExecutionProvider"])
    x = np.asarray(features, np.float32)
    out = session.run(["score"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1)


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/draw_order.json): " + ", ".join(sorted(unpinned)))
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
            raise fc.StepFailed("configs/draw_order.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "poses": str(e["poses"]), "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "hole_shares": st96["check"]["outputs"]["hole_shares"], "recorded": st95["costs"]["outputs"]["recorded"],
                "net96_root": source96_root(ctx).relative_to(fc.REPO).as_posix()}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/104_occlusion_draw_order/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/draw_order.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "the draw tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = N100.build_tree(centroid, triangles)
            path = ctx.stage_dir / m / "tree.npz"
            save_tree(path, tree)
            trees[m] = {"file": _rel(ctx, path), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)")


def labels_stage() -> Stage:
    """The tool's --mode labels on the training poses (idea 79's training split, data.train_rows). The tool writes the
    pixels of each group per pose (PREFIX_group_pixels.bin, float32 rows x G) and sums them per leaf only, through
    --node-of-group (one node per group). Each inner node needs the pixels of its whole subtree, so the flow sums them here
    (order_core.subtree_pixel_sums) into PREFIX_node_pixels.f32, float32 rows x N. Each rows file is checked."""
    def fn(ctx: Context):
        bind(ctx)
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            nodes = int(ctx.out["trees"][m]["nodes"])
            groups = int(ctx.out["trees"][m]["groups"])
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows = np.asarray(MS.load_mesh(m).train_rows, np.int64).reshape(-1)
            if rows.size < 2:
                raise Incomplete(f"{m}: {rows.size} training poses; the network needs at least 2")
            tree = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            node_map = folder / "node_of_group.i32"
            Q.leaf_node_of_group(tree, groups).astype("<i4").tofile(node_map)
            rows_file = F92.write_rows(folder / "train_rows.txt", rows)
            prefix = folder / "labels_train"
            fc.run([TOOL, *mesh_flags(info), "--mode", "labels", "--poses", str(info["poses"]),
                    "--view-rows", str(rows_file), "--out", str(prefix), "--width", str(int(CFG95["width"])),
                    "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--max-group", str(int(CFG95["max_group"])), "--node-of-group", str(node_map),
                    "--nodes", str(nodes)], log=folder / "labels_train.log")
            group_path, rows_out = Path(f"{prefix}_group_pixels.bin"), Path(f"{prefix}_rows.txt")
            if not (group_path.is_file() and rows_out.is_file()):
                raise fc.StepFailed(f"{m}: the labels mode wrote no {group_path.name} or no {rows_out.name}")
            if group_path.stat().st_size != rows.size * groups * 4:
                raise fc.StepFailed(f"{m}: {group_path.name} is {group_path.stat().st_size} bytes, expected "
                                    f"{rows.size} x {groups} float32 (the tool's group count must be {groups})")
            if [int(v) for v in rows_out.read_text(encoding="utf-8").split()] != [int(v) for v in rows]:
                raise fc.StepFailed(f"{m}: {rows_out.name} does not list the training rows in order")
            group_pixels = np.fromfile(group_path, np.float32).reshape(rows.size, groups)
            pix_path = Path(f"{prefix}_node_pixels.f32")
            Q.subtree_pixel_sums(group_pixels, tree).astype("<f4").tofile(pix_path)
            labels[m] = {"dir": _rel(ctx, folder), "pixels_train": _rel(ctx, pix_path), "rows_train": _rel(ctx, rows_file),
                         "count_train": int(rows.size)}
            print(f"  {m}: node pixels on {rows.size} training poses")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the node pixel counts of the training poses")


def train_stage() -> Stage:
    """Per mesh and seed: the MSE node-score network on log1p(pixels) (plan section 3), trained by train_mse.py and exported
    to ONNX (input "camera", output "score"). Each seed trains its own network on the same features and targets."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        cfg = {**CFG, "max_steps": int(ctx.p["max_steps"])}
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            rows = read_rows(ctx.root / lab["rows_train"])
            poses = read_poses(Path(info["poses"]))
            feats = N100.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            nodes = int(ctx.out["trees"][m]["nodes"])
            pixels = np.fromfile(ctx.root / lab["pixels_train"], np.float32).reshape(rows.size, nodes)
            targets = Q.regression_targets(pixels)
            trained[m] = {}
            folder = ctx.stage_dir / m
            for seed in seeds:
                rec = TM.train_score_net(feats, targets, seed=seed, cfg=cfg, out_dir=folder)
                trained[m][str(seed)] = {"onnx": _rel(ctx, Path(rec["onnx"])), "steps_run": rec["steps_run"],
                                         "best_step": rec["best_step"], "val_loss": rec["val_loss"],
                                         "final_loss": rec["final_loss"], "fit_rows": rec["fit_rows"],
                                         "held_rows": rec["held_rows"]}
                print(f"  {m} seed {seed}: {rec['steps_run']} steps, best held-out loss {rec['val_loss']:.4f} at step "
                      f"{rec['best_step']}")
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: the MSE node-score network on log1p(pixels), exported to ONNX")


def orders_stage() -> Stage:
    """Per mesh, per held-out far cap view: the front-to-back order (one file, shared by the arms front_to_back and
    front_to_back_b) and each seed's learned order (the network's scores, order_groups). (views, G) int32 files."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        orders: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            groups = int(ctx.out["trees"][m]["groups"])
            cap = np.asarray(info["cap_far_rows"], np.int64)
            poses = read_poses(Path(info["poses"]))
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            front = np.stack([Q.check_order(Q.front_to_back(tree, poses[int(v)]), groups) for v in cap]).astype(np.int32)
            front_path = folder / "front_to_back.i32"
            front.tofile(front_path)
            rec: Dict[str, Any] = {"front_to_back": _rel(ctx, front_path), "views": int(cap.size), "learned": {},
                                   "rank_distance": {}}
            # The reported constant arm (re-audit item 3): the leaf order for every view, what a constant output gives.
            constant_path = folder / "constant.i32"
            Q.constant_order(tree, cap.size).astype(np.int32).tofile(constant_path)
            rec["constant"] = _rel(ctx, constant_path)
            feats = N100.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            for seed in seeds:
                onnx = ctx.root / ctx.out["trained"][m][str(seed)]["onnx"]
                scores = predict_scores(onnx, feats)
                learned = np.stack([Q.check_order(Q.order_groups(scores[i], tree), groups)
                                    for i in range(cap.size)]).astype(np.int32)
                # The network must decide something (owner round 51 item 3): a degenerate order is never drawn or passed.
                problems = Q.degenerate_problems(learned, front)
                if problems:
                    raise Incomplete(f"BLOCKED: degenerate learned order on {m}, seed {seed}: " + "; ".join(problems)
                                     + " (the network decides nothing on this mesh and seed; no verdict)")
                path = folder / f"learned_seed{seed}.i32"
                learned.tofile(path)
                rec["learned"][str(seed)] = _rel(ctx, path)
                rec["rank_distance"][str(seed)] = Q.mean_rank_distance(learned, front)  # reported only
            orders[m] = rec
            print(f"  {m}: front-to-back and {len(seeds)} learned orders on {cap.size} held-out far cap views")
        return {"orders": orders}
    return Stage("orders", guarded(fn), "per held-out far cap view: the front-to-back order and each seed's learned order")


def draw_stage() -> Stage:
    """The tool's --mode draw on the RTX 3080, per mesh, cheapest first: arms front_to_back and front_to_back_b (the same
    order file, two uploads) and learned_seed<S>, each given as --order NAME=PATH. Header and rows checked."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = [Q.FRONT, Q.FRONT_B, *[Q.learned_arm(s) for s in seeds], Q.CONSTANT]
        drawn: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["orders"][m]
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            views = [int(v) for v in info["cap_far_rows"]]
            rows_file = F92.write_rows(folder / "view_rows.txt", views)
            prefix = folder / "run"
            paths = {Q.FRONT: rec["front_to_back"], Q.FRONT_B: rec["front_to_back"],
                     **{Q.learned_arm(s): rec["learned"][str(s)] for s in seeds}, Q.CONSTANT: rec["constant"]}
            order_tokens: List[str] = []
            for arm in arms:
                order_tokens += ["--order", f"{arm}={ctx.root / paths[arm]}"]
            # Every flag the tool requires in draw mode, and no other (the tool refuses unknown flags). The camera and the
            # draw geometry come from the poses file and the view rows, not from idea 92's tool arguments.
            args = [TOOL, *mesh_flags(info), "--mode", "draw", "--poses", str(info["poses"]),
                    "--view-rows", str(rows_file), "--out", str(prefix), "--width", str(int(CFG95["width"])),
                    "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]), "--warmup", str(int(CFG["warmup"])),
                    "--repeats", str(int(ctx.p["repeats"])), "--draws", str(int(CFG["draws"])),
                    "--order-seed", str(int(CFG["order_seed"])), "--max-group", str(int(CFG95["max_group"])),
                    "--shader-steps", str(int(CFG["shader_steps"])), *order_tokens]
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            draw_path = Path(f"{prefix}_draw.csv")
            overdraw_path = Path(f"{prefix}_overdraw.csv")
            if not (draw_path.is_file() and overdraw_path.is_file()):
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} or no {overdraw_path.name} (exit "
                                    f"{proc.returncode})")
            header, rows = G.read_draw_csv(draw_path)
            overdraw = read_overdraw(overdraw_path)
            if set(overdraw) != {(v, a) for v in views for a in arms}:
                raise fc.StepFailed(f"{m}: {overdraw_path.name} does not hold one row per (view, arm)")
            clear_path = Path(f"{prefix}_clear.csv")
            if not clear_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {clear_path.name}")
            clear_views = read_clear(clear_path)
            if sorted(clear_views) != sorted(views):
                raise fc.StepFailed(f"{m}: {clear_path.name} does not hold one row per view")
            renderer = G.renderer_problem(header, CFG["renderer_required"])
            if renderer:
                raise Incomplete(f"{m}: {renderer}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
            G.check_rows(rows, views, arms)
            drawn[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "overdraw": _rel(ctx, overdraw_path),
                        "clear": _rel(ctx, clear_path), "header": dict(header)}
            print(f"  {m}: {len(views)} views drawn in {len(arms)} arms")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the draw in the three arms' orders, header and rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        expected_meshes = len(Z.group_names())  # idea 96's 9 merged meshes (the gate's tiers are checked below)
        if ctx.mode == "full" and len(order) < expected_meshes:
            raise Incomplete(f"{len(order)} meshes drawn, fewer than the {expected_meshes} merged meshes of the gate; INCOMPLETE")
        arms = [Q.FRONT, Q.FRONT_B, *[Q.learned_arm(s) for s in seeds], Q.CONSTANT]
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            _, rows = G.read_draw_csv(ctx.root / ctx.out["drawn"][mesh]["draw"])
            over = read_overdraw(ctx.root / ctx.out["drawn"][mesh]["overdraw"])
            clear = read_clear(ctx.root / ctx.out["drawn"][mesh]["clear"])
            sums[mesh] = {arm: P.direction_sums(G.series(rows, arm, views), directions, ids) for arm in arms}
            ns_mean = {arm: float(G.series(rows, arm, views).mean()) for arm in arms}
            clear_ns = float(np.median([clear[v][0] for v in views]))  # ns per clear, reported only
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"], "ns_mean": ns_mean,
                              "overdraw_mean": {arm: _mean_finite([over[(v, arm)] for v in views]) for arm in arms},
                              "clear_ns_per_clear": clear_ns,
                              # the clears' share of one front-to-back draw set: N clears against N draws (reported)
                              "clear_share_of_front": float(clear_ns * int(CFG["draws"]) / ns_mean[Q.FRONT]),
                              "rank_distance": {str(s): float(v) for s, v in ctx.out["orders"][mesh]["rank_distance"].items()}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m][Q.FRONT_B] for m in meshes}, {m: sums[m][Q.FRONT] for m in meshes},
                                       draws, level, limit, half)
            gate = P.pooled_median_ci({m: [sums[m][Q.learned_arm(s)] for s in seeds] for m in meshes},
                                      {m: sums[m][Q.FRONT] for m in meshes}, draws, level)
            # The constant arm (reported, never gated): its pooled ratio to front-to-back, read against the learned gate.
            constant = P.pooled_median_ci({m: [sums[m][Q.CONSTANT]] for m in meshes},
                                          {m: sums[m][Q.FRONT] for m in meshes}, draws, level)
            unearned = bool(float(constant["median"]) <= float(gate["median"]))
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "constant": constant, "unearned": unearned}
            ctx.metrics[f"median_ratio_vs_front_to_back_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_front_to_back_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / front-to-back {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), constant / front-to-back {_f(constant['median'])}, pooled A/A "
                  f"{_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(ctx.out["drawn"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "hole_shares": ctx.out["hole_shares"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control (front_to_back_b / front_to_back), the pooled "
                                       "worst-seed median of the learned orders and its joint CI; the constant arm, the "
                                       "clear-only query, rank distances and overdraw reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, shares = scores["units"], scores["per_mesh"], scores["hole_shares"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_front_to_back": u["gate"]["median"],
                         "ci_upper_vs_front_to_back": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        # Main-session rule: a PASS is UNEARNED where the constant arm is at least as fast as the learned arm in some tier.
        unearned = [unit for unit, u in units.items() if u.get("unearned")]
        mark = ""
        if result.verdict == "PASS" and unearned:
            mark = (" UNEARNED PASS: the constant arm is at least as fast as the learned arm in "
                    + ", ".join(unearned) + ".")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).{mark}", "",
                 "| tier | meshes | learned / front-to-back (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | constant / front-to-back (reported) | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(u['constant']['median'])} | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['draws']} draws per timer query, "
                  f"order seed {CFG['order_seed']}.", "", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | overdraw (front_to_back / learned, per seed) | ns per draw, front_to_back | "
                  "ns per clear (clear-only query) | clears' share of a front-to-back draw set | mean rank distance, learned "
                  "(per seed) | idea 89's worst hole share |", "|---|---|---:|---|---:|---:|---:|---|---:|"]
        for m, s in per_mesh.items():
            over = s["overdraw_mean"]
            learned = ", ".join(f"{_f(over[a])}" for a in over if a.startswith("learned_seed"))
            ranks = ", ".join(f"{v:.2f}" for _, v in sorted(s["rank_distance"].items()))
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(over[Q.FRONT])} / {learned} | "
                         f"{s['ns_mean'][Q.FRONT]:.1f} | {s['clear_ns_per_clear']:.2f} | "
                         f"{100.0 * s['clear_share_of_front']:.1f} % | {ranks} | {_f(shares.get(m))} |")
        lines += ["", "## What this does not say", "",
                  "- Front-to-back is a heuristic order, not the best order; the gate compares the learned order with it.",
                  "- The labels are the pixels of the full mesh; a learned order that never sees the pixels of its own view is "
                  "tested only on held-out far cap views.",
                  f"- {CFG['draws']} draws per timer query, the depth buffer cleared before each draw (in every arm); the shader "
                  "is a fixed-cost loop, and a real frame's fragment cost differs.",
                  "- The constant arm (one order for every view, the network's output replaced by a constant) and the "
                  "clear-only query are reported, never gated.",
                  "- Holes are reported as raw data, not a caveat (owner round 45).",
                  f"- Quick runs use idea 96's quick pair, {len(CFG['quick_seeds'])} seed and {CFG['quick_repeats']} timed "
                  "rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("." + mark if mark else "")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["group_pins"])]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 draws.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=[int(s) for s in CFG["seeds"]], repeats=int(CFG["repeats"]), max_steps=int(CFG["max_steps"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=[int(s) for s in CFG["quick_seeds"]], repeats=int(CFG["quick_repeats"]),
               max_steps=int(CFG["quick_max_steps"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), orders_stage(), draw_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
