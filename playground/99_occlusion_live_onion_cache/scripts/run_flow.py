"""
Idea 99 - the occlusion mesh with live inference and an onion cache: idea 96's kept mesh drawn live, for the camera's own
ball, with the network's answer kept in an onion cache (a miss computes it, a hit reuses it), on 8 smooth camera paths per
mesh. The CPU work of every frame (the cache lookup, and on a miss the features, inference, index build and upload) is
added to the GPU draw time, against the full mesh's GPU draw time. Per size tier, on idea 96's 9 merged meshes.
Plan: .ignore/implementation/plan_occlusion_live_onion_cache.md (sections 2 to 4). The gate was declared by the owner in round 50.

How the reuse works. Idea 96's flow is loaded by path under a private name (it loads idea 95's, which loads ideas 79, 85,
89, 92 and 93); nothing of theirs is rebound or edited. Used from them: idea 96's inputs (merged meshes, rig centres, far
shell distances, mesh arguments, far cap views) and draw CSVs (reported only), idea 95's prepare entries (unit radius, the
cap's lowest y, idea 79's covering radius) and train record (each seed's threshold tau and ONNX model), idea 93's pooled_core
(P), idea 56's bootstrap draws (K), idea 73's CI constants (BAR), idea 87's gpu_core (G: tool header and renderer checks,
the CSV split, the arm names) and idea 95's configs/size_tiers.json (the geometry, image size and order seed of the recipe).

    source      the pins (idea 96's code, state.json and draw CSVs, idea 95's state.json and ONNX models) and their recorded
                outputs, read, not re-run; each ONNX model's sha256 must be one idea 95's train stage recorded
    tool        idea 99's tool at its pin, then --self-check
    paths       per mesh, the camera paths (live_core.split_camera_paths), written to camera_paths.csv
    live        per mesh, the tool with --path: the live arms with their cache, and the full arms; header and frame rows checked
    score       per tier: the pooled A/A control of the composite and the pooled worst-seed median with its joint CI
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

import live_core as Q  # noqa: E402  (this idea's gate, camera paths and composite sums)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "live_cache.json").read_text(encoding="utf-8"))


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

GATE = Q.GATE
DECLARED = Q.DECLARED
GATE_SPEC = Q.GATE_SPEC

TOOL = fc.REPO / CFG["tool"]
guarded = F95.guarded

PATH_COLUMNS: Tuple[str, ...] = ("frame", "path", "x", "y", "z")
FRAME_COLUMNS: Tuple[str, ...] = ("frame", "path", "arm", "hit", "kept_triangles", "cpu_ns", "gpu_ns_median", "gpu_ns_min")
# The live settings the tool must echo in its header, as configs/live_cache.json names them.
CACHE_SETTINGS: Tuple[str, ...] = ("live_radius_scale", "shell_ratio", "cache_directions", "reuse_angle_scale", "cache_slots")


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _num(v: Any) -> str:
    return f"{float(v):.17g}"


def source_root(ctx: Context) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root"]


def idea95_root(ctx: Context) -> Path:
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


def read_frames(path: Path) -> Tuple[Dict[str, str], List[Dict[str, Any]]]:
    """PREFIX_frames.csv: (header, rows). '# key=value' lines are the header (idea 87's split_header); the columns must be
    FRAME_COLUMNS. Each row is typed: frame, path, hit, kept_triangles as int; cpu_ns, gpu_ns_median, gpu_ns_min as float."""
    with open(path, newline="", encoding="utf-8") as f:
        header, body = G.split_header(f.read().splitlines())
    reader = csv.DictReader(body)
    if tuple(reader.fieldnames or ()) != FRAME_COLUMNS:
        raise fc.StepFailed(f"{path}: columns {list(reader.fieldnames or [])} are not {list(FRAME_COLUMNS)}")
    rows: List[Dict[str, Any]] = []
    for r in reader:
        where = f"{path} frame {r.get('frame')!r} path {r.get('path')!r} arm {r.get('arm')!r}"
        try:
            rows.append({"frame": int(r["frame"]), "path": int(r["path"]), "arm": r["arm"], "hit": int(r["hit"]),
                         "kept_triangles": int(r["kept_triangles"]), "cpu_ns": float(r["cpu_ns"]),
                         "gpu_ns_median": float(r["gpu_ns_median"]), "gpu_ns_min": float(r["gpu_ns_min"])})
        except (TypeError, ValueError) as exc:
            raise fc.StepFailed(f"{where}: a field is not a number") from exc
    return header, rows


def check_frames(rows: Sequence[Mapping[str, Any]], paths: int, frames: int, arms: Sequence[str]) -> None:
    """StepFailed unless rows hold exactly one row for every (frame, path, arm) asked for, and nothing else, with finite
    timings and a hit of 0 or 1."""
    want = {(f, p, a) for f in range(frames) for p in range(paths) for a in arms}
    seen: set = set()
    for r in rows:
        key = (int(r["frame"]), int(r["path"]), r["arm"])
        if key in seen:
            raise fc.StepFailed(f"repeated frame row {key}")
        if key not in want:
            raise fc.StepFailed(f"a frame row {key} that was not asked for")
        if int(r["hit"]) not in (0, 1):
            raise fc.StepFailed(f"frame row {key}: hit {r['hit']} is not 0 or 1")
        if not (math.isfinite(r["cpu_ns"]) and math.isfinite(r["gpu_ns_median"]) and r["gpu_ns_median"] > 0.0):
            raise fc.StepFailed(f"frame row {key}: a time is not finite (gpu must be positive)")
        seen.add(key)
    missing = sorted(want - seen)
    if missing:
        raise fc.StepFailed(f"{len(missing)} frame rows are missing, e.g. {missing[:4]}")


def write_paths(path: Path, rows: np.ndarray) -> Path:
    """The tool's --path file: a header, then frame, path id, x, y, z per camera position."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(PATH_COLUMNS)
        for r in rows:
            writer.writerow([int(r[0]), int(r[1]), *(f"{float(v):.17g}" for v in r[2:])])
    return path


# -- stages ---------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 96's finished run of the same mode and idea 95's finished run under it, read: every pinned file checked, then
    idea 96's inputs and draw outputs and idea 95's prepare and train outputs taken as they are. Every ONNX model must be
    the file idea 95's train stage recorded (its sha256 is in the stage's provenance)."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state96 = f"{run['root']}/state.json"
        state95 = f"{run['idea95_root']}/state.json"
        pins = {**CFG["pins"], **F96.CFG["pins"], state96: run["state_sha256"], state95: run["idea95_state_sha256"],
                **run["draw_pins"], **run["input_pins"], **run["onnx_pins"]}
        problems = _pin_problems(pins)
        if problems:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(problems))
        stages96 = json.loads((fc.REPO / state96).read_text(encoding="utf-8"))["stages"]
        stages95 = json.loads((fc.REPO / state95).read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("inputs", "draw") if s not in stages96]
        missing95 = [s for s in ("prepare", "train") if s not in stages95]
        if missing or missing95:
            raise Incomplete(f"idea 96's {ctx.mode} run lacks {missing}, idea 95's run lacks {missing95}")
        inputs96 = stages96["inputs"]["outputs"]
        order = list(inputs96["order"])
        if sorted(order) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 96 drew {sorted(order)}, expected {sorted(ctx.p['mesh_names'])}")
        meshes = {m: {k: inputs96["meshes"][m][k] for k in ("triangles", "tier", "fovy", "rig_centre", "distances",
                                                            "mesh_args", "cap_far_rows")} for m in order}
        prep_all = stages95["prepare"]["outputs"]["meshes"]
        prep = {m: {"unit_radius": float(prep_all[m]["unit_radius"]), "cap_min_y": float(prep_all[m]["cap_min_y"]),
                    "covering_radius_rad": float(prep_all[m]["topology"]["covering_radius_rad"])} for m in order}
        train = stages95["train"]["outputs"]
        known = {p["model_sha256"] for p in train.get("prediction_provenance", [])}
        trained: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for mesh in order:
            trained[mesh] = {}
            for s in ctx.p["seeds"]:
                rec = train["trained"].get(mesh, {}).get(str(s))
                if rec is None:
                    raise Incomplete(f"{mesh}: idea 95's train stage has no record for seed {s}")
                if rec.get("tau") is None:
                    raise Incomplete(f"{mesh}: seed {s} has no threshold (calibration failed); the network arm cannot run")
                onnx = idea95_root(ctx) / Path(rec["mask"]).parent / f"visibility_seed{int(s)}.onnx"
                if not onnx.is_file():
                    raise Incomplete(f"{mesh}: no ONNX model on disk for seed {s} ({onnx.name})")
                digest = fc.sha256_file(onnx)
                if digest not in known:
                    raise fc.StepFailed(f"{mesh}: {onnx.name} is not a model idea 95's train stage recorded")
                trained[mesh][str(s)] = {"onnx": onnx.relative_to(fc.REPO).as_posix(), "tau": float(rec["tau"]),
                                         "model_sha256": digest}
        drawn = stages96["draw"]["outputs"]["drawn"]
        print(f"  idea 96's {ctx.mode} run: {len(order)} meshes; idea 95's ONNX models checked against its train record")
        return {"meshes": meshes, "order": order, "prep": prep, "trained": trained, "drawn": drawn}
    return Stage("source", guarded(fn), "the pins, idea 96's inputs and draw outputs and idea 95's prepare and train outputs, "
                                        "read, not re-run")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/99_occlusion_live_onion_cache/cpp/build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/live_cache.json tool_sha256 is empty; pin {CFG['tool']} ({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": log.relative_to(ctx.root).as_posix()}
    return Stage("tool", guarded(fn), "idea 99's tool at its pin, then its --self-check")


def paths_stage() -> Stage:
    """Per mesh: the camera paths from idea 96's rig centre and far shell distances, and idea 95's cap lowest y. Written
    as camera_paths.csv for the tool's --path."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            info, prep = ctx.out["meshes"][mesh], ctx.out["prep"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            rows = Q.split_camera_paths(info["rig_centre"], info["distances"], prep["cap_min_y"], int(CFG["path_seed"]),
                                        paths=int(CFG["paths"]), frames=int(CFG["frames"]))
            path_csv = write_paths(folder / "camera_paths.csv", rows)
            out[mesh] = {"paths": path_csv.relative_to(ctx.root).as_posix(), "rows": int(rows.shape[0])}
            print(f"  {mesh}: {rows.shape[0]} camera positions ({CFG['paths']} paths of {CFG['frames']} frames)")
        return {"camera_paths": out}
    return Stage("paths", guarded(fn), "per mesh, the camera paths inside the far shells and the cap (seed from the config)")


def cache_slots(triangles: int, live_arms: int) -> int:
    """Index slots per live arm that fit the GPU budget (round 50: resident memory under 6 GB). The tool sizes a slot for
    the whole mesh (3 indices of 4 bytes per triangle) and every live arm has its own pool, so the pools take
    slots x triangles x 12 bytes x live arms; at most configs' cache_slots, at least 8."""
    per_slot = int(triangles) * float(CFG["index_bytes_per_triangle"]) * int(live_arms)
    return max(8, min(int(CFG["cache_slots"]), int(float(CFG["index_pool_gb"]) * 1e9 // per_slot)))


def live_args(info: Mapping[str, Any], prep: Mapping[str, Any], trained: Mapping[str, Mapping[str, Any]], paths_csv: Path,
              prefix: Path, repeats: int, seeds: Sequence[int], slots: int) -> List[str]:
    """The tool's arguments for one mesh: the geometry of idea 96's recipe, the camera paths, the live arms, the cache
    settings and the timing. Plan section 3.3. The net arms are NAME=ONNX:TAU, one per seed."""
    nets: List[str] = []
    for s in seeds:
        rec = trained[str(s)]
        nets += ["--net-arm", f"net_seed{int(s)}={fc.REPO / rec['onnx']}:{_num(rec['tau'])}"]
    return [str(TOOL), *[str(a) for a in info["mesh_args"]],
            "--target", ",".join(_num(v) for v in info["rig_centre"]),
            "--shell-distances", ",".join(_num(v) for v in info["distances"]),
            "--directions", str(int(CFG95["directions"])), "--max-group", str(int(CFG95["max_group"])),
            "--margin", _num(CFG95["margin"]), "--width", str(int(CFG95["width"])), "--height", str(int(CFG95["height"])),
            "--fovy", _num(info["fovy"]),
            "--unit-radius", _num(prep["unit_radius"]), "--covering-radius-rad", _num(prep["covering_radius_rad"]),
            "--live-radius-scale", _num(CFG["live_radius_scale"]), "--shell-ratio", _num(CFG["shell_ratio"]),
            "--cache-directions", str(int(CFG["cache_directions"])),
            "--reuse-angle-scale", _num(CFG["reuse_angle_scale"]), "--cache-slots", str(int(slots)),
            "--path", str(paths_csv), "--out", str(prefix),
            "--warmup", str(int(CFG["warmup"])), "--repeats", str(int(repeats)), "--draws", str(int(CFG["draws"])),
            "--order-seed", str(int(CFG["order_seed"])),
            "--arm", "backface=backface_live", *nets]


def live_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        arms = G.arm_names(seeds)
        out: Dict[str, Any] = {}
        for mesh in ctx.out["order"]:
            problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
            if problem:
                raise Incomplete(f"{mesh}: {problem}")
            info, prep = ctx.out["meshes"][mesh], ctx.out["prep"][mesh]
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            prefix = folder / "run"
            slots = cache_slots(int(info["triangles"]), 1 + len(seeds))
            args = live_args(info, prep, ctx.out["trained"][mesh], ctx.root / ctx.out["camera_paths"][mesh]["paths"], prefix,
                             ctx.p["repeats"], seeds, slots)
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
                want = slots if key == "cache_slots" else CFG[key]
                try:
                    if float(header[key]) != float(want):
                        problems.append(f"{key} {header[key]!r}, expected {want}")
                except (KeyError, ValueError):
                    problems.append(f"{key} is missing or not a number in the header")
            if problems:
                raise fc.StepFailed(f"{mesh}: frames.csv header: " + "; ".join(problems))
            check_frames(rows, int(CFG["paths"]), int(CFG["frames"]), arms)
            out[mesh] = {"dir": folder.relative_to(ctx.root).as_posix(), "frames": frames_path.relative_to(ctx.root).as_posix(),
                         "header": dict(header), "cache_slots": slots}
            print(f"  {mesh}: {len(rows)} frame rows, {sum(r['hit'] for r in rows if r['arm'].startswith('net_'))} hits on the "
                  "non-full arms")
        return {"live": out}
    return Stage("live", guarded(fn), "per mesh, the tool with --path: live arms with the onion cache, full arms; header and "
                                      "frame rows checked")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        order = list(ctx.out["order"])
        arms = G.arm_names(seeds)
        nets = [G.net_arm(s) for s in seeds]
        ids = np.arange(int(CFG["paths"]), dtype=np.int64)
        half, limit = float(CFG["aa_half_width_max"]), float(CFG["aa_ratio_max"])
        draws = K.split_bootstrap_draws(ids.size, BAR.CI_RESAMPLES, BAR.CI_SEED)
        level = BAR.CI_LEVEL
        problems: List[str] = []
        gpu: Dict[str, Dict[str, np.ndarray]] = {}
        cpu: Dict[str, Dict[str, np.ndarray]] = {}
        both: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in order:
            info = ctx.out["meshes"][mesh]
            _, rows = read_frames(ctx.root / ctx.out["live"][mesh]["frames"])
            renderer = G.renderer_problem(ctx.out["live"][mesh]["header"], CFG["renderer_required"])
            if renderer:
                problems.append(f"{mesh}: {renderer}")
            gpu[mesh], cpu[mesh] = {}, {}
            for arm in arms:
                sel = [r for r in rows if r["arm"] == arm]
                pids = np.array([r["path"] for r in sel], np.int64)
                gpu[mesh][arm] = Q.frame_sums([r["gpu_ns_median"] for r in sel], pids, ids)
                cpu[mesh][arm] = Q.frame_sums([r["cpu_ns"] for r in sel], pids, ids)
            both[mesh] = Q.composite(gpu[mesh], cpu[mesh], arms)
            net_rows = [r for r in rows if r["arm"] in nets]
            hits = [r["cpu_ns"] for r in net_rows if r["hit"] == 1]
            misses = [r["cpu_ns"] for r in net_rows if r["hit"] == 0]
            # Resident index bytes as the tool allocates them: every live arm's pool of slots sized for the whole mesh.
            index_gb = (int(info["triangles"]) * float(CFG["index_bytes_per_triangle"]) * (1 + len(seeds))
                        * int(ctx.out["live"][mesh]["cache_slots"]) / 1e9)
            if index_gb > float(CFG["vram_limit_gb"]):
                problems.append(f"{mesh}: up to {index_gb:.2f} GB of index slots, above {CFG['vram_limit_gb']} GB")
            # Idea 96's precomputed net arm (draw only, no pick), for the comparison in the report; idea 96's own rows.
            _, draw96 = G.read_draw_csv(source_root(ctx) / ctx.out["drawn"][mesh]["draw"])
            per_mesh[mesh] = {
                "tier": info["tier"], "triangles": info["triangles"], "index_gb_bound": index_gb,
                "hit_rate": float(np.mean([r["hit"] for r in net_rows])),
                "hit_cpu_ns_mean": float(np.mean(hits)) if hits else math.nan,
                "miss_cpu_ns_mean": float(np.mean(misses)) if misses else math.nan,
                "kept_triangles_mean": float(np.mean([r["kept_triangles"] for r in net_rows])),
                "live_ns_per_frame_net": float(np.mean([r["cpu_ns"] + r["gpu_ns_median"] for r in net_rows])),
                "live_gpu_ns_net": float(np.mean([r["gpu_ns_median"] for r in net_rows])),
                "full_gpu_ns": float(np.mean([r["gpu_ns_median"] for r in rows if r["arm"] == "full"])),
                "idea96_net_gpu_ns": float(np.mean([float(G.series(draw96, a, info["cap_far_rows"]).mean()) for a in nets])),
            }

        def pooled(num: Dict[str, Dict[str, np.ndarray]], num_arms: List[str], den: Dict[str, Dict[str, np.ndarray]],
                   den_arm: str, meshes: List[str]) -> Dict[str, Any]:
            return P.pooled_median_ci({m: [num[m][a] for a in num_arms] for m in meshes},
                                      {m: den[m][den_arm] for m in meshes}, draws, level)

        tier_names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
        by_tier = {t: [m for m in order if ctx.out["meshes"][m]["tier"] == t] for t in tier_names}
        units: Dict[str, Any] = {}
        for unit, meshes in ((t, ms) for t, ms in by_tier.items() if ms):
            # The composite A/A: the two full uploads, each with its own (zero) cache work, through the same statistic.
            control = P.pooled_control({m: both[m]["full_b"] for m in meshes}, {m: both[m]["full"] for m in meshes},
                                       draws, level, limit, half)
            gate = pooled(both, nets, gpu, "full", meshes)
            units[unit] = {"meshes": meshes, "control": control, "gate": gate,
                           "reported": {"gpu_net_vs_full": pooled(gpu, nets, gpu, "full", meshes),
                                        "backface_vs_full": pooled(both, ["backface"], gpu, "full", meshes),
                                        "net_vs_backface": pooled(both, nets, both, "backface", meshes),
                                        "cpu_share_of_full": pooled(cpu, nets, gpu, "full", meshes)}}
            ctx.metrics[f"median_ratio_vs_full_{unit}"] = round(float(gate["median"]), 9)
            ctx.metrics[f"ci_upper_vs_full_{unit}"] = round(float(gate["ci_upper"]), 9)
            ctx.metrics[f"aa_pooled_ratio_{unit}"] = round(float(control["median"]), 9)
            ctx.metrics[f"aa_pooled_half_width_{unit}"] = round(float(control["half_width"]), 9)
            print(f"  {unit}: {len(meshes)} meshes, pooled (CPU + live net GPU) / full GPU {_f(gate['median'])} (CI upper "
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
        # Every figure above is kept either way; a failing control, a short tier or another GPU says nothing about the arms.
        if problems:
            raise Incomplete("BLOCKED: " + "; ".join(problems))
        return {"tier_scores": str(path)}
    return Stage("score", guarded(fn), "per tier: the pooled A/A control of the composite, the pooled worst-seed median and "
                                       "its joint CI over camera paths; reported figures")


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
                 "| tier | meshes | (CPU + live net GPU) / full GPU (pooled, worst seed) | CI lower | CI upper | A/A | A/A "
                 "half-width | gate |", "|---|---:|---:|---:|---:|---:|---:|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | "
                         f"{_f(g['ci_upper'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} |")
        lines += ["", f"CI: 95 % percentile bootstrap, the {CFG['paths']} camera path ids resampled jointly across the tier's "
                  f"meshes ({BAR.CI_RESAMPLES} resamples, seed {BAR.CI_SEED}). Paths: seed {CFG['path_seed']}, "
                  f"{CFG['frames']} frames each; order seed {CFG['order_seed']}.", "",
                  "## Per tier, reported with the gate", "",
                  "| tier | live net GPU / full GPU (no CPU) | (CPU + back-face GPU) / full GPU | (CPU + net) / (CPU + "
                  "back-face) | CPU / full GPU |", "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            r = u["reported"]
            lines.append(f"| {unit} | {_f(r['gpu_net_vs_full']['median'])} | {_f(r['backface_vs_full']['median'])} | "
                         f"{_f(r['net_vs_backface']['median'])} | {_f(r['cpu_share_of_full']['median'])} |")
        lines += ["", "## Per mesh (reported, never gated)", "",
                  "| mesh | tier | triangles | hit rate | CPU ns per hit | CPU ns per miss | kept triangles (mean) | live ns per "
                  "frame (net, mean) | live net GPU ns (mean) | full GPU ns (mean) | idea 96 net GPU ns (mean, no CPU) | "
                  "holes |", "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
        for m, s in per_mesh.items():
            lines.append(f"| {m} | {s['tier']} | {s['triangles']} | {_f(s['hit_rate'])} | {_f(s['hit_cpu_ns_mean'])} | "
                         f"{_f(s['miss_cpu_ns_mean'])} | {s['kept_triangles_mean']:.0f} | {_f(s['live_ns_per_frame_net'])} | "
                         f"{_f(s['live_gpu_ns_net'])} | {_f(s['full_gpu_ns'])} | {_f(s['idea96_net_gpu_ns'])} | not wired |")
        lines += ["", "## What this does not say", "",
                  "- The CPU work and the GPU draw are added, as if they never overlapped; a real frame overlaps them.",
                  "- The paths are synthetic, and the bootstrap resamples only 8 of them, so the CI is wide by construction.",
                  "- The live ball reuses networks trained on idea 79's bucket balls; a camera far from every trained ball is "
                  "outside their training range (plan section 5). Holes are not measured in this version.",
                  "- The gate was declared by the owner in round 50 (plan section 2).",
                  f"- Quick runs use idea 96's quick pair, one seed and {CFG['quick_repeats']} timed rounds, and are never a "
                  "verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        return ctx.decide_gate(result, report=report.relative_to(ctx.root).as_posix(), note=DECLARED)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _digests() -> Dict[str, str]:
    rels = [*CFG["pins"], CFG["tool"], *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
            *(f"{r['idea95_root']}/state.json" for r in CFG["source_runs"].values()),
            *(k for r in CFG["source_runs"].values() for k in r["draw_pins"]),
            *(k for r in CFG["source_runs"].values() for k in r["input_pins"]),
            *(k for r in CFG["source_runs"].values() for k in r["onnx_pins"])]
    return {rel: (fc.sha256_file(fc.REPO / rel) if (fc.REPO / rel).is_file() else "") for rel in rels}


PARAMS = Params(
    # The digests of every pinned file are part of the params, so a resumed run cannot skip `source` onto changed files.
    common=dict(config=CFG, config95=CFG95, pinned_sha256=_digests()),
    # Full: idea 96's 9 merged meshes, all three seeds, 20 timed rounds of 240 frames per path.
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=Q.UNITS_EXPECTED,
              seeds=list(CFG95["seeds"]), repeats=int(CFG["repeats"])),
    # Quick: idea 96's quick pair, one seed, 3 timed rounds. It proves the wiring and is never a verdict.
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG95["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), paths_stage(), live_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
