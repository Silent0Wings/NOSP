"""
Idea 148 - idea 140's tile light lists, rebuilt against a strong baseline (2026-11-17, owner request). Idea 140 passed its
copied gate, but its learned list loses once the inference is counted (FP32 179 us, INT8 118 us against a 61 us exact build),
its table served 5-18 % of the views, and its baseline was brute force (every light against every tile).

Part A: the strong classical baseline. The tile test is separable (a tile's left and right planes are its column's, its
top and bottom planes its row's), so the binned build tests each light against the 34 boundary planes only and writes each
tile's list from one AND of a column and a row bit set. A pre-check times brute force, the binned build and an oracle (the
finished lists only copied and uploaded) and reports the ROOM left for any table or learned method; under 2 % in any tier
the flow ends INCOMPLETE there.

Part B: a table that covers the views. Key = the quantised camera pose about the light set (5 numbers); value = the
conservative per-tile lists of the cell; a miss falls back to the binned build (the gated arm) or to idea 140's small native
network (the second arm, reported). The gate is the table arm's whole cost (key, lists, miss path, upload) against the
binned build's whole cost, per tier, with no missed pair. Plan: .ignore/implementation/plan_tiled_lights_binned_baseline.md.

Reuse. Idea 140's FINISHED run of the same mode is read, never re-run: its state.json gives idea 106's scene (lights,
cameras, per-view offsets, the held-out split), the tiers and direction ids, and idea 140's small networks and thresholds;
every file read is pinned here. Idea 106's flow is loaded by path for the shared statistics (idea 93's pooled statistic P,
idea 56's draws K, idea 73's CI constants BAR, idea 95's tiers Z, idea 92's renderer and disk checks G).

    source      the pins and idea 140's recorded run, read, not re-run
    tool        this idea's tool at its pin, then --self-check (binned = brute force on random lights, the table rules)
    precheck    per mesh, the tool in --mode time: brute, binned, binned_b, oracle; the room per tier (INCOMPLETE under 2 %)
    time        per mesh: the table (tool --mode fill), then --mode time with the table arm and the second arm
    verify      the tool's table keys against Python's, the profile pass against the gated times (reported)
    score       the A/A control, the gate statistic, the hit rate, memory, list growth, missed pairs, phases, cold calls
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

import binned_core as C  # noqa: E402  (this idea's pure functions)
import flow_common as fc  # type: ignore # noqa: E402
from pipeline import Context, Incomplete, Params, Pipeline, Stage  # type: ignore # noqa: E402

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "tiled_lights_binned_baseline.json").read_text(encoding="utf-8"))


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

GATE = C.GATE
DECLARED = C.DECLARED
GATE_SPEC = C.GATE_SPEC
TIMED_STAGES = ["precheck", "time"]

TOOL = fc.REPO / CFG["tool"]
W, H, TILE = int(CFG["image"]["width"]), int(CFG["image"]["height"]), int(CFG["image"]["tile"])
BASE_UNITS = ["binned", "binned_b", "oracle"]


def _net(seed: Any) -> str:
    return f"table_net_seed{int(seed)}"  # the second arm's unit of one seed (the tool's name for --net seedS=...)


def _f(v: Any) -> str:
    return f"{v:.4f}" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


def _pct(v: Any) -> str:
    return f"{100.0 * v:.2f} %" if isinstance(v, (int, float)) and np.isfinite(v) else "n/a"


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


def _run140(ctx: Context, rel: str) -> Path:
    return fc.REPO / CFG["source_runs"][ctx.mode]["root140"] / rel


def _geometry(ctx: Context, mesh: str) -> Tuple[np.ndarray, float]:
    src = ctx.out["src"]
    return np.asarray(src["meshes"][mesh]["rig_centre"], np.float64), float(src["scene"][mesh]["region_radius"])


def _views(ctx: Context, mesh: str, split: str) -> Tuple[np.ndarray, np.ndarray]:
    """(cameras (V, 7), ball centres (V, 3)) of one split of a mesh: the light set centre of a view is the rig centre moved
    by the view's offset."""
    sc = ctx.out["src"]["scene"][mesh][split]
    cams = _csv(_run106(ctx, sc["cameras"]), 7)
    offs = _csv(_run106(ctx, sc["offsets"]), 3)
    centre, _ = _geometry(ctx, mesh)
    return cams, centre[None, :] + offs


