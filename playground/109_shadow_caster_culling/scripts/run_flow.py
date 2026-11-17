"""
Idea 109 - shadow-caster culling learned from the light view: the GPU time of the shadow-map pass drawing the network's kept
groups against the exact light-frustum culled groups (field of view 30 degrees, so the baseline does real work), per size
tier, on idea 96's 9 merged meshes, with synthetic light poses (split_light_poses) and an A/A control. Triangles drawn into
shadow maps is the cost cut; the light view replaces the camera view of ideas 100 and 101.
Plan: .ignore/implementation/plan_shadow_caster_culling.md (REDESIGNED 2026-11-13, [ambigious] [need revision]).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); idea 100's node_core and train_nodes are loaded by path for the tree, the walk and the trainer. Nothing of
theirs is rebound or edited. Used from them: idea 87's gpu_core (G: the renderer and disk checks), idea 93's pooled_core
(P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 92's tool timing recipe, idea 95's size tiers (Z).

    source      the pins (idea 96's state.json) and idea 96's recorded mesh inputs, read, not re-run
    tool        idea 109's tool at its pin, then --self-check
    tree        per mesh: idea 79's groups (the tool's groups mode, checked against idea 95's groups.csv), the
                triangle-to-group map, and idea 100's build_tree over the groups.csv centroids
    poses       per mesh: the train and held-out light poses (split_light_poses), written as CSV
    labels      per mesh: the tool's --mode labels on the train and held-out light poses (groups owning a shadow texel)
    train       per mesh and seed: idea 100's train_node_net on the node labels of the training poses (ONNX)
    masks       per mesh and seed: tau on the held tenth of the training poses, the walk on the held-out poses, the
                network guard and the hole guard (BLOCKED), the mask rows; the two ablations (first seed)
    draw        per mesh: the tool's --mode draw on the held-out light poses, arms full, full_b, lightfrustum, net per
                seed, const_ablation and dist_ablation
    guard       per mesh: the baseline guard (it must remove groups) and the network-changes-something guard (BLOCKED)
    score       per tier: the pooled A/A control of the full mesh and the pooled worst-seed median with its joint CI
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import sys
import time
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

import shadow_caster_culling_core as Q  # noqa: E402  (this idea's gate, light poses, guards, masks and CSV reader)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "shadow_caster_culling.json").read_text(encoding="utf-8"))
LP: Dict[str, Any] = CFG["light_poses"]
NET: Dict[str, Any] = CFG["network"]
DRAW: Dict[str, Any] = CFG["draw"]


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
CFG95: Dict[str, Any] = F95.CFG  # idea 95's configs/size_tiers.json: max_group of idea 79's groups, as idea 95 grouped
P, K, BAR = F93.P, F92.K, F92.BAR
N100 = _load("idea100_node_core", CFG["idea100_node_core"])  # build_tree, node_labels and walk_batch (plan 3.1, 3.5)
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # train_node_net and split_holdout (plan 3.4)
C100: Dict[str, Any] = json.loads((fc.REPO / CFG["idea100_config"]).read_text(encoding="utf-8"))

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded
BUDGET = float(NET["hole_budget"])
# Owner decision item 40e (2026-11-15, round 51 item 9): the baseline guard's keep limit is loosened per light shell only
# (config guard_keep_max_by_shell); every other shell keeps the default 90 %. Logged in gate_summary.md and the README body.
GUARD_LOOSENED: Dict[str, float] = dict(CFG.get("guard_keep_max_by_shell", {}))


def _guard_note() -> str:
    default = f"{100.0 * Q.BASELINE_MAX_KEEP:.0f} %"
    if not GUARD_LOOSENED:
        return f"Baseline guard limit: {default} on every shell (no loosening)."
    loosened = ", ".join(f"shell {k} at {100.0 * float(v):.0f} %" for k, v in sorted(GUARD_LOOSENED.items()))
    return (f"Baseline guard limit: {default} on every shell, loosened to {loosened} (owner decision item 40e, round 51 item 9; "
            "the gate's ratio criterion and A/A control are unchanged).")


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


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


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _write_csv(path: Path, rows: Sequence[Dict[str, Any]], columns: Sequence[str]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(columns))
        w.writeheader()
        for r in rows:
            w.writerow({c: r[c] for c in columns})


def _read_rows(path: Path) -> List[Dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _xyz(rows: Sequence[Dict[str, str]]) -> np.ndarray:
    return np.asarray([[float(r["x"]), float(r["y"]), float(r["z"])] for r in rows], np.float64).reshape(-1, 3)


def _geometry(ctx: Context, mesh: str) -> tuple:
    """The rig centre (3,) (idea 96's) and the unit radius of one mesh: the mesh's own bounding radius R about the rig
    centre, measured by the tool's groups mode (idea 95's shell radius is not used: it is about 3x the mesh, audit S0-1)."""
    rig = np.asarray(ctx.out["meshes"][mesh]["rig_centre"], np.float64).reshape(3)
    return rig, float(ctx.out["groups"][mesh]["radius"])


def _groups_for(ctx: Context, mesh: str) -> tuple:
    """(centroids (G, 3), triangles (G,), group_of (T,) int32) of one mesh: idea 95's groups.csv (read as idea 100 reads
    it) and the triangle-to-group map the tree stage wrote from the tool's groups mode (idea 79's grouping)."""
    removable, centroid, triangles = Q.read_groups_csv(fc.REPO / ctx.out["meshes"][mesh]["groups"])
    group_of = np.fromfile(ctx.root / ctx.out["groups"][mesh]["group_of"], np.int32)
    if group_of.size != int(ctx.out["meshes"][mesh]["triangles"]):
        raise fc.StepFailed(f"{mesh}: the group map has {group_of.size} entries, the mesh "
                            f"{ctx.out['meshes'][mesh]['triangles']} triangles")
    return centroid, triangles, group_of


def _boxes_for(ctx: Context, mesh: str) -> tuple:
    """(lo (G, 3), hi (G, 3)): each group's box, from the tool's groups mode (float32, six per group)."""
    n = int(ctx.out["groups"][mesh]["groups"])
    raw = np.fromfile(ctx.root / ctx.out["groups"][mesh]["boxes"], np.float32)
    if raw.size != n * 6:
        raise fc.StepFailed(f"{mesh}: the group boxes hold {raw.size} values, expected {n} x 6")
    b = raw.reshape(n, 6).astype(np.float64)
    return b[:, :3], b[:, 3:]


def _tree_for(ctx: Context, mesh: str) -> Any:
    """Idea 100's tree over this mesh's groups (deterministic, so the stages rebuild it instead of pickling it)."""
    centroids, triangles, _ = _groups_for(ctx, mesh)
    return N100.build_tree(centroids, triangles)


def _leaves(tree: Any) -> int:
    return int(np.count_nonzero(tree.group >= 0))


def _infer(onnx_path: Path, feats: np.ndarray) -> tuple:
    """keep_prob (V, N) float64 and the inference time per pose in ms. The names are read from the session (idea 100's
    trainer exports the input "camera"; the light features are the same 5 floats). CPU only (onnxruntime, as idea 100)."""
    import onnxruntime as ort  # local import: only the stages that infer need it
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    in_meta, out_meta = sess.get_inputs()[0], sess.get_outputs()[0]
    if feats.ndim != 2 or feats.shape[1] != 5:
        raise fc.StepFailed(f"light features must be (V, 5), got {feats.shape}")
    t0 = time.perf_counter()
    out = sess.run([out_meta.name], {in_meta.name: feats.astype(np.float32)})[0]
    ms = 1000.0 * (time.perf_counter() - t0) / max(1, feats.shape[0])
    return np.asarray(out, np.float64), ms


def _direction_sums(rows: Sequence[Dict[str, str]], arm: str, pose_dir: np.ndarray, n_dirs: int) -> np.ndarray:
    """Per light direction, the sum over its light poses of the arm's GPU median (ns). Every held-out pose must be drawn once."""
    by_pose = {int(r["pose"]): float(r["gpu_ns_median"]) for r in rows if r["arm"] == arm}
    if len(by_pose) != len(pose_dir):
        raise fc.StepFailed(f"arm {arm}: {len(by_pose)} poses drawn, expected {len(pose_dir)}")
    vals = np.asarray([by_pose[p] for p in range(len(pose_dir))], np.float64)
    return np.bincount(pose_dir, weights=vals, minlength=n_dirs).astype(np.float64)


