"""
Idea 150 - idea 109's live shadow-caster network, evaluated ON THE GPU: per frame a compute shader runs the network from
weights in a GPU buffer, a cull pass keeps a group when keep_prob >= tau AND its box meets the light frustum, and one
indirect multi-draw reads the kept list straight from GPU buffers (no trip through the CPU, no ONNX Runtime, no Python in
the frame). Gated against light-frustum culling done on the CPU AND done on the GPU, every cost counted, per size tier, on
idea 96's 9 merged meshes and idea 109's held-out light poses. Plan: .ignore/implementation/plan_shadow_caster_gpu_network.md.

Where and when a network runs:
    train    GPU (CUDA, playground/_shared/gpu_train.py), before the run-time path exists
    masks    GPU (CUDA, large batches): calibration and held-out poses; a sample is checked equal to the CPU path
    draw     GPU (OpenGL compute shader), live, INSIDE the timed frame of the gated arm
No network runs on the CPU in any timed path. The CPU forward pass (numpy, and the tool's reference) is a check only.

How the reuse works. Idea 109's recorded run is READ (state.json, each mesh's group map, boxes, held-out light poses and
held-out labels, all pinned by sha256), never re-run; its core module is loaded by path for frustum_keep_mask,
split_light_poses and the baseline guard. Idea 96's flow is loaded by path under a private name for the shared statistics
(idea 93's pooled_core P, idea 56's bootstrap draws K, idea 73's CI constants BAR, idea 95's size tiers Z, idea 87's
gpu_core G). Nothing of theirs is rebound or edited.

    source      the pins, then idea 109's recorded meshes, groups, held-out light poses and held-out labels, read
    tool        idea 150's tool at its pin, then --self-check (CPU reference) and --gpu-self-check (compute passes and the
                indirect draw against the reference, on a hidden GL 4.3 window)
    estimate    quick: the planned seconds of this quick run, printed before anything runs (planning rates in the config).
                full: the seconds of a completed quick run scaled to the full sizes (meshes x seeds x arms x views x
                rounds x draws, and the training steps). No completed quick run: no number is printed and the full run
                stops here. A network stage estimated over 30 min ends it too
    room        PRE-CHECK, before the long stages: the frame cost of the exact visible groups (the oracle) against the
                CPU light frustum's, timed with few rounds; under 2 % of room in a tier ends the run INCOMPLETE; the
                GPU frustum arm must keep the CPU frustum's groups; idea 109's baseline guard is read here too
    poses       per mesh: ONE pool of training light poses (idea 109's split_light_poses, 8 times its count)
    labels      per mesh: the tool's labels on the held-out poses (must agree with idea 109's) and on the training pool
    train       per mesh: one network per seed, trained at once on the GPU; the size ladder on the first seed (reported)
    masks       per mesh and seed: keep_prob on the calibration and held-out poses (GPU batches, a sample checked against
                the CPU path), tau, the expected keep list (network AND frustum), holes; the constant keep list
    draw        per mesh: the tool's timed draw, arms full, full_b, frustum, frustum_gpu, oracle, net per seed, const_gpu;
                the GPU's keep_prob must equal the reference and the drawn groups the expected list
    score       per tier: the pooled A/A control and the pooled worst-seed network / frustum frame-cost ratios (CPU and
                GPU frustum) with their joint CI; time per decision p50 / p95 / p99; reported figures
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
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

IDEA = Path(__file__).resolve().parents[1]
_playground = IDEA.parent
_scripts = Path(__file__).resolve().parent
for _p in (_playground / "_shared", _scripts):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import gpu_net_core as N  # noqa: E402  (this idea's gate, features, weight file, keep rule, checks, estimate, CSV reader)
import train_net as TR  # noqa: E402  (training and batched inference on the GPU)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import cpu_network_guard, network_device, refuse_cpu_training_env  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "shadow_gpu_net.json").read_text(encoding="utf-8"))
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
P, K, BAR = F93.P, F92.K, F92.BAR
Q109 = _load("idea109_core_for150", CFG["idea109_core"])  # frustum_keep_mask, split_light_poses, the baseline guard
guarded = F95.guarded

GATE, DECLARED, GATE_SPEC = N.GATE, N.DECLARED, N.GATE_SPEC
TOOL = fc.REPO / CFG["tool"]
GUARD_LOOSENED: Dict[str, float] = dict(CFG.get("guard_keep_max_by_shell", {}))
LIGHT_COLUMNS = ["pose", "split", "shell", "direction_id", "x", "y", "z"]
# The light-pose values that must be idea 109's (the held-out split is its recorded one).
SHARED_LIGHT_KEYS = ("shells", "directions_heldout", "heldout_seed", "fovy", "map_size", "near_factor", "far_factor")
EXIT_NO_GL43 = 5
STAGE_DEVICES = {"room": "GPU (OpenGL draw; no network)", "labels": "GPU (OpenGL occlusion queries; no network)",
                 "train": "GPU (CUDA, _shared/gpu_train.py)",
                 "masks": "GPU (CUDA, large batches; a sample checked on the CPU)",
                 "draw": "GPU (OpenGL compute shader, inside the timed frame)"}


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _us(ns: Any) -> str:
    return f"{float(ns) / 1000.0:.2f}" if isinstance(ns, (int, float)) and np.isfinite(ns) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _pin_check(pins: Dict[str, str]) -> None:
    unpinned = sorted(rel for rel, want in pins.items() if not want)
    if unpinned:
        raise Incomplete("not pinned yet (configs/shadow_gpu_net.json): " + ", ".join(unpinned[:5]))
    problems = []
    for rel, want in pins.items():
        path = fc.REPO / rel
        if not path.is_file():
            problems.append(f"{rel} is missing")
        elif fc.sha256_file(path) != want:
            problems.append(f"{rel} changed (is {fc.sha256_file(path)}, pinned {want})")
    if problems:
        raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems[:8]))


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


def _mask_of(path: Path, rows: int, groups: int) -> np.ndarray:
    data = np.fromfile(path, np.uint8)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path.name} has {data.size} bytes, expected {rows} x {groups}")
    return data.reshape(rows, groups).astype(bool)


def _probs_of(path: Path, rows: int, groups: int) -> np.ndarray:
    data = np.fromfile(path, np.float32)
    if data.size != rows * groups:
        raise fc.StepFailed(f"{path.name} has {data.size} values, expected {rows} x {groups}")
    return data.reshape(rows, groups)


def _seeds(ctx: Context) -> List[int]:
    return [int(s) for s in ctx.p["seeds"]]


def _ladder(ctx: Context) -> List[List[int]]:
    return [[int(h) for h in size] for size in ctx.p["ladder"]]


def _size_name(hidden: Sequence[int]) -> str:
    return "x".join(str(int(h)) for h in hidden)


def _near_far(info: Dict[str, Any]) -> Tuple[float, float]:
    return float(LP["near_factor"]) * float(info["radius"]), float(LP["far_factor"]) * float(info["radius"])


def _boxes(info: Dict[str, Any]) -> Tuple[np.ndarray, np.ndarray]:
    """(lo (G, 3), hi (G, 3)): each group's box, idea 109's recorded boxes (float32, six per group)."""
    raw = np.fromfile(fc.REPO / info["boxes"], np.float32)
    if raw.size != int(info["groups"]) * 6:
        raise fc.StepFailed(f"{info['boxes']} holds {raw.size} values, expected {info['groups']} x 6")
    b = raw.reshape(-1, 6).astype(np.float64)
    return b[:, :3], b[:, 3:]


def _frustum_np(info: Dict[str, Any], xyz: np.ndarray) -> np.ndarray:
    """(V, G) bool: idea 109's numpy light-frustum mask of the mesh's groups at the given light positions."""
    near, far = _near_far(info)
    lo, hi = _boxes(info)
    return Q109.frustum_keep_mask(xyz, info["rig_centre"], float(LP["fovy"]), near, far, lo, hi).astype(bool)


def _features(info: Dict[str, Any], xyz: np.ndarray) -> np.ndarray:
    """The network inputs of light positions, with the rig centre and the radius as the tool parses them (float32 of text9)."""
    return N.light_features(xyz, [N.f32_of_text(v) for v in info["rig_centre"]], N.f32_of_text(info["radius"]))


def _pass_args(info: Dict[str, Any], lights: Path) -> List[Any]:
    """The flags the tool's labels and draw modes share: the mesh, idea 109's group map, the light rows and the light's
    frustum (idea 109's values)."""
    near, far = _near_far(info)
    return [*info["mesh_args"], "--group-of", fc.REPO / info["group_of"], "--lights", lights,
            "--rig", ",".join(N.text9(v) for v in info["rig_centre"]), "--fovy", str(LP["fovy"]),
            "--map", str(LP["map_size"]), "--near", N.text9(near), "--far", N.text9(far)]


def _heldout(ctx: Context, mesh: str) -> Tuple[List[Dict[str, str]], np.ndarray, np.ndarray]:
    """(light rows, xyz (V, 3), direction ids (V,)) of idea 109's recorded held-out light poses of one mesh."""
    rows = _read_rows(fc.REPO / ctx.out["meshes"][mesh]["heldout_lights"])
    dirs = np.asarray([int(r["direction_id"]) for r in rows], np.int64)
    return rows, _xyz(rows), dirs


def _timed_draw(ctx: Context, mesh: str, folder: Path, arms: Sequence[Tuple[str, str]], repeats: int,
                warmup: int) -> Tuple[Dict[str, str], List[Dict[str, Any]], Path]:
    """One run of the tool's draw mode on the mesh's held-out light poses with the named arms. Checks the renderer, the
    header and the row count; returns (header, rows, output prefix)."""
    info = ctx.out["meshes"][mesh]
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}")
    folder.mkdir(parents=True, exist_ok=True)
    prefix = folder / "run"
    held = fc.REPO / info["heldout_lights"]
    args = [TOOL, "--mode", "draw", *_pass_args(info, held), "--radius", N.text9(info["radius"]),
            "--draws", str(int(DRAW["draws"])), "--warmup", str(int(warmup)), "--repeats", str(int(repeats)),
            "--order-seed", str(int(DRAW["order_seed"]))]
    for name, spec in arms:
        args += ["--arm", f"{name}={spec}"]
    args += ["--out", prefix]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    proc = fc.run(args, log=folder / "tool.log", ok_codes=(0, 3, EXIT_NO_GL43))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    if proc.returncode == EXIT_NO_GL43:
        raise Incomplete(f"BLOCKED: {mesh}: the tool got no OpenGL 4.3 context; the compute passes cannot run")
    shadow = Path(f"{prefix}_shadow.csv")
    if not shadow.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {shadow.name} (exit {proc.returncode})")
    header, rows = N.read_shadow_csv(shadow)
    problem = Q109.renderer_problem(header.get("renderer", "unknown"), CFG["renderer_required"])
    if problem:
        raise Incomplete(f"BLOCKED: {mesh}: {problem}; the GPU must be the RTX 3080")
    problems = N.header_problems(header, order_seed=int(DRAW["order_seed"]), warmup=int(warmup), repeats=int(repeats),
                                 draws=int(DRAW["draws"]), allow_battery=bool(CFG["allow_battery"]))
    if problems:
        raise fc.StepFailed(f"{mesh}: shadow.csv header: " + "; ".join(problems))
    if int(header["groups"]) != int(info["groups"]) or int(header["triangles"]) != int(info["triangles"]):
        raise fc.StepFailed(f"{mesh}: the tool read {header['groups']} groups and {header['triangles']} triangles, idea 109 "
                            f"recorded {info['groups']} and {info['triangles']}")
    if len(rows) != len(arms) * int(info["heldout_poses"]):
        raise fc.StepFailed(f"{mesh}: shadow.csv has {len(rows)} rows, expected {len(arms)} arms x {info['heldout_poses']} poses")
    return header, rows, prefix


