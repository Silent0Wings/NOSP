"""
Idea 126 - free-view predictive cell masks with a bucket fallback: a camera that moves freely (position and rotation) over one
mesh split into cells; a small network reads the pose and predicts a keep mask per cell; a bucket fallback (K view buckets, a
precomputed range list each) answers at once; the network runs ON THE GPU (a compute shader, the weights in a GPU buffer)
for the motion-predicted pose, its mask stays on the GPU and the draw reads GPU-built indirect commands. Per size tier of idea 95, on idea 96's 9 merged meshes, the predictive arm's pooled per-frame cost against
back-face culling at the camera (max of CPU and GPU per frame).
Plan: .ignore/implementation/plan_free_view_predictive_masks.md (sections 2 to 4). The gate is declared 2026-11-15 (owner_decisions
item 40; the A/A half-width limit is 1 %).

How the reuse works. Idea 96's and 95's finished runs are read (state.json, the groups.csv files), never re-run. Idea 93's
pooled_core (P: the pooled median with its joint CI, the A/A control), idea 96's tiers_core (Z: the size tiers, the quick pair,
the tier shortfalls) and idea 100's node_core (NODE: build_tree, the tree over idea 79's groups) are loaded by path under private
names; nothing of theirs is rebound or edited. This idea trains its OWN networks (position and rotation inputs).

    source      the pins (code, state.json, groups.csv, the reused modules' code); idea 96's inputs and idea 95's prepare, read
    tool        this idea's tool at its pin, then --self-check
    tree        per mesh: idea 100's build_tree over idea 79's groups (tree.csv), the removable flags, the leaf order (cells in
                tree order), and the triangle order from the tool's tree mode
    poses       per mesh: training and calibration poses (split_free_poses), 8 free-view paths (split_free_paths), all written
    labels      per mesh: the tool's labels mode for the training and calibration poses (visible cells per pose)
    buckets     per mesh: K = 64 view buckets (train_buckets), each bucket's mask (bucket_masks), the range lists in tree order,
                the bucket centres for the nearest lookup, and the constant mask
    train       per mesh and seed: the MLP (train_mask_net, on the GPU), its ONNX file and its weights file for the tool's GPU
                network, tau on the calibration poses (choose_tau, floor 1e-4)
    guard       network-must-decide on the calibration poses, every mesh and seed collected first, then BLOCKED if any fails;
                then the tool's netcheck: the GPU shader's probabilities against ONNX Runtime and torch on the same poses
    estimate    full mode only: a short probe of the tool on every mesh (same arms and networks, a few frames per path), scaled
                by meshes x arms x paths x frames x rounds and printed per mesh; over 6 h is INCOMPLETE
    timing      per mesh: the tool's time mode (interleaved arms, 512 draws per timer query, the network's compute passes in
                their own query, the phase profile pass)
    score       per tier: the pooled A/A control, the worst-seed predictive gate with its joint CI, and the reported arms
    summary     the gate (GateSpec, one row per tier), the unearned marks, the failure breakdown, gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import functools
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, List

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import free_view_core as Q  # noqa: E402  (this idea's gate, poses, paths, masks, tau, guard, phases, checks)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import cpu_network_guard, network_device, refuse_cpu_training_env  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "free_view.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name. A pin mismatch is not an import error (--list and --describe-gate
    still work): the source stage, which runs first, ends the run on it."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module  # before exec: dataclasses look their module up by name
        spec.loader.exec_module(module)
    return sys.modules[name]


P = _load("idea93_pooled_core", CFG["pooled_core"])   # idea 93's pooled_core: pooled_median_ci, pooled_control
Z = _load("idea95_size_core", CFG["tiers_core"])      # idea 95's size_core (as idea 96 uses it): TIERS, QUICK_TIER, group_names, tier_shortfalls
NODE = _load("idea100_node_core", CFG["node_core"])   # idea 100's node_core: build_tree (the tree; not its networks)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
ARMS_FIXED = (Q.BACKFACE, Q.BACKFACE_B, Q.BUCKET_ARM, Q.CONSTANT_ARM, Q.ORACLE_ARM)


def _rel(ctx: Context, path: Any) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Any) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def _pinned_paths() -> List[str]:
    """Every file the run reads and pins: this idea's code and the config's pins, the tool, the source state files and the
    groups files of both modes, and the reused modules."""
    out: List[str] = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        out += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json"] + list(run["group_pins"])
    return out


def _digests() -> Dict[str, str]:
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in _pinned_paths()}


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE: the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/free_view.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def guarded(fn: Any) -> Any:
    """A stage body: bad input files and shapes end the run as ERROR (StepFailed) with the reason, not as a crash."""
    @functools.wraps(fn)
    def inner(ctx: Context):
        try:
            return fn(ctx)
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise fc.StepFailed(f"{type(exc).__name__}: {exc}") from exc
    return inner


def _mesh_args(ctx: Context, m: str) -> List[str]:
    return [str(a) for a in ctx.out["meshes"][m]["mesh_args"]]


# -- stages ---------------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run (inputs) and idea 95's (prepare) of the same mode, read: every pinned file checked, then the
    outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], state96: run["state_sha256"], state95: run["idea95_state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        if "inputs" not in st96:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks the inputs stage")
        if "prepare" not in st95:
            raise Incomplete(f"idea 95's {ctx.mode} run lacks the prepare stage")
        inputs96 = st96["inputs"]["outputs"]
        order = list(inputs96["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        meshes = {m: {k: inputs96["meshes"][m][k] for k in ("triangles", "tier", "fovy", "rig_centre", "distances",
                                                            "mesh_args")} for m in order}
        prep_all = st95["prepare"]["outputs"]["meshes"]
        prep = {m: {"unit_radius": float(prep_all[m]["unit_radius"]), "cap_min_y": float(prep_all[m]["cap_min_y"]),
                    "covering_radius_rad": float(prep_all[m]["topology"]["covering_radius_rad"]),
                    "groups": _repo_rel(fc.REPO / run["idea95_root"] / prep_all[m]["dir"] / "groups.csv")} for m in order}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes, their inputs and idea 95's prepare pinned")
        return {"meshes": meshes, "order": order, "prep": prep}
    return Stage("source", guarded(fn), "the pins, idea 96's inputs and idea 95's prepare, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/126_free_view_predictive_masks/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/free_view.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Per mesh: idea 100's build_tree over idea 79's group centroids (tree.csv, breadth-first), the removable flags, the leaf
    order (cells in tree order) and the triangle order the tool's tree mode writes."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            groups_abs = fc.REPO / ctx.out["prep"][m]["groups"]
            removable, centroid, triangles = Q.read_groups(groups_abs)
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            tree_csv = Q.write_tree_csv(folder / "tree.csv", tree.left, tree.right, tree.group)
            removable_path = folder / "removable.bin"
            removable_path.write_bytes(np.ascontiguousarray(removable, np.uint8).tobytes())
            order = Q.leaf_order(tree.left, tree.right, tree.group)
            order_path = folder / "leaf_order.bin"
            order_path.write_bytes(np.ascontiguousarray(order, "<u4").tobytes())
            prefix = folder / "tree"
            # [ambigious] [need revision]: the plan's interface has no tree mode; the triangle order needs the triangle-to-group
            # map, which only the tool has. The tree is tree.csv (the tool reads text; the plan says tree.npz, which C++ cannot read).
            fc.run([TOOL, *_mesh_args(ctx, m), "--mode", "tree", "--groups", str(groups_abs), "--tree", str(tree_csv),
                    "--out", str(prefix)], log=folder / "tree_tool.log")
            tri_path = Path(f"{prefix}_tri_order.bin")
            if not tri_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {tri_path.name}")
            out[m] = {"tree": _rel(ctx, tree_csv), "removable": _rel(ctx, removable_path), "leaf_order": _rel(ctx, order_path),
                      "tri_order": _rel(ctx, tri_path), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0]),
                      "removable_share": float(removable.mean())}
            print(f"  {m}: {out[m]['groups']} groups, {out[m]['nodes']} tree nodes, removable {out[m]['removable_share']:.3f}")
        return {"trees": out}
    return Stage("tree", guarded(fn), "per mesh: idea 100's tree over idea 79's groups, the removable flags, the tree-order leaves "
                                      "and the tool's triangle order")


def poses_stage() -> Stage:
    """Per mesh: training and calibration poses (positions on idea 95's shells, view directions within 45 degrees of the rig
    centre) and the free-view camera paths; each seed is the config's seed plus the mesh's index."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for idx, m in enumerate(ctx.out["order"]):
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            train, cal = Q.split_free_poses(info["rig_centre"], info["distances"], prep["cap_min_y"],
                                            int(CFG["pose_seed"]) + idx, int(ctx.p["train_poses"]), int(ctx.p["cal_poses"]))
            train_csv = Q.write_poses(folder / "poses_train.csv", train)
            cal_csv = Q.write_poses(folder / "poses_cal.csv", cal)
            rows = Q.split_free_paths(info["rig_centre"], info["distances"], prep["cap_min_y"], int(CFG["path_seed"]) + idx,
                                      orbit_step_rad=float(CFG["orbit_step_rad"]),
                                      rotation_step_rad=float(CFG["rotation_step_rad"]),
                                      pitch_max_deg=float(CFG["pitch_max_deg"]), paths=int(ctx.p["paths"]),
                                      frames=int(ctx.p["frames"]))
            paths_csv = Q.write_paths(folder / "paths.csv", rows)
            out[m] = {"train": _rel(ctx, train_csv), "cal": _rel(ctx, cal_csv), "paths": _rel(ctx, paths_csv),
                      "train_count": int(train.shape[0]), "cal_count": int(cal.shape[0]), "path_rows": int(rows.shape[0])}
            print(f"  {m}: {train.shape[0]} training and {cal.shape[0]} calibration poses, {ctx.p['paths']} paths of "
                  f"{ctx.p['frames']} frames")
        return {"poses": out}
    return Stage("poses", guarded(fn), "per mesh: training and calibration poses and the free-view paths (seeds from the config)")


