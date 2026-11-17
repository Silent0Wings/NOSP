"""
Idea 100 - a network that switches off tree nodes from the camera position. Per size tier, on idea 96's 9 merged meshes,
the GPU draw of the node-pruning network's kept mesh (its kept tree nodes' groups, then exact back-face culling at the
camera position) against exact back-face culling at the camera position alone (N = 512 draws per GL_TIME_ELAPSED query on
the RTX 3080, idea 89's held-out far cap views). Plan: .ignore/implementation/plan_occlusion_node_pruning.md (sections 2, 3.6).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV reader,
header and row checks, series), idea 93's mesh_sums and pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI
constants (BAR), idea 92's batched_core draws check (B92), idea 95's mesh_source (MS, bound to idea 95's output root of this
mode) and size_core (Z), idea 95's configs/size_tiers.json (the draw geometry, as idea 96 drew with it).
Idea 79's group table (groups.csv of idea 95's prepare stage) is read here as plain CSV.

    source      the pins (idea 96's and idea 95's code and configs, their state.json, the groups.csv files) and the recorded
                outputs of idea 96 (inputs, check, draw) and idea 95 (prepare, costs), read, not re-run
    tool        idea 100's tool at its pin, then --self-check
    tree        per mesh: the groups of idea 79's table, the binary tree over their centroids (node_core.build_tree)
    labels      per mesh: the visible groups of the training poses (idea 79's training split, data.train_rows) and of the
                held-out far cap views (reported holes only), by the tool's --mode labels
    train       per mesh and seed: the node network (train_nodes), tau on the held-out tenth of the training poses
    masks       per mesh and seed: one batched ONNX call over the held-out views (checked equal to one-view calls on a
                fixed sample), the per-view latency on that sample (reported, p50/p95), the walk, the removal rows
    early_guards  the cheap untimed guards on the masks and labels already computed, before any GPU timing: a full run's
                tier shortfall (as the score stage), the calibration views' hole share against the hole budget (choose_tau's
                rule re-checked); the network-must-decide guard (degenerate masks) is computed and reported
                (EARLY_BLOCK_DEGENERATE); a blocking guard ends the run INCOMPLETE (BLOCKED) here
    draw        idea 92's draw on the RTX 3080 with arms backface=backface_point and net_seed<S>=viewmask:PATH
    score       per tier: the pooled A/A control (full_b / full) and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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

import node_core as Q  # noqa: E402  (this idea's gate, tree, walk, threshold and removal rows)
import adaptive_core as AD  # noqa: E402  (the opt-in adaptive stop of the draw, owner decision 61)
import thermal  # type: ignore # noqa: E402  (the shared thermal guard: a no-op unless NOSP_THERMAL_GUARD=1)
import train_nodes as TN  # noqa: E402  (this idea's network: training, ONNX inference, the held-out split)
import flow_common as fc  # type: ignore # noqa: E402
import early_guards as EG  # type: ignore # noqa: E402  (the shared cheap guards run before the timed draw)
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "node_pruning.json").read_text(encoding="utf-8"))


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

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded

# Masks stage (owner 2026-11-16, runs must be faster): one batched ONNX call per mesh and seed; the per-view latency is
# timed on LATENCY_SAMPLE evenly spaced views of a warm one-thread session (LATENCY_WARMUP calls discarded first).
LATENCY_SAMPLE = 32
LATENCY_WARMUP = 5
BATCH_ATOL = 1e-6  # the batched outputs must equal the one-view ones on the sample within this (bitwise is recorded)
TIE_EPS = 1e-5  # views with a probability this close to tau are recomputed one at a time (>= BATCH_ATOL: same walk)
# The network-must-decide guard (idea 121's degenerate_reason) is not one of idea 100's gate guards: on the recorded full
# run it would block T100k_1 seed 1337 (keeps every group on every view), which the gate (worst seed) accepts. So the early
# stage reports it and blocks on it only when this is True (an owner decision; the gate is unchanged while it is False).
EARLY_BLOCK_DEGENERATE = False
_SESSIONS: Dict[Tuple[str, int], Any] = {}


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


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(removable (G,) bool, centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx,
    cy, cz, nx, ny, nz, cone, area, triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    flags = []
    for r in rows:
        text = r["removable"].strip().lower()
        if text not in ("0", "1", "false", "true"):
            raise fc.StepFailed(f"{path}: removable flag {r['removable']!r} is not 0 or 1")
        flags.append(text in ("1", "true"))
    removable = np.asarray(flags, bool)
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    return removable, centroid, triangles


def save_tree(path: Path, tree: Q.Tree, removable: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles, removable=np.asarray(removable, bool))


def load_tree(path: Path) -> Tuple[Q.Tree, np.ndarray]:
    with np.load(path) as z:
        tree = Q.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                      triangles=z["triangles"])
        return tree, np.asarray(z["removable"], bool)


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/node_pruning.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _tool_args_common(info: Dict[str, Any]) -> List[str]:
    return [str(a) for a in info["mesh_args"]]


def _session(onnx_path: Any, threads: int) -> Any:
    """One CPU inference session per (file, intra-op threads), built on first use (never inside a timed call). Stops the
    run when the session does not run on the CPU provider alone."""
    key = (str(onnx_path), int(threads))
    if key not in _SESSIONS:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = int(threads)
        options.inter_op_num_threads = 1
        sess = ort.InferenceSession(key[0], options, providers=["CPUExecutionProvider"])
        if sess.get_providers() != ["CPUExecutionProvider"]:
            raise fc.StepFailed(f"{key[0]}: ONNX Runtime providers {sess.get_providers()}, expected the CPU provider only")
        _SESSIONS[key] = sess
    return _SESSIONS[key]


def _infer(sess: Any, x: np.ndarray) -> np.ndarray:
    """float32 (V, N) keep probabilities (input "camera", output "keep_prob", as train_nodes.predict_keep)."""
    x = np.ascontiguousarray(x, np.float32)
    if x.ndim != 2 or x.shape[1] != TN.N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {TN.N_FEATURES}) array, got {x.shape}")
    return np.asarray(sess.run(["keep_prob"], {"camera": x})[0], np.float32).reshape(x.shape[0], -1)


def _calibration_rows(m: str, rows: np.ndarray, seed: int) -> np.ndarray:
    """Positions in `rows` (the training poses) of the calibration poses of tau: the held-out tenth of the seed's split, its
    far-shell poses only (the gated views are far, audit S2); all held rows if none is far."""
    _, held = TN.split_holdout(rows.size, int(seed), float(CFG["val_fraction"]))
    far = np.isin(np.asarray(MS.load_mesh(m).shell_id)[rows[held]], np.asarray(CFG95["far_shell_indices"]))
    return held[far] if far.any() else held


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs, check, draw) and idea 95's (prepare, costs), read: every pinned
    file checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check", "draw") if s not in st96] + \
                  [s for s in ("prepare", "costs") if s not in st95]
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
            raise fc.StepFailed("configs/node_pruning.json group_pins do not name the groups.csv files of idea 95's prepare "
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
        drawn96 = {m: st96["draw"]["outputs"]["drawn"][m]["draw"] for m in order}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"], "drawn96": drawn96,
                "net96_draw_root": source96_root(ctx).relative_to(fc.REPO).as_posix()}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/100_occlusion_node_pruning/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/node_pruning.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 100's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = Q.build_tree(centroid, triangles)
            path = ctx.stage_dir / m / "tree.npz"
            save_tree(path, tree, removable)
            trees[m] = {"file": _rel(ctx, path), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0]),
                        "removable": int(removable.sum())}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes, {trees[m]['removable']} removable")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids (node_core.build_tree)")


def labels_stage() -> Stage:
    """The tool's --mode labels on two row sets per mesh: the training poses (idea 79's training split, data.train_rows) and
    the held-out far cap views (idea 96's cap_far_rows, for the hole shares only). Each run's rows file is checked."""
    def fn(ctx: Context):
        bind(ctx)
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            G_n = int(ctx.out["trees"][m]["groups"])
            poses = MS.measured_dir(m) / "poses.csv"
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            train_rows = np.asarray(MS.load_mesh(m).train_rows, np.int64).reshape(-1)
            cap_rows = np.asarray(info["cap_far_rows"], np.int64).reshape(-1)
            if train_rows.size == 0 or cap_rows.size == 0:
                raise Incomplete(f"{m}: {train_rows.size} training poses and {cap_rows.size} held-out far cap views")
            record: Dict[str, Any] = {"dir": _rel(ctx, folder)}
            for name, rows in (("train", train_rows), ("cap", cap_rows)):
                rows_file = write_rows(folder / f"{name}_rows.txt", rows)
                prefix = folder / f"labels_{name}"
                fc.run([TOOL, *_tool_args_common(info), "--mode", "labels", "--poses", str(poses),
                        "--view-rows", str(rows_file), "--rays", str(int(CFG["rays"])),
                        "--max-group", str(int(CFG95["max_group"])), "--fovy", _num(info["fovy"]),
                        "--out", str(prefix)], log=folder / f"labels_{name}.log")
                vis_path, rows_out = Path(f"{prefix}_visible.bin"), Path(f"{prefix}_rows.txt")
                if not (vis_path.is_file() and rows_out.is_file()):
                    raise fc.StepFailed(f"{m}: the labels mode wrote no {vis_path.name} or no {rows_out.name}")
                if vis_path.stat().st_size != rows.size * G_n:
                    raise fc.StepFailed(f"{m}: {vis_path.name} is {vis_path.stat().st_size} bytes, expected "
                                        f"{rows.size} x {G_n}")
                got = [int(x) for x in rows_out.read_text(encoding="utf-8").split()]
                if got != [int(v) for v in rows]:
                    raise fc.StepFailed(f"{m}: {rows_out.name} does not list the {name} rows in order")
                record[f"visible_{name}"] = _rel(ctx, vis_path)
                record[f"rows_{name}"] = _rel(ctx, rows_file)
                record[f"count_{name}"] = int(rows.size)
            labels[m] = record
            print(f"  {m}: labels on {record['count_train']} training poses, {record['count_cap']} held-out far cap views")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: visible groups of the training poses and of the held-out far cap views")


def train_stage() -> Stage:
    def fn(ctx: Context):
        bind(ctx)
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]),
               "val_fraction": float(CFG["val_fraction"]), "threads": int(CFG["threads"])}
        budget = float(CFG["hole_budget"])
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            tree, removable = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            rows = np.asarray([int(v) for v in (ctx.root / lab["rows_train"]).read_text(encoding="utf-8").split()], np.int64)
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = Q.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            groups = int(ctx.out["trees"][m]["groups"])
            visible = np.fromfile(ctx.root / lab["visible_train"], np.uint8).reshape(rows.size, groups).astype(bool)
            node_lab = Q.node_labels(visible, tree)
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                out = ctx.stage_dir / m / f"seed{int(seed)}"
                res = TN.train_node_net(feats, node_lab, seed=int(seed), cfg=cfg, out_dir=out)
                # tau on the held tenth's far-shell poses, as the gated views are far (audit S2); all held rows if none.
                held = _calibration_rows(m, rows, int(seed))
                probs = TN.predict_keep(res["onnx"], feats[held])
                tau = Q.choose_tau(probs, visible[held], tree, budget, removable)
                per_seed[str(seed)] = {"onnx": _rel(ctx, Path(res["onnx"])), "tau": float(tau),
                                       "first_loss": float(res["first_loss"]), "final_loss": float(res["final_loss"]),
                                       "val_loss": float(res["val_loss"]), "best_step": int(res["best_step"]),
                                       "steps_run": int(res["steps_run"]), "parameters": int(res["parameters"]),
                                       "fit_rows": int(res["fit_rows"]), "held_rows": int(res["held_rows"]),
                                       "visible_share_of_nodes": float(node_lab.mean()),
                                       "threads": int(res["threads"]), "torch_version": res["torch_version"]}
                print(f"  {m} seed {seed}: loss {res['first_loss']:.4f} -> {res['final_loss']:.4f}, best step "
                      f"{res['best_step']} of {res['steps_run']}, tau {tau:.6g}")
            trained[m] = per_seed
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: the node network (ONNX) and tau on the held-out tenth of the "
                                       "training poses")


def masks_stage() -> Stage:
    """Per held-out far cap view: the network's keep probabilities, the walk and the removal row. The probabilities come from
    ONE batched ONNX call per mesh and seed (intra-op threads NOSP_ORT_THREADS, default 1, recorded); on a fixed sample of
    LATENCY_SAMPLE evenly spaced views they are checked against one-view calls (within BATCH_ATOL, bitwise recorded), and
    those one-view calls, on a warm one-thread session, are the reported per-view latency (p50/p95; reported only, never
    added to the GPU time). A view with a probability within TIE_EPS of tau is recomputed with a one-view call, so the walk
    and the removal rows are those of the per-view path. The hole share is read from the labels of the same views."""
    def fn(ctx: Context):
        bind(ctx)
        masks: Dict[str, Any] = {}
        threads = EG.ort_threads_from_env()
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            tree, removable = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            groups = int(ctx.out["trees"][m]["groups"])
            cap = np.asarray(info["cap_far_rows"], np.int64)
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = Q.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            visible = np.fromfile(ctx.root / lab["visible_cap"], np.uint8).reshape(cap.size, groups).astype(bool)
            # Triangles per group: the leaves' counts, placed at their group index (the tree's arrays are per node).
            leaves = tree.left < 0
            triangles = np.zeros(groups, np.int64)
            triangles[tree.group[leaves]] = tree.triangles[leaves]
            masks[m] = {}
            sample = EG.sample_rows(cap.size, LATENCY_SAMPLE)
            for seed in ctx.p["seeds"]:
                rec = ctx.out["trained"][m][str(seed)]
                onnx = ctx.root / rec["onnx"]
                tau = float(rec["tau"])
                batch_sess, one_sess = _session(onnx, threads), _session(onnx, 1)
                t0 = time.perf_counter()
                keep = _infer(batch_sess, feats)  # every held-out view in one call (untimed for the report)
                batch_s = time.perf_counter() - t0
                for _ in range(LATENCY_WARMUP):  # warm-up: session construction and first calls are not timed (audit S3)
                    _infer(one_sess, feats[:1])
                one_rows, times = [], []
                for i in sample:
                    x = feats[i:i + 1]
                    t0 = time.perf_counter()
                    p = _infer(one_sess, x)
                    times.append(time.perf_counter() - t0)
                    one_rows.append(p[0])
                one = np.stack(one_rows)
                problem = EG.batch_mismatch(keep, one, sample, BATCH_ATOL)
                if problem:
                    raise fc.StepFailed(f"{m} seed {seed}: {problem}")
                bitwise = bool(np.array_equal(keep[sample], one))
                max_diff = float(np.abs(keep[sample].astype(np.float64) - one.astype(np.float64)).max())
                near = np.flatnonzero(EG.near_threshold_views(keep, tau, TIE_EPS))
                for i in near:
                    keep[i] = _infer(one_sess, feats[i:i + 1])[0]
                kept, tested = Q.walk_batch(keep, tau, tree)
                kept_one, _ = Q.walk_batch(one, tau, tree)
                if not np.array_equal(kept[sample], kept_one):
                    raise fc.StepFailed(f"{m} seed {seed}: the walk of the batched outputs differs from the one-view walk on "
                                        "the sample views")
                lat = EG.latency_summary(times)
                # A non-removable group is drawn whatever the walk says (audit S2).
                drawn = kept | ~np.asarray(removable, bool).reshape(1, -1)
                path = Q.viewmask_rows(ctx.stage_dir / m / f"viewmask_seed{int(seed)}.bin", kept, removable)
                dropped = visible & ~drawn
                per_view_visible = visible.sum(axis=1)
                per_view_share = np.where(per_view_visible > 0, dropped.sum(axis=1) / np.maximum(per_view_visible, 1), 0.0)
                total_visible = int(visible.sum())
                masks[m][str(seed)] = {
                    "viewmask": _rel(ctx, path), "views": int(cap.size),
                    "inference_us_mean": lat["mean_us"], "inference_us_median": lat["p50_us"],
                    "inference_us_p50": lat["p50_us"], "inference_us_p95": lat["p95_us"],
                    "inference_sample_views": int(sample.size), "inference_warmup_calls": LATENCY_WARMUP,
                    "inference_threads": 1, "batch_threads": int(threads), "batch_seconds": float(batch_s),
                    "batch_bitwise_on_sample": bitwise, "batch_max_abs_diff_on_sample": max_diff,
                    "views_recomputed_near_tau": int(near.size), "ort_provider": "CPUExecutionProvider",
                    "ort_precision": "FP32",
                    "nodes_tested_mean": float(tested.mean()), "nodes_total": int(tree.left.shape[0]),
                    "kept_groups_mean": float(drawn.sum(axis=1).mean()),
                    "kept_triangles_mean": float((drawn * triangles[None, :]).sum(axis=1).mean()),
                    "hole_share_pooled": float(dropped.sum()) / total_visible if total_visible else 0.0,
                    "hole_share_worst_view": float(per_view_share.max())}
                print(f"  {m} seed {seed}: {lat['p50_us']:.1f} us per view (p50; p95 {lat['p95_us']:.1f}, {sample.size} "
                      f"views, 1 thread), batched {1e3 * batch_s:.2f} ms for {cap.size} views ({threads} threads), "
                      f"nodes tested {masks[m][str(seed)]['nodes_tested_mean']:.1f} of "
                      f"{masks[m][str(seed)]['nodes_total']}, hole share {masks[m][str(seed)]['hole_share_pooled']:.5f}")
        return {"masks": masks}
    return Stage("masks", guarded(fn), "per held-out view and seed: one batched ONNX call (one-view check and latency on a "
                                       "fixed sample), the walk, the removal rows")


def early_guards_stage() -> Stage:
    """The cheap, untimed guards, before any GPU timing (owner 2026-11-16: a run must not time for hours and then end on a
    guard that could have run first). On the data the earlier stages already hold:

    - a full run's tier shortfall: the score stage's Z.tier_shortfalls, run here first (blocks);
    - per mesh and seed, the calibration views' hole share (the held-out far training poses tau was chosen on, labels of
      the training split, removable groups only) against the hole budget: choose_tau's own rule re-checked on the ONNX file
      the masks used (blocks; slack of one visible group for the tie at tau, which is itself a calibration probability);
    - per mesh and seed, the network-must-decide guard on the drawn mask of the held-out views (early_guards
      .degenerate_reason: the complement of the removable groups, keeps or drops everything, the same on every view, more
      than 90 % of the views on one mask): reported, blocks only with EARLY_BLOCK_DEGENERATE (not one of idea 100's gate
      guards);
    - the held-out views' hole shares (pooled, worst view): reported only, as the masks stage (owner round 45).

    Writes early_guards.json either way. The score stage keeps its own guards (A/A control, renderer, resident GB, tier
    shortfall), re-checked on the drawn data."""
    def fn(ctx: Context):
        bind(ctx)
        order = list(ctx.out["order"])
        budget = float(CFG["hole_budget"])
        problems: List[str] = []
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        report: Dict[str, Any] = {}
        degenerate: List[str] = []
        for m in order:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            tree, removable = load_tree(ctx.root / ctx.out["trees"][m]["file"])
            removable = np.asarray(removable, bool).reshape(-1)
            groups = int(ctx.out["trees"][m]["groups"])
            rows = np.asarray([int(v) for v in (ctx.root / lab["rows_train"]).read_text(encoding="utf-8").split()], np.int64)
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = Q.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            visible_train = np.fromfile(ctx.root / lab["visible_train"], np.uint8).reshape(rows.size, groups).astype(bool)
            cap = np.asarray(info["cap_far_rows"], np.int64)
            visible_cap = np.fromfile(ctx.root / lab["visible_cap"], np.uint8).reshape(cap.size, groups).astype(bool)
            report[m] = {}
            for seed in ctx.p["seeds"]:
                rec, mk = ctx.out["trained"][m][str(seed)], ctx.out["masks"][m][str(seed)]
                vm_path = ctx.root / mk["viewmask"]
                if vm_path.stat().st_size != cap.size * groups:
                    raise fc.StepFailed(f"{m} seed {seed}: {vm_path.name} is {vm_path.stat().st_size} bytes, expected "
                                        f"{cap.size} x {groups}")
                drawn = ~np.fromfile(vm_path, np.uint8).reshape(cap.size, groups).astype(bool)  # 1 = removed on disk
                reason = EG.degenerate_reason(drawn, removable)
                # The calibration poses as the train stage chose tau on them, with the same call (predict_keep, batched).
                held = _calibration_rows(m, rows, int(seed))
                probs = TN.predict_keep(ctx.root / rec["onnx"], feats[held])
                kept_cal, _ = Q.walk_batch(probs, float(rec["tau"]), tree)
                vis_cal = visible_train[held] & removable[None, :]
                cal_pooled, cal_worst = EG.hole_shares(vis_cal, kept_cal | ~removable[None, :])
                total = int(vis_cal.sum())
                hole = EG.hole_budget_problem(cal_pooled, budget, slack=(1.0 / total if total else 0.0))
                cap_pooled, cap_worst = EG.hole_shares(visible_cap, drawn)
                report[m][str(seed)] = {"degenerate": reason, "top_mask_share": EG.top_mask_share(drawn),
                                        "share_drawn": float(drawn.mean()), "calibration_views": int(held.size),
                                        "calibration_hole_share_pooled": cal_pooled,
                                        "calibration_hole_share_worst_view": cal_worst, "calibration_hole_problem": hole,
                                        "cap_hole_share_pooled": cap_pooled, "cap_hole_share_worst_view": cap_worst}
                if hole:
                    problems.append(f"{m} seed {seed}: {hole}")
                if reason:
                    degenerate.append(f"{m} seed {seed}: {reason}")
                    if EARLY_BLOCK_DEGENERATE:
                        problems.append(f"{m} seed {seed}: degenerate: {reason}")
                print(f"  {m} seed {seed}: calibration hole share {cal_pooled:.6f} (budget {budget:g}), cap hole share "
                      f"{cap_pooled:.5f}, top mask share {report[m][str(seed)]['top_mask_share']:.3f}"
                      + (f", degenerate (reported): {reason}" if reason else ""))
        path = ctx.stage_dir / "early_guards.json"
        path.write_text(json.dumps({"per_mesh": report, "problems": problems, "degenerate": degenerate,
                                    "block_degenerate": EARLY_BLOCK_DEGENERATE, "hole_budget": budget},
                                   indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED (early guards, before any GPU timing): " + "; ".join(problems))
        return {"early_guards": {"file": _rel(ctx, path), "degenerate_reported": degenerate}}
    return Stage("early_guards", guarded(fn), "the cheap untimed guards on the masks and labels, before the timed draw "
                                              "(tier shortfall, calibration hole share; degenerate masks reported)")


def adaptive_on() -> bool:
    """The opt-in adaptive stop (config "adaptive", default false: the recorded runs' fixed rounds)."""
    return bool(CFG.get("adaptive", False))


def _adaptive_args(ctx: Context, folder: Path, info: Dict[str, Any]) -> List[str]:
    """The tool's --adaptive flags for one mesh: the score stage's resamples of the shared direction ids and each view's
    direction position, written next to the mesh's draw."""
    ids = np.asarray(ctx.out["direction_ids"], np.int64)
    pos = AD.direction_positions(info["direction_id"], ids)
    files = AD.write_inputs(folder, pos, K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED))
    return AD.tool_arguments(CFG, files, [G.net_arm(s) for s in ctx.p["seeds"]], "backface")