def _costs(rows: Sequence[Dict[str, Any]], arm: str, n_poses: int) -> Dict[str, np.ndarray]:
    """The three measured parts of one arm per pose (ns per frame) and their sum, the frame cost."""
    gpu = N.arm_series(rows, arm, n_poses, "gpu_ns_median")
    pick = N.arm_series(rows, arm, n_poses, "pick_ns_median")
    submit = N.arm_series(rows, arm, n_poses, "submit_ns_median")
    return {"gpu": gpu, "pick": pick, "submit": submit, "frame": N.frame_cost(gpu, pick, submit, arm)}


def _dir_sums(values: np.ndarray, dirs: np.ndarray, n_dirs: int) -> np.ndarray:
    """Per light direction, the sum over its light poses (one per shell) of a per-pose value."""
    return np.bincount(dirs, weights=values, minlength=n_dirs).astype(np.float64)


def _tiers(ctx: Context) -> Dict[str, List[str]]:
    names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
    by = {t: [m for m in ctx.out["order"] if ctx.out["meshes"][m]["tier"] == t] for t in names}
    return {t: ms for t, ms in by.items() if ms}


def _work(ctx: Context) -> Dict[str, Dict[str, float]]:
    """The sizes of this run per estimated stage (gpu_net_core.stage_work)."""
    meshes = [ctx.out["meshes"][m] for m in ctx.out["order"]]
    seeds = _seeds(ctx)
    return N.stage_work([int(m["groups"]) for m in meshes], [int(m["triangles"]) for m in meshes],
                        train_poses=int(ctx.p["directions_train"]) * len(LP["shells"]),
                        heldout_poses=int(LP["directions_heldout"]) * len(LP["shells"]), seeds=len(seeds),
                        ladder=len(_ladder(ctx)), max_steps=int(ctx.p["max_steps"]),
                        held_fraction=float(NET["held_fraction"]), arms_room=len(N.ROOM_ARMS),
                        arms_draw=len(N.arm_names(seeds)),
                        rounds_room=int(DRAW["room_warmup"]) + int(ctx.p["room_repeats"]),
                        rounds_draw=int(DRAW["warmup"]) + int(ctx.p["repeats"]), draws=int(DRAW["draws"]))


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 109's finished run of the same mode, read: every pinned file checked, then its recorded meshes, groups,
    held-out light poses and held-out labels taken as they are. Nothing of idea 109 is run."""
    def fn(ctx: Context):
        run = CFG["source_runs"]["full"]  # both modes read idea 109's full run; quick uses only quick_mesh of it
        state_rel = f"{run['root']}/state.json"
        _pin_check({**CFG["pins"], **F96.CFG["pins"], **F95.CFG["pins"], state_rel: run["state_sha256"], **run["file_pins"]})
        lp109 = json.loads((fc.REPO / CFG["idea109_config"]).read_text(encoding="utf-8"))["light_poses"]
        differ = [k for k in SHARED_LIGHT_KEYS if lp109[k] != LP[k]]
        if differ:
            raise fc.StepFailed(f"configs/shadow_gpu_net.json light_poses differ from idea 109's in {differ}")
        if int(LP["heldout_seed"]) in (*_seeds(ctx), int(LP["train_seed"])):
            raise fc.StepFailed("a training seed equals the held-out seed")
        st = json.loads((fc.REPO / state_rel).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "tree", "poses", "labels") if s not in st]
        if missing:
            raise Incomplete(f"idea 109's {ctx.mode} run lacks the stages {missing}")
        src = st["source"]["outputs"]
        order = [m for m in src["order"] if m in ctx.p["mesh_names"]]
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 109 has {sorted(src['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        root = Path(run["root"])
        meshes: Dict[str, Any] = {}
        expected_pins = set()
        for m in order:
            e, g = src["meshes"][m], st["tree"]["outputs"]["groups"][m]
            files = {"group_of": (root / g["group_of"]).as_posix(), "boxes": (root / g["boxes"]).as_posix(),
                     "heldout_lights": (root / st["poses"]["outputs"]["poses"][m]["lights"]["heldout"]).as_posix(),
                     "heldout_visible": (root / st["labels"]["outputs"]["labels"][m]["heldout"]).as_posix()}
            expected_pins |= set(files.values())
            obj = [a for a in e["mesh_args"] if str(a).lower().endswith(".obj")]
            if not obj or not Path(obj[0]).is_file():
                raise Incomplete(f"{m}: idea 109's mesh {obj[0] if obj else e['mesh_args']} is missing")
            held = int(st["poses"]["outputs"]["poses"][m]["counts"]["heldout"])
            if held != int(LP["directions_heldout"]) * len(LP["shells"]):
                raise fc.StepFailed(f"{m}: idea 109 recorded {held} held-out poses, expected "
                                    f"{LP['directions_heldout']} directions x {len(LP['shells'])} shells")
            meshes[m] = {"triangles": int(e["triangles"]), "tier": e["tier"],
                         "rig_centre": [float(v) for v in e["rig_centre"]], "mesh_args": [str(a) for a in e["mesh_args"]],
                         "groups": int(g["groups"]), "radius": float(g["radius"]), "heldout_poses": held, **files}
        if not expected_pins <= set(run["file_pins"]) or (ctx.mode == "full" and set(run["file_pins"]) != expected_pins):
            raise fc.StepFailed("configs/shadow_gpu_net.json file_pins do not name the files idea 109's state records: "
                                f"{sorted(expected_pins ^ set(run['file_pins']))[:4]}")
        print(f"  idea 109's {ctx.mode} run read: {len(order)} mesh(es), {sum(v['groups'] for v in meshes.values())} groups, "
              f"{LP['directions_heldout']} held-out directions x {len(LP['shells'])} shells each")
        return {"meshes": meshes, "order": order}
    return Stage("source", guarded(fn), "the pins, then idea 109's recorded meshes, groups, held-out poses and labels, read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with "
                             "playground/150_shadow_caster_gpu_network/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/shadow_gpu_net.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        gpu_log = ctx.stage_dir / "gpu_self_check.log"
        proc = fc.run([TOOL, "--gpu-self-check"], log=gpu_log, ok_codes=(0, EXIT_NO_GL43))
        if proc.returncode == EXIT_NO_GL43:
            raise Incomplete("BLOCKED: the tool got no OpenGL 4.3 context; the compute passes cannot run")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log), "gpu_self_check_log": _rel(ctx, gpu_log)}
    return Stage("tool", guarded(fn), "idea 150's tool at its pin, then --self-check and --gpu-self-check (compute passes "
                                      "and the indirect draw against the CPU reference)")


def _planned_seconds(ctx: Context, work: Dict[str, Dict[str, float]]) -> Dict[str, float]:
    """The quick run's planned seconds per estimated stage: its sizes x the config's quick_planning rates (no measurement)."""
    rates = CFG["quick_planning"]
    models = len(_seeds(ctx)) + len(_ladder(ctx))
    return {"room": work["room"]["work"] * float(rates["frame_triangle_s"]),
            "labels": work["labels"]["work"] * float(rates["query_s"]),
            "train": float(models * int(ctx.p["max_steps"]) * float(rates["model_step_s"])),
            "masks": work["masks"]["network_rows"] * float(rates["row_s"]),
            "draw": work["draw"]["work"] * float(rates["frame_triangle_s"])}


def _print_rows(rows: Sequence[Dict[str, Any]]) -> None:
    for r in rows:
        seconds = "n/a" if r["seconds"] is None else f"{r['seconds']:.0f} s ({r['seconds'] / 60.0:.1f} min)"
        print(f"  {r['stage']:<7} network rows {r['network_rows']:.3g}, {r['device']}; {seconds} [{r['basis']}]")


def estimate_stage() -> Stage:
    """Rule 14. Quick run: the planned seconds of every stage, printed BEFORE anything runs (quick sizes x the config's
    planning rates). Full run: the seconds of a completed quick run's stages, scaled by the work of the full run. No
    completed quick run: the full run stops here with a message and prints no number. A network stage estimated over
    stage_seconds_max also ends a full run."""
    def fn(ctx: Context):
        work = _work(ctx)
        path = ctx.stage_dir / "estimate.json"
        if ctx.mode == "quick":
            planned = _planned_seconds(ctx, work)
            rows = N.planning_rows(work, planned, STAGE_DEVICES)
            print("  quick run, planned before it starts (planning rates; the quick run's recorded seconds replace them):")
            _print_rows(rows)
            total = sum(planned.values())
            print(f"  planned total {total:.0f} s ({total / 60.0:.1f} min); the quick run should stay under "
                  f"{CFG['quick_minutes_max']} min")
            path.write_text(json.dumps({"mode": "quick", "rows": rows, "work": work, "planned_total_s": total},
                                       indent=1, default=float), encoding="utf-8")
            return {"estimate": _rel(ctx, path), "estimate_work": work}
        quick_state = ctx.root.parent / "quick" / "state.json"
        if not quick_state.is_file():
            raise Incomplete(N.NO_QUICK_RUN)
        try:
            quick_work, quick_seconds = N.quick_basis(json.loads(quick_state.read_text(encoding="utf-8")).get("stages", {}))
        except ValueError as exc:
            raise Incomplete(f"{N.NO_QUICK_RUN} ({exc})")
        rows = N.estimate_rows(work, quick_work, quick_seconds, STAGE_DEVICES)
        _print_rows(rows)
        path.write_text(json.dumps({"mode": "full", "rows": rows, "work": work, "quick_seconds": quick_seconds,
                                    "stage_seconds_max": float(CFG["stage_seconds_max"])}, indent=1, default=float),
                        encoding="utf-8")
        problems = N.estimate_problems(rows, float(CFG["stage_seconds_max"]))
        if problems:
            raise Incomplete("BLOCKED at the estimate (rule 14): " + "; ".join(problems))
        return {"estimate": _rel(ctx, path), "estimate_work": work}
    return Stage("estimate", guarded(fn), "quick: the planned seconds before the run; full: the quick run's stage seconds "
                                          "scaled to the full sizes; no completed quick run stops a full run")


def room_stage() -> Stage:
    """The pre-check, before every long stage. Per mesh: the oracle (idea 109's held-out labels AND the light frustum:
    exactly the groups that own a shadow texel), the CPU light-frustum arm and the GPU light-frustum arm are timed with a
    few rounds, each with its whole frame cost. Per tier: room = 1 - pooled (oracle frame cost / CPU frustum frame cost).
    A full run with under room_min of room in any tier ends INCOMPLETE here: no keep list can beat the frustum by more
    than the oracle does. The GPU frustum arm must keep the CPU frustum's groups. The baseline guard of idea 109 (the
    frustum must cull on each shell) is read on the tool's own frustum mask; a quick run only prints the findings."""
    def fn(ctx: Context):
        n_dirs = int(LP["directions_heldout"])
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        record: Dict[str, Any] = {}
        guard_problems: List[str] = []
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rows_l, xyz, dirs = _heldout(ctx, mesh)
            n_poses, n_groups = len(rows_l), int(info["groups"])
            visible = _mask_of(fc.REPO / info["heldout_visible"], n_poses, n_groups)
            frustum_np = _frustum_np(info, xyz)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            oracle_path = folder / "oracle_keep.bin"
            (visible & frustum_np).astype(np.uint8).tofile(oracle_path)
            _, rows, prefix = _timed_draw(ctx, mesh, folder, [("full", "full"), ("full_b", "full_b"), ("frustum", "frustum"),
                                                             ("frustum_gpu", "frustum_gpu"),
                                                             ("oracle", f"mask:{oracle_path}")],
                                          int(ctx.p["room_repeats"]), int(DRAW["room_warmup"]))
            frustum_path = Path(f"{prefix}_keep_frustum.bin")
            frustum_tool = _mask_of(frustum_path, n_poses, n_groups)
            frustum_gpu_path = Path(f"{prefix}_keep_frustum_gpu.bin")
            frustum_gpu = _mask_of(frustum_gpu_path, n_poses, n_groups)
            agree = float(np.mean(frustum_tool == frustum_np))
            agree_gpu = float(np.mean(frustum_gpu == frustum_tool))
            if agree < float(CFG["frustum_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: the tool's light frustum agrees with idea 109's numpy frustum on only "
                                    f"{100.0 * agree:.3f} % of the entries")
            if agree_gpu < float(CFG["frustum_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: the GPU light frustum agrees with the CPU light frustum on only "
                                    f"{100.0 * agree_gpu:.3f} % of the entries")
            shells = np.asarray([float(r["shell"]) for r in rows_l])
            by_shell: Dict[str, float] = {}
            for sh in sorted(set(shells.tolist())):
                sel = shells == sh
                by_shell[f"{sh:g}"] = float(frustum_tool[sel].mean())
                guard_problems += [f"{mesh}, shell {sh:g}: {r}" for r in
                                   Q109.baseline_reasons(frustum_tool[sel], max_keep=Q109.shell_keep_limit(sh, GUARD_LOOSENED))]
            cost = {a: _costs(rows, a, n_poses) for a in N.ROOM_ARMS}
            sums[mesh] = {a: _dir_sums(cost[a]["frame"], dirs, n_dirs) for a in N.ROOM_ARMS}
            record[mesh] = {"tier": info["tier"], "oracle_keep": _rel(ctx, oracle_path), "frustum_keep": _rel(ctx, frustum_path),
                            "frustum_gpu_keep": _rel(ctx, frustum_gpu_path), "frustum_numpy_agreement": agree,
                            "frustum_gpu_agreement": agree_gpu, "frustum_kept_share": float(frustum_tool.mean()),
                            "frustum_kept_share_by_shell": by_shell, "oracle_kept_share": float((visible & frustum_np).mean()),
                            "visible_outside_frustum_share": N.hidden_share(frustum_tool, visible),
                            "mean_ns": {a: {k: float(np.mean(v)) for k, v in cost[a].items()} for a in N.ROOM_ARMS},
                            "oracle_over_frustum": float(sums[mesh]["oracle"].sum() / sums[mesh]["frustum"].sum()),
                            "frustum_gpu_over_frustum": float(sums[mesh]["frustum_gpu"].sum() / sums[mesh]["frustum"].sum())}
            print(f"  {mesh}: frustum keeps {100.0 * frustum_tool.mean():.1f} % of groups, the oracle "
                  f"{100.0 * record[mesh]['oracle_kept_share']:.1f} %; frame cost CPU frustum "
                  f"{_us(record[mesh]['mean_ns']['frustum']['frame'])} us, GPU frustum "
                  f"{_us(record[mesh]['mean_ns']['frustum_gpu']['frame'])} us, oracle "
                  f"{_us(record[mesh]['mean_ns']['oracle']['frame'])} us")
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
        rooms: Dict[str, float] = {}
        tiers: Dict[str, Any] = {}
        for tier, meshes in _tiers(ctx).items():
            pooled = P.pooled_median_ci({m: [sums[m]["oracle"]] for m in meshes}, {m: sums[m]["frustum"] for m in meshes},
                                        draws, BAR.CI_LEVEL)
            rooms[tier] = N.room_share(pooled["median"])
            tiers[tier] = {"meshes": meshes, "oracle_over_frustum": pooled, "room": rooms[tier]}
            ctx.metrics[f"room_{tier}"] = round(rooms[tier], 9)
            print(f"  {tier}: room {100.0 * rooms[tier]:.2f} % (oracle / frustum {_f(pooled['median'])}, CI "
                  f"{_f(pooled['ci_lower'])} to {_f(pooled['ci_upper'])})")
        problems = N.room_problems(rooms, float(CFG["room_min"]))
        out = {"tiers": tiers, "per_mesh": record, "room_min": float(CFG["room_min"]), "room_problems": problems,
               "baseline_guard_problems": guard_problems}
        path = ctx.stage_dir / "room.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if problems or guard_problems:
            text = "; ".join(problems + guard_problems)
            if ctx.mode == "full":
                raise Incomplete("BLOCKED at the room pre-check: " + text)
            print(f"  quick run, reported only (never a verdict): {text}")
        return {"room": _rel(ctx, path), "room_meshes": record}
    return Stage("room", guarded(fn), "PRE-CHECK: oracle vs light frustum in frame cost; under 2 % of room in a tier, or a "
                                      "frustum that does not cull, ends a full run INCOMPLETE before the long stages")


def poses_stage() -> Stage:
    def fn(ctx: Context):
        poses: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rows = Q109.split_light_poses(info["rig_centre"], float(info["radius"]), LP["shells"],
                                          int(ctx.p["directions_train"]), int(LP["train_seed"]), "train")
            path = folder / "train_lights.csv"
            _write_csv(path, rows, LIGHT_COLUMNS)
            poses[mesh] = {"lights": _rel(ctx, path), "count": len(rows)}
        print(f"  {len(poses)} mesh(es): {next(iter(poses.values()))['count']} training light poses each, one pool per mesh")
        return {"train_poses": poses}
    return Stage("poses", guarded(fn), "per mesh: one pool of training light poses (idea 109's split_light_poses), as CSV")


def labels_stage() -> Stage:
    """The tool's --mode labels (idea 109's definition: a depth prepass, then one samples-passed query per group). First on
    the held-out poses, where the result must agree with idea 109's recorded labels (the proof that this tool labels as
    idea 109's did); then on the training pool. Each file is checked for its size: poses x groups bytes."""
    def fn(ctx: Context):
        labels: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            n_groups = int(info["groups"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)

            def run_labels(lights: Path, name: str, count: int) -> Path:
                prefix = folder / name
                fc.run([TOOL, "--mode", "labels", *_pass_args(info, lights), "--out", prefix], log=folder / f"{name}.log")
                visible = Path(f"{prefix}_visible.bin")
                if not visible.is_file() or visible.stat().st_size != count * n_groups:
                    raise fc.StepFailed(f"{mesh}: {visible.name} is missing or is not {count} poses x {n_groups} groups")
                return visible

            held_n = int(info["heldout_poses"])
            mine = run_labels(fc.REPO / info["heldout_lights"], "heldout_check", held_n)
            recorded = _mask_of(fc.REPO / info["heldout_visible"], held_n, n_groups)
            agree = float(np.mean(_mask_of(mine, held_n, n_groups) == recorded))
            if agree < float(CFG["label_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: this tool's held-out labels agree with idea 109's on only "
                                    f"{100.0 * agree:.3f} % of the entries; the label definition or the mesh differs")
            rec = ctx.out["train_poses"][mesh]
            path = run_labels(ctx.root / rec["lights"], "train", int(rec["count"]))
            labels[mesh] = {"heldout_agreement_with_109": agree, "train": _rel(ctx, path)}
            print(f"  {mesh}: held-out labels agree with idea 109's on {100.0 * agree:.3f} % of the entries; "
                  f"{rec['count']} training poses labelled")
        return {"labels": labels}
    return Stage("labels", guarded(fn), "per mesh: the tool's labels on the held-out poses (checked against idea 109's) and "
                                        "on the training pool")


def train_stage() -> Stage:
    """Per mesh: the networks of every seed, trained at once on the GPU (gpu_train.train_stacked_mlps through
    train_net.train_keep_nets) on the measured labels of the training pool; then the ladder sizes on the first seed. Each
    network's weight file is what the tool uploads to the GPU. Device, GPU name, seconds and network rows are recorded."""
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        hidden = [int(h) for h in NET["hidden"]]
        device = network_device("train")  # CUDA only, no CPU fallback (owner rule 2026-11-18)
        nets: Dict[str, Any] = {}
        rows_total = 0
        for mesh in ctx.out["order"]:
            info = ctx.out["meshes"][mesh]
            rec = ctx.out["train_poses"][mesh]
            n_groups, count = int(info["groups"]), int(rec["count"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            feats = _features(info, _xyz(_read_rows(ctx.root / rec["lights"])))
            visible = _mask_of(ctx.root / ctx.out["labels"][mesh]["train"], count, n_groups)
            common = dict(learning_rate=float(NET["learning_rate"]), max_steps=int(ctx.p["max_steps"]),
                          patience=int(NET["patience"]), held_fraction=float(NET["held_fraction"]), device=device)

            def save(model: Dict[str, Any], name: str) -> Dict[str, Any]:
                path = folder / f"{name}.bin"
                N.write_weights(path, model["layers"])
                held = folder / f"{name}_held_rows.bin"
                np.asarray(model["held_rows"], np.int64).tofile(held)
                return {"weights": _rel(ctx, path), "sha256": fc.sha256_file(path), "held_rows": _rel(ctx, held),
                        "parameters": N.parameter_count(model["layers"]), "val_loss": model["val_loss"],
                        "best_step": model["best_step"], "steps_run": model["steps_run"],
                        "fit_rows": int(len(model["fit_rows"])), "held_count": int(len(model["held_rows"]))}

            result = TR.train_keep_nets(feats, visible, seeds, hidden, **common)
            problems = N.training_problems(result["models"], int(CFG["min_steps"]))
            if problems:
                raise fc.StepFailed(f"{mesh}: " + "; ".join(problems))
            entry: Dict[str, Any] = {"hidden": hidden, "device": result["device"], "device_name": result["device_name"],
                                     "cpu_fallback": result["cpu_fallback"], "seconds": result["seconds"],
                                     "network_rows": result["network_rows"],
                                     "seeds": {str(m["seed"]): save(m, f"net_seed{m['seed']}") for m in result["models"]},
                                     "ladder": {}}
            rows_total += int(result["network_rows"])
            for size in _ladder(ctx):
                extra = TR.train_keep_nets(feats, visible, seeds[:1], size, **common)
                problems = N.training_problems(extra["models"], int(CFG["min_steps"]))
                if problems:
                    raise fc.StepFailed(f"{mesh} ladder {_size_name(size)}: " + "; ".join(problems))
                entry["ladder"][_size_name(size)] = {**save(extra["models"][0], f"ladder_{_size_name(size)}"), "hidden": size,
                                                     "seconds": extra["seconds"], "network_rows": extra["network_rows"]}
                rows_total += int(extra["network_rows"])
            nets[mesh] = entry
            first = entry["seeds"][str(seeds[0])]
            print(f"  {mesh}: {len(seeds)} network(s) 5-{'-'.join(map(str, hidden))}-{n_groups} ({first['parameters']} "
                  f"parameters) trained on {result['device']} ({result['device_name']}) in {result['seconds']:.1f} s, "
                  f"{result['network_rows']:.3g} network rows; {len(entry['ladder'])} ladder size(s)")
        return {"networks": nets, "train_network_rows": rows_total}
    return Stage("train", guarded(fn), "per mesh: one keep network per seed, trained at once on the GPU; the ladder sizes "
                                       "on the first seed (reported)")


def masks_stage() -> Stage:
    """Per mesh and seed: keep_prob of the calibration poses (the held tenth of the training pool) and of the held-out
    poses, evaluated on the GPU in batches; a sample of poses is checked against the CPU path (numpy). tau = the largest
    threshold that drops at most hole_budget of the visible groups on the calibration poses. The expected keep list on the
    held-out poses = (keep_prob >= tau) AND the tool's light-frustum mask. A network that decides nothing ends a full run
    INCOMPLETE. The ladder sizes get the same figures (reported). The constant keep list is written here too."""
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        budget = float(NET["hole_budget"])
        device = network_device("masks")  # CUDA only, no CPU fallback (owner rule 2026-11-18)
        masks: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        blocked: List[str] = []
        rows_total = 0
        for mesh in ctx.out["order"]:
            info, nets = ctx.out["meshes"][mesh], ctx.out["networks"][mesh]
            rec = ctx.out["train_poses"][mesh]
            n_groups, held_n, count = int(info["groups"]), int(info["heldout_poses"]), int(rec["count"])
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            train_xyz = _xyz(_read_rows(ctx.root / rec["lights"]))
            visible_train = _mask_of(ctx.root / ctx.out["labels"][mesh]["train"], count, n_groups)
            _, held_xyz, _ = _heldout(ctx, mesh)
            visible_held = _mask_of(fc.REPO / info["heldout_visible"], held_n, n_groups)
            frustum = _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_keep"], held_n, n_groups)
            feats_held = _features(info, held_xyz)

            def evaluate(net: Dict[str, Any], name: str) -> Dict[str, Any]:
                layers = N.read_weights(ctx.root / net["weights"])
                cal_rows = np.fromfile(ctx.root / net["held_rows"], np.int64)
                cal = TR.infer_keep_prob(layers, _features(info, train_xyz[cal_rows]), device, int(NET["infer_batch"]))
                held = TR.infer_keep_prob(layers, feats_held, device, int(NET["infer_batch"]))
                sample = np.linspace(0, held_n - 1, min(held_n, int(CFG["cpu_check_poses"]))).astype(np.int64)
                cpu_gap = N.prob_difference(held["prob"][sample], N.forward_numpy(layers, feats_held[sample]))
                if cpu_gap > float(CFG["prob_tolerance"]):
                    raise fc.StepFailed(f"{mesh} {name}: the batched GPU inference differs from the CPU path by {cpu_gap:.3g} "
                                        f"on {sample.size} poses (limit {CFG['prob_tolerance']})")
                tau = N.choose_tau(cal["prob"], visible_train[cal_rows], _frustum_np(info, train_xyz[cal_rows]), budget)
                expected = N.net_keep(held["prob"], tau, frustum)
                prob_path, keep_path = folder / f"expected_prob_{name}.bin", folder / f"expected_keep_{name}.bin"
                held["prob"].astype(np.float32).tofile(prob_path)
                expected.astype(np.uint8).tofile(keep_path)
                return {"tau": tau, "expected_prob": _rel(ctx, prob_path), "expected_keep": _rel(ctx, keep_path),
                        "cpu_check_poses": int(sample.size), "cpu_check_max_difference": cpu_gap,
                        "infer_device": held["device"], "infer_device_name": held["device_name"],
                        "infer_seconds": cal["seconds"] + held["seconds"],
                        "network_rows": int(cal["network_rows"] + held["network_rows"]),
                        "kept_share_heldout": float(expected.mean()), "frustum_kept_share_heldout": float(frustum.mean()),
                        "oracle_kept_share_heldout": float((visible_held & frustum).mean()),
                        "hole_share_heldout": N.hidden_share(expected, visible_held),
                        "hole_groups_per_pose": float(np.count_nonzero(visible_held & ~expected) / held_n),
                        "reasons": N.net_reasons(expected, frustum)}

            masks[mesh] = {"seeds": {}, "ladder": {}}
            for s in seeds:
                net = nets["seeds"][str(s)]
                entry = evaluate(net, f"seed{s}")
                blocked += [f"{mesh} seed {s}: {r}" for r in entry["reasons"]]
                rows_total += entry["network_rows"]
                masks[mesh]["seeds"][str(s)] = entry
                provenance.append({"unit": f"{mesh}/seed{s}", "kind": "keep network evaluated on the GPU (compute shader)",
                                   "predictions": entry["expected_keep"], "model": net["weights"],
                                   "model_sha256": net["sha256"]})
                print(f"  {mesh} seed {s}: tau {entry['tau']:.4f}, kept {100.0 * entry['kept_share_heldout']:.1f} % of groups "
                      f"(frustum {100.0 * entry['frustum_kept_share_heldout']:.1f} %, oracle "
                      f"{100.0 * entry['oracle_kept_share_heldout']:.1f} %), holes {100.0 * entry['hole_share_heldout']:.3f} % "
                      f"(reported); CPU check on {entry['cpu_check_poses']} poses: {entry['cpu_check_max_difference']:.2g}")
            for name, net in nets["ladder"].items():
                entry = evaluate(net, f"ladder_{name}")
                rows_total += entry["network_rows"]
                masks[mesh]["ladder"][name] = {**entry, "parameters": net["parameters"], "hidden": net["hidden"]}
            const = N.constant_probs(visible_train)
            const_path = folder / "const_probs.bin"
            const.astype(np.float32).tofile(const_path)
            const_keep = N.net_keep(np.repeat(const[None, :], held_n, axis=0), 0.5, frustum)
            masks[mesh]["const"] = {"probs": _rel(ctx, const_path), "kept_share_heldout": float(const_keep.mean()),
                                    "hole_share_heldout": N.hidden_share(const_keep, visible_held)}
        if blocked:
            if ctx.mode == "full":
                raise Incomplete("BLOCKED: a network decides nothing: " + "; ".join(blocked[:6]))
            print("  quick run, reported only (never a verdict): " + "; ".join(blocked[:6]))
        return {"masks": masks, "prediction_provenance": provenance, "masks_network_rows": rows_total}
    return Stage("masks", guarded(fn), "per mesh and seed: keep_prob on the GPU (a sample checked on the CPU), tau, the "
                                       "expected held-out keep list (network AND frustum), holes; the constant keep list")


def draw_stage() -> Stage:
    """Per mesh: the timed draw of every arm on the held-out light poses. Afterwards the record of what the GPU decided is
    checked: its keep_prob equals the reference within prob_tolerance (else INCOMPLETE); each network arm drew EXACTLY
    (its own keep_prob >= tau) AND (the GPU frustum arm's groups), never a group outside the light frustum; and that list
    differs from the expected one (reference keep_prob, CPU frustum) on at most keep_mismatch_max of the entries beyond
    threshold ties. The holes of what was really drawn are recorded."""
    def fn(ctx: Context):
        drawn: Dict[str, Any] = {}
        blocked: List[str] = []
        for mesh in ctx.out["order"]:
            info, mk = ctx.out["meshes"][mesh], ctx.out["masks"][mesh]
            nets = ctx.out["networks"][mesh]["seeds"]
            n_poses, n_groups = int(info["heldout_poses"]), int(info["groups"])
            seeds = _seeds(ctx)
            arms: List[Tuple[str, str]] = [("full", "full"), ("full_b", "full_b"), ("frustum", "frustum"),
                                           ("frustum_gpu", "frustum_gpu"),
                                           ("oracle", f"mask:{ctx.root / ctx.out['room_meshes'][mesh]['oracle_keep']}")]
            arms += [(N.net_arm(s), f"net:{N.text9(mk['seeds'][str(s)]['tau'])}:{ctx.root / nets[str(s)]['weights']}")
                     for s in seeds]
            arms.append((N.CONST_ARM, f"probs:0.5:{ctx.root / mk['const']['probs']}"))
            if [a for a, _ in arms] != N.arm_names(seeds):
                raise fc.StepFailed("the draw arms are not gpu_net_core.arm_names")
            folder = ctx.stage_dir / mesh
            header, rows, prefix = _timed_draw(ctx, mesh, folder, arms, int(ctx.p["repeats"]), int(DRAW["warmup"]))
            frustum = _mask_of(Path(f"{prefix}_keep_frustum.bin"), n_poses, n_groups)
            if not np.array_equal(frustum, _mask_of(ctx.root / ctx.out["room_meshes"][mesh]["frustum_keep"], n_poses, n_groups)):
                raise fc.StepFailed(f"{mesh}: the frustum arm drew other groups than in the room stage")
            frustum_gpu = _mask_of(Path(f"{prefix}_keep_frustum_gpu.bin"), n_poses, n_groups)
            if float(np.mean(frustum_gpu == frustum)) < float(CFG["frustum_agreement_min"]):
                raise fc.StepFailed(f"{mesh}: the GPU light frustum does not keep the CPU light frustum's groups")
            visible = _mask_of(fc.REPO / info["heldout_visible"], n_poses, n_groups)
            per_seed: Dict[str, Any] = {}
            for s in seeds:
                arm, m = N.net_arm(s), mk["seeds"][str(s)]
                kept = _mask_of(Path(f"{prefix}_keep_{arm}.bin"), n_poses, n_groups)
                gpu_prob = _probs_of(Path(f"{prefix}_prob_{arm}.bin"), n_poses, n_groups)
                reference = _probs_of(ctx.root / m["expected_prob"], n_poses, n_groups)
                expected = _mask_of(ctx.root / m["expected_keep"], n_poses, n_groups)
                gap = N.prob_difference(gpu_prob, reference)
                if gap > float(CFG["prob_tolerance"]):
                    blocked.append(f"{mesh}: arm {arm}: the GPU's keep_prob differs from the reference by {gap:.3g} "
                                   f"(limit {CFG['prob_tolerance']})")
                own = N.net_keep(gpu_prob, float(N.f32_of_text(m["tau"])), frustum_gpu)
                if not np.array_equal(kept, own):
                    raise fc.StepFailed(f"{mesh}: arm {arm} drew {int(np.count_nonzero(kept != own))} group entries that are "
                                        "not (its keep_prob >= tau AND the GPU frustum)")
                if (kept & ~frustum_gpu).any():
                    raise fc.StepFailed(f"{mesh}: arm {arm} drew a group outside the light frustum")
                clear, tied = N.keep_mismatch(kept, expected, reference, m["tau"], float(CFG["prob_tolerance"]))
                if clear > float(CFG["keep_mismatch_max"]) * kept.size:
                    raise fc.StepFailed(f"{mesh}: arm {arm} differs from the expected keep list on {clear} of {kept.size} "
                                        "entries beyond threshold ties")
                per_seed[str(s)] = {"keep": _rel(ctx, Path(f"{prefix}_keep_{arm}.bin")), "prob_max_difference": gap,
                                    "mismatch_clear": clear, "mismatch_tied": tied, "kept_share": float(kept.mean()),
                                    "hole_share": N.hidden_share(kept, visible),
                                    "hole_groups_per_pose": float(np.count_nonzero(visible & ~kept) / n_poses)}
            const_kept = _mask_of(Path(f"{prefix}_keep_{N.CONST_ARM}.bin"), n_poses, n_groups)
            if (const_kept & ~frustum_gpu).any():
                raise fc.StepFailed(f"{mesh}: the constant arm drew a group outside the light frustum")
            drawn[mesh] = {"shadow": _rel(ctx, Path(f"{prefix}_shadow.csv")),
                           "decisions": _rel(ctx, Path(f"{prefix}_decisions.csv")), "header": dict(header),
                           "seeds": per_seed, "const_kept_share": float(const_kept.mean()),
                           "const_hole_share": N.hidden_share(const_kept, visible),
                           "frustum_gpu_kept_share": float(frustum_gpu.mean())}
            print(f"  {mesh}: {len(arms)} arms timed on {n_poses} light poses (GL {header['gl']}, indirect count "
                  f"{header['indirect_count']}); every network arm drew exactly keep_prob >= tau AND frustum, largest "
                  f"keep_prob difference {max(v['prob_max_difference'] for v in per_seed.values()):.2g}")
        if blocked:
            raise Incomplete("BLOCKED: " + "; ".join(blocked[:6]))
        return {"drawn": drawn}
    return Stage("draw", guarded(fn), "per mesh: the tool's timed draw on the held-out light poses; header, arms, the GPU's "
                                      "keep_prob and the drawn groups checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = _seeds(ctx)
        order = list(ctx.out["order"])
        n_dirs = int(LP["directions_heldout"])
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        nets = [N.net_arm(s) for s in seeds]
        arms = N.arm_names(seeds)
        problems: List[str] = []
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        gpu_sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info, mk, dr = ctx.out["meshes"][mesh], ctx.out["masks"][mesh], ctx.out["drawn"][mesh]
            _, _, dirs = _heldout(ctx, mesh)
            n_poses = int(info["heldout_poses"])
            _, rows = N.read_shadow_csv(ctx.root / dr["shadow"])
            decisions = N.read_decisions(ctx.root / dr["decisions"])
            cost = {a: _costs(rows, a, n_poses) for a in arms}
            sums[mesh] = {a: _dir_sums(cost[a]["frame"], dirs, n_dirs) for a in arms}
            gpu_sums[mesh] = {a: _dir_sums(cost[a]["gpu"], dirs, n_dirs) for a in arms}
            first = mk["seeds"][str(seeds[0])]
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"], "groups": info["groups"],
                "mean_ns": {a: {k: float(np.mean(v)) for k, v in cost[a].items()} for a in arms},
                "decision_ns": {a: N.percentiles(decisions[a]) for a in arms if a in decisions},
                "draw_calls_mean": {a: float(np.mean(N.arm_series(rows, a, n_poses, "draws"))) for a in arms},
                "worst_seed_ratio": max(float(sums[mesh][a].sum() / sums[mesh]["frustum"].sum()) for a in nets),
                "worst_seed_ratio_gpu": max(float(sums[mesh][a].sum() / sums[mesh]["frustum_gpu"].sum()) for a in nets),
                "frustum_kept_share": first["frustum_kept_share_heldout"],
                "oracle_kept_share": first["oracle_kept_share_heldout"],
                "net_kept_share": {str(s): dr["seeds"][str(s)]["kept_share"] for s in seeds},
                "hole_share": {str(s): dr["seeds"][str(s)]["hole_share"] for s in seeds},
                "hole_groups_per_pose": {str(s): dr["seeds"][str(s)]["hole_groups_per_pose"] for s in seeds},
                "tau": {str(s): mk["seeds"][str(s)]["tau"] for s in seeds},
                "parameters": ctx.out["networks"][mesh]["seeds"][str(seeds[0])]["parameters"],
                "ladder": {name: {"parameters": v["parameters"], "kept_share": v["kept_share_heldout"],
                                  "hole_share": v["hole_share_heldout"]} for name, v in mk["ladder"].items()},
                "const_kept_share": dr["const_kept_share"], "const_hole_share": dr["const_hole_share"]}
        draws = K.split_bootstrap_draws(n_dirs, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL

        def pooled(source: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [source[m][a] for a in num_arms] for m in meshes},
                                      {m: source[m][den_arm] for m in meshes}, draws, level)

        units: Dict[str, Any] = {}
        for unit, meshes in _tiers(ctx).items():
            control = P.pooled_control({m: sums[m]["full_b"] for m in meshes}, {m: sums[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(sums, nets, "frustum", meshes)
            gate_gpu = pooled(sums, nets, "frustum_gpu", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate, "gate_gpu": gate_gpu,
                           "reported": {"oracle_vs_frustum": pooled(sums, ["oracle"], "frustum", meshes),
                                        "const_vs_frustum": pooled(sums, [N.CONST_ARM], "frustum", meshes),
                                        "frustum_gpu_vs_frustum": pooled(sums, ["frustum_gpu"], "frustum", meshes),
                                        "net_vs_full": pooled(sums, nets, "full", meshes),
                                        "frustum_vs_full": pooled(sums, ["frustum"], "full", meshes),
                                        "net_vs_frustum_gpu_time_only": pooled(gpu_sums, nets, "frustum", meshes)}}
            ctx.metrics[f"median_ratio_vs_frustum_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_frustum_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"median_ratio_vs_frustum_gpu_{unit}"] = round(float(gate_gpu["median"]), 9)
            ctx.metrics[f"ci_upper_vs_frustum_gpu_{unit}"] = round(float(gate_gpu["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, network / CPU frustum frame cost {_f(gate['median'])} "
                  f"({N.pct_faster(gate['median'])}, CI upper {_f(gate['ci_upper'])}), network / GPU frustum "
                  f"{_f(gate_gpu['median'])} ({N.pct_faster(gate_gpu['median'])}, CI upper {_f(gate_gpu['ci_upper'])}), "
                  f"pooled A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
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
    return Stage("score", guarded(fn), "per tier: the pooled A/A control, the pooled worst-seed network / frustum frame-cost "
                                       "ratios (CPU and GPU frustum) and their joint CI; time per decision; reported figures")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        room = json.loads((ctx.root / ctx.out["room"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        seeds = [str(s) for s in _seeds(ctx)]
        first_arm = N.net_arm(seeds[0])
        rows = []
        for unit, u in units.items():
            values = [u["gate"]["median"], u["gate"]["ci_upper"], u["gate_gpu"]["median"], u["gate_gpu"]["ci_upper"]]
            if not all(np.isfinite(v) for v in values):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_frustum": values[0], "ci_upper_vs_frustum": values[1],
                         "median_ratio_vs_frustum_gpu": values[2], "ci_upper_vs_frustum_gpu": values[3]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        hidden = "-".join(str(h) for h in NET["hidden"])
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "",
                 f"Seeds of this run (each sets a network's initial weights and its calibration split): {', '.join(seeds)}. "
                 f"Training light poses per mesh: {ctx.p['directions_train']} directions x {len(LP['shells'])} shells, one "
                 f"pool. Network: 5 light features - {hidden} - one keep probability per group, evaluated by a compute "
                 f"shader in the frame; hole budget {100.0 * float(NET['hole_budget']):.1f} % on the calibration poses.", "",
                 f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail}).", "",
                 "| tier | meshes | network / CPU frustum (pooled, worst seed) | in plain words | CI upper | network / GPU "
                 "frustum | in plain words | CI upper | A/A | A/A half-width | gate |",
                 "|---|---:|---:|---|---:|---:|---|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, gg, c = u["gate"], u["gate_gpu"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | network {N.pct_faster(g['median'])} | "
                         f"{_f(g['ci_upper'])} | {_f(gg['median'])} | network {N.pct_faster(gg['median'])} | "
                         f"{_f(gg['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the shared light direction ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Order seed {DRAW['order_seed']}, "
                  f"{DRAW['draws']} frames per timed slot. Frame cost = GPU time of the frame (a GPU arm: its compute passes "
                  "and its pass) + CPU decision + CPU hand-off, per frame. The inference is inside it.",
                  "", "## Room pre-check (timed before the long stages, reported)", "",
                  "| tier | room: oracle cheaper than the CPU frustum by | oracle / frustum |", "|---|---:|---:|"]
        for tier, t in room["tiers"].items():
            lines.append(f"| {tier} | {100.0 * t['room']:.2f} % | {_f(t['oracle_over_frustum']['median'])} |")
        lines += ["", "## Per tier, reported with the gate (never gated)", "",
                  "| tier | oracle vs CPU frustum | constant keep list vs CPU frustum | GPU frustum vs CPU frustum | network vs "
                  "CPU frustum, GPU time only | network vs whole mesh | CPU frustum vs whole mesh |",
                  "|---|---|---|---|---|---|---|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {N.pct_faster(r['oracle_vs_frustum']['median'])} | "
                         f"{N.pct_faster(r['const_vs_frustum']['median'])} | "
                         f"{N.pct_faster(r['frustum_gpu_vs_frustum']['median'])} | "
                         f"{N.pct_faster(r['net_vs_frustum_gpu_time_only']['median'])} | "
                         f"{N.pct_faster(r['net_vs_full']['median'])} | {N.pct_faster(r['frustum_vs_full']['median'])} |")
        lines += ["", "## Per mesh: the frame cost split, microseconds per frame (mean over the held-out poses)", "",
                  f"| mesh | groups | CPU frustum: GPU + decision + hand-off = frame | GPU frustum: GPU + hand-off = frame | "
                  f"network (seed {seeds[0]}): GPU + hand-off = frame | oracle frame | worst-seed ratio vs CPU / GPU frustum |",
                  "|---|---:|---|---|---|---:|---|"]
        for m, s in per_mesh.items():
            fr, fg, nt = s["mean_ns"]["frustum"], s["mean_ns"]["frustum_gpu"], s["mean_ns"][first_arm]
            lines.append(f"| {m} | {s['groups']} | {_us(fr['gpu'])} + {_us(fr['pick'])} + {_us(fr['submit'])} = {_us(fr['frame'])} "
                         f"| {_us(fg['gpu'])} + {_us(fg['submit'])} = {_us(fg['frame'])} | "
                         f"{_us(nt['gpu'])} + {_us(nt['submit'])} = {_us(nt['frame'])} | "
                         f"{_us(s['mean_ns']['oracle']['frame'])} | {_f(s['worst_seed_ratio'])} / "
                         f"{_f(s['worst_seed_ratio_gpu'])} |")
        lines += ["", "## Per mesh: time per decision, microseconds (p50 / p95 / p99 over light poses and timed rounds)", "",
                  "A CPU arm's decision is its planes, box tests and range merging. A GPU arm's decision is the GPU time "
                  "of its compute passes (network layers and cull pass) plus the CPU time of issuing them.", "",
                  f"| mesh | CPU frustum | GPU frustum | network (seed {seeds[0]}) |", "|---|---|---|---|"]
        for m, s in per_mesh.items():
            cells = []
            for arm in ("frustum", "frustum_gpu", first_arm):
                d = s["decision_ns"].get(arm)
                cells.append(f"{_us(d['p50'])} / {_us(d['p95'])} / {_us(d['p99'])}" if d else "n/a")
            lines.append(f"| {m} | " + " | ".join(cells) + " |")
        lines += ["", "## Per mesh: what the network keeps (reported, never gated; per seed, of what was drawn)", "",
                  "| mesh | frustum keeps | oracle keeps | network keeps | holes: share of visible groups dropped | holes: "
                  "groups per pose | constant list keeps (holes) | parameters |", "|---|---:|---:|---|---|---|---|---:|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {100.0 * s['frustum_kept_share']:.1f} % | {100.0 * s['oracle_kept_share']:.1f} % | "
                         + ", ".join(f"{100.0 * s['net_kept_share'][x]:.1f} %" for x in seeds) + " | "
                         + ", ".join(f"{100.0 * s['hole_share'][x]:.3f} %" for x in seeds) + " | "
                         + ", ".join(f"{s['hole_groups_per_pose'][x]:.2f}" for x in seeds) + " | "
                         + f"{100.0 * s['const_kept_share']:.1f} % ({100.0 * s['const_hole_share']:.3f} %) | "
                         + f"{s['parameters']} |")
        lines += ["", f"## Network size ladder (first seed, expected keep list on the held-out poses; reported). Gated size: "
                  f"{hidden}", "", "| mesh | size | parameters | keeps | holes |", "|---|---|---:|---:|---:|"]
        for m, s in per_mesh.items():
            for name, v in s["ladder"].items():
                lines.append(f"| {m} | {name.replace('x', '-')} | {v['parameters']} | {100.0 * v['kept_share']:.1f} % | "
                             f"{100.0 * v['hole_share']:.3f} % |")
        lines += ["", "## What this does not say", "",
                  "- The light poses are synthetic (idea 109's split_light_poses) on two distance shells; the network is "
                  "trained on those shells only.",
                  "- Holes are reported, not gated (owner): a hole is a light-visible group the network drops, so a shadow "
                  "would be missing there. Read the holes columns beside any PASS.",
                  "- The CPU frustum baseline is a flat loop over group boxes; an engine with a box hierarchy would make "
                  "it cheaper. The GPU frustum baseline is the second gate for that reason.",
                  "- Each timed slot repeats one light pose 64 times; the GPU work does not depend on the pose, but caches "
                  "are hot.",
                  "- The pass is timed alone: one light, the same buffers bound, no other GL state between passes. The "
                  "network's buffers are bound before the slot, as an engine with one network would keep them bound.",
                  "- GPU time and CPU hand-off time overlap in wall time; their sum is the same formula for every arm.",
                  f"- Quick runs time one real tier mesh ({CFG['quick_mesh']}), one seed, {DRAW['quick_repeats']} timed "
                  "rounds, and are never a verdict.", ""]
        unearned: List[str] = []
        for unit, u in units.items():
            const = u["reported"]["const_vs_frustum"]["median"]
            if np.isfinite(const) and const <= u["gate"]["median"]:
                unearned.append(f"{unit}: the constant keep list ({const:.4f}) is at least as fast as the network "
                                f"({u['gate']['median']:.4f})")
        lines += ["## Unearned check", ""]
        lines += [f"- {u}" for u in unearned] if unearned else ["- none: the constant keep list is slower than the network "
                                                               "in every tier"]
        lines.append("")
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:10]))
        note = DECLARED if not unearned else DECLARED + ". UNEARNED PASS, recorded with the verdict kept: " + "; ".join(unearned)
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _pinned_files() -> List[str]:
    out = [*CFG["pins"], CFG["tool"]]
    for run in CFG["source_runs"].values():
        out += [f"{run['root']}/state.json", *run["file_pins"]]
    return out


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, pinned_sha256={rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "")
                                           for rel in _pinned_files()}),
    # Full: idea 96's 9 merged meshes, three seeds (three networks per mesh), 20 timed rounds of 64 frames per slot.
    full=dict(mesh_names=Z.group_names(), expected_units=N.UNITS_EXPECTED, seeds=list(CFG["seeds"]),
              repeats=int(DRAW["repeats"]), room_repeats=int(DRAW["room_repeats"]),
              directions_train=int(LP["directions_train"]), max_steps=int(NET["max_steps"]), ladder=list(NET["ladder"])),
    # Quick: ONE real tier mesh (quick_mesh, idea 109's T100k_1, about 92,000 triangles), one seed, fewer poses, rounds
    # and steps, the same draws per timed query. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=[CFG["quick_mesh"]], expected_units=1, seeds=list(CFG["quick_seeds"]),
               repeats=int(DRAW["quick_repeats"]), room_repeats=int(DRAW["quick_room_repeats"]),
               directions_train=int(LP["quick_directions_train"]), max_steps=int(NET["quick_max_steps"]),
               ladder=list(NET["quick_ladder"])),
)

STAGES = [source_stage(), tool_stage(), estimate_stage(), room_stage(), poses_stage(), labels_stage(), train_stage(),
          masks_stage(), draw_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

def main() -> None:
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()


if __name__ == "__main__":
    main()