def labels_stage() -> Stage:
    """Per mesh and pose set: the tool's labels mode (one cell-ID render per pose, back faces as in the baseline); the header
    must match the poses and the cells, and the bits file must hold exactly poses x cells bytes."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree_rec = ctx.out["trees"][m]
            groups_abs = fc.REPO / ctx.out["prep"][m]["groups"]
            cells = int(tree_rec["groups"])
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            out[m] = {"cells": cells}
            for name in ("train", "cal"):
                count = int(ctx.out["poses"][m][f"{name}_count"])
                prefix = folder / name
                # [ambigious] [need revision]: --width, --height and --fovy (the baseline camera) are not in the plan's labels line.
                fc.run([TOOL, *_mesh_args(ctx, m), "--mode", "labels", "--groups", str(groups_abs),
                        "--tree", str(ctx.root / tree_rec["tree"]), "--tri-order", str(ctx.root / tree_rec["tri_order"]),
                        "--poses", str(ctx.root / ctx.out["poses"][m][name]), "--out", str(prefix),
                        "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])),
                        "--fovy", _num(info["fovy"])], log=folder / f"{name}_tool.log")
                hdr = Q.read_labels_header(folder / f"{name}_labels_header.txt")
                if int(hdr.get("poses", -1)) != count or int(hdr.get("cells", -1)) != cells:
                    raise fc.StepFailed(f"{m} {name}: the labels header says poses {hdr.get('poses')} cells {hdr.get('cells')}, "
                                        f"expected {count} and {cells}")
                Q.read_bits(folder / f"{name}_labels.bin", count, cells)
                out[m][name] = _rel(ctx, folder / f"{name}_labels.bin")
            print(f"  {m}: labels for {ctx.out['poses'][m]['train_count']} training and "
                  f"{ctx.out['poses'][m]['cal_count']} calibration poses, {cells} cells")
        return {"labels": out}
    return Stage("labels", guarded(fn), "per mesh: the tool's labels mode for the training and calibration poses (visible cells)")


def buckets_stage() -> Stage:
    """Per mesh: K view buckets over the training poses (train_buckets), each bucket's mask (the union of its poses' visible
    cells, non-removable always drawn) and its range list in tree order; the bucket centres; the constant mask."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        k = int(CFG["k_buckets"])
        for m in ctx.out["order"]:
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            tree_rec = ctx.out["trees"][m]
            cells = int(tree_rec["groups"])
            removable = Q.read_u8_mask(ctx.root / tree_rec["removable"], cells)
            order = Q.read_u32(ctx.root / tree_rec["leaf_order"], cells)
            train = Q.read_poses(ctx.root / ctx.out["poses"][m]["train"])
            visible = Q.read_bits(ctx.root / ctx.out["labels"][m]["train"], train.shape[0], cells)
            feats = Q.bucket_features(train, info["rig_centre"], prep["unit_radius"])
            assign, centres = Q.train_buckets(feats, k, int(CFG["bucket_seed"]))
            masks = Q.bucket_masks(visible, assign, k, removable)
            constant = Q.constant_mask(visible, removable, float(CFG["constant_keep_share"]))
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            buckets_path = folder / "buckets.bin"
            buckets_path.write_bytes(np.ascontiguousarray(masks, np.uint8).tobytes())
            ranges_path = folder / "bucket_ranges.bin"
            ranges_path.write_bytes(Q.bucket_range_bytes(masks, order))
            counts = np.bincount(assign, minlength=k)
            centres_path = Q.write_buckets_csv(folder / "buckets.csv", centres, counts, masks.sum(axis=1))
            constant_path = folder / "constant.bin"
            constant_path.write_bytes(Q.mask_bytes(constant, cells))
            out[m] = {"buckets": _rel(ctx, buckets_path), "bucket_ranges": _rel(ctx, ranges_path),
                      "bucket_centres": _rel(ctx, centres_path), "constant": _rel(ctx, constant_path), "cells": cells,
                      "empty_buckets": int((counts == 0).sum()), "bucket_drawn_share": float(masks.mean()),
                      "constant_drawn_share": float(constant.mean())}
            print(f"  {m}: {k} buckets ({out[m]['empty_buckets']} empty), bucket draws {out[m]['bucket_drawn_share']:.3f}, "
                  f"constant {out[m]['constant_drawn_share']:.3f}")
        return {"buckets": out}
    return Stage("buckets", guarded(fn), "per mesh: K view buckets, their masks and tree-order range lists, centres, constant mask")


