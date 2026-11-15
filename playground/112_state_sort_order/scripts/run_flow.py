"""
Idea 112 - a material and state sort learned together with the draw order: the state sort (the usual engine key) against a
learned key per group and view, on idea 96's 9 merged meshes (3 per size tier), timed on the GPU by idea 112's tool
(build-variants/x112). REDESIGNED 2026-11-13 (owner round 51, item 5): a reduced design of about 6 hours, plan section 3.
Plan: .ignore/implementation/plan_state_sort_order.md.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: renderer and disk checks,
series, check_rows), idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 95's mesh
source (MS, bound to idea 95's output root) and configs/size_tiers.json (the bucket geometry and image size).

    source      the pins (idea 96's and idea 95's code and config, their state.json, the groups.csv of each mesh), read
    tool        idea 112's tool at its pin, then --self-check
    labels      per mesh: the state ids (plan 3.2) and the tool's --mode depth on 200 training poses (closest hit per group)
    train       per mesh and seed (1337, 2024, 7): an MLP on the pair features regressing the oracle rank (torch, CPU), ONNX
    orders      per mesh and seed: ONNX keys on 12 held-out directions (plan 3.6), the ablation keys, and the
                network-must-decide guard (a BLOCKED run ends here, never a verdict)
    timing      per mesh: the tool with statesort, statesort_b (A/A), learned_seedS, constant and distance; header and rows checked
    score       per tier: the pooled A/A control and the pooled worst-seed median with its joint CI (idea 93's pooled_core)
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

import state_sort_order_core as Q  # noqa: E402  (this idea's gate, baseline, targets, features and guard)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "state_sort_order.json").read_text(encoding="utf-8"))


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
F95 = F96.F95
F93, F92, G, Z, MS = F96.F93, F96.F92, F96.G, F96.Z, F95.MS
P, K, BAR = F93.P, F92.K, F92.BAR
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json, as idea 96 drew with it

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded

BASE_ARM = "statesort"
BASE_ARM_B = "statesort_b"  # the A/A control: statesort's order on upload B (tool kind statesort2)
CONSTANT_ARM = "constant"    # ablation: every key tied, so index order (reported only)
DISTANCE_ARM = "distance"    # ablation: camera distance only, front to back (reported only)


def learned_arm(seed: int) -> str:
    return f"learned_seed{int(seed)}"


def arm_names(seeds: List[int]) -> List[str]:
    return [BASE_ARM, BASE_ARM_B, *(learned_arm(s) for s in seeds), CONSTANT_ARM, DISTANCE_ARM]


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records (the dataset and the
    poses of each merged mesh). Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/state_sort_order.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def write_state(path: Path, shader: np.ndarray, texture: np.ndarray) -> Path:
    """int32 (G, 2), row-major: shader and texture id per group (the tool's --state file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(np.stack([shader, texture], axis=1).astype(np.int32)).tofile(path)
    return path


def write_matrix(path: Path, rows: np.ndarray) -> Path:
    """float32 (V, G), row-major (the tool's learned arms read it row by row)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(np.asarray(rows, np.float32)).tofile(path)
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


def read_groups(path: Path) -> Dict[str, np.ndarray]:
    """Idea 79's groups of one mesh from idea 95's groups.csv (columns group, removable, cx, cy, cz, nx, ny, nz, cone, area,
    triangles). The group column must count 0..G-1 in order. Returns centroid (G, 3), normal (G, 3), triangles (G,)."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    return {"centroid": np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64),
            "normal": np.asarray([[float(r["nx"]), float(r["ny"]), float(r["nz"])] for r in rows], np.float64),
            "triangles": np.asarray([int(r["triangles"]) for r in rows], np.int64)}