def _restore_binaries(entries: List[Dict[str, str]]) -> None:
    """A mesh skipped from the done list still names the binary that drew it in the stage's provenance."""
    for b in entries:
        if b not in fc.BINARY_LEDGER:
            fc.BINARY_LEDGER.append(dict(b))


def draw_stage() -> Stage:
    """Idea 92's draw on the RTX 3080 (idea 92's tool with the viewmask arm): per mesh, cheapest first, the header and the
    rows checked. Arms: backface (backface_point), net_seed<S> (viewmask). With the thermal guard on (NOSP_THERMAL_GUARD)
    the GPU is read between meshes, the run pauses while it is hot, and a resumed stage skips the meshes in its done list
    (never inside a mesh's interleaved block, so each mesh's A/A control and ratios come from one sitting). With config
    "adaptive" the tool stops a mesh's rounds early (adaptive_core); rounds_used is recorded per mesh."""
    def fn(ctx: Context):
        bind(ctx)
        drawn: Dict[str, Any] = {}
        done = ctx.done_list()
        for m in ctx.out["order"]:
            prev = done.get(m)
            if prev is not None and (ctx.root / prev["draw"]).is_file() and (ctx.root / prev["upload"]).is_file():
                drawn[m] = prev
                _restore_binaries(done.binaries(m))
                print(f"  {m}: drawn in an earlier sitting of this stage (done list), skipped")
                continue
            thermal.between(f"draw: before {m}")
            ledger_mark = len(fc.BINARY_LEDGER)
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = write_rows(folder / "view_rows.txt", info["cap_far_rows"])
            prefix = folder / "run"
            arms: List[str] = ["--arm", "backface=backface_point"]
            for s in ctx.p["seeds"]:
                arms += ["--arm", f"net_seed{int(s)}=viewmask:{ctx.root / ctx.out['masks'][m][str(s)]['viewmask']}"]
            args = [TOOL, *_tool_args_common(info),
                    *G.tool_arguments(rig_centre=info["rig_centre"], distances=info["distances"],
                                      directions=CFG95["directions"], max_group=CFG95["max_group"],
                                      margin=CFG95["margin"], poses=MS.measured_dir(m) / "poses.csv",
                                      view_rows=rows_file, out=prefix, width=CFG95["width"], height=CFG95["height"],
                                      fovy=info["fovy"], warmup=int(CFG["warmup"]), repeats=ctx.p["repeats"],
                                      order_seed=int(CFG["order_seed"]), arms=arms),
                    "--draws", str(int(CFG["draws"]))]
            if adaptive_on():
                args += _adaptive_args(ctx, folder, info)
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            draw_path, upload_path = Path(f"{prefix}_draw.csv"), Path(f"{prefix}_upload.csv")
            if not (draw_path.is_file() and upload_path.is_file()):
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} or no {upload_path.name} (exit {proc.returncode})")
            header, rows = G.read_draw_csv(draw_path)
            _, uploads = G.read_upload_csv(upload_path)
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
            G.check_rows(rows, info["cap_far_rows"], G.arm_names(ctx.p["seeds"]))
            entries = G.view_entries(rows, info["cap_far_rows"])
            drawn[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "upload": _rel(ctx, upload_path),
                        "header": dict(header), "views": len(entries), "upload_rows": len(uploads)}
            if adaptive_on():
                try:
                    drawn[m]["adaptive"] = AD.header_record(header, int(ctx.p["repeats"]),
                                                            int(CFG["adaptive_min_rounds"]))
                except ValueError as exc:
                    raise fc.StepFailed(f"{m}: draw.csv header: {exc}")
                drawn[m]["rounds_used"] = drawn[m]["adaptive"]["rounds_used"]
            done.mark(m, drawn[m], fc.BINARY_LEDGER[ledger_mark:])
            print(f"  {m}: drawn on the discrete GPU, {drawn[m]['views']} views"
                  + (f", {drawn[m]['rounds_used']} timed rounds (adaptive)" if "rounds_used" in drawn[m] else ""))
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool with --draws 512 on the RTX 3080 (backface_point and viewmask arms); "
                                      "header and rows checked")