def train_stage() -> Stage:
    """Per mesh and seed: the MLP on the training poses, its ONNX file, its weights file (what the tool uploads to the GPU for
    the draw-time network), and tau on the calibration poses (the largest tau with a hole share within the budget, never below
    the floor). Trained on the GPU (free_view_core.train_mask_net); the device,
    the GPU name, the torch build, the precision and the training seconds of each network are recorded. No gate time here."""
    def fn(ctx: Context):
        network_device("train")  # CUDA only (owner rule 2026-11-18)
        out: Dict[str, Any] = {}
        device: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            cells = int(ctx.out["trees"][m]["groups"])
            removable = Q.read_u8_mask(ctx.root / ctx.out["trees"][m]["removable"], cells)
            train = Q.read_poses(ctx.root / ctx.out["poses"][m]["train"])
            cal = Q.read_poses(ctx.root / ctx.out["poses"][m]["cal"])
            f_train = Q.pose_features(train, info["rig_centre"], prep["unit_radius"])
            f_cal = Q.pose_features(cal, info["rig_centre"], prep["unit_radius"])
            y_train = Q.read_bits(ctx.root / ctx.out["labels"][m]["train"], train.shape[0], cells)
            y_cal = Q.read_bits(ctx.root / ctx.out["labels"][m]["cal"], cal.shape[0], cells)
            out[m] = {}
            for s in ctx.p["seeds"]:
                folder = ctx.stage_dir / m / f"seed{int(s)}"
                rec = Q.train_mask_net(f_train, y_train.astype(np.uint8), f_cal, seed=int(s), cfg=CFG["train"], out_dir=folder)
                keep = Q.read_f32_matrix(rec["keep_cal"], cal.shape[0], cells)
                tau = Q.choose_tau(keep, y_cal, removable, budget=float(CFG["hole_budget"]), floor=float(CFG["tau_floor"]))
                tau_path = folder / "tau.json"
                tau_path.write_text(json.dumps({**tau, "budget": CFG["hole_budget"], "floor": CFG["tau_floor"],
                                                "calibration_poses": int(cal.shape[0])}, indent=1), encoding="utf-8")
                out[m][str(int(s))] = {"onnx": _rel(ctx, rec["onnx"]), "weights": _rel(ctx, rec["weights"]),
                                       "keep_cal": _rel(ctx, rec["keep_cal"]),
                                       "tau_json": _rel(ctx, tau_path), "tau": float(tau["tau"]),
                                       "hole_share": float(tau["hole_share"]), "budget_met": bool(tau["budget_met"]),
                                       "best_step": int(rec["best_step"]), "val_loss": float(rec["val_loss"]),
                                       "epochs_run": int(rec["epochs_run"]), "torch_version": str(rec["torch_version"]),
                                       "device": str(rec["device"]), "device_name": str(rec["device_name"]),
                                       "torch_build": str(rec["torch_build"]), "cpu_fallback": bool(rec["cpu_fallback"]),
                                       "precision": str(rec["precision"]), "train_seconds": float(rec["train_seconds"])}
                device = {k: out[m][str(int(s))][k] for k in ("device", "device_name", "torch_build", "cpu_fallback",
                                                              "precision")}
                print(f"  {m} seed {s}: tau {tau['tau']:.6g}, hole share {tau['hole_share']:.5f} "
                      f"(budget met: {tau['budget_met']}), best epoch {rec['best_step']}, "
                      f"{rec['train_seconds']:.2f} s on {rec['device']}")
        return {"nets": out, "train_device": device}
    return Stage("train", guarded(fn), "per mesh and seed: the MLP, its ONNX and GPU weights files, and tau on the calibration "
                                       "poses (floor 1e-4)")


