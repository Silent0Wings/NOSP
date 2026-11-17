"""
Idea 125 - occlusion live cache, rebuilt: idea 99's camera paths and ball cache, with a cache miss that runs idea 100's camera
network ONCE and writes idea 121's per-cell draw ranges into one shared mesh (nothing rebuilt, nothing uploaded). Per size tier,
on idea 96's 9 merged meshes, the CPU cache work of each frame plus the GPU draw time against the full mesh's GPU draw time.
Plan: .ignore/implementation/plan_occlusion_live_cache_rebuilt.md (sections 2 and 3). The gate is declared 2026-11-15
(owner_decisions item 40); only the gate speed is timed (item 40a; reported_speeds_enabled false in the config).

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85, 89,
92 and 93); idea 100's node_core is loaded by path for the tree. Nothing of theirs is rebound or edited. Used from them: idea
96's inputs (merged meshes, rig centres, far shell distances, mesh arguments, cap views), idea 95's prepare (unit radius, the
cap's lowest y, idea 79's covering radius, groups.csv) and idea 100's labels and trained networks (tau and ONNX, each checked
against its own train record), idea 87's gpu_core (G: header and renderer checks, the CSV split), idea 93's pooled_core (P),
idea 56's bootstrap draws (K), idea 73's CI constants (BAR), and idea 95's size tiers (Z).

    source      the pins (code, state.json, groups.csv, idea 100's labels and networks) and the recorded outputs, read, not re-run
    early       full mode only: idea 121's full result must exist and beat the full draw in every tier, else INCOMPLETE
    tool        this idea's tool at its pin, then --self-check
    estimate    full mode only: idea 99's measured live stage, scaled to this idea's timed units and speeds; over 6 h is INCOMPLETE
    tree        per mesh: idea 100's tree over idea 79's group centroids (node_core.build_tree), its removable flags, and the
                constant mask (cells seen on at least half of idea 100's training poses, non-removable cells on)
    weights     per mesh and seed: the pinned ONNX network as the tool's native weight files (float32 hidden layers; the
                output layer in float32, float16 and int8 with the per-row weight error of the conservative margin)
    paths       per mesh and speed: idea 99's random camera paths (split_camera_paths) at each step of the config
    infer       per mesh: the tool's --bench-infer on held-out bench paths (their own seed): onnxruntime at 1, 4 and 8
                threads and the native engines, timed cold and checked against onnxruntime at 1 thread; the engine of the
                live run is picked by measurement and logged (rework 2026-11-16, owner request)
    live        per speed and mesh: the tool with --path, the picked engine and the fallback budget; header, guards and frame
                rows checked
    score       per tier and speed: the pooled A/A control, the pooled worst-seed medians with joint CIs (the gate at the gate speed)
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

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

import live_rebuilt_core as Q  # noqa: E402  (this idea's gate, paths, arms, guards, estimate)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "live_cache_rebuilt.json").read_text(encoding="utf-8"))
# The camera speeds this run times: the gate speed alone unless the config switches the reported speeds on.
SPEEDS: List[int] = Q.timed_speed_indices(CFG["direction_steps_rad"], int(CFG["gate_speed_index"]),
                                          bool(CFG["reported_speeds_enabled"]))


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
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's tree and its build rule

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded

PATH_COLUMNS: Tuple[str, ...] = Q.PATH_COLUMNS
FRAME_COLUMNS: Tuple[str, ...] = Q.FRAME_COLUMNS
# The live settings the tool must echo in its header, as configs/live_cache_rebuilt.json names them.
CACHE_SETTINGS: Tuple[str, ...] = ("cache_slots", "live_radius_scale", "margin")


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


def _source_root(ctx: Context, key: str) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode][key]


def _pinned_paths() -> List[str]:
    """Every file the run reads and pins: this idea's code and the config's pins, the tool, the source state files, the groups
    and idea 100's labels and networks, and idea 99's state (the cost estimate)."""
    out: List[str] = [*CFG["pins"], CFG["tool"], CFG["idea99_state"]]
    for run in CFG["source_runs"].values():
        out += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json", f"{run['idea100_root']}/state.json"]
        out += list(run["group_pins"]) + list(run["idea100_pins"])
    return out


def _digests() -> Dict[str, str]:
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in _pinned_paths()}


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE: the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/live_cache_rebuilt.json): " + ", ".join(sorted(unpinned)))
    problems: List[str] = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} is {fc.sha256_file(path)}, pinned {want}")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(removable (G,) bool, centroid (G, 3), triangles (G,) int64) of idea 79's groups.csv (columns group, removable, cx, cy,
    cz, nx, ny, nz, cone, area, triangles). The group column must count 0..G-1 in order."""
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


def read_rows_file(path: Path) -> np.ndarray:
    """The row numbers of a rows file (one per line), as int64."""
    return np.asarray([int(v) for v in Path(path).read_text(encoding="utf-8").split()], np.int64).reshape(-1)