def _seeds(ctx: Context) -> List[int]:
    return [int(s) for s in ctx.p["seeds"]]


def _ablation_seed(ctx: Context) -> int:
    return int(CFG["ablation_seed"]) if int(CFG["ablation_seed"]) in _seeds(ctx) else _seeds(ctx)[0]


def _mask_of(path: Path, rows: int, groups: int) -> np.ndarray:
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path.name} has {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs) and idea 95's (prepare: unit radius, groups.csv), read: every pinned
    file checked (idea 103's pattern), then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs",) if s not in st96] + [s for s in ("prepare",) if s not in st95]
        if missing:
            raise Incomplete(f"idea 96's or idea 95's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 has {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        expected_groups = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()
                           for m in order}
        if set(run["group_pins"]) != expected_groups:
            raise fc.StepFailed("configs/shadow_caster_culling.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "mesh_args": [str(a) for a in e["mesh_args"]],
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv read for each")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins, idea 96's inputs and idea 95's groups.csv and unit radius, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/109_shadow_caster_culling/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/shadow_caster_culling.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 109's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Per mesh: the tool's groups mode (idea 79's topology and BuildGroups, compiled by path) writes the triangle-to-group
    map and the mesh's bounding radius R about the rig centre; the per-group triangle counts must equal idea 95's groups.csv
    group for group (the same grouping), then the tree over the groups.csv centroids (idea 100's build_tree)."""
    def fn(ctx: Context):
        groups: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "groups"
            rig = info["rig_centre"]
            fc.run([TOOL, "--mode", "groups", *info["mesh_args"], "--max-group", str(int(CFG95["max_group"])),
                    "--rig", ",".join(f"{v:.9g}" for v in rig), "--out", prefix], log=folder / "groups.log")
            counts_path = Path(f"{prefix}_groups.csv")
            map_path = Path(f"{prefix}_group_of.bin")
            radius_path = Path(f"{prefix}_radius.txt")
            boxes_path = Path(f"{prefix}_boxes.bin")
            if not (counts_path.is_file() and map_path.is_file() and radius_path.is_file() and boxes_path.is_file()):
                raise fc.StepFailed(f"{mesh}: the tool's groups mode wrote no {counts_path.name}, {map_path.name} or "
                                    f"{radius_path.name}")
            radius = float(radius_path.read_text(encoding="utf-8").strip())
            if not radius > 0.0:
                raise fc.StepFailed(f"{mesh}: the tool's bounding radius is {radius}")
            removable, centroid, triangles = Q.read_groups_csv(fc.REPO / info["groups"])
            problems = Q.group_count_problems(Q.read_group_counts(counts_path), triangles)
            if problems:
                raise fc.StepFailed(f"{mesh}: the tool's grouping is not idea 95's: " + "; ".join(problems))
            group_of = np.fromfile(map_path, np.int32)
            if group_of.size != int(info["triangles"]):
                raise fc.StepFailed(f"{mesh}: the group map has {group_of.size} entries, expected {info['triangles']}")
            tree = N100.build_tree(centroid, triangles)
            groups[mesh] = {"group_of": _rel(ctx, map_path), "groups": _leaves(tree), "nodes": int(tree.left.shape[0]),
                            "radius": radius, "boxes": _rel(ctx, boxes_path)}
            print(f"  {mesh}: {groups[mesh]['groups']} groups (idea 95's groups.csv), {groups[mesh]['nodes']} tree nodes, "
                  f"bounding radius {radius:.4f}")
        return {"groups": groups}
    return Stage("tree", guarded(fn), "per mesh: idea 79's groups from the tool, checked against groups.csv; the tree")


def poses_stage() -> Stage:
    def fn(ctx: Context):
        poses: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            rig, unit = _geometry(ctx, mesh)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            files: Dict[str, str] = {}
            counts: Dict[str, int] = {}
            for split, seed, directions in (("train", LP["train_seed"], LP["directions_train"]),
                                            ("heldout", LP["heldout_seed"], LP["directions_heldout"])):
                rows = Q.split_light_poses(rig, unit, LP["shells"], int(directions), int(seed), split)
                path = folder / f"{split}_lights.csv"
                _write_csv(path, rows, ["pose", "split", "shell", "direction_id", "x", "y", "z"])
                files[split] = _rel(ctx, path)
                counts[split] = len(rows)
            poses[mesh] = {"lights": files, "counts": counts}
        return {"poses": poses}
    return Stage("poses", guarded(fn), "per mesh: the train and held-out light poses (split_light_poses), as CSV")


def labels_stage() -> Stage:
    """The tool's --mode labels on the training poses and on the held-out poses (the hole share is measured there). Each
    file is checked for its size: poses x groups bytes."""
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig, unit = _geometry(ctx, mesh)
            groups = ctx.out["groups"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            record: Dict[str, Any] = {}
            for split in ("train", "heldout"):
                lights = ctx.root / ctx.out["poses"][mesh]["lights"][split]
                count = int(ctx.out["poses"][mesh]["counts"][split])
                prefix = folder / f"labels_{split}"
                args = [TOOL, "--mode", "labels", *info["mesh_args"], "--group-of", ctx.root / groups["group_of"],
                        "--lights", lights, "--rig", ",".join(f"{v:.9g}" for v in rig), "--fovy", str(LP["fovy"]),
                        "--map", str(LP["map_size"]), "--near", f"{LP['near_factor'] * unit:.9g}",
                        "--far", f"{LP['far_factor'] * unit:.9g}", "--out", prefix]
                fc.run(args, log=folder / f"labels_{split}.log")
                visible = Path(f"{prefix}_visible.bin")
                if not visible.is_file():
                    raise fc.StepFailed(f"{mesh}: the tool wrote no {visible.name} for the {split} poses")
                want = count * int(groups["groups"])
                if visible.stat().st_size != want:
                    raise fc.StepFailed(f"{mesh}: {visible.name} has {visible.stat().st_size} bytes, expected {want}")
                record[split] = _rel(ctx, visible)
                record[f"poses_{split}"] = count
            labels[mesh] = record
            print(f"  {mesh}: visible groups on {record['poses_train']} training and {record['poses_heldout']} held-out poses")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: visible groups (owning a shadow texel) of the training and held-out poses")


def train_stage() -> Stage:
    """Idea 100's train_node_net on this idea's node labels: the training poses' visible groups, folded over the tree
    (node_labels), with the light features. One network per mesh and seed, exported to ONNX in the stage folder; the sha256
    is recorded in the stage output (the run's record; not a pin)."""
    def fn(ctx: Context):
        cfg = {"hidden": [int(w) for w in NET["hidden"]], "learning_rate": float(C100["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(C100["patience"]),
               "val_fraction": float(C100["val_fraction"]), "threads": int(C100["threads"])}
        networks: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig, unit = _geometry(ctx, mesh)
            tree = _tree_for(ctx, mesh)
            n_groups = _leaves(tree)
            train = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["train"])
            feats = Q.light_features(_xyz(train), rig, unit)
            visible = _mask_of(ctx.root / ctx.out["labels"][mesh]["train"], len(train), n_groups)
            node_lab = N100.node_labels(visible, tree)
            networks[mesh] = {}
            for s in _seeds(ctx):
                out = ctx.stage_dir / mesh / f"seed{s}"
                res = TN.train_node_net(feats, node_lab, seed=int(s), cfg=cfg, out_dir=out)
                onnx = Path(res["onnx"])
                networks[mesh][str(s)] = {"onnx": _rel(ctx, onnx), "sha256": _sha(onnx), "nodes": int(node_lab.shape[1]),
                                          "val_loss": float(res["val_loss"]), "best_step": int(res["best_step"]),
                                          "steps_run": int(res["steps_run"]), "parameters": int(res["parameters"]),
                                          "fit_rows": int(res["fit_rows"]), "held_rows": int(res["held_rows"]),
                                          "torch_version": str(res["torch_version"])}
                print(f"  {mesh} seed {s}: validation loss {res['val_loss']:.4f}, best step {res['best_step']} of "
                      f"{res['steps_run']}")
        return {"networks": networks}
    return Stage("train", guarded(fn), "per mesh and seed: idea 100's node network (ONNX) on the training poses' node labels")


def masks_stage() -> Stage:
    """Per mesh and seed: tau on the held tenth of the training poses (idea 100's split), the walk on the held-out poses, and
    the network guard (BLOCKED, never a verdict): the network keeps all, none, the same on every view, or its output is the
    same on every view. Holes are reported, never a reason to stop. The ablations (first seed only) are calibrated inside the
    light frustum on the same held tenth: each rule (the constant set ranked on the fit rows, or the nearest centroids) takes,
    per view, only groups the frustum keeps, and the smallest k whose drop share is within the hole budget. Then the same k
    applies to every held-out view. Reported, never gated."""
    def fn(ctx: Context):
        masks: Dict[str, Any] = {}
        abl_seed = _ablation_seed(ctx)
        for mesh in ctx.out["order"]:
            rig, unit = _geometry(ctx, mesh)
            centroids, triangles, _ = _groups_for(ctx, mesh)
            lo, hi = _boxes_for(ctx, mesh)
            tree = N100.build_tree(centroids, triangles)
            n_groups = _leaves(tree)
            train = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["train"])
            held = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"])
            xyz_tr, xyz_ho = _xyz(train), _xyz(held)
            feats_tr, feats_ho = Q.light_features(xyz_tr, rig, unit), Q.light_features(xyz_ho, rig, unit)
            vis_tr = _mask_of(ctx.root / ctx.out["labels"][mesh]["train"], len(train), n_groups)
            vis_ho = _mask_of(ctx.root / ctx.out["labels"][mesh]["heldout"], len(held), n_groups)
            near, far = float(LP["near_factor"]) * unit, float(LP["far_factor"]) * unit
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            masks[mesh] = {}
            for s in _seeds(ctx):
                onnx = ctx.root / ctx.out["networks"][mesh][str(s)]["onnx"]
                fit, cal = TN.split_holdout(len(train), int(s), float(C100["val_fraction"]))
                kp_cal, _ = _infer(onnx, feats_tr[cal])
                tau = Q.choose_threshold(kp_cal, vis_tr[cal], tree, BUDGET, N100.walk_batch)
                kept_cal, _ = N100.walk_batch(kp_cal, tau, tree)
                kp_ho, ms = _infer(onnx, feats_ho)
                kept_ho, tested = N100.walk_batch(kp_ho, tau, tree)
                reasons = Q.degenerate_reasons(kp_ho, kept_ho)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate network, {mesh} seed {s}: " + "; ".join(reasons))
                path = folder / f"heldout_seed{s}_mask.bin"
                Q.shadow_mask_rows(kept_ho).tofile(path)
                entry: Dict[str, Any] = {"mask": _rel(ctx, path), "tau": tau, "nodes_tested_mean": float(np.mean(tested)),
                                         "infer_ms_per_pose": ms, "kept_share_heldout": float(kept_ho.mean()),
                                         "hole_share_heldout": Q.hidden_share(kept_ho, vis_ho),
                                         "hole_share_calibration": Q.hidden_share(kept_cal, vis_tr[cal])}
                if s == abl_seed:
                    frustum = lambda xyz: Q.frustum_keep_mask(xyz, rig, float(LP["fovy"]), near, far, lo, hi).astype(bool)
                    within_cal, within_ho = frustum(xyz_tr[cal]), frustum(xyz_ho)
                    vis_cal, vis_fit = vis_tr[cal], vis_tr[fit]
                    share_const = lambda k: Q.hidden_share(Q.constant_masks(vis_fit, within_cal, k), vis_cal)
                    share_dist = lambda k: Q.hidden_share(Q.distance_masks(centroids, xyz_tr[cal], within_cal, k), vis_cal)
                    if share_const(n_groups) > BUDGET or share_dist(n_groups) > BUDGET:
                        raise fc.StepFailed(f"{mesh}: the light frustum itself drops visible groups beyond the hole budget "
                                            "on the calibration poses; the labels and the frustum disagree")
                    k_const = Q.smallest_budget_k(share_const, BUDGET, n_groups)
                    k_dist = Q.smallest_budget_k(share_dist, BUDGET, n_groups)
                    const_ho = Q.constant_masks(vis_fit, within_ho, k_const)
                    dist_ho = Q.distance_masks(centroids, xyz_ho, within_ho, k_dist)
                    const_path = folder / f"heldout_seed{s}_constant.bin"
                    dist_path = folder / f"heldout_seed{s}_distance.bin"
                    const_ho.tofile(const_path)
                    dist_ho.tofile(dist_path)
                    entry["ablation"] = {
                        "constant": _rel(ctx, const_path), "distance": _rel(ctx, dist_path),
                        "k_constant": int(k_const), "k_distance": int(k_dist),
                        "frustum_kept_share_heldout": float(within_ho.mean()),
                        "kept_share_heldout_constant": float(const_ho.mean()),
                        "kept_share_heldout_distance": float(dist_ho.mean()),
                        "drop_share_calibration_constant": share_const(k_const),
                        "drop_share_calibration_distance": share_dist(k_dist),
                        "hole_share_heldout_constant": Q.hidden_share(const_ho, vis_ho),
                        "hole_share_heldout_distance": Q.hidden_share(dist_ho, vis_ho)}
                masks[mesh][str(s)] = entry
                print(f"  {mesh} seed {s}: tau {tau:.6g}, kept {100.0 * kept_ho.mean():.1f} % of groups, held-out holes "
                      f"{100.0 * entry['hole_share_heldout']:.3f} % (reported)")
        return {"masks": masks, "ablation_seed": abl_seed}
    return Stage("masks", guarded(fn), "per mesh and seed: tau, the walk, the network guard (BLOCKED), the mask rows, the "
                                       "frustum-calibrated ablations")


def draw_stage() -> Stage:
    def fn(ctx: Context):
        drawn: Dict[str, Any] = {}
        abl = ctx.out["ablation_seed"]
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rig, unit = _geometry(ctx, mesh)
            groups = ctx.out["groups"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)  # main session fix 2026-11-15: the tool writes run_*.csv here
            prefix = folder / "run"
            held = ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"]
            arms = ["--arm", "full=full", "--arm", "full_b=full_b", "--arm", "lightfrustum=lightfrustum"]
            for s in _seeds(ctx):
                arms += ["--arm", f"net_seed{s}=net:{ctx.root / ctx.out['masks'][mesh][str(s)]['mask']}"]
            abl_entry = ctx.out["masks"][mesh][str(abl)]["ablation"]
            arms += ["--arm", f"const_ablation=net:{ctx.root / abl_entry['constant']}",
                     "--arm", f"dist_ablation=net:{ctx.root / abl_entry['distance']}"]
            args = [TOOL, "--mode", "draw", *info["mesh_args"], "--group-of", ctx.root / groups["group_of"],
                    "--lights", held, "--rig", ",".join(f"{v:.9g}" for v in rig), "--fovy", str(LP["fovy"]),
                    "--map", str(LP["map_size"]), "--near", f"{LP['near_factor'] * unit:.9g}",
                    "--far", f"{LP['far_factor'] * unit:.9g}",
                    "--draws", str(int(DRAW["draws"])), "--warmup", str(int(DRAW["warmup"])),
                    "--repeats", str(ctx.p["repeats"]), "--order-seed", str(int(DRAW["order_seed"])), *arms,
                    "--out", prefix]
            if CFG["allow_battery"]:
                args.append("--allow-battery")
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            shadow = Path(f"{prefix}_shadow.csv")
            keep = Path(f"{prefix}_lightfrustum_keep.bin")
            if not (shadow.is_file() and keep.is_file()):
                raise fc.StepFailed(f"{mesh}: the tool wrote no {shadow.name} or no {keep.name} (exit {proc.returncode})")
            header, rows = Q.read_shadow_csv(shadow)
            problem = Q.renderer_problem(header.get("renderer", "unknown"), CFG["renderer_required"])
            if problem:
                raise Incomplete(f"BLOCKED: {mesh}: {problem}; the GPU must be the RTX 3080")
            problems = Q.header_problems(header, order_seed=int(DRAW["order_seed"]), warmup=int(DRAW["warmup"]),
                                         repeats=int(ctx.p["repeats"]), draws=int(DRAW["draws"]),
                                         allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: shadow.csv header: " + "; ".join(problems))
            n_arms = len(arms) // 2
            if len(rows) != n_arms * len(_read_rows(held)):
                raise fc.StepFailed(f"{mesh}: shadow.csv has {len(rows)} rows, expected {n_arms} arms x poses")
            drawn[mesh] = {"shadow": _rel(ctx, shadow), "lightfrustum_keep": _rel(ctx, keep), "header": dict(header)}
            print(f"  {mesh}: shadow passes timed on {len(_read_rows(held))} light poses, {n_arms} arms")
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool's --mode draw on the held-out light poses; header and arms checked")


def guard_stage() -> Stage:
    """Per mesh: the numpy light frustum must agree with the tool's baseline mask (within 0.1 % of the entries); the baseline
    must do real work on EACH shell (keeps at most the shell's limit, 90 % unless config guard_keep_max_by_shell loosens it, and
    some group), and each network must change something beyond the baseline. BLOCKED otherwise (never a verdict)."""
    def fn(ctx: Context):
        guard: Dict[str, Any] = {}
        near_far_ok = 0.001
        for mesh in ctx.out["order"]:
            rig, unit = _geometry(ctx, mesh)
            held = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"])
            n_groups = int(ctx.out["groups"][mesh]["groups"])
            base = _mask_of(ctx.root / ctx.out["drawn"][mesh]["lightfrustum_keep"], len(held), n_groups)
            lo, hi = _boxes_for(ctx, mesh)
            numeric = Q.frustum_keep_mask(_xyz(held), rig, float(LP["fovy"]), float(LP["near_factor"]) * unit,
                                          float(LP["far_factor"]) * unit, lo, hi).astype(bool)
            mismatch = int(np.count_nonzero(numeric != base))
            if mismatch > near_far_ok * base.size:
                raise fc.StepFailed(f"{mesh}: the numpy light frustum differs from the tool's baseline in {mismatch} entries")
            shells = np.asarray([float(r["shell"]) for r in held])
            guard[mesh] = {"baseline_kept_share": float(base.mean()), "baseline_kept_share_by_shell": {},
                           "net_kept_share": {}, "frustum_mismatch_entries": mismatch}
            for sh in sorted(set(shells.tolist())):
                sel = shells == sh
                reasons = Q.baseline_reasons(base[sel], max_keep=Q.shell_keep_limit(sh, GUARD_LOOSENED))
                if reasons:
                    raise Incomplete(f"BLOCKED: {mesh}, shell {sh:g}: " + "; ".join(reasons))
                guard[mesh]["baseline_kept_share_by_shell"][f"{sh:g}"] = float(base[sel].mean())
            for s in _seeds(ctx):
                net = _mask_of(ctx.root / ctx.out["masks"][mesh][str(s)]["mask"], len(held), n_groups)
                reasons = Q.degenerate_reasons(None, net, baseline=base)
                if reasons:
                    raise Incomplete(f"BLOCKED: degenerate network, {mesh} seed {s}: " + "; ".join(reasons))
                guard[mesh]["net_kept_share"][str(s)] = float(net.mean())
            by_shell = ", ".join(f"shell {k}: {100.0 * v:.1f} %" for k, v in guard[mesh]["baseline_kept_share_by_shell"].items())
            print(f"  {mesh}: light-frustum baseline keeps {by_shell}; the networks keep "
                  + ", ".join(f"{100.0 * v:.1f} %" for v in guard[mesh]["net_kept_share"].values()))
        return {"guard": guard}
    return Stage("guard", guarded(fn), "per mesh: the numpy frustum agrees with the tool; the baseline does real work on each "
                                       "shell; each network changes something (BLOCKED)")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        order = list(ctx.out["order"])
        n_dirs = int(LP["directions_heldout"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [f"net_seed{s}" for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            held = _read_rows(ctx.root / ctx.out["poses"][mesh]["lights"]["heldout"])
            pose_dir = np.asarray([int(r["direction_id"]) for r in held], np.int64)
            _, rows = Q.read_shadow_csv(ctx.root / ctx.out["drawn"][mesh]["shadow"])
            arms = ["full", "full_b", "lightfrustum", *nets, "const_ablation", "dist_ablation"]
            sums[mesh] = {a: _direction_sums(rows, a, pose_dir, n_dirs) for a in arms}
            first = ctx.out["masks"][mesh][str(seeds[0])]
            per_mesh[mesh] = {"tier": info["tier"], "triangles": info["triangles"],
                              "gpu_ns_mean_full": float(np.mean([float(r["gpu_ns_median"]) for r in rows if r["arm"] == "full"])),
                              "gpu_ns_mean_lightfrustum": float(np.mean([float(r["gpu_ns_median"]) for r in rows
                                                                          if r["arm"] == "lightfrustum"])),
                              "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["lightfrustum"].sum())
                                                      for a in nets),
                              "baseline_kept_share": ctx.out["guard"][mesh]["baseline_kept_share"],
                              "net_kept_share_seed1": ctx.out["guard"][mesh]["net_kept_share"][str(seeds[0])],
                              "hole_share_heldout": first["hole_share_heldout"],
                              "nodes_tested_mean": first["nodes_tested_mean"],
                              "infer_ms_per_pose": first["infer_ms_per_pose"]}
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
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
            gate = pooled(nets, "lightfrustum", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"net_vs_full": pooled(nets, "full", meshes),
                                        "lightfrustum_vs_full": pooled(["lightfrustum"], "full", meshes),
                                        "constant_vs_lightfrustum": pooled(["const_ablation"], "lightfrustum", meshes),
                                        "distance_vs_lightfrustum": pooled(["dist_ablation"], "lightfrustum", meshes)}}
            ctx.metrics[f"median_ratio_vs_lightfrustum_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_lightfrustum_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, net / light-frustum {_f(gate['median'])} (CI upper "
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
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the full mesh, the pooled worst-seed median and "
                                       "its joint CI; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_lightfrustum": u["gate"]["median"],
                         "ci_upper_vs_lightfrustum": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 _guard_note(), f"Seeds of this run: {', '.join(str(s) for s in _seeds(ctx))}; seeds of the earlier "
                 f"BLOCKED run, kept as reported history: {', '.join(str(s) for s in CFG.get('seeds_history', []))}.", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | net / light-frustum (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {DRAW['order_seed']}, "
                  f"{DRAW['draws']} draws per query. The ablations are calibrated to the hole budget on the calibration "
                  "poses, then drawn with the same k on the held-out poses.", "", "## Per tier, reported with the gate (never gated)", "",
                  "| tier | net / full GPU | light-frustum / full GPU | constant / light-frustum | distance / light-frustum "
                  "| A/A |", "|---|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['net_vs_full']['median'])} | {_f(r['lightfrustum_vs_full']['median'])} | "
                         f"{_f(r['constant_vs_lightfrustum']['median'])} | {_f(r['distance_vs_lightfrustum']['median'])} | "
                         f"{_f(u['control']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | full GPU ns per pass (mean) | light-frustum GPU ns (mean) | worst-seed ratio | "
                  "baseline kept share | net kept share (seed 1) | held-out hole share (seed 1) | nodes tested (seed 1) | "
                  "inference ms per pose (seed 1) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['gpu_ns_mean_full']:.1f} | "
                         f"{s['gpu_ns_mean_lightfrustum']:.1f} | {_f(s['worst_seed_ratio'])} | "
                         f"{100.0 * s['baseline_kept_share']:.1f} % | {100.0 * s['net_kept_share_seed1']:.1f} % | "
                         f"{100.0 * s['hole_share_heldout']:.3f} % | {s['nodes_tested_mean']:.1f} | "
                         f"{s['infer_ms_per_pose']:.4f} |")
        lines += ["", "## What this does not say", "",
                  "- The light poses are synthetic (split_light_poses), not the owner's real light paths.",
                  "- The shadow pass is timed hot: one light, the same mesh bound, no other GL state between passes.",
                  "- The labels are the texels of a 1024 x 1024 shadow map (a depth prepass and sample queries), not a ray grid.",
                  "- The holes (light-visible groups dropped by the network) are reported; holes never stop the run.",
                  f"- Quick runs use idea 96's quick pair, one seed and {DRAW['quick_repeats']} timed rounds, and are never "
                  "a verdict.", ""]
        unearned: List[str] = []
        for unit, u in units.items():
            net_median = u["gate"]["median"]
            for name in ("constant_vs_lightfrustum", "distance_vs_lightfrustum"):
                abl_median = u["reported"][name]["median"]
                if np.isfinite(abl_median) and abl_median <= net_median:
                    unearned.append(f"{unit}: the {name.split('_')[0]} ablation ({abl_median:.4f}) is at least as fast as the "
                                    f"network ({net_median:.4f})")
        lines += ["", "## Unearned check", ""]
        lines += [f"- {u}" for u in unearned] if unearned else ["- none: every calibrated ablation is slower than the network"]
        lines.append("")
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED if not unearned else DECLARED + ". UNEARNED PASS, recorded with the verdict kept: " + "; ".join(unearned)
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in [*CFG["pins"], CFG["tool"],
                                                       *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                                       *(f"{r['idea95_root']}/state.json" for r in CFG["source_runs"].values()),
                                                       *(k for r in CFG["source_runs"].values() for k in r["group_pins"])]}),
    # Full: idea 96's 9 merged meshes, three seeds, 20 timed rounds of 64 draws per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(DRAW["repeats"]), max_steps=int(CFG["max_steps"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(DRAW["quick_repeats"]), max_steps=int(CFG["quick_max_steps"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), poses_stage(), labels_stage(), train_stage(), masks_stage(),
          draw_stage(), guard_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
