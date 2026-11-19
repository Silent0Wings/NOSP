"""
Idea 164 - idea 148 (tile light lists, binned baseline, a pose table) with a WIDE table (2026-11-18, owner's order of the
pre-check: the table's cube range lifted to 1.0 so the poles and the views above the old cap are built).

Part A: the binned build (boundary planes, column and row bit sets) is the gated baseline. Part B: a camera-pose table of
conservative per-tile lists, 12 x 6 x 6 cells per cube face style key (the method, layout `wide`), with 16 x 4 x 4 and idea
148's own narrow layout reported beside it; a miss runs the binned build. Every arm runs the same per-tile light loop
after its lists (the timed cost of longer lists), and the hand-off upload. NO network anywhere in this idea.

Reuse. Idea 140's FINISHED run is read for the scene only (its state.json gives idea 106's scene: lights, cameras, per-view
offsets, the held-out split, and idea 96's meshes and tiers); every file read is pinned in configs/. Idea 106's flow is
loaded by path for the shared statistics (idea 93's pooled statistic, idea 56's draws, idea 73's CI constants, idea 95's
tiers, idea 92's renderer and disk checks).

    source      the pins and the scene of idea 140's recorded run, read, not re-run; quick mode takes one tier mesh (T100k_1)
    tool        this idea's tool at its pin, then --self-check (binned = brute force; the table rules, poles included)
    guard       full mode only: the quick run's estimate (quick/estimate.json) must exist and be at most 3 hours, else STOP
    time        per mesh: the three layouts filled (tool --mode fill, memory checked), then the tool in --mode time per seed
    verify      the tool's table keys against Python's (the method's layout)
    score       per mesh its worst of the 3 seeds; per tier the A/A control, the gate statistic, hits, missed pairs, growth,
                the reported layouts, the oracle, cold calls, memory
    summary     the gate (GateSpec, one row per tier) and gate_summary.md
    estimate    quick mode: the full run's minutes, scaled from this quick run, written to quick/estimate.json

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

CFG: Dict[str, Any] = json.loads((IDEA / "configs" / "tiled_wide_pose_table.json").read_text(encoding="utf-8"))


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

TOOL = fc.REPO / CFG["tool"]
W, H, TILE = int(CFG["image"]["width"]), int(CFG["image"]["height"]), int(CFG["image"]["tile"])
METHOD = "wide"                                   # the gated layout (its unit is table_wide)
LAYOUT_NAMES = ("wide", "16x4x4", "narrow148")    # the tool's table names; the method first
CONFIG_LAYOUT = {"wide": "table", "16x4x4": "table_16x4x4", "narrow148": "table_narrow148"}
UNIT_OF = {name: f"table_{name}" for name in LAYOUT_NAMES}
UNITS = ["binned", "binned_b", "oracle", *(UNIT_OF[n] for n in LAYOUT_NAMES)]
ESTIMATE_FILE = "estimate.json"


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
    return fc.REPO / CFG["source_runs"][ctx.mode]["idea106_root"] / rel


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


def _meshes(ctx: Context) -> List[str]:
    """The meshes of this mode: all of idea 96's merged meshes in full mode, the one quick mesh in quick mode."""
    order = list(ctx.out["src"]["order"])
    if ctx.mode == "quick":
        if CFG["quick_mesh"] not in order:
            raise fc.StepFailed(f"the quick mesh {CFG['quick_mesh']} is not in idea 140's run")
        return [CFG["quick_mesh"]]
    return order


def _seeds(ctx: Context) -> List[int]:
    return [int(s) for s in ctx.p["seeds"]]


# -- stages -----------------------------------------------------------------------------------------------------------

def source_stage() -> Stage:
    """Idea 140's finished run of the same mode, read for the scene only: its state.json (idea 106's scene, the tiers, the
    direction ids) and every file used here, pinned. Empty pins end INCOMPLETE and write pins_needed.json for the main
    session; a changed pinned file is StepFailed."""
    def fn(ctx: Context):
        run = CFG["source_runs"][ctx.mode]
        state_rel = f"{run['root']}/state.json"
        state_path = fc.REPO / state_rel
        if not state_path.is_file():
            raise Incomplete(f"idea 140's {ctx.mode} run has no state.json ({state_rel})")
        stages = json.loads(state_path.read_text(encoding="utf-8"))["stages"]
        if "source" not in stages:
            raise Incomplete(f"idea 140's {ctx.mode} run lacks its source stage")
        src = stages["source"]["outputs"]["src"]
        if sorted(src["order"]) != sorted(ctx.p["mesh_names"]):
            raise fc.StepFailed(f"idea 140 has {sorted(src['order'])}, expected {sorted(ctx.p['mesh_names'])}")
        files = [f"{run['idea106_root']}/{src['scene'][m][k][f]}" for m in src["order"]
                 for k in ("train", "held_out") for f in ("cameras", "offsets")]
        files += [f"{run['idea106_root']}/{src['scene'][m]['lights']}" for m in src["order"]]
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
        print(f"  idea 140's {ctx.mode} run: {len(src['order'])} meshes, scene only, {len(files)} pinned files read")
        return {"src": src}
    return Stage("source", guarded(fn), "the pins and the scene of idea 140's recorded run (idea 106's files), read")


