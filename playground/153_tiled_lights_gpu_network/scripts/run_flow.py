"""
Idea 153 - idea 140's tile light lists with the network evaluated ON the GPU (2026-11-18, owner request). Idea 140 passed a
copied gate that left the inference out; counted, it loses (CPU inference 30 to 180 us against a 61 us exact build), and its
baseline was brute force. Idea 148 is the table fix; this one KEEPS the live network and fixes where it runs:

  - the network (8 inputs, one hidden layer, one logit per light) is evaluated in a compute shader, all 256 tiles of the
    frame in one dispatch, weights in a GPU buffer; its candidates are tested exactly and the per-tile lists are written to
    the GPU buffers the shading reads. No ONNX Runtime, no CPU inference, no read-back on the timed path;
  - training on the GPU (playground/_shared/gpu_train.py), build-time inference on the GPU in large batches, checked equal
    to the CPU forward on a sample;
  - the gate holds the whole cost (camera upload, inference, exact test of the candidates, list writes: wall time up to
    glFinish) against idea 148's binned light assignment on the GPU AND the plain exact tile-light pass on the GPU;
  - a pre-check before any training: exact, binned and an oracle (the finished lists only copied on the GPU); under 2 % of
    room in any tier the flow ends INCOMPLETE with that reading.
Plan: .ignore/implementation/plan_tiled_lights_gpu_network.md. The gate is PROPOSED; the owner confirms.

Reuse. Idea 140's FINISHED run of the same mode is read, never re-run: its state.json gives idea 106's scene (lights,
held-out cameras and offsets), the tiers and the direction ids; every file read is pinned here. Idea 106's flow is loaded
by path for the shared statistics (idea 93's pooled statistic P, idea 56's draws K, idea 73's CI constants BAR, idea 95's
tiers Z, idea 92's renderer and disk checks G).

    source      the pins and idea 140's recorded run, read, not re-run
    tool        this idea's tool at its pin, then --self-check (CPU rules, then every compute pass against the CPU)
    precheck    per mesh, the tool in --mode time: exact, binned, binned_b, oracle; the room per tier (INCOMPLETE under 2 %)
    estimate    network rows and seconds per stage, scaled from the quick run; a stage over 30 min ends INCOMPLETE
    views       per mesh: seeded training and calibration views, labelled by the tool (--mode label, exact lists)
    train       per mesh and seed: the network, on the GPU
    calibrate   per mesh and seed: logits on the GPU (checked against the CPU on a sample), the threshold, the trained range
    time        per mesh: the tool times exact, binned, binned_b, oracle and one network arm per seed
    verify      the tool's lists against Python's (exact lists and the network's kept pairs), reported
    score       the A/A control, both ratios, holes, shares, p50 / p95 / p99 per decision, the guards
    summary     the gate (GateSpec, one row per tier) and gate_summary.md

  run_all.bat [--quick] [--from STAGE | --only STAGE] [--force] [--list] [--describe-gate]
"""
from __future__ import annotations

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

import gpu_net_core as C  # noqa: E402  (this idea's pure functions and its trainer)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402
from cpu_network_rule import cpu_network_guard, network_device, refuse_cpu_training_env  # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "tiled_lights_gpu_network.json").read_text(encoding="utf-8"))


def _load(name: str, rel: str) -> ModuleType:
    """Import a file of another idea under a private name (each idea's flow is called run_flow)."""
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, fc.REPO / rel)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return sys.modules[name]


F106 = _load("idea106_flow", CFG["idea106_flow"])
P, K, BAR, Z, G = F106.P, F106.K, F106.BAR, F106.Z, F106.G
guarded = F106.guarded
Q106 = C.Q106

GATE = C.GATE
DECLARED = C.DECLARED
GATE_SPEC = C.GATE_SPEC
TIMED_STAGES = ["precheck", "time"]

