"""
Idea 123 - learned culling delegated to the GPU. Per size tier, on idea 96's 9 merged meshes, the GPU time of the GPU-driven
pass (idea 100's node network as a compute shader, then the mask and draw-list pass, then one indirect multi-draw of the kept
cells of the one shared mesh) against exact back-face culling at the camera point (backface_point, idea 100's baseline),
N = 64 repeated draws per timer query on the RTX 3080, idea 89's held-out far cap views. The CPU sends only the camera and a
counter reset each frame (16 bytes). The network's weights come from idea 100's ONNX file; its tau and its walk rule are idea
100's. Plan: .ignore/implementation/plan_occlusion_gpu_driven_culling.md (sections 2, 3).
DECLARED gate (owner round 51 item 6), tagged [ambigious] [need revision] for the owner to read.
The tool needs GL 4.3: exit code 5 (the context is below 4.3) is recorded as INCOMPLETE "BLOCKED: no GL 4.3".

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 87's gpu_core (G: tool arguments, CSV header
split, header and row checks, series), idea 93's direction_sums and pooled_core (P), idea 56's bootstrap draws (K), idea
73's CI constants (BAR), idea 95's mesh source (MS, bound to idea 95's output root of this mode) and size_core (Z).
Idea 100's node_core (tree, camera features, walk, tau) and train_nodes (held-out split) are loaded by path;
its trained networks, label files and config are read from its finished run, never retrained here.

    source      the pins (idea 96's, idea 95's and idea 100's code, configs and state.json, the groups.csv files, the labels and
                the networks) and the recorded outputs of idea 96 (inputs, check), idea 95 (prepare, costs) and idea 100
                (labels, train), read
    tool        this idea's tool at its pin, then --self-check
    tree        per mesh: the binary tree over idea 79's group centroids (node_core.build_tree), the ancestor lists and the
                removable flags as the shader reads them
    estimate    per stage: the network rows and the device (CUDA) of each network stage; the seconds once a quick run has
                measured them (configs gpu_seconds_per_row); the owner's pre-check (PLAYGROUND_RULES section 14)
    weights     per mesh and seed: idea 100's ONNX MLP exported to the float32 layout of gpu_core.export_weights, and the
                CUDA batch's keep probabilities of the first cap view (the reference the tool's readback is checked against)
    masks       per mesh and seed: one CUDA batch for idea 100's held-out far poses (tau, node_core.choose_tau) and the cap
                views; the CPU mask of the cap views (idea 100's walk on the GPU probabilities, cross-checked against
                gpu_core.cell_mask_reference), the constant mask and the distance rule (both reported ablations), the holes
                against idea 100's cap labels (reported only)
    draw        per mesh: the tool with all arms (--draws 64); the header, bytes, upload per frame and rows checked; the GPU
                readback compared with the CUDA batch (max abs difference) and with the CPU mask (mismatches), reported
    score       per tier: the pooled A/A control (full_b / full), the pooled worst-seed median of the GPU pass over the full draw
                with its joint CI (idea 93's pooled_core), the memory and upload criteria, the degeneracy guard, the reported
                ablations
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
from typing import Any, Dict, List, Mapping, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import gpu_core as Q  # noqa: E402  (this idea's gate, layouts, references, rules and arm names)
import gpu_net as GN  # noqa: E402  (this idea's network evaluation on the GPU, one batch per mesh and seed)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "gpu_culling.json").read_text(encoding="utf-8"))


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
MS = F95.MS  # idea 95's mesh source (bound to idea 95's output root by bind())
CFG95 = F95.CFG  # idea 95's configs/size_tiers.json: the draw geometry, as idea 96 drew with it
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's tree, camera features, walk and tau
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # idea 100's held-out split (its ONNX code is not used here)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded

# File names the tool writes next to its draw CSV (the tool's writers: nosp_x123_gpu_culling.cpp, Outputs in its header). The
# names carry the arm's label, which is the arm name the flow passes (gpu_core.gpu_arm).
KEEP_READBACK = "_gpu_keep_{}.bin"  # first view's keep probabilities, float32 (N), read back after the mask pass
GPU_MASK_OUT = "_gpu_mask_{}.bin"  # every view's mask, uint8 (views, G), read back after each view (untimed)
EXIT_NO_GL43 = 5  # the tool's exit code when the context is below GL 4.3 (BLOCKED)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.9g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Path) -> str:
    return Path(path).relative_to(fc.REPO).as_posix()


def source95_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea95_root"]


def source96_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def source100_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea100_root"]


def train_seed_of(entry: Mapping[str, Any], s: int) -> int:
    """The seed a network was trained with: its recorded train_seed (idea 136 kept T100k_1's network of seed 1337, trained on
    seed 1340), else the seed itself. The held-out split and the tau follow it; the original seed stays the key."""
    return int(entry.get("train_seed", s))


def bind(ctx: Context) -> None:
    """Points idea 95's mesh source at idea 95's output root of this mode and its costs-stage records (the dataset and the
    poses of each merged mesh). Run first in every stage that loads a mesh, so a resumed run binds as a fresh one does."""
    MS.bind(source95_root(ctx), ctx.out.get("recorded", {}))


def write_rows(path: Path, rows: Any) -> Path:
    """The tool's --view-rows file: one pose row number per line, no header."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{int(r)}\n" for r in rows), encoding="utf-8")
    return path