def tool_stage() -> Stage:
    def fn(ctx: Context):
        if not TOOL.is_file():
            raise Incomplete(f"{CFG['tool']} is not built; build it with playground/164_tiled_lights_wide_pose_table/cpp/"
                             f"build_tool.bat")
        if not CFG["tool_sha256"]:
            raise Incomplete(f"configs/tiled_wide_pose_table.json tool_sha256 is empty; pin {CFG['tool']} "
                             f"({fc.sha256_file(TOOL)})")
        if fc.sha256_file(TOOL) != CFG["tool_sha256"]:
            raise fc.StepFailed(f"{CFG['tool']} is {fc.sha256_file(TOOL)}, pinned {CFG['tool_sha256']}")
        log = ctx.stage_dir / "self_check.log"
        fc.run([TOOL, "--self-check"], log=log)
        return {"tool": CFG["tool"], "self_check_log": _rel(ctx, log)}
    return Stage("tool", guarded(fn), "this idea's tool at its pin, then its --self-check (poles included)")


def guard_stage() -> Stage:
    """Full mode: the full run starts only from a completed quick run whose estimate is at most the limit. A missing
    estimate or one over 3 hours stops the run here, loudly (owner, 2026-11-18). Quick mode: nothing to check."""
    def fn(ctx: Context):
        if ctx.mode == "quick":
            return {"guard": "quick mode: the estimate is written by the last stage"}
        path = fc.output_root(IDEA, "quick") / ESTIMATE_FILE
        if not path.is_file():
            raise Incomplete("NO COMPLETED QUICK RUN: the full run is not started (run the quick mode first, it writes "
                             f"{ESTIMATE_FILE})")
        est = json.loads(path.read_text(encoding="utf-8"))
        problem = C.estimate_problem(float(est["minutes"]), float(CFG["estimate_limit_min"]))
        if problem:
            print("!" * 78)
            print("!! " + problem)
            print("!" * 78)
            raise Incomplete(problem)
        print(f"  full run estimate {float(est['minutes']):.0f} minutes (limit {float(CFG['estimate_limit_min']):.0f}); "
              f"a run passing {100.0 * float(CFG['estimate_stop_share']):.0f} % of it is stopped and parked")
        return {"guard": f"estimate {float(est['minutes']):.1f} minutes"}
    return Stage("guard", guarded(fn), "full mode: the quick estimate must exist and be at most 3 hours (else STOP)")


def _tool_layout_args(ctx: Context, mesh: str, name: str, folder: Path) -> Tuple[Path, Dict[str, Any]]:
    """One layout's table of one mesh: its ranges from the mesh's training views (idea 148's rule), then the tool in
    --mode fill. A table over the memory limit ends the flow INCOMPLETE (BLOCKED)."""
    lay = CFG["layouts"][CONFIG_LAYOUT[name]]
    sc = ctx.out["src"]["scene"][mesh]
    centre, radius = _geometry(ctx, mesh)
    cams, balls = _views(ctx, mesh, "train")
    rng = C.view_ranges(cams, balls, radius, float(lay["log_margin"]), float(lay["shift_margin"]))
    fovy = float(ctx.out["src"]["meshes"][mesh]["fovy"])
    spec = {"per_side": int(lay["per_side"]), "bands": int(lay["bands"]), "angle_cells": int(lay["angle_cells"]),
            "fovy": fovy, **rng}
    folder.mkdir(parents=True, exist_ok=True)
    table = folder / f"pose_table_{name}.bin"
    args = [TOOL, "--mode", "fill", "--lights", _run106(ctx, sc["lights"]), "--centre", ",".join(repr(float(c)) for c in centre),
            "--region-radius", repr(radius), "--width", W, "--height", H, "--tile", TILE, "--fovy", repr(fovy),
            "--per-side", spec["per_side"], "--bands", spec["bands"], "--angle-cells", spec["angle_cells"],
            "--lo", repr(spec["lo"]), "--hi", repr(spec["hi"]), "--amax", repr(spec["amax"]),
            "--samples", int(lay["samples_per_axis"]), "--margin-scale", repr(float(lay["margin_scale"])),
            "--abs-eps", repr(float(lay["abs_eps"])), "--cap-y", repr(float(lay["cap_y_max"])),
            "--max-mb", int(lay["max_mb"]), "--out", table]
    proc = fc.run([str(a) for a in args], log=folder / f"fill_{name}.log", ok_codes=(0, 5))
    stats = C.read_fill_stats(Path(str(table) + ".stats"))
    if proc.returncode == 5 or stats["too_large"]:
        raise Incomplete(f"BLOCKED: {mesh} {name}: the table passes its memory limit of {int(lay['max_mb'])} MiB")
    problem = C.memory_problem(stats["bytes"], float(lay["max_mb"]))
    if problem:
        raise Incomplete(f"BLOCKED: {mesh} {name}: {problem}")
    return table, {"spec": spec, "stats": stats, "mib": stats["bytes"] / 1048576.0, "sha256": fc.sha256_file(table)}


