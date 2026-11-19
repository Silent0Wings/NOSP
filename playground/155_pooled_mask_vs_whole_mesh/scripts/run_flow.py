"""
Idea 155 - idea 122's pooled mask alone, against the whole mesh. Per size tier, on idea 96's 9 merged meshes, the frame cost
of drawing the pooled region mask of the camera's region (100 masks per mesh and seed, built ahead of time from idea 100's
network; a lookup and one multi-draw per frame; NO network at run time) against the whole mesh drawn with one call, both
with the GPU's hardware back-face culling, on 8 camera paths per mesh. Reported beside it: a live back-face and frustum cull
done on the GPU, idea 125's fixed mask, the time per decision, and the holes of the pooled and the fixed mask on held-out
views. Plan: .ignore/implementation/plan_pooled_mask_vs_whole_mesh.md. The gate is DECLARED by the owner 2026-11-18 (multiple
choice, owner_decisions item 138): the standard gate, against every real baseline of the idea (whole mesh, fixed mask, GPU cull).

Where a network runs: ONLY in the `pool` stage, ahead of time, on the GPU (scripts/gpu_pool.py), checked against the CPU
session. The tool and every later stage run no network.

How the reuse works (as idea 122). Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads
ideas 79, 85, 89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 96's inputs (merged meshes, rig
centres, far shell distances, mesh arguments, field of view, the pose file and the held-out far cap rows), idea 95's prepare
entries (unit radius, the cap's lowest y, idea 79's covering radius), idea 93's pooled_core (P), idea 56's bootstrap draws
(K), idea 73's CI constants (BAR), idea 87's gpu_core (G: header and renderer checks, the CSV split), idea 95's
configs/size_tiers.json. Idea 100's node_core and train_nodes are loaded by path (its tree, camera features, walk and the
CPU session), and idea 99's live_core for its camera paths. Idea 136's finished run gives the networks, their tau and the
ray labels (training views for the fixed mask, held-out far cap views for the holes). Idea 125's recorded fixed masks are
read only to check that the mask rebuilt here is byte-equal to the one that winner drew. Nothing is retrained.

    source     the pins and the recorded outputs of ideas 96 (inputs), 95 (prepare) and 136 (labels, train)
    tool       idea 155's tool at its pin, then --self-check and --gl-check
    estimate   quick: the planned seconds of the pool and timing stages, printed before anything runs. Full: the seconds
               of a completed quick run's pool and timing stages, scaled to the full sizes (meshes x seeds x arms x
               frames x rounds x draws; timing also by the triangles drawn). No completed quick run: no number is printed
               and the full run stops here with a message
    tree       per mesh: idea 100's tree over idea 79's group centroids, the removable flags, the group sizes
    pool       per mesh: the region centres (idea 122's seed); per seed the 100 region masks, the network ON THE GPU,
               risky rows redone on the CPU, a sample checked equal to the CPU session
    fixed      per mesh: idea 125's fixed mask rebuilt from idea 136's training labels (byte-equal to 125's file in a full run)
    holes      per mesh: wrongly hidden groups of the pooled mask and of the fixed mask on the held-out far cap views
    paths      per mesh, the camera paths (idea 99's split_camera_paths, seed 20261299)
    timing     per mesh: the tool with full, full_b, pooled per seed, fixed_mask and gpu_cull
    score      per tier: the A/A control, the worst-seed median of pooled / full with its joint CI, the reported arms
    summary    the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import shutil
import sys
import time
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

import pooled_whole_core as Q  # noqa: E402  (this idea's gate, pool, frame cost, holes, arguments and binary layouts)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "pooled_whole.json").read_text(encoding="utf-8"))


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
NODE = _load("idea100_node_core", CFG["idea100_node_core"])  # idea 100's tree, camera features and walk
TN = _load("idea100_train_nodes", CFG["idea100_train_nodes"])  # idea 100's CPU session (the reference of the GPU stage)
LIVE = _load("idea99_live_core", CFG["idea99_live_core"])  # idea 99's camera paths (split_camera_paths)

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _us(v: Any) -> str:
    return f"{float(v) / 1e3:.2f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def _rel(ctx: Context, path: Path) -> str:
    try:
        return Path(path).relative_to(ctx.root).as_posix()
    except ValueError:
        return Path(path).as_posix()


def _repo_rel(path: Any) -> str:
    return Path(path).resolve().relative_to(fc.REPO.resolve()).as_posix()


def _run(ctx: Context) -> Dict[str, Any]:
    return CFG["source_runs"]["full"]  # both modes read the full run; quick uses only quick_mesh of it


def _flag(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes")


def read_groups(path: Path) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(centroid (G, 3), triangles (G,) int64, removable (G,) bool) of idea 79's groups.csv (columns group, removable, cx, cy,
    cz, ..., triangles). The group column must count 0..G-1 in order."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise fc.StepFailed(f"{path} has no groups")
    if [int(r["group"]) for r in rows] != list(range(len(rows))):
        raise fc.StepFailed(f"{path}: the group column is not 0..G-1 in order")
    centroid = np.asarray([[float(r["cx"]), float(r["cy"]), float(r["cz"])] for r in rows], np.float64)
    triangles = np.asarray([int(r["triangles"]) for r in rows], np.int64)
    removable = np.asarray([_flag(r["removable"]) for r in rows], bool)
    return centroid, triangles, removable


def read_poses(path: Path) -> np.ndarray:
    """(rows, 3) camera positions (px, py, pz) of a poses.csv, indexed by its `index` column (comment lines skipped), as
    idea 100's flow reads it."""
    with open(path, encoding="utf-8", newline="") as f:
        lines = [line for line in f if not line.startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise fc.StepFailed(f"{path} has no pose rows")
    index = np.asarray([int(r["index"]) for r in rows], np.int64)
    eye = np.asarray([[float(r["px"]), float(r["py"]), float(r["pz"])] for r in rows], np.float64)
    out = np.full((int(index.max()) + 1, 3), np.nan, np.float64)
    out[index] = eye
    return out


def read_bits(path: Path, rows: int, groups: int) -> np.ndarray:
    """(rows, groups) bool of a uint8 visibility file written row-major; a size mismatch is a failed step."""
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path}: {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


def save_tree(path: Path, tree: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, left=tree.left, right=tree.right, group=tree.group, box_min=tree.box_min, box_max=tree.box_max,
             triangles=tree.triangles)


def load_tree(path: Path) -> Any:
    with np.load(path) as z:
        return NODE.Tree(left=z["left"], right=z["right"], group=z["group"], box_min=z["box_min"], box_max=z["box_max"],
                         triangles=z["triangles"])


def write_paths(path: Path, rows: np.ndarray) -> Path:
    """The tool's --path file: a header, then frame, path id, x, y, z per camera position."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(Q.PATH_COLUMNS)
        for r in rows:
            writer.writerow([int(r[0]), int(r[1]), *(f"{float(v):.17g}" for v in r[2:])])
    return path


def read_frames(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_frames.csv: (header, rows). '# key=value' lines are the header (idea 87's split_header); the columns must be
    FRAME_COLUMNS. Each row is typed; times are float, counts and ids int."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != Q.FRAME_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(Q.FRAME_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        where = f"{path} frame {r.get('frame')!r} path {r.get('path')!r} arm {r.get('arm')!r}"
        try:
            rows.append({"frame": int(r["frame"]), "path": int(r["path"]), "arm": r["arm"], "source": r["source"],
                         "region": int(r["region"]), "contains": int(r["contains"]),
                         "cells_drawn": int(r["cells_drawn"]), "triangles_drawn": int(r["triangles_drawn"]),
                         "ranges": int(r["ranges"]), "decision_ns": float(r["decision_ns"]),
                         "cpu_ns": float(r["cpu_ns"]), "cpu_ns_max": float(r["cpu_ns_max"]),
                         "gpu_ns_median": float(r["gpu_ns_median"]), "gpu_ns_min": float(r["gpu_ns_min"]),
                         "resident_bytes": int(r["resident_bytes"])})
        except (KeyError, TypeError, ValueError) as exc:
            raise fc.StepFailed(f"{where}: a field is not a number") from exc
    return header, rows


def check_frames(rows: Sequence[Mapping[str, Any]], paths: int, frames: int, arms: Sequence[str], regions: int) -> None:
    """StepFailed unless rows hold exactly one row for every (frame, path, arm) asked for, and nothing else, with a known
    source, finite and positive timings, a positive resident size, and a region exactly on the pooled rows."""
    want = {(f, p, a) for f in range(frames) for p in range(paths) for a in arms}
    seen: set = set()
    for r in rows:
        key = (int(r["frame"]), int(r["path"]), r["arm"])
        if key in seen:
            raise fc.StepFailed(f"repeated frame row {key}")
        if key not in want:
            raise fc.StepFailed(f"a frame row {key} that was not asked for")
        if r["source"] not in Q.SOURCES:
            raise fc.StepFailed(f"frame row {key}: source {r['source']!r} is not one of {list(Q.SOURCES)}")
        pooled = r["source"] == "pooled"
        if pooled != (r["region"] >= 0) or (pooled and r["region"] >= regions):
            raise fc.StepFailed(f"frame row {key}: source {r['source']!r} with region {r['region']} of {regions}")
        times = (r["cpu_ns"], r["cpu_ns_max"], r["gpu_ns_median"], r["gpu_ns_min"], r["decision_ns"])
        if not all(math.isfinite(t) and t >= 0.0 for t in times):
            raise fc.StepFailed(f"frame row {key}: a time is not finite or negative")
        if not (r["cpu_ns"] > 0.0 and r["gpu_ns_median"] > 0.0):
            raise fc.StepFailed(f"frame row {key}: a timed turn has no CPU or GPU time (every turn at least clears the depth)")
        if (r["cells_drawn"] == 0) != (r["triangles_drawn"] == 0):
            raise fc.StepFailed(f"frame row {key}: cells_drawn {r['cells_drawn']} and triangles_drawn "
                                f"{r['triangles_drawn']} disagree")
        if r["resident_bytes"] <= 0:
            raise fc.StepFailed(f"frame row {key}: resident bytes must be positive")
        seen.add(key)
    missing = sorted(want - seen)
    if missing:
        raise fc.StepFailed(f"{len(missing)} frame rows are missing, e.g. {missing[:4]}")


def arm_report(rows: Sequence[Mapping[str, Any]], arm: str, mesh_triangles: int) -> Dict[str, Any]:
    """Reported, never gated: one arm's draw volume and its times per frame (p50 / p95 / p99 over the frames)."""
    sel = [r for r in rows if r["arm"] == arm]
    out = {"triangles_share_mean": float(np.mean([r["triangles_drawn"] for r in sel])) / float(mesh_triangles),
           "ranges_mean": float(np.mean([r["ranges"] for r in sel])),
           "no_draw_frames": sum(1 for r in sel if r["cells_drawn"] == 0),
           "cpu_ns": Q.percentiles([r["cpu_ns"] for r in sel]),
           "cpu_ns_worst_round": Q.percentiles([r["cpu_ns_max"] for r in sel]),
           "gpu_ns": Q.percentiles([r["gpu_ns_median"] for r in sel]),
           "frame_cost_ns": Q.percentiles(Q.frame_cost([r["cpu_ns"] for r in sel], [r["gpu_ns_median"] for r in sel], arm)),
           "cpu_bound_share": float(np.mean([r["cpu_ns"] > r["gpu_ns_median"] for r in sel]))}
    if sel and sel[0]["source"] == "pooled":
        out["decision_ns"] = Q.percentiles([r["decision_ns"] for r in sel])
        out["inside_a_ball_share"] = float(np.mean([r["contains"] for r in sel]))
        out["regions_used"] = int(len({r["region"] for r in sel}))
    return out


def _pin_check(pins: Dict[str, str]) -> None:
    """Every pin must be recorded (empty = INCOMPLETE, the pins are filled after the files are final) and must match."""
    unpinned = [rel for rel, want in pins.items() if not want]
    if unpinned:
        raise Incomplete("not pinned yet (configs/pooled_whole.json): " + ", ".join(sorted(unpinned)[:6]) +
                         (f" and {len(unpinned) - 6} more" if len(unpinned) > 6 else ""))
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
    """Idea 96's finished run (inputs), idea 95's (prepare) and idea 136's (labels, train) of the same mode, read: every
    pinned file checked, then the outputs taken as they are."""
    def fn(ctx: Context):
        run = _run(ctx)
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        state100 = f"{run['idea100_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state96: run["state_sha256"],
                state95: run["idea95_state_sha256"], state100: run["idea100_state_sha256"], **run["group_pins"],
                **run["idea100_pins"], **run["label_pins"], **run["pose_pins"], **run["idea125_fixed_pins"]}
        _pin_check(pins)
        st96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        st95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        st100 = json.loads((fc.REPO / state100).read_text(encoding="utf-8"))["stages"]
        missing = ([] if "inputs" in st96 else ["96:inputs"]) + ([] if "prepare" in st95 else ["95:prepare"]) + \
                  [f"136:{s}" for s in ("labels", "train") if s not in st100]
        if missing:
            raise Incomplete(f"idea 96's, 95's or 136's {ctx.mode} run lacks the stages {missing}")
        order = [m for m in st96["inputs"]["outputs"]["order"] if m in ctx.p["mesh_names"]]
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        inputs96 = st96["inputs"]["outputs"]["meshes"]
        prep95 = st95["prepare"]["outputs"]["meshes"]
        labels100 = st100["labels"]["outputs"]["labels"]
        train100 = st100["train"]["outputs"]["trained"]
        root95, root100 = fc.REPO / run["idea95_root"], fc.REPO / run["idea100_root"]
        groups = {m: _repo_rel(root95 / prep95[m]["dir"] / "groups.csv") for m in order}
        if not set(groups.values()) <= set(run["group_pins"]) or (
                ctx.mode == "full" and set(run["group_pins"]) != set(groups.values())):
            raise fc.StepFailed("configs/pooled_whole.json group_pins do not name the groups.csv files of idea 95's prepare "
                                f"stage: expected {sorted(groups.values())}")
        meshes: Dict[str, Any] = {}
        prep: Dict[str, Any] = {}
        trained: Dict[str, Dict[str, Dict[str, Any]]] = {}
        labels: Dict[str, Any] = {}
        used: List[str] = []
        for m in order:
            e = inputs96[m]
            poses = _repo_rel(e["poses"])
            meshes[m] = {"triangles": int(e["triangles"]), "fovy": float(e["fovy"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]],
                         "distances": [float(v) for v in e["distances"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "groups": groups[m], "poses": poses, "cap_far_rows": [int(v) for v in e["cap_far_rows"]]}
            prep[m] = {"unit_radius": float(prep95[m]["unit_radius"]), "cap_min_y": float(prep95[m]["cap_min_y"]),
                       "covering_radius_rad": float(prep95[m]["topology"]["covering_radius_rad"])}
            if m not in train100 or m not in labels100:
                raise Incomplete(f"idea 136's {ctx.mode} run has no networks or no labels for {m}")
            lab = labels100[m]
            labels[m] = {"rows_train": _repo_rel(root100 / lab["rows_train"]),
                         "visible_train": _repo_rel(root100 / lab["visible_train"]),
                         "rows_cap": _repo_rel(root100 / lab["rows_cap"]),
                         "visible_cap": _repo_rel(root100 / lab["visible_cap"])}
            used += [poses, *labels[m].values()]
            trained[m] = {}
            for s in ctx.p["seeds"]:
                rec = train100[m].get(str(s))
                if rec is None or rec.get("tau") is None:
                    raise Incomplete(f"idea 136's {ctx.mode} run has no network and tau for {m} seed {s}")
                trained[m][str(s)] = {"onnx": _repo_rel(root100 / rec["onnx"]), "tau": float(rec["tau"])}
                used.append(trained[m][str(s)]["onnx"])
        unpinned = sorted(set(used) - set(pins))
        if unpinned:
            raise fc.StepFailed(f"{len(unpinned)} files this run reads are not pinned in configs/pooled_whole.json, e.g. "
                                f"{unpinned[:3]}")
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 136's networks, tau and ray labels read for each")
        return {"meshes": meshes, "order": order, "prep": prep, "trained": trained, "labels": labels}
    return Stage("source", guarded(fn), "the pins and idea 96's, idea 95's and idea 136's recorded outputs, read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/{IDEA.name}/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/pooled_whole.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        gl_log = ctx.stage_dir / "gl_check.log"
        proc = fc.run([TOOL, "--gl-check"], log=gl_log, ok_codes=(0, 5))
        if proc.returncode == 5:
            raise Incomplete("the tool found no OpenGL 4.3 context; the gpu_cull arm cannot run on this machine")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log), "gl_check_log": _rel(ctx, gl_log)}
    return Stage("tool", guarded(fn), "idea 155's tool at its pin, then its --self-check and its --gl-check")


def _quick_stage_seconds(stage: str) -> Any:
    """The seconds a stage took in this idea's last quick run (its state.json), or None when there is none."""
    path = fc.output_root(IDEA, "quick") / "state.json"
    if not path.is_file():
        return None
    try:
        rec = json.loads(path.read_text(encoding="utf-8"))["stages"].get(stage) or {}
    except (OSError, ValueError, KeyError):
        return None
    sec = rec.get("seconds")
    return float(sec) if isinstance(sec, (int, float)) else None


def _full_triangles() -> Dict[str, int]:
    """The full run's 9 meshes and their triangle counts, read from idea 96's recorded inputs (read only): the quick run's
    planned full-run estimate needs the full sizes."""
    run = CFG["source_runs"]["full"]
    st = json.loads((fc.REPO / f"{run['root']}/state.json").read_text(encoding="utf-8"))["stages"]
    em = st["inputs"]["outputs"]["meshes"]
    return {m: int(em[m]["triangles"]) for m in Z.group_names()}


def _full_lines(pool_s: float, timing_s: float, label: str) -> List[str]:
    """The full run's minutes, and a loud banner when it is estimated over the limit (estimate_full_max_h, 3 hours)."""
    total = pool_s + timing_s
    lines = [f"{label}: pool about {pool_s / 60.0:.1f} min, timing about {timing_s / 60.0:.1f} min, total about "
             f"{total / 60.0:.0f} min ({total / 3600.0:.2f} h)"]
    if total > 3600.0 * float(CFG["estimate_full_max_h"]):
        lines += ["!" * 110,
                  f"!!! FULL RUN OVER {CFG['estimate_full_max_h']} HOURS: estimated about {total / 3600.0:.2f} h. A full run "
                  "over the limit waits for the owner (PLAYGROUND_RULES section 17). !!!",
                  "!" * 110]
    return lines


def estimate_stage() -> Stage:
    """Before anything heavy (PLAYGROUND_RULES section 14). Quick run: the planned seconds of the pool and timing stages
    from the quick sizes and the config's quick_planning rates, printed before the run. Full run: the seconds of a
    completed quick run's pool and timing stages, scaled by the full run's work; with no completed quick run no number
    is printed and the run stops here. Over the limits a full run is INCOMPLETE: fix the stage before the run."""
    def fn(ctx: Context):
        order = list(ctx.out["order"])
        seeds = [int(s) for s in ctx.p["seeds"]]
        regions, points = int(CFG["pool_count"]), int(CFG["region_points"])
        rows = Q.pool_network_rows(len(order), len(seeds), regions, points)
        arms = len(Q.arm_names(seeds))
        rounds = int(CFG["warmup"]) + int(ctx.p["repeats"])
        frames = int(CFG["paths"]) * int(ctx.p["frames"])
        iters, tri_iters = Q.timing_iterations([ctx.out["meshes"][m]["triangles"] for m in order], frames, rounds, arms,
                                               int(CFG["draws"]))
        out: Dict[str, Any] = {"pool_network_rows": rows, "pool_rows_per_unit": regions * points, "pool_device": "cuda",
                               "pool_units": len(order) * len(seeds), "timing_iterations": iters,
                               "timing_triangle_iterations": tri_iters, "timing_arms": arms, "timing_rounds": rounds,
                               "timing_frames": frames}
        lines = [f"pool stage: {rows} network rows ({len(order)} meshes x {len(seeds)} seeds x {regions} regions x {points} "
                 "points), one row per camera point, on the GPU, one batch per mesh and seed",
                 "no other stage runs a network (fixed, holes, timing, score: none)",
                 f"timing stage: {iters:.3g} timed iterations ({frames} frames x {rounds} rounds x {arms} arms x "
                 f"{int(CFG['draws'])} draws per mesh), {tri_iters:.3g} triangle-iterations"]
        path = ctx.stage_dir / "estimate.json"
        if ctx.mode == "quick":
            rates = CFG["quick_planning"]
            pool_s = float(rates["pool_fixed_s"]) + rows * float(rates["row_s"])
            tri_per_iter = tri_iters / iters
            timing_s = iters * float(rates["iteration_fixed_s"]) + tri_iters * float(rates["frame_triangle_s"])
            out.update({"scaled_from_quick": False, "planned": True, "pool_seconds_estimate": pool_s,
                        "timing_seconds_estimate": timing_s})
            lines += [f"PLANNED before the run (planning rates, not measured yet): pool about {pool_s:.0f} s, timing about "
                      f"{timing_s:.0f} s ({timing_s / 60.0:.1f} min) at {tri_per_iter:.0f} triangles per iteration",
                      f"quick run target: under {CFG['quick_minutes_max']} min"]
            # The full run, planned from the same rates at the full sizes. The scaled estimate of a completed quick run
            # replaces it. Over the limit it is printed loudly, and the full run waits for the owner.
            full_tri = _full_triangles()
            f_iters, f_tri = Q.timing_iterations([full_tri[m] for m in Z.group_names()],
                                                 int(CFG["paths"]) * float(CFG["frames"]),
                                                 int(CFG["warmup"]) + int(CFG["repeats"]), len(Q.arm_names(CFG["seeds"])),
                                                 int(CFG["draws"]))
            f_rows = Q.pool_network_rows(len(full_tri), len(CFG["seeds"]), regions, points)
            f_pool = float(rates["pool_fixed_s"]) + f_rows * float(rates["row_s"])
            f_timing = f_iters * float(rates["iteration_fixed_s"]) + f_tri * float(rates["frame_triangle_s"])
            out.update({"full_planned_pool_seconds": f_pool, "full_planned_timing_seconds": f_timing})
            lines += _full_lines(f_pool, f_timing, "FULL RUN, planned from the planning rates (not measured yet)")
        else:
            q_pool, q_timing = _quick_stage_seconds("pool"), _quick_stage_seconds("timing")
            q_state = fc.output_root(IDEA, "quick") / "state.json"
            if q_pool is None or q_timing is None:
                lines.append("NO COMPLETED QUICK RUN: no full-run seconds are printed. Run run_all.bat --quick first (it "
                             "times one real tier mesh and records its pool and timing seconds).")
                path.write_text(json.dumps({"lines": lines}, indent=1), encoding="utf-8")
                for x in lines:
                    print("  " + x)
                raise Incomplete("no finished quick run of this idea to scale the estimate from (run_all.bat --quick first): "
                                 f"{q_state} has no pool and timing seconds")
            qp = json.loads(q_state.read_text(encoding="utf-8"))["stages"]
            q_est = (qp.get("estimate") or {}).get("outputs") or {}
            if not all(q_est.get(k) for k in ("pool_network_rows", "timing_iterations", "timing_triangle_iterations")):
                raise Incomplete("the quick run's estimate stage recorded no work counts; re-run run_all.bat --quick")
            pool_s = Q.scaled_seconds(q_pool, float(q_est["pool_network_rows"]), float(rows))
            timing_s = Q.timing_seconds_estimate(q_timing, float(q_est["timing_iterations"]),
                                                 float(q_est["timing_triangle_iterations"]), iters, tri_iters,
                                                 float(CFG["estimate_ns_per_triangle"]))
            out.update({"scaled_from_quick": True, "planned": False, "quick_pool_seconds": q_pool,
                        "quick_timing_seconds": q_timing, "pool_seconds_estimate": pool_s, "timing_seconds_estimate": timing_s})
            lines += [f"pool stage: about {pool_s:.0f} s (quick: {q_pool:.1f} s for {q_est['pool_network_rows']} rows)",
                      f"timing stage: about {timing_s / 3600.0:.2f} h (quick: {q_timing:.0f} s scaled by the iterations, plus "
                      f"{CFG['estimate_ns_per_triangle']} ns per extra triangle drawn; every arm counted as the whole mesh)"]
            if pool_s > 60.0 * float(CFG["estimate_network_stage_max_min"]):
                raise Incomplete(f"the pool stage is estimated at {pool_s / 60.0:.0f} min, over "
                                 f"{CFG['estimate_network_stage_max_min']} min: fix it before the run")
            lines += _full_lines(pool_s, timing_s, "FULL RUN estimate (scaled from the completed quick run)")
            out["full_total_seconds"] = pool_s + timing_s
            if pool_s + timing_s > 3600.0 * float(CFG["estimate_full_max_h"]):
                for x in lines:
                    print("  " + x)
                raise Incomplete(f"the full run is estimated at {(pool_s + timing_s) / 3600.0:.2f} h, over "
                                 f"{CFG['estimate_full_max_h']} h: it waits for the owner (fewer repeats or draws first)")
        path.write_text(json.dumps({"mode": ctx.mode, "estimate": out, "lines": lines}, indent=1, default=float),
                        encoding="utf-8")
        (ctx.stage_dir / "estimate.md").write_text("\n".join(["# estimate", "", *[f"- {x}" for x in lines], ""]),
                                                   encoding="utf-8")
        for x in lines:
            print("  " + x)
        return out
    return Stage("estimate", guarded(fn), "quick: the planned pool and timing seconds before the run; full: the quick run's "
                                          "seconds scaled to the full sizes; no completed quick run stops a full run")


def tree_stage() -> Stage:
    """Per mesh: the binary tree over idea 79's group centroids (idea 100's build_tree, for the walk of the pool stage), the
    removable flags as uint8 (G,) (1 = removable) and the group sizes."""
    def fn(ctx: Context):
        trees: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            centroid, triangles, removable = read_groups(fc.REPO / ctx.out["meshes"][m]["groups"])
            if int(triangles.sum()) != int(ctx.out["meshes"][m]["triangles"]):
                raise fc.StepFailed(f"{m}: the groups hold {int(triangles.sum())} triangles, the mesh has "
                                    f"{ctx.out['meshes'][m]['triangles']}")
            tree = NODE.build_tree(centroid, triangles)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            save_tree(folder / "tree.npz", tree)
            (folder / "removable.bin").write_bytes(Q.mask_bytes(removable.astype(np.uint8), removable.size))
            np.save(folder / "group_triangles.npy", triangles)
            trees[m] = {"npz": _rel(ctx, folder / "tree.npz"), "removable": _rel(ctx, folder / "removable.bin"),
                        "group_triangles": _rel(ctx, folder / "group_triangles.npy"), "groups": int(centroid.shape[0]),
                        "removable_groups": int(removable.sum()), "nodes": int(tree.left.shape[0])}
            print(f"  {m}: {trees[m]['groups']} groups ({trees[m]['removable_groups']} removable), {trees[m]['nodes']} nodes")
        return {"trees": trees}
    return Stage("tree", guarded(fn), "per mesh: idea 100's tree over idea 79's group centroids, the removable flags, the "
                                      "group sizes")


def _removable(ctx: Context, m: str) -> np.ndarray:
    return np.fromfile(ctx.root / ctx.out["trees"][m]["removable"], np.uint8).astype(bool)


def pool_stage() -> Stage:
    """Per mesh: the region centres (split_pool_centres, idea 122's seed), then per seed the region masks. The network runs
    HERE and nowhere else: on the GPU, one batch of regions x points rows, rows near the threshold redone with the CPU
    session, a sample checked equal to it (gpu_pool.keep_prob_checked). The walk and the union are numpy."""
    def fn(ctx: Context):
        import gpu_pool  # the torch import stays out of --list and --describe-gate
        import gpu_train  # type: ignore  # playground/_shared: CUDA, or a loud error

        device = gpu_train.resolve_device()
        seeds = [int(s) for s in ctx.p["seeds"]]
        k = int(CFG["region_points"])
        out: Dict[str, Any] = {}
        network: Dict[str, Any] = {"device": device["device"], "device_name": device["device_name"],
                                   "torch_build": device["torch_build"], "cpu_fallback": bool(device["cpu_fallback"]),
                                   "rows": 0, "device_seconds": 0.0, "cpu_recheck_seconds": 0.0, "cpu_check_seconds": 0.0,
                                   "rows_redone_on_cpu": 0, "rows_checked_against_cpu": 0, "units": {}}
        if device["cpu_fallback"]:
            raise Incomplete("the pool stage's network must run on the GPU (PLAYGROUND_RULES section 14); CUDA is not "
                             "available and NOSP_ALLOW_CPU_TRAIN=1 only covers unit tests")
        for m in ctx.out["order"]:
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            tree = load_tree(ctx.root / ctx.out["trees"][m]["npz"])
            groups = int(ctx.out["trees"][m]["groups"])
            removable = _removable(ctx, m)
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            centres = Q.split_pool_centres(info["rig_centre"], info["distances"], prep["cap_min_y"], prep["unit_radius"],
                                           prep["covering_radius_rad"], float(CFG["pool_margin"]), int(CFG["pool_seed"]),
                                           count=int(CFG["pool_count"]))
            centre_path = folder / "pool_centres.bin"
            centre_path.write_bytes(Q.centre_bytes(centres))
            points = Q.region_points_all(centres, k)
            feats = NODE.camera_features(points, info["rig_centre"], prep["unit_radius"])
            per_seed: Dict[str, Any] = {}
            for s in seeds:
                onnx = fc.REPO / ctx.out["trained"][m][str(s)]["onnx"]
                tau = float(ctx.out["trained"][m][str(s)]["tau"])
                try:
                    prob, rec = gpu_pool.keep_prob_checked(onnx, feats, tau, TN.predict_keep, device,
                                                           margin=float(CFG["gpu_recheck_margin"]),
                                                           prob_margin=float(CFG["gpu_recheck_prob_margin"]),
                                                           check_rows=int(CFG["gpu_check_rows"]))
                except ValueError as exc:
                    raise fc.StepFailed(f"{m} seed {s}: {exc}") from exc
                if prob.shape[1] != int(ctx.out["trees"][m]["nodes"]):
                    raise fc.StepFailed(f"{m} seed {s}: the network gives {prob.shape[1]} outputs, the tree has "
                                        f"{ctx.out['trees'][m]['nodes']} nodes")
                t0 = time.perf_counter()
                kept, _ = NODE.walk_batch(prob, tau, tree)
                masks = Q.pool_masks(kept, centres.shape[0], k)
                rec["walk_seconds"] = time.perf_counter() - t0
                if masks.shape[1] != groups:
                    raise fc.StepFailed(f"{m}: the pool masks cover {masks.shape[1]} cells, the mesh has {groups} groups")
                path = folder / f"pool_seed{s}.bin"
                path.write_bytes(Q.pool_bytes(masks))
                note = Q.pool_removes_nothing(masks, removable)
                drawn = Q.force_non_removable(masks, removable)
                per_seed[str(s)] = {"masks": _rel(ctx, path), "regions": int(masks.shape[0]), "groups": groups,
                                    "bytes": int(masks.size), "kept_share_mean": float(drawn.mean()),
                                    "distinct_masks": int(np.unique(drawn, axis=0).shape[0]), "removes_nothing": note}
                network["units"][f"{m}/seed{s}"] = rec
                for key in ("device_seconds", "cpu_recheck_seconds", "cpu_check_seconds"):
                    network[key] += float(rec[key])
                network["rows"] += int(rec["network_rows"])
                network["rows_redone_on_cpu"] += int(rec["rows_redone_on_cpu"])
                network["rows_checked_against_cpu"] += int(rec["rows_checked_against_cpu"])
                print(f"  {m} seed {s}: {masks.shape[0]} region masks, {float(drawn.mean()):.3f} of the cells drawn on "
                      f"average; network on {rec['device']} {rec['device_seconds'] * 1e3:.1f} ms, "
                      f"{rec['rows_redone_on_cpu']} rows redone on the CPU, {rec['rows_checked_against_cpu']} checked equal"
                      f"{'; NOTE: ' + note if note else ''}")
            out[m] = {"centres": _rel(ctx, centre_path), "count": int(centres.shape[0]), "seeds": per_seed}
        record = ctx.stage_dir / "network_device.json"
        record.write_text(json.dumps(network, indent=1, default=float), encoding="utf-8")
        print(f"  network rows {network['rows']} on {network['device']} ({network['device_name']}): "
              f"{network['device_seconds']:.3f} s; CPU recheck {network['cpu_recheck_seconds']:.3f} s, CPU check "
              f"{network['cpu_check_seconds']:.3f} s")
        return {"pool": out, "pool_network": {k2: v for k2, v in network.items() if k2 != "units"},
                "pool_network_record": _rel(ctx, record)}
    return Stage("pool", guarded(fn), "per mesh: the region centres, and per seed the region masks; idea 100's network on the "
                                      "GPU, checked against the CPU session (the only stage that runs a network)")


def fixed_stage() -> Stage:
    """Per mesh: idea 125's one fixed mask, rebuilt from idea 136's training labels with idea 125's rule (a cell is drawn when
    at least half of the training poses see it, non-removable cells on). In a full run the result must be byte-equal to the
    file idea 125's run drew (pinned), so the arm is that winner's fixed mask and nothing else. No network."""
    def fn(ctx: Context):
        run = _run(ctx)
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            lab = ctx.out["labels"][m]
            groups = int(ctx.out["trees"][m]["groups"])
            removable = _removable(ctx, m)
            rows = np.asarray([int(v) for v in (fc.REPO / lab["rows_train"]).read_text(encoding="utf-8").split()], np.int64)
            visible = read_bits(fc.REPO / lab["visible_train"], rows.size, groups)
            mask = Q.constant_mask(visible, removable, float(CFG["constant_keep_share"]))
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "fixed_mask.bin"
            path.write_bytes(Q.mask_bytes(mask, groups))
            recorded = [rel for rel in run["idea125_fixed_pins"] if Path(rel).parent.name == m]
            equal = None
            if recorded:
                equal = bool((fc.REPO / recorded[0]).read_bytes() == path.read_bytes())
                if not equal:
                    raise fc.StepFailed(f"{m}: the fixed mask rebuilt here differs from idea 125's recorded {recorded[0]}")
            elif ctx.mode == "full":
                raise fc.StepFailed(f"{m}: configs/pooled_whole.json names no recorded fixed mask of idea 125 for this mesh")
            out[m] = {"mask": _rel(ctx, path), "drawn_share_groups": float(mask.mean()), "training_poses": int(rows.size),
                      "equals_idea125_recorded": equal}
            print(f"  {m}: the fixed mask draws {float(mask.mean()):.3f} of the cells"
                  f"{'' if equal is None else ' (byte-equal to idea 125 recorded mask)'}")
        return {"fixed": out}
    return Stage("fixed", guarded(fn), "per mesh: idea 125's fixed mask rebuilt from idea 136's training labels (byte-equal to "
                                       "125's recorded mask in a full run)")


def holes_stage() -> Stage:
    """Per mesh, on idea 96's held-out far cap views (idea 136's ray labels): the groups the rays see that the pooled mask of
    the view's region hides, and that the fixed mask hides. Counted and reported only: holes are never pass / fail. The
    region of a view is chosen exactly as the tool chooses it (float32 centres and camera). No network."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, lab = ctx.out["meshes"][m], ctx.out["labels"][m]
            groups = int(ctx.out["trees"][m]["groups"])
            removable = _removable(ctx, m)
            triangles = np.load(ctx.root / ctx.out["trees"][m]["group_triangles"])
            cap = np.asarray(info["cap_far_rows"], np.int64)
            cap_file = np.asarray([int(v) for v in (fc.REPO / lab["rows_cap"]).read_text(encoding="utf-8").split()], np.int64)
            if cap_file.tolist() != cap.tolist():
                raise fc.StepFailed(f"{m}: idea 136's cap rows are not idea 96's cap_far_rows")
            poses = read_poses(fc.REPO / info["poses"])
            cameras = poses[cap].astype(np.float32).astype(np.float64)
            if not np.isfinite(cameras).all():
                raise fc.StepFailed(f"{m}: a held-out cap row has no pose in {info['poses']}")
            visible = read_bits(fc.REPO / lab["visible_cap"], cap.size, groups)
            centres = np.frombuffer((ctx.root / ctx.out["pool"][m]["centres"]).read_bytes(), "<f4").reshape(-1, 4)
            region, contains = Q.choose_pooled_many(centres.astype(np.float64), cameras)
            rec: Dict[str, Any] = {"views": int(cap.size), "inside_a_ball_share": float(contains.mean()), "pooled": {}}
            for s in seeds:
                pool = np.fromfile(ctx.root / ctx.out["pool"][m]["seeds"][str(s)]["masks"], np.uint8).reshape(-1, groups)
                drawn = Q.force_non_removable(pool[region], removable)
                rec["pooled"][str(s)] = Q.hole_stats(drawn, visible, triangles)
            fixed = np.fromfile(ctx.root / ctx.out["fixed"][m]["mask"], np.uint8).astype(bool)
            rec["fixed_mask"] = Q.hole_stats(np.repeat(Q.force_non_removable(fixed, removable)[None, :], cap.size, axis=0),
                                             visible, triangles)
            rec["pooled_worst_seed_hole_share_groups"] = max(v["hole_share_groups"] for v in rec["pooled"].values())
            out[m] = rec
            print(f"  {m}: holes on {cap.size} held-out views (share of the visible groups): pooled, worst seed "
                  f"{100.0 * rec['pooled_worst_seed_hole_share_groups']:.3f} %; fixed mask "
                  f"{100.0 * rec['fixed_mask']['hole_share_groups']:.1f} %")
        path = ctx.stage_dir / "holes.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        return {"holes": _rel(ctx, path)}
    return Stage("holes", guarded(fn), "per mesh: wrongly hidden groups of the pooled mask and of the fixed mask on the held-out "
                                       "far cap views (reported only)")


def paths_stage() -> Stage:
    """Per mesh: the camera paths inside the far shells and the cap (idea 99's split_camera_paths, the path seed), written as
    camera_paths.csv for the tool's --path."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            info, prep = ctx.out["meshes"][m], ctx.out["prep"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            rows = LIVE.split_camera_paths(info["rig_centre"], info["distances"], prep["cap_min_y"], int(CFG["path_seed"]),
                                           paths=int(CFG["paths"]), frames=int(ctx.p["frames"]))
            path_csv = write_paths(folder / "camera_paths.csv", rows)
            out[m] = {"paths": _rel(ctx, path_csv), "rows": int(rows.shape[0])}
            print(f"  {m}: {rows.shape[0]} camera positions ({CFG['paths']} paths of {ctx.p['frames']} frames)")
        return {"camera_paths": out}
    return Stage("paths", guarded(fn), "per mesh, the camera paths inside the far shells and the cap (seed from the config)")


def timing_stage() -> Stage:
    """Per mesh: the tool with the whole mesh twice (the baseline and its A/A twin), the pooled arm of each seed, idea 125's
    fixed mask and the GPU cull, on the camera paths; the header, the frame rows and one resident size per arm checked."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = Q.arm_names(seeds)
        timed: Dict[str, Any] = {}
        for m in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{m}: {problem}")
            info = ctx.out["meshes"][m]
            folder = ctx.stage_dir / m
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "run"
            pools = {s: ctx.root / ctx.out["pool"][m]["seeds"][str(s)]["masks"] for s in seeds}
            # The tool's flags, as cpp/src/nosp_x155_pooled_whole.cpp reads them. The camera looks at the rig centre.
            rig = ",".join(_num(v) for v in info["rig_centre"])
            args = [TOOL, *[str(a) for a in info["mesh_args"]], "--max-group", str(int(CFG95["max_group"])),
                    "--target", rig, "--removable", str(ctx.root / ctx.out["trees"][m]["removable"]),
                    "--pool-centres", str(ctx.root / ctx.out["pool"][m]["centres"]),
                    "--fixed-mask", str(ctx.root / ctx.out["fixed"][m]["mask"]),
                    "--path", str(ctx.root / ctx.out["camera_paths"][m]["paths"]), "--out", str(prefix),
                    "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])), "--fovy", _num(info["fovy"]),
                    "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(ctx.p["repeats"])),
                    "--draws", str(int(CFG["draws"])), "--order-seed", str(int(CFG["order_seed"])),
                    *Q.pool_tokens(pools)]
            proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3, 5))
            if proc.returncode == 3:
                raise Incomplete(f"{m}: the tool reports no AC power; plug in and re-run")
            if proc.returncode == 5:
                raise Incomplete(f"{m}: the tool found no OpenGL 4.3 context for the gpu_cull arm")
            frames_path = Path(f"{prefix}_frames.csv")
            if not frames_path.is_file():
                raise fc.StepFailed(f"{m}: the tool wrote no {frames_path.name} (exit {proc.returncode})")
            header, rows = read_frames(frames_path)
            problem = G.renderer_problem(header, CFG["renderer_required"])
            if problem:
                raise Incomplete(f"{m}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
            problems = G.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                         repeats=ctx.p["repeats"], allow_battery=bool(CFG["allow_battery"]))
            if header.get("draws") != str(int(CFG["draws"])):
                problems.append(f"draws {header.get('draws')!r}, expected {CFG['draws']}")
            if header.get("network_at_run_time") != "0":
                problems.append("the tool does not state network_at_run_time=0")
            if header.get("triangles") != str(int(info["triangles"])) or \
                    header.get("groups") != str(int(ctx.out["trees"][m]["groups"])):
                problems.append(f"the tool drew {header.get('triangles')} triangles in {header.get('groups')} groups, expected "
                                f"{info['triangles']} in {ctx.out['trees'][m]['groups']}")
            if problems:
                raise fc.StepFailed(f"{m}: frames.csv header: " + "; ".join(problems))
            check_frames(rows, int(CFG["paths"]), int(ctx.p["frames"]), arms, int(CFG["pool_count"]))
            resident: Dict[str, int] = {}
            for arm in arms:
                sizes = {r["resident_bytes"] for r in rows if r["arm"] == arm}
                if len(sizes) != 1:
                    raise fc.StepFailed(f"{m}: arm {arm} reports {len(sizes)} resident sizes, expected one")
                resident[arm] = int(sizes.pop())
            timed[m] = {"dir": _rel(ctx, folder), "frames": _rel(ctx, frames_path), "header": dict(header),
                        "resident_bytes": resident}
            print(f"  {m}: {len(rows)} frame rows, {len(arms)} arms, {float(header.get('seconds', 'nan')):.0f} s in the tool")
        return {"timed": timed}
    return Stage("timing", guarded(fn), "per mesh: the tool on the camera paths: the whole mesh twice, the pooled arm per seed, "
                                        "the fixed mask and the GPU cull; header, rows and resident sizes checked")


def score_stage() -> Stage:
    """Per tier: the pooled A/A control (full_b / full), the pooled worst-seed median of the gated arm over the whole mesh
    with its joint CI over path ids, and the reported arms (idea 93's pooled_core)."""
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        arms = Q.arm_names(seeds)
        gated = [Q.pooled_arm(s) for s in seeds]
        ids = np.arange(int(CFG["paths"]), dtype=np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        draws = K.split_bootstrap_draws(ids.size, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        holes = json.loads((ctx.root / ctx.out["holes"]).read_text(encoding="utf-8"))
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for m in order:
            info, timed = ctx.out["meshes"][m], ctx.out["timed"][m]
            renderer = G.renderer_problem(timed["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{m}: {renderer}")
            _, rows = read_frames(ctx.root / timed["frames"])
            sums[m] = {}
            for arm in arms:
                sel = [r for r in rows if r["arm"] == arm]
                pids = np.array([r["path"] for r in sel], np.int64)
                cost = Q.frame_cost([r["cpu_ns"] for r in sel], [r["gpu_ns_median"] for r in sel], arm)
                sums[m][arm] = Q.frame_sums(cost, pids, ids)
            res = {k2: int(v) for k2, v in timed["resident_bytes"].items()}
            ratios = {a: float(sums[m][a].sum() / sums[m]["full"].sum()) for a in arms}
            per_mesh[m] = {"tier": info["tier"], "triangles": info["triangles"], "resident_bytes": res,
                           "pool_cpu_bytes": int(timed["header"].get("pool_bytes", 0)),
                           "range_table_cpu_bytes": int(timed["header"].get("range_table_bytes", 0)),
                           "gpu_cull_packed": timed["header"].get("gpu_cull_packed"),
                           "gpu_cull_mismatch_frames": int(timed["header"].get("gpu_cull_mismatch_frames", -1)),
                           "gpu_cull_cell_diff_max": int(timed["header"].get("gpu_cull_cell_diff_max", -1)),
                           "arms": {arm: arm_report(rows, arm, int(info["triangles"])) for arm in arms},
                           "ratio_vs_full": ratios, "ratio_worst_seed": max(ratios[a] for a in gated),
                           "pool": {str(s): ctx.out["pool"][m]["seeds"][str(s)] for s in seeds},
                           "holes": holes[m]}
            for arm in ("full", "full_b"):
                if per_mesh[m]["arms"][arm]["no_draw_frames"]:
                    problems.append(f"{m} {arm}: a frame draws nothing")

        def pooled(num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [sums[m][a] for a in num_arms] for m in meshes},
                                      {m: sums[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            # The declared gate: the pooled arm against each real baseline of the idea (whole mesh, fixed mask, GPU cull).
            gate_vs = {"full": pooled(gated, "full", meshes),
                       "fixed_mask": pooled(gated, Q.FIXED_ARM, meshes),
                       "gpu_cull": pooled(gated, Q.GPU_CULL_ARM, meshes)}
            gate = gate_vs["full"]
            reported = {"fixed_mask_vs_full": pooled([Q.FIXED_ARM], "full", meshes),
                        "gpu_cull_vs_full": pooled([Q.GPU_CULL_ARM], "full", meshes),
                        "pooled_vs_gpu_cull": gate_vs["gpu_cull"],
                        "pooled_vs_fixed_mask": gate_vs["fixed_mask"]}
            # Reported arms at least as fast as the gated one (PLAYGROUND_RULES section 11: such a PASS is not clean).
            faster = [name for name, key in ((Q.FIXED_ARM, "fixed_mask_vs_full"), (Q.GPU_CULL_ARM, "gpu_cull_vs_full"))
                      if float(reported[key]["median"]) <= float(gate["median"])]
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "gate_vs": gate_vs, "reported": reported,
                           "reported_arms_at_least_as_fast": faster}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"median_ratio_vs_fixed_mask_{unit}"] = round(float(gate_vs["fixed_mask"]["median"]), 9)
            ctx.metrics[f"ci_upper_vs_fixed_mask_{unit}"] = round(float(gate_vs["fixed_mask"]["ci_upper"]), 9)
            ctx.metrics[f"median_ratio_vs_gpu_cull_{unit}"] = round(float(gate_vs["gpu_cull"]["median"]), 9)
            ctx.metrics[f"ci_upper_vs_gpu_cull_{unit}"] = round(float(gate_vs["gpu_cull"]["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            ctx.metrics[f"fixed_mask_ratio_vs_full_{unit}"] = round(float(reported["fixed_mask_vs_full"]["median"]), 9)
            ctx.metrics[f"gpu_cull_ratio_vs_full_{unit}"] = round(float(reported["gpu_cull_vs_full"]["median"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled / whole mesh {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}, "
                  f"{Q.pct_faster(float(gate['median']))}); GPU cull / whole {_f(reported['gpu_cull_vs_full']['median'])}; "
                  f"fixed mask / whole {_f(reported['fixed_mask_vs_full']['median'])}; A/A {_f(control['median'])} half-width "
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
        # Every figure above is kept either way; a failing control or a short tier says nothing about the arms' timings, so
        # the verdict is INCOMPLETE, not a FAIL.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control (full_b / full), the pooled worst-seed median against "
                                       "the whole mesh and its joint CI; the reported arms, decision times and holes")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        rows = []
        base_keys = {"full": "vs_full", "fixed_mask": "vs_fixed_mask", "gpu_cull": "vs_gpu_cull"}
        for unit, u in units.items():
            row = {"unit": unit}
            for base, key in base_keys.items():
                g = u["gate_vs"][base]
                if not (np.isfinite(g["median"]) and np.isfinite(g["ci_upper"])):
                    raise fc.StepFailed(f"{unit}: the pooled statistic against {base} is not finite; no verdict is read from it")
                row[f"median_ratio_{key}"] = g["median"]
                row[f"ci_upper_{key}"] = g["ci_upper"]
            rows.append(row)
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        faster = {unit: u["reported_arms_at_least_as_fast"] for unit, u in units.items() if u["reported_arms_at_least_as_fast"]}
        mark = ""
        if result.verdict == "PASS" and faster:
            mark = (" NOT A CLEAN PASS (PLAYGROUND_RULES section 11): a reported arm is at least as fast as the gated one in "
                    + "; ".join(f"{t}: {', '.join(a)}" for t, a in faster.items())
                    + ". Read the holes table before comparing with the fixed mask. Reported to the owner, not graduated.")
        net = ctx.out["pool_network"]
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).{mark}", "",
                 "| tier | meshes | pooled / whole mesh (median, CI upper) | pooled / fixed mask (median, CI upper) | pooled / "
                 "GPU cull (median, CI upper) | A/A | A/A half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            c = u["control"]
            v = u["gate_vs"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(v['full']['median'])}, {_f(v['full']['ci_upper'])} | "
                         f"{_f(v['fixed_mask']['median'])}, {_f(v['fixed_mask']['ci_upper'])} | "
                         f"{_f(v['gpu_cull']['median'])}, {_f(v['gpu_cull']['ci_upper'])} | {_f(c['median'])} | "
                         f"{100.0 * c['half_width']:.3f} % | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the {CFG['paths']} camera path ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Paths: seed {CFG['path_seed']}, "
                  f"{ctx.p['frames']} frames each; order seed {CFG['order_seed']}, {CFG['draws']} iterations per timer query, "
                  "each a depth clear, the arm's per-frame work and its draw. Frame cost = max(CPU, GPU) per iteration.", "",
                  "Where a network ran: only in the pool stage, ahead of time, on "
                  f"{net['device']} ({net['device_name']}): {net['rows']} rows in {net['device_seconds']:.3f} s, "
                  f"{net['rows_redone_on_cpu']} rows redone with the CPU session near the threshold, "
                  f"{net['rows_checked_against_cpu']} rows checked equal to it. The tool runs no network.", "",
                  "## Per tier, reported with the gate (never gated)", "",
                  "| tier | GPU cull / whole mesh | fixed mask (idea 125) / whole mesh | pooled / GPU cull | pooled / fixed mask | "
                  "reported arms at least as fast as pooled |", "|---|---:|---:|---:|---:|---|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['gpu_cull_vs_full']['median'])} | {_f(r['fixed_mask_vs_full']['median'])} | "
                         f"{_f(r['pooled_vs_gpu_cull']['median'])} | {_f(r['pooled_vs_fixed_mask']['median'])} | "
                         f"{', '.join(u['reported_arms_at_least_as_fast']) or 'none'} |")
        lines += ["", "## Holes on the held-out far cap views (idea 136's ray labels; counted, reported, never pass / fail)", "",
                  "| mesh | views | visible triangles / mesh | pooled: hidden share of the visible groups, worst seed | pooled: "
                  "views with a hole, worst seed | pooled: triangles drawn / mesh | fixed mask: hidden share of the visible "
                  "groups | fixed mask: views with a hole | fixed mask: triangles drawn / mesh |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                h = per_mesh[m]["holes"]
                pooled_h = list(h["pooled"].values())
                fx = h["fixed_mask"]
                lines.append(f"| {m} | {h['views']} | {_f(fx['visible_share_triangles'])} | "
                             f"{100.0 * max(p['hole_share_groups'] for p in pooled_h):.3f} % | "
                             f"{100.0 * max(p['views_with_a_hole'] for p in pooled_h):.0f} % | "
                             f"{_f(max(p['drawn_share_triangles'] for p in pooled_h))} | "
                             f"{100.0 * fx['hole_share_groups']:.1f} % | {100.0 * fx['views_with_a_hole']:.0f} % | "
                             f"{_f(fx['drawn_share_triangles'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | pooled / whole per seed | triangles drawn / mesh: pooled per seed; fixed; GPU cull | "
                  "draw ranges, pooled (mean) | lookup ns p50 / p95 / p99 (worst seed) | CPU us per frame p50 / p95 / p99: "
                  "whole; pooled (worst seed); GPU cull | CPU-bound frames, pooled | pool note |",
                  "|---|---|---:|---|---|---:|---|---|---:|---|"]
        for unit, u in units.items():
            for m in u["meshes"]:
                s = per_mesh[m]
                arms = s["arms"]
                pooled_arms = [arms[Q.pooled_arm(x)] for x in seeds]
                worst = max(pooled_arms, key=lambda a: a["cpu_ns"]["p99"])
                dec = max((a["decision_ns"] for a in pooled_arms), key=lambda d: d["p99"])

                def cpu(a: Mapping[str, Any]) -> str:
                    return f"{_us(a['cpu_ns']['p50'])} / {_us(a['cpu_ns']['p95'])} / {_us(a['cpu_ns']['p99'])}"

                notes = "; ".join(f"seed {x}: {s['pool'][str(x)]['removes_nothing']}" for x in seeds
                                  if s["pool"][str(x)]["removes_nothing"]) or "none"
                lines.append(
                    f"| {m} | {unit} | {s['triangles']} | "
                    f"{'; '.join(_f(s['ratio_vs_full'][Q.pooled_arm(x)]) for x in seeds)} | "
                    f"{'; '.join(_f(a['triangles_share_mean']) for a in pooled_arms)}; "
                    f"{_f(arms[Q.FIXED_ARM]['triangles_share_mean'])}; {_f(arms[Q.GPU_CULL_ARM]['triangles_share_mean'])} | "
                    f"{np.mean([a['ranges_mean'] for a in pooled_arms]):.0f} | "
                    f"{dec['p50']:.0f} / {dec['p95']:.0f} / {dec['p99']:.0f} | "
                    f"{cpu(arms['full'])}; {cpu(worst)}; {cpu(arms[Q.GPU_CULL_ARM])} | "
                    f"{100.0 * max(a['cpu_bound_share'] for a in pooled_arms):.0f} % | {notes} |")
        mism = {m: per_mesh[m]["gpu_cull_mismatch_frames"] for m in per_mesh if per_mesh[m]["gpu_cull_mismatch_frames"]}
        lines += ["", "GPU cull against its CPU reference (read back once per frame, untimed): "
                  + (", ".join(f"{m}: {n} frames differ (at most {per_mesh[m]['gpu_cull_cell_diff_max']} groups)"
                               for m, n in mism.items()) if mism else "the kept groups are equal on every frame") + ".", "",
                  "## What this does not say", "",
                  "- The pooled mask is built from idea 100's network (idea 136's files); its holes are that network's. The "
                  "holes are measured on the held-out far cap views, not on the frames of the camera paths (no ray labels "
                  "exist for those).",
                  "- The fixed mask is faster because it draws far fewer triangles; the holes table shows what it hides. "
                  "The two masks do not answer the same question.",
                  "- The GPU cull removes only groups that the hardware culls or clips anyway (no holes by construction); it "
                  "removes no occluded group. On these paths the camera looks at the mesh, so the frustum test removes little.",
                  "- A pooled mask covers its region only as far as the network's answers at 7 camera points do. A camera "
                  "outside every ball uses the nearest region.",
                  "- The frame is one mesh, one draw, flat shading at 1024 x 1024: the cost is vertex work and fill. A "
                  "heavier shader moves the balance.",
                  "- The paths are synthetic; the bootstrap resamples only 8 of them, so the CI is wide by construction.",
                  "- One laptop and GPU model (RTX 3080 Laptop).",
                  f"- Quick runs time one real tier mesh ({CFG['quick_mesh']}), one seed and {CFG['quick_repeats']} timed "
                  "rounds, and are never a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        if not CFG["gate"]["declared"]:
            raise Incomplete("gate not declared (configs/pooled_whole.json gate.declared): the report is written ("
                             f"{_rel(ctx, report)}); no verdict is read from an undeclared gate")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _digests() -> Dict[str, str]:
    rels = [*CFG["pins"], *(k for r in CFG["source_runs"].values()
                            for sect in ("group_pins", "idea100_pins", "label_pins", "pose_pins", "idea125_fixed_pins")
                            for k in r[sect])]
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in rels}


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config96=F96.CFG, pinned_sha256=_digests()),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds per arm.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"]), frames=int(CFG["frames"])),
    # Quick: ONE real tier mesh (quick_mesh, T100k_3), one seed, 3 timed rounds, 120 frames per path. It proves the wiring
    # and is never a verdict.
    quick=dict(mesh_names=[CFG["quick_mesh"]], units=[CFG["quick_mesh"]], expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"]), frames=int(CFG["quick_frames"])),
)

STAGES = [source_stage(), tool_stage(), estimate_stage(), tree_stage(), pool_stage(), fixed_stage(), holes_stage(),
          paths_stage(), timing_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