def read_rows(path: Path) -> np.ndarray:
    """The row numbers of a rows file (one per line), as int64."""
    return np.asarray([int(v) for v in Path(path).read_text(encoding="utf-8").split()], np.int64).reshape(-1)


def read_bits(path: Path, rows: int, groups: int) -> np.ndarray:
    """(rows, groups) bool of a uint8 visibility file written row-major; a size mismatch is a failed step."""
    return read_mask(path, rows, groups).astype(bool)


def read_mask(path: Path, rows: int, groups: int) -> np.ndarray:
    """(rows, groups) uint8 of a mask file written row-major; a size mismatch is a failed step."""
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path}: {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups)


def write_mask(path: Path, mask: Any) -> Path:
    """A (views, G) uint8 mask file, row-major, no header (mask_bytes of idea 121's layout)."""
    m = np.asarray(mask)
    if m.ndim != 2 or m.shape[0] == 0 or m.shape[1] == 0 or not np.isin(m, (0, 1)).all():
        raise fc.StepFailed(f"{path}: a mask must be a non-empty (views, G) array of 0 and 1")
    path.parent.mkdir(parents=True, exist_ok=True)
    np.ascontiguousarray(m, dtype=np.uint8).tofile(path)
    return path


def read_keep(path: Path, n: int) -> np.ndarray:
    """float32 keep probabilities of n nodes, little-endian, row-major; a size mismatch is a failed step."""
    data = np.fromfile(path, "<f4")
    if data.size != n:
        raise fc.StepFailed(f"{path}: {data.size} floats, expected {n}")
    return data.astype(np.float64)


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


def save_tree(path: Path, tree: Any, removable: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles, removable=np.asarray(removable, bool))


def load_tree(path: Path) -> Tuple[Any, np.ndarray]:
    with np.load(path) as z:
        tree = NODE.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])
        return tree, np.asarray(z["removable"], bool)