def _netcheck(ctx: Context, m: str, seed: str, rec: Dict[str, Any], removable: np.ndarray, count: int, cells: int,
              folder: Path) -> Dict[str, Any]:
    """The tool's netcheck for one network: the GPU shader's probabilities on the calibration poses against ONNX Runtime (in
    the tool, on the CPU, untimed) and against torch's (keep_cal.bin, here). The masks are compared as the frame uses them
    (tau, non-removable cells always kept). A probability difference above the tolerance is an ERROR."""
    info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
    tol = float(CFG["netcheck_tolerance"])
    prefix = folder / f"netcheck_{m}_seed{seed}"
    proc = fc.run([TOOL, "--mode", "netcheck", "--weights", str(ctx.root / rec["weights"]), "--onnx", str(ctx.root / rec["onnx"]),
                   "--poses", str(ctx.root / ctx.out["poses"][m]["cal"]), "--tau", repr(float(rec["tau"])),
                   "--target", ",".join(_num(v) for v in info["rig_centre"]), "--unit-radius", _num(prep["unit_radius"]),
                   "--max-diff", repr(tol), "--out", str(prefix)], log=folder / f"netcheck_{m}_seed{seed}.log", ok_codes=(0, 1))
    report = Q.read_netcheck(f"{prefix}_netcheck.txt")
    if report["poses"] != count or report["cells"] != cells:
        raise fc.StepFailed(f"{m} seed {seed}: the netcheck ran {report['poses']} poses x {report['cells']} cells, expected "
                            f"{count} x {cells}")
    gpu = Q.read_f32_matrix(f"{prefix}_gpu_probs.bin", count, cells)
    torch_keep = Q.read_f32_matrix(ctx.root / rec["keep_cal"], count, cells)
    torch_diff = float(np.abs(gpu - torch_keep).max())
    gpu_mask = (gpu >= rec["tau"]) | ~removable[None, :]
    torch_mask = (torch_keep >= rec["tau"]) | ~removable[None, :]
    out = {"tolerance": tol, "max_abs_diff_onnx": report["max_abs_diff_onnx"], "max_abs_diff_torch": torch_diff,
           "max_abs_diff_cpu_ref": report["max_abs_diff_cpu_ref"], "mask_cells_differ_onnx": report["mask_cells_differ_onnx"],
           "mask_cells_differ_torch": int((gpu_mask != torch_mask).sum()), "mask_cells_total": int(count * cells),
           "gpu_infer_ns": report["gpu_infer_ns"], "cpu_submit_ns": report["cpu_submit_ns"], "tool_exit": proc.returncode}
    worst = max(out["max_abs_diff_onnx"], torch_diff, out["max_abs_diff_cpu_ref"])
    if proc.returncode != 0 or worst > tol:
        raise fc.StepFailed(f"{m} seed {seed}: the GPU network differs from ONNX / torch by {worst:.3g} (tolerance {tol:g})")
    return out


def guard_stage() -> Stage:
    """Network-must-decide on the calibration poses, before any timing: every mesh and seed is checked and written to
    guard_report.json first; then the run ends BLOCKED (INCOMPLETE) with all the reasons if any check fails. Then the GPU
    network of every mesh and seed is checked equal to its ONNX file and to torch on the same poses (the tool's netcheck)."""
    def fn(ctx: Context):
        network_device("guard")  # CUDA only (owner rule 2026-11-18)
        report: Dict[str, Any] = {}
        problems: List[str] = []
        for m in ctx.out["order"]:
            cells = int(ctx.out["trees"][m]["groups"])
            removable = Q.read_u8_mask(ctx.root / ctx.out["trees"][m]["removable"], cells)
            count = int(ctx.out["poses"][m]["cal_count"])
            report[m] = {}
            for s, rec in ctx.out["nets"][m].items():
                keep = Q.read_f32_matrix(ctx.root / rec["keep_cal"], count, cells)
                # The guard reads the trained torch model's probabilities; the netcheck below shows that the GPU network and
                # the ONNX file give the same ones.
                masks = (keep >= rec["tau"]) | ~removable[None, :]
                reasons = Q.network_problems(masks, removable)
                report[m][s] = {"tau": rec["tau"], "kept_share": float(masks.mean()), "problems": reasons}
                problems += [f"{m} seed {s}: {r}" for r in reasons]
        path = ctx.stage_dir / "guard_report.json"
        path.write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(f"  guard: {sum(len(v) for v in report.values())} mesh x seed checks, {len(problems)} problems")
        if problems:
            raise Incomplete("BLOCKED: the network decides nothing on the calibration poses: " + "; ".join(problems))
        differ, total, worst, infer_ns = 0, 0, 0.0, []
        for m in ctx.out["order"]:
            cells = int(ctx.out["trees"][m]["groups"])
            removable = Q.read_u8_mask(ctx.root / ctx.out["trees"][m]["removable"], cells)
            count = int(ctx.out["poses"][m]["cal_count"])
            for s, rec in ctx.out["nets"][m].items():
                check = _netcheck(ctx, m, str(s), rec, removable, count, cells, ctx.stage_dir)
                report[m][s]["netcheck"] = check
                differ += check["mask_cells_differ_onnx"]
                total += check["mask_cells_total"]
                worst = max(worst, check["max_abs_diff_onnx"], check["max_abs_diff_torch"])
                infer_ns.append(check["gpu_infer_ns"])
                print(f"  {m} seed {s}: GPU against ONNX {check['max_abs_diff_onnx']:.3g}, against torch "
                      f"{check['max_abs_diff_torch']:.3g}; mask cells that differ: {check['mask_cells_differ_onnx']} (ONNX), "
                      f"{check['mask_cells_differ_torch']} (torch) of {check['mask_cells_total']}; GPU inference "
                      f"{check['gpu_infer_ns']} ns")
        path.write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(f"  netcheck: largest probability difference {worst:.3g} (tolerance {float(CFG['netcheck_tolerance']):g}), "
              f"{differ} of {total} mask cells differ from ONNX, GPU inference {min(infer_ns)} to {max(infer_ns)} ns")
        return {"guard_report": _rel(ctx, path), "netcheck": {"max_abs_diff": worst, "mask_cells_differ_onnx": differ,
                                                              "mask_cells_total": total}}
    return Stage("guard", guarded(fn), "network-must-decide on the calibration poses, every mesh and seed, before any timing; "
                                       "then the GPU network against ONNX and torch (netcheck)")