def read_bits(path: Path, rows: int, groups: int) -> np.ndarray:
    """(rows, groups) bool of a uint8 visibility file written row-major; a size mismatch is a failed step."""
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path}: {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


def write_paths(path: Path, rows: np.ndarray) -> Path:
    """The tool's --path file: a header, then frame, path id, x, y, z per camera position."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(PATH_COLUMNS)
        for r in rows:
            writer.writerow([int(r[0]), int(r[1]), *(f"{float(v):.17g}" for v in r[2:])])
    return path


def write_tree(path: Path, tree: Any) -> Path:
    """The tool's --tree file: header left,right,group, then one row per node (breadth-first, as idea 100's build_tree)."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["left", "right", "group"])
        for k in range(int(tree.left.shape[0])):
            writer.writerow([int(tree.left[k]), int(tree.right[k]), int(tree.group[k])])
    return path


INT_FRAME_COLUMNS = ("frame", "path", "hit", "fallback", "kept_ranges", "kept_triangles", "units_evaluated", "unsure_units")


def read_frames(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_frames.csv: (header, rows). '# key=value' lines are the header (idea 87's split_header); the columns must be
    FRAME_COLUMNS (per-phase times since the rework of 2026-11-16). Each row is typed."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != FRAME_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(FRAME_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        where = f"{path} frame {r.get('frame')!r} path {r.get('path')!r} arm {r.get('arm')!r}"
        try:
            rows.append({k: (r[k] if k == "arm" else int(r[k]) if k in INT_FRAME_COLUMNS else float(r[k]))
                         for k in FRAME_COLUMNS})
        except (TypeError, ValueError) as exc:
            raise fc.StepFailed(f"{where}: a field is not a number") from exc
    return header, rows


def check_frames(rows: List[Dict[str, Any]], paths: int, frames: int, arms: List[str]) -> None:
    """StepFailed unless rows hold exactly one row for every (frame, path, arm) asked for, and nothing else, with finite timings,
    a hit of 0 or 1, and a fixed or full arm that did no cache work (hit 0, every phase 0)."""
    want = {(f, p, a) for f in range(frames) for p in range(paths) for a in arms}
    seen: set = set()
    for r in rows:
        key = (int(r["frame"]), int(r["path"]), r["arm"])
        if key in seen:
            raise fc.StepFailed(f"repeated frame row {key}")
        if key not in want:
            raise fc.StepFailed(f"a frame row {key} that was not asked for")
        if int(r["hit"]) not in (0, 1) or int(r["fallback"]) not in (0, 1) or (r["hit"] and r["fallback"]):
            raise fc.StepFailed(f"frame row {key}: hit {r['hit']} and fallback {r['fallback']} are not one 0/1 outcome")
        if not (np.isfinite(r["cpu_ns"]) and np.isfinite(r["gpu_ns_median"]) and r["gpu_ns_median"] > 0.0):
            raise fc.StepFailed(f"frame row {key}: a time is not finite (gpu must be positive)")
        if abs(sum(float(r[k]) for k in Q.CPU_PHASES) - float(r["cpu_ns"])) > 0.5:
            raise fc.StepFailed(f"frame row {key}: cpu_ns is not the sum of its phases")
        if not r["arm"].startswith("net_") and (r["hit"] != 0 or r["fallback"] != 0 or r["cpu_ns"] != 0.0):
            raise fc.StepFailed(f"frame row {key}: an arm without a cache did cache work")
        if (r["hit"] or r["fallback"]) and any(float(r[k]) != 0.0 for k in Q.MISS_PHASES):
            raise fc.StepFailed(f"frame row {key}: a hit or a fallback ran miss phases")
        seen.add(key)
    missing = sorted(want - seen)
    if missing:
        raise fc.StepFailed(f"{len(missing)} frame rows are missing, e.g. {missing[:4]}")


def _count(header: Dict[str, str], key: str) -> int:
    try:
        return int(header[key])
    except (KeyError, ValueError) as exc:
        raise fc.StepFailed(f"the tool's header {key} is missing or not an integer") from exc


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run (inputs), idea 95's (prepare) and idea 100's (labels, train) of the same mode, read: every pinned
    file checked, then the outputs taken as they are. Every ONNX model must be the file idea 100's train stage recorded."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{run['idea100_root']}/state.json"
        pins = {**CFG["pins"], state96: run["state_sha256"], state95: run["idea95_state_sha256"],
                state100: run["idea100_state_sha256"], **run["group_pins"], **run["idea100_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs",) if s not in st96] + [s for s in ("prepare",) if s not in st95] + \
                  [s for s in ("labels", "train") if s not in st100]
        if missing:
            raise Incomplete(f"idea 96's, 95's or 100's {ctx.mode} run lacks the stages {missing}")
        inputs96 = st96["inputs"]["outputs"]
        order = list(inputs96["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        meshes = {m: {k: inputs96["meshes"][m][k] for k in ("triangles", "tier", "fovy", "rig_centre", "distances",
                                                            "mesh_args", "cap_far_rows")} for m in order}
        prep_all = st95["prepare"]["outputs"]["meshes"]
        prep = {m: {"unit_radius": float(prep_all[m]["unit_radius"]), "cap_min_y": float(prep_all[m]["cap_min_y"]),
                    "covering_radius_rad": float(prep_all[m]["topology"]["covering_radius_rad"]),
                    "groups": _repo_rel(_source_root(ctx, "idea95_root") / prep_all[m]["dir"] / "groups.csv")} for m in order}
        labels100 = st100["labels"]["outputs"]["labels"]
        trained100 = st100["train"]["outputs"]["trained"]
        idea100: Dict[str, Any] = {}
        for m in order:
            if m not in labels100 or m not in trained100:
                raise Incomplete(f"idea 100's {ctx.mode} run has no labels or no networks for {m}")
            rec = labels100[m]
            nets: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                if str(s) not in trained100[m]:
                    raise Incomplete(f"idea 100's {ctx.mode} run has no network for {m} seed {s}")
                tau = trained100[m][str(s)].get("tau")
                if tau is None:
                    raise Incomplete(f"{m} seed {s}: idea 100 recorded no threshold; the network arm cannot run")
                nets[str(s)] = {"onnx": _repo_rel(_source_root(ctx, "idea100_root") / trained100[m][str(s)]["onnx"]),
                                "tau": float(tau)}
            idea100[m] = {"rows_train": _repo_rel(_source_root(ctx, "idea100_root") / rec["rows_train"]),
                          "visible_train": _repo_rel(_source_root(ctx, "idea100_root") / rec["visible_train"]),
                          "nets": nets}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 100's labels and networks pinned for each")
        return {"meshes": meshes, "order": order, "prep": prep, "idea100": idea100}
    return Stage("source", guarded(fn), "the pins, idea 96's inputs and idea 95's and idea 100's recorded outputs, read, not re-run")


def early_stage() -> Stage:
    """Full mode only: idea 121's full result (verdict.json key metrics) must exist and show its kept-cells multi-draw faster than
    the full draw in every tier. Otherwise the live cache's own draws cannot win either (backlog: nothing live can pass)."""
    def fn(ctx: Context):
        if ctx.mode != "full":
            return {"idea121": "not checked in a quick run"}
        path = fc.REPO / CFG["idea121_verdict"]
        verdict = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        reason = Q.early_stop_reason(verdict, [t.name for t in Z.TIERS])
        if reason:
            raise Incomplete(reason)
        return {"idea121": "its multi-draw beats the full draw in every tier"}
    return Stage("early", guarded(fn), "idea 121's full verdict: the multi-draw must beat the full draw in every tier, or INCOMPLETE")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/125_occlusion_live_cache_rebuilt/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/live_cache_rebuilt.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def estimate_stage() -> Stage:
    """Full mode only: idea 99's measured live stage (its state.json, stages.live.seconds) scaled to this idea's timed units per mesh
    and to the number of timed camera speeds (one: the gate speed, owner_decisions item 40a; about 2.2 h). Over the budget ends
    the run INCOMPLETE, BLOCKED, with the estimate named.
    [ambigious] [need revision]: the stage key layout of idea 99's state.json is read as stages.live.seconds."""
    def fn(ctx: Context):
        if ctx.mode != "full":
            return {"estimate_hours": None, "note": "quick run: no estimate"}
        path = fc.REPO / CFG["idea99_state"]
        if not path.is_file():
            raise Incomplete("BLOCKED: idea 99's state.json is missing, so there is no cost estimate")
        if not CFG["idea99_state_sha256"]:
            raise Incomplete(f"configs/live_cache_rebuilt.json idea99_state_sha256 is empty; pin it ({fc.sha256_file(path)})")
        if fc.sha256_file(path) != CFG["idea99_state_sha256"]:
            raise fc.StepFailed(f"{CFG['idea99_state']} changed; its sha256 is {fc.sha256_file(path)}")
        live_seconds = float(json.loads(path.read_text(encoding="utf-8"))["stages"]["live"]["seconds"])
        units_125 = len(Q.arm_names(ctx.p["seeds"]))
        hours = Q.estimate_hours(live_seconds, int(CFG["idea99_units_per_mesh"]), units_125, len(SPEEDS))
        problem = Q.budget_problem(hours, float(CFG["budget_hours"]))
        print(f"  estimate: idea 99's live stage {live_seconds:.0f} s, {units_125} units per mesh x "
              f"{len(SPEEDS)} speed(s): about {hours:.2f} h")
        if problem:
            raise Incomplete(problem)
        return {"estimate_hours": hours, "idea99_live_seconds": live_seconds}
    return Stage("estimate", guarded(fn), "idea 99's measured live stage, scaled to this idea's units and speeds; over 6 h is INCOMPLETE")


def tree_stage() -> Stage:
    """Per mesh: idea 100's tree over idea 79's group centroids (node_core.build_tree), written for the tool; the removable flags;
    and the constant mask (a cell kept when at least constant_keep_share of idea 100's training poses see it, non-removable on)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centroid, triangles = read_groups(fc.REPO / ctx.out["prep"][m]["groups"])
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            tree_path = write_tree(folder / "tree.csv", tree)
            removable_path = folder / "removable.bin"
            removable_path.write_bytes(np.ascontiguousarray(removable, np.uint8).tobytes())
            rec = ctx.out["idea100"][m]
            rows = read_rows_file(fc.REPO / rec["rows_train"])
            visible = read_bits(fc.REPO / rec["visible_train"], rows.size, centroid.shape[0])
            constant = Q.constant_mask(visible, removable, float(CFG["constant_keep_share"]))
            constant_path = folder / "constant_mask.bin"
            constant_path.write_bytes(Q.mask_bytes(constant, centroid.shape[0]))
            out[m] = {"tree": _rel(ctx, tree_path), "removable": _rel(ctx, removable_path), "constant": _rel(ctx, constant_path),
                      "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0]),
                      "removable_share": float(removable.mean()), "constant_drawn_share": float(constant.mean())}
            print(f"  {m}: {out[m]['groups']} groups, {out[m]['nodes']} tree nodes, removable {out[m]['removable_share']:.3f}, "
                  f"constant mask draws {out[m]['constant_drawn_share']:.3f}")
        return {"trees": out}
    return Stage("tree", guarded(fn), "per mesh: idea 100's tree, the removable flags and the constant mask (training share >= 0.5)")


def load_onnx_layers(onnx_path: Path) -> List[Dict[str, Any]]:
    """The float32 layers of an exported network (the onnx package of the training venv reads the graph; the chain rule is
    Q.mlp_layers_from_graph)."""
    import onnx  # type: ignore  # the training venv's onnx; only this stage needs it
    from onnx import numpy_helper  # type: ignore

    model = onnx.load(str(onnx_path))
    inits = {i.name: numpy_helper.to_array(i) for i in model.graph.initializer}
    nodes = [{"op": n.op_type, "inputs": list(n.input), "outputs": list(n.output),
              "attrs": {a.name: onnx.helper.get_attribute_value(a) for a in n.attribute}} for n in model.graph.node]
    return Q.mlp_layers_from_graph(nodes, inits)


def weights_stage() -> Stage:
    """Per mesh and seed: the pinned ONNX network (idea 136's, checked in the source stage) written as the tool's native weight
    files, one per kind of output layer (float32, float16, int8). The weights are read from the graph, not re-trained; the
    output width must be the mesh's tree node count. Rework 2026-11-16 (owner request)."""
    def fn(ctx: Context):
        kinds = list(CFG["engine_pick"]["weight_kinds"])
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            nodes = int(ctx.out["trees"][m]["nodes"])
            out[m] = {}
            for s in ctx.p["seeds"]:
                layers = load_onnx_layers(fc.REPO / ctx.out["idea100"][m]["nets"][str(s)]["onnx"])
                if layers[0]["w"].shape[1] != 5 or layers[-1]["w"].shape[0] != nodes:
                    raise fc.StepFailed(f"{m} seed {s}: the network maps {layers[0]['w'].shape[1]} features to "
                                        f"{layers[-1]['w'].shape[0]} units; the tool needs 5 to {nodes}")
                folder = ctx.stage_dir / m / f"seed{int(s)}"
                folder.mkdir(parents=True, exist_ok=True)
                rec: Dict[str, Any] = {}
                for kind in kinds:
                    path = folder / f"weights_{kind}.bin"
                    data = Q.mlp_bytes(layers, kind)
                    path.write_bytes(data)
                    err = Q.quantize_rows(layers[-1]["w"], kind)["err"]
                    rec[kind] = {"path": _rel(ctx, path), "bytes": len(data), "output_err_max": float(err.max())}
                out[m][str(s)] = rec
            print(f"  {m}: weight files for {len(ctx.p['seeds'])} seed(s) x {kinds} (output layer {nodes} units)")
        return {"weights": out}
    return Stage("weights", guarded(fn), "per mesh and seed: the pinned network as the tool's native weight files (f32, f16, i8 "
                                         "output layer)")


def paths_stage() -> Stage:
    """Per mesh and speed: idea 99's camera paths from idea 96's rig centre and far shell distances and idea 95's cap lowest y, with
    the direction step of the config (the gate speed is index 0, 0.03 rad per frame). Written as the tool's --path."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for idx in SPEEDS:
            step = CFG["direction_steps_rad"][idx]
            out[str(idx)] = {}
            for mesh in ctx.out["order"]:
                info, prep = ctx.out["meshes"][mesh], ctx.out["prep"][mesh]
                folder = ctx.stage_dir / f"speed_{idx}" / mesh
                folder.mkdir(parents=True, exist_ok=True)
                rows = Q.split_camera_paths(info["rig_centre"], info["distances"], prep["cap_min_y"], int(CFG["path_seed"]),
                                            float(step), paths=int(CFG["paths"]), frames=int(CFG["frames"]))
                path_csv = write_paths(folder / "camera_paths.csv", rows)
                out[str(idx)][mesh] = {"paths": _rel(ctx, path_csv), "rows": int(rows.shape[0]), "step_rad": float(step)}
            print(f"  speed {idx} (step {step} rad per frame): {len(ctx.out['order'])} meshes, {CFG['paths']} paths each")
        return {"camera_paths": out}
    return Stage("paths", guarded(fn), "per mesh and speed, the camera paths inside the far shells and the cap (seed from the config)")


def infer_stage() -> Stage:
    """Per mesh: the tool's --bench-infer over held-out bench camera paths (seed engine_pick.bench_path_seed, the gate step; never
    the timed paths): onnxruntime at each bench thread count and the native engines, each call timed cold (caches flushed) on
    features + network + walk, and its kept groups compared with onnxruntime at 1 thread. The live run's engine is the fastest
    within the extra-drop and extra-keep limits (Q.pick_engine); the pick and the whole table are logged."""
    def fn(ctx: Context):
        ep = CFG["engine_pick"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        step = float(CFG["direction_steps_rad"][Q.GATE_SPEED_INDEX])
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, prep, tree_rec = ctx.out["meshes"][m], ctx.out["prep"][m], ctx.out["trees"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows = Q.split_camera_paths(info["rig_centre"], info["distances"], prep["cap_min_y"], int(ep["bench_path_seed"]),
                                        step, paths=int(ep["bench_paths"]), frames=int(ep["bench_frames_per_path"]))
            bench_paths = write_paths(folder / "bench_paths.csv", rows)
            nets = ctx.out["idea100"][m]["nets"]
            args = [str(TOOL), "--bench-infer", "--tree", str(ctx.root / tree_rec["tree"]), "--path", str(bench_paths),
                    "--target", ",".join(_num(v) for v in info["rig_centre"]), "--unit-radius", _num(prep["unit_radius"]),
                    "--out", str(folder / "run"), "--bench-threads", ",".join(str(int(t)) for t in ep["bench_threads"]),
                    "--bench-frames", str(int(rows.shape[0])), "--bench-flush-mb", str(int(ep["bench_flush_mb"]))]
            for s in seeds:
                args += ["--net-arm", f"{Q.net_arm(s)}={fc.REPO / nets[str(s)]['onnx']}:{float(nets[str(s)]['tau'])!r}"]
                for kind in ep["weight_kinds"]:
                    args += ["--net-weights", f"{Q.net_arm(s)}={ctx.root / ctx.out['weights'][m][str(s)][kind]['path']}"]
            fc.run(args, log=folder / "bench.log")
            bench_path = folder / "run_infer_bench.csv"
            if not bench_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {bench_path.name}")
            header, bench = Q.read_bench(bench_path.read_text(encoding="utf-8").splitlines())
            pick = Q.pick_engine(bench, float(ep["max_extra_drop_share"]), float(ep["max_extra_keep_share"]))
            out[m] = {"bench": _rel(ctx, bench_path), "header": header, "pick": pick}
            line = ", ".join(f"{t['engine']} {t['score_ns'] / 1000.0:.1f} us" + ("" if t["eligible"] else f" (out: {t['why']})")
                             for t in pick["table"] if "score_ns" in t)
            print(f"  {m}: measured {line}; PICK {pick['reason']}")
        return {"engine_picks": out}
    return Stage("infer", guarded(fn), "per mesh: the inference engines timed cold on held-out bench paths (ort 1 / 4 / 8 threads, "
                                       "native f32 / f16 / i8) and checked against ort at 1 thread; the live engine picked and logged")


def live_args(root: Path, info: Dict[str, Any], prep: Dict[str, Any], nets: Dict[str, Any], tree_rec: Dict[str, Any],
              paths_csv: Path, prefix: Path, repeats: int, seeds: List[int], constant_path: Path,
              engine: str = Q.REFERENCE_ENGINE, weights: Any = None) -> List[str]:
    """The tool's arguments for one mesh and speed: the geometry of idea 96's recipe, idea 95's radii, idea 100's tree and networks
    (tree and removable files under the run folder `root`), the constant mask, the camera paths and the timing, the engine the
    infer stage picked (weights: seed -> kind -> {"path"} of the weights stage) and the fallback budget. Plan section 3."""
    net_tokens = Q.arm_tokens(seeds, {int(s): fc.REPO / nets[str(s)]["onnx"] for s in seeds},
                              {int(s): nets[str(s)]["tau"] for s in seeds}, constant_path)
    weight_paths = {Q.net_arm(s): {k: str(root / v["path"]) for k, v in (weights or {}).get(str(s), {}).items()} for s in seeds}
    engine_tokens = Q.engine_flags(engine, weight_paths)
    budget = CFG["miss_budget"]
    return [str(TOOL), *[str(a) for a in info["mesh_args"]],
            "--max-group", str(int(CFG95["max_group"])),
            "--target", ",".join(_num(v) for v in info["rig_centre"]),
            "--unit-radius", _num(prep["unit_radius"]), "--covering-radius-rad", _num(prep["covering_radius_rad"]),
            "--margin", _num(CFG95["margin"]), "--live-radius-scale", _num(CFG["live_radius_scale"]),
            "--cache-slots", str(int(CFG["cache_slots"])),
            "--tree", str(root / tree_rec["tree"]), "--removable", str(root / tree_rec["removable"]),
            "--path", str(paths_csv), "--out", str(prefix),
            "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
            "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(repeats)), "--draws", str(int(CFG["draws"])),
            "--order-seed", str(int(CFG["order_seed"])), *net_tokens, *engine_tokens,
            "--miss-budget-share", _num(budget["share_of_full_draw"]), "--miss-budget-cap-frames", str(int(budget["cap_frames"]))]


def live_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        out: Dict[str, Any] = {}
        for idx in SPEEDS:
            out[str(idx)] = {}
            for mesh in ctx.out["order"]:
                problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
                if problem:
                    raise Incomplete(f"{mesh}: {problem}")
                info, prep = ctx.out["meshes"][mesh], ctx.out["prep"][mesh]
                folder = ctx.stage_dir / f"speed_{idx}" / mesh
                folder.mkdir(parents=True, exist_ok=True)
                prefix = folder / "run"
                tree_rec = ctx.out["trees"][mesh]
                constant_path = ctx.root / tree_rec["constant"]
                paths_csv = ctx.root / ctx.out["camera_paths"][str(idx)][mesh]["paths"]
                pick = ctx.out["engine_picks"][mesh]["pick"]
                args = live_args(ctx.root, info, prep, ctx.out["idea100"][mesh]["nets"], tree_rec, paths_csv, prefix,
                                 int(ctx.p["repeats"]), seeds, constant_path, pick["engine"], ctx.out["weights"][mesh])
                proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3))
                if proc.returncode == 3:
                    raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
                frames_path = Path(f"{prefix}_frames.csv")
                if not frames_path.is_file():
                    raise fc.StepFailed(f"{mesh}: the tool wrote no {frames_path.name} (exit {proc.returncode})")
                header, rows = read_frames(frames_path)
                problem = G.renderer_problem(header, CFG["renderer_required"])
                if problem:
                    raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
                problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                             repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
                if header.get("draws") != str(int(CFG["draws"])):
                    problems.append(f"draws {header.get('draws')!r}, expected {CFG['draws']}")
                for key in CACHE_SETTINGS:
                    want = {"cache_slots": CFG["cache_slots"], "live_radius_scale": CFG["live_radius_scale"],
                            "margin": CFG95["margin"]}[key]
                    try:
                        if float(header[key]) != float(want):
                            problems.append(f"{key} {header[key]!r}, expected {want}")
                    except (KeyError, ValueError):
                        problems.append(f"{key} is missing or not a number in the header")
                want_engine = "ort" if pick["engine"].startswith("ort_") else "native"
                if header.get("engine") != want_engine:
                    problems.append(f"engine {header.get('engine')!r}, the infer stage picked {pick['engine']}")
                if want_engine == "ort" and header.get("ort_threads") != str(int(pick["threads"])):
                    problems.append(f"ort_threads {header.get('ort_threads')!r}, picked {pick['threads']}")
                if want_engine == "native" and header.get("output_type") != pick["engine"][len("native_"):]:
                    problems.append(f"output_type {header.get('output_type')!r}, picked {pick['engine']}")
                try:
                    if float(header["miss_budget_share"]) != float(CFG["miss_budget"]["share_of_full_draw"]):
                        problems.append(f"miss_budget_share {header['miss_budget_share']!r}")
                except (KeyError, ValueError):
                    problems.append("miss_budget_share is missing or not a number in the header")
                if problems:
                    raise fc.StepFailed(f"{mesh}: frames.csv header: " + "; ".join(problems))
                check_frames(rows, int(CFG["paths"]), int(CFG["frames"]), arms)
                guards: Dict[str, str] = {}
                for s in seeds:
                    name = Q.net_arm(s)
                    reason = Q.network_decides_reason(_count(header, f"misses_{name}"), _count(header, f"distinct_masks_{name}"),
                                                      _count(header, f"all_cells_kept_misses_{name}"),
                                                      _count(header, f"removable_all_dropped_misses_{name}"))
                    if reason:
                        guards[name] = reason
                out[str(idx)][mesh] = {"dir": _rel(ctx, folder), "frames": _rel(ctx, frames_path), "header": dict(header),
                                       "guards": guards}
                if guards and idx == Q.GATE_SPEED_INDEX:
                    raise Incomplete(f"BLOCKED: {mesh}: " + "; ".join(f"{k}: {v}" for k, v in guards.items()))
                print(f"  speed {idx} {mesh}: {len(rows)} frame rows, engine {pick['engine']}, misses (network ran) / fallbacks "
                      "per net arm " + ", ".join(f"{Q.net_arm(s)} {_count(header, f'misses_{Q.net_arm(s)}')} / "
                                                 f"{_count(header, f'fallbacks_{Q.net_arm(s)}')}" for s in seeds))
        return {"live": out}
    return Stage("live", guarded(fn), "per speed and mesh, the tool with --path: the net arms behind the ball cache and the fixed "
                                      "arms; header, guards and frame rows checked")


def score_stage() -> Stage:
    """Per speed and tier: the pooled A/A control (full_b / full), the pooled worst-seed median of the live arm's pooled cost over
    the full draw with its joint CI (the gate at the gate speed; reported at the other speeds), and the constant and all_cells
    ablations and the live GPU-only share, reported."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        arms = Q.arm_names(seeds)
        nets = [Q.net_arm(s) for s in seeds]
        ids = np.arange(int(CFG["paths"]), dtype=np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        draws = K.split_bootstrap_draws(ids.size, int(CFG["bootstrap_resamples"]), int(CFG["bootstrap_seed"]))
        level = BAR.CI_LEVEL
        problems: List[str] = []
        speeds_out: Dict[str, Any] = {}
        for idx in SPEEDS:
            step = CFG["direction_steps_rad"][idx]
            gpu: Dict[str, Dict[str, np.ndarray]] = {}
            cpu: Dict[str, Dict[str, np.ndarray]] = {}
            both: Dict[str, Dict[str, np.ndarray]] = {}
            per_mesh: Dict[str, Any] = {}
            for m in order:
                live = ctx.out["live"][str(idx)][m]
                _, rows = read_frames(ctx.root / live["frames"])
                renderer = G.renderer_problem(live["header"], CFG["renderer_required"])
                if renderer:
                    problems.append(f"{m}: {renderer}")
                gpu[m], cpu[m] = {}, {}
                for arm in arms:
                    sel = [r for r in rows if r["arm"] == arm]
                    pids = np.array([r["path"] for r in sel], np.int64)
                    gpu[m][arm] = Q.frame_sums([r["gpu_ns_median"] for r in sel], pids, ids)
                    cpu[m][arm] = Q.frame_sums([r["cpu_ns"] for r in sel], pids, ids)
                both[m] = Q.composite(gpu[m], cpu[m], arms)
                net_rows = [r for r in rows if r["arm"] in nets]
                miss_rows = [r for r in net_rows if r["hit"] == 0]
                full_rows = sorted((r for r in rows if r["arm"] == "full"), key=lambda r: (r["path"], r["frame"]))
                per_arm: Dict[str, Any] = {}
                for a in nets:
                    a_rows = sorted((r for r in rows if r["arm"] == a), key=lambda r: (r["path"], r["frame"]))
                    per_arm[a] = {"shares": Q.path_shares(a_rows), "phases": Q.phase_summary(a_rows),
                                  "counted": Q.counted_ratio([r["cpu_ns"] for r in a_rows], [r["gpu_ns_median"] for r in a_rows],
                                                             [r["gpu_ns_median"] for r in full_rows])}
                per_mesh[m] = {
                    "tier": ctx.out["meshes"][m]["tier"], "triangles": ctx.out["meshes"][m]["triangles"],
                    "engine": ctx.out["engine_picks"][m]["pick"]["engine"],
                    "hit_rate": float(np.mean([r["hit"] for r in net_rows])),
                    "shares": Q.path_shares(net_rows),
                    "phases": Q.phase_summary(net_rows),
                    "per_arm": per_arm,
                    "miss_phase_ns_mean": {k: (float(np.mean([r[k] for r in miss_rows if not r["fallback"]]))
                                               if any(not r["fallback"] for r in miss_rows) else float("nan"))
                                           for k in Q.MISS_PHASES},
                    "lookup_ns_mean": float(np.mean([r["lookup_ns"] for r in net_rows])),
                    "kept_ranges_mean": {a: float(np.mean([r["kept_ranges"] for r in rows if r["arm"] == a])) for a in arms},
                    "full_gpu_ns_mean": float(np.mean(gpu[m]["full"]))}

            def pooled(num_arms: List[str], den_arm: str, meshes: List[str], src: Dict[str, Dict[str, np.ndarray]]) -> Dict[str, Any]:
                return P.pooled_median_ci({m: [src[m][a] for a in num_arms] for m in meshes},
                                          {m: gpu[m][den_arm] for m in meshes}, draws, level)

            tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
            by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
            units: Dict[str, Any] = {}
            for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
                control = P.pooled_control({m: both[m]["full_b"] for m in meshes}, {m: both[m]["full"] for m in meshes},
                                           draws, level, limit, half)
                units[unit] = {
                    "meshes": meshes, "control": control,
                    "gate": pooled(nets, "full", meshes, both),
                    "reported": {"live_gpu_only": pooled(nets, "full", meshes, gpu),
                                 "constant": pooled(["constant"], "full", meshes, both),
                                 "all_cells": pooled(["all_cells"], "full", meshes, both),
                                 "cpu_share_of_full": pooled(nets, "full", meshes, cpu)}}
                if control["fails"]:
                    problems.append(f"speed {idx} {unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                    f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                    f"{100.0 * half:.2f} %)")
                if idx == Q.GATE_SPEED_INDEX:
                    ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(units[unit]["gate"]["median"]), 9)
                    ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(units[unit]["gate"]["ci_upper"]), 9)
                    ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
                    ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
                    ctx.metrics[f"constant_ratio_vs_full_{unit}"] = round(float(units[unit]["reported"]["constant"]["median"]), 9)
                    ctx.metrics[f"cpu_share_of_full_{unit}"] = round(float(units[unit]["reported"]["cpu_share_of_full"]["median"]), 9)
                    fb = [per_mesh[m]["shares"]["fallback"] for m in meshes]
                    ctx.metrics[f"fallback_share_{unit}"] = round(float(np.mean(fb)), 9)
                print(f"  speed {idx} ({step} rad): {unit}: {len(meshes)} meshes, live / full {_f(units[unit]['gate']['median'])} "
                      f"(CI upper {_f(units[unit]['gate']['ci_upper'])}), constant {_f(units[unit]['reported']['constant']['median'])}, "
                      f"all cells {_f(units[unit]['reported']['all_cells']['median'])}, A/A {_f(control['median'])}")
            speeds_out[str(idx)] = {"step_rad": float(step), "units": units, "per_mesh": per_mesh}
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"speeds": speeds_out, "gate_speed": int(Q.GATE_SPEED_INDEX)}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per speed and tier: the pooled A/A control, the pooled worst-seed medians with joint CIs "
                                       "(the gate at the gate speed), the ablations and the miss phases reported")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        gate_speed = str(scores["gate_speed"])
        units = scores["speeds"][gate_speed]["units"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))

        # Unearned: a PASS where the constant mask (no cache, no network) is at least as fast as the live arm, tier by tier.
        unearned: Dict[str, str] = {}
        for unit, u in units.items():
            if not GATE_SPEC.unit_passes({"median_ratio_vs_full": u["gate"]["median"], "ci_upper_vs_full": u["gate"]["ci_upper"]}):
                continue
            reason = Q.unearned_reason(u["reported"]["constant"]["median"], u["gate"]["median"])
            if reason:
                unearned[unit] = reason
        note = DECLARED + ("" if not unearned else "; UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items()))

        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", "Status: " + DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", ""]
        if unearned:
            lines += ["UNEARNED (verdict kept): " + "; ".join(f"{k}: {v}" for k, v in unearned.items()) + ".", ""]
        lines += ["## Gate (gate speed, 0.03 rad per frame)", "",
                  "| tier | meshes | (CPU cache work + GPU) / full GPU, pooled, worst seed | CI lower | CI upper | A/A | A/A "
                  "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            word = "pass" if GATE_SPEC.unit_passes(row) else "fail"
            if row["unit"] in unearned:
                word = "pass (unearned)"
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | {_f(g['ci_upper'])} | "
                         f"{_f(c['median'])} | {100.0 * c['half_width']:.3f} % | {word} |")
        lines += ["", "## Reported, never gated: every speed, every tier", "",
                  "| speed (rad per frame) | tier | live GPU only / full | constant / full | all cells / full | CPU share of full | "
                  "A/A |", "|---|---|---:|---:|---:|---:|---:|"]
        for idx, sp in scores["speeds"].items():
            for unit, u in sp["units"].items():
                r = u["reported"]
                lines.append(f"| {sp['step_rad']} | {unit} | {_f(r['live_gpu_only']['median'])} | {_f(r['constant']['median'])} | "
                             f"{_f(r['all_cells']['median'])} | {_f(r['cpu_share_of_full']['median'])} | "
                             f"{_f(u['control']['median'])} |")
        lines += ["", "## Per mesh at the gate speed (reported)", "",
                  "| mesh | tier | triangles | engine | hit / ran / fallback share | lookup ns (mean) | features ns | infer ns | "
                  "walk and mask ns | ranges ns | upload ns (means over the misses that ran) | units evaluated | network ns per "
                  "frame | draw submit ns | full GPU ns (mean) |",
                  "|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for m, s in scores["speeds"][gate_speed]["per_mesh"].items():
            mp, sh, ph = s["miss_phase_ns_mean"], s["shares"], s["phases"]
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {s['engine']} | {_f(sh['hit'])} / {_f(sh['run'])} / "
                         f"{_f(sh['fallback'])} | {_f(s['lookup_ns_mean'])} | {_f(mp['features_ns'])} | {_f(mp['infer_ns'])} | "
                         f"{_f(mp['walk_mask_ns'])} | {_f(mp['ranges_ns'])} | {_f(mp['upload_ns'])} | "
                         f"{_f(ph['units_evaluated_mean'])} | {_f(ph['network_per_frame_ns'])} | {_f(ph['draw_submit_mean_ns'])} | "
                         f"{_f(s['full_gpu_ns_mean'])} |")
        lines += ["", "## Counted per net arm (reported beside the gate): (cache work + inference + live draw) / full draw", "",
                  "| mesh | arm | counted ratio | CPU / full | live GPU / full | network ns per frame | fallback share of misses |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for m, s in scores["speeds"][gate_speed]["per_mesh"].items():
            for a, pa in s["per_arm"].items():
                cr = pa["counted"]
                lines.append(f"| {m} | {a} | {_f(cr['counted_ratio'])} | {_f(cr['cpu_over_full'])} | "
                             f"{_f(cr['live_gpu_over_full'])} | {_f(pa['phases']['network_per_frame_ns'])} | "
                             f"{_f(pa['shares']['fallback_of_misses'])} |")
        picks = ctx.out.get("engine_picks", {})
        if picks:
            lines += ["", "## Inference engine, picked by measurement (infer stage, held-out bench paths, cold calls)", "",
                      "| mesh | pick | measured (summed median over the net arms) |", "|---|---|---|"]
            for m, rec in picks.items():
                table = "; ".join(f"{t['engine']} {t['score_ns'] / 1000.0:.1f} us" + ("" if t["eligible"] else " (out)")
                                  for t in rec["pick"]["table"] if "score_ns" in t)
                lines.append(f"| {m} | {rec['pick']['engine']} | {table} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the {CFG['paths']} camera path ids resampled jointly across the tier's meshes "
                  f"({CFG['bootstrap_resamples']} resamples, seed {CFG['bootstrap_seed']}). Paths: seed {CFG['path_seed']}, "
                  f"{CFG['frames']} frames each; order seed {CFG['order_seed']}; draws per query {CFG['draws']}.", "",
                  "## What this does not say", "",
                  "- The gate is " + DECLARED + ".",
                  "- Only the gate speed (0.03 rad per frame) is timed; the other speeds are reported-only runs later "
                  "(owner_decisions item 40a).",
                  "- The CPU work and the GPU draw are added, as if they never overlapped; a real frame overlaps them.",
                  "- The paths are synthetic, and the bootstrap resamples only 8 of them, so the CI is wide by construction.",
                  "- The constant mask uses idea 100's training labels, so it is the best fixed answer the training data gives, not a "
                  "random one.",
                  "- Holes are not measured in this version; the network-decides guard is the only check on the mask's content. A "
                  "fallback frame draws the previous mask outside its ball, so its share is reported beside the gate.",
                  "- draw_submit_ns (the CPU time of issuing glMultiDrawElements) is reported, not counted: the gate's sum is as "
                  "declared (a proposal to count it is in the plan).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95, pinned_sha256=_digests()),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds per unit of 240 frames per path, the gate speed only.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), early_stage(), tool_stage(), estimate_stage(), tree_stage(), weights_stage(), paths_stage(),
          infer_stage(), live_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
