"""
Idea 120 - a frustum test that stops early on tree nodes fully inside the view: the learned early stop against the exact early
stop and the standard hierarchical frustum walk, CPU time per view, per size tier, on idea 96's 9 merged meshes. Plan:
.ignore/implementation/plan_frustum_early_stop.md (section 2 redesigned 2026-11-13, second redesign after the re-audit).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); idea 100's node_core (the tree) and train_nodes (the MLP, the ONNX export, the held-out split) are loaded by
path the same way. Nothing of theirs is edited. Used from them: idea 96's state (mesh list, tiers, rig centres, shell
distances, poses, the merged OBJ path), idea 93's pooled_core (P), idea 92's bootstrap constants (K, BAR), idea 95's
configs/size_tiers.json (the image size) and idea 96's tier list (Z). The network's input width is set to this idea's 8
features on idea 100's module instance (N_FEATURES 5 there; the module is not edited).

    source      the pins (this idea's files, idea 96's code and config, idea 100's two files, idea 96's state.json and its
                pins), read as they are; idea 96's mesh list and tiers taken as they are
    tool        this idea's tool at its pin, then --self-check
    tree        per mesh: the merged OBJ's triangles grouped (Morton order, fixed size), idea 100's build_tree over the groups,
                boxes bounded by the triangle vertices, tree.bin
    views       per mesh, from tree.bin: idea 95's measured poses whose exact early-stop walk tests 5 % to 80 % of the nodes
                (48 drawn; geometry only), training and calibration views on shells matched to those poses' radii, their
                INSIDE shares (train, calibration, evaluated), the distance ablation's probabilities
    train       idea 100's train_node_net, 3 seeds, on the training views' INSIDE labels (8 features)
    probs       per seed: the keep probabilities of the evaluated views (ONNX batch, written for the tool) and a single-view
                timing of inference per view; tau_hi on the calibration views; the network-must-decide guard
    timing      per mesh: the tool with arms hier, hier_b (A/A), exact, dist (ablation) and net_seedS; header, rows, missed
                groups and the learned-arm guard checked
    score       per tier: the pooled A/A control, the pooled worst-seed medians against the exact stop and the standard walk
                (joint CIs), the reported line learned walk + inference against the exact stop, the extra kept groups
    summary     the gate (GateSpec, one row per tier), the unearned marks, and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import dataclasses
import importlib.util
import json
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

import frustum_early_stop_core as Q  # noqa: E402  (this idea's gate, frustum math, walk, threshold and guard)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "frustum_early_stop.json").read_text(encoding="utf-8"))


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
F95, F93, F92, Z = F96.F95, F96.F93, F96.F92, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it
NODES = _load("idea100_nodes", CFG["idea100_nodes"])  # build_tree (plan 3.1 of idea 100)
NET = _load("idea100_train", CFG["idea100_train"])  # train_node_net, predict_keep, split_holdout (idea 100)
# Idea 100's network reads its input width from its module global N_FEATURES (5). This idea feeds 8 features (plan 3.4).
# The override is on this process's private instance of that module only; idea 100's file is not edited.
assert NET.N_FEATURES == 5, f"idea 100 declares {NET.N_FEATURES} features; this override was written for 5"
NET.N_FEATURES = Q.N_FEATURES

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
ARMS_FIXED = ["hier", "hier_b", "exact", "dist"]  # the arms before the learned ones; dist is the ablation (report only)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def _pin_problems(pins: Dict[str, str]) -> List[str]:
    out: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not want:
            out.append(f"{rel} is not pinned")
        elif not path.is_file():
            out.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            out.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    return out


def read_walk_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, str]]]:
    """The tool's CSV: '#' lines are the header (key,value), then the comma header and one row per view and arm."""
    head: Dict[str, str] = {}
    body: List[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            key, _, value = line[1:].strip().partition(",")
            head[key.strip()] = value.strip()
        elif line.strip():
            body.append(line)
    return head, list(csv.DictReader(body))


def arm_names(seeds: List[int]) -> List[str]:
    return list(ARMS_FIXED) + [f"net_seed{int(s)}" for s in seeds]


# -- inputs (plan 3.1, 3.2) ---------------------------------------------------------------------------------------------

def read_poses(info: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(eyes (P, 3), targets (P, 3), fovy (P,)) of idea 95's measured poses for one mesh, in index order. The file starts
    with a '# poses=...' line, then the header index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius."""
    path = fc.REPO / info["poses"]
    if not path.is_file():
        raise fc.StepFailed(f"poses file missing: {info['poses']}")
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f.read().splitlines() if line.strip() and not line.startswith("#")]
    rows = sorted(csv.DictReader(lines), key=lambda r: int(r["index"]))
    if [int(r["index"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{info['poses']}: the pose indices are not 0..{len(rows) - 1}")
    eyes = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    targets = np.asarray([[float(r["tx"]), float(r["ty"]), float(r["tz"])] for r in rows], np.float64)
    fovy = np.asarray([float(r["fovy"]) for r in rows], np.float64)
    return eyes, targets, fovy


def mesh_tree(info: Dict[str, Any]) -> Tuple[Any, np.ndarray, np.ndarray, int]:
    """Per mesh: the merged OBJ (the --mesh argument of idea 96's state), grouped into this idea's leaves, idea 100's tree over
    the groups and the boxes bounded by the triangle vertices. Returns (tree, box_min (N, 3), box_max (N, 3), groups)."""
    obj = Path(info["mesh_args"][1])
    if not obj.is_file():
        raise fc.StepFailed(f"merged mesh missing: {obj}")
    verts, tris = Q.read_obj(obj)
    if int(tris.shape[0]) != int(info["triangles"]):
        raise fc.StepFailed(f"{obj.name}: {tris.shape[0]} triangles, idea 96's state says {info['triangles']}")
    group_of, centroid, counts, g_lo, g_hi = Q.morton_groups(verts, tris, int(CFG["group_triangles"]))
    tree = NODES.build_tree(centroid, counts)
    box_min, box_max = Q.bound_boxes(tree.left, tree.right, tree.group, g_lo, g_hi)
    return tree, box_min, box_max, int(centroid.shape[0])


def _planes_for(eyes: np.ndarray, forwards: np.ndarray, fovy: Any, aspect: float, unit: float) -> np.ndarray:
    return np.stack([Q.frustum_planes(Q.view_proj(e, f, float(fovy), aspect, CFG["near_units"] * unit,
                                                  CFG["far_units"] * unit))
                     for e, f in zip(eyes, forwards)])


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode, read: every pinned file checked (this idea's files, idea 96's code and config,
    idea 100's two files, idea 96's state.json and its input pins), then idea 96's mesh list and tiers taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        run96 = F96.CFG["source_runs"][ctx.mode]
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **run96.get("mask_pins", {}),
                f"{run96['root']}/state.json": run96["state_sha256"], **F96.CFG["pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs",) if s not in stages]
        if missing:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks its stages {missing}")
        out = {"meshes": stages["inputs"]["outputs"]["meshes"], "order": stages["inputs"]["outputs"]["order"]}
        if sorted(out["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(out['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        print(f"  idea 96's {ctx.mode} run: {len(out['order'])} meshes")
        return out
    return Stage("source", guarded(fn), "the pins and idea 96's recorded mesh list, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/120_frustum_early_stop/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/frustum_early_stop.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check (the walk on a three-node tree)")


def tree_stage() -> Stage:
    """Per mesh: the groups, idea 100's build_tree over them, the boxes bounded by the triangles, written as tree.bin."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            tree, box_min, box_max, groups = mesh_tree(ctx.out["meshes"][mesh])
            folder = ctx.stage_dir / mesh
            path = Q.write_tree_bin(folder / "tree.bin", tree.left, tree.right, tree.group, box_min, box_max)
            trees[mesh] = {"tree": path.relative_to(ctx.root).as_posix(), "nodes": int(tree.left.shape[0]), "groups": groups}
            print(f"  {mesh}: {trees[mesh]['nodes']} nodes over {groups} groups")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: triangle groups, idea 100's build_tree, boxes bounded by the triangles, tree.bin")


def views_stage() -> Stage:
    """Per mesh, reading tree.bin of the tree stage: the evaluated views (idea 95's poses whose exact early-stop walk tests
    5 % to 80 % of the nodes, drawn with the eval seed), the training and calibration views on shells matched to the
    candidates' radii, their INSIDE shares, and the distance ablation's probabilities. Geometry only: nothing is trained here."""
    def fn(ctx: Context):
        aspect = float(CFG95["width"]) / float(CFG95["height"])
        views: Dict[str, Any] = {}
        lo_band, hi_band = (float(v) for v in CFG["band"])
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            unit = Q.unit_radius_from_distances(info["distances"])
            fovy = float(info["fovy"])
            left, right, group, box_min, box_max = Q.read_tree_bin(ctx.root / ctx.out["trees"][mesh]["tree"])
            n_nodes = int(left.shape[0])
            groups = int(ctx.out["trees"][mesh]["groups"])
            centres = 0.5 * (box_min + box_max)
            rig = np.asarray(info["rig_centre"], np.float64)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)

            eyes, targets, fovy_col = read_poses(info)
            if not np.allclose(fovy_col, fovy):
                raise fc.StepFailed(f"{mesh}: the poses' fovy differs from idea 96's {fovy}")
            fwd = Q.look_forward(eyes, targets)
            planes_all = _planes_for(eyes, fwd, fovy, aspect, unit)
            cls_all = Q.classify_nodes(planes_all, box_min, box_max)
            exact_share = np.asarray([Q.walk_frustum(cls_all[v], left, right, group, groups, True)[1]
                                      for v in range(eyes.shape[0])], np.float64) / n_nodes
            cand = np.flatnonzero((exact_share >= lo_band) & (exact_share <= hi_band))
            need = int(CFG["eval_views"])
            if cand.size < need:
                raise Incomplete(f"BLOCKED: {mesh}: only {cand.size} poses have the exact early-stop walk test "
                                 f"{100 * lo_band:.0f} % to {100 * hi_band:.0f} % of the nodes (need {need})")
            rows = cand[Q.pick_views(cand.size, need, int(CFG["eval_seed"]))]
            cand_dist = np.linalg.norm(eyes[cand] - rig, axis=1) / unit
            radius_lo, radius_hi = float(cand_dist.min()), float(cand_dist.max())
            eval_planes = planes_all[rows]
            eval_features = Q.frustum_features(eyes[rows], fwd[rows], rig, unit)
            eval_labels = Q.classify_nodes(eval_planes, box_min, box_max) == Q.INSIDE
            planes_path = Q.write_planes_bin(folder / "eval_planes.bin", eval_planes)
            eval_dist = Q.distance_probs(eyes[rows], centres)
            eval_dist_path = folder / "probs_dist_eval.bin"
            eval_dist.astype("<f4").tofile(eval_dist_path)

            cams, tfwd = Q.split_views(rig, unit, radius_lo, radius_hi, CFG["target_frac"],
                                       int(CFG["train_views_per_mesh"]), int(CFG["train_seed"]))
            train_planes = _planes_for(cams, tfwd, fovy, aspect, unit)
            train_labels = Q.classify_nodes(train_planes, box_min, box_max) == Q.INSIDE
            train_features = Q.frustum_features(cams, tfwd, rig, unit)
            np.savez_compressed(folder / "train.npz", features=train_features, labels=train_labels)

            ccams, cfwd = Q.split_views(rig, unit, radius_lo, radius_hi, CFG["target_frac"],
                                        int(CFG["calib_views_per_mesh"]), int(CFG["calib_seed"]))
            calib_planes = _planes_for(ccams, cfwd, fovy, aspect, unit)
            calib_labels = Q.classify_nodes(calib_planes, box_min, box_max) == Q.INSIDE
            calib_features = Q.frustum_features(ccams, cfwd, rig, unit)
            calib_dist = Q.distance_probs(ccams, centres)
            calib_dist_path = folder / "probs_dist_calib.bin"
            calib_dist.astype("<f4").tofile(calib_dist_path)
            np.savez_compressed(folder / "calib.npz", features=calib_features, labels=calib_labels)

            views[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(),
                           "planes": planes_path.relative_to(ctx.root).as_posix(),
                           "dist_eval": eval_dist_path.relative_to(ctx.root).as_posix(),
                           "dist_calib": calib_dist_path.relative_to(ctx.root).as_posix(),
                           "eval_views": int(rows.size), "candidate_views": int(cand.size),
                           "train_views": int(cams.shape[0]), "calib_views": int(ccams.shape[0]),
                           "eval_features": eval_features.tolist(), "unit_radius": unit,
                           "train_radius": [radius_lo, radius_hi],
                           "exact_share_eval": float(exact_share[rows].mean()),
                           "inside_share_train": float(train_labels.mean()),
                           "inside_share_calib": float(calib_labels.mean()),
                           "inside_share_eval": float(eval_labels.mean())}
            print(f"  {mesh}: {rows.size} evaluated views of {cand.size} candidates (exact walk tests "
                  f"{100 * views[mesh]['exact_share_eval']:.1f} % of the nodes on average), training radii "
                  f"[{radius_lo:.2f}, {radius_hi:.2f}] unit; INSIDE share train {views[mesh]['inside_share_train']:.3f}, "
                  f"calibration {views[mesh]['inside_share_calib']:.3f}, evaluated {views[mesh]['inside_share_eval']:.3f}")
        counts = {v["eval_views"] for v in views.values()}
        if len(counts) != 1:
            raise fc.StepFailed(f"meshes differ in evaluated views: {sorted(counts)}")
        return {"views": views, "direction_ids": list(range(counts.pop()))}
    return Stage("views", guarded(fn), "per mesh: evaluated poses (exact walk band), training and calibration views on matched "
                                       "shells, INSIDE shares, distance ablation")


def train_stage() -> Stage:
    """idea 100's train_node_net on the training views, one network per seed (plan 3.4), on the 8 frustum features."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        nets: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.root / ctx.out["views"][mesh]["dir"]
            data = np.load(folder / "train.npz")
            for s in seeds:
                res = NET.train_node_net(data["features"], data["labels"], seed=s, cfg=CFG["net"], out_dir=folder)
                nets.setdefault(mesh, {})[str(s)] = {"onnx": Path(res["onnx"]).relative_to(ctx.root).as_posix(),
                                                     "steps_run": res["steps_run"], "val_loss": res["val_loss"]}
                print(f"  {mesh} seed {s}: {res['steps_run']} steps, held-out loss {res['val_loss']:.5f}")
        return {"nets": nets}
    return Stage("train", guarded(fn), "idea 100's train_node_net per seed on the training views' INSIDE labels (8 features)")


def probs_stage() -> Stage:
    """Per mesh and seed: the keep probabilities of the evaluated views (ONNX batch, the tool's input), the inference time of
    each evaluated view on its own (one call per view), tau_hi on the calibration views, and the network-must-decide guard.
    The distance rule's tau on the same calibration views (report only)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        budget = float(CFG["accept_budget"])
        probs: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            view = ctx.out["views"][mesh]
            folder = ctx.root / view["dir"]
            calib = np.load(folder / "calib.npz")
            eval_features = np.asarray(view["eval_features"], np.float32)
            dist_calib = np.fromfile(ctx.root / view["dist_calib"], "<f4").reshape(calib["labels"].shape)
            tau_dist = Q.choose_accept_tau(dist_calib, calib["labels"], budget)
            probs.setdefault(mesh, {})["dist"] = {"probs": view["dist_eval"], "tau_hi": tau_dist}
            print(f"  {mesh} distance rule (report only): tau_hi {tau_dist:.6g}")
            for s in seeds:
                onnx = ctx.root / ctx.out["nets"][mesh][str(s)]["onnx"]
                NET.predict_keep(onnx, eval_features[:1])  # the session is built here, outside every timed call
                keep = np.asarray(NET.predict_keep(onnx, eval_features), np.float32)
                path = folder / f"probs_seed{s}.bin"
                keep.astype("<f4").tofile(path)
                inference_ns = []
                for v in range(eval_features.shape[0]):
                    t0 = time.perf_counter()
                    NET.predict_keep(onnx, eval_features[v:v + 1])
                    inference_ns.append(1e9 * (time.perf_counter() - t0))
                tau = Q.choose_accept_tau(predict(onnx, calib["features"]), calib["labels"], budget)
                reasons = Q.degenerate_reasons(keep, tau)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate learned output on {mesh} seed {s}: " + "; ".join(reasons))
                ms = float(np.mean(inference_ns)) / 1e6
                probs[mesh][str(s)] = {"probs": path.relative_to(ctx.root).as_posix(), "tau_hi": tau,
                                       "onnx_ms_per_view": ms, "inference_ns": [float(x) for x in inference_ns]}
                print(f"  {mesh} seed {s}: tau_hi {tau:.6g}, inference {ms:.4f} ms per view (one view per call), "
                      "decides on the evaluated views")
        return {"probs": probs}
    return Stage("probs", guarded(fn), "per mesh and seed: evaluated keep probabilities, per-view inference time, tau_hi, the guard")


def predict(onnx: Path, features: np.ndarray) -> np.ndarray:
    return np.asarray(NET.predict_keep(onnx, np.asarray(features, np.float32)), np.float64)


def timing_stage() -> Stage:
    """Per mesh: the tool with arms hier (baseline), hier_b (the A/A), exact, dist (ablation) and net_seedS. Header, rows,
    missed groups and the decision guard are checked (plan 3.5)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "run"
            args = [TOOL, "--tree", ctx.root / ctx.out["trees"][mesh]["tree"],
                    "--planes", ctx.root / ctx.out["views"][mesh]["planes"], "--out", prefix,
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(ctx.p["repeats"]),
                    "--walks", str(int(CFG["walks"])), "--order-seed", str(int(CFG["order_seed"]))]
            args += ["--probs", f"dist={ctx.root / ctx.out['probs'][mesh]['dist']['probs']}"]
            for s in seeds:
                args += ["--probs", f"seed{s}={ctx.root / ctx.out['probs'][mesh][str(s)]['probs']}"]
            tau_dist = float(ctx.out["probs"][mesh]["dist"]["tau_hi"])
            args += ["--arm", "hier=hier", "--arm", "hier_b=hier", "--arm", "exact=exact",
                     "--arm", f"dist=learned:dist:{tau_dist:.9g}"]
            for s in seeds:
                tau = ctx.out["probs"][mesh][str(s)]["tau_hi"]
                args += ["--arm", f"net_seed{s}=learned:seed{s}:{float(tau):.9g}"]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0,))
            path = Path(f"{prefix}_walk.csv")
            if not path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {path.name} (exit {proc.returncode})")
            head, rows = read_walk_csv(path)
            problems = []
            if head.get("order_seed") != str(int(CFG["order_seed"])):
                problems.append(f"order_seed {head.get('order_seed')!r}")
            if head.get("repeats") != str(ctx.p["repeats"]):
                problems.append(f"repeats {head.get('repeats')!r}")
            if head.get("power") != "ac":
                raise Incomplete(f"BLOCKED: {mesh}: power {head.get('power')!r}; the timing needs AC power")
            if problems:
                raise fc.StepFailed(f"{mesh}: walk.csv header: " + "; ".join(problems))
            views = list(range(int(ctx.out["views"][mesh]["eval_views"])))
            names = arm_names(seeds)
            seen = {(int(r["view"]), r["arm"]) for r in rows}
            if len(rows) != len(views) * len(names) or len(seen) != len(rows):
                raise fc.StepFailed(f"{mesh}: {len(rows)} rows, expected {len(views)} views x {len(names)} arms")
            if any(int(r["missed_groups"]) != 0 for r in rows):
                raise fc.StepFailed(f"{mesh}: an arm dropped a group the hierarchical walk keeps (a walk bug)")
            by = {(int(r["view"]), r["arm"]): r for r in rows}
            for s in seeds:
                learned = [by[(v, f"net_seed{s}")] for v in views]
                exact = [by[(v, "exact")] for v in views]
                if sum(int(r["prob_accepts"]) for r in learned) == 0:
                    raise Incomplete(f"BLOCKED: degenerate learned output on {mesh} seed {s}: the probability early stop "
                                     "accepted no node on any evaluated view")
                if all(int(a["box_tests"]) == int(b["box_tests"]) for a, b in zip(learned, exact)):
                    raise Incomplete(f"BLOCKED: degenerate learned output on {mesh} seed {s}: it changed no box test "
                                     "beyond the exact early stop on any evaluated view")
            timed[mesh] = {"walk": path.relative_to(ctx.root).as_posix(), "header": head, "arms": names}
            print(f"  {mesh}: {len(views)} views x {len(names)} arms timed, the learned arms decide")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool's CPU walk timing (hier, hier_b, exact, dist, net per seed), checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        names = arm_names(seeds)
        nets = [f"net_seed{s}" for s in seeds]
        plus = [f"net_seed{s}_plus" for s in seeds]  # learned walk + its inference, per view (reported line)
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            views = list(range(ids.size))
            _, rows = read_walk_csv(ctx.root / ctx.out["timed"][mesh]["walk"])
            by = {(int(r["view"]), r["arm"]): r for r in rows}
            sums[mesh] = {}
            for a in names:
                vals = [float(by[(v, a)]["cpu_ns_median"]) for v in views]
                sums[mesh][a] = P.direction_sums(vals, views, ids)
            for s in seeds:
                inf = ctx.out["probs"][mesh][str(s)]["inference_ns"]
                vals = [float(by[(v, f"net_seed{s}")]["cpu_ns_median"]) + float(inf[v]) for v in views]
                sums[mesh][f"net_seed{s}_plus"] = P.direction_sums(vals, views, ids)
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "cpu_ns_exact": float(np.mean([float(by[(v, "exact")]["cpu_ns_median"]) for v in views])),
                              "cpu_ns_hier": float(np.mean([float(by[(v, "hier")]["cpu_ns_median"]) for v in views])),
                              "box_tests_hier": float(np.mean([int(by[(v, "hier")]["box_tests"]) for v in views])),
                              "box_tests_exact": float(np.mean([int(by[(v, "exact")]["box_tests"]) for v in views])),
                              "box_tests_net": {a: float(np.mean([int(by[(v, a)]["box_tests"]) for v in views])) for a in nets},
                              "extra_groups_net": {a: float(np.mean([int(by[(v, a)]["extra_groups"]) for v in views]))
                                                   for a in nets},
                              "extra_groups_max_net": {a: int(max(int(by[(v, a)]["extra_groups"]) for v in views))
                                                       for a in nets},
                              "extra_groups_dist": float(np.mean([int(by[(v, "dist")]["extra_groups"]) for v in views])),
                              "prob_accepts_dist": float(np.mean([int(by[(v, "dist")]["prob_accepts"]) for v in views])),
                              "onnx_ms_per_view": {str(s): ctx.out["probs"][mesh][str(s)]["onnx_ms_per_view"] for s in seeds},
                              "exact_share_eval": ctx.out["views"][mesh]["exact_share_eval"],
                              "inside_share": {k: ctx.out["views"][mesh][f"inside_share_{k}"]
                                               for k in ("train", "calib", "eval")}}
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den_arm: str,
                   meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: num[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        problems: List[str] = []
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["hier_b"] for m in meshes}, {m: sums[m]["hier"] for m in meshes},
                                       draws, level, limit, half)
            vs_exact = pooled(sums, nets, "exact", meshes)
            vs_hier = pooled(sums, nets, "hier", meshes)
            units[unit] = {"meshes": meshes, "control": control, "vs_exact": vs_exact, "vs_hier": vs_hier,
                           "reported": {"exact_vs_hier": pooled(sums, ["exact"], "hier", meshes),
                                        "dist_vs_exact": pooled(sums, ["dist"], "exact", meshes),
                                        "plus_vs_exact": pooled(sums, plus, "exact", meshes)}}
            ctx.metrics[f"median_ratio_vs_exact_{unit}"] = round(float(vs_exact["median"]), 9)
            ctx.metrics[f"median_ratio_vs_hier_{unit}"] = round(float(vs_hier["median"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            ctx.metrics[f"median_ratio_plus_vs_exact_{unit}"] = round(float(units[unit]["reported"]["plus_vs_exact"]["median"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / exact {_f(vs_exact['median'])} (CI upper "
                  f"{_f(vs_exact['ci_upper'])}), learned / hierarchical {_f(vs_hier['median'])} (CI upper "
                  f"{_f(vs_hier['ci_upper'])}), learned + inference / exact "
                  f"{_f(units[unit]['reported']['plus_vs_exact']['median'])}, pooled A/A {_f(control['median'])} "
                  f"half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed medians of the learned early stop "
                                       "against the exact and the hierarchical walk, the reported learned + inference line")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        marks: Dict[str, List[str]] = {}
        for unit, u in units.items():
            vals = [u["vs_exact"]["median"], u["vs_exact"]["ci_upper"], u["vs_hier"]["median"], u["vs_hier"]["ci_upper"]]
            if not all(np.isfinite(v) for v in vals):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_exact": u["vs_exact"]["median"],
                         "ci_upper_vs_exact": u["vs_exact"]["ci_upper"], "median_ratio_vs_hier": u["vs_hier"]["median"],
                         "ci_upper_vs_hier": u["vs_hier"]["ci_upper"]})
            marks[unit] = Q.unearned_flags(u["reported"]["plus_vs_exact"]["median"], u["vs_exact"]["median"],
                                           u["reported"]["dist_vs_exact"]["median"])
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        unearned = {k: v for k, v in marks.items() if v}
        if result.verdict == "PASS" and unearned:
            text = "; ".join(f"{k}: {' and '.join(v)}" for k, v in unearned.items())
            result = dataclasses.replace(result, detail=result.detail + f"; PASS UNEARNED ({text})")
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / exact (pooled, worst seed) | CI upper | learned / hierarchical | CI upper | "
                 "A/A | A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            c = u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(u['vs_exact']['median'])} | "
                         f"{_f(u['vs_exact']['ci_upper'])} | {_f(u['vs_hier']['median'])} | "
                         f"{_f(u['vs_hier']['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared direction indices resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {CFG['order_seed']}, "
                  f"{CFG['walks']} walks per sample, {CFG['warmup']} warm-up and {ctx.p['repeats']} timed rounds.", "",
                  "## Per tier, reported with the gate (never gated)", "",
                  "| tier | exact early stop / hierarchical | learned + inference / exact | distance rule / exact | marks |",
                  "|---|---:|---:|---:|---|"]
        for unit, u in units.items():
            mark = ", ".join(marks[unit]) if marks[unit] else "none"
            lines.append(f"| {unit} | {_f(u['reported']['exact_vs_hier']['median'])} | "
                         f"{_f(u['reported']['plus_vs_exact']['median'])} | {_f(u['reported']['dist_vs_exact']['median'])} | "
                         f"{mark} |")
        lines += ["", "Marks: 'saving' = the learned walk plus its inference is not faster than the exact early stop; "
                  "'ablation' = the distance rule is at least as fast as the learned walk. A PASS with a mark is unearned.", "",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | exact walk tests (share of nodes) | box tests exact | box tests learned (mean) | "
                  "extra kept groups learned (mean) | extra kept groups learned (per-view max) | extra kept groups "
                  "distance rule (mean) | distance rule prob accepts (mean) | inside share train / calibration / evaluated | ONNX ms per view (mean) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|"]
        for m, s in per_mesh.items():
            nets_boxes = float(np.mean(list(s["box_tests_net"].values())))
            nets_extra = float(np.mean(list(s["extra_groups_net"].values())))
            extra_max = int(max(s["extra_groups_max_net"].values()))
            onnx = float(np.mean(list(s["onnx_ms_per_view"].values())))
            ins = s["inside_share"]
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {100.0 * s['exact_share_eval']:.1f} % | "
                         f"{s['box_tests_exact']:.1f} | {nets_boxes:.1f} | {nets_extra:.2f} | {extra_max} | "
                         f"{s['extra_groups_dist']:.2f} | {s['prob_accepts_dist']:.1f} | {ins['train']:.3f} / {ins['calib']:.3f} / {ins['eval']:.3f} | "
                         f"{onnx:.4f} |")
        lines += ["", "## What this does not say", "",
                  "- The walk is timed hot: one view's walks repeated back to back, the tree in cache, no other work between.",
                  "- The walk is CPU only; no draw is timed here, so the gain is the test cost, not the frame time.",
                  "- Extra kept groups are overdraw on the learned early stop; they are reported, never gated.",
                  "- The tree is built once per mesh; a moving object needs a new tree or a refit (not measured here).",
                  "- Inference is timed one view per call on the CPU (ONNX, one thread); the reported line adds it to the walk.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("" if not unearned else " (PASS UNEARNED: " + json.dumps(unearned) + ")")
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier), with the "
                                         "unearned marks")


PARAMS = Params(
    # The digests of this idea's pinned files are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values())]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), views_stage(), train_stage(), probs_stage(), timing_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