def _time_args(ctx: Context, mesh: str, prefix: Path, seed: int) -> List[Any]:
    sc = ctx.out["src"]["scene"][mesh]
    centre, radius = _geometry(ctx, mesh)
    args: List[Any] = [
        TOOL, "--mode", "time", "--lights", _run106(ctx, sc["lights"]), "--cameras", _run106(ctx, sc["held_out"]["cameras"]),
        "--offsets", _run106(ctx, sc["held_out"]["offsets"]), "--centre", ",".join(repr(float(c)) for c in centre),
        "--region-radius", repr(radius), "--width", W, "--height", H, "--tile", TILE, "--out", prefix,
        "--warmup", int(CFG["warmup"]), "--repeats", ctx.p["repeats"], "--inner", int(CFG["inner"]),
        "--profile-reps", int(CFG["profile_reps"]), "--order-seed", int(seed), "--upload", str(CFG["upload"]),
        "--skip-brute"]
    if CFG["allow_battery"]:
        args.append("--allow-battery")
    return args


def _timed_run(ctx: Context, mesh: str, folder: Path, seed: int, tables: Dict[str, Path]) -> Dict[str, Any]:
    """One --mode time run of the tool for a mesh and a draw-order seed, read and checked (power, renderer, header, one row
    per view and unit)."""
    problem = G.disk_problem(shutil.disk_usage(ctx.stage_dir).free, CFG["min_free_gb"])
    if problem:
        raise Incomplete(f"{mesh}: {problem}")
    folder.mkdir(parents=True, exist_ok=True)
    extra: List[Any] = []
    for name in LAYOUT_NAMES:
        extra += ["--table", f"{name}={tables[name]}"]
    proc = fc.run([str(a) for a in [*_time_args(ctx, mesh, folder / "run", seed), *extra]], log=folder / "tool.log",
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
    problems = C.header_problems(header, order_seed=int(seed), warmup=int(CFG["warmup"]), repeats=ctx.p["repeats"],
                                 inner=int(CFG["inner"]), profile_reps=int(CFG["profile_reps"]), upload=str(CFG["upload"]),
                                 allow_battery=bool(CFG["allow_battery"]))
    views = int(ctx.out["src"]["scene"][mesh]["held_out"]["views"])
    problems += C.rows_problems(rows, views, list(UNITS))
    if problems:
        raise fc.StepFailed(f"{mesh} seed {seed}: run_lights.csv: " + "; ".join(problems))
    return {"lights": _rel(ctx, lights_path), "phases_view": _rel(ctx, folder / "run_phases_view.csv"),
            "header": dict(header), "views": views, "seed": int(seed)}


def time_stage() -> Stage:
    """Per mesh: the three layouts are filled (untimed; memory checked), then the tool times the binned build, its A/A twin,
    the oracle and the three table layouts with the per-tile light loop, in interleaved rounds, once per draw-order seed.
    The table files are deleted after the mesh unless configs keep_table_files."""
    def fn(ctx: Context):
        timed: Dict[str, Dict[str, Any]] = {}
        tables: Dict[str, Any] = {}
        for mesh in _meshes(ctx):
            folder = ctx.stage_dir / mesh
            paths: Dict[str, Path] = {}
            tables[mesh] = {}
            for name in LAYOUT_NAMES:
                paths[name], tables[mesh][name] = _tool_layout_args(ctx, mesh, name, folder)
            timed[mesh] = {}
            for seed in _seeds(ctx):
                timed[mesh][str(seed)] = _timed_run(ctx, mesh, folder / f"seed{seed}", seed, paths)
            if not CFG["keep_table_files"]:
                for p in paths.values():
                    p.unlink()
            wide = tables[mesh]["wide"]["stats"]
            print(f"  {mesh}: wide table {int(wide['filled'])} of {int(wide['cells'])} cells, {tables[mesh]['wide']['mib']:.1f} "
                  f"MiB, filled in {wide['seconds']:.1f} s; {len(_seeds(ctx))} seed(s) timed")
        return {"timed": timed, "tables": tables}
    return Stage("time", guarded(fn), "per mesh: the three layouts (fill, memory checked), then the tool's timed runs per seed")


def verify_stage() -> Stage:
    """The tool against Python: the method's table key of every held-out view against binned_core.pose_key (a mismatch share
    above configs key_mismatch_max is StepFailed), and the profile pass against the gated times (reported)."""
    def fn(ctx: Context):
        out: Dict[str, Any] = {}
        for mesh in _meshes(ctx):
            seed = _seeds(ctx)[0]
            t = ctx.out["timed"][mesh][str(seed)]
            _, rows = C.read_time_csv(ctx.root / t["lights"])
            _, radius = _geometry(ctx, mesh)
            cams, balls = _views(ctx, mesh, "held_out")
            want = C.pose_key(cams, balls, radius, ctx.out["tables"][mesh]["wide"]["spec"])
            got = C.arm_stats(rows, UNIT_OF[METHOD], t["views"])["key"]
            mismatch = int((got != want).sum())
            if mismatch > float(CFG["key_mismatch_max"]) * t["views"]:
                raise fc.StepFailed(f"{mesh}: the tool's table key differs from Python's on {mismatch} of {t['views']} views")
            phases = C.read_phases(ctx.root / t["phases_view"])
            ratio = {}
            for u in UNITS:
                gated = float(np.mean(C.arm_stats(rows, u, t["views"])["median"]))
                ratio[u] = C.phase_means(phases, u)["total_ns"] / gated if gated > 0.0 else float("nan")
            out[mesh] = {"key_mismatches": mismatch, "profile_over_gated": ratio,
                         "x106_diff_pairs": int(t["header"].get("x106_diff_pairs", -1))}
            print(f"  {mesh}: key mismatches {mismatch}, pairs differing from idea 106's own frusta "
                  f"{out[mesh]['x106_diff_pairs']}")
        return {"verify": out}
    return Stage("verify", guarded(fn), "the tool's table keys against Python's; the profile pass against the gated times")


def _direction_sums(ctx: Context, mesh: str, rel: str) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
    """(per-direction sums of each unit's per-view median, the per-view stats) of one mesh's timed run."""
    src = ctx.out["src"]
    info = src["meshes"][mesh]
    ids = np.asarray(src["direction_ids"], np.int64)
    directions = np.asarray(info["direction_id"], np.int64)
    _, rows = C.read_time_csv(ctx.root / rel)
    stats = {u: C.arm_stats(rows, u, len(info["cap_far_rows"])) for u in UNITS}
    return {u: P.direction_sums(stats[u]["median"], directions, ids) for u in UNITS}, stats


def _tiers(ctx: Context) -> Dict[str, List[str]]:
    src = ctx.out["src"]
    names = [t.name for t in Z.TIERS] + [Z.QUICK_TIER]
    by = {t: [m for m in _meshes(ctx) if src["meshes"][m]["tier"] == t] for t in names}
    return {t: ms for t, ms in by.items() if ms}


def _draws(ctx: Context) -> np.ndarray:
    return K.split_bootstrap_draws(len(ctx.out["src"]["direction_ids"]), BAR.CI_RESAMPLES, BAR.CI_SEED)


def _pooled(sums: Dict[str, Dict[str, np.ndarray]], arm: str, meshes: List[str], draws: np.ndarray) -> Dict[str, Any]:
    return P.pooled_median_ci({m: [sums[m][arm]] for m in meshes}, {m: sums[m]["binned"] for m in meshes}, draws, BAR.CI_LEVEL)


def _control(sums: Dict[str, Dict[str, np.ndarray]], meshes: List[str], draws: np.ndarray) -> Dict[str, Any]:
    return P.pooled_control({m: sums[m]["binned_b"] for m in meshes}, {m: sums[m]["binned"] for m in meshes}, draws,
                            BAR.CI_LEVEL, float(CFG["aa_ratio_max"]), float(CFG["aa_half_width_max"]))


def _control_problem(unit: str, control: Dict[str, Any]) -> str:
    return (f"{unit}: pooled A/A control failed, median {_f(control['median'])}, half-width "
            f"{100.0 * control['half_width']:.3f} % (limits {100.0 * float(CFG['aa_ratio_max']):.2f} % from 1, "
            f"{100.0 * float(CFG['aa_half_width_max']):.2f} %)")


def score_stage() -> Stage:
    """Per mesh: the seed whose table/binned ratio is the worst enters the gate (its sums and its stats); every seed's missed
    pairs are summed (the hard condition). Per tier: the gate statistic, the A/A control, the hit share, the growth, the
    reported layouts and the oracle, the cold calls and the table memory."""
    def fn(ctx: Context):
        src = ctx.out["src"]
        pairs = (W // TILE) * (H // TILE) * C.LIGHTS
        sums: Dict[str, Dict[str, np.ndarray]] = {}
        per_mesh: Dict[str, Any] = {}
        blocked: List[str] = []
        for mesh in _meshes(ctx):
            best = None
            missed_all = 0
            for seed in _seeds(ctx):
                t = ctx.out["timed"][mesh][str(seed)]
                s_sums, s_stats = _direction_sums(ctx, mesh, t["lights"])
                missed_all += int(sum(int(s_stats[UNIT_OF[n]]["missed"].sum()) for n in LAYOUT_NAMES))
                blocked += [f"{mesh} seed {seed}: {p}" for p in C.Q106.kept_share_problems(
                    s_stats["binned"]["kept"], pairs, float(CFG["kept_share_min"]), float(CFG["kept_share_max"]))]
                ratio = C.pooled_share(s_stats[UNIT_OF[METHOD]]["median"], s_stats["binned"]["median"])
                if best is None or not (ratio <= best[0]):
                    best = (ratio, seed, s_sums, s_stats, t)
            _, seed, m_sums, stats, t = best
            sums[mesh] = m_sums
            phases = C.read_phases(ctx.root / t["phases_view"])
            means = {u: C.phase_means(phases, u) for u in UNITS}
            info = ctx.out["tables"][mesh]
            wide = UNIT_OF[METHOD]
            per_mesh[mesh] = {
                "tier": src["meshes"][mesh]["tier"], "views": t["views"], "worst_seed": int(seed),
                "missed_pairs_all_seeds": missed_all,
                "us": {u: float(np.mean(stats[u]["median"])) / 1000.0 for u in UNITS},
                "ratio_vs_binned": {u: C.pooled_share(stats[u]["median"], stats["binned"]["median"]) for u in UNITS},
                "kept_exact": float(np.mean(stats["binned"]["kept"])),
                "kept": {u: float(np.mean(stats[u]["kept"])) for u in UNITS},
                "growth": {n: C.growth(stats[UNIT_OF[n]]["kept"], stats["binned"]["kept"]) for n in LAYOUT_NAMES},
                "missed": {n: int(stats[UNIT_OF[n]]["missed"].sum()) for n in LAYOUT_NAMES},
                "hit_share": {n: C.hit_share(stats[UNIT_OF[n]]["path"]) for n in LAYOUT_NAMES},
                "cold_ratio": C.pooled_share([means[wide]["cold_ns"]], [means["binned"]["single_ns"]]),
                "single_ns": {u: means[u]["single_ns"] for u in UNITS}, "cold_ns": means[wide]["cold_ns"],
                "table": {n: {"mib": float(info[n]["mib"]), "cells": int(info[n]["stats"]["cells"]),
                              "filled": int(info[n]["stats"]["filled"]), "fill_seconds": float(info[n]["stats"]["seconds"]),
                              "skipped_degenerate": int(info[n]["stats"]["skipped_degenerate"]),
                              "pairs_per_filled": float(info[n]["stats"]["pairs"]) / max(1.0, float(info[n]["stats"]["filled"])),
                              "sha256": info[n]["sha256"]} for n in LAYOUT_NAMES},
            }
        draws = _draws(ctx)
        units: Dict[str, Any] = {}
        problems: List[str] = []
        for tier, meshes in _tiers(ctx).items():
            control = _control(sums, meshes, draws)
            gate = _pooled(sums, UNIT_OF[METHOD], meshes, draws)
            views = sum(per_mesh[m]["views"] for m in meshes)
            hit = sum(per_mesh[m]["hit_share"][METHOD] * per_mesh[m]["views"] for m in meshes) / views
            grow = (sum(per_mesh[m]["kept"][UNIT_OF[METHOD]] * per_mesh[m]["views"] for m in meshes)
                    / sum(per_mesh[m]["kept_exact"] * per_mesh[m]["views"] for m in meshes) - 1.0)
            cold = (sum(per_mesh[m]["cold_ns"] * per_mesh[m]["views"] for m in meshes)
                    / sum(per_mesh[m]["single_ns"]["binned"] * per_mesh[m]["views"] for m in meshes))
            reported = {UNIT_OF[n]: _pooled(sums, UNIT_OF[n], meshes, draws) for n in LAYOUT_NAMES if n != METHOD}
            oracle = P.pooled_median_ci({m: [sums[m]["oracle"]] for m in meshes}, {m: sums[m]["binned"] for m in meshes},
                                        draws, BAR.CI_LEVEL)
            units[tier] = {
                "meshes": meshes, "control": control, "gate": gate, "reported": reported, "oracle": oracle,
                "missed_pairs": int(sum(per_mesh[m]["missed"][METHOD] for m in meshes)),
                "missed_pairs_reported": {UNIT_OF[n]: int(sum(per_mesh[m]["missed"][n] for m in meshes))
                                          for n in LAYOUT_NAMES if n != METHOD},
                "hit_share": float(hit), "growth": float(grow), "cold_ratio": float(cold),
                "table_mib": {n: float(np.mean([per_mesh[m]["table"][n]["mib"] for m in meshes])) for n in LAYOUT_NAMES},
                "unearned": C.unearned_reasons(float(grow), float(cold), float(CFG["growth_unearned_max"]))}
            for key, value in (("median_ratio_vs_binned", gate["median"]), ("ci_upper_vs_binned", gate["ci_upper"]),
                               ("hit_share", hit), ("list_growth", grow), ("cold_ratio", cold),
                               ("table_mib", units[tier]["table_mib"][METHOD]), ("aa_pooled_ratio", control["median"]),
                               ("aa_pooled_half_width", control["half_width"]), ("oracle_ratio", oracle["median"])):
                ctx.metrics[f"{key}_{tier}"] = round(float(value), 9)
            ctx.metrics[f"missed_pairs_{tier}"] = units[tier]["missed_pairs"]
            print(f"  {tier}: wide table / binned {_f(gate['median'])} (CI upper {_f(gate['ci_upper'])}), hits {_pct(hit)}, "
                  f"missed {units[tier]['missed_pairs']}, lists +{_pct(grow)}, table {units[tier]['table_mib'][METHOD]:.1f} MiB, "
                  f"cold {_f(cold)}; A/A {_f(control['median'])} half-width {100.0 * control['half_width']:.3f} %")
            if control["fails"]:
                problems.append(_control_problem(tier, control))
            coverage = C.coverage_problem(hit, float(CFG["hit_share_min"]))
            if coverage:
                problems.append(f"{tier}: {coverage}")
            for n in LAYOUT_NAMES:
                memory = C.memory_problem(float(np.mean([per_mesh[m]["table"][n]["mib"] for m in meshes])) * 1048576.0,
                                          float(CFG["layouts"][CONFIG_LAYOUT[n]]["max_mb"]))
                if memory:
                    problems.append(f"{tier} {n}: {memory}")
        out = {"units": units, "per_mesh": per_mesh, "blocked": blocked, "verify": ctx.out["verify"]}
        path = ctx.stage_dir / "scores.json"
        path.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
        if blocked or problems:
            parts = [f"degenerate or unfair run: {'; '.join(blocked)}" if blocked else "", "; ".join(problems)]
            raise Incomplete("BLOCKED: " + " | ".join(p for p in parts if p))
        return {"tier_scores": _rel(ctx, path)}
    return Stage("score", guarded(fn), "the A/A control, the gate statistic, hits, missed pairs, growth, layouts, cold calls")


def summary_stage() -> Stage:
    def fn(ctx: Context):
        scores = json.loads((ctx.root / ctx.out["tier_scores"]).read_text(encoding="utf-8"))
        units, per_mesh = scores["units"], scores["per_mesh"]
        rows = []
        for tier, u in units.items():
            if not (np.isfinite(u["gate"]["median"]) and np.isfinite(u["gate"]["ci_upper"])):
                raise fc.StepFailed(f"{tier}: the pooled statistic is not finite; no verdict is read from it")
            rows.append({"unit": tier, "median_ratio_vs_binned": u["gate"]["median"],
                         "ci_upper_vs_binned": u["gate"]["ci_upper"], "missed_pairs": u["missed_pairs"]})
        result = GATE_SPEC.evaluate(rows, expected=int(ctx.p["expected_units"]))
        passed = [r["unit"] for r in rows if GATE_SPEC.unit_passes(r)]
        unearned = [f"{t} ({'; '.join(units[t]['unearned'])})" for t in passed if units[t]["unearned"]]
        decision = f"Decision: {result.verdict}, {result.passed}/{result.total} tiers pass ({result.detail})."
        if result.verdict == "PASS" and unearned:
            decision = "Decision: PASS UNEARNED: " + "; ".join(unearned) + "."
        lines = [f"# {IDEA.name} - gate summary ({ctx.mode} run)", "", f"gate: {GATE}", "", DECLARED + ".", "", decision, "",
                 "## The gate: the wide table against the binned build (whole cost, every cost counted)", "",
                 "| tier | meshes | wide / binned | CI lower | CI upper | missed pairs | hits | list growth | table MiB | "
                 "cold / binned | A/A | A/A half-width | gate | unearned |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|"]
        for row in rows:
            u = units[row["unit"]]
            g, c = u["gate"], u["control"]
            lines.append(f"| {row['unit']} | {len(u['meshes'])} | {_f(g['median'])} | {_f(g['ci_lower'])} | {_f(g['ci_upper'])} | "
                         f"{u['missed_pairs']} | {_pct(u['hit_share'])} | {_pct(u['growth'])} | "
                         f"{u['table_mib'][METHOD]:.1f} | {_f(u['cold_ratio'])} | {_f(c['median'])} | "
                         f"{100.0 * c['half_width']:.3f} % | {'pass' if GATE_SPEC.unit_passes(row) else 'fail'} | "
                         f"{'yes' if u['unearned'] else 'no'} |")
        lines += ["", "## Reported only: the other layouts and the exact lists", "",
                  "| tier | layout | wide-cost / binned | CI upper | missed pairs | list growth | table MiB |",
                  "|---|---|---:|---:|---:|---:|---:|"]
        for tier, u in units.items():
            for n in LAYOUT_NAMES:
                if n == METHOD:
                    continue
                r = u["reported"][UNIT_OF[n]]
                lines.append(f"| {tier} | {n} | {_f(r['median'])} | {_f(r['ci_upper'])} | {u['missed_pairs_reported'][UNIT_OF[n]]} | "
                             f"see per mesh | {u['table_mib'][n]:.1f} |")
            lines.append(f"| {tier} | exact (oracle, copied lists) | {_f(u['oracle']['median'])} | "
                         f"{_f(u['oracle']['ci_upper'])} | 0 | 0 | - |")
        lines += ["", "## Per mesh (worst of the 3 seeds)", ""]
        for m, s in per_mesh.items():
            t = s["table"]
            lines.append(
                f"- {m} ({s['tier']}, seed {s['worst_seed']}): binned {s['us']['binned']:.2f} us, wide table {s['us']['table_wide']:.2f} us, "
                f"oracle {s['us']['oracle']:.2f} us per view; hits {_pct(s['hit_share'][METHOD])}, missed "
                f"{s['missed_pairs_all_seeds']} over all seeds; list growth wide +{_pct(s['growth'][METHOD])}, 16x4x4 "
                f"+{_pct(s['growth']['16x4x4'])}, narrow148 +{_pct(s['growth']['narrow148'])}; memory wide "
                f"{t['wide']['mib']:.1f} MiB ({t['wide']['filled']} of {t['wide']['cells']} cells, {t['wide']['skipped_degenerate']} "
                f"degenerate skipped), 16x4x4 {t['16x4x4']['mib']:.1f} MiB, narrow148 {t['narrow148']['mib']:.1f} MiB")
        lines += ["", "## What this does not say", "",
                  "- The gate's whole cost counts the per-tile light loop after the lists (the same code in every arm); the "
                  "loop is a stand-in for shading (one weight per light summed per tile), not the renderer's shading.",
                  "- Growth above 10 % still makes a PASS unearned (idea 148's rule, kept).",
                  "- A gated sample repeats one view's call (configs inner); the cell stays in the CPU cache. The 'cold' column "
                  "times single calls with the cell evicted first.",
                  "- The upload is the CPU time of two glBufferSubData calls; the GPU side is not waited for.",
                  "- No whole-frame (plain, no tiling) arm exists in this idea: the standard gate's whole-mesh draw has no "
                  "counterpart here; the main session takes it to the owner.",
                  "- Each mesh takes its worst of 3 draw-order seeds; the tables are built once per mesh (no seed).",
                  f"- Quick runs time one tier mesh ({CFG['quick_mesh']}), one seed, the real layouts; they never give a verdict.", ""]
        report = ctx.stage_dir / "gate_summary.md"
        report.write_text("\n".join(lines), encoding="utf-8")
        print("\n".join(lines[:8]))
        note = DECLARED + ("; PASS UNEARNED in " + "; ".join(unearned) if result.verdict == "PASS" and unearned else "")
        return ctx.decide_gate(result, report=_rel(ctx, report), note=note)
    return Stage("summary", guarded(fn), "gate_summary.md and the PASS/FAIL decision (GateSpec, one row per tier)")


def estimate_stage() -> Stage:
    """Quick mode: the full run's minutes, scaled from this quick run (one timed run per seed per mesh, the table fills of
    every layout per mesh), written to quick/estimate.json for the guard of the full run. A full run over 3 hours is said
    so loudly here too; it is not a verdict."""
    def fn(ctx: Context):
        if ctx.mode != "quick":
            return {"estimate": "full mode: nothing to estimate"}
        mesh = CFG["quick_mesh"]
        seed = _seeds(ctx)[0]
        t = ctx.out["timed"][mesh][str(seed)]
        header = t["header"]
        quick_seconds = float(header["seconds"])
        quick_views = int(t["views"])
        fill_seconds = float(sum(ctx.out["tables"][mesh][n]["stats"]["seconds"] for n in LAYOUT_NAMES))
        views_per_mesh = [int(ctx.out["src"]["scene"][m]["held_out"]["views"]) for m in ctx.out["src"]["order"]]
        minutes = C.estimate_minutes(quick_seconds, quick_views, views_per_mesh, len(CFG["seeds"]), fill_seconds)
        problem = C.estimate_problem(minutes, float(CFG["estimate_limit_min"]))
        est = {"minutes": minutes, "quick_run_seconds": quick_seconds, "quick_views": quick_views,
               "fill_seconds_per_mesh": fill_seconds, "views_per_mesh": views_per_mesh, "seeds": len(CFG["seeds"]),
               "limit_min": float(CFG["estimate_limit_min"]), "over_limit": problem is not None,
               "stop_share": float(CFG["estimate_stop_share"])}
        path = ctx.root / ESTIMATE_FILE
        path.write_text(json.dumps(est, indent=1), encoding="utf-8")
        print(f"  full run estimate: {minutes:.1f} minutes ({len(views_per_mesh)} meshes x {len(CFG['seeds'])} seeds, fills "
              f"{fill_seconds:.1f} s per mesh), written to {_rel(ctx, path)}")
        if problem:
            print("!" * 78)
            print("!! " + problem)
            print("!" * 78)
        return {"estimate": _rel(ctx, path), "estimate_minutes": minutes}
    return Stage("estimate", guarded(fn), "quick mode: the full run's minutes, scaled from this quick run (quick/estimate.json)")


def _pinned_digests() -> Dict[str, str]:
    rels = [*CFG["pins"], CFG["tool"], *(f"{r['root']}/state.json" for r in CFG["source_runs"].values()),
            *(k for r in CFG["source_runs"].values() for k in r["input_pins"])]
    return {rel: _digest(rel) for rel in rels}


PARAMS = Params(
    common=dict(config=CFG, pinned_sha256=_pinned_digests()),
    full=dict(mesh_names=Z.group_names(), units=Z.group_names(), expected_units=C.UNITS_EXPECTED,
              seeds=list(CFG["seeds"]), repeats=int(CFG["repeats"])),
    quick=dict(mesh_names=[CFG["quick_mesh"]], units=[CFG["quick_mesh"]], expected_units=1,
               seeds=list(CFG["quick_seeds"]), repeats=int(CFG["quick_repeats"])),
)

STAGES = [source_stage(), tool_stage(), guard_stage(), time_stage(), verify_stage(), score_stage(), summary_stage(),
          estimate_stage()]

PIPE = Pipeline(IDEA, gate=GATE, params=PARAMS, stages=STAGES, gate_spec=GATE_SPEC)

if __name__ == "__main__":
    PIPE.main()