def estimate_stage() -> Stage:
    """Full mode only. The honest estimate: a short probe of the tool on EVERY mesh of this run (the same arms, networks and
    settings; the first frames of every path; no warm-up, one kept round and the profile pass), scaled by the timed units
    (arms x paths x frames x rounds, the rounds being warm-up + kept + the profile pass) and printed per mesh. The quick run's
    seconds per unit are printed beside it as a lower bound only: its mesh is far smaller, and a unit's seconds grow with the
    triangles (the 2026-11-17 run was estimated at 0.71 h that way and its first mesh alone took 14 minutes). Over the budget
    ends the run INCOMPLETE, BLOCKED, with the estimate named. A quick run has no estimate."""
    def fn(ctx: Context):
        if ctx.mode != "full":
            return {"estimate_hours": None, "note": "quick run: no estimate"}
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        paths, frames = int(ctx.p["paths"]), int(ctx.p["frames"])
        rounds = Q.timing_rounds(int(CFG["warmup"]), int(ctx.p["repeats"]))
        probe_per_path = min(int(CFG["estimate_probe_frames"]), frames)
        units_mesh = Q.timing_units(1, len(arms), rounds, paths, frames)
        print(f"  estimate: per mesh {len(arms)} arms x {paths} paths x {frames} frames x {rounds} rounds "
              f"({CFG['warmup']} warm-up + {ctx.p['repeats']} kept + 1 profile) = {units_mesh} timed units; "
              f"{len(ctx.out['order'])} meshes")
        per_mesh: Dict[str, Any] = {}
        total = 0.0
        for m in ctx.out["order"]:
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            probe_paths = folder / "probe_paths.csv"
            probe_frames = Q.write_probe_paths(ctx.root / ctx.out["poses"][m]["paths"], probe_paths, probe_per_path)
            prefix = folder / "probe"
            proc = fc.run(_time_args(ctx, m, prefix, seeds, arms, 1, warmup=0, paths_file=probe_paths),
                          log=folder / "probe_tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            header, _ = Q.read_frames(Path(f"{prefix}_frames.csv"))
            est = Q.estimate_mesh_seconds(header, probe_frames, paths * frames, rounds)
            per_mesh[m] = {**est, "triangles": int(header["triangles"]), "cells": int(header["cells"]),
                           "probe_frames": probe_frames, "probe_seconds": float(header["seconds"]), "units": units_mesh}
            total += est["seconds"]
            print(f"  {m}: {header['triangles']} triangles, {header['cells']} cells: about {est['seconds'] / 60.0:.1f} min "
                  f"(timed loop {est['loop_seconds'] / 60.0:.1f}, labels {est['label_seconds'] / 60.0:.1f}, load "
                  f"{est['load_seconds'] / 60.0:.1f}); probe {probe_frames} frames in {float(header['seconds']):.1f} s")
        hours = total / 3600.0
        full_units = units_mesh * len(ctx.out["order"])
        print(f"  estimate: {full_units} timed units over {len(ctx.out['order'])} meshes: about {hours:.2f} h "
              f"(budget {float(CFG['budget_hours']):g} h)")
        quick: Dict[str, Any] = {}
        measured_path = fc.output_root(IDEA, "quick") / "state.json"
        try:
            stages = json.loads(measured_path.read_text(encoding="utf-8")).get("stages", {})
            data = json.loads((fc.output_root(IDEA, "quick") / stages["timing"]["outputs"]["measured"]).read_text(encoding="utf-8"))
            if "rounds" in data:  # written by this version: its units count every round
                seconds, units = Q.read_quick_measured(fc.output_root(IDEA, "quick") / stages["timing"]["outputs"]["measured"])
                quick = {"quick_seconds": seconds, "quick_units": units,
                         "quick_scaled_hours": Q.estimate_hours(seconds, units, full_units),
                         "quick_triangles": data.get("triangles")}
                print(f"  for reference, the quick run's {seconds:.0f} s for {units} units scaled by units alone: "
                      f"{quick['quick_scaled_hours']:.2f} h (a lower bound: its mesh has {data.get('triangles')} triangles)")
        except (OSError, KeyError, ValueError):
            quick = {}
        problem = Q.budget_problem(hours, float(CFG["budget_hours"]))
        if problem:
            raise Incomplete(problem)
        return {"estimate_hours": hours, "estimate_per_mesh": per_mesh, "full_units": full_units, **quick}
    return Stage("estimate", guarded(fn), "a probe of the tool on every mesh scaled to this run's timed units, per mesh; over "
                                          "6 h is INCOMPLETE")


def _time_args(ctx: Context, m: str, prefix: Path, seeds: List[int], arms: List[str], repeats: int, warmup: Any = None,
               paths_file: Any = None) -> List[str]:
    """The tool's time-mode line. Each --net names the network's WEIGHTS file (uploaded to the GPU, where it runs) and its
    tau. `warmup` and `paths_file` are set by the estimate's probe only. [ambigious] [need revision]: beyond the plan's list
    the line adds --tree, --bucket-centres (the nearest-bucket lookup needs the centres), --constant, --target, --unit-radius,
    --width, --height and --fovy."""
    info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
    tree_rec = ctx.out["trees"][m]
    bucket = ctx.out["buckets"][m]
    net_tokens: List[str] = []
    for s in seeds:
        rec = ctx.out["nets"][m][str(s)]
        net_tokens += ["--net", f"{Q.net_token(s)}={ctx.root / rec['weights']}:{float(rec['tau'])!r}"]
    return [str(TOOL), *_mesh_args(ctx, m), "--mode", "time", "--groups", str(fc.REPO / prep["groups"]),
            "--tree", str(ctx.root / tree_rec["tree"]), "--tri-order", str(ctx.root / tree_rec["tri_order"]),
            "--buckets", str(ctx.root / bucket["buckets"]), "--bucket-ranges", str(ctx.root / bucket["bucket_ranges"]),
            "--bucket-centres", str(ctx.root / bucket["bucket_centres"]), "--constant", str(ctx.root / bucket["constant"]),
            "--paths", str(paths_file if paths_file is not None else ctx.root / ctx.out["poses"][m]["paths"]), *net_tokens,
            "--arms", ",".join(arms), "--draws", str(int(CFG["draws"])), "--compute-reps", str(int(CFG["compute_reps"])),
            "--warmup", str(int(CFG["warmup"]) if warmup is None else int(warmup)),
            "--repeats", str(int(repeats)), "--order-seed", str(int(CFG["order_seed"])),
            "--horizon", str(int(CFG["horizon"])), "--tol-pos", _num(CFG["tol_pos"]), "--tol-deg", _num(CFG["tol_deg"]),
            "--target", ",".join(_num(v) for v in info["rig_centre"]), "--unit-radius", _num(prep["unit_radius"]),
            "--width", str(int(CFG["width"])), "--height", str(int(CFG["height"])), "--fovy", _num(info["fovy"]),
            "--out", str(prefix)]


def timing_stage() -> Stage:
    """Per mesh: the tool's time mode (every arm, interleaved rounds, 512 draws per timer query, the network's compute passes
    in their own query, power checked), then the header (the network must have run on the GPU), the renderer and CPU (BLOCKED
    if wrong), the frame rows, and the phase profile against the gated CPU time per frame (INVALID marks, reported only).
    Writes measured.json (seconds, units over every round, per mesh)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        repeats, paths, frames = int(ctx.p["repeats"]), int(ctx.p["paths"]), int(ctx.p["frames"])
        rounds = Q.timing_rounds(int(CFG["warmup"]), repeats)
        out: Dict[str, Any] = {}
        seconds, units = 0.0, 0
        per_mesh_seconds: Dict[str, float] = {}
        triangles: List[int] = []
        for m in ctx.out["order"]:
            problem = Q.disk_problem(shutil.disk_usage(ctx.stage_dir).free, float(CFG["min_free_gb"]))
            if problem:
                raise Incomplete(f"{m}: {problem}")
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "run"
            proc = fc.run(_time_args(ctx, m, prefix, seeds, arms, repeats), log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            frames_path, phases_path = Path(f"{prefix}_frames.csv"), Path(f"{prefix}_phases.csv")
            for p_ in (frames_path, phases_path):
                if not p_.is_file():
                    raise fc.StepFailed(f"{m}: the tool wrote no {p_.name} (exit {proc.returncode})")
            header, rows = Q.read_frames(frames_path)
            _, phase_rows = Q.read_phases(phases_path)
            env: List[str] = [p_ for p_ in (Q.renderer_problem(header, CFG["renderer_required"]),
                                            Q.cpu_problem(header, CFG["cpu_required"])) if p_]
            if env:
                raise Incomplete(f"BLOCKED: {m}: " + "; ".join(env))
            problems = Q.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]), repeats=repeats,
                                         draws=int(CFG["draws"]), horizon=float(CFG["horizon"]), tol_pos=float(CFG["tol_pos"]),
                                         tol_deg=float(CFG["tol_deg"]), compute_reps=int(CFG["compute_reps"]),
                                         allow_battery=bool(CFG["allow_battery"]))
            # [ambigious] [need revision]: the CPU name is read from a header line 'cpu' that the plan does not list.
            if header.get("cells") != str(int(ctx.out["trees"][m]["groups"])):
                problems.append(f"cells {header.get('cells')!r}, expected {ctx.out['trees'][m]['groups']}")
            try:
                secs = float(header["seconds"])
            except (KeyError, ValueError):
                problems.append("the header's seconds is missing or not a number")
                secs = 0.0
            problems += Q.frame_problems(rows, paths, frames, arms)
            if problems:
                raise fc.StepFailed(f"{m}: " + "; ".join(problems))
            # Both sides per frame: the profile pass's phase means against the mean of the gated rows' CPU time. (Until
            # 2026-11-18 the gated side was the SUM over the frames, so every arm read INVALID: 0/8.)
            gated = {arm: float(np.mean([r["cpu_frame_ns"] for r in rows if r["arm"] == arm])) for arm in arms}
            phase_valid = {str(r["arm"]): bool(Q.phase_consistent(r, gated[str(r["arm"])]))
                           for r in phase_rows if r["event"] == "all" and str(r["arm"]) in gated}
            seconds += secs
            per_mesh_seconds[m] = secs
            triangles.append(int(header["triangles"]))
            units += Q.timing_units(1, len(arms), rounds, paths, frames)
            out[m] = {"dir": _rel(ctx, folder), "frames": _rel(ctx, frames_path), "phases": _rel(ctx, phases_path),
                      "header": dict(header), "phase_valid": phase_valid, "rows": len(rows)}
            print(f"  {m}: {len(rows)} frame rows, {len(phase_rows)} phase rows, phase sums valid for "
                  f"{sum(phase_valid.values())}/{len(phase_valid)} arms, {secs / 60.0:.1f} min")
        measured = ctx.stage_dir / "measured.json"
        measured.write_text(json.dumps({"seconds": seconds, "units": units, "rounds": rounds, "mode": ctx.mode,
                                        "per_mesh_seconds": per_mesh_seconds, "triangles": triangles}, indent=1),
                            encoding="utf-8")
        return {"timing": out, "measured": _rel(ctx, measured)}
    return Stage("timing", guarded(fn), "per mesh: the tool's time mode (every arm interleaved, 512 draws per query, the "
                                        "network on the GPU), checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (backface_b / backface), the worst-seed predictive gate with its joint CI, and the
    reported arms (bucket-only, constant, oracle). Per frame cost = max(CPU, GPU); the predictive arm's GPU time holds its
    network's compute passes. Per path sums. Writes scores.json."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        order = list(ctx.out["order"])
        paths = int(ctx.p["paths"])
        ids = np.arange(paths, dtype=np.int64)
        draws = Q.split_bootstrap_draws(paths, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        cost: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            _, rows = Q.read_frames(ctx.root / ctx.out["timing"][m]["frames"])
            cost[m] = {}
            per_mesh[m] = {"tier": ctx.out["meshes"][m]["tier"], "triangles": ctx.out["meshes"][m]["triangles"],
                           "frame_ns_mean": {}, "holes_mean": {}, "hit_rate": {}, "bucket_share": {}}
            for arm in arms:
                sel = [r for r in rows if r["arm"] == arm]
                cost[m][arm] = Q.frame_sums(Q.frame_cost([r["cpu_frame_ns"] for r in sel], [r["gpu_ns_median"] for r in sel]),
                                            [r["path"] for r in sel], ids)
                per_mesh[m]["frame_ns_mean"][arm] = float(cost[m][arm].sum() / max(len(sel), 1))
                per_mesh[m]["holes_mean"][arm] = float(np.mean([r["holes_cells"] for r in sel]))
                per_mesh[m]["hit_rate"][arm] = float(np.mean([r["pred_hit"] for r in sel]))
                per_mesh[m]["bucket_share"][arm] = float(np.mean([r["source"] == "bucket" for r in sel]))
        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for tier in tier_names:
            meshes = [m for m in order if ctx.out["meshes"][m]["tier"] == tier]
            if not meshes:
                continue
            back = {m: cost[m][Q.BACKFACE] for m in meshes}
            control = P.pooled_control({m: cost[m][Q.BACKFACE_B] for m in meshes}, back, draws, Q.CI_LEVEL, limit, half)
            gate = P.pooled_median_ci({m: [cost[m][Q.pred_arm(s)] for s in seeds] for m in meshes}, back, draws, Q.CI_LEVEL)
            reported = {name: P.pooled_median_ci({m: [cost[m][arm]] for m in meshes}, back, draws, Q.CI_LEVEL)
                        for name, arm in (("bucket_only", Q.BUCKET_ARM), ("constant", Q.CONSTANT_ARM), ("oracle", Q.ORACLE_ARM))}
            units[tier] = {"meshes": meshes, "control": control, "gate": gate, "reported": reported}
            if control["fails"]:
                problems.append(f"{tier}: pooled A/A control failed, median {control['median']:.6f}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
            ctx.metrics[f"median_ratio_vs_backface_{tier}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_backface_{tier}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{tier}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{tier}"] = round(float(control["half_width"]), 9)
            ctx.metrics[f"bucket_ratio_vs_backface_{tier}"] = round(float(reported["bucket_only"]["median"]), 9)
            ctx.metrics[f"constant_ratio_vs_backface_{tier}"] = round(float(reported["constant"]["median"]), 9)
            ctx.metrics[f"oracle_ratio_vs_backface_{tier}"] = round(float(reported["oracle"]["median"]), 9)
            print(f"  {tier}: {len(meshes)} meshes, predictive / backface {gate['median']:.4f} (CI upper "
                  f"{gate['ci_upper']:.4f}), bucket {reported['bucket_only']['median']:.4f}, constant "
                  f"{reported['constant']['median']:.4f}, oracle {reported['oracle']['median']:.4f}, A/A {control['median']:.4f}")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps({"units": units, "per_mesh": per_mesh, "seeds": seeds, "paths": paths},
                                   indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the worst-seed predictive gate with joint CI, the "
                                       "reported arms (bucket-only, constant, oracle)")


def _breakdown(ctx: Context, scores: Dict[str, Any]) -> List[str]:
    """The failure-breakdown section (plan_failure_breakdown_standard 2.3): the phase split of each predictive arm per mesh
    (every phase column is a mean per frame of the profile pass; shares of its CPU total), the GPU time of the network's
    compute passes and of the draw, the dominant phase, and the phase check. Reported only."""
    lines = ["## Failure breakdown (plan_failure_breakdown_standard section 2.3)", "",
             "Phase split of each predictive arm from the profile pass (phases.csv, event all; every figure is a mean per frame, "
             "ns). The network runs on the GPU: `infer` is the CPU side of it (its submission), `GPU compute` its GPU time "
             "(with the draw-list pass on a hit frame), inside the gated GPU time. The share is of that arm's cpu_total_ns. The "
             "phase check is the sum of the eight CPU phases against the gated CPU time per frame (5 %).", "",
             "| mesh | arm | CPU ns per frame | lookup % | traverse % | features % | infer % | decide % | upload % | sync % | "
             "submit % | GPU compute ns per frame | GPU draw ns per frame | dominant phase | phase check |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
    for m in ctx.out["order"]:
        _, prow = Q.read_phases(ctx.root / ctx.out["timing"][m]["phases"])
        for row in prow:
            if row["event"] != "all" or not str(row["arm"]).startswith("predictive_"):
                continue
            total = float(row["cpu_total_ns"])
            share = {c: (100.0 * float(row[c]) / total if total > 0 else float("nan")) for c in Q.PHASE_SUM_COLUMNS}
            dominant = max(Q.PHASE_SUM_COLUMNS, key=lambda c: float(row[c])).replace("_ns", "")
            valid = ctx.out["timing"][m]["phase_valid"].get(str(row["arm"]), False)
            lines.append(f"| {m} | {row['arm']} | {total:.1f} | " + " | ".join(f"{share[c]:.1f}" for c in Q.PHASE_SUM_COLUMNS)
                         + f" | {float(row['gpu_compute_ns']):.1f} | {float(row['gpu_draw_ns']):.1f} | {dominant} | "
                         f"{'valid' if valid else 'INVALID'} |")
    lines += ["", "Oracle headroom (the exact mask at the true pose, untimed decision): a tier where the oracle's pooled ratio is "
              "below 1 with its CI upper end below 1 shows that a perfect decision would pass; the table in the gate section "
              "gives the figures.", "",
              "Break-even: the predictive frame passes when its max(CPU, GPU) per frame stays below the back-face arm's (per mesh "
              "means in the table below); the decision overhead must fit in that difference.", "",
              "| mesh | tier | back-face ns per frame | predictive (worst seed by mean) ns per frame | difference ns | "
              "holes per frame (predictive) | hit rate (predictive) | bucket share |",
              "|---|---|---:|---:|---:|---:|---:|---:|"]
    for m in ctx.out["order"]:
        pm = scores["per_mesh"][m]
        worst = max((Q.pred_arm(s) for s in scores["seeds"]), key=lambda a: pm["frame_ns_mean"][a])
        back = pm["frame_ns_mean"][Q.BACKFACE]
        lines.append(f"| {m} | {pm['tier']} | {back:.1f} | {pm['frame_ns_mean'][worst]:.1f} ({worst}) | "
                     f"{back - pm['frame_ns_mean'][worst]:.1f} | {pm['holes_mean'][worst]:.2f} | {pm['hit_rate'][worst]:.3f} | "
                     f"{pm['bucket_share'][worst]:.3f} |")
    lines += ["", "Class (for the owner): the timed decision and the back-face baseline are both measured in the frame; a loss "
              "is read first from this table (decision overhead or the mask's draw), then from the oracle line."]
    return lines


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["scores"]).read_text(encoding="utf-8"))
        units = scores["units"]
        rows = []
        for tier, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{tier}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": tier, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))

        unearned: Dict[str, str] = {}
        for tier, u in units.items():
            if not GATE_SPEC.unit_passes({"median_ratio_vs_backface": u["gate"]["median"],
                                          "ci_upper_vs_backface": u["gate"]["ci_upper"]}):
                continue
            reason = Q.unearned_reason(u["gate"]["median"], u["reported"]["bucket_only"]["median"],
                                       u["reported"]["constant"]["median"])
            if reason:
                unearned[tier] = reason
        note = DECLARED + ("" if not unearned else "; UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items()))

        def f(v: Any) -> str:
            return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", ""]
        if unearned:
            lines += ["UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items()) + ".", ""]
        lines += ["## Gate: pooled per-frame cost, worst seed, per tier", "",
                  "| tier | meshes | predictive / back-face | CI lower | CI upper | A/A | A/A half-width | gate |",
                  "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            word = "pass" if GATE_SPEC.unit_passes(row) else "fail"
            if row["unit"] in unearned:
                word = "pass (unearned)"
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {f(g['median'])} | {f(g['ci_lower'])} | {f(g['ci_upper'])} | "
                         f"{f(c['median'])} | {100.0 * c['half_width']:.3f} % | {word} |")
        lines += ["", "## Reported, never gated", "",
                  "| tier | bucket-only / back-face | constant / back-face | oracle / back-face |", "|---|---:|---:|---:|"]
        for tier, u in units.items():
            r = u["reported"]
            lines.append(f"| {tier} | {f(r['bucket_only']['median'])} | {f(r['constant']['median'])} | {f(r['oracle']['median'])} |")
        lines += ["", "## Per mesh (reported)", "",
                  "| mesh | tier | triangles | back-face ns per frame | predictive (mean, worst seed) | holes per frame | "
                  "hit rate | bucket share |", "|---|---|---:|---:|---:|---:|---:|---:|"]
        for m, pm in scores["per_mesh"].items():
            worst = max((Q.pred_arm(s) for s in scores["seeds"]), key=lambda a: pm["frame_ns_mean"][a])
            lines.append(f"| {m} | {pm['tier']} | {pm['triangles']} | {pm['frame_ns_mean'][Q.BACKFACE]:.1f} | "
                         f"{pm['frame_ns_mean'][worst]:.1f} ({worst}) | {pm['holes_mean'][worst]:.2f} | "
                         f"{pm['hit_rate'][worst]:.3f} | {pm['bucket_share'][worst]:.3f} |")
        lines += [""] + _breakdown(ctx, scores) + [""]
        lines += [f"CI: 95 % percentile bootstrap, the {scores['paths']} path ids resampled jointly across the tier's meshes "
                  f"({CFG['bootstrap_resamples']} resamples, seed {CFG['bootstrap_seed']}). Paths: seed {CFG['path_seed']}, "
                  f"{ctx.p['frames']} frames each, orbit {CFG['orbit_step_rad']} rad and rotation {CFG['rotation_step_rad']} rad "
                  f"per frame; buckets K = {CFG['k_buckets']}; tau budget {CFG['hole_budget']}, floor {CFG['tau_floor']}.", "",
                  "## What this does not say", "",
                  "- The gate is declared 2026-11-15 (owner_decisions item 40); the A/A half-width limit is 1 %.",
                  "- One mesh resident, hot caches, timer queries of 512 draws: a floor on a real frame's cost.",
                  "- The paths are synthetic; sudden turns by a real user would raise the bucket share.",
                  "- Holes are reported, never gated; a stale prediction within tolerance can still miss cells.",
                  "- The predictive arm's network runs on the GPU (compute shader); its compute time is inside the gated GPU "
                  "time. ONNX Runtime is used only by the netcheck (GPU against ONNX, untimed).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md (with the failure breakdown) and the PASS/FAIL decision (GateSpec)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256=_digests()),
    # Full: idea 96's 9 merged meshes, all three seeds, 8 paths of 240 frames, 20 timed rounds, 1200 + 300 poses per mesh.
    full=dict(mesh_names=Z.group_names(), expected_units=Q.UNITS_EXPECTED, seeds=list(CFG["seeds"]),
              repeats=int(CFG["repeats"]), paths=int(CFG["paths"]), frames=int(CFG["frames"]),
              train_poses=int(CFG["train_poses"]), cal_poses=int(CFG["cal_poses"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, 2 short paths. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(CFG["quick_repeats"]), paths=int(CFG["quick_paths"]), frames=int(CFG["quick_frames"]),
               train_poses=int(CFG["quick_train_poses"]), cal_poses=int(CFG["quick_cal_poses"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), poses_stage(), labels_stage(), buckets_stage(), train_stage(),
          guard_stage(), estimate_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

def main() -> None:
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()


if __name__ == "__main__":
    main()
