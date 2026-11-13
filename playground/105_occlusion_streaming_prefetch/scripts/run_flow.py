"""
Idea 105 - predictive loading of tree nodes for scenes bigger than GPU memory. Per size tier, on idea 96's 9 merged meshes,
a GPU budget of 25 % of each mesh's node bytes holds the nodes the camera paths need. Load on demand with least-recently-used
eviction (the denominator) is replayed against the same budget with a network's prefetch (at most 5 % of the budget per
frame), and the critical-path upload times are timed on the RTX 3080 by idea 105's tool (build-variants/x105). Plan:
.ignore/implementation/plan_occlusion_streaming_prefetch.md (sections 2, 3).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93). Idea 100's flow is loaded the same way (it loads idea 96's); its node_core (build_tree, node_labels,
camera_features), train_nodes (split_holdout) and groups, tree and rows helpers are used through it. Idea 99's live_core
gives split_camera_paths and frame_sums. Also used: idea 93's pooled_core (P), idea 56's bootstrap draws (K), idea 73's CI
constants (BAR), idea 87's gpu_core (G), idea 95's size_core (Z). Nothing of theirs is edited.

    source      the pins and the recorded outputs of idea 96 (inputs) and idea 95 (prepare), read, not re-run
    tool        idea 105's tool at its pin, then --self-check; idea 100's labels tool at its pin, then --self-check
    tree        per mesh: idea 100's tree over idea 79's groups (build_tree), saved
    paths       per mesh: the gated camera paths (seed 20261299) and the training paths (seed 20261298), poses written
    labels      per mesh: the ray-visible groups of every path frame (idea 100's --mode labels), the needed nodes
    train       per mesh and seed: the prefetch network on the training paths (targets: needed within 60 frames), ONNX,
                and its keep probabilities on the gated paths
    schedule    per mesh: the simulated upload schedules (load on demand, once per replay; learned per seed), CSV for the tool
    timing      per mesh: idea 105's tool replays the schedules on the RTX 3080 (header and rows checked)
    score       per tier: the pooled A/A control, the pooled worst-seed median and its joint CI over the paths
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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

import prefetch_core as Q  # noqa: E402  (this idea's gate, node bytes, simulation, targets and features)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "prefetch.json").read_text(encoding="utf-8"))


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
F100 = _load("idea100_flow", CFG["idea100_flow"])
L99 = _load("idea99_live_core", CFG["idea99_live_core"])
F95, F93, F92 = F96.F95, F96.F93, F96.F92
G, Z = F96.G, F96.Z
P, K, BAR = F93.P, F92.K, F92.BAR
Q100, TN = F100.Q, F100.TN  # idea 100's node_core and train_nodes, as its flow imports them
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json (the labels' max group, as idea 96 drew with it)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
LABEL_TOOL = fc.REPO / CFG["label_tool"]
guarded = F95.guarded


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


POSES_HEADER = "index,px,py,pz,tx,ty,tz,ux,uy,uz,fovy,azimuth_deg,elevation_deg,radius"  # nosp::spatial::ReadPosesCsv
FRAMES_COLUMNS = ("frame", "path", "policy", "critical_bytes", "prefetch_bytes", "critical_ns", "prefetch_ns")
FRAMES_HEADER_KEYS = ("renderer", "vendor", "power_start", "power_end", "order_seed", "warmup", "repeats")


def write_poses(path: Path, cameras: np.ndarray, target: Any, fovy: float) -> Path:
    """A poses CSV in the layout the tools read (nosp::spatial::ReadPosesCsv, idea 95's poses.csv): one row per path frame,
    the camera position, its target (the rig centre), up (0, 1, 0), the field of view and the azimuth, elevation and radius
    of the camera about the target (the tool reads them but does not use them)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    t = np.asarray(target, np.float64).reshape(3)
    lines = ["# idea 105 camera poses (path frames, cameras looking at the rig centre)", POSES_HEADER]
    for i, c in enumerate(np.asarray(cameras, np.float64).reshape(-1, 3)):
        d = c - t
        radius = float(np.linalg.norm(d))
        azimuth = math.degrees(math.atan2(float(d[2]), float(d[0])))
        elevation = math.degrees(math.asin(float(d[1]) / radius))
        lines.append(f"{i},{c[0]:.9g},{c[1]:.9g},{c[2]:.9g},{t[0]:.9g},{t[1]:.9g},{t[2]:.9g},0,1,0,{float(fovy):.9g},"
                     f"{azimuth:.9g},{elevation:.9g},{radius:.9g}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def read_frames_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_frames.csv of the timing tool (nosp_x105_prefetch.cpp): (header, rows), each row typed by FRAMES_COLUMNS."""
    with open(path, encoding="utf-8", newline="") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != FRAMES_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(FRAMES_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    try:
        for r in reader:
            rows.append({"frame": int(r["frame"]), "path": int(r["path"]), "policy": r["policy"],
                         "critical_bytes": int(r["critical_bytes"]), "prefetch_bytes": int(r["prefetch_bytes"]),
                         "critical_ns": float(r["critical_ns"]), "prefetch_ns": float(r["prefetch_ns"])})
    except (KeyError, ValueError, TypeError) as exc:
        raise fc.StepFailed(f"{path}: a row does not parse ({exc})") from exc
    return header, rows


def frames_header_problems(header: Mapping[str, str], *, order_seed: int, warmup: int, repeats: int,
                           allow_battery: bool = False) -> List[str]:
    """The timing tool's header checks (its keys, not idea 87's draw header: there are no draws or adjacent draws here)."""
    missing = [k for k in FRAMES_HEADER_KEYS if k not in header]
    if missing:
        return [f"header lacks {missing}"]
    problems: List[str] = []
    for key, want in (("order_seed", order_seed), ("warmup", warmup), ("repeats", repeats)):
        if G._int_or_none(header[key]) != int(want):
            problems.append(f"{key} {header[key]!r}, expected {want}")
    if not allow_battery:
        for key in ("power_start", "power_end"):
            if header[key] != "1":
                problems.append(f"{key} {header[key]!r}: not on AC power (expected 1)")
    return problems


def write_schedule(path: Path, rows: Sequence[Mapping[str, Any]]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["frame", "path", "policy", "kind", "bytes"])
        w.writeheader()
        w.writerows(rows)
    return path


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/prefetch.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def _sim_arrays(name: str, res: Mapping[str, Any]) -> Dict[str, np.ndarray]:
    return {f"{name}_critical": np.asarray(res["critical"], np.int64),
            f"{name}_prefetch": np.asarray(res["prefetched"], np.int64)}


def check_frames(rows: Sequence[Mapping[str, str]], sim: Mapping[str, np.ndarray], policies: Sequence[str],
                 frames: int) -> List[str]:
    """Each policy's rows: one per frame, in frame order, with the same bytes the simulation wrote for that frame."""
    problems: List[str] = []
    for name in policies:
        mine = [r for r in rows if r["policy"] == name]
        if len(mine) != frames:
            problems.append(f"{name}: {len(mine)} frame rows, expected {frames}")
            continue
        if [int(r["frame"]) for r in mine] != list(range(frames)):
            problems.append(f"{name}: frame column is not 0..{frames - 1} in order")
            continue
        crit = np.asarray([int(r["critical_bytes"]) for r in mine], np.int64)
        pre = np.asarray([int(r["prefetch_bytes"]) for r in mine], np.int64)
        if not np.array_equal(crit, sim[f"{name}_critical"]) or not np.array_equal(pre, sim[f"{name}_prefetch"]):
            problems.append(f"{name}: the tool's bytes per frame differ from the simulated schedule")
    return problems


def train_prefetch_net(features: Any, targets: Any, *, seed: int, cfg: Dict[str, Any], out_dir: Any) -> Dict[str, Any]:
    """The prefetch network: N_FEATURES inputs per frame, one logit per node (multi-label: needed within the horizon). Trained
    as idea 100's train_node_net: BCE with a positive weight from the label balance, Adam, full batch, early stop on the
    held-out tenth (idea 100's split_holdout), the lowest held-out loss kept, exported to out_dir/prefetch_seed{seed}.onnx
    (input "camera" (batch, 8), output "keep_prob" (batch, N), sigmoid). torch is imported here only; the seed fixes the
    weights (torch.manual_seed) and the held-out split. Returns the record the flow stores."""
    x_np = np.asarray(features, np.float32)
    y_np = np.asarray(targets, bool)
    if x_np.ndim != 2 or x_np.shape[1] != Q.N_FEATURES or x_np.shape[0] < 2:
        raise ValueError(f"features must be (P, {Q.N_FEATURES}) with at least 2 rows, got {x_np.shape}")
    if y_np.ndim != 2 or y_np.shape[0] != x_np.shape[0] or y_np.shape[1] == 0:
        raise ValueError(f"targets must be (P, N) with P = {x_np.shape[0]}, got {y_np.shape}")
    fit, held = TN.split_holdout(x_np.shape[0], seed, float(cfg["val_fraction"]))

    import torch
    from torch import nn
    from torch.nn import functional as F

    torch.set_num_threads(int(cfg["threads"]))
    torch.manual_seed(int(seed))
    n_nodes = int(y_np.shape[1])
    layers: list = []
    prev = Q.N_FEATURES
    for width in cfg["hidden"]:
        layers += [nn.Linear(prev, int(width)), nn.ReLU()]
        prev = int(width)
    layers.append(nn.Linear(prev, n_nodes))
    net = nn.Sequential(*layers)
    parameters = int(sum(int(p.numel()) for p in net.parameters()))

    class ExportWrapper(nn.Module):
        def __init__(self, inner: nn.Module) -> None:
            super().__init__()
            self.inner = inner

        def forward(self, h):  # type: ignore[no-untyped-def]
            return torch.sigmoid(self.inner(h))

    y_fit = y_np[fit].astype(np.float32)
    pos = y_fit.sum(axis=0)
    neg = float(fit.size) - pos
    pos_weight = torch.from_numpy((neg / np.maximum(pos, 1.0)).astype(np.float32))
    x_fit, x_held = torch.from_numpy(x_np[fit]), torch.from_numpy(x_np[held])
    y_fit_t = torch.from_numpy(y_fit)
    y_held_t = torch.from_numpy(y_np[held].astype(np.float32))

    optimizer = torch.optim.Adam(net.parameters(), lr=float(cfg["learning_rate"]))
    max_steps, patience = int(cfg["max_steps"]), int(cfg["patience"])
    best_state = None
    best_loss = float("inf")
    best_step = 0
    stale = 0
    losses: list = []
    steps_run = 0
    for step in range(1, max_steps + 1):
        net.train()
        logits = net(x_fit)
        loss = F.binary_cross_entropy_with_logits(logits, y_fit_t, pos_weight=pos_weight)
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
        losses.append(float(loss.item()))
        steps_run = step
        net.eval()
        with torch.no_grad():
            val = float(F.binary_cross_entropy_with_logits(net(x_held), y_held_t, pos_weight=pos_weight).item())
        if val < best_loss:
            best_loss, best_step, stale = val, step, 0
            best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        else:
            stale += 1
            if stale >= patience:
                break

    if best_state is not None:
        net.load_state_dict(best_state)
    net.eval()
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    onnx_path = out_path / f"prefetch_seed{int(seed)}.onnx"
    wrapper = ExportWrapper(net)
    wrapper.eval()
    torch.onnx.export(wrapper, (torch.zeros(2, Q.N_FEATURES),), str(onnx_path), input_names=["camera"],
                      output_names=["keep_prob"], dynamic_axes={"camera": {0: "batch"}, "keep_prob": {0: "batch"}},
                      opset_version=17, dynamo=False)
    return {"onnx": str(onnx_path), "parameters": parameters, "first_loss": losses[0], "final_loss": losses[-1],
            "best_step": int(best_step), "steps_run": int(steps_run), "val_loss": float(best_loss),
            "fit_rows": int(fit.size), "held_rows": int(held.size), "threads": int(torch.get_num_threads()),
            "torch_version": str(torch.__version__)}


_SESSIONS: Dict[str, Any] = {}


def predict_probs(onnx_path: Any, features: Any) -> np.ndarray:
    """float32 (V, N) keep probabilities from the exported graph, CPU provider, one thread, in input order."""
    import onnxruntime as ort

    key = str(onnx_path)
    if key not in _SESSIONS:
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        _SESSIONS[key] = ort.InferenceSession(key, options, providers=["CPUExecutionProvider"])
    x = np.asarray(features, np.float32)
    if x.ndim != 2 or x.shape[1] != Q.N_FEATURES or x.shape[0] == 0:
        raise ValueError(f"features must be a non-empty (V, {Q.N_FEATURES}) array, got {x.shape}")
    out = _SESSIONS[key].run(["keep_prob"], {"camera": x})[0]
    return np.asarray(out, np.float32).reshape(x.shape[0], -1)


def _features(cams: np.ndarray, pids: np.ndarray, rig: Any, unit: float) -> np.ndarray:
    cf = Q100.camera_features(cams, rig, unit)
    return Q.prefetch_features(cf, cams, pids, unit, int(CFG["velocity_frames"]))


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode (inputs) and idea 95's (prepare), read: every pinned file checked, then the
    outputs taken as they are: the meshes' geometry, the group tables and each mesh's unit radius and cap lowest y."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], **run["group_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs",) if s not in st96] + [s for s in ("prepare",) if s not in st95]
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
            raise fc.StepFailed("configs/prefetch.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(expected_groups)}")
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "unit_radius": float(prep95[m]["unit_radius"]), "cap_min_y": float(prep95[m]["cap_min_y"]),
                         "groups": (source95_root(ctx) / prep95[m]["dir"] / "groups.csv").relative_to(fc.REPO).as_posix()}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's groups.csv pinned for each")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins and idea 96's and idea 95's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        for tool, sha, rel, build in ((TOOL, CFG["tool_sha256"], CFG["tool"], "playground/105_occlusion_streaming_prefetch/cpp/build_tool.bat"),
                                      (LABEL_TOOL, CFG["label_tool_sha256"], CFG["label_tool"],
                                       "playground/100_occlusion_node_pruning/cpp/build_tool.bat")):
            if not tool.is_file():
                raise Incomplete(f"{rel} is not built; build it with {build}")
            if not sha:
                raise Incomplete(f"configs/prefetch.json pin for {rel} is empty; pin it ({fc.sha256_file(tool)})")
            if fc.sha256_file(tool) != sha:
                raise fc.StepFailed(f"{rel} is {fc.sha256_file(tool)}, pinned {sha}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        log_label = ctx.stage_dir / "self_check_labels.log"
        fc.run([LABEL_TOOL, "--self-check"], log=log_label)
        return {"tool": CFG["tool"], "label_tool": CFG["label_tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "idea 105's tool and idea 100's labels tool at their pins, then their --self-check")


def tree_stage() -> Stage:
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centroid, triangles = F100.read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = Q100.build_tree(centroid, triangles)
            path = ctx.stage_dir / m / "tree.npz"
            F100.save_tree(path, tree, removable)
            trees[m] = {"file": _rel(ctx, path), "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: idea 100's binary tree over idea 79's group centroids (build_tree)")


def paths_stage() -> Stage:
    """Per mesh: the gated camera paths and the training paths inside the far shells and the cap (idea 99's
    split_camera_paths, from idea 96's rig centre and distances and idea 95's cap lowest y), as npz and as a poses CSV."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rec: Dict[str, Any] = {}
            for name, seed, count in (("gated", CFG["path_seed"], CFG["paths"]),
                                      ("train", CFG["train_path_seed"], CFG["train_paths"])):
                rows = L99.split_camera_paths(info["rig_centre"], info["distances"], info["cap_min_y"], int(seed),
                                              paths=int(count), frames=int(CFG["frames"]))
                cams = np.asarray(rows[:, 2:5], np.float64)
                pids = np.asarray(rows[:, 1], np.int64)
                npz = folder / f"{name}_paths.npz"
                np.savez(npz, cameras=cams, path=pids, frame=np.asarray(rows[:, 0], np.int64))
                poses = write_poses(folder / f"{name}_poses.csv", cams, info["rig_centre"], info["fovy"])
                rec[name] = {"file": _rel(ctx, npz), "poses": _rel(ctx, poses), "rows": int(rows.shape[0]),
                             "paths": int(count)}
            out[m] = rec
            print(f"  {m}: {rec['gated']['rows']} gated and {rec['train']['rows']} training camera positions")
        return {"paths": out}
    return Stage("paths", guarded(fn), "per mesh, the gated and the training camera paths (seeds from the config)")


def labels_stage() -> Stage:
    """Per mesh and path set: idea 100's tool in --mode labels on every path frame (the ray-visible groups), then the needed
    nodes of each frame (idea 100's node_labels over those groups). Each run's rows and byte count are checked."""
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree, _ = F100.load_tree(ctx.root / ctx.out["trees"][m]["file"])
            groups = int(ctx.out["trees"][m]["groups"])
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rec: Dict[str, Any] = {}
            for name in ("gated", "train"):
                p = ctx.out["paths"][m][name]
                n_rows = int(p["rows"])
                rows = np.arange(n_rows, dtype=np.int64)
                rows_file = F100.write_rows(folder / f"{name}_rows.txt", rows)
                prefix = folder / f"labels_{name}"
                fc.run([LABEL_TOOL, *info["mesh_args"], "--mode", "labels", "--poses", str(ctx.root / p["poses"]),
                        "--view-rows", str(rows_file), "--rays", str(int(CFG["rays"])),
                        "--max-group", str(int(CFG95["max_group"])), "--fovy", _num(info["fovy"]),
                        "--out", str(prefix)], log=folder / f"labels_{name}.log")
                vis_path, rows_out = Path(f"{prefix}_visible.bin"), Path(f"{prefix}_rows.txt")
                if not (vis_path.is_file() and rows_out.is_file()):
                    raise fc.StepFailed(f"{m}: the labels mode wrote no {vis_path.name} or no {rows_out.name}")
                if vis_path.stat().st_size != n_rows * groups:
                    raise fc.StepFailed(f"{m}: {vis_path.name} is {vis_path.stat().st_size} bytes, expected "
                                        f"{n_rows} x {groups}")
                got = [int(x) for x in rows_out.read_text(encoding="utf-8").split()]
                if got != [int(v) for v in rows]:
                    raise fc.StepFailed(f"{m}: {rows_out.name} does not list the {name} rows in order")
                visible = np.fromfile(vis_path, np.uint8).reshape(n_rows, groups).astype(bool)
                needed = Q100.node_labels(visible, tree)
                npz = folder / f"needed_{name}.npz"
                np.savez_compressed(npz, needed=needed)
                rec[name] = {"needed": _rel(ctx, npz), "frames": n_rows, "nodes": int(needed.shape[1]),
                             "visible_share": float(visible.mean())}
            labels[m] = rec
            print(f"  {m}: needed nodes on {rec['gated']['frames']} gated and {rec['train']['frames']} training frames")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the ray-visible groups of every path frame and the needed tree nodes")


def train_stage() -> Stage:
    """Per mesh and seed: the prefetch network on the training paths (features: idea 100's camera features and the velocity;
    targets: needed within the horizon), its keep probabilities on the gated paths (saved for the schedule)."""
    def fn(ctx: Context):
        cfg = {"hidden": [int(w) for w in CFG["hidden"]], "learning_rate": float(CFG["learning_rate"]),
               "max_steps": int(ctx.p["max_steps"]), "patience": int(CFG["patience"]),
               "val_fraction": float(CFG["val_fraction"]), "threads": int(CFG["threads"])}
        trained: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            unit = float(info["unit_radius"])
            tr = np.load(ctx.root / ctx.out["paths"][m]["train"]["file"])
            ga = np.load(ctx.root / ctx.out["paths"][m]["gated"]["file"])
            feats_tr = _features(tr["cameras"], tr["path"], info["rig_centre"], unit)
            feats_g = _features(ga["cameras"], ga["path"], info["rig_centre"], unit)
            need_tr = np.load(ctx.root / ctx.out["labels"][m]["train"]["needed"])["needed"]
            targets = Q.prefetch_targets(need_tr, tr["path"], int(CFG["horizon_frames"]))
            per_seed: Dict[str, Any] = {}
            for seed in ctx.p["seeds"]:
                out = ctx.stage_dir / m / f"seed{int(seed)}"
                res = train_prefetch_net(feats_tr, targets, seed=int(seed), cfg=cfg, out_dir=out)
                probs = predict_probs(res["onnx"], feats_g)
                probs_path = ctx.stage_dir / m / f"probs_seed{int(seed)}.npy"
                probs_path.parent.mkdir(parents=True, exist_ok=True)
                np.save(probs_path, probs)
                per_seed[str(seed)] = {"onnx": _rel(ctx, Path(res["onnx"])), "probs": _rel(ctx, probs_path),
                                       "first_loss": float(res["first_loss"]), "final_loss": float(res["final_loss"]),
                                       "val_loss": float(res["val_loss"]), "best_step": int(res["best_step"]),
                                       "steps_run": int(res["steps_run"]), "parameters": int(res["parameters"]),
                                       "fit_rows": int(res["fit_rows"]), "held_rows": int(res["held_rows"]),
                                       "target_share": float(targets.mean()), "threads": int(res["threads"]),
                                       "torch_version": res["torch_version"]}
                print(f"  {m} seed {seed}: loss {res['first_loss']:.4f} -> {res['final_loss']:.4f}, best step "
                      f"{res['best_step']} of {res['steps_run']}")
            trained[m] = per_seed
        return {"trained": trained}
    return Stage("train", guarded(fn), "per mesh and seed: the prefetch network (ONNX) on the training paths, and its keep "
                                       "probabilities on the gated paths")


def schedule_stage() -> Stage:
    """Per mesh: the budget (25 % of the node bytes) and the prefetch bytes per frame (5 % of the budget); the simulated
    upload schedules: load on demand (written twice, as lru_demand and lru_demand_b, for the A/A control) and the learned
    prefetch per seed. One CSV for the tool and the simulated bytes per frame (checked against the tool's rows later)."""
    def fn(ctx: Context):
        sched: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info = ctx.out["meshes"][m]
            tree, _ = F100.load_tree(ctx.root / ctx.out["trees"][m]["file"])
            nb = Q.node_bytes(tree.group, tree.triangles, int(CFG["bytes_per_triangle"]))
            total = int(nb.sum())
            budget = int(float(CFG["budget_fraction"]) * total)
            pf = int(float(CFG["prefetch_fraction"]) * budget)
            if budget <= 0:
                raise fc.StepFailed(f"{m}: the GPU budget is {budget} bytes")
            ga = np.load(ctx.root / ctx.out["paths"][m]["gated"]["file"])
            pids = np.asarray(ga["path"], np.int64)
            needed = np.load(ctx.root / ctx.out["labels"][m]["gated"]["needed"])["needed"]
            try:
                lru = Q.simulate(needed, None, nb, budget, 0, "lru_demand")
                rows = Q.schedule_rows("lru_demand", lru["events"], pids) + \
                    Q.schedule_rows("lru_demand_b", lru["events"], pids)
                arrays = {**_sim_arrays("lru_demand", lru), **_sim_arrays("lru_demand_b", lru)}
                names = ["lru_demand", "lru_demand_b"]
                for seed in ctx.p["seeds"]:
                    probs = np.load(ctx.root / ctx.out["trained"][m][str(seed)]["probs"])
                    res = Q.simulate(needed, probs, nb, budget, pf, "learned_prefetch")
                    name = f"learned_seed{int(seed)}"
                    rows += Q.schedule_rows(name, res["events"], pids)
                    arrays.update(_sim_arrays(name, res))
                    names.append(name)
            except ValueError as e:
                raise fc.StepFailed(f"{m}: {e}") from e
            folder = ctx.stage_dir / m
            csv_path = write_schedule(folder / "schedule.csv", rows)
            sim_path = folder / "sim.npz"
            np.savez(sim_path, **arrays)
            sched[m] = {"schedule": _rel(ctx, csv_path), "sim": _rel(ctx, sim_path), "policies": names,
                        "budget_bytes": budget, "prefetch_bytes": pf, "node_bytes_total": total,
                        "uploads": len(rows), "frames": int(pids.size)}
            print(f"  {m}: budget {budget} bytes, prefetch {pf} bytes per frame, {len(rows)} schedule rows")
        return {"sched": sched}
    return Stage("schedule", guarded(fn), "per mesh: the simulated upload schedules (load on demand twice, learned per seed) "
                                          "and the tool's CSV")


def timing_stage() -> Stage:
    """Per mesh: idea 105's tool replays the schedules on the RTX 3080 (power, renderer and order checks on its header, the
    keys it writes); the frame rows are checked against the simulated bytes of every policy. The flags are exactly the
    tool's ParseArgs flags (nosp_x105_prefetch.cpp: --schedule, --budget-bytes, --warmup, --repeats, --order-seed, --out)."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            s = ctx.out["sched"][m]
            prefix = folder / "run"
            args = [TOOL, "--schedule", str(ctx.root / s["schedule"]), "--budget-bytes", str(int(s["budget_bytes"])),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--order-seed", str(int(CFG["order_seed"])), "--out", str(prefix)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            frames_path = Path(f"{prefix}_frames.csv")
            if not frames_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {frames_path.name} (exit {proc.returncode})")
            header, rows = read_frames_csv(frames_path)
            renderer = G.renderer_problem(header, CFG["renderer_required"])
            if renderer:
                raise Incomplete(f"{m}: {renderer}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = frames_header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                              repeats=int(ctx.p["repeats"]), allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: frames header: " + "; ".join(problems))
            sim = dict(np.load(ctx.root / s["sim"]))
            checks = check_frames(rows, sim, s["policies"], int(s["frames"]))
            if checks:
                raise fc.StepFailed(f"{m}: frame rows: " + "; ".join(checks))
            timed[m] = {"dir": _rel(ctx, folder), "frames": _rel(ctx, frames_path), "header": dict(header)}
            print(f"  {m}: timed on the discrete GPU, {len(s['policies'])} policies x {s['frames']} frames")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool replays the schedules on the RTX 3080; header and rows checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (load on demand replayed twice), the pooled worst-seed median of learned / load on
    demand over the paths' critical-path times with its joint CI (idea 93's pooled_core, idea 56's draws); reported figures."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.arange(int(CFG["paths"]), dtype=np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [f"learned_seed{s}" for s in seeds]
        names = ["lru_demand", "lru_demand_b", *nets]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info = ctx.out["meshes"][m]
            _, rows = read_frames_csv(ctx.root / ctx.out["timed"][m]["frames"])
            sums[m] = {}
            for name in names:
                mine = [r for r in rows if r["policy"] == name]
                sums[m][name] = L99.frame_sums([float(r["critical_ns"]) for r in mine], [int(r["path"]) for r in mine], ids)
            lru_rows = [r for r in rows if r["policy"] == "lru_demand"]
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"],
                           "critical_bytes_lru_mean": float(np.mean([int(r["critical_bytes"]) for r in lru_rows])),
                           "critical_bytes_learned_mean": float(np.mean([int(r["critical_bytes"]) for r in rows
                                                                         if r["policy"] in nets])),
                           "prefetch_bytes_learned_mean": float(np.mean([int(r["prefetch_bytes"]) for r in rows
                                                                         if r["policy"] in nets])),
                           "critical_ns_lru_mean": float(sums[m]["lru_demand"].mean())}
        draws = K.split_bootstrap_draws(ids.size, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(num_names: List[str], den_name: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_names] for m in meshes},
                                      {m: sums[m][den_name] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["lru_demand_b"] for m in meshes}, {m: sums[m]["lru_demand"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(nets, "lru_demand", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {n: pooled([n], "lru_demand", meshes) for n in nets}}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled learned / load on demand {_f(gate['median'])} (CI upper "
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
        # Every figure above is kept either way; a failing control or a short tier says nothing about the policies.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI; "
                                       "reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads(Path(ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | learned / load on demand (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the paths resampled jointly across the tier's meshes "
                  f"({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Budget {CFG['budget_fraction']} of each mesh's node "
                  f"bytes, prefetch {CFG['prefetch_fraction']} of the budget per frame, horizon {CFG['horizon_frames']} frames.",
                  "", "## Per tier, reported with the gate", "",
                  "| tier | " + " | ".join(f"learned seed {s} / load on demand" for s in ctx.p["seeds"]) + " |",
                  "|---|" + "---:|" * len(ctx.p["seeds"])]
        for unit, u in units.items():
            cells = " | ".join(_f(u["reported"][f"learned_seed{int(s)}"]["median"]) for s in ctx.p["seeds"])
            lines.append(f"| {unit} | {cells} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | critical bytes per frame: load on demand | learned (mean of seeds) | "
                  "prefetch bytes per frame (mean of seeds) | load on demand critical ns per path |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s = per_mesh[m]
                lines.append(f"| {m} | {unit} | {s['triangles']} | {s['critical_bytes_lru_mean']:.0f} | "
                             f"{s['critical_bytes_learned_mean']:.0f} | {s['prefetch_bytes_learned_mean']:.0f} | "
                             f"{s['critical_ns_lru_mean']:.0f} |")
        lines += ["", "## What this does not say", "",
                  "- The critical path is the upload of the nodes a frame needs and does not have; the draw, the labels and "
                  "the network's inference are not timed here.",
                  "- The schedule is replayed on one laptop and GPU (RTX 3080 Laptop), with the uploads as glBufferSubData "
                  "into a ring of the budget size; a real renderer streams differently.",
                  "- The needed nodes come from ray-visible groups of the paths only; a moving object or a changed mesh needs "
                  "new labels and training.",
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
                               for rel in [*CFG["pins"], CFG["tool"], CFG["label_tool"]]}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of the schedules.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), max_steps=int(CFG["max_steps"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds, fewer steps. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), max_steps=int(CFG["quick_max_steps"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), paths_stage(), labels_stage(), train_stage(), schedule_stage(),
          timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