TOOL = fc.REPO / CFG["tool"]
W, H, TILE = int(CFG["image"]["width"]), int(CFG["image"]["height"]), int(CFG["image"]["tile"])
TILES = (W // TILE) * (H // TILE)
L = C.LIGHTS
BASE_UNITS = ["exact", "binned", "binned_b", "oracle"]
NET = CFG["net"]


def _net(seed: Any) -> str:
    return f"net_seed{int(seed)}"  # the tool's unit of one seed (--net seedS=...)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _pct(v: Any) -> str:
    return f"{100.0 * v:.2f} %" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _us(ns: Any) -> str:
    return f"{ns / 1000.0:.2f}" if isinstance(ns, (int, float)) and np.isfinite(ns) else "n/a"


def _rel(ctx: Context, path: Path) -> str:
    return Path(path).relative_to(ctx.root).as_posix()


def _digest(rel: str) -> str:
    path = fc.REPO / rel
    return fc.sha256_file(path) if path.is_file() else ""


def _csv(path: Path, width: int) -> np.ndarray:
    return np.loadtxt(path, delimiter=",", skiprows=1).reshape(-1, width)


def _run106(ctx: Context, rel: str) -> Path:
    """A file of idea 106's finished run (idea 140's recorded scene paths are relative to that run's root)."""
    return fc.REPO / CFG["source_runs"][ctx.mode]["root106"] / rel


def _geometry(ctx: Context, mesh: str) -> Tuple[np.ndarray, float]:
    src = ctx.out["src"]
    return np.asarray(src["meshes"][mesh]["rig_centre"], np.float64), float(src["scene"][mesh]["region_radius"])


def _centre_text(centre: np.ndarray) -> str:
    return ",".join(repr(float(c)) for c in centre)


def _held_views(src: Dict[str, Any]) -> int:
    return int(sum(int(src["scene"][m]["held_out"]["views"]) for m in src["order"]))


# -- stages ---------------------------------------------------------------------------------------------------------

def _source_files(ctx: Context, src: Dict[str, Any]) -> List[str]:
    """Every file of the recorded runs this flow reads, relative to the repository."""
    run = CFG["source_runs"][ctx.mode]
    files: List[str] = []
    for mesh in src["order"]:
        sc = src["scene"][mesh]
        files += [f"{run['root106']}/{r}" for r in (sc["lights"], sc["held_out"]["cameras"], sc["held_out"]["offsets"])]
    return files


def source_stage() -> Stage:
    """Idea 140's finished run of the same mode, read: its state.json (idea 106's scene, tiers and direction ids as idea 140
    recorded them) and every file used here, pinned. Empty pins end INCOMPLETE and write pins_needed.json (the current
    digests) for the main session; a changed pinned file is StepFailed."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root140']}/state.json"
        state_path = fc.REPO / state_rel
        if not state_path.is_file():
            raise Incomplete(f"idea 140's {ctx.mode} run has no state.json ({state_rel})")
        stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        if "source" not in stages:
            raise Incomplete(f"idea 140's {ctx.mode} run lacks its source stage")
        full = stages["source"]["outputs"]["src"]
        src = {k: full[k] for k in ("meshes", "order", "direction_ids", "scene")}
        if sorted(src["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 140 has {sorted(src['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        files = _source_files(ctx, src)
        pins = {**CFG["pins"], state_rel: run["state_sha256"], **{f: run["input_pins"].get(f, "") for f in files}}
        unpinned, broken = C.pin_problems(pins, _digest)
        if broken:
            raise fc.StepFailed("pinned files changed or are missing: " + "; ".join(broken[:5]))
        if unpinned:
            needed = ctx.stage_dir / "pins_needed.json"
            needed.write_text(json.dumps({rel: _digest(rel) for rel in pins}, indent=1), encoding="utf-8")
            raise Incomplete(f"pins are empty, the run is INCOMPLETE until the main session fills them ({len(unpinned)} "
                             f"files; the current digests are in {_rel(ctx, needed)}): " + "; ".join(unpinned[:3]))
        for mesh in src["order"]:
            if int(src["scene"][mesh]["held_out"]["views"]) != len(src["meshes"][mesh]["cap_far_rows"]):
                raise fc.StepFailed(f"{mesh}: the held-out views and idea 96's cap_far_rows differ in number")
        print(f"  idea 140's {ctx.mode} run: {len(src['order'])} meshes, {len(files)} pinned files read")
        return {"src": src}
    return Stage("source", guarded(fn), "the pins and idea 140's recorded run (idea 106's scene), read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/153_tiled_lights_gpu_network/cpp/"
                             f"build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/tiled_lights_gpu_network.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        proc = fc.run([TOOL, "--self-check"], log=log, ok_codes=(0, 5))
        if proc.returncode == 5:
            raise Incomplete("BLOCKED: no GL 4.3 context; the compute passes cannot run on this machine")
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check (CPU rules and GPU passes)")


def _work(*, meshes: int, seeds: int, held_views: int, train_views: int, calibrate_views: int, epochs: int,
          repeats: int) -> Dict[str, float]:
    """The work of each stage after the pre-check in the unit its seconds scale with: network rows for train, calibrate and
    time, labelled views for views."""
    rows = C.network_rows(meshes=1, seeds=seeds, tiles=TILES, train_views=train_views, epochs=epochs,
                          calibrate_views=calibrate_views, held_views=held_views, warmup=int(CFG["warmup"]),
                          repeats=repeats, inner=int(CFG["inner"]), profile_reps=int(CFG["profile_reps"]))
    return {"views": float(meshes * (train_views + calibrate_views)),
            "train": float(meshes * rows["train"]), "calibrate": float(meshes * rows["calibrate"]),
            "time": float(rows["time"])}  # held_views already sums over the meshes


def estimate_stage() -> Stage:
    """Every stage that runs a network, before it runs (and after the pre-check, which runs no network and is short): its
    network rows, its device, and (full run) its seconds scaled from the quick run's measured stage seconds. A stage
    estimated over the budget ends the run INCOMPLETE, so nobody queues a stage that takes hours. A quick run writes the
    rows only; a full run without a quick run that reached its time stage is INCOMPLETE."""
    def fn(ctx: Context):
        src = ctx.out["src"]
        seeds = len(ctx.p["seeds"])
        work = _work(meshes=len(src["order"]), seeds=seeds, held_views=_held_views(src),
                     train_views=int(ctx.p["train_views"]), calibrate_views=int(ctx.p["calibrate_views"]),
                     epochs=int(NET["epochs"]), repeats=int(ctx.p["repeats"]))
        devices = {"views": "CPU (exact labels by the tool, no network)",
                   "train": "GPU (torch, CUDA)", "calibrate": "GPU (torch, CUDA), checked against the CPU on a sample",
                   "time": "GPU compute pass (the network in a compute shader)"}
        report: Dict[str, Any] = {"mode": ctx.mode, "work": work, "device": devices, "seconds": None,
                                  "budget_minutes": float(CFG["stage_budget_minutes"])}
        path = ctx.stage_dir / "estimate.json"
        for stage in ("train", "calibrate", "time"):
            print(f"  {stage}: {work[stage]:.3g} network rows, {devices[stage]}")
        if ctx.mode != "full":
            report["note"] = "quick run: rows only; its measured stage seconds are what the full run scales"
            path.write_text(json.dumps(report, indent=1), encoding="utf-8")
            return {"estimate": _rel(ctx, path)}
        quick_state = fc.output_root(IDEA, "quick") / "state.json"
        stages = json.loads(quick_state.read_text(encoding="utf-8")).get("stages", {}) if quick_state.is_file() else {}
        missing = [s for s in ("source", *work) if s not in stages]
        if missing:
            raise Incomplete(f"BLOCKED: run run_all.bat --quick first; the estimate needs its measured seconds of {missing} "
                             f"(a quick run that stopped at its own pre-check has none: then there is nothing to queue)")
        quick_src = stages["source"]["outputs"]["src"]
        quick_work = _work(meshes=len(quick_src["order"]), seeds=len(CFG["quick_seeds"]), held_views=_held_views(quick_src),
                           train_views=int(CFG["quick_train_views"]), calibrate_views=int(CFG["quick_calibrate_views"]),
                           epochs=int(NET["epochs"]), repeats=int(CFG["quick_repeats"]))
        quick_seconds = {s: float(stages[s].get("seconds", float("nan"))) for s in work}
        seconds = C.stage_estimates(quick_seconds, quick_work, work)
        report.update({"seconds": seconds, "quick_seconds": quick_seconds, "quick_work": quick_work,
                       "note": "a linear scale of the quick run's seconds per unit of work; fixed costs scale with it"})
        path.write_text(json.dumps(report, indent=1, default=float), encoding="utf-8")
        for stage, sec in seconds.items():
            print(f"  {stage}: about {sec / 60.0:.1f} min (quick run {quick_seconds[stage]:.1f} s)")
            ctx.metrics[f"estimate_seconds_{stage}"] = round(float(sec), 3) if np.isfinite(sec) else -1.0
        problems = C.over_budget(seconds, float(CFG["stage_budget_minutes"]))
        if problems:
            raise Incomplete("BLOCKED (estimate): " + "; ".join(problems) + f" (see {_rel(ctx, path)}); fix before the run")
        return {"estimate": _rel(ctx, path)}
    return Stage("estimate", guarded(fn), "network rows, device and seconds per stage, scaled from the quick run")


def _time_args(ctx: Context, mesh: str, prefix: Path) -> List[Any]:
    sc = ctx.out["src"]["scene"][mesh]
    centre, radius = _geometry(ctx, mesh)
    args: List[Any] = [
        TOOL, "--mode", "time", "--lights", _run106(ctx, sc["lights"]), "--cameras", _run106(ctx, sc["held_out"]["cameras"]),
        "--offsets", _run106(ctx, sc["held_out"]["offsets"]), "--centre", _centre_text(centre),
        "--region-radius", repr(radius), "--width", W, "--height", H, "--tile", TILE, "--out", prefix,
        "--warmup", int(CFG["warmup"]), "--repeats", ctx.p["repeats"], "--inner", int(CFG["inner"]),
        "--profile-reps", int(CFG["profile_reps"]), "--order-seed", int(CFG["order_seed"]), "--margin", repr(float(CFG["margin"]))]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    return args


def _timed_run(ctx: Context, mesh: str, folder: Path, extra: List[Any], units: List[str]) -> Dict[str, Any]:
    """One --mode time run of the tool for a mesh, read and checked (power, renderer, GL, header, one row per view and unit)."""
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}")
    folder.mkdir(parents=True, exist_ok=True)
    proc = fc.run([str(a) for a in [*_time_args(ctx, mesh, folder / "run"), *extra]], log=folder / "tool.log",
                  ok_codes=(0, 3, 5))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    if proc.returncode == 5:
        raise Incomplete(f"BLOCKED: {mesh}: no GL 4.3 context")
    lights_path = folder / "run_lights.csv"
    if not lights_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {lights_path.name} (exit {proc.returncode})")
    header, rows = C.read_time_csv(lights_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = C.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                 repeats=ctx.p["repeats"], inner=int(CFG["inner"]), profile_reps=int(CFG["profile_reps"]),
                                 allow_battery=bool(CFG["allow_battery"]))
    views = int(ctx.out["src"]["scene"][mesh]["held_out"]["views"])
    problems += C.rows_problems(rows, views, units)
    if problems:
        raise fc.StepFailed(f"{mesh}: run_lights.csv: " + "; ".join(problems))
    return {"lights": _rel(ctx, lights_path), "phases_view": _rel(ctx, folder / "run_phases_view.csv"),
            "singles": _rel(ctx, folder / "run_singles.csv"), "header": dict(header), "units": units, "views": views}


def _direction_sums(ctx: Context, mesh: str, rel: str, units: List[str]) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
    """(per-direction sums of each unit's per-view median, the per-view stats) of one mesh's timed run."""
    src = ctx.out["src"]
    info = src["meshes"][mesh]
    ids = np.asarray(src["direction_ids"], np.int64)
    directions = np.asarray(info["direction_id"], np.int64)
    _, rows = C.read_time_csv(ctx.root / rel)
    stats = {u: C.arm_stats(rows, u, len(info["cap_far_rows"])) for u in units}
    return {u: P.direction_sums(stats[u]["median"], directions, ids) for u in units}, stats


def _tiers(ctx: Context) -> Dict[str, List[str]]:
    src = ctx.out["src"]
    names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
    by = {t: [m for m in src["order"] if src["meshes"][m]["tier"] == t] for t in names}
    return {t: ms for t, ms in by.items() if ms}


def _draws(ctx: Context) -> np.ndarray:
    return K.split_bootstrap_draws(len(ctx.out["src"]["direction_ids"]), BAR.CI_RESAMPLES, BAR.CI_SEED)


def _pooled(sums: Dict[str, Dict[str, np.ndarray]], arms_of: Dict[str, List[str]], meshes: List[str], draws: np.ndarray,
            base: str) -> Dict[str, Any]:
    return P.pooled_median_ci({m: [sums[m][a] for a in arms_of[m]] for m in meshes}, {m: sums[m][base] for m in meshes},
                              draws, BAR.CI_LEVEL)


def _control(sums: Dict[str, Dict[str, np.ndarray]], meshes: List[str], draws: np.ndarray) -> Dict[str, Any]:
    return P.pooled_control({m: sums[m]["binned_b"] for m in meshes}, {m: sums[m]["binned"] for m in meshes}, draws,
                            BAR.CI_LEVEL, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))


def _control_problem(unit: str, control: Dict[str, Any]) -> str:
    return (f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
            f"{100.0 * control['half_width']:.3f} % (limits {100.0 * float(CFG['aa_ratio_max']):.2f} % from 1, "
            f"{100.0 * float(CFG['aa_half_width_max']):.2f} %)")


def precheck_stage() -> Stage:
    """The pre-check, before any training: per mesh the exact pass, the binned pass, its A/A twin and the oracle (the
    finished lists only copied on the GPU), on the held-out views, in the same interleaved rounds. Per tier: exact / binned,
    oracle / each baseline and the ROOM = 1 - oracle / the faster baseline, in % and in time. A failed A/A control or a room
    under the limit in any tier ends the flow INCOMPLETE with that reading: no method that writes the lists can pay there."""
    def fn(ctx: Context):
        runs: Dict[str, Any] = {}
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in ctx.out["src"]["order"]:
            runs[mesh] = _timed_run(ctx, mesh, ctx.stage_dir / mesh, [], BASE_UNITS)
            sums[mesh], stats = _direction_sums(ctx, mesh, runs[mesh]["lights"], BASE_UNITS)
            per_mesh[mesh] = {u + "_us": float(np.mean(stats[u]["median"])) / 1000.0 for u in BASE_UNITS}
            per_mesh[mesh].update({u + "_gpu_us": float(np.mean(stats[u]["gpu"])) / 1000.0 for u in BASE_UNITS})
            per_mesh[mesh]["kept_pairs"] = float(np.mean(stats["exact"]["kept"]))
            per_mesh[mesh]["gpu_cpu_diff_pairs"] = int(runs[mesh]["header"].get("gpu_cpu_diff_pairs", -1))
            print(f"  {mesh}: exact {per_mesh[mesh]['exact_us']:.2f} us, binned {per_mesh[mesh]['binned_us']:.2f} us, "
                  f"oracle {per_mesh[mesh]['oracle_us']:.2f} us per view (wall)")
        draws = _draws(ctx)
        tiers: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in _tiers(ctx).items():
            control = _control(sums, meshes, draws)
            vs_binned = _pooled(sums, {m: ["oracle"] for m in meshes}, meshes, draws, "binned")
            vs_exact = _pooled(sums, {m: ["oracle"] for m in meshes}, meshes, draws, "exact")
            exact_vs_binned = _pooled(sums, {m: ["exact"] for m in meshes}, meshes, draws, "binned")
            mean = {u: float(np.mean([per_mesh[m][u + "_us"] for m in meshes])) for u in BASE_UNITS}
            worst = max(float(vs_binned["median"]), float(vs_exact["median"]))  # against the faster baseline
            tiers[unit] = {"meshes": meshes, "control": control, "oracle_vs_binned": vs_binned, "oracle_vs_exact": vs_exact,
                           "exact_vs_binned": exact_vs_binned, "room": C.room(worst),
                           "room_us": min(mean["binned"], mean["exact"]) - mean["oracle"], "mean_us": mean}
            ctx.metrics[f"room_{unit}"] = round(float(tiers[unit]["room"]), 9)
            ctx.metrics[f"room_us_{unit}"] = round(float(tiers[unit]["room_us"]), 6)
            ctx.metrics[f"exact_vs_binned_{unit}"] = round(float(exact_vs_binned["median"]), 6)
            print(f"  {unit}: exact / binned {_f(exact_vs_binned['median'])}, oracle / binned {_f(vs_binned['median'])}, "
                  f"oracle / exact {_f(vs_exact['median'])}, room {_pct(tiers[unit]['room'])} "
                  f"({tiers[unit]['room_us']:.2f} us per view)")
            if control["fails"]:
                problems.append(_control_problem(unit, control))
        report = {"tiers": tiers, "per_mesh": per_mesh, "room_min": float(CFG["room_min"])}
        path = ctx.stage_dir / "precheck.json"
        path.write_text(json.dumps(report, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED (pre-check): " + "; ".join(problems))
        low = {u: t["room"] for u, t in tiers.items() if not (np.isfinite(t["room"]) and t["room"] >= float(CFG["room_min"]))}
        if low:
            raise Incomplete("pre-check: the room left over the faster GPU baseline (1 - oracle / baseline) is under "
                             f"{100.0 * float(CFG['room_min']):.0f} % in " + ", ".join(f"{u} ({_pct(r)})" for u, r in low.items())
                             + f"; no network or table that writes the lists can pay there (see {_rel(ctx, path)})")
        return {"precheck": _rel(ctx, path), "precheck_runs": runs}
    return Stage("precheck", guarded(fn), "exact, binned and the oracle on the GPU; the room per tier (INCOMPLETE under 2 %)")


def views_stage() -> Stage:
    """Per mesh: seeded training and calibration views on the mesh's far shells (idea 106's draws, this idea's seeds and
    counts) with seeded light offsets, each labelled by the tool (--mode label: the exact lists, uint8)."""
    def fn(ctx: Context):
        src = ctx.out["src"]
        out: Dict[str, Any] = {}
        share = float(CFG["light_offset_share"])
        for mesh in src["order"]:
            centre, radius = _geometry(ctx, mesh)
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            out[mesh] = {}
            for name in ("calibrate", "train"):
                count = int(ctx.p[f"{name}_views"])
                cams = C.split_views(Q106.mesh_seed(int(CFG["view_seeds"][name]), mesh), count, centre,
                                     src["meshes"][mesh]["distances"])
                offs = C.split_offsets(Q106.mesh_seed(int(CFG["offset_seeds"][name]), mesh), count, radius, share)
                cam_csv = Q106.write_cameras(folder / f"{name}_cameras.csv", cams)
                off_csv = Q106.write_offsets(folder / f"{name}_offsets.csv", offs)
                prefix = folder / name
                fc.run([TOOL, "--mode", "label", "--lights", _run106(ctx, src["scene"][mesh]["lights"]), "--cameras", cam_csv,
                        "--offsets", off_csv, "--out", prefix, "--width", W, "--height", H, "--tile", TILE],
                       log=folder / f"{name}_label.log")
                labels = Path(f"{prefix}_labels.bin")
                if not labels.is_file() or labels.stat().st_size != count * TILES * L:
                    raise fc.StepFailed(f"{mesh} {name}: the tool wrote no {labels.name} of {count * TILES * L} bytes")
                out[mesh][name] = {"cameras": _rel(ctx, cam_csv), "offsets": _rel(ctx, off_csv),
                                   "labels": _rel(ctx, labels), "views": count}
            print(f"  {mesh}: {out[mesh]['train']['views']} training and {out[mesh]['calibrate']['views']} calibration "
                  f"views labelled")
        return {"views": out}
    return Stage("views", guarded(fn), "per mesh: seeded training and calibration views, labelled by the tool (exact lists)")


def _inputs(ctx: Context, mesh: str, cameras: Path, offsets: Path) -> np.ndarray:
    """(V, 6) view inputs of a camera and offset file of a mesh (the light ball of a view = the rig centre + its offset)."""
    centre, radius = _geometry(ctx, mesh)
    return C.view_inputs(_csv(cameras, 7), centre[None, :] + _csv(offsets, 3), radius, W, H)


def _split(ctx: Context, mesh: str, name: str) -> Tuple[np.ndarray, np.ndarray]:
    """(view inputs (V, 6), labels (V, tiles, L) uint8) of this run's training or calibration views."""
    info = ctx.out["views"][mesh][name]
    labels = np.fromfile(ctx.root / info["labels"], np.uint8).reshape(int(info["views"]), TILES, L)
    return _inputs(ctx, mesh, ctx.root / info["cameras"], ctx.root / info["offsets"]), labels


def train_stage() -> Stage:
    """Per mesh and seed: the network (8 inputs, one hidden layer, one logit per light) on this run's training views and
    labels, on the GPU (gpu_train.resolve_device: CUDA, or a loud error). The device, its name, the rows and the seconds of
    every network are written to train.json."""
    def fn(ctx: Context):
        import gpu_train  # type: ignore
        device = network_device("train")  # CUDA only (owner rule 2026-11-18)
        uv = C.tile_uv(W, H, TILE)
        nets: Dict[str, Dict[str, Any]] = {}
        for mesh in ctx.out["src"]["order"]:
            folder = ctx.stage_dir / mesh
            folder.mkdir(parents=True, exist_ok=True)
            x, y = _split(ctx, mesh, "train")
            nets[mesh] = {}
            for seed in ctx.p["seeds"]:
                fit = C.train_tile_net(x, uv, y, int(seed), hidden=int(NET["hidden"]), epochs=int(NET["epochs"]),
                                       batch=int(NET["batch"]), learning_rate=float(NET["learning_rate"]),
                                       max_pos_weight=float(NET["max_pos_weight"]), device=device)
                path = C.write_net(folder / f"net_seed{int(seed)}.x153", **fit["net"])
                nets[mesh][str(int(seed))] = {"file": _rel(ctx, path), "sha256": fc.sha256_file(path),
                                              **{k: fit[k] for k in ("device", "device_name", "torch_build", "cpu_fallback",
                                                                     "seconds", "rows", "steps", "first_loss", "final_loss")}}
                print(f"  {mesh} seed {seed}: {fit['rows']} network rows on {fit['device_name']} in {fit['seconds']:.1f} s, "
                      f"loss {fit['first_loss']:.4f} -> {fit['final_loss']:.4f}")
        report = ctx.stage_dir / "train.json"
        report.write_text(json.dumps({"device": device, "net": NET, "nets": nets}, indent=1, default=float), encoding="utf-8")
        return {"nets": nets, "train_report": _rel(ctx, report), "train_device": device["device"]}
    return Stage("train", guarded(fn), "per mesh and seed: the network, trained on the GPU")


def calibrate_stage() -> Stage:
    """Per mesh and seed: the logits of the calibration views, computed on the GPU in large batches and checked against the
    CPU forward on a sample (StepFailed above the tolerance); the logit threshold that drops at most the budget of the
    visible pairs; the trained log-distance range (outside it the tool runs the exact pass)."""
    def fn(ctx: Context):
        import gpu_train  # type: ignore
        device = network_device("calibrate")  # CUDA only (owner rule 2026-11-18)
        uv = C.tile_uv(W, H, TILE)
        out: Dict[str, Any] = {}
        for mesh in ctx.out["src"]["order"]:
            x, y = _split(ctx, mesh, "calibrate")
            visible = y.astype(bool)
            train_x, _ = _split(ctx, mesh, "train")
            lo, hi = C.log_range(train_x[:, 3], float(CFG["range_margin"]))
            entry: Dict[str, Any] = {"range": [lo, hi], "z": {}, "calibration_drop": {}, "candidate_share": {},
                                     "gpu_cpu_max_diff": {}, "seconds": {}}
            sample = np.linspace(0, x.shape[0] - 1, min(int(CFG["check_views"]), x.shape[0])).astype(np.int64)
            for seed in ctx.p["seeds"]:
                s = str(int(seed))
                net = C.read_net(ctx.root / ctx.out["nets"][mesh][s]["file"])
                t0 = C.wall_clock()
                logits = C.gpu_logits(net, x, uv, device, int(CFG["logit_batch_views"]))
                entry["seconds"][s] = C.wall_clock() - t0
                diff = float(np.abs(logits[sample] - C.net_logits(net, x[sample], uv)).max())
                if not diff <= float(CFG["gpu_cpu_logit_tol"]):
                    raise fc.StepFailed(f"{mesh} seed {s}: the GPU logits differ from the CPU forward by {diff:.3g} on "
                                        f"{sample.size} sampled views (limit {CFG['gpu_cpu_logit_tol']})")
                z = C.choose_logit_threshold(logits, visible, float(CFG["budget"]))
                entry["z"][s] = z
                entry["calibration_drop"][s] = C.dropped_share(logits, visible, z)
                entry["candidate_share"][s] = C.candidate_share(logits, z)
                entry["gpu_cpu_max_diff"][s] = diff
            out[mesh] = entry
            print(f"  {mesh}: log r range [{lo:.4f}, {hi:.4f}]; " + ", ".join(
                f"seed {s} z {entry['z'][s]:.4f} (candidates {_pct(entry['candidate_share'][s])}, GPU / CPU diff "
                f"{entry['gpu_cpu_max_diff'][s]:.2g})" for s in entry["z"]))
        return {"calibration": out, "calibrate_device": device["device"], "calibrate_device_name": device["device_name"]}
    return Stage("calibrate", guarded(fn), "per mesh and seed: GPU logits (checked against the CPU), the threshold, the range")


def time_stage() -> Stage:
    """Per mesh: the tool times the exact pass, the binned pass, its A/A twin, the oracle and one network arm per seed in the
    same interleaved rounds, with the profile pass (single calls and the CPU submission)."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        for mesh in ctx.out["src"]["order"]:
            cal = ctx.out["calibration"][mesh]
            lo, hi = cal["range"]
            extra: List[Any] = ["--range", f"{float(lo)!r}:{float(hi)!r}"]
            units = list(BASE_UNITS)
            for seed in ctx.p["seeds"]:
                s = str(int(seed))
                info = ctx.out["nets"][mesh][s]
                path = ctx.root / info["file"]
                extra += ["--net", f"seed{s}={path}:{C.threshold_text(cal['z'][s])}"]
                units.append(_net(seed))
                provenance.append({"mesh": mesh, "model": f"net_seed{s}", "file": info["file"],
                                   "model_sha256": fc.sha256_file(path), "arm": _net(seed), "gated": True})
            timed[mesh] = _timed_run(ctx, mesh, ctx.stage_dir / mesh, extra, units)
            print(f"  {mesh}: {timed[mesh]['views']} views timed for {len(units)} units")
        return {"timed": timed, "prediction_provenance": provenance}
    return Stage("time", guarded(fn), "per mesh: exact, binned, the oracle and the network arms on the GPU, timed")


def verify_stage() -> Stage:
    """The tool against Python on the held-out views (untimed counts): the exact pass's kept pairs against the float64
    reference, each network arm's kept pairs against Python's forward of the same weights at the same threshold, the GPU
    lists against the tool's own CPU forward (ref_diff) and the GPU exact lists against its CPU reference. A share above
    configs verify_kept_tol is StepFailed; the rest is reported."""
    def fn(ctx: Context):
        src = ctx.out["src"]
        uv = C.tile_uv(W, H, TILE)
        tol = float(CFG["verify_kept_tol"])
        out: Dict[str, Any] = {}
        for mesh in src["order"]:
            t = ctx.out["timed"][mesh]
            sc = src["scene"][mesh]
            _, rows = C.read_time_csv(ctx.root / t["lights"])
            cams = _csv(_run106(ctx, sc["held_out"]["cameras"]), 7)
            offs = _csv(_run106(ctx, sc["held_out"]["offsets"]), 3)
            lights = _csv(_run106(ctx, sc["lights"]), 4)
            mask = C.exact_masks(cams, offs, lights, W, H, TILE)
            x = _inputs(ctx, mesh, _run106(ctx, sc["held_out"]["cameras"]), _run106(ctx, sc["held_out"]["offsets"]))
            exact = C.arm_stats(rows, "exact", t["views"])
            want = mask.reshape(t["views"], -1).sum(axis=1)
            entry: Dict[str, Any] = {"exact_kept_diff_share": float(np.abs(exact["kept"] - want).sum()) / max(1.0, float(want.sum())),
                                     "gpu_cpu_diff_pairs": int(t["header"].get("gpu_cpu_diff_pairs", -1)), "nets": {}}
            if entry["exact_kept_diff_share"] > tol:
                raise fc.StepFailed(f"{mesh}: the exact pass's kept pairs differ from Python's by "
                                    f"{_pct(entry['exact_kept_diff_share'])}")
            for seed in ctx.p["seeds"]:
                s = str(int(seed))
                net = C.read_net(ctx.root / ctx.out["nets"][mesh][s]["file"])
                z = float(np.float32(ctx.out["calibration"][mesh]["z"][s]))
                got = C.arm_stats(rows, _net(seed), t["views"])
                served = np.asarray([p == "net" for p in got["path"]], bool)
                kept = ((C.net_logits(net, x, uv) >= z) & mask).reshape(t["views"], -1).sum(axis=1)
                share = float(np.abs(got["kept"] - kept)[served].sum()) / max(1.0, float(kept[served].sum()))
                entry["nets"][s] = {"kept_diff_share": share, "ref_diff_pairs": int(got["ref_diff"].sum()),
                                    "views_served": int(served.sum())}
                if share > tol:
                    raise fc.StepFailed(f"{mesh} seed {s}: the network arm's kept pairs differ from Python's by {_pct(share)}")
            out[mesh] = entry
            print(f"  {mesh}: exact kept differs from Python by {_pct(entry['exact_kept_diff_share'])}, GPU / CPU exact diff "
                  f"pairs {entry['gpu_cpu_diff_pairs']}; " + ", ".join(
                      f"seed {s} kept diff {_pct(v['kept_diff_share'])}, ref diff {v['ref_diff_pairs']}"
                      for s, v in entry["nets"].items()))
        return {"verify": out}
    return Stage("verify", guarded(fn), "the tool's exact lists and network lists against Python's, on the held-out views")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        src = ctx.out["src"]
        order = list(src["order"])
        nets = [_net(s) for s in seeds]
        pairs = TILES * L
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        blocked: List[str] = []
        for mesh in order:
            t = ctx.out["timed"][mesh]
            sums[mesh], stats = _direction_sums(ctx, mesh, t["lights"], t["units"])
            singles = C.read_singles(ctx.root / t["singles"])
            phases = C.read_phases(ctx.root / t["phases_view"])
            exact = stats["exact"]["kept"]
            blocked += [f"{mesh}: {p}" for p in Q106.kept_share_problems(exact, pairs, float(CFG["kept_share_min"]),
                                                                         float(CFG["kept_share_max"]))]
            blocked += [f"{mesh}: {p}" for p in C.undecided_problems({a: stats[a] for a in nets}, stats["exact"])]
            cal = ctx.out["calibration"][mesh]
            per_mesh[mesh] = {
                "tier": src["meshes"][mesh]["tier"], "views": t["views"],
                "us": {u: float(np.mean(stats[u]["median"])) / 1000.0 for u in t["units"]},
                "gpu_us": {u: float(np.mean(stats[u]["gpu"])) / 1000.0 for u in t["units"]},
                "submit_us": {u: C.phase_means(phases, u)["submit_ns"] / 1000.0 for u in t["units"]},
                "single": {u: singles[u] for u in t["units"]},
                "ratio_vs_binned": {u: C.pooled_share(stats[u]["median"], stats["binned"]["median"]) for u in t["units"]},
                "ratio_vs_exact": {u: C.pooled_share(stats[u]["median"], stats["exact"]["median"]) for u in t["units"]},
                "kept_exact": float(np.mean(exact)),
                "net": {a: {"holes": int(stats[a]["missed"].sum()),
                            "hole_share": C.pooled_share(stats[a]["missed"], exact),
                            "kept": float(np.mean(stats[a]["kept"])), "net_share": C.net_share(stats[a]["path"]),
                            "ref_diff_pairs": int(stats[a]["ref_diff"].sum())} for a in nets},
                "calibration": {"z": cal["z"], "candidate_share": cal["candidate_share"],
                                "calibration_drop": cal["calibration_drop"], "range": cal["range"]},
                "train_seconds": {s: ctx.out["nets"][mesh][s]["seconds"] for s in ctx.out["nets"][mesh]},
            }
        draws = _draws(ctx)
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in _tiers(ctx).items():
            control = _control(sums, meshes, draws)
            arms = {m: nets for m in meshes}
            vs_binned = _pooled(sums, arms, meshes, draws, "binned")
            vs_exact = _pooled(sums, arms, meshes, draws, "exact")
            oracle = _pooled(sums, {m: ["oracle"] for m in meshes}, meshes, draws, "binned")
            exact_vs_binned = _pooled(sums, {m: ["exact"] for m in meshes}, meshes, draws, "binned")
            views = sum(per_mesh[m]["views"] for m in meshes)
            share = min(sum(per_mesh[m]["net"][a]["net_share"] * per_mesh[m]["views"] for m in meshes) / views for a in nets)
            hole_share = max(sum(per_mesh[m]["net"][a]["holes"] for m in meshes)
                             / max(1.0, sum(per_mesh[m]["kept_exact"] * per_mesh[m]["views"] for m in meshes)) for a in nets)

            def single(arm_list: List[str], key: str, pick: Any) -> float:
                return float(pick([np.mean([per_mesh[m]["single"][a][key] for m in meshes]) for a in arm_list]))

            decision = {arm: {"p50_ns": single(names, "p50_ns", max), "p95_ns": single(names, "p95_ns", max),
                              "p99_ns": single(names, "p99_ns", max)}
                        for arm, names in (("net", nets), ("binned", ["binned"]), ("exact", ["exact"]), ("oracle", ["oracle"]))}
            gpu_ratio = max(C.pooled_share([per_mesh[m]["gpu_us"][a] for m in meshes],
                                           [per_mesh[m]["gpu_us"]["binned"] for m in meshes]) for a in nets)
            units[unit] = {
                "meshes": meshes, "control": control, "vs_binned": vs_binned, "vs_exact": vs_exact, "oracle": oracle,
                "exact_vs_binned": exact_vs_binned, "net_share": float(share), "hole_share": float(hole_share),
                "decision": decision, "gpu_ratio_vs_binned": float(gpu_ratio),
                "unearned": C.unearned_reasons(decision["net"]["p50_ns"], decision["binned"]["p50_ns"],
                                               decision["exact"]["p50_ns"], float(share), float(CFG["net_share_min"]))}
            for key, value in (("median_ratio_vs_binned", vs_binned["median"]), ("ci_upper_vs_binned", vs_binned["ci_upper"]),
                               ("median_ratio_vs_exact", vs_exact["median"]), ("ci_upper_vs_exact", vs_exact["ci_upper"]),
                               ("oracle_ratio", oracle["median"]), ("exact_vs_binned", exact_vs_binned["median"]),
                               ("net_share", share), ("hole_share", hole_share), ("gpu_ratio_vs_binned", gpu_ratio),
                               ("decision_p50_us", decision["net"]["p50_ns"] / 1000.0),
                               ("decision_p95_us", decision["net"]["p95_ns"] / 1000.0),
                               ("decision_p99_us", decision["net"]["p99_ns"] / 1000.0),
                               ("aa_pooled_ratio", control["median"]), ("aa_pooled_half_width", control["half_width"])):
                ctx.metrics[f"{key}_{unit}"] = round(float(value), 9)
            print(f"  {unit}: network / binned {_f(vs_binned['median'])} (CI upper {_f(vs_binned['ci_upper'])}), network / "
                  f"exact {_f(vs_exact['median'])} (CI upper {_f(vs_exact['ci_upper'])}), holes {_pct(hole_share)}, per "
                  f"decision p50 {_us(decision['net']['p50_ns'])} / p95 {_us(decision['net']['p95_ns'])} / p99 "
                  f"{_us(decision['net']['p99_ns'])} us; A/A {_f(control['median'])} half-width "
                  f"{100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(_control_problem(unit, control))
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: src["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "blocked": blocked, "verify": ctx.out["verify"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if blocked or problems:
            parts = [f"degenerate or unfair run: {'; '.join(blocked)}" if blocked else "", "; ".join(problems)]
            raise Incomplete("BLOCKED: " + " | ".join(p for p in parts if p))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "the A/A control, both ratios, holes, shares, p50 / p95 / p99 per decision, the guards")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        pre = json.loads((ctx.root / ctx.out["precheck"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            values = [u["vs_binned"]["median"], u["vs_binned"]["ci_upper"], u["vs_exact"]["median"], u["vs_exact"]["ci_upper"]]
            if not all(np.isfinite(v) for v in values):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_binned": values[0], "ci_upper_vs_binned": values[1],
                         "median_ratio_vs_exact": values[2], "ci_upper_vs_exact": values[3]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        passed = [r["unit"] for r in rows if GATE_SPEC.unit_passes(r)]
        unearned = [f"{t} ({'; '.join(units[t]['unearned'])})" for t in passed if units[t]["unearned"]]
        decision = f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
        if result.verdict == "PASS" and unearned:
            decision = "Decision: PASS UNEARNED: " + "; ".join(unearned) + "."
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "", decision, "",
                 "## The pre-check: the room over the GPU baselines (before any training)", "",
                 "| tier | exact us | binned us | oracle us | exact / binned | oracle / binned | oracle / exact | room | "
                 "room us | A/A |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, t in pre["tiers"].items():
            m = t["mean_us"]
            lines.append(f"| {unit} | {m['exact']:.2f} | {m['binned']:.2f} | {m['oracle']:.2f} | "
                         f"{_f(t['exact_vs_binned']['median'])} | {_f(t['oracle_vs_binned']['median'])} | "
                         f"{_f(t['oracle_vs_exact']['median'])} | {_pct(t['room'])} | {t['room_us']:.2f} | "
                         f"{_f(t['control']['median'])} |")
        lines += ["", "## The network arm on the GPU against both GPU baselines (the gate; inference inside)", "",
                  "| tier | meshes | network / binned | CI upper | network / exact | CI upper | holes | views served | "
                  "GPU-timer ratio vs binned | A/A | A/A half-width | gate | unearned |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            c = u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(row['median_ratio_vs_binned'])} | "
                         f"{_f(row['ci_upper_vs_binned'])} | {_f(row['median_ratio_vs_exact'])} | "
                         f"{_f(row['ci_upper_vs_exact'])} | {_pct(u['hole_share'])} | {_pct(u['net_share'])} | "
                         f"{_f(u['gpu_ratio_vs_binned'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | {'yes' if u['unearned'] else 'no'} |")
        lines += ["", "## Time per decision (single calls, each followed by glFinish; reported)", "",
                  "| tier | arm | p50 us | p95 us | p99 us |", "|---|---|---:|---:|---:|"]
        for unit, u in units.items():
            for arm, d in u["decision"].items():
                lines.append(f"| {unit} | {arm} | {_us(d['p50_ns'])} | {_us(d['p95_ns'])} | {_us(d['p99_ns'])} |")
        lines += ["", "## Per mesh", ""]
        for m, s in per_mesh.items():
            nets = ", ".join(f"{a} {s['us'][a]:.2f} us (GPU timer {s['gpu_us'][a]:.2f}, submit {s['submit_us'][a]:.2f}; holes "
                             f"{_pct(v['hole_share'])}, served {_pct(v['net_share'])})" for a, v in s["net"].items())
            lines.append(f"- {m} ({s['tier']}): exact {s['us']['exact']:.2f} us, binned {s['us']['binned']:.2f} us, oracle "
                         f"{s['us']['oracle']:.2f} us per view (wall); {nets}; candidates "
                         + ", ".join(f"seed {k} {_pct(v)}" for k, v in s["calibration"]["candidate_share"].items())
                         + "; trained in " + ", ".join(f"{v:.1f} s" for v in s["train_seconds"].values()))
        lines += ["", "## What this does not say", "",
                  "- The shading of the lists is not timed (ideas 106, 140 and 148 do not time it). The network's lists are "
                  "subsets of the exact lists: a hole is a light missing from a tile, a visible error. Holes are counted and "
                  "reported, never a criterion (owner's rule).",
                  "- A gated sample is a batch of calls (configs inner) followed by one glFinish: a throughput reading. The "
                  "time per decision table times single calls, each with its own glFinish; it carries the cost of the "
                  "synchronisation itself, the same for every arm.",
                  "- The camera data of a frame (34 planes, the eye, the offset, 6 view inputs) are built on the CPU and "
                  "uploaded inside every arm's timed call; the network itself never runs on the CPU.",
                  "- The lists are written in fixed slots (128 indices per tile), not compacted; every arm writes the same "
                  "format.",
                  "- One light set of 128 lights per mesh and one 16 x 16 tile grid: no depth slices, no light count sweep.",
                  f"- Quick runs use the quick pair, one seed, fewer views and {CFG['quick_repeats']} timed rounds, and are never "
                  "a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("; PASS UNEARNED in " + "; ".join(unearned) if result.verdict == "PASS" and unearned else "")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def _pinned_digests() -> Dict[str, str]:
    rels = [*CFG["pins"], CFG["tool"], *(f"{r['root140']}/state.json" for r in CFG["source_runs"].values()),
            *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]
    return {rel: _digest(rel) for rel in rels}


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256=_pinned_digests()),
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=C.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"]), train_views=int(CFG["train_views"]),
              calibrate_views=int(CFG["calibrate_views"])),
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"]), train_views=int(CFG["quick_train_views"]),
               calibrate_views=int(CFG["quick_calibrate_views"])),
)

STAGES = [source_stage(), tool_stage(), precheck_stage(), estimate_stage(), views_stage(), train_stage(), calibrate_stage(),
          time_stage(), verify_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

def main() -> None:
    refuse_cpu_training_env()  # owner rule 2026-11-18: refused before any stage
    PIPE.main()


if __name__ == "__main__":
    main()