def read_draw_csv(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_draw.csv: (header, rows). Each row has the columns of gpu_core.DRAW_COLUMNS, typed: view, arm, cells_drawn (the
    cells the arm drew, or the triangles for backface_point), median_ns and min_ns (ns per frame), upload_bytes (CPU-to-GPU
    bytes per frame of the arm)."""
    with open(path, encoding="utf-8", newline="") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != Q.DRAW_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(Q.DRAW_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    try:
        for r in reader:
            rows.append({"view": int(r["view"]), "arm": r["arm"], "cells_drawn": int(r["cells_drawn"]),
                         "median_ns": float(r["median_ns"]), "min_ns": float(r["min_ns"]),
                         "upload_bytes": int(r["upload_bytes"])})
    except (KeyError, ValueError) as exc:
        raise fc.StepFailed(f"{path}: a row does not parse ({exc})") from exc
    return header, rows


def _int_header(header: Mapping[str, str], key: str) -> int:
    """An integer the tool reports in its header, positive or zero, or a failed step."""
    if key not in header:
        raise fc.StepFailed(f"the tool's header has no {key}")
    try:
        value = int(header[key])
    except ValueError as exc:
        raise fc.StepFailed(f"the tool's header {key} is not an integer ({exc})") from exc
    if value < 0:
        raise fc.StepFailed(f"the tool's header {key} is {value}, negative")
    return value


def _bytes_of(header: Mapping[str, str], arm: str) -> int:
    """The resident bytes the tool reports for one arm (header key bytes_<arm>), positive or a failed step."""
    value = _int_header(header, f"bytes_{arm}")
    if value <= 0:
        raise fc.StepFailed(f"the tool's header bytes_{arm} is {value}, not positive")
    return value


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/gpu_culling.json): " + ", ".join(sorted(unpinned)))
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
    """Idea 96's finished run (inputs, check), idea 95's (prepare, costs) and idea 100's (labels, train) of the same mode,
    read: every pinned file checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{run['idea100_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], state100: run["idea100_state_sha256"], **run["group_pins"],
                **run["idea100_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "check") if s not in st96] + [s for s in ("prepare", "costs") if s not in st95] + \
                  [s for s in ("labels", "train") if s not in st100]
        if missing:
            raise Incomplete(f"idea 96's, 95's or 100's {ctx.mode} run lacks the stages {missing}")
        order = list(st96["inputs"]["outputs"]["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        groups = {m: _repo_rel(source95_root(ctx) / prep95[m]["dir"] / "groups.csv") for m in order}
        if set(run["group_pins"]) != set(groups.values()):
            raise fc.StepFailed("configs/gpu_culling.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(groups.values())}")
        labels100 = st100["labels"]["outputs"]["labels"]
        trained100 = st100["train"]["outputs"]["trained"]
        idea100: Dict[str, Any] = {}
        for m in order:
            if m not in labels100 or m not in trained100:
                raise Incomplete(f"idea 100's {ctx.mode} run has no labels or no networks for {m}")
            rec = labels100[m]
            seeds: Dict[str, Any] = {}
            for s in ctx.p["seeds"]:
                if str(s) not in trained100[m]:
                    raise Incomplete(f"idea 100's {ctx.mode} run has no network for {m} seed {s}")
                # idea 136 kept a network trained on another seed for some (mesh, seed): its held-out split and tau follow that
                # train seed (absent in idea 100's own records, then the seed itself).
                seeds[str(s)] = {"onnx": _repo_rel(source100_root(ctx) / trained100[m][str(s)]["onnx"]),
                                 "tau100": float(trained100[m][str(s)]["tau"]),
                                 "train_seed": train_seed_of(trained100[m][str(s)], s)}
            idea100[m] = {"rows_train": _repo_rel(source100_root(ctx) / rec["rows_train"]),
                          "visible_train": _repo_rel(source100_root(ctx) / rec["visible_train"]),
                          "rows_cap": _repo_rel(source100_root(ctx) / rec["rows_cap"]),
                          "visible_cap": _repo_rel(source100_root(ctx) / rec["visible_cap"]), "seeds": seeds}
        meshes: Dict[str, Any] = {}
        for m in order:
            e = inputs96[m]
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "cap_far_rows": [int(v) for v in e["cap_far_rows"]],
                         "direction_id": [int(v) for v in e["direction_id"]],
                         "unit_radius": float(prep95[m]["unit_radius"]), "groups": groups[m]}
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 100's labels and networks pinned for each")
        return {"meshes": meshes, "order": order, "direction_ids": [int(v) for v in st96["check"]["outputs"]["direction_ids"]],
                "recorded": st95["costs"]["outputs"]["recorded"], "idea100": idea100}
    return Stage("source", guarded(fn), "the pins and idea 96's, idea 95's and idea 100's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/123_occlusion_gpu_driven_culling/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/gpu_culling.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        if CFG["order_seed"] is None:
            raise Incomplete("configs/gpu_culling.json order_seed is not set; the tool's order rule needs it")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def tree_stage() -> Stage:
    """Per mesh: the binary tree over idea 79's group centroids, saved for the flow; the ancestor lists and the removable
    flags as the compute shader reads them (gpu_core.ancestor_paths, gpu_core.removable_bytes)."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            removable, centroid, triangles = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            save_tree(folder / "tree.npz", tree, removable)
            anc = folder / "ancestors.bin"
            anc.write_bytes(Q.ancestor_paths(tree))
            rem = folder / "removable.u8"
            rem.write_bytes(Q.removable_bytes(removable))
            trees[m] = {"npz": _rel(ctx, folder / "tree.npz"), "ancestors": _rel(ctx, anc), "removable": _rel(ctx, rem),
                        "groups": int(centroid.shape[0]), "nodes": int(tree.left.shape[0]),
                        "removable_share": float(removable.mean())}
            print(f"  {m}: {trees[m]['groups']} groups, {trees[m]['nodes']} nodes, removable {trees[m]['removable_share']:.3f}")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: the binary tree over idea 79's group centroids, the ancestor lists, the flags")


def estimate_stage() -> Stage:
    """Before the network stages run (owner rule, PLAYGROUND_RULES section 14): per mesh, the network rows of the weights
    stage (one view per seed) and of the masks stage (the calibration poses, an upper bound before the far filter, and the
    cap views, per seed), the device, and the seconds once configs gpu_seconds_per_row holds a rate measured by a quick run
    (null until then, so the seconds are not guessed). Written to estimate.json and printed."""
    def fn(ctx: Context):
        bind(ctx)
        dev = GN.device_info()
        cfg100 = json.loads((fc.REPO / CFG["idea100_config"]).read_text(encoding="utf-8"))
        val = float(cfg100["val_fraction"])
        rate = CFG.get("gpu_seconds_per_row")
        seeds = [int(s) for s in ctx.p["seeds"]]
        per_mesh: Dict[str, Any] = {}
        total_rows = 0
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["idea100"][m]
            rows = read_rows(fc.REPO / rec["rows_train"])
            cap = len(info["cap_far_rows"])
            weights_rows = len(seeds)
            masks_rows = 0
            for s in seeds:
                _, held = TN.split_holdout(rows.size, train_seed_of(rec["seeds"][str(s)], s), val)
                masks_rows += int(held.size) + cap
            per_mesh[m] = {"weights_rows": weights_rows, "masks_rows": masks_rows}
            total_rows += weights_rows + masks_rows
        report = {"device": dev["device_name"], "torch_build": dev["torch_build"], "seeds": seeds,
                  "gpu_seconds_per_row": rate, "meshes": per_mesh,
                  "network_rows_total": int(total_rows),
                  "seconds_estimate": (None if rate is None else float(total_rows * float(rate)))}
        (ctx.stage_dir / "estimate.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        print(f"  device {dev['device_name']}; network rows {total_rows} (weights {sum(v['weights_rows'] for v in per_mesh.values())}, "
              f"masks {sum(v['masks_rows'] for v in per_mesh.values())}, masks = calibration upper bound + cap views)")
        print("  seconds: " + ("not estimated (configs gpu_seconds_per_row is null: copy the quick run's rate first)"
                               if rate is None else f"about {report['seconds_estimate']:.0f} s"))
        return {"estimate": report}
    return Stage("estimate", guarded(fn), "per stage: network rows and device (CUDA) before the network stages; seconds once "
                                          "a quick run has set the rate")


def weights_stage() -> Stage:
    """Per mesh and seed: idea 100's ONNX MLP (its initialisers, gpu_core.onnx_layers) exported to the shader's float32 layout
    (gpu_core.pack_layers), and the CUDA batch's keep probabilities of the first cap view (gpu_net.predict_keep_gpu), the
    reference of the tool's readback. One device call per mesh and seed."""
    def fn(ctx: Context):
        bind(ctx)
        dev = GN.device_info()
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["idea100"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            cap = np.asarray(info["cap_far_rows"], np.int64)
            feats0 = NODE.camera_features(poses[cap[:1]], info["rig_centre"], info["unit_radius"])
            out[m] = {}
            for s in ctx.p["seeds"]:
                onnx = fc.REPO / rec["seeds"][str(s)]["onnx"]
                layers = Q.onnx_layers(onnx)
                blob = Q.pack_layers(layers)
                wpath = folder / f"net_seed{int(s)}.bin"
                wpath.write_bytes(blob)
                ref = folder / f"ref_keep_seed{int(s)}.bin"
                t0 = time.perf_counter()
                probs0 = GN.predict_keep_gpu(layers, feats0, dev)[0]
                seconds = time.perf_counter() - t0
                ref.write_bytes(np.asarray(probs0, "<f4").tobytes())
                out[m][str(s)] = {"bin": _rel(ctx, wpath), "bytes": int(len(blob)),
                                  "data_bytes": int(Q.weights_data_bytes(blob)), "ref": _rel(ctx, ref),
                                  "nodes": int(probs0.shape[0]), "network_rows": 1, "network_seconds": float(seconds),
                                  "device": dev["device_name"]}
                print(f"  {m} seed {s}: weights {len(blob)} bytes, {probs0.shape[0]} nodes, CUDA batch of 1 view")
        return {"weights": out, "device": dev["device_name"], "torch_build": dev["torch_build"]}
    return Stage("weights", guarded(fn), "per mesh and seed: idea 100's ONNX MLP as the shader's float32 layout; the CUDA "
                                         "reference")


def masks_stage() -> Stage:
    """Per mesh and seed: idea 100's network (pinned) and tau from idea 100's own rule (node_core.choose_tau on its held-out
    tenth of the training poses, far shells only); then the held-out far cap views and idea 100's walk (node_core.walk_batch). The walk is cross-checked against gpu_core.cell_mask_reference, the GPU pass's CPU rule. Cells that
    are not removable are always drawn. Also the constant mask (the same row for every view) and the distance rule with the
    same count of removable cells kept per view, both reported ablations. The holes against idea 100's cap labels are reported.
    The network runs once per mesh and seed as one CUDA batch (gpu_net.predict_keep_gpu) over the calibration poses and the
    cap views; the walk, the tau rule and the holes are numpy on those probabilities (no network work on the CPU)."""
    def fn(ctx: Context):
        bind(ctx)
        dev = GN.device_info()
        cfg100 = json.loads((fc.REPO / CFG["idea100_config"]).read_text(encoding="utf-8"))
        val, budget = float(cfg100["val_fraction"]), float(cfg100["hole_budget"])
        far_shells = np.asarray(CFG95["far_shell_indices"])
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, rec = ctx.out["meshes"][m], ctx.out["idea100"][m]
            tree, removable = load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            groups = int(ctx.out["trees"][m]["groups"])
            centroid = read_groups(fc.REPO / info["groups"])[1]
            shell_id = np.asarray(MS.load_mesh(m).shell_id)
            rows = read_rows(fc.REPO / rec["rows_train"])
            poses = read_poses(MS.measured_dir(m) / "poses.csv")
            feats = NODE.camera_features(poses[rows], info["rig_centre"], info["unit_radius"])
            visible = read_bits(fc.REPO / rec["visible_train"], rows.size, groups)
            cap = np.asarray(info["cap_far_rows"], np.int64)
            if not np.array_equal(read_rows(fc.REPO / rec["rows_cap"]), cap):
                raise fc.StepFailed(f"{m}: idea 100's held-out rows differ from idea 96's cap_far_rows")
            feats_cap = NODE.camera_features(poses[cap], info["rig_centre"], info["unit_radius"])
            cameras_cap = poses[cap]
            visible_cap = read_bits(fc.REPO / rec["visible_cap"], cap.size, groups)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            constant_row = Q.constant_mask(visible, share=float(CFG["constant_share"])).astype(bool) | ~removable
            # One row: the tool's --constant file holds one row of cells, uploaded once and used by every view.
            constant_file = write_mask(folder / "constant_mask.bin", constant_row.astype(np.uint8)[None, :])
            out[m] = {"constant": _rel(ctx, constant_file), "constant_share_drawn": float(constant_row.mean()),
                      "hole_budget": budget, "seeds": {}}
            for s in ctx.p["seeds"]:
                onnx = fc.REPO / rec["seeds"][str(s)]["onnx"]
                _, held = TN.split_holdout(rows.size, train_seed_of(rec["seeds"][str(s)], s), val)
                far = np.isin(shell_id[rows[held]], far_shells)
                if far.any():
                    held = held[far]
                layers = Q.onnx_layers(onnx)
                # One CUDA batch: the calibration poses and the cap views of this network (one device call per seed).
                batch = np.concatenate([feats[held], feats_cap])
                t0 = time.perf_counter()
                all_probs = GN.predict_keep_gpu(layers, batch, dev)
                net_seconds = time.perf_counter() - t0
                held_probs, probs = all_probs[:held.size], all_probs[held.size:]
                tau = NODE.choose_tau(held_probs, visible[held], tree, budget, removable)
                # The tau must be the one idea 100 recorded for this network (same rule, same poses): a mismatch is a failed step.
                tau100 = float(ctx.out["idea100"][m]["seeds"][str(s)]["tau100"])
                if abs(tau - tau100) > 1e-9 * max(1.0, abs(tau100)):
                    raise fc.StepFailed(f"{m} seed {s}: tau {tau!r} recomputed, idea 100 recorded {tau100!r}")
                # The distance rule's budget: the removable cells idea 100's walk keeps on the calibration poses, not on the
                # cap views (so the held-out views are not read for the ablation).
                held_kept, _ = NODE.walk_batch(held_probs, tau, tree)
                keep_count = int(round(float((held_kept & removable[None, :]).sum(axis=1).mean())))
                kept, tested = NODE.walk_batch(probs, tau, tree)
                cpu = np.asarray(kept | ~removable[None, :]).astype(np.uint8)
                reference = Q.cell_mask_reference(probs, tree, tau, removable)
                if Q.mask_mismatches(reference, cpu) != 0:
                    raise fc.StepFailed(f"{m} seed {s}: the path rule and idea 100's walk disagree on the cap views")
                # The network-must-decide guard on the CPU mask, before the draw (main session 2026-11-15): the same rule as the
                # score stage's GPU-mask check, so a degenerate network (idea 100's seed 1337 on T100k_1 blocked ideas 103, 121
                # and 122) ends the run here instead of after the timed draw. The score-stage check stays.
                if Q.degenerate(cpu, constant_row, removable):
                    raise Incomplete(f"BLOCKED: degenerate network on {m} seed {s} (its CPU mask is the same on every view, "
                                     "keeps or drops every removable cell, or removes nothing beyond the constant mask; "
                                     "checked before the draw)")
                cpu_file = write_mask(folder / f"{Q.cpu_arm(s)}.bin", cpu)
                dist = Q.distance_rule_mask(cameras_cap, centroid, removable, keep_count)
                dist_file = write_mask(folder / f"{Q.distance_arm(s)}.bin", dist)
                pooled, worst = Q.hole_shares(visible_cap, cpu)
                out[m]["seeds"][str(s)] = {"cpu_mask": _rel(ctx, cpu_file), "distance_mask": _rel(ctx, dist_file),
                                           "tau": float(tau), "keep_count": keep_count,
                                           "calibration_rows": int(held.size), "views": int(cap.size), "groups": groups,
                                           "network_rows": int(batch.shape[0]), "network_seconds": float(net_seconds),
                                           "network_us_per_view": float(net_seconds) * 1e6 / cap.size,
                                           "device": dev["device_name"],
                                           "share_drawn": float(cpu.mean()),
                                           "groups_drawn_mean": float(cpu.sum(axis=1).mean()),
                                           "nodes_tested_mean": float(tested.mean()),
                                           "hole_share_pooled": pooled, "hole_share_worst_view": worst}
                print(f"  {m} seed {s}: tau {tau:.6g}, CUDA batch of {batch.shape[0]} rows in {net_seconds:.3f} s, drawn {out[m]['seeds'][str(s)]['share_drawn']:.3f}, hole share {pooled:.5f}")
        return {"masks": out}
    return Stage("masks", guarded(fn), "per mesh and seed: idea 100's tau and walk (cross-checked), the CPU mask, the constant "
                                       "mask and the distance rule, the holes")


def draw_stage() -> Stage:
    """Per mesh: the tool on idea 96's cap views with all arms (gpu_net, cpu_mask, compute, distance_rule per seed, the
    constant mask, the full mesh twice, backface_point), --draws 64. The header, the bytes, the upload per frame and the rows
    are checked; the GPU readback is compared with the CUDA batch (max abs difference) and with the CPU mask (mismatches)."""
    def fn(ctx: Context):
        bind(ctx)
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info, tr = ctx.out["meshes"][m], ctx.out["trees"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows_file = write_rows(folder / "view_rows.txt", info["cap_far_rows"])
            prefix = folder / "run"
            nets = {s: (ctx.root / ctx.out["weights"][m][str(s)]["bin"], ctx.out["masks"][m]["seeds"][str(s)]["tau"])
                    for s in seeds}
            cpu_masks = {s: ctx.root / ctx.out["masks"][m]["seeds"][str(s)]["cpu_mask"] for s in seeds}
            dist_masks = {s: ctx.root / ctx.out["masks"][m]["seeds"][str(s)]["distance_mask"] for s in seeds}
            constant = ctx.root / ctx.out["masks"][m]["constant"]
            # The tool's flags, as the C++ tool's Usage() names them: the mesh, the poses, the view rows, the flat layouts of the
            # tree (the paths, the removable flags), the rig and unit of the feature, the draw count and the arms (gpu_core.
            # arm_tokens). The CPU walk and the distance rule are offline; the GPU arms need no CPU probabilities.
            rig = ",".join(_num(v) for v in info["rig_centre"])
            args = [TOOL, *[str(a) for a in info["mesh_args"]], "--max-group", str(int(CFG95["max_group"])),
                    "--poses", str(MS.measured_dir(m) / "poses.csv"), "--view-rows", str(rows_file), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--draws", str(int(CFG["draws"])), "--order-seed", str(int(CFG["order_seed"])),
                    "--paths", str(ctx.root / tr["ancestors"]), "--removable", str(ctx.root / tr["removable"]),
                    "--rig", rig, "--unit", _num(info["unit_radius"]),
                    *Q.arm_tokens(seeds, nets, cpu_masks, dist_masks, constant)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3, EXIT_NO_GL43))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            if proc.returncode == EXIT_NO_GL43:
                raise Incomplete(f"BLOCKED: no GL 4.3 ({m}: the tool's context is below GL 4.3; the compute passes need it; "
                                 "the tool is built with raylib at OPENGL_VERSION 4.3)")
            draw_path = Path(f"{prefix}_draw.csv")
            if not draw_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {draw_path.name} (exit {proc.returncode})")
            header, rows = read_draw_csv(draw_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if problems:
                raise fc.StepFailed(f"{m}: draw.csv header: " + "; ".join(problems))
            resident = {arm: _bytes_of(header, arm) for arm in arms}
            G.check_rows(rows, info["cap_far_rows"], arms)
            # The CPU-to-GPU bytes per frame of each GPU-driven arm: the tool's row column (the same on every view).
            upload = {str(s): max(int(r["upload_bytes"]) for r in rows if r["arm"] == Q.gpu_arm(s)) for s in seeds}
            agree: Dict[str, Any] = {}
            gpu_mask_paths: Dict[str, str] = {}
            views, groups = len(info["cap_far_rows"]), int(tr["groups"])
            for s in seeds:
                ref = read_keep(ctx.root / ctx.out["weights"][m][str(s)]["ref"], int(ctx.out["weights"][m][str(s)]["nodes"]))
                tool_keep = read_keep(Path(f"{prefix}{KEEP_READBACK.format(Q.gpu_arm(s))}"), ref.size)
                gpu_mask = read_mask(Path(f"{prefix}{GPU_MASK_OUT.format(Q.gpu_arm(s))}"), views, groups)
                cpu_mask = read_mask(ctx.root / ctx.out["masks"][m]["seeds"][str(s)]["cpu_mask"], views, groups)
                agree[str(s)] = {"keep_max_abs_diff": Q.max_abs_diff(tool_keep, ref),
                                 "mask_mismatches": Q.mask_mismatches(gpu_mask, cpu_mask), "cells": int(views * groups)}
                gpu_mask_paths[str(s)] = _rel(ctx, Path(f"{prefix}{GPU_MASK_OUT.format(Q.gpu_arm(s))}"))
            timed[m] = {"dir": _rel(ctx, folder), "draw": _rel(ctx, draw_path), "header": dict(header), "bytes": resident,
                        "upload": upload, "agree": agree, "gpu_mask": gpu_mask_paths}
            print(f"  {m}: drawn on {views} views, {len(arms)} arms; upload {max(upload.values())} bytes a frame; "
                  f"max |keep| diff {max(a['keep_max_abs_diff'] for a in agree.values()):.3g}")
        return {"timed": timed}
    return Stage("draw", guarded(fn), "per mesh: the tool on idea 96's cap views with all arms; header, bytes, upload, rows, "
                                      "and the readback against the CUDA batch and the CPU mask")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (full_b / full), the pooled worst-seed median of the GPU-driven pass over exact
    back-face culling at the camera point (backface_point) with its joint CI (idea 93's pooled_core), the memory and upload
    criteria (largest over the tier's meshes and seeds), the degeneracy guard and the hole guard (INCOMPLETE on any mesh and
    seed), and the reported ablations. A failing control, a short tier, another GPU, a degenerate network or a tripped hole
    guard is BLOCKED; a memory or upload miss is a gate row, not a block."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        ids = np.asarray(ctx.out["direction_ids"], np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        arms = Q.arm_names(seeds)
        gated = [Q.gpu_arm(s) for s in seeds]
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed, tr = ctx.out["meshes"][m], ctx.out["timed"][m], ctx.out["trees"][m]
            renderer = G.renderer_problem(timed["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{m}: {renderer}")
            _, rows = read_draw_csv(ctx.root / timed["draw"])
            views, directions = info["cap_far_rows"], np.asarray(info["direction_id"], np.int64)
            sums[m] = {}
            for arm in arms:
                sums[m][arm] = P.direction_sums(Q.gpu_times(G.series(rows, arm, views, "median_ns"), arm), directions, ids)
            bytes_full = timed["bytes"]["full"]
            _, removable = load_tree(ctx.root / tr["npz"])
            memory: Dict[str, float] = {}
            upload: Dict[str, int] = {}
            degen: Dict[str, bool] = {}
            kept_share: Dict[str, Dict[str, float]] = {}
            # The constant mask file holds one row of cells (the tool's --constant layout).
            constant_row = read_mask(ctx.root / ctx.out["masks"][m]["constant"], 1, removable.size)[0]
            budget = float(ctx.out["masks"][m]["hole_budget"])
            visible_cap = read_bits(fc.REPO / ctx.out["idea100"][m]["visible_cap"], len(views), removable.size)
            holes: Dict[str, float] = {}
            for s in seeds:
                wb = int(ctx.out["weights"][m][str(s)]["data_bytes"])
                memory[str(s)] = Q.memory_ratio(timed["bytes"][Q.gpu_arm(s)], bytes_full, wb)
                upload[str(s)] = int(timed["upload"][str(s)])
                masks = read_mask(ctx.root / timed["gpu_mask"][str(s)], len(views), removable.size)
                degen[str(s)] = bool(Q.degenerate(masks, constant_row, removable))
                if degen[str(s)]:
                    problems.append(f"degenerate network on {m} seed {s} (its mask is the same on every view, keeps or drops "
                                    "every removable cell, or removes nothing beyond the constant mask)")
                # The hole guard: holes are never a criterion, but a pooled share above the guard factor x idea 100's budget
                # ends the run INCOMPLETE.
                holes[str(s)] = float(Q.hole_shares(visible_cap, masks)[0])
                if Q.hole_guard_trips(holes[str(s)], budget, float(CFG["hole_guard_factor"])):
                    problems.append(f"hole guard on {m} seed {s}: pooled hole share {holes[str(s)]:.5f} is above "
                                    f"{CFG['hole_guard_factor']:g} x idea 100's budget {budget:g}")
                kept = masks.astype(bool).mean(axis=1)
                kept_share[str(s)] = {"mean": float(kept.mean()), "spread": float(kept.std())}
            per_mesh[m] = {
                "tier": info["tier"], "triangles": info["triangles"],
                "worst_seed_ratio_vs_backface": max(float(sums[m][a].sum() / sums[m][Q.BACKFACE_ARM].sum()) for a in gated),
                "worst_seed_ratio_vs_full": max(float(sums[m][a].sum() / sums[m]["full"].sum()) for a in gated),
                "ratio_cpu_mask": max(float(sums[m][Q.cpu_arm(s)].sum() / sums[m]["full"].sum()) for s in seeds),
                "ratio_compute": max(float(sums[m][Q.compute_arm(s)].sum() / sums[m]["full"].sum()) for s in seeds),
                "ratio_distance": max(float(sums[m][Q.distance_arm(s)].sum() / sums[m]["full"].sum()) for s in seeds),
                "ratio_constant": float(sums[m][Q.CONSTANT_ARM].sum() / sums[m]["full"].sum()),
                "ratio_backface_vs_full": float(sums[m][Q.BACKFACE_ARM].sum() / sums[m]["full"].sum()),
                "memory_ratio": memory, "memory_ratio_worst": max(memory.values()),
                "upload_bytes": upload, "upload_bytes_worst": max(upload.values()),
                "degenerate": degen, "hole_share_pooled": holes, "kept_share": kept_share,
                "keep_max_abs_diff": {s: timed["agree"][s]["keep_max_abs_diff"] for s in timed["agree"]},
                "mask_mismatches": {s: timed["agree"][s]["mask_mismatches"] for s in timed["agree"]},
                "cells": {s: timed["agree"][s]["cells"] for s in timed["agree"]},
                "bytes": timed["bytes"],
                "weights_bytes": {str(s): int(ctx.out["weights"][m][str(s)]["data_bytes"]) for s in seeds}}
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
            gate = pooled(gated, Q.BACKFACE_ARM, meshes)
            memory_worst = max(per_mesh[m]["memory_ratio_worst"] for m in meshes)
            upload_worst = max(per_mesh[m]["upload_bytes_worst"] for m in meshes)
            reported = {
                "gpu_vs_full": pooled(gated, "full", meshes),
                "full_copy": pooled(["full_copy"], "full", meshes),
                "cpu_mask": pooled([Q.cpu_arm(s) for s in seeds], "full", meshes),
                "compute_only": pooled([Q.compute_arm(s) for s in seeds], "full", meshes),
                "distance_rule": pooled([Q.distance_arm(s) for s in seeds], "full", meshes),
                "constant_mask": pooled([Q.CONSTANT_ARM], "full", meshes),
                "backface_point": pooled([Q.BACKFACE_ARM], "full", meshes),
                "cpu_mask_vs_backface": pooled([Q.cpu_arm(s) for s in seeds], Q.BACKFACE_ARM, meshes)}
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "memory_ratio_worst": memory_worst,
                           "upload_bytes_worst": upload_worst, "reported": reported}
            # Unearned: a PASS where a rule that makes no learned choice (the distance rule or the constant mask) is at least as
            # fast as the gated arm is not a verdict the network earned. Recorded as unearned with the verdict kept (owner
            # round 51 item 8), never a block.
            reference = min(float(pooled([Q.distance_arm(s) for s in seeds], Q.BACKFACE_ARM, meshes)["median"]),
                            float(pooled([Q.CONSTANT_ARM], Q.BACKFACE_ARM, meshes)["median"]))
            units[unit]["unearned"] = ""
            if float(gate["median"]) < 1.0 and float(gate["ci_upper"]) < 1.0 and reference <= float(gate["median"]):
                units[unit]["unearned"] = (f"{unit}: the distance rule or the constant mask ({_f(reference)}) is at least as "
                                           f"fast as the gated arm ({_f(gate['median'])}) against backface_point")
            ctx.metrics[f"median_ratio_vs_backface_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_backface_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"memory_ratio_worst_vs_full_{unit}"] = round(float(memory_worst), 9)
            ctx.metrics[f"upload_bytes_worst_{unit}"] = int(upload_worst)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled GPU pass / backface_point {_f(gate['median'])} (CI upper "
                  f"{_f(gate['ci_upper'])}), pooled A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %, memory worst {_f(memory_worst)}, upload worst {upload_worst} "
                  "bytes a frame")
            if control["fails"]:
                problems.append(f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
                                f"{100.0 * control['half_width']:.3f} % (limits {100.0 * limit:.2f} % from 1, "
                                f"{100.0 * half:.2f} %)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: ctx.out["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        # Every figure above is kept either way; a failing control, a short tier, another GPU or a degenerate network says
        # nothing about the arms and is a BLOCKED verdict, never a PASS.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed median and its joint CI, the "
                                       "memory and upload criteria, the degeneracy guard; reported ablations")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_backface": u["gate"]["median"],
                         "ci_upper_vs_backface": u["gate"]["ci_upper"], "memory_ratio_worst_vs_full": u["memory_ratio_worst"],
                         "upload_bytes_worst": u["upload_bytes_worst"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | (GPU pass) / (backface_point), pooled, worst seed | CI lower | CI upper | A/A | "
                 "A/A half-width | memory worst (GPU pass minus weights, over full) | upload worst (bytes a frame) | gate |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{_f(u['memory_ratio_worst'])} | {u['upload_bytes_worst']} | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared cap direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). N = {CFG['draws']} draws per query, order seed "
                  f"{CFG['order_seed']}.", "", "## Per mesh (reported, except the gated ratio, memory and upload)", "",
                  "| mesh | tier | triangles | GPU pass / backface_point (worst seed, gated) | GPU pass / full (worst seed) | "
                  "CPU mask / full (worst seed) | compute only / full | kept share per view (mean, spread) | "
                  "max abs keep diff | mask mismatches | degenerate | memory (worst) | upload (bytes) |",
                  "|---|---|---:|---:|---:|---:|---:|---|---:|---:|---|---:|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s = per_mesh[m]
                kept = ", ".join(f"{x}: {v['mean']:.3f} / {v['spread']:.3f}" for x, v in s["kept_share"].items())
                diff = max(s["keep_max_abs_diff"].values())
                mism = ", ".join(f"{x}: {v}" for x, v in s["mask_mismatches"].items())
                lines.append(f"| {m} | {unit} | {s['triangles']} | {_f(s['worst_seed_ratio_vs_backface'])} | "
                             f"{_f(s['worst_seed_ratio_vs_full'])} | {_f(s['ratio_cpu_mask'])} | "
                             f"{_f(s['ratio_compute'])} | {kept} | {diff:.3g} | {mism} | "
                             f"{'yes' if any(s['degenerate'].values()) else 'no'} | {_f(s['memory_ratio_worst'])} | "
                             f"{s['upload_bytes_worst']} |")
        lines += ["", "## Reported ablations per tier (pooled, worst seed; never gated)", "",
                  "| tier | GPU pass / full | CPU mask / full | compute passes only / full | distance rule / full | "
                  "constant mask / full | backface_point / full | CPU mask / backface_point |", "|---|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['gpu_vs_full']['median'])} | {_f(r['cpu_mask']['median'])} | "
                         f"{_f(r['compute_only']['median'])} | {_f(r['distance_rule']['median'])} | "
                         f"{_f(r['constant_mask']['median'])} | {_f(r['backface_point']['median'])} | "
                         f"{_f(r['cpu_mask_vs_backface']['median'])} |")
        lines += ["", "## Masks, inference and holes per mesh and seed (reported, never gated)", "",
                  "| mesh | seed | tau | calibration poses | CUDA batch us per view | cells drawn (share) | "
                  "nodes tested (mean) | keep count (removable) | hole share (pooled / worst view) |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                for x in ctx.p["seeds"]:
                    mk = ctx.out["masks"][m]["seeds"][str(x)]
                    hp = mk["hole_share_pooled"]
                    lines.append(f"| {m} | {x} | {mk['tau']:.6g} | {mk['calibration_rows']} | "
                                 f"{mk['network_us_per_view']:.1f} | {mk['share_drawn']:.3f} | "
                                 f"{mk['nodes_tested_mean']:.1f} | {mk['keep_count']} | "
                                 f"{hp:.5f} / {mk['hole_share_worst_view']:.5f} |")
        lines += ["", "## What this does not say", "",
                  "- The timed pass is one isolated view at a time, hot caches, one mesh resident; it is not a frame.",
                  "- The network's CUDA batch time (one call per seed, untimed by the gate) is reported beside the GPU pass; the GPU pass is timed on its own.",
                  "- Holes are a guard, not a criterion: a pooled share above the guard factor times idea 100's hole budget ends "
                  "the run INCOMPLETE. Cells that are not removable are always drawn.",
                  "- The GPU-driven arm does not apply the per-triangle back-face test; it draws kept cells only. It is gated "
                  "against backface_point, so it wins only where the network's cell removal exceeds the back-face savings.",
                  "- The thresholds and the weights come from idea 100's held-out poses; a new scene or a moving object needs new "
                  "labels and a new network.",
                  "- One laptop and GPU model (RTX 3080 Laptop); the resident bytes are the tool's own count of what it uploads.",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        unearned = [u["unearned"] for u in units.values() if u.get("unearned")]
        lines += ["## Unearned check", ""]
        lines += [f"- {x}" for x in unearned] if unearned else ["- none: no rule without a learned choice is at least as fast"]
        lines += [""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED if not unearned else DECLARED + ". UNEARNED PASS, recorded with the verdict kept: " + "; ".join(unearned)
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _source_pin_paths() -> List[str]:
    """Every source file the run reads, of both modes: the state.json files, the groups.csv files and idea 100's label and
    network files (the pins of configs/gpu_culling.json, checked by the source stage)."""
    out: List[str] = []
    for run in CFG["source_runs"].values():
        out += [f"{run['root']}/state.json", f"{run['idea95_root']}/state.json", f"{run['idea100_root']}/state.json"]
        out += list(run["group_pins"]) + list(run["idea100_pins"])
    return out


_PINNED = [*CFG["pins"], CFG["tool"], *F96.CFG["pins"], *F95.CFG["pins"], *_source_pin_paths()]

PARAMS = Params(
    # The digests of every pinned file (this idea's, idea 96's and 95's code, the tool, the source runs' state, group and
    # network files) are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, warmup=int(CFG["warmup"]),
                pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                               for rel in _PINNED}),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds per arm, 64 draws per query.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), tree_stage(), estimate_stage(), weights_stage(), masks_stage(), draw_stage(),
          score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