def load_state(path: Path, groups: int) -> Tuple[np.ndarray, np.ndarray]:
    state = np.fromfile(path, np.int32).reshape(-1, 2)
    if state.shape[0] != groups:
        raise fc.StepFailed(f"{path}: {state.shape[0]} groups, expected {groups}")
    return state[:, 0].astype(np.int64), state[:, 1].astype(np.int64)


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run (inputs, check) and idea 95's (prepare, costs) of the same mode, read: every pinned file
    checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], state96: run["state_sha256"], state95: run["idea95_state_sha256"],
                **run["group_pins"]}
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
        expected = {(source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix() for m in order}
        if set(run["group_pins"]) != expected:
            raise fc.StepFailed("configs/state_sort_order.json group_pins do not name the groups.csv files of idea 95's "
                                f"prepare stage: expected {sorted(expected)}")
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
        check96 = st96["check"]["outputs"]
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in check96["direction_ids"]],
                "hole_shares": check96["hole_shares"], "recorded": st95["costs"]["outputs"]["recorded"]}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/112_state_sort_order/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/state_sort_order.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 112's tool at its pin, then its --self-check")


def labels_stage() -> Stage:
    """Per mesh: the state ids of every group (plan 3.2, written for the later stages), then the tool's --mode depth on the
    training poses (200 of idea 79's training split, evenly spaced): the closest hit distance of each group per pose. The
    tool's group centroids must equal idea 95's groups.csv (the same group order)."""
    def fn(ctx: Context):
        bind(ctx)
        out: Dict[str, Any] = {}
        for index, mesh in enumerate(ctx.out["order"]):
            info = ctx.out["meshes"][mesh]
            groups = read_groups(fc.REPO / info["groups"])
            count = groups["centroid"].shape[0]
            shader, texture = Q.split_materials(count, index, CFG["shaders"], CFG["textures"], CFG["state_seed"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            state = write_state(folder / "state.bin", shader, texture)
            train_rows = Q.subsample_rows(MS.load_mesh(mesh).train_rows, int(CFG["train_poses"]))
            if train_rows.size == 0:
                raise Incomplete(f"{mesh}: no training pose")
            rows_file = write_rows(folder / "train_rows.txt", train_rows)
            prefix = folder / "labels"
            fc.run([TOOL, *info["mesh_args"], "--mode", "depth", "--poses", info["poses"], "--view-rows", str(rows_file),
                    "--rays", str(int(CFG["rays"])), "--max-group", str(int(CFG95["max_group"])),
                    "--fovy", _num(info["fovy"]), "--out", str(prefix)], log=folder / "labels.log")
            depth_path, groups_path = Path(f"{prefix}_depth.bin"), Path(f"{prefix}_groups.bin")
            if not (depth_path.is_file() and groups_path.is_file()):
                raise fc.StepFailed(f"{mesh}: the depth mode wrote no {depth_path.name} or no {groups_path.name}")
            if depth_path.stat().st_size != train_rows.size * count * 4:
                raise fc.StepFailed(f"{mesh}: {depth_path.name} holds {depth_path.stat().st_size} bytes, expected "
                                    f"{train_rows.size} x {count} float32")
            tool_centroids = np.fromfile(groups_path, np.float32).reshape(-1, 3).astype(np.float64)
            if tool_centroids.shape != groups["centroid"].shape or not np.allclose(
                    tool_centroids, groups["centroid"], rtol=1e-4, atol=1e-4 * max(1.0, float(np.abs(groups["centroid"]).max()))):
                raise fc.StepFailed(f"{mesh}: the tool's groups differ from idea 95's groups.csv (group order or count)")
            out[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "state": state.relative_to(ctx.root).as_posix(),
                         "depth": depth_path.relative_to(ctx.root).as_posix(), "train_rows": [int(r) for r in train_rows],
                         "groups": count}
            print(f"  {mesh}: {count} groups, depth on {train_rows.size} training poses, group order checked")
        return {"labels": out}
    return Stage("labels", guarded(fn), "per mesh: the state ids and the tool's depth labels on the training poses")


def train_one(X: np.ndarray, y: np.ndarray, seed: int, onnx_path: Path) -> Tuple[float, float]:
    """One MLP (plan 3.4): 3 hidden layers of 128 (config), ReLU, MSE, Adam, early stop on a held-out tenth of the rows.
    Exports ONNX (input "pairs", output "key"). Returns (the best held-out MSE, the Spearman correlation between the
    prediction and the oracle rank on the same held-out rows). Trainer as idea 100's train_nodes.py (CPU torch)."""
    import torch  # lazy: --list and the pure tests never need torch
    from torch import nn

    tc = CFG["train"]
    torch.manual_seed(int(seed))
    rng = np.random.default_rng(int(seed))
    perm = rng.permutation(X.shape[0])
    cut = int(X.shape[0] * (1.0 - float(tc["held_out"])))
    tr, va = perm[:cut], perm[cut:]
    xt, yt = torch.from_numpy(X[tr]), torch.from_numpy(y[tr]).reshape(-1, 1)
    xv, yv = torch.from_numpy(X[va]), torch.from_numpy(y[va]).reshape(-1, 1)
    layers: List[Any] = []
    width_in = X.shape[1]
    for w in tc["hidden"]:
        layers += [nn.Linear(width_in, int(w)), nn.ReLU()]
        width_in = int(w)
    layers.append(nn.Linear(width_in, 1))
    net = nn.Sequential(*layers)
    opt = torch.optim.Adam(net.parameters(), lr=float(tc["lr"]))
    loss_fn = nn.MSELoss()
    best, best_state, stale = float("inf"), None, 0
    for _ in range(int(tc["epochs"])):
        net.train()
        order = torch.randperm(xt.shape[0])
        for i in range(0, xt.shape[0], int(tc["batch"])):
            idx = order[i:i + int(tc["batch"])]
            opt.zero_grad()
            loss_fn(net(xt[idx]), yt[idx]).backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            v = float(loss_fn(net(xv), yv))
        if v < best - 1e-7:
            best, best_state, stale = v, {k: t.clone() for k, t in net.state_dict().items()}, 0
        else:
            stale += 1
            if stale >= int(tc["patience"]):
                break
    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    with torch.no_grad():
        pred = net(xv).numpy().reshape(-1)
    rho = Q.spearman(pred, y[va])
    onnx_path.parent.mkdir(parents=True, exist_ok=True)
    dummy = torch.zeros((1, X.shape[1]), dtype=torch.float32)
    torch.onnx.export(net, dummy, str(onnx_path), input_names=["pairs"], output_names=["key"],
                      dynamic_axes={"pairs": {0: "batch"}, "key": {0: "batch"}}, opset_version=int(tc["opset"]))
    return best, rho


def train_stage() -> Stage:
    """Per mesh and seed: the training rows (pair features of every training pose and group) and the oracle targets, one
    MLP, exported to ONNX. The rows are poses x G; a mesh above the row limit is INCOMPLETE."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        trained: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            groups = read_groups(fc.REPO / info["groups"])
            lab = ctx.out["labels"][mesh]
            rows = np.asarray(lab["train_rows"], np.int64)
            count = int(lab["groups"])
            if rows.size * count > int(CFG["train"]["max_rows"]):
                raise Incomplete(f"{mesh}: {rows.size * count} training rows, above the limit {CFG['train']['max_rows']}")
            depth = np.fromfile(ctx.root / lab["depth"], np.float32).reshape(rows.size, count)
            shader, texture = load_state(ctx.root / lab["state"], count)
            cams = read_poses(Path(info["poses"]))[rows]
            y = Q.rank_targets(depth, shader, texture, int(CFG["buckets"]))
            X = np.stack([Q.pair_features(cam, groups["centroid"], groups["normal"], groups["triangles"], shader, texture,
                                          info["rig_centre"], info["unit_radius"], CFG["shaders"], CFG["textures"])
                          for cam in cams])
            X2, y2 = X.reshape(-1, Q.FEATURES), y.reshape(-1)
            trained[mesh] = {}
            for s in seeds:
                path = ctx.stage_dir / mesh / f"net_seed{s}.onnx"
                held, rho = train_one(X2, y2, s, path)
                trained[mesh][str(s)] = {"onnx": path.relative_to(ctx.root).as_posix(), "heldout_mse": held,
                                         "heldout_spearman": rho}
                print(f"  {mesh} seed {s}: held-out MSE {held:.5f}, rank correlation with the oracle {_f(rho)}")
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: an MLP on the pair features regressing the oracle rank (torch, CPU), ONNX")


def orders_stage() -> Stage:
    """Per mesh and seed: the timed views (12 held-out directions at the far shells, plan 3.6), ONNX inference per view
    (time reported), the ablation keys, and the network-must-decide guard. Any guard problem ends the run BLOCKED."""
    def fn(ctx: Context):
        import onnxruntime as ort  # lazy, as the trainer
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        chosen = Q.pick_directions(ctx.out["direction_ids"], int(CFG["directions"]))
        out: Dict[str, Any] = {}
        violations: List[str] = []
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            groups = read_groups(fc.REPO / info["groups"])
            count = groups["centroid"].shape[0]
            lab = ctx.out["labels"][mesh]
            shader, texture = load_state(ctx.root / lab["state"], count)
            far = np.asarray(info["cap_far_rows"], np.int64)
            timed = Q.pick_rows(far, np.asarray(info["direction_id"], np.int64), chosen)
            if timed.size == 0:
                raise Incomplete(f"{mesh}: no held-out view in the chosen directions")
            poses = read_poses(Path(info["poses"]))
            cams = poses[timed]
            direction_of = dict(zip(far.tolist(), np.asarray(info["direction_id"], np.int64).tolist()))
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)  # main session fix 2026-11-15: the stage writes here
            rows_file = write_rows(folder / "timed_rows.txt", timed)
            distance = Q.distance_keys(cams, groups["centroid"])
            constant = Q.constant_keys(timed.size, count)
            rec: Dict[str, Any] = {"dir": folder.relative_to(ctx.root).as_posix(), "rows": rows_file.relative_to(ctx.root).as_posix(),
                                   "timed_rows": [int(r) for r in timed],
                                   "timed_directions": [int(direction_of[int(r)]) for r in timed],
                                   "timed_shells": [int(MS.load_mesh(mesh).shell_id[int(r)]) for r in timed],
                                   "keys": {}, "inference_ms_median": {}, "guard": {}}
            rec["keys"][CONSTANT_ARM] = write_matrix(folder / "keys_constant.bin", constant).relative_to(ctx.root).as_posix()
            rec["keys"][DISTANCE_ARM] = write_matrix(folder / "keys_distance.bin", distance).relative_to(ctx.root).as_posix()
            for s in seeds:
                sess = ort.InferenceSession(str(ctx.root / ctx.out["trained"][mesh][str(s)]["onnx"]),
                                            providers=["CPUExecutionProvider"])
                keys = np.empty((timed.size, count), np.float32)
                ms: List[float] = []
                for k, cam in enumerate(cams):
                    X = Q.pair_features(cam, groups["centroid"], groups["normal"], groups["triangles"], shader, texture,
                                        info["rig_centre"], info["unit_radius"], CFG["shaders"], CFG["textures"])
                    t0 = time.perf_counter()
                    keys[k] = sess.run(["key"], {"pairs": X})[0].reshape(-1)
                    ms.append((time.perf_counter() - t0) * 1e3)
                path = write_matrix(folder / f"keys_seed{s}.bin", keys)
                rec["keys"][learned_arm(s)] = path.relative_to(ctx.root).as_posix()
                rec["inference_ms_median"][str(s)] = float(np.median(ms)) if ms else float("nan")
                problems = Q.key_guard(keys, shader, texture, distance, buckets=int(CFG["buckets"]), tie_max=float(CFG["tie_max"]))
                rec["guard"][str(s)] = problems
                for p in problems:
                    violations.append(f"{mesh} seed {s}: {p}")
            out[mesh] = rec
            print(f"  {mesh}: {timed.size} held-out views in {len(chosen)} directions; guard "
                  f"{'passed' if not any(rec['guard'].values()) else 'FAILED'}")
        if violations:
            raise Incomplete("BLOCKED: degenerate network output (the run ends here, no verdict): " + "; ".join(violations))
        return {"orders": out, "timed_directions": [int(v) for v in chosen]}
    return Stage("orders", guarded(fn), "per mesh and seed: the keys of 12 held-out directions, the ablation keys, the "
                                        "network-must-decide guard")


def _timing_args(ctx: Context, mesh: str, info: Dict[str, Any], rec: Dict[str, Any], folder: Path) -> List[str]:
    """The tool's arguments for one mesh (plan 3.5): the time mode, the state file, the timed views and the arms."""
    arms: List[str] = ["--arm", f"{BASE_ARM}=statesort", "--arm", f"{BASE_ARM_B}=statesort2"]
    for s in ctx.p["seeds"]:
        arms += ["--arm", f"{learned_arm(s)}=learned:{ctx.root / rec['keys'][learned_arm(s)]}"]
    for arm in (CONSTANT_ARM, DISTANCE_ARM):
        arms += ["--arm", f"{arm}=learned:{ctx.root / rec['keys'][arm]}"]
    args = [TOOL, *info["mesh_args"], "--mode", "time", "--state", str(ctx.root / ctx.out["labels"][mesh]["state"]),
            "--poses", info["poses"], "--view-rows", str(ctx.root / rec["rows"]), "--max-group", str(int(CFG95["max_group"])),
            "--fovy", _num(info["fovy"]), "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])),
            "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])), "--draws", str(int(CFG["draws"])),
            "--order-seed", str(int(CFG["order_seed"])), "--buckets", str(int(CFG["buckets"])), *arms,
            "--out", str(folder / "run")]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    return args


def timing_stage() -> Stage:
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            info = ctx.out["meshes"][mesh]
            rec = ctx.out["orders"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            proc = fc.run(_timing_args(ctx, mesh, info, rec, folder), log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
            order_path = folder / "run_order.csv"
            if not order_path.is_file():
                raise fc.StepFailed(f"{mesh}: the tool wrote no {order_path.name} (exit {proc.returncode})")
            header, rows = Q.read_order_csv(order_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = Q.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=int(ctx.p["repeats"]), draws=int(CFG["draws"]),
                                         allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: order.csv header: " + "; ".join(problems))
            G.check_rows(rows, rec["timed_rows"], arm_names([int(s) for s in ctx.p["seeds"]]))
            timed[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "order": order_path.relative_to(ctx.root).as_posix(),
                           "header": dict(header)}
            print(f"  {mesh}: {len(rec['timed_rows'])} views timed, {len(rows)} rows")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool with statesort, statesort_b, the learned arms and the ablations; "
                                        "header and rows checked")


def mesh_sums(rows: List[Dict[str, Any]], views: List[int], directions: np.ndarray, ids: np.ndarray,
              arms: List[str]) -> Dict[str, np.ndarray]:
    """Per-direction sums of each arm's per-view median ns per draw, over the shared direction ids."""
    return {arm: P.direction_sums(G.series(rows, arm, views, "gpu_ns_median"), directions, ids) for arm in arms}


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["timed_directions"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = arm_names(seeds)
        learned = [learned_arm(s) for s in seeds]
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        problems: List[str] = []
        for mesh in order:
            info, rec = ctx.out["meshes"][mesh], ctx.out["orders"][mesh]
            views = [int(v) for v in rec["timed_rows"]]
            directions = np.asarray(rec["timed_directions"], np.int64)
            _, rows = Q.read_order_csv(ctx.root / ctx.out["timed"][mesh]["order"])
            sums[mesh] = mesh_sums(rows, views, directions, ids, arms)
            diff = [r["diff_pixels_vs_statesort"] for r in rows if r["arm"] == learned_arm(seeds[0])]
            # Reported only (audit S2-3): the learned / state sort GPU ratio per distance shell (seed 1337), and CPU means.
            shells = [int(x) for x in rec["timed_shells"]]
            shell_ratio = {}
            for sh in sorted(set(shells)):
                vs = [v for v, x in zip(views, shells) if x == sh]
                # G.series requires the arm's rows to be exactly the views asked for: keep this shell's rows only
                # (main session fix 2026-11-15; reported only).
                keep = set(vs)
                sh_rows = [r for r in rows if int(r["view"]) in keep]
                shell_ratio[str(sh)] = float(G.series(sh_rows, learned_arm(seeds[0]), vs, "gpu_ns_median").mean()
                                             / G.series(sh_rows, BASE_ARM, vs, "gpu_ns_median").mean())
            cpu_mean = {a: float(np.mean([r["cpu_ns_median"] for r in rows if r["arm"] == a])) for a in arms}
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"], "shell_ratio": shell_ratio, "cpu_ns_mean": cpu_mean,
                "switches": {a: float(np.mean([r["state_switches"] for r in rows if r["arm"] == a])) for a in arms},
                "gpu_ns_mean": {a: float(G.series(rows, a, views, "gpu_ns_median").mean()) for a in arms},
                "diff_pixels_mean_seed1337": float(np.mean(diff)) if diff else float("nan"),
                "inference_ms_median": rec["inference_ms_median"]}
        # The distance ablation must differ from the state sort per view (draw calls and state switches, not float sums),
        # and must beat it on at least one view (owner re-audit S2-4 and the quick-run check).
        for mesh in order:
            _, mesh_rows = Q.read_order_csv(ctx.root / ctx.out["timed"][mesh]["order"])
            per_view = {}
            for r in mesh_rows:
                per_view.setdefault(r["view"], {})[r["arm"]] = r
            if not any(v[DISTANCE_ARM]["draw_calls"] != v[BASE_ARM]["draw_calls"]
                       or v[DISTANCE_ARM]["state_switches"] != v[BASE_ARM]["state_switches"] for v in per_view.values()):
                problems.append(f"{mesh}: the distance ablation has the same draw calls and switches as the state sort on "
                                "every view (the arms did not differ)")
            if ctx.mode == "quick" and not any(v[DISTANCE_ARM]["gpu_ns_median"] < v[BASE_ARM]["gpu_ns_median"]
                                               for v in per_view.values()):
                problems.append(f"{mesh}: the distance ablation beats the state sort on no view (the quick-run check)")
        draws = K.split_bootstrap_draws(len(ids), BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m][BASE_ARM_B] for m in meshes}, {m: sums[m][BASE_ARM] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(learned, BASE_ARM, meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"learned_vs_statesort_each_seed": {a: pooled([a], BASE_ARM, meshes) for a in learned},
                                        "constant_vs_statesort": pooled([CONSTANT_ARM], BASE_ARM, meshes),
                                        "distance_vs_statesort": pooled([DISTANCE_ARM], BASE_ARM, meshes)}}
            ctx.metrics[f"median_ratio_vs_statesort_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_statesort_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, learned / state sort {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        for mesh in order:
            renderer = G.renderer_problem(ctx.out["timed"][mesh]["header"], CFG["renderer_required"])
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
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the state sort, the pooled worst-seed median of the "
                                       "learned order and its joint CI; the ablations reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_statesort": u["gate"]["median"],
                         "ci_upper_vs_statesort": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / state sort (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", "Reported, never gated (pooled ratio against the state sort, per tier):", ""]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"- {unit}: constant key {_f(r['constant_vs_statesort']['median'])}, distance order "
                         f"{_f(r['distance_vs_statesort']['median'])}, learned per seed "
                         + ", ".join(f"{a} {_f(v['median'])}" for a, v in r["learned_vs_statesort_each_seed"].items()))
        lines += ["", f"CI: 95 % percentile bootstrap, the shared held-out direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). {CFG['draws']} passes per timer query, "
                  f"{CFG['warmup']} warm-up and {ctx.p['repeats']} timed rounds, order seed {CFG['order_seed']}; the state "
                  "ids are synthetic (plan section 3.2).", "",
                  "## Per shell and CPU (reported, never gated)", "",
                  "| mesh | learned / state sort GPU per distance shell (seed 1337) | CPU submission ns per draw, mean (state sort / learned seed 1337 / distance) |",
                  "|---|---|---|"]
        for m, s_ in per_mesh.items():
            shell_text = ", ".join(f"shell {k}: {_f(v)}" for k, v in s_["shell_ratio"].items())
            cpu_text = f"{s_['cpu_ns_mean'][BASE_ARM]:.0f} / {s_['cpu_ns_mean'][learned_arm(int(ctx.p['seeds'][0]))]:.0f} / {s_['cpu_ns_mean'][DISTANCE_ARM]:.0f}"
            lines.append(f"| {m} | {shell_text} | {cpu_text} |")
        lines += ["",
                  "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | state switches (state sort) | state switches (learned, seed 1337) | "
                  "state sort GPU ns per draw (mean) | learned GPU ns per draw (seed 1337, mean) | pixels differing "
                  "(learned, seed 1337, mean) | ONNX ms per view (seed 1337) |",
                  "|---|---|---:|---:|---:|---:|---:|---:|---:|"]
        first = learned_arm(int(ctx.p["seeds"][0]))
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['switches'][BASE_ARM]:.1f} | "
                         f"{s['switches'][first]:.1f} | {s['gpu_ns_mean'][BASE_ARM]:.1f} | "
                         f"{s['gpu_ns_mean'][first]:.1f} | {_f(s['diff_pixels_mean_seed1337'])} | "
                         f"{_f(s['inference_ms_median'].get(str(ctx.p['seeds'][0])))} |")
        lines += ["", "## What this does not say", "",
                  "- The state ids are synthetic (section 3.2); a real scene's material count and bind cost are not measured.",
                  "- The state sort is the usual engine key, not the best one; the learned order must beat it, not an oracle.",
                  "- Overdraw is not counted; the GPU time includes it implicitly, no per-pixel counter is read.",
                  "- Image quality (pixel differences against the state sort) is reported by the tool, never gated.",
                  "- The timing is hot, as in ideas 92 and 97; one RTX 3080 Laptop.",
                  "- The reduced design (plan section 3) uses 12 held-out directions, 3 meshes per tier and 3 seeds.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        # A PASS is unearned when an ablation is at least as fast as the learned order on some tier: the verdict is kept and
        # the note records it (owner re-audit S1-3).
        unearned: List[str] = []
        if result.verdict == "PASS":
            for unit, u in units.items():
                for name in ("constant_vs_statesort", "distance_vs_statesort"):
                    ablation = u["reported"][name]["median"]
                    if np.isfinite(ablation) and ablation <= u["gate"]["median"]:
                        unearned.append(f"{unit}: {name} {ablation:.4f} is at least as fast as the learned order "
                                        f"{u['gate']['median']:.4f}")
        note = DECLARED
        if unearned:
            note = DECLARED + " UNEARNED PASS: an ablation is at least as fast as the learned order (" + "; ".join(unearned) + ")"
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95,
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in [*CFG["pins"], CFG["tool"],
                                           *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
                                           *(k for r in CFG["source_runs"].values() for k in r["group_pins"])]}),
    # Full: idea 96's 9 merged meshes (3 per tier), all three seeds, 2 warm-up and 10 timed rounds of 64 passes.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["train_seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_train_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), labels_stage(), train_stage(), orders_stage(), timing_stage(), score_stage(),
          summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