def _table_cfg(ctx: Context) -> Dict[str, Any]:
    return CFG["quick_table"] if ctx.mode == "quick" else CFG["table"]


# -- stages ---------------------------------------------------------------------------------------------------------

def _source_files(ctx: Context, src: Dict[str, Any], nets: Dict[str, Any]) -> List[str]:
    """Every file of the recorded runs this flow reads, relative to the repository."""
    run = CFG["source_runs"][ctx.mode]
    files: List[str] = []
    for mesh in src["order"]:
        sc = src["scene"][mesh]
        rels = [sc["lights"]] + [sc[s][k] for s in ("train", "held_out") for k in ("cameras", "offsets")]
        files += [f"{run['root106']}/{r}" for r in rels]
        files += [f"{run['root140']}/{nets[mesh][str(int(s))]['mlp']}" for s in ctx.p["seeds"]]
    return files


def source_stage() -> Stage:
    """Idea 140's finished run of the same mode, read: its state.json (idea 106's scene, tiers and direction ids as idea
    140 recorded them; idea 140's small networks, thresholds and trained range) and every file used here, pinned. Empty pins
    end INCOMPLETE and write pins_needed.json (the current digests) for the main session; a changed pinned file is
    StepFailed."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root140']}/state.json"
        state_path = fc.REPO / state_rel
        if not state_path.is_file():
            raise Incomplete(f"idea 140's {ctx.mode} run has no state.json ({state_rel})")
        stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        missing = [s for s in ("source", "export", "calibrate") if s not in stages]
        if missing:
            raise Incomplete(f"idea 140's {ctx.mode} run lacks its stages {missing}")
        src = stages["source"]["outputs"]["src"]
        models = stages["export"]["outputs"]["models"]
        calibration = stages["calibrate"]["outputs"]["calibration"]
        seeds = [int(s) for s in ctx.p["seeds"]]
        if sorted(src["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 140 has {sorted(src['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        nets: Dict[str, Any] = {}
        for mesh in src["order"]:
            nets[mesh] = {}
            for s in seeds:
                info = models[mesh].get(str(s), {}).get("small")
                z = calibration[mesh]["z"].get(f"small_seed{s}")
                if not info or not info.get("mlp") or z is None:
                    raise fc.StepFailed(f"idea 140's run has no small network of {mesh} seed {s}")
                nets[mesh][str(s)] = {"mlp": info["mlp"], "z": float(z)}
        files = _source_files(ctx, src, nets)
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
        return {"src": src, "nets": nets, "net_range": {m: list(calibration[m]["range"]) for m in src["order"]}}
    return Stage("source", guarded(fn), "the pins and idea 140's recorded run (idea 106's scene, the small networks), read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/148_tiled_lights_binned_baseline/cpp/"
                             f"build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/tiled_lights_binned_baseline.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check")


def _time_args(ctx: Context, mesh: str, prefix: Path) -> List[Any]:
    sc = ctx.out["src"]["scene"][mesh]
    centre, radius = _geometry(ctx, mesh)
    args: List[Any] = [
        TOOL, "--mode", "time", "--lights", _run106(ctx, sc["lights"]), "--cameras", _run106(ctx, sc["held_out"]["cameras"]),
        "--offsets", _run106(ctx, sc["held_out"]["offsets"]), "--centre", ",".join(repr(float(c)) for c in centre),
        "--region-radius", repr(radius), "--width", W, "--height", H, "--tile", TILE, "--out", prefix,
        "--warmup", int(CFG["warmup"]), "--repeats", ctx.p["repeats"], "--inner", int(CFG["inner"]),
        "--profile-reps", int(CFG["profile_reps"]), "--order-seed", int(CFG["order_seed"]), "--upload", str(CFG["upload"])]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    return args


def _timed_run(ctx: Context, mesh: str, folder: Path, extra: List[Any], units: List[str]) -> Dict[str, Any]:
    """One --mode time run of the tool for a mesh, read and checked (power, renderer, header, one row per view and unit)."""
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}")
    folder.mkdir(parents=True, exist_ok=True)
    proc = fc.run([str(a) for a in [*_time_args(ctx, mesh, folder / "run"), *extra]], log=folder / "tool.log",
                  ok_codes=(0, 3))
    if proc.returncode == 3:
        raise Incomplete(f"{mesh}: the tool reports no AC power; plug in and re-run")
    lights_path = folder / "run_lights.csv"
    if not lights_path.is_file():
        raise fc.StepFailed(f"{mesh}: the tool wrote no {lights_path.name} (exit {proc.returncode})")
    header, rows = C.read_time_csv(lights_path)
    problem = G.renderer_problem(header, CFG["renderer_required"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}; the verdict is INCOMPLETE (BLOCKED), the GPU must be the RTX 3080")
    problems = C.header_problems(header, order_seed=int(CFG["order_seed"]), warmup=int(CFG["warmup"]),
                                 repeats=ctx.p["repeats"], inner=int(CFG["inner"]), profile_reps=int(CFG["profile_reps"]),
                                 upload=str(CFG["upload"]), allow_battery=bool(CFG["allow_battery"]))
    views = int(ctx.out["src"]["scene"][mesh]["held_out"]["views"])
    problems += C.rows_problems(rows, views, units)
    if problems:
        raise fc.StepFailed(f"{mesh}: run_lights.csv: " + "; ".join(problems))
    return {"lights": _rel(ctx, lights_path), "phases_view": _rel(ctx, folder / "run_phases_view.csv"),
            "header": dict(header), "units": units, "views": views}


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
            base: str = "binned") -> Dict[str, Any]:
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
    """Part A's pre-check: per mesh, brute force (idea 140's baseline: idea 106's per-tile test of every light), the binned
    build, its A/A twin and the oracle (the finished lists only copied and uploaded), on the held-out views, in the same
    interleaved rounds. Per tier: brute / binned, oracle / binned and the ROOM = 1 - oracle / binned, in % and in time. A
    failed A/A control or a room under the limit in any tier ends the flow INCOMPLETE with that reading."""
    def fn(ctx: Context):
        units = ["brute", *BASE_UNITS]
        runs: Dict[str, Any] = {}
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        for mesh in ctx.out["src"]["order"]:
            runs[mesh] = _timed_run(ctx, mesh, ctx.stage_dir / mesh, [], units)
            sums[mesh], stats = _direction_sums(ctx, mesh, runs[mesh]["lights"], units)
            per_mesh[mesh] = {u + "_us": float(np.mean(stats[u]["median"])) / 1000.0 for u in units}
            per_mesh[mesh]["kept_pairs"] = float(np.mean(stats["binned"]["kept"]))
            per_mesh[mesh]["x106_diff_pairs"] = int(runs[mesh]["header"].get("x106_diff_pairs", -1))
            print(f"  {mesh}: brute {per_mesh[mesh]['brute_us']:.2f} us, binned {per_mesh[mesh]['binned_us']:.2f} us, "
                  f"oracle {per_mesh[mesh]['oracle_us']:.2f} us per view")
        draws = _draws(ctx)
        tiers: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in _tiers(ctx).items():
            control = _control(sums, meshes, draws)
            oracle = _pooled(sums, {m: ["oracle"] for m in meshes}, meshes, draws)
            brute = _pooled(sums, {m: ["brute"] for m in meshes}, meshes, draws)
            binned_us = float(np.mean([per_mesh[m]["binned_us"] for m in meshes]))
            oracle_us = float(np.mean([per_mesh[m]["oracle_us"] for m in meshes]))
            tiers[unit] = {"meshes": meshes, "control": control, "oracle_vs_binned": oracle, "brute_vs_binned": brute,
                           "room": C.room(oracle["median"]), "room_low": C.room(oracle["ci_upper"]),
                           "room_us": binned_us - oracle_us, "binned_us": binned_us, "oracle_us": oracle_us,
                           "brute_us": float(np.mean([per_mesh[m]["brute_us"] for m in meshes]))}
            ctx.metrics[f"room_{unit}"] = round(float(tiers[unit]["room"]), 9)
            ctx.metrics[f"room_us_{unit}"] = round(float(tiers[unit]["room_us"]), 6)
            ctx.metrics[f"brute_vs_binned_{unit}"] = round(float(brute["median"]), 6)
            print(f"  {unit}: brute / binned {_f(brute['median'])}, oracle / binned {_f(oracle['median'])}, room "
                  f"{_pct(tiers[unit]['room'])} ({tiers[unit]['room_us']:.2f} us of {binned_us:.2f} us per view)")
            if control["fails"]:
                problems.append(_control_problem(unit, control))
        report = {"tiers": tiers, "per_mesh": per_mesh, "room_min": float(CFG["room_min"])}
        path = ctx.stage_dir / "precheck.json"
        path.write_text(json.dumps(report, indent=1, default=float), encoding="utf-8")
        if problems:
            raise Incomplete("BLOCKED (pre-check): " + "; ".join(problems))
        low = {u: t["room"] for u, t in tiers.items() if not (np.isfinite(t["room"]) and t["room"] >= float(CFG["room_min"]))}
        if low:
            raise Incomplete("pre-check: the room left over the binned baseline (1 - oracle / binned) is under "
                             f"{100.0 * float(CFG['room_min']):.0f} % in " + ", ".join(f"{u} ({_pct(r)})" for u, r in low.items())
                             + f"; no table or learned list can pay there (see {_rel(ctx, path)})")
        return {"precheck": _rel(ctx, path), "precheck_runs": runs}
    return Stage("precheck", guarded(fn), "brute force, the binned build and the oracle; the room per tier (INCOMPLETE under 2 %)")


def _fill(ctx: Context, mesh: str, folder: Path) -> Tuple[Path, Dict[str, Any]]:
    """Part B's table of one mesh: its ranges from the mesh's training views, then the tool in --mode fill. A table over the
    memory limit ends the flow INCOMPLETE."""
    tc = _table_cfg(ctx)
    sc = ctx.out["src"]["scene"][mesh]
    centre, radius = _geometry(ctx, mesh)
    cams, balls = _views(ctx, mesh, "train")
    rng = C.view_ranges(cams, balls, radius, float(tc["log_margin"]), float(tc["shift_margin"]))
    fovy = float(ctx.out["src"]["meshes"][mesh]["fovy"])
    spec = {"per_side": int(tc["per_side"]), "bands": int(tc["bands"]), "angle_cells": int(tc["angle_cells"]), "fovy": fovy,
            **rng}
    folder.mkdir(parents=True, exist_ok=True)
    table = folder / "pose_table.bin"
    args = [TOOL, "--mode", "fill", "--lights", _run106(ctx, sc["lights"]), "--centre", ",".join(repr(float(c)) for c in centre),
            "--region-radius", repr(radius), "--width", W, "--height", H, "--tile", TILE, "--fovy", repr(fovy),
            "--per-side", spec["per_side"], "--bands", spec["bands"], "--angle-cells", spec["angle_cells"],
            "--lo", repr(spec["lo"]), "--hi", repr(spec["hi"]), "--amax", repr(spec["amax"]),
            "--samples", int(tc["samples_per_axis"]), "--margin-scale", repr(float(tc["margin_scale"])),
            "--abs-eps", repr(float(tc["abs_eps"])), "--cap-y", repr(float(tc["cap_y_max"])), "--max-mb", int(tc["max_mb"]),
            "--out", table]
    proc = fc.run([str(a) for a in args], log=folder / "fill.log", ok_codes=(0, 5))
    stats = C.read_fill_stats(Path(str(table) + ".stats"))
    if proc.returncode == 5 or stats["too_large"]:
        raise Incomplete(f"BLOCKED: {mesh}: the table of {C.cell_count(spec['per_side'], spec['bands'], spec['angle_cells'])} "
                         f"cells passes its memory limit of {int(tc['max_mb'])} MB (configs table.max_mb)")
    return table, {"spec": spec, "stats": stats, "sha256": fc.sha256_file(table)}


def time_stage() -> Stage:
    """Per mesh: the table is filled (untimed build, its seconds recorded), then the tool times the binned build, its A/A
    twin, the oracle, the table arm and the second arm (one unit per seed of idea 140's small network) in the same
    interleaved rounds, with the profile pass. The table file is deleted after the mesh unless configs keep_table_files."""
    def fn(ctx: Context):
        timed: Dict[str, Any] = {}
        tables: Dict[str, Any] = {}
        provenance: List[Dict[str, Any]] = []
        for mesh in ctx.out["src"]["order"]:
            folder = ctx.stage_dir / mesh
            table, info = _fill(ctx, mesh, folder)
            extra: List[Any] = ["--skip-brute", "--table", table]
            units = [*BASE_UNITS, "table"]
            lo, hi = ctx.out["net_range"][mesh]
            extra += ["--range", f"{float(lo)!r}:{float(hi)!r}"]
            for seed in ctx.p["seeds"]:
                net = ctx.out["nets"][mesh][str(int(seed))]
                path = _run140(ctx, net["mlp"])
                extra += ["--net", f"seed{int(seed)}={path}:{float(np.float32(net['z']))!r}"]
                units.append(_net(seed))
                provenance.append({"mesh": mesh, "model": f"small_seed{int(seed)}", "file": Path(path).relative_to(fc.REPO).as_posix(),
                                   "model_sha256": fc.sha256_file(path), "arm": _net(seed), "gated": False})
            timed[mesh] = _timed_run(ctx, mesh, folder, extra, units)
            tables[mesh] = info
            if not CFG["keep_table_files"]:
                table.unlink()
            st = info["stats"]
            print(f"  {mesh}: table {int(st['filled'])} of {int(st['cells'])} cells, {st['bytes'] / 1048576.0:.1f} MB, filled "
                  f"in {st['seconds']:.1f} s; {timed[mesh]['views']} views timed for {len(units)} units")
        return {"timed": timed, "tables": tables, "prediction_provenance": provenance}
    return Stage("time", guarded(fn), "per mesh: the table (fill), then the binned build, the oracle and the table arms, timed")


def verify_stage() -> Stage:
    """The tool against Python: its table key of every held-out view against binned_core.pose_key (a mismatch share above
    configs key_mismatch_max is StepFailed; cell-border ties are reported), and the profile pass against the gated times
    (phase sum / gated median per unit, reported)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in ctx.out["src"]["order"]:
            t = ctx.out["timed"][mesh]
            _, rows = C.read_time_csv(ctx.root / t["lights"])
            _, radius = _geometry(ctx, mesh)
            cams, balls = _views(ctx, mesh, "held_out")
            want = C.pose_key(cams, balls, radius, ctx.out["tables"][mesh]["spec"])
            got = C.arm_stats(rows, "table", t["views"])["key"]
            mismatch = int((got != want).sum())
            if mismatch > float(CFG["key_mismatch_max"]) * t["views"]:
                raise fc.StepFailed(f"{mesh}: the tool's table key differs from Python's on {mismatch} of {t['views']} views")
            phases = C.read_phases(ctx.root / t["phases_view"])
            ratio = {}
            for u in t["units"]:
                gated = float(np.mean(C.arm_stats(rows, u, t["views"])["median"]))
                ratio[u] = C.phase_means(phases, u)["total_ns"] / gated if gated > 0.0 else float("nan")
            out[mesh] = {"key_mismatches": mismatch, "profile_over_gated": ratio,
                         "x106_diff_pairs": int(t["header"].get("x106_diff_pairs", -1))}
            print(f"  {mesh}: key mismatches {mismatch}, pairs differing from idea 106's own frusta "
                  f"{out[mesh]['x106_diff_pairs']}")
        return {"verify": out}
    return Stage("verify", guarded(fn), "the tool's table keys against Python's; the profile pass against the gated times")


def score_stage() -> Stage:
    def fn(ctx: Context):
        seeds = [int(s) for s in ctx.p["seeds"]]
        src = ctx.out["src"]
        order = list(src["order"])
        nets = [_net(s) for s in seeds]
        pairs = (W // TILE) * (H // TILE) * C.LIGHTS
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        blocked: List[str] = []
        for mesh in order:
            t = ctx.out["timed"][mesh]
            sums[mesh], stats = _direction_sums(ctx, mesh, t["lights"], t["units"])
            phases = C.read_phases(ctx.root / t["phases_view"])
            exact = stats["binned"]["kept"]
            blocked += [f"{mesh}: {p}" for p in C.Q106.kept_share_problems(exact, pairs, float(CFG["kept_share_min"]),
                                                                           float(CFG["kept_share_max"]))]
            means = {u: C.phase_means(phases, u) for u in t["units"]}
            info = ctx.out["tables"][mesh]
            per_mesh[mesh] = {
                "tier": src["meshes"][mesh]["tier"], "views": t["views"],
                "us": {u: float(np.mean(stats[u]["median"])) / 1000.0 for u in t["units"]},
                "ratio_vs_binned": {u: C.pooled_share(stats[u]["median"], stats["binned"]["median"]) for u in t["units"]},
                "kept_exact": float(np.mean(exact)), "kept_table": float(np.mean(stats["table"]["kept"])),
                "growth": C.growth(stats["table"]["kept"], exact),
                "missed_pairs": int(stats["table"]["missed"].sum()),
                "hit_share": C.hit_share(stats["table"]["path"]),
                "upload_bytes": {u: float(np.mean(stats[u]["bytes"])) for u in ("binned", "table")},
                "cold_ratio": C.pooled_share([means["table"]["cold_ns"]], [means["binned"]["single_ns"]]),
                "single_ns": {u: means[u]["single_ns"] for u in t["units"]}, "cold_ns_table": means["table"]["cold_ns"],
                "phases_ns": {u: {k: means[u][k] for k in ("lookup_ns", "build_ns", "upload_ns", "total_ns")} for u in t["units"]},
                "net": {a: {"missed_pairs": int(stats[a]["missed"].sum()), "net_share": float(np.mean([p == "net" for p in stats[a]["path"]])),
                            "table_share": C.hit_share(stats[a]["path"])} for a in nets},
                "table": {"spec": info["spec"], "cells": int(info["stats"]["cells"]), "filled": int(info["stats"]["filled"]),
                          "bytes": int(info["stats"]["bytes"]), "fill_seconds": float(info["stats"]["seconds"]),
                          "growth_radius_mean": float(info["stats"]["delta_mean"]),
                          "growth_radius_max": float(info["stats"]["delta_max"]), "sha256": info["sha256"]},
            }
        draws = _draws(ctx)
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for unit, meshes in _tiers(ctx).items():
            control = _control(sums, meshes, draws)
            gate = _pooled(sums, {m: ["table"] for m in meshes}, meshes, draws)
            second = _pooled(sums, {m: nets for m in meshes}, meshes, draws)
            oracle = _pooled(sums, {m: ["oracle"] for m in meshes}, meshes, draws)
            views = sum(per_mesh[m]["views"] for m in meshes)
            hit = sum(per_mesh[m]["hit_share"] * per_mesh[m]["views"] for m in meshes) / views
            grow = (sum(per_mesh[m]["kept_table"] * per_mesh[m]["views"] for m in meshes)
                    / sum(per_mesh[m]["kept_exact"] * per_mesh[m]["views"] for m in meshes) - 1.0)
            cold = (sum(per_mesh[m]["cold_ns_table"] * per_mesh[m]["views"] for m in meshes)
                    / sum(per_mesh[m]["single_ns"]["binned"] * per_mesh[m]["views"] for m in meshes))
            units[unit] = {
                "meshes": meshes, "control": control, "gate": gate, "second_arm": second, "oracle": oracle,
                "missed_pairs": int(sum(per_mesh[m]["missed_pairs"] for m in meshes)),
                "missed_pairs_second_arm": int(sum(v["missed_pairs"] for m in meshes for v in per_mesh[m]["net"].values())),
                "hit_share": float(hit), "growth": float(grow), "cold_ratio": float(cold),
                "table_mb": float(np.mean([per_mesh[m]["table"]["bytes"] for m in meshes])) / 1048576.0,
                "unearned": C.unearned_reasons(float(grow), float(cold), float(CFG["growth_unearned_max"]))}
            for key, value in (("median_ratio_vs_binned", gate["median"]), ("ci_upper_vs_binned", gate["ci_upper"]),
                               ("second_arm_ratio", second["median"]), ("oracle_ratio", oracle["median"]),
                               ("hit_share", hit), ("list_growth", grow), ("cold_ratio", cold),
                               ("table_mb", units[unit]["table_mb"]), ("aa_pooled_ratio", control["median"]),
                               ("aa_pooled_half_width", control["half_width"])):
                ctx.metrics[f"{key}_{unit}"] = round(float(value), 9)
            ctx.metrics[f"missed_pairs_{unit}"] = units[unit]["missed_pairs"]
            print(f"  {unit}: table / binned {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), hits {_pct(hit)}, missed "
                  f"{units[unit]['missed_pairs']}, lists +{_pct(grow)}, table {units[unit]['table_mb']:.1f} MB, cold "
                  f"{_f(cold)}; A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(_control_problem(unit, control))
            if not (np.isfinite(hit) and hit >= float(CFG["hit_share_min"])):
                problems.append(f"{unit}: the table serves {_pct(hit)} of the held-out views, under "
                                f"{100.0 * float(CFG['hit_share_min']):.0f} % (it does not cover the views)")
        if ctx.mode == "full":
            problems += Z.tier_shortfalls({m: src["meshes"][m]["tier"] for m in order}, order)
        out = {"units": units, "per_mesh": per_mesh, "blocked": blocked, "verify": ctx.out["verify"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if blocked or problems:
            parts = [f"degenerate or unfair run: {'; '.join(blocked)}" if blocked else "", "; ".join(problems)]
            raise Incomplete("BLOCKED: " + " | ".join(p for p in parts if p))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "the A/A control, the gate statistic, hits, memory, growth, missed pairs, cold calls")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        pre = json.loads((ctx.root / ctx.out["precheck"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for unit, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{unit}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": unit, "median_ratio_vs_binned": u["gate"]["median"],
                         "ci_upper_vs_binned": u["gate"]["ci_upper"], "missed_pairs": u["missed_pairs"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        passed = [r["unit"] for r in rows if GATE_SPEC.unit_passes(r)]
        unearned = [f"{t} ({'; '.join(units[t]['unearned'])})" for t in passed if units[t]["unearned"]]
        decision = f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
        if result.verdict == "PASS" and unearned:
            decision = "Decision: PASS UNEARNED: " + "; ".join(unearned) + "."
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "", decision, "",
                 "## Part A: the room over the binned baseline (pre-check)", "",
                 "| tier | brute us | binned us | oracle us | brute / binned | oracle / binned | room | room us | A/A |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for unit, t in pre["tiers"].items():
            lines.append(f"| {unit} | {t['brute_us']:.2f} | {t['binned_us']:.2f} | {t['oracle_us']:.2f} | "
                         f"{_f(t['brute_vs_binned']['median'])} | {_f(t['oracle_vs_binned']['median'])} | {_pct(t['room'])} | "
                         f"{t['room_us']:.2f} | {_f(t['control']['median'])} |")
        lines += ["", "## Part B: the table arm against the binned build (the gate)", "",
                  "| tier | meshes | table / binned | CI lower | CI upper | missed pairs | hits | list growth | table MB | "
                  "cold / binned | A/A | A/A half-width | gate | unearned |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | {_f(g['ci_upper'])} | "
                         f"{u['missed_pairs']} | {_pct(u['hit_share'])} | {_pct(u['growth'])} | {u['table_mb']:.1f} | "
                         f"{_f(u['cold_ratio'])} | {_f(c['median'])} | {100.0 * c['half_width']:.3f} % | "
                         f"{'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | {'yes' if u['unearned'] else 'no'} |")
        lines += ["", "## The second arm (a miss runs idea 140's small native network; reported, never gated)", "",
                  "| tier | second arm / binned (worst seed) | CI upper | missed pairs (not conservative) | oracle / binned |",
                  "|---|---:|---:|---:|---:|"]
        for unit, u in units.items():
            lines.append(f"| {unit} | {_f(u['second_arm']['median'])} | {_f(u['second_arm']['ci_upper'])} | "
                         f"{u['missed_pairs_second_arm']} | {_f(u['oracle']['median'])} |")
        lines += ["", "## Per mesh", ""]
        for m, s in per_mesh.items():
            ph = s["phases_ns"]
            lines.append(
                f"- {m} ({s['tier']}): binned {s['us']['binned']:.2f} us, table {s['us']['table']:.2f} us, oracle "
                f"{s['us']['oracle']:.2f} us per view; table hits {_pct(s['hit_share'])}, missed {s['missed_pairs']}, lists "
                f"+{_pct(s['growth'])}; table {s['table']['filled']} of {s['table']['cells']} cells, "
                f"{s['table']['bytes'] / 1048576.0:.1f} MB, filled in {s['table']['fill_seconds']:.1f} s, radius growth mean "
                f"{s['table']['growth_radius_mean']:.3f} R; phases binned build {ph['binned']['build_ns']:.0f} ns + upload "
                f"{ph['binned']['upload_ns']:.0f} ns, table key {ph['table']['lookup_ns']:.0f} ns + lists "
                f"{ph['table']['build_ns']:.0f} ns + upload {ph['table']['upload_ns']:.0f} ns; second arm network share "
                + ", ".join(f"{a} {_pct(v['net_share'])}" for a, v in s["net"].items()))
        lines += ["", "## What this does not say", "",
                  "- The shading of the lists is not timed (idea 140 did not time it). The table lists are supersets of the "
                  "exact lists: their extra pairs cost shading time that this gate does not see (the 'list growth' column, "
                  "and the unearned rule above 10 %).",
                  "- A gated sample repeats one view's call (configs inner); the table cell stays in the CPU cache, a real "
                  "frame calls once. The 'cold / binned' column times single calls with the cell evicted first.",
                  "- The upload is the CPU time of two glBufferSubData calls; the GPU side is not waited for.",
                  "- The brute-force unit has its tile frusta built outside the timed call (as in ideas 106 and 140); the "
                  "binned build's boundary planes are built inside it.",
                  "- The table is conservative by its lattice bound and by the count on these held-out views, not by a proof "
                  "over every pose of a cell.",
                  "- No depth bins: idea 106's tile test has no near or far plane, so a clustered (depth-sliced) baseline is "
                  "not built.",
                  f"- Quick runs use the quick pair, one seed, a small table and {CFG['quick_repeats']} timed rounds, and are "
                  "never a verdict.", ""]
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
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    quick=dict(mesh_names=Z.group_names(quick=True), units=Z.group_names(quick=True), expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), precheck_stage(), time_stage(), verify_stage(), score_stage(), summary_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