def score_stage() -> Stage:
    """Per tier, as idea 95's score stage with the denominator of exact back-face culling at the camera position: the pooled
    A/A control (full_b / full), the pooled worst-seed median sum(net) / sum(backface) with its joint CI, reported figures."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        problems: List[str] = []
        nets = [G.net_arm(s) for s in seeds]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        ref96 = {}
        for m in order:
            info, draw = ctx.out["meshes"][m], ctx.out["drawn"][m]
            renderer = G.renderer_problem(draw["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{m}: {renderer}")
            _, rows = G.read_draw_csv(ctx.root / draw["draw"])
            with open(ctx.root / draw["upload"], encoding="utf-8", newline="") as f:
                slots = {(r["entry"], r["arm"]): int(r["kept_triangles"]) for r in csv.DictReader(f)}
            vram_gb = sum(slots.values()) * float(CFG["bytes_per_triangle"]) / 1e9
            if vram_gb > float(CFG["vram_limit_gb"]):
                problems.append(f"{m}: {vram_gb:.2f} GB of kept meshes resident on the GPU, above {CFG['vram_limit_gb']} GB")
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            sums[m] = F93.mesh_sums(rows, views, directions, ids, seeds)
            kept_tri = {a: float(G.series(rows, a, views, "kept_triangles").mean()) for a in ["full", "backface"] + nets}
            _, rows96 = G.read_draw_csv(fc.REPO / ctx.out["net96_draw_root"] / ctx.out["drawn96"][m])
            ref96[m] = float(np.mean([G.series(rows96, n, views, "kept_triangles").mean() for n in nets]))
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"], "resident_gb": vram_gb,
                           "kept_triangles": kept_tri, "idea96_net_kept_triangles": ref96[m],
                           "worst_seed_ratio": max(float(sums[m][n].sum() / sums[m]["backface"].sum()) for n in nets),
                           "gpu_ns_mean_backface": float(G.series(rows, "backface", views).mean()),
                           "gpu_ns_mean_full": float(G.series(rows, "full", views).mean())}
            if "adaptive" in draw:
                # Reported only: the tool's own stop, re-read from the CSV medians with adaptive_core (the same rule).
                medians = {a: G.series(rows, a, views) for a in ["full", "full_b", "backface"] + nets}
                recheck = AD.stop_decision(medians, nets, "backface", AD.direction_positions(directions, ids), len(ids),
                                    K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED), BAR.CI_LEVEL,
                                    half, float(CFG["adaptive_margin"]), draw["adaptive"]["rounds_used"],
                                    int(CFG["adaptive_min_rounds"]))
                per_mesh[m]["adaptive"] = {**draw["adaptive"], "python_stop": recheck["stop"],
                                           "python_aa_half_width": recheck["aa"]["half_width"],
                                           "python_ci": [recheck["ratio"]["lower"], recheck["ratio"]["upper"]]}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(nets, "backface", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"net_vs_full": pooled(nets, "full", meshes),
                                        "backface_vs_full": pooled(["backface"], "full", meshes)}}
            ctx.metrics[f"median_ratio_vs_backface_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_backface_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled net / back-face {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "masks": ctx.out["masks"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI; "
                                       "reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh, masks = scores["units"], scores["per_mesh"], scores["masks"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | net / back-face (pooled, worst seed) | CI lower | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). N = {CFG['draws']} draws per query, order "
                  f"seed {CFG['order_seed']}.", "", "## Per tier, reported with the gate", "",
                  "| tier | net / full (worst seed) | back-face / full |", "|---|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['net_vs_full']['median'])} | {_f(r['backface_vs_full']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | net / back-face (worst seed) | kept triangles: full, back-face, net (mean of "
                  "seeds), idea 96's net | resident GB |", "|---|---|---:|---:|---|---:|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s, kt = per_mesh[m], per_mesh[m]["kept_triangles"]
                net = float(np.mean([kt[G.net_arm(x)] for x in ctx.p["seeds"]]))
                lines.append(f"| {m} | {unit} | {s['triangles']} | {_f(s['worst_seed_ratio'])} | "
                             f"{kt['full']:.0f}, {kt['backface']:.0f}, {net:.0f}, {s['idea96_net_kept_triangles']:.0f} | "
                             f"{s['resident_gb']:.2f} |")
        adaptive_rows = [(m, per_mesh[m]["adaptive"]) for u in units.values() for m in u["meshes"]
                         if "adaptive" in per_mesh[m]]
        if adaptive_rows:
            lines += ["", f"## Adaptive stop (owner decision 61; at most {ctx.p['repeats']} timed rounds, at least "
                      f"{CFG['adaptive_min_rounds']}, margin {CFG['adaptive_margin']})", "",
                      "| mesh | timed rounds used | stopped early | A/A half-width | ratio CI (tool) | Python re-check stops |",
                      "|---|---:|---|---:|---|---|"]
            for m, ad in adaptive_rows:
                lines.append(f"| {m} | {ad['rounds_used']} | {'yes' if ad['stopped_early'] else 'no'} | "
                             f"{100.0 * ad['aa_half_width']:.3f} % | [{_f(ad['ci_lower'])}, {_f(ad['ci_upper'])}] | "
                             f"{'yes' if ad['python_stop'] else 'no'} |")
        lines += ["", "## Walk, inference and holes per mesh (reported, never gated; held-out far cap views)", "",
                  "| mesh | seed | nodes tested (mean) | nodes | ONNX inference us per view (median) | hole share (pooled) "
                  "| hole share (worst view) |", "|---|---:|---:|---:|---:|---:|---:|"]
        for m, per_seed in masks.items():
            for s, st in per_seed.items():
                lines.append(f"| {m} | {s} | {st['nodes_tested_mean']:.1f} | {st['nodes_total']} | "
                             f"{st['inference_us_median']:.1f} | {st['hole_share_pooled']:.5f} | "
                             f"{st['hole_share_worst_view']:.5f} |")
        lines += ["", "## What this does not say", "",
                  "- The gate's denominator is exact back-face culling at the camera position, which a renderer can do on the GPU "
                  "for free; the gain must come from the occlusion the network finds.",
                  "- The network sees only the camera position: a moving object or a changed mesh needs new labels and training.",
                  "- One laptop and GPU model (RTX 3080 Laptop), the default material, a fixed 1024 x 1024 target, hot buffers.",
                  "- The ONNX time is CPU, Python, one call per view on one thread, timed on a fixed sample of up to "
                  f"{LATENCY_SAMPLE} views (the masks come from one batched call checked against it); it is reported, not "
                  "added to the GPU time.",
                  "- Holes are reported as raw data, not a caveat (owner round 45).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.",
                  ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, warmup=int(CFG["warmup"]), rays=int(CFG["rays"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"]]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 512 draws.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), max_steps=int(CFG["max_steps"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, fewer steps. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), max_steps=int(CFG["quick_max_steps"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), labels_stage(), train_stage(), masks_stage(), early_guards_stage(), draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
